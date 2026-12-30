#include "sieve.hpp"
#include "experts.hpp"
#include "model.hpp"
#include "sha.hpp"
#include <cmath>
#include <cstring>
#include <fcntl.h>
#include <sys/stat.h>
using namespace zd;

namespace {
constexpr const char* DAMAGED = "the file with the rough copy of the token table is damaged";
constexpr float NEVER = -std::numeric_limits<float>::infinity();
constexpr int LINES = 16;

float dot(const float* a, const float* b, size_t n) {
    F s[4] = {vdupq_n_f32(0), vdupq_n_f32(0), vdupq_n_f32(0), vdupq_n_f32(0)};
    for (size_t i = 0; i < n; i += 16)
        for (size_t j = 0; j < 4; j++) s[j] = vfmaq_f32(s[j], vld1q_f32(a + i + 4 * j), vld1q_f32(b + i + 4 * j));
    return vaddvq_f32(vaddq_f32(vaddq_f32(s[0], s[1]), vaddq_f32(s[2], s[3])));
}

struct Pick {
    float score;
    uint32_t word;

    bool operator<(const Pick& o) const { return score != o.score ? score > o.score : word < o.word; } // the best one first
};

// The best words so far: those that can still be close enough to one of them, and k in any case.
class Picks {
public:
    void reset(size_t least, float room) {
        k = least;
        margin = room;
        top = bar = NEVER;
        v.clear();
        low.clear();
    }

    // The scores of 32 words, and what the best of them has for sure. most: the same of all threads so far. Without it, one that has
    // only rare words would keep nearly all.
    void add(const float* s, float sure, uint32_t first, std::atomic<float>& most) {
        float other = most.load(std::memory_order_relaxed);
        while (sure > other && !most.compare_exchange_weak(other, sure, std::memory_order_relaxed)) {}
        rise(std::max(sure, other));
        F best = vdupq_n_f32(NEVER);
        for (int i = 0; i < R; i += 4) best = vmaxq_f32(best, vld1q_f32(s + i));
        if (!(vmaxvq_f32(best) >= bar)) return;
        for (int i = 0; i < R; i++) add({s[i], first + uint32_t(i)}, sure);
    }

    void add(const Pick& p, float sure) {
        if (!(p.score >= bar)) return;
        v.push_back(p);
        count(p.score);
        rise(sure);
    }

    // What several others have found together.
    void join(const Picks* o, int n, int step) {
        for (int i = 0; i < n; i++) {
            for (float x : o[i * step].low) count(x);
            rise(o[i * step].top);
        }
        for (int i = 0; i < n; i++)
            for (const Pick& p : o[i * step].v)
                if (p.score >= bar) v.push_back(p);
    }

    // Only the best n, and only those that the others do not make superfluous.
    void trim(size_t n) {
        std::erase_if(v, [&](const Pick& p) { return !(p.score >= bar); });
        if (v.size() <= n) return;
        std::nth_element(v.begin(), v.begin() + ptrdiff_t(n), v.end());
        v.resize(n);
    }

    std::vector<Pick> v;

private:
    void rise(float x) {
        top = std::max(top, x);
        if (low.size() == k) bar = std::min(low.front(), top - margin);
    }

    void count(float x) {
        const auto more = [](float a, float b) { return a > b; };
        if (low.size() == k) {
            if (!(x > low.front())) return;
            std::pop_heap(low.begin(), low.end(), more);
            low.pop_back();
        }
        low.push_back(x);
        std::push_heap(low.begin(), low.end(), more);
    }

    std::vector<float> low; // a heap of the k best scores
    size_t k = 0;
    float margin = 0, top = NEVER, bar = NEVER;
};
} // namespace

// What a state gives for every centre, and more.
struct Sieve::State {
    std::vector<float> full[SieveFile::LOOKS]; // [groups][16]
    std::vector<uint8_t> small;                // the first of them in bytes: (x - the least of the group) / step
    float low, step;                           // the sum of the least ones
    float line[LINES], unit[2];
    alignas(16) int8_t digit[2][LINES];        // line = unit[0] * digit[0] + unit[1] * digit[1], nearly
    float size;                                // of the rest of the state
};

Sieve::Sieve(const char* path, const zd_model& m, Pool& pool) {
    struct Handle {
        int f;
        ~Handle() {
            if (f >= 0) close(f);
        }
    } f{open(path, O_RDONLY | O_CLOEXEC)};
    need(f.f >= 0, "cannot open the file with the rough copy of the token table");
    struct stat s;
    std::vector<uint8_t> head(SieveFile::HEAD);
    need(!fstat(f.f, &s) && s.st_size > SieveFile::HEAD, "this is not a rough copy of a token table");
    transfer(f.f, false, head.data(), head.size(), 0, "cannot read the rough copy of the token table");
    std::memcpy(&h, head.data(), sizeof h);
    need(!std::memcmp(h.magic, "ZDSIEVE1", 8), "this is not a rough copy of a token table");
    std::memset(head.data() + offsetof(SieveFile, digest), 0, sizeof h.digest);
    uint8_t digest[32];
    Sha sum;
    sum.add(head.data(), head.size());
    sum.end(digest);
    need(!std::memcmp(digest, h.digest, 32) && h.bytes == s.st_size, DAMAGED);
    limits = USUAL;
    if (h.rule) {
        std::copy_n(h.allow, SieveFile::LOOKS, limits.allow);
        std::copy_n(h.margin, SieveFile::LOOKS, limits.margin);
        std::copy_n(h.most, SieveFile::LOOKS, limits.most);
    }
    need(m.compact && !m.guide && !std::memcmp(h.model, m.h.digest, 32) && h.dim == m.h.dim && h.words == m.h.vocab,
         "this rough copy of a token table belongs to another model");
    const auto inside = [&](int64_t place, int64_t bytes) { return place % 64 == 0 && place >= SieveFile::HEAD && place <= h.bytes && bytes <= h.bytes - place; };
    const int64_t D = h.dim, V = h.words;
    need((h.rule == 0 || h.rule == 1) && h.lines == LINES && D % 16 == 0 && V % R == 0 && inside(h.aim, LINES * D * 4) && inside(h.back, LINES * D * 4) && inside(h.fit, D * 4), DAMAGED);
    for (int i = 0; i < SieveFile::LOOKS; i++) {
        int64_t numbers = 0, codes = 0;
        for (int j = 0; j < SieveFile::KINDS; j++) {
            need(h.groups[i][j] >= 0 && h.groups[i][j] <= D, DAMAGED);
            numbers += int64_t(h.groups[i][j]) * SieveFile::GROUP[j];
            codes += h.groups[i][j];
        }
        need(numbers <= D && codes > 0 && codes <= 1024 && codes % 2 == 0 && inside(h.order[i], D * 2) && inside(h.centre[i], numbers * 64) && inside(h.scale[i], V * 2) &&
                 inside(h.miss[i], V * 2) && inside(h.code[i], V * (i ? 0 : LINES) + V * codes / 2) && h.most[i] >= MOST && h.most[i] <= 1 << 16 &&
                 h.margin[i] > 0 && h.allow[i] >= 0,
             DAMAGED);
    }
    void* const p = mmap(nullptr, size_t(h.bytes), PROT_READ, MAP_SHARED, f.f, 0);
    need(p != MAP_FAILED, "cannot read the rough copy of the token table");
    base = static_cast<const uint8_t*>(p);
    std::atomic<bool> good{true};
    const uint32_t* const checks = reinterpret_cast<const uint32_t*>(base + SieveFile::CHECKS);
    const int64_t rest = h.bytes - SieveFile::HEAD, pieces = (rest + SieveFile::PIECE - 1) / SieveFile::PIECE;
    if (pieces > (SieveFile::HEAD - SieveFile::CHECKS) / 4) good = false;
    if (good)
        pool.run(int(pieces), [&](int i, int) {
            const int64_t from = int64_t(i) * SieveFile::PIECE;
            if (checksum(base + SieveFile::HEAD + from, size_t(std::min<int64_t>(SieveFile::PIECE, rest - from))) != checks[i]) good = false;
        });
    for (int i = 0; good && i < SieveFile::LOOKS; i++)
        for (int64_t j = 0; j < D; j++)
            if (at<uint16_t>(h.order[i])[j] >= D) good = false;
    if (!good) munmap(p, size_t(h.bytes));
    need(good, DAMAGED);
}

Sieve::~Sieve() { munmap(const_cast<uint8_t*>(base), size_t(h.bytes)); }

int Sieve::count(int look) const {
    int n = 0;
    for (int x : h.groups[look]) n += x;
    return n;
}

size_t Sieve::panel() const { return size_t(R * LINES + 16 * count(0)); }

std::unique_ptr<const Narrow> Sieve::narrow(Pool& pool, std::vector<uint32_t> words, float small) const {
    // The rough scores of its states are less exact, because the file was made for those of the model. Measured with the scout of
    // Qwen4-35B-A3B: with these limits the best word is there in 713 of 714 cases, with half of them in 698.
    static constexpr float MARGIN = 9;
    static constexpr int WORDS[] = {8192, 128};
    const size_t n = words.size(), size = panel(), groups = size_t(count(0));
    if (!n || n % R || !(small > 0)) return nullptr;
    auto o = std::make_unique<Narrow>();
    o->word = std::move(words);
    o->scale.resize(n);
    o->miss.resize(n);
    o->code = Map(n / R * size);
    o->limits = {{2, 1}, {MARGIN / small, MARGIN / small}, {WORDS[0], WORDS[1]}, false};
    const float16_t *const scale = at<float16_t>(h.scale[0]), *const miss = at<float16_t>(h.miss[0]);
    pool.run(int(n / R), [&](int p, int) {
        uint8_t* const to = o->code.p + size_t(p) * size;
        for (size_t i = 0; i < R; i++) {
            const size_t j = size_t(p) * R + i, w = o->word[j], c = w % R;
            const uint8_t* const from = at<uint8_t>(h.code[0]) + w / R * size;
            o->scale[j] = scale[w];
            o->miss[j] = miss[w];
            for (size_t k = 0; k < LINES / 4; k++) std::memcpy(to + (k * R + i) * 4, from + (k * R + c) * 4, 4);
            const uint8_t* const a = from + R * LINES + c % 16;
            uint8_t* const b = to + R * LINES + i % 16;
            for (size_t g = 0; g < groups; g++) {
                const int x = c < 16 ? a[g * 16] & 15 : a[g * 16] >> 4;
                b[g * 16] = uint8_t(b[g * 16] | (i < 16 ? x : x << 4));
            }
        }
    });
    return o;
}

void Sieve::prepare(const float* x, State& s) const {
    const size_t D = size_t(h.dim);
    const float *aim = at<float>(h.aim), *back = at<float>(h.back), *fit = at<float>(h.fit);
    for (size_t k = 0; k < LINES; k++) s.line[k] = dot(x, aim + k * D, D);
    alignas(16) float y[8192], z[8192];
    for (size_t i = 0; i < D; i += 4) {
        F v = vld1q_f32(x + i);
        for (size_t k = 0; k < LINES; k++) v = vfmsq_n_f32(v, vld1q_f32(back + k * D + i), s.line[k]);
        vst1q_f32(y + i, vmulq_f32(v, vld1q_f32(fit + i)));
    }
    s.size = std::sqrt(dot(y, y, D));
    float left[LINES];
    std::copy_n(s.line, LINES, left);
    for (int i = 0; i < 2; i++) {
        float peak = 0;
        for (float v : left) peak = std::max(peak, std::fabs(v));
        s.unit[i] = peak > 0 ? peak / 127 : 1;
        for (int k = 0; k < LINES; k++) {
            const float d = std::clamp(std::nearbyint(left[k] / s.unit[i]), -127.f, 127.f);
            s.digit[i][k] = int8_t(d);
            left[k] -= d * s.unit[i];
        }
    }
    for (int look = 0; look < SieveFile::LOOKS; look++) {
        s.full[look].resize(size_t(count(look)) * 16);
        const uint16_t* const order = at<uint16_t>(h.order[look]);
        for (size_t i = 0; i < D; i++) z[i] = y[order[i]];
        const float *c = at<float>(h.centre[look]), *v = z;
        float* out = s.full[look].data();
        for (int kind = 0; kind < SieveFile::KINDS; kind++)
            for (int g = 0; g < h.groups[look][kind]; g++, out += 16) {
                F t[4] = {vdupq_n_f32(0), vdupq_n_f32(0), vdupq_n_f32(0), vdupq_n_f32(0)};
                for (int e = 0; e < SieveFile::GROUP[kind]; e++, c += 16, v++)
                    for (int j = 0; j < 4; j++) t[j] = vfmaq_n_f32(t[j], vld1q_f32(c + 4 * j), *v);
                for (int j = 0; j < 4; j++) vst1q_f32(out + 4 * j, t[j]);
            }
    }
    const size_t G = size_t(count(0));
    const float* const t = s.full[0].data();
    float least[1024], widest = 0, sum = 0;
    s.low = 0;
    for (size_t g = 0; g < G; g++) {
        const auto [a, b] = std::minmax_element(t + 16 * g, t + 16 * g + 16);
        least[g] = *a;
        s.low += *a;
        widest = std::max(widest, *b - *a);
        sum += *b - *a;
    }
    // Every one fits into a byte, and all together into two.
    s.step = std::max({widest / 255, sum / float(65535 - G), std::numeric_limits<float>::min()});
    s.small.resize(G * 16);
    for (size_t i = 0; i < G * 16; i++) s.small[i] = uint8_t(std::min(std::nearbyint((t[i] - least[i / 16]) / s.step), 255.f));
}

// The scores of the 32 words of a panel for some states, after the first look: out [N][32].
template <int N> void Sieve::scan(const State* const* s, const First& t4, const Limits& a, int number, float* out, float* sure) const {
    const int G = count(0);
    const uint8_t* p = t4.code + size_t(number) * panel();
    int32x4_t line[N][2][8];
    for (auto& i : line)
        for (auto& j : i)
            for (auto& v : j) v = vdupq_n_s32(0);
    for (int k = 0; k < LINES / 4; k++)
        for (int g = 0; g < 8; g++, p += 16) {
            const int8x16_t w = vld1q_s8(reinterpret_cast<const int8_t*>(p));
            for (int r = 0; r < N; r++)
                for (int d = 0; d < 2; d++)
                    line[r][d][g] = vdotq_s32(line[r][d][g], w, vreinterpretq_s8_s32(vld1q_dup_s32(reinterpret_cast<const int32_t*>(s[r]->digit[d]) + k)));
        }
    uint16x8_t sum[N][4];
    for (auto& i : sum)
        for (auto& v : i) v = vdupq_n_u16(0);
    const uint8x16_t low = vdupq_n_u8(15);
    for (int g = 0; g < G; g++, p += 16) {
        const uint8x16_t v = vld1q_u8(p), one = vandq_u8(v, low), two = vshrq_n_u8(v, 4);
        UNROLL
        for (int r = 0; r < N; r++) {
            const uint8x16_t t = vld1q_u8(s[r]->small.data() + 16 * g), x = vqtbl1q_u8(t, one), y = vqtbl1q_u8(t, two);
            sum[r][0] = vaddw_u8(sum[r][0], vget_low_u8(x));
            sum[r][1] = vaddw_high_u8(sum[r][1], x);
            sum[r][2] = vaddw_u8(sum[r][2], vget_low_u8(y));
            sum[r][3] = vaddw_high_u8(sum[r][3], y);
        }
    }
    const float16_t *scale = t4.scale + number * R, *miss = t4.miss + number * R;
    F best[N];
    for (F& v : best) v = vdupq_n_f32(NEVER);
    for (int g = 0; g < 8; g++) {
        const F c = load(scale + 4 * g), e = load(miss + 4 * g);
        for (int r = 0; r < N; r++) {
            const uint16x8_t w = sum[r][g / 2];
            const F v = vcvtq_f32_u32(g % 2 ? vmovl_high_u16(w) : vmovl_u16(vget_low_u16(w)));
            F o = vmulq_f32(vfmaq_n_f32(vdupq_n_f32(s[r]->low), v, s[r]->step), c);
            o = vfmaq_n_f32(o, vcvtq_f32_s32(line[r][0][g]), s[r]->unit[0]);
            o = vfmaq_n_f32(o, vcvtq_f32_s32(line[r][1][g]), s[r]->unit[1]);
            const F more = vmulq_n_f32(e, a.allow[0] * s[r]->size), most = vaddq_f32(o, more);
            vst1q_f32(out + r * R + 4 * g, most);
            best[r] = vmaxq_f32(best[r], a.sure ? vsubq_f32(o, more) : most);
        }
    }
    for (int r = 0; r < N; r++) sure[r] = vmaxvq_f32(best[r]);
}

// The score of a word after the second look, from that after the first one.
float Sieve::second(const State& s, const Limits& a, const uint32_t word, float score, float& sure) const {
    const uint8_t* const p = at<uint8_t>(h.code[0]) + size_t(word / R) * panel() + 4 * (word % R);
    float line = 0;
    for (int k = 0; k < LINES; k++) line += s.line[k] * float(int8_t(p[k / 4 * 4 * R + k % 4]));
    const auto number = [&](int64_t place) { return float(at<float16_t>(place)[word]); };
    const float first = (score - a.allow[0] * s.size * number(h.miss[0]) - line) / number(h.scale[0]);
    const int G = count(1);
    const uint8_t* c = at<uint8_t>(h.code[1]) + size_t(word) * size_t(G / 2);
    const float* t = s.full[1].data();
    float sum[4] = {};
    int g = 0;
    for (; g + 4 <= G; g += 4, c += 2, t += 64) {
        sum[0] += t[c[0] & 15];
        sum[1] += t[16 + (c[0] >> 4)];
        sum[2] += t[32 + (c[1] & 15)];
        sum[3] += t[48 + (c[1] >> 4)];
    }
    if (g < G) {
        sum[0] += t[*c & 15];
        sum[1] += t[16 + (*c >> 4)];
    }
    const float likely = number(h.scale[1]) * (first + (sum[0] + sum[1] + (sum[2] + sum[3]))) + line, more = a.allow[1] * s.size * number(h.miss[1]);
    sure = a.sure ? likely - more : likely + more;
    return likely + more;
}

bool Sieve::find(Pool& pool, const float* x, int rows, int k, std::vector<uint32_t>* words, const Narrow* only) const {
    thread_local std::vector<State> own;
    thread_local std::vector<Picks> picks; // of every thread and state, then for every state together
    const First first = only ? First{only->code.p, only->scale.data(), only->miss.data(), int(only->word.size()) / R}
                             : First{at<uint8_t>(h.code[0]), at<float16_t>(h.scale[0]), at<float16_t>(h.miss[0]), h.words / R};
    const Limits& limit = only ? only->limits : limits;
    const int T = pool.size(), panels = first.panels;
    if (own.size() < size_t(rows)) own.resize(size_t(rows));
    if (picks.size() < size_t((T + 1) * rows)) picks.resize(size_t((T + 1) * rows));
    State* const state = own.data();
    Picks* const found = picks.data();
    pool.run(rows, [&](int r, int) { prepare(x + size_t(r) * size_t(h.dim), state[r]); });
    for (int r = 0; r < rows; r++)
        if (!std::isfinite(state[r].size) || !std::isfinite(state[r].step) || !std::isfinite(state[r].low)) return false;
    for (int i = 0; i < (T + 1) * rows; i++) found[i].reset(size_t(k), limit.margin[0]);
    std::atomic<float> top[ROWS];
    for (auto& t : top) t = NEVER;
    pool.run((panels + PANELS - 1) / PANELS, [&](int part, int id) {
        alignas(16) float score[ABREAST * R], sure[ABREAST];
        const State* s[ABREAST];
        for (int r = 0; r < rows; r += ABREAST) {
            const int n = std::min(ABREAST, rows - r);
            for (int i = 0; i < n; i++) s[i] = state + r + i;
            for (int p = part * PANELS; p < std::min(panels, (part + 1) * PANELS); p++) {
                if (n == 1)
                    scan<1>(s, first, limit, p, score, sure);
                else if (n == 2)
                    scan<2>(s, first, limit, p, score, sure);
                else if (n == 3)
                    scan<3>(s, first, limit, p, score, sure);
                else
                    scan<4>(s, first, limit, p, score, sure);
                for (int i = 0; i < n; i++) found[(id + 1) * rows + r + i].add(score + i * R, sure[i], uint32_t(p * R), top[r + i]);
            }
        }
    }, true);
    struct Item {
        int row;
        Pick p;
        float sure;
    };
    thread_local std::vector<Item> all;
    all.clear();
    for (int r = 0; r < rows; r++) {
        Picks& o = found[r];
        o.join(found + rows + r, T, rows);
        o.trim(size_t(limit.most[0]));
        if (o.v.size() < size_t(k)) return false;
        for (const Pick& p : o.v) all.push_back({r, p, 0});
        o.reset(size_t(k), limit.margin[1]);
    }
    Item* const item = all.data();
    const int n = int(all.size()), blocks = (n + 31) / 32;
    pool.run(blocks, [&](int b, int) {
        for (int i = b * 32; i < std::min(n, (b + 1) * 32); i++) {
            Pick& p = item[i].p;
            p.score = second(state[item[i].row], limit, only ? only->word[p.word] : p.word, p.score, item[i].sure);
        }
    }, true);
    for (int i = 0; i < n; i++) found[item[i].row].add(item[i].p, item[i].sure);
    for (int r = 0; r < rows; r++) {
        found[r].trim(size_t(limit.most[1]));
        if (found[r].v.size() < size_t(k)) return false; // some scores are not numbers
        words[r].clear();
        for (const Pick& p : found[r].v) words[r].push_back(p.word);
    }
    return true;
}
