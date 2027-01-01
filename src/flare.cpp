#include "flare.hpp"
#include "experts.hpp"
#include "model.hpp"
#include "sha.hpp"
#include <cmath>
#include <cstring>
#include <fcntl.h>
#include <sys/stat.h>
#if defined(__aarch64__) && defined(__linux__)
#include <sys/auxv.h>
#elif defined(__APPLE__)
#include <sys/sysctl.h>
#endif

namespace zd {
namespace {
constexpr const char *DAMAGED = "the file that guesses the next words is damaged", *UNREAD = "cannot read the file that guesses the next words";
constexpr int OUTS = 16, ABREAST = 4, ABOUT = 32; // outputs of a panel, rows that it is multiplied with at once, words that learn() takes at once

#if defined(__aarch64__)
#if defined(__clang__)
#define MATRIX __attribute__((target("i8mm")))
#else
#define MATRIX __attribute__((target("+i8mm")))
#endif

bool usable() {
#if defined(__APPLE__)
    int on = 0;
    size_t n = sizeof on;
    return !sysctlbyname("hw.optional.arm.FEAT_I8MM", &on, &n, nullptr, 0) && on;
#elif defined(__linux__)
    return getauxval(AT_HWCAP2) >> 13 & 1;
#else
    return false;
#endif
}

// 16 times the sums of 16 outputs for P pairs of rows. x: of every pair, 8 numbers of the one and 8 of the other in turn.
template <int P> MATRIX void pairs(const uint8_t* w, const int8_t* const* x, int inputs, int32_t* out) {
    int32x4_t a[P][8];
    for (auto& p : a)
        for (auto& v : p) v = vdupq_n_s32(0);
    const uint8x16_t high = vdupq_n_u8(0xF0);
    for (int i = 0; i < inputs; i += 8, w += 64) {
        int8x16_t v[P];
        UNROLL
        for (int p = 0; p < P; p++) v[p] = vld1q_s8(x[p] + 2 * i);
        UNROLL
        for (int j = 0; j < 4; j++) {
            const uint8x16_t b = vld1q_u8(w + 16 * j);
            const int8x16_t lo = vreinterpretq_s8_u8(vshlq_n_u8(b, 4)), hi = vreinterpretq_s8_u8(vandq_u8(b, high));
            UNROLL
            for (int p = 0; p < P; p++) {
                a[p][2 * j] = vmmlaq_s32(a[p][2 * j], lo, v[p]);
                a[p][2 * j + 1] = vmmlaq_s32(a[p][2 * j + 1], hi, v[p]);
            }
        }
    }
    for (int p = 0; p < P; p++)
        for (int j = 0; j < 4; j++) {
            vst1q_s32(out + (2 * p) * OUTS + 4 * j, vuzp1q_s32(a[p][2 * j], a[p][2 * j + 1]));
            vst1q_s32(out + (2 * p + 1) * OUTS + 4 * j, vuzp2q_s32(a[p][2 * j], a[p][2 * j + 1]));
        }
}
#else
bool usable() { return false; }
template <int P> void pairs(const uint8_t*, const int8_t* const*, int, int32_t*) {}
#endif

// The same for one pair, without products of matrices.
void pair(const uint8_t* w, const int8_t* x, int inputs, int32_t* out) {
    int32x4_t a[2][8];
    for (auto& p : a)
        for (auto& v : p) v = vdupq_n_s32(0);
    const uint8x16_t high = vdupq_n_u8(0xF0);
    for (int i = 0; i < inputs; i += 8, w += 64) {
        const int64x2_t both = vreinterpretq_s64_s8(vld1q_s8(x + 2 * i));
        const int8x16_t v[2] = {vreinterpretq_s8_s64(vzip1q_s64(both, both)), vreinterpretq_s8_s64(vzip2q_s64(both, both))};
        UNROLL
        for (int j = 0; j < 4; j++) {
            const uint8x16_t b = vld1q_u8(w + 16 * j);
            const int8x16_t lo = vreinterpretq_s8_u8(vshlq_n_u8(b, 4)), hi = vreinterpretq_s8_u8(vandq_u8(b, high));
            UNROLL
            for (int r = 0; r < 2; r++) {
                a[r][2 * j] = vdotq_s32(a[r][2 * j], lo, v[r]);
                a[r][2 * j + 1] = vdotq_s32(a[r][2 * j + 1], hi, v[r]);
            }
        }
    }
    for (int r = 0; r < 2; r++)
        for (int j = 0; j < 4; j++) vst1q_s32(out + r * OUTS + 4 * j, vpaddq_s32(a[r][2 * j], a[r][2 * j + 1]));
}

float squares(const float* x, int n) {
    F s[4] = {vdupq_n_f32(0), vdupq_n_f32(0), vdupq_n_f32(0), vdupq_n_f32(0)};
    for (int i = 0; i < n; i += 16)
        for (int j = 0; j < 4; j++) {
            const F v = vld1q_f32(x + i + 4 * j);
            s[j] = vfmaq_f32(s[j], v, v);
        }
    return vaddvq_f32(vaddq_f32(vaddq_f32(s[0], s[1]), vaddq_f32(s[2], s[3])));
}

// Two rows as whole numbers up to 127, 8 of the one and 8 of the other in turn. b null: zeros. scale: what they stand for, and a sixteenth
// of that for the codes, see pairs(). eps: if it is not 0, they are divided by their size, too.
void digits(const float* a, const float* b, int n, const float* fit, float eps, int8_t* to, float* scale) {
    const float* const row[2] = {a, b};
    float by[2] = {};
    for (int r = 0; r < 2; r++) {
        if (!row[r]) continue;
        F top[2] = {vdupq_n_f32(0), vdupq_n_f32(0)};
        for (int i = 0; i < n; i += 8)
            for (int j = 0; j < 2; j++) top[j] = vmaxq_f32(top[j], vabsq_f32(vmulq_f32(vld1q_f32(row[r] + i + 4 * j), vld1q_f32(fit + i + 4 * j))));
        const float most = vmaxvq_f32(vmaxq_f32(top[0], top[1]));
        if (!(most > 0) || !std::isfinite(most)) {
            scale[r] = most > 0 ? most : 0; // what is not a number stays one
            continue;
        }
        by[r] = 127 / most;
        scale[r] = most / (127 * 16) / (eps > 0 ? std::sqrt(squares(row[r], n) / float(n) + eps) : 1.f);
    }
    for (int i = 0; i < n; i += 8) {
        const auto eight = [&](int r) {
            if (!(by[r] > 0)) return vdupq_n_s8(0);
            const auto four = [&](int at) { return vreinterpretq_s16_s32(vcvtnq_s32_f32(vmulq_n_f32(vmulq_f32(vld1q_f32(row[r] + at), vld1q_f32(fit + at)), by[r]))); };
            return vreinterpretq_s8_s16(vuzp1q_s16(four(i), four(i + 4)));
        };
        vst1q_s8(to + 2 * i, vuzp1q_s8(eight(0), eight(1)));
    }
}

// n numbers divided by their size, times w.
void even(const float* x, const float* w, int n, float eps, float* o) {
    const float by = 1 / std::sqrt(squares(x, n) / float(n) + eps);
    for (int i = 0; i < n; i += 4) vst1q_f32(o + i, vmulq_n_f32(vmulq_f32(vld1q_f32(x + i), vld1q_f32(w + i)), by));
}

// Turns n/2 pairs. x: first their first numbers, then the others. t: as many cosines, then sines.
void rotate(float* x, const float* t, int n) {
    for (int i = 0; i < n / 2; i += 4) {
        const F a = vld1q_f32(x + i), b = vld1q_f32(x + n / 2 + i), c = vld1q_f32(t + i), s = vld1q_f32(t + n / 2 + i);
        vst1q_f32(x + i, vfmsq_f32(vmulq_f32(a, c), b, s));
        vst1q_f32(x + n / 2 + i, vfmaq_f32(vmulq_f32(b, c), a, s));
    }
}

// Working space that a thread keeps. f(next) asks for the parts, twice: next(pointer, numbers).
struct Space {
    std::vector<uint8_t> all;

    template <class Fn> void share(Fn&& f) {
        size_t at = 0;
        f([&](auto*&, size_t n) { at += (n * 4 + 63) / 64 * 64; });
        if (all.size() < at + 64) all.resize(at + 64);
        uint8_t* p = all.data() + (-reinterpret_cast<uintptr_t>(all.data()) & 63);
        f([&](auto*& to, size_t n) {
            to = reinterpret_cast<std::remove_reference_t<decltype(to)>>(p);
            p += (n * 4 + 63) / 64 * 64;
        });
    }
};
} // namespace

// What a guess works with: the states of the places, their queries keys and values, what they have seen, their hidden units, and codes. For
// files of the second kind also inputs and results of products, and how to mix.
struct Flare::Desk {
    Space space;
    float *x, *y, *mixed, *units, *side, *own;
    int8_t* code;
};

Flare::Past::Past(const Past& o) : tried(o.tried) {
    if (o.all.n) {
        all = Map(o.all.n);
        std::memcpy(all.p, o.all.p, all.n);
    }
    std::copy_n(o.where, SLOTS, where);
}

bool Flare::known(const char* path) {
    char magic[8] = {};
    const int f = open(path, O_RDONLY | O_CLOEXEC);
    const bool good = f >= 0 && pread(f, magic, 8, 0) == 8 && (!std::memcmp(magic, "ZDFLARE1", 8) || !std::memcmp(magic, "ZDFLARE2", 8));
    if (f >= 0) close(f);
    return good;
}

Flare::Flare(const char* path, const zd_model& m, Pool& pool) : matrix(usable()) {
    struct Handle {
        int f;
        ~Handle() {
            if (f >= 0) close(f);
        }
    } f{open(path, O_RDONLY | O_CLOEXEC)};
    need(f.f >= 0, "cannot open the file that guesses the next words");
    struct stat s;
    std::vector<uint8_t> head(FlareFile::HEAD);
    need(!fstat(f.f, &s) && s.st_size > FlareFile::HEAD, "this file does not guess words");
    transfer(f.f, false, head.data(), head.size(), 0, UNREAD);
    std::memcpy(&h, head.data(), sizeof h);
    const bool second = !std::memcmp(h.magic, "ZDFLARE2", 8);
    need(second || !std::memcmp(h.magic, "ZDFLARE1", 8), "this file does not guess words");
    more = {};
    more.head = 64;
    more.eps = 1e-5f;
    if (second) std::memcpy(&more, head.data() + sizeof h, sizeof more);
    std::memset(head.data() + offsetof(FlareFile, digest), 0, sizeof h.digest);
    uint8_t digest[32];
    Sha sum;
    sum.add(head.data(), head.size());
    sum.end(digest);
    need(!std::memcmp(digest, h.digest, 32) && h.bytes == s.st_size, DAMAGED);
    need(m.h.kind == 2 && m.compact && !std::memcmp(h.model, m.h.digest, 32) && h.dim == m.h.dim, "this file guesses for another model");
    need(h.dim % 16 == 0 && h.dim <= 8192 && h.kv > 0 && h.kv <= 256 && h.heads > 0 && h.heads <= 1024 && h.heads % h.kv == 0 && h.heads / h.kv <= 64 && h.hidden > 0 &&
             h.hidden % 16 == 0 && h.hidden <= 1 << 16 && h.layers > 0 && h.layers <= 64 && h.places > 1 && h.places <= FlareFile::PLACES && h.states > 0 && h.states <= FlareFile::STATES,
         DAMAGED);
    for (int i = 0; i < h.states; i++) need(h.after[i] >= 0 && h.after[i] + 1 < m.h.layers && (!i || h.after[i] > h.after[i - 1]), DAMAGED);
    need(more.head == 64 || more.head == 128, DAMAGED);
    need(!second || (more.group >= 4 && more.group % 4 == 0 && h.dim % more.group == 0 && h.dim / more.group % 4 == 0 && more.rank > 0 && more.rank % 16 == 0 && more.rank <= 1024 &&
                     more.vocab == m.h.vocab && more.first > 0 && more.raw > 0 && (more.next == 0 || more.next == 1) && more.eps > 0 && more.eps < 1),
         DAMAGED);
    void* const p = mmap(nullptr, size_t(h.bytes), PROT_READ, MAP_SHARED, f.f, 0);
    need(p != MAP_FAILED, UNREAD);
    base = static_cast<const uint8_t*>(p);
    std::atomic<bool> good{true};
    const uint32_t* const checks = reinterpret_cast<const uint32_t*>(base + FlareFile::CHECKS);
    const int64_t piece = second ? 2 * FlareFile::PIECE : FlareFile::PIECE, rest = h.bytes - FlareFile::HEAD, pieces = (rest + piece - 1) / piece;
    if (pieces > (FlareFile::HEAD - FlareFile::CHECKS) / 4) good = false;
    if (good)
        pool.run(int(pieces), [&](int i, int) {
            const int64_t from = int64_t(i) * piece;
            if (checksum(base + FlareFile::HEAD + from, size_t(std::min(piece, rest - from))) != checks[i]) good = false;
        });
    int64_t at = FlareFile::HEAD;
    const auto next = [&]<class T>(const T*& to, int64_t n) {
        to = reinterpret_cast<const T*>(base + at);
        at += (n * int64_t(sizeof(T)) + 63) / 64 * 64;
    };
    const auto product = [&](Product& q, int inputs, int outputs) {
        q.inputs = inputs;
        q.outputs = outputs;
        next(q.fit, inputs);
        next(q.step, outputs);
        next(q.bias, outputs);
        next(q.code, int64_t(inputs) * outputs / 2);
    };
    const int K = more.head, own = 2 * h.kv * K, all = h.heads * K;
    next(empty, h.dim);
    if (second)
        next(spot, h.dim);
    else
        next(mix, h.layers * h.states);
    next(speed, K / 2);
    next(end, h.dim);
    next(hello, FIRST);
    next(greeting, FIRST * int64_t(record()));
    if (second) {
        product(whole, h.states * h.dim, h.dim);
        product(gate, h.dim, more.rank);
        for (Table* t : {&before, &after}) {
            next(t->scale, more.vocab);
            next(t->number, int64_t(more.vocab) * more.rank);
        }
    }
    for (int l = 0; l < h.layers; l++) {
        Layer o{};
        next(o.ask, K);
        next(o.key, K);
        if (second) {
            for (auto& x : o.size) next(x, h.dim);
            for (auto& x : o.share) next(x, 4 * h.dim);
        }
        product(o.p[STATE], h.dim, own);
        product(o.p[HEADS], h.dim, all + own);
        product(o.p[JOIN], all, h.dim);
        product(o.p[GATES], h.dim, 2 * h.hidden);
        product(o.p[DOWN], h.hidden, h.dim);
        for (int i = OWN; second && i <= OTHER; i++) product(o.p[i], h.dim, 4 * h.dim / more.group);
        layer.push_back(o);
    }
    good = good && at == (h.bytes + 63) / 64 * 64;
    for (int d = 0; good && second && d < h.dim; d++) good = spot[d] >= 0 && spot[d] < h.dim;
    if (!good) munmap(p, size_t(h.bytes));
    need(good, DAMAGED);
}

Flare::~Flare() { munmap(const_cast<uint8_t*>(base), size_t(h.bytes)); }

// A panel times some rows: out [rows][stride] gets 16 numbers from output 16*panel on.
void Flare::multiply(const Product& p, int panel, const int8_t* const* x, const float* scale, int rows, float* out, size_t stride, bool add) const {
    alignas(16) int32_t sum[2 * ABREAST * OUTS];
    const uint8_t* const w = p.code + size_t(panel) * size_t(p.inputs) * (OUTS / 2);
    const float *step = p.step + panel * OUTS, *bias = p.bias + panel * OUTS;
    for (int from = 0; from < rows; from += ABREAST) {
        const int c = std::min(ABREAST, rows - from);
        if (!matrix)
            for (int r = 0; r < c; r += 2) pair(w, x[(from + r) / 2], p.inputs, sum + r * OUTS);
        else if (c > 2)
            pairs<2>(w, x + from / 2, p.inputs, sum);
        else
            pairs<1>(w, x + from / 2, p.inputs, sum);
        for (int r = 0; r < c; r++) {
            float* const o = out + size_t(from + r) * stride;
            for (int i = 0; i < OUTS; i += 4) {
                const F v = vfmaq_f32(vld1q_f32(bias + i), vcvtq_f32_s32(vld1q_s32(sum + r * OUTS + i)), vmulq_n_f32(vld1q_f32(step + i), scale[from + r]));
                vst1q_f32(o + i, add ? vaddq_f32(vld1q_f32(o + i), v) : v);
            }
        }
    }
}

void Flare::turn(int position, float* o) const {
    const int K = more.head;
    for (int i = 0; i < K / 2; i++) {
        const double a = double(position) * speed[i];
        o[i] = float(std::cos(a)) * h.swell;
        o[K / 2 + i] = float(std::sin(a)) * h.swell;
    }
}

void Flare::learn(Pool& pool, const float16_t* states, const int* position, int rows, float16_t* records) const {
    const int K = more.head, D = h.dim, L = h.layers, T = h.states, own = 2 * h.kv * K, panels = own / OUTS;
    static constexpr int TAKE = 8; // panels, and words, that a thread takes at once
    thread_local Space space;
    const size_t most = size_t(std::min(rows, ABOUT) + 1) / 2 * 2, all = chained() ? size_t(T) * size_t(D) : 0;
    int8_t *code = nullptr, *first_code = nullptr;
    float *scale = nullptr, *out = nullptr, *turned = nullptr, *text = nullptr, *state = nullptr;
    space.share([&](auto next) {
        next(code, size_t(L) * most * size_t(D) / 4);
        next(scale, size_t(L) * most);
        next(out, size_t(L) * most * size_t(own));
        next(turned, most * size_t(K));
        next(first_code, most * all / 4);
        next(state, most * all);
        next(text, all ? most * size_t(D) : 0);
    });
    for (int from = 0; from < rows; from += ABOUT) {
        const int c = std::min(ABOUT, rows - from), parts = (c + TAKE - 1) / TAKE;
        for (int r = 0; r < c; r++) turn(position[from + r], turned + r * K);
        if (all) { // the states of a word become one vector
            const int8_t* x[ABOUT / 2];
            for (int r = 0; r < c; r += 2) x[r / 2] = first_code + size_t(r) * all;
            pool.run((c + 1) / 2, [&](int i, int) {
                const int n = std::min(2, c - 2 * i);
                float* const s = state + size_t(2 * i) * all;
                for (size_t d = 0; d < size_t(n) * all; d += 4) vst1q_f32(s + d, load(states + size_t(from + 2 * i) * all + d));
                digits(s, n > 1 ? s + all : nullptr, int(all), whole.fit, 0, first_code + size_t(2 * i) * all, scale + 2 * i);
            });
            pool.run(D / OUTS, [&](int p, int) { multiply(whole, p, x, scale, c, text + p * OUTS, size_t(D), false); }, true);
        }
        pool.run(L * parts, [&](int i, int) {
            const int l = i / parts, first = i % parts * TAKE;
            alignas(16) float x[2][8192];
            for (int r = first; r < std::min(c, first + TAKE); r += 2) {
                const int n = std::min(2, c - r);
                for (int k = 0; k < n; k++) {
                    if (all) {
                        std::copy_n(text + size_t(r + k) * size_t(D), D, x[k]);
                        continue;
                    }
                    const float16_t* const s = states + size_t(from + r + k) * size_t(T) * size_t(D);
                    for (int d = 0; d < D; d += 4) {
                        F v = vdupq_n_f32(0);
                        for (int t = 0; t < T; t++) v = vfmaq_n_f32(v, load(s + t * D + d), mix[l * T + t]);
                        vst1q_f32(x[k] + d, v);
                    }
                }
                digits(x[0], n > 1 ? x[1] : nullptr, D, layer[size_t(l)].p[STATE].fit, more.eps, code + (size_t(l) * most + size_t(r)) * size_t(D), scale + size_t(l) * most + r);
            }
        });
        pool.run(L * panels / TAKE, [&](int i, int) {
            const int l = i / (panels / TAKE);
            const int8_t* x[ABOUT / 2];
            for (int r = 0; r < c; r += 2) x[r / 2] = code + (size_t(l) * most + size_t(r)) * size_t(D);
            for (int p = i % (panels / TAKE) * TAKE, e = p + TAKE; p < e; p++)
                multiply(layer[size_t(l)].p[STATE], p, x, scale + size_t(l) * most, c, out + size_t(l) * most * size_t(own) + p * OUTS, size_t(own), false);
        }, true);
        pool.run(L * parts, [&](int i, int) {
            const int l = i / parts, first = i % parts * TAKE;
            for (int r = first; r < std::min(c, first + TAKE); r++) {
                const float* const y = out + (size_t(l) * most + size_t(r)) * size_t(own);
                float16_t* to = records + size_t(from + r) * record() + size_t(l) * size_t(own);
                for (int j = 0; j < h.kv; j++, to += 2 * K) {
                    alignas(16) float key[128];
                    even(y + j * K, layer[size_t(l)].key, K, more.eps, key);
                    rotate(key, turned + r * K, K);
                    for (int d = 0; d < K; d += 4) {
                        save(to + d, vld1q_f32(key + d));
                        save(to + K + d, vld1q_f32(y + (h.kv + j) * K + d));
                    }
                }
            }
        });
    }
}

void Flare::put(Past& past, int position, const float16_t* o) const {
    static_assert(SLOTS % 8 == 0);
    const int K = more.head;
    const size_t ONE = size_t(SLOTS) * size_t(K);
    if (!past.all.n) past.all = Map(size_t(h.layers) * size_t(h.kv) * 2 * ONE * sizeof(float16_t));
    float16_t* to = reinterpret_cast<float16_t*>(past.all.p);
    const int s = Past::slot(position);
    for (int i = 0; i < h.layers * h.kv; i++, o += 2 * K, to += 2 * ONE) {
        float16_t* const key = to + s / 8 * 8 * K + s % 8;
        for (int d = 0; d < K; d++) key[d * 8] = o[d];
        std::copy_n(o + K, K, to + ONE + s * K);
    }
    past.where[s] = position;
}

void Flare::greet(std::unique_ptr<Past>& past, const std::vector<int32_t>& word) const {
    past = std::make_unique<Past>();
    if (word.size() >= size_t(FIRST) && std::equal(hello, hello + FIRST, word.begin()))
        for (int i = 0; i < FIRST; i++) put(*past, i, greeting + size_t(i) * record());
}

// The attention with the heads that share the keys and values j, one of two parts of the queries. bar: 0 for a slot that has a word, else
// minus infinity.
template <int K> void Flare::look(const Past& past, const Layer& f, int l, int j, int half, const float* bar, const float* turned, int rows, Desk& o) const {
    constexpr int SEEN = SLOTS + FlareFile::PLACES;
    constexpr size_t ONE = size_t(SLOTS) * K;
    const int group = h.heads / h.kv, A = h.heads * K, wide = A + 2 * h.kv * K, all = rows * group, cut = (all + 7) / 8 * 4, n = half ? all : std::min(cut, all);
    struct Local {
        alignas(64) float key[SEEN * K], value[SEEN * K], query[K * 64 * FlareFile::PLACES], score[4][SEEN];
    };
    thread_local std::unique_ptr<Local> mine;
    if (!mine) mine.reset(new Local()); // zeros
    Local& a = *mine;
    if (past.all.n) {
        const float16_t* const from = reinterpret_cast<const float16_t*>(past.all.p) + size_t(l * h.kv + j) * 2 * ONE;
        for (size_t i = 0; i < ONE; i += 4) vst1q_f32(a.key + i, load(from + i));
        for (size_t i = 0; i < ONE; i += 4) vst1q_f32(a.value + i, load(from + ONE + i));
    }
    // The places see each other, too.
    float* const own = a.key + ONE;
    std::fill_n(own, 8 * K, 0.f);
    for (int r = 0; r < rows; r++) {
        const float* const y = o.y + r * wide;
        alignas(16) float v[K];
        even(y + A + j * K, f.key, K, more.eps, v);
        rotate(v, turned + r * K, K);
        for (int d = 0; d < K; d++) own[d * 8 + r] = v[d];
        std::copy_n(y + A + (h.kv + j) * K, K, a.value + ONE + size_t(r) * K);
    }
    // Queries, four side by side.
    for (int i = half * cut; i < n; i++) {
        alignas(16) float v[K];
        even(o.y + i / group * wide + (j * group + i % group) * K, f.ask, K, more.eps, v);
        rotate(v, turned + i / group * K, K);
        for (int d = 0; d < K; d++) a.query[(i / 4 * K + d) * 4 + i % 4] = v[d];
    }
    constexpr float ROOT = (K == 64 ? .125f : .0883883476f) * 1.44269504f; // one by the root of K, times the logarithm of e
    for (int first = half * cut; first < n; first += 4) {
        const float* const q = a.query + first * K;
        for (int p = 0; p < SEEN; p += 8) {
            const float* const k = a.key + p * K;
            F s[4][2];
            for (auto& v : s) v[0] = v[1] = vdupq_n_f32(0);
            for (int d = 0; d < K; d++) {
                const F u = vld1q_f32(k + 8 * d), v = vld1q_f32(k + 8 * d + 4);
                UNROLL
                for (int i = 0; i < 4; i++) {
                    const F w = vdupq_n_f32(q[4 * d + i]);
                    s[i][0] = vfmaq_f32(s[i][0], u, w);
                    s[i][1] = vfmaq_f32(s[i][1], v, w);
                }
            }
            for (int i = 0; i < 4; i++)
                for (int c = 0; c < 2; c++) vst1q_f32(a.score[i] + p + 4 * c, vfmaq_n_f32(vld1q_f32(bar + p + 4 * c), s[i][c], ROOT));
        }
        for (int i = 0; i < std::min(4, n - first); i++) {
            float* const s = a.score[i];
            F top = vld1q_f32(s), sum = vdupq_n_f32(0);
            for (int p = 4; p < SEEN; p += 4) top = vmaxq_f32(top, vld1q_f32(s + p));
            const F most = vdupq_n_f32(vmaxvq_f32(top));
            bool some[SEEN / 4]; // most words count for nothing
            for (int p = 0; p < SEEN; p += 4) {
                const F v = power(vsubq_f32(vld1q_f32(s + p), most));
                vst1q_f32(s + p, v);
                sum = vaddq_f32(sum, v);
                some[p / 4] = vmaxvq_f32(v) > 1e-4f;
            }
            const float by = 1 / vaddvq_f32(sum);
            const int row = (first + i) / group, head = j * group + (first + i) % group;
            float* const to = o.mixed + row * A + head * K;
            for (int d = 0; d < K; d += 16) {
                F t[4];
                for (F& v : t) v = vdupq_n_f32(0);
                for (int p = 0; p < SEEN; p += 4) {
                    if (!some[p / 4]) continue;
                    const float* const v = a.value + p * K + d;
                    const F w0 = vdupq_n_f32(s[p]), w1 = vdupq_n_f32(s[p + 1]), w2 = vdupq_n_f32(s[p + 2]), w3 = vdupq_n_f32(s[p + 3]);
                    UNROLL
                    for (int c = 0; c < 4; c++) {
                        t[c] = vfmaq_f32(t[c], vld1q_f32(v + 4 * c), w0);
                        t[c] = vfmaq_f32(t[c], vld1q_f32(v + K + 4 * c), w1);
                        t[c] = vfmaq_f32(t[c], vld1q_f32(v + 2 * K + 4 * c), w2);
                        t[c] = vfmaq_f32(t[c], vld1q_f32(v + 3 * K + 4 * c), w3);
                    }
                }
                for (int c = 0; c < 4; c++) vst1q_f32(to + d + 4 * c, vmulq_n_f32(t[c], by));
            }
        }
    }
}

// Every row times its share, and the one before it times its own. share: the usual ones [2][dim]. own [rows][stride 4 dim / group]: for the
// groups of a row, what is added to the first and to the second. to can be from.
void Flare::blend(const float* from, const float* share, const float* own, int rows, float* to, bool add) const {
    const int D = h.dim, G = D / more.group, W = 4 * G;
    for (int r = rows; r--;) {
        const float *const x = from + r * D, *const z = r ? x - D : nullptr;
        for (int g = 0; g < G; g++) {
            const F a = vdupq_n_f32(own[r * W + g]), b = vdupq_n_f32(own[r * W + G + g]);
            for (int d = g * more.group; d < (g + 1) * more.group; d += 4) {
                F v = vmulq_f32(vaddq_f32(vld1q_f32(share + d), a), vld1q_f32(x + d));
                if (z) v = vfmaq_f32(v, vaddq_f32(vld1q_f32(share + D + d), b), vld1q_f32(z + d));
                vst1q_f32(to + r * D + d, add ? vaddq_f32(vld1q_f32(to + r * D + d), v) : v);
            }
        }
    }
}

void Flare::follow(const float* state, int64_t last, int n, float cap, uint32_t* id, float* score) const {
    const int N = more.rank;
    thread_local std::vector<int8_t> code;
    code.resize(size_t(h.dim) * 2);
    alignas(16) float g[1024];
    float scale[2];
    digits(state, nullptr, h.dim, gate.fit, 0, code.data(), scale);
    const int8_t* const x = code.data();
    for (int p = 0; p < N / OUTS; p++) multiply(gate, p, &x, scale, 1, g + p * OUTS, OUTS, false);
    for (int i = 0; i < N; i++) g[i] *= float(before.number[last * N + i]) * before.scale[last];
    std::vector<std::pair<float, uint32_t>> all;
    for (int k = 0; k < n; k++) {
        const int8_t* const w = after.number + int64_t(id[k]) * N;
        float sum = 0;
        for (int i = 0; i < N; i++) sum += g[i] * float(w[i]);
        const float s = cap > 0 ? std::atanh(std::clamp(score[k] / cap, -.999999f, .999999f)) * cap : score[k];
        all.push_back({s * more.raw + sum * after.scale[id[k]], id[k]});
    }
    std::stable_sort(all.begin(), all.end(), [](const auto& a, const auto& b) { return a.first > b.first; });
    for (int k = 0; k < n; k++) std::tie(score[k], id[k]) = all[size_t(k)];
}

void Flare::guess(Pool& pool, const Past& past, int at, const float* word, int count, float* out) const {
    const int K = more.head, D = h.dim, A = h.heads * K, Q = A + 2 * h.kv * K, M = h.hidden, W = chained() ? 4 * D / more.group : 0;
    const int skip = 1 - more.next, n = count + skip; // the first place that guesses, and all places
    need(count > 0 && count <= words(), "it does not guess so many words at once");
    thread_local Desk o;
    o.space.share([&](auto next) {
        next(o.x, size_t(n) * size_t(D));
        next(o.y, size_t(n) * size_t(Q));
        next(o.mixed, size_t(n) * size_t(A));
        next(o.units, size_t(n) * size_t(M));
        next(o.code, size_t(n + 1) * size_t(std::max({D, A, M})) / 4);
        next(o.side, W ? size_t(n) * size_t(D) : 0);
        next(o.own, size_t(n) * size_t(W));
    });
    if (W)
        for (int d = 0; d < D; d++) o.x[spot[d]] = word[d] * more.first;
    else
        std::copy_n(word, D, o.x);
    for (int r = 1; r < n; r++) std::copy_n(empty, D, o.x + r * D);
    alignas(16) float turned[FlareFile::PLACES * 128], bar[SLOTS + FlareFile::PLACES], scale[FlareFile::PLACES];
    for (int r = 0; r < n; r++) turn(at + r, turned + r * K);
    constexpr float NEVER = -std::numeric_limits<float>::infinity();
    for (int i = 0; i < SLOTS; i++) bar[i] = past.where[i] >= 0 && past.where[i] < at ? 0 : NEVER;
    for (int i = 0; i < FlareFile::PLACES; i++) bar[SLOTS + i] = i < n ? 0 : NEVER;
    const int8_t* x[FlareFile::PLACES / 2];
    const auto send = [&](const float* from, const Product& p, bool size) { // size: they are divided by theirs
        for (int r = 0; r < n; r += 2) {
            int8_t* const to = o.code + size_t(r) * size_t(p.inputs);
            digits(from + r * p.inputs, r + 1 < n ? from + (r + 1) * p.inputs : nullptr, p.inputs, p.fit, size ? more.eps : 0, to, scale + r);
            x[r / 2] = to;
        }
    };
    const auto each = [&](int panels, const auto& f) { pool.run(panels, [&](int p, int) { f(p); }, true); };
    // Files of the second kind: the inputs of the heads or of the hidden units, and what they give, are mixed before they go on.
    const auto enter = [&](const Layer& f, int part) {
        for (int r = 0; r < n; r++) even(o.x + r * D, f.size[part], D, more.eps, o.side + r * D);
        send(o.side, f.p[OWN + part], false);
        each(W / OUTS, [&, to = o.own](int p) { multiply(f.p[OWN + part], p, x, scale, n, to + p * OUTS, size_t(W), false); });
        blend(o.side, f.share[part], o.own, n, o.side, false);
    };
    const auto leave = [&](const Layer& f, int part) { blend(o.side, f.share[part] + 2 * D, o.own + W / 2, n, o.x, true); };
    for (int l = 0; l < h.layers; l++) {
        const Layer& f = layer[size_t(l)];
        if (W) enter(f, 0);
        send(W ? o.side : o.x, f.p[HEADS], !W);
        each(Q / OUTS, [&, y = o.y](int p) { multiply(f.p[HEADS], p, x, scale, n, y + p * OUTS, size_t(Q), false); });
        pool.run(2 * h.kv, [&, desk = &o](int i, int) {
            if (K == 64)
                look<64>(past, f, l, i / 2, i % 2, bar, turned, n, *desk);
            else
                look<128>(past, f, l, i / 2, i % 2, bar, turned, n, *desk);
        });
        send(o.mixed, f.p[JOIN], false);
        each(D / OUTS, [&, to = W ? o.side : o.x](int p) { multiply(f.p[JOIN], p, x, scale, n, to + p * OUTS, size_t(D), !W); });
        if (W) leave(f, 0), enter(f, 1);
        send(W ? o.side : o.x, f.p[GATES], !W);
        // 16 gates, then the 16 numbers that they are for.
        each(M / OUTS, [&, to = o.units](int p) {
            alignas(16) float g[FlareFile::PLACES * 2 * OUTS];
            multiply(f.p[GATES], 2 * p, x, scale, n, g, 2 * OUTS, false);
            multiply(f.p[GATES], 2 * p + 1, x, scale, n, g + OUTS, 2 * OUTS, false);
            for (int r = 0; r < n; r++)
                for (int i = 0; i < OUTS; i += 4) {
                    const F v = vld1q_f32(g + r * 2 * OUTS + i);
                    vst1q_f32(to + r * M + p * OUTS + i, vmulq_f32(vmulq_f32(v, sigmoid(v)), vld1q_f32(g + r * 2 * OUTS + OUTS + i)));
                }
        });
        send(o.units, f.p[DOWN], false);
        each(D / OUTS, [&, to = W ? o.side : o.x](int p) { multiply(f.p[DOWN], p, x, scale, n, to + p * OUTS, size_t(D), !W); });
        if (W) leave(f, 1);
    }
    for (int r = skip; r < n; r++) {
        float *const to = out + (r - skip) * D, *const v = W ? o.side : to;
        even(o.x + r * D, end, D, more.eps, v);
        for (int d = 0; W && d < D; d++) to[d] = v[spot[d]];
    }
}
} // namespace zd
