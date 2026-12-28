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
constexpr float EPS = 1e-5f;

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
// of that for the codes, see pairs(). size: they are divided by their size, too.
void digits(const float* a, const float* b, int n, const float* fit, bool size, int8_t* to, float* scale) {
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
        scale[r] = most / (127 * 16) / (size ? std::sqrt(squares(row[r], n) / float(n) + EPS) : 1.f);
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

// x divided by its size, times w, and turned. o in 32 pairs: first their first numbers, then the others.
void even(const float* x, const float* w, float* o) {
    const float by = 1 / std::sqrt(squares(x, Flare::HD) / Flare::HD + EPS);
    for (int i = 0; i < Flare::HD; i += 4) vst1q_f32(o + i, vmulq_n_f32(vmulq_f32(vld1q_f32(x + i), vld1q_f32(w + i)), by));
}

void rotate(float* x, const float* t) { // t: 32 cosines, 32 sines
    for (int i = 0; i < Flare::HD / 2; i += 4) {
        const F a = vld1q_f32(x + i), b = vld1q_f32(x + 32 + i), c = vld1q_f32(t + i), s = vld1q_f32(t + 32 + i);
        vst1q_f32(x + i, vfmsq_f32(vmulq_f32(a, c), b, s));
        vst1q_f32(x + 32 + i, vfmaq_f32(vmulq_f32(b, c), a, s));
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

// What a guess works with: the states of the places, their queries keys and values, what they have seen, their hidden units, and codes.
struct Flare::Desk {
    Space space;
    float *x, *y, *mixed, *units;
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
    const bool good = f >= 0 && pread(f, magic, 8, 0) == 8 && !std::memcmp(magic, "ZDFLARE1", 8);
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
    need(!std::memcmp(h.magic, "ZDFLARE1", 8), "this file does not guess words");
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
    void* const p = mmap(nullptr, size_t(h.bytes), PROT_READ, MAP_SHARED, f.f, 0);
    need(p != MAP_FAILED, UNREAD);
    base = static_cast<const uint8_t*>(p);
    std::atomic<bool> good{true};
    const uint32_t* const checks = reinterpret_cast<const uint32_t*>(base + FlareFile::CHECKS);
    const int64_t rest = h.bytes - FlareFile::HEAD, pieces = (rest + FlareFile::PIECE - 1) / FlareFile::PIECE;
    if (pieces > (FlareFile::HEAD - FlareFile::CHECKS) / 4) good = false;
    if (good)
        pool.run(int(pieces), [&](int i, int) {
            const int64_t from = int64_t(i) * FlareFile::PIECE;
            if (checksum(base + FlareFile::HEAD + from, size_t(std::min<int64_t>(FlareFile::PIECE, rest - from))) != checks[i]) good = false;
        });
    int64_t at = FlareFile::HEAD;
    const auto next = [&]<class T>(const T*& to, int64_t n) {
        to = reinterpret_cast<const T*>(base + at);
        at += (n * int64_t(sizeof(T)) + 63) / 64 * 64;
    };
    next(empty, h.dim);
    next(mix, h.layers * h.states);
    next(speed, HD / 2);
    next(end, h.dim);
    next(hello, FIRST);
    next(greeting, FIRST * int64_t(record()));
    const int own = 2 * h.kv * HD, all = h.heads * HD;
    for (int l = 0; l < h.layers; l++) {
        Layer o;
        next(o.ask, HD);
        next(o.key, HD);
        const int size[PRODUCTS][2] = {{h.dim, own}, {h.dim, all + own}, {all, h.dim}, {h.dim, 2 * h.hidden}, {h.hidden, h.dim}};
        for (int i = 0; i < PRODUCTS; i++) {
            Product& q = o.p[i];
            q.inputs = size[i][0];
            q.outputs = size[i][1];
            next(q.fit, q.inputs);
            next(q.step, q.outputs);
            next(q.bias, q.outputs);
            next(q.code, int64_t(q.inputs) * q.outputs / 2);
        }
        layer.push_back(o);
    }
    good = good && at == (h.bytes + 63) / 64 * 64;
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
    for (int i = 0; i < HD / 2; i++) {
        const double a = double(position) * speed[i];
        o[i] = float(std::cos(a)) * h.swell;
        o[HD / 2 + i] = float(std::sin(a)) * h.swell;
    }
}

void Flare::learn(Pool& pool, const float16_t* states, const int* position, int rows, float16_t* records) const {
    const int D = h.dim, L = h.layers, T = h.states, own = 2 * h.kv * HD, panels = own / OUTS;
    static constexpr int TAKE = 8; // panels, and words, that a thread takes at once
    thread_local Space space;
    const size_t most = size_t(std::min(rows, ABOUT) + 1) / 2 * 2;
    int8_t* code = nullptr;
    float *scale = nullptr, *out = nullptr, *turned = nullptr;
    space.share([&](auto next) {
        next(code, size_t(L) * most * size_t(D) / 4);
        next(scale, size_t(L) * most);
        next(out, size_t(L) * most * size_t(own));
        next(turned, most * HD);
    });
    for (int from = 0; from < rows; from += ABOUT) {
        const int c = std::min(ABOUT, rows - from), parts = (c + TAKE - 1) / TAKE;
        for (int r = 0; r < c; r++) turn(position[from + r], turned + r * HD);
        pool.run(L * parts, [&](int i, int) {
            const int l = i / parts, first = i % parts * TAKE;
            alignas(16) float x[2][8192];
            for (int r = first; r < std::min(c, first + TAKE); r += 2) {
                const int n = std::min(2, c - r);
                for (int k = 0; k < n; k++) {
                    const float16_t* const s = states + size_t(from + r + k) * size_t(T) * size_t(D);
                    for (int d = 0; d < D; d += 4) {
                        F v = vdupq_n_f32(0);
                        for (int t = 0; t < T; t++) v = vfmaq_n_f32(v, load(s + t * D + d), mix[l * T + t]);
                        vst1q_f32(x[k] + d, v);
                    }
                }
                digits(x[0], n > 1 ? x[1] : nullptr, D, layer[size_t(l)].p[STATE].fit, true, code + (size_t(l) * most + size_t(r)) * size_t(D), scale + size_t(l) * most + r);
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
                for (int j = 0; j < h.kv; j++, to += 2 * HD) {
                    alignas(16) float key[HD];
                    even(y + j * HD, layer[size_t(l)].key, key);
                    rotate(key, turned + r * HD);
                    for (int d = 0; d < HD; d += 4) {
                        save(to + d, vld1q_f32(key + d));
                        save(to + HD + d, vld1q_f32(y + (h.kv + j) * HD + d));
                    }
                }
            }
        });
    }
}

void Flare::put(Past& past, int position, const float16_t* o) const {
    static_assert(SLOTS % 8 == 0);
    constexpr size_t ONE = size_t(SLOTS) * HD;
    if (!past.all.n) past.all = Map(size_t(h.layers) * size_t(h.kv) * 2 * ONE * sizeof(float16_t));
    float16_t* to = reinterpret_cast<float16_t*>(past.all.p);
    const int s = Past::slot(position);
    for (int i = 0; i < h.layers * h.kv; i++, o += 2 * HD, to += 2 * ONE) {
        float16_t* const key = to + s / 8 * 8 * HD + s % 8;
        for (int d = 0; d < HD; d++) key[d * 8] = o[d];
        std::copy_n(o + HD, HD, to + ONE + size_t(s) * HD);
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
void Flare::look(const Past& past, const Layer& f, int l, int j, int half, const float* bar, const float* turned, int rows, Desk& o) const {
    constexpr int SEEN = SLOTS + FlareFile::PLACES;
    constexpr size_t ONE = size_t(SLOTS) * HD;
    const int group = h.heads / h.kv, A = h.heads * HD, wide = A + 2 * h.kv * HD, all = rows * group, cut = (all + 7) / 8 * 4, n = half ? all : std::min(cut, all);
    struct Local {
        alignas(64) float key[SEEN * HD], value[SEEN * HD], query[HD * 64 * FlareFile::PLACES], score[4][SEEN];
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
    std::fill_n(own, 8 * HD, 0.f);
    for (int r = 0; r < rows; r++) {
        const float* const y = o.y + r * wide;
        alignas(16) float v[HD];
        even(y + A + j * HD, f.key, v);
        rotate(v, turned + r * HD);
        for (int d = 0; d < HD; d++) own[d * 8 + r] = v[d];
        std::copy_n(y + A + (h.kv + j) * HD, HD, a.value + ONE + size_t(r) * HD);
    }
    // Queries, four side by side.
    for (int i = half * cut; i < n; i++) {
        alignas(16) float v[HD];
        even(o.y + i / group * wide + (j * group + i % group) * HD, f.ask, v);
        rotate(v, turned + i / group * HD);
        for (int d = 0; d < HD; d++) a.query[(i / 4 * HD + d) * 4 + i % 4] = v[d];
    }
    constexpr float ROOT = 0.125f * 1.44269504f; // one by the root of HD, times the logarithm of e
    for (int first = half * cut; first < n; first += 4) {
        const float* const q = a.query + first * HD;
        for (int p = 0; p < SEEN; p += 8) {
            const float* const k = a.key + p * HD;
            F s[4][2];
            for (auto& v : s) v[0] = v[1] = vdupq_n_f32(0);
            for (int d = 0; d < HD; d++) {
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
            float* const to = o.mixed + row * A + head * HD;
            for (int d = 0; d < HD; d += 16) {
                F t[4];
                for (F& v : t) v = vdupq_n_f32(0);
                for (int p = 0; p < SEEN; p += 4) {
                    if (!some[p / 4]) continue;
                    const float* const v = a.value + p * HD + d;
                    const F w0 = vdupq_n_f32(s[p]), w1 = vdupq_n_f32(s[p + 1]), w2 = vdupq_n_f32(s[p + 2]), w3 = vdupq_n_f32(s[p + 3]);
                    UNROLL
                    for (int c = 0; c < 4; c++) {
                        t[c] = vfmaq_f32(t[c], vld1q_f32(v + 4 * c), w0);
                        t[c] = vfmaq_f32(t[c], vld1q_f32(v + HD + 4 * c), w1);
                        t[c] = vfmaq_f32(t[c], vld1q_f32(v + 2 * HD + 4 * c), w2);
                        t[c] = vfmaq_f32(t[c], vld1q_f32(v + 3 * HD + 4 * c), w3);
                    }
                }
                for (int c = 0; c < 4; c++) vst1q_f32(to + d + 4 * c, vmulq_n_f32(t[c], by));
            }
        }
    }
}

void Flare::guess(Pool& pool, const Past& past, int at, const float* word, int count, float* out) const {
    const int D = h.dim, A = h.heads * HD, Q = A + 2 * h.kv * HD, M = h.hidden, n = count + 1;
    need(count > 0 && n <= h.places, "it does not guess so many words at once");
    thread_local Desk o;
    o.space.share([&](auto next) {
        next(o.x, size_t(n) * size_t(D));
        next(o.y, size_t(n) * size_t(Q));
        next(o.mixed, size_t(n) * size_t(A));
        next(o.units, size_t(n) * size_t(M));
        next(o.code, size_t(n + 1) * size_t(std::max({D, A, M})) / 4);
    });
    std::copy_n(word, D, o.x);
    for (int r = 1; r < n; r++) std::copy_n(empty, D, o.x + r * D);
    alignas(16) float turned[FlareFile::PLACES * HD], bar[SLOTS + FlareFile::PLACES], scale[FlareFile::PLACES];
    for (int r = 0; r < n; r++) turn(at + r, turned + r * HD);
    constexpr float NEVER = -std::numeric_limits<float>::infinity();
    for (int i = 0; i < SLOTS; i++) bar[i] = past.where[i] >= 0 && past.where[i] < at ? 0 : NEVER;
    for (int i = 0; i < FlareFile::PLACES; i++) bar[SLOTS + i] = i < n ? 0 : NEVER;
    const int8_t* x[FlareFile::PLACES / 2];
    const auto send = [&](const float* from, const Product& p, bool size) {
        for (int r = 0; r < n; r += 2) {
            int8_t* const to = o.code + size_t(r) * size_t(p.inputs);
            digits(from + r * p.inputs, r + 1 < n ? from + (r + 1) * p.inputs : nullptr, p.inputs, p.fit, size, to, scale + r);
            x[r / 2] = to;
        }
    };
    const auto each = [&](int panels, const auto& f) { pool.run(panels, [&](int p, int) { f(p); }, true); };
    for (int l = 0; l < h.layers; l++) {
        const Layer& f = layer[size_t(l)];
        send(o.x, f.p[HEADS], true);
        each(Q / OUTS, [&, y = o.y](int p) { multiply(f.p[HEADS], p, x, scale, n, y + p * OUTS, size_t(Q), false); });
        pool.run(2 * h.kv, [&, desk = &o](int i, int) { look(past, f, l, i / 2, i % 2, bar, turned, n, *desk); });
        send(o.mixed, f.p[JOIN], false);
        each(D / OUTS, [&, to = o.x](int p) { multiply(f.p[JOIN], p, x, scale, n, to + p * OUTS, size_t(D), true); });
        send(o.x, f.p[GATES], true);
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
        each(D / OUTS, [&, to = o.x](int p) { multiply(f.p[DOWN], p, x, scale, n, to + p * OUTS, size_t(D), true); });
    }
    for (int r = 1; r < n; r++) {
        const float *const v = o.x + r * D, by = 1 / std::sqrt(squares(v, D) / float(D) + EPS);
        for (int d = 0; d < D; d += 4) vst1q_f32(out + (r - 1) * D + d, vmulq_n_f32(vmulq_f32(vld1q_f32(v + d), vld1q_f32(end + d)), by));
    }
}
} // namespace zd
