#include "sift.hpp"
#include "experts.hpp"
#include "guest.hpp"
#include "model.hpp"
#include "sha.hpp"
#include "sieve.hpp"
#include <algorithm>
#include <cmath>
#include <cstdio>
#include <cstring>
#include <fcntl.h>
#include <limits>
#include <numeric>
#include <unistd.h>
#ifdef __APPLE__
#include <pthread/qos.h>
#endif
using namespace zd;

namespace {
constexpr size_t LINES = 16, CODES = 16, BLOCK = 256; // directions of a state, codes of a group, and rows at a time
constexpr int SAMPLE = 4096, ROUNDS = 8, COMMON = 50000, SCAN = 192, SECOND = 192;
constexpr int GROUPS_OF[] = {2 * (SCAN - int(LINES)), 2 * SECOND};
constexpr float FAR = 65504;
constexpr int64_t SPACE = 64, WHOLE = 16384; // where the parts of the file begin

struct Stopped {};

// f(block) for some blocks, on several threads that leave the quick cores to others.
template <class Fn> void share(int threads, int blocks, const std::atomic<bool>& stop, Fn&& f) {
    std::atomic<int> next{0};
    const auto work = [&] {
#ifdef __APPLE__
        pthread_set_qos_class_self_np(QOS_CLASS_BACKGROUND, 0);
#endif
        for (int i; !stop && (i = next.fetch_add(1)) < blocks;) f(i);
    };
    std::vector<std::thread> more;
    for (int i = 1; i < std::min(threads, blocks); i++) more.emplace_back(work);
    work();
    for (auto& t : more) t.join();
    if (stop) throw Stopped();
}

float dot(const float* a, const float* b, size_t n) { // n: a multiple of 16
    F s[4] = {vdupq_n_f32(0), vdupq_n_f32(0), vdupq_n_f32(0), vdupq_n_f32(0)};
    for (size_t i = 0; i < n; i += 16)
        for (size_t j = 0; j < 4; j++) s[j] = vfmaq_f32(s[j], vld1q_f32(a + i + 4 * j), vld1q_f32(b + i + 4 * j));
    return vaddvq_f32(vaddq_f32(vaddq_f32(s[0], s[1]), vaddq_f32(s[2], s[3])));
}

void add(float* y, const float* x, float by, size_t n) { // n: a multiple of 4
    for (size_t i = 0; i < n; i += 4) vst1q_f32(y + i, vfmaq_n_f32(vld1q_f32(y + i), vld1q_f32(x + i), by));
}

// Which of 16 centres [numbers][16] is the nearest one for n rows, a multiple of 16. x: a column for every number of the group.
void nearest(const float* const* x, size_t numbers, const float* c, size_t n, uint8_t* out) {
    float half[CODES] = {};
    for (size_t e = 0; e < numbers; e++)
        for (size_t k = 0; k < CODES; k++) half[k] += .5f * c[e * CODES + k] * c[e * CODES + k];
    for (size_t r = 0; r < n; r += 16) {
        float best[16], s[16];
        uint32_t which[16] = {};
        std::fill_n(best, 16, -std::numeric_limits<float>::infinity());
        for (size_t k = 0; k < CODES; k++) {
            F v[4];
            for (F& u : v) u = vdupq_n_f32(-half[k]);
            for (size_t e = 0; e < numbers; e++)
                for (size_t j = 0; j < 4; j++) v[j] = vfmaq_n_f32(v[j], vld1q_f32(x[e] + r + 4 * j), c[e * CODES + k]);
            for (size_t j = 0; j < 4; j++) vst1q_f32(s + 4 * j, v[j]);
            for (size_t j = 0; j < 16; j++) {
                const bool more = s[j] > best[j];
                best[j] = more ? s[j] : best[j];
                which[j] = more ? uint32_t(k) : which[j];
            }
        }
        for (size_t j = 0; j < 16; j++) out[r + j] = uint8_t(which[j]);
    }
}

// 16 centres for the rows of a sample. number: of the group. code [n]: working space.
void centres(const float* const* x, size_t numbers, size_t n, size_t number, float* c, uint8_t* code) {
    if (numbers == 1) {
        std::vector<float> v(x[0], x[0] + n);
        std::sort(v.begin(), v.end());
        for (size_t k = 0; k < CODES; k++) c[k] = v[(2 * k + 1) * n / (2 * CODES)];
    } else
        for (size_t k = 0; k < CODES; k++)
            for (size_t e = 0; e < numbers; e++) c[e * CODES + k] = x[e][(k * n / CODES + number * 37) % n];
    for (int round = 0; round < ROUNDS; round++) {
        nearest(x, numbers, c, n, code);
        uint32_t count[CODES] = {};
        for (size_t r = 0; r < n; r++) count[code[r]]++;
        for (size_t e = 0; e < numbers; e++) {
            double sum[CODES] = {};
            for (size_t r = 0; r < n; r++) sum[code[r]] += double(x[e][r]);
            for (size_t k = 0; k < CODES; k++)
                if (count[k]) c[e * CODES + k] = float(sum[k] / count[k]);
        }
    }
}

// The rough copy of what is left of the rows, for one look.
struct Look {
    std::vector<uint16_t> order; // the numbers, those that matter most first
    int groups[SieveFile::KINDS];
    std::vector<size_t> first, size; // of every group: its place in this order, and how many numbers it has
    std::vector<float> centre;       // [numbers in groups][16]

    // Which numbers share a code: the more they matter, the fewer.
    Look(const std::vector<double>& energy, int codes) : order(energy.size()) {
        const size_t D = energy.size();
        std::iota(order.begin(), order.end(), uint16_t(0));
        std::stable_sort(order.begin(), order.end(), [&](uint16_t a, uint16_t b) { return energy[a] > energy[b]; });
        std::vector<double> bits(D);
        for (size_t i = 0; i < D; i++) bits[i] = .5 * std::log2(std::max(energy[order[i]], 1e-30));
        const auto plan = [&](double level) {
            constexpr double EDGE[] = {2.2, 1.2, .6, .25, -1e300};
            int more = 0, all = 0;
            size_t i = 0;
            for (int j = 0; j < SieveFile::KINDS; j++) {
                for (; i < D && bits[i] - level >= EDGE[j]; i++) more++;
                all += groups[j] = more / SieveFile::GROUP[j];
                more %= SieveFile::GROUP[j];
            }
            return all;
        };
        double low = bits[D - 1] - 15, high = bits[0] + 15;
        for (int i = 0; i < 100; i++) {
            const double middle = (low + high) / 2;
            (plan(middle) > codes ? low : high) = middle;
        }
        if (plan(high) % 2) // two codes share a byte
            for (int j = 0; j < SieveFile::KINDS - 1; j++)
                if (groups[j] > 1) {
                    groups[j] -= 2;
                    groups[j + 1]++;
                    break;
                }
        size_t at = 0;
        for (int j = 0; j < SieveFile::KINDS; j++)
            for (int g = 0; g < groups[j]; g++) {
                first.push_back(at);
                size.push_back(size_t(SieveFile::GROUP[j]));
                at += size.back();
            }
        centre.resize(at * CODES);
    }

    // The columns of a group.
    void columns(size_t g, const float* x, size_t rows, const float** out) const {
        for (size_t e = 0; e < size[g]; e++) out[e] = x + size_t(order[first[g] + e]) * rows;
    }

    // Takes the copy out of the rows x [dim][n]. learn: with the best centres for these rows. code: [n].
    void take(size_t g, float* x, size_t n, bool learn, uint8_t* code) {
        const float* column[16];
        columns(g, x, n, column);
        float* const c = centre.data() + first[g] * CODES;
        if (learn) centres(column, size[g], n, g, c, code);
        nearest(column, size[g], c, n, code);
        for (size_t e = 0; e < size[g]; e++) {
            float* const y = x + size_t(order[first[g] + e]) * n;
            const float* const own = c + e * CODES;
            for (size_t r = 0; r < n; r++) y[r] -= own[code[r]];
        }
    }
};

// The directions [16][dim] in which these rows [count][dim] are largest, each of length 1.
std::vector<float> largest(const std::vector<float>& x, size_t count, size_t D, int threads, const std::atomic<bool>& stop) {
    constexpr size_t MORE = 24, PART = 128;
    std::vector<float> q(MORE * D);
    uint64_t random = 1;
    for (float& v : q) {
        random = random * 6364136223846793005u + 1442695040888963407u;
        v = float(int32_t(random >> 32)) * 0x1p-31f;
    }
    const size_t parts = (count + PART - 1) / PART;
    std::vector<float> sum(parts * MORE * D);
    for (int round = 0; round < 12; round++) {
        for (size_t k = 0; k < MORE; k++) { // each one without the others before it, twice because of the rounding
            for (int again = 0; again < 2; again++)
                for (size_t j = 0; j < k; j++) add(&q[k * D], &q[j * D], -dot(&q[k * D], &q[j * D], D), D);
            const float n = std::sqrt(dot(&q[k * D], &q[k * D], D));
            for (size_t i = 0; i < D; i++) q[k * D + i] *= n > 0 ? 1 / n : 0;
        }
        if (round == 11) break;
        share(threads, int(parts), stop, [&](int p) {
            float* const own = &sum[size_t(p) * MORE * D];
            std::fill_n(own, MORE * D, 0.f);
            for (size_t r = size_t(p) * PART; r < std::min(count, (size_t(p) + 1) * PART); r++)
                for (size_t k = 0; k < MORE; k++) add(own + k * D, &x[r * D], dot(&q[k * D], &x[r * D], D), D);
        });
        std::copy_n(sum.begin(), MORE * D, q.begin());
        for (size_t p = 1; p < parts; p++) add(q.data(), &sum[p * MORE * D], 1, MORE * D);
    }
    q.resize(LINES * D);
    return q;
}
} // namespace

std::vector<uint8_t> zd::sift(const Rows& t, const float* states, int count, bool ahead, int threads, const std::atomic<bool>& stop) {
    const size_t D = size_t(t.dim), V = size_t(t.words), T = size_t(t.there), N = size_t(count);
    need(D % 32 == 0 && D <= 8192 && V % R == 0 && T >= 64 && T <= V && N >= 256, "this token table cannot have a rough copy");
    try {
        // A sample of the rows, half of it from the words that are usual.
        const size_t n = std::min<size_t>(size_t(SAMPLE), T) / 16 * 16;
        const auto sample = [&](size_t i) -> int64_t {
            const size_t half = n / 2;
            if (T < size_t(COMMON) + half) return int64_t(i * T / n);
            return int64_t(i < half ? i * size_t(COMMON) / half : size_t(COMMON) + (i - half) * (T - size_t(COMMON)) / (n - half));
        };
        std::vector<double> sum(D), square(D);
        std::vector<float> mean(D), spread(D), y(D);
        for (size_t i = 0; i < n; i++) {
            t.read(sample(i), y.data());
            for (size_t j = 0; j < D; j++) sum[j] += double(y[j]), square[j] += double(y[j]) * double(y[j]);
        }
        for (size_t j = 0; j < D; j++) {
            const double a = sum[j] / double(n);
            mean[j] = float(a); // without it all scores change by the same
            spread[j] = float(std::sqrt(std::max(square[j] / double(n) - a * a, 0.)) + 1e-9);
        }
        // A few directions of the states that have most of the score.
        const size_t some = std::min<size_t>(N, 2048);
        std::vector<float> x(some * D), aim, back(LINES * D);
        for (size_t i = 0; i < some; i++)
            for (size_t j = 0; j < D; j++) x[i * D + j] = states[i * N / some * D + j] * spread[j];
        aim = largest(x, some, D, threads, stop);
        x = std::vector<float>();
        for (size_t k = 0; k < LINES; k++)
            for (size_t j = 0; j < D; j++) back[k * D + j] = aim[k * D + j] / spread[j]; // a row times this: its byte, but for the unit
        for (size_t k = 0; k < LINES; k++)
            for (size_t j = 0; j < D; j++) aim[k * D + j] *= spread[j];
        // The usual size of every number in what is left of a state.
        std::fill(square.begin(), square.end(), 0.);
        double all = 0;
        for (size_t i = 0; i < N; i++) {
            if (stop) throw Stopped();
            std::copy_n(states + i * D, D, y.data());
            float line[LINES];
            for (size_t k = 0; k < LINES; k++) line[k] = dot(states + i * D, &aim[k * D], D);
            for (size_t k = 0; k < LINES; k++) add(y.data(), &back[k * D], -line[k], D);
            for (size_t j = 0; j < D; j++) square[j] += double(y[j]) * double(y[j]);
        }
        for (double v : square) all += v / double(N * D);
        std::vector<float> usual(D);
        for (size_t j = 0; j < D; j++) usual[j] = float(std::sqrt(square[j] / double(N) + 1e-3 * all));
        for (float v : usual) need(std::isfinite(v) && v > 0, "these states have no usual size");

        // Some rows as columns [dim][rows], divided by their length. line: their part in these directions [rows][16].
        const auto columns = [&](size_t rows, const auto& which, float* out, float* length, float* line) {
            thread_local std::vector<float> w;
            w.resize(4 * D);
            for (size_t r = 0; r < rows; r += 4) {
                for (size_t i = 0; i < 4; i++) {
                    float* const u = &w[i * D];
                    const int64_t id = which(r + i);
                    if (id < 0) {
                        std::fill_n(u, D, 0.f);
                        length[r + i] = 0;
                        if (line) std::fill_n(line + (r + i) * LINES, LINES, 0.f);
                        continue;
                    }
                    t.read(id, u);
                    for (size_t j = 0; j < D; j++) u[j] -= mean[j];
                    for (size_t k = 0; line && k < LINES; k++) line[(r + i) * LINES + k] = dot(u, &back[k * D], D);
                    for (size_t j = 0; j < D; j++) u[j] *= usual[j];
                    const float size = std::sqrt(dot(u, u, D)) + 1e-9f;
                    length[r + i] = size;
                    for (size_t j = 0; j < D; j++) u[j] /= size;
                }
                for (size_t j = 0; j < D; j++)
                    for (size_t i = 0; i < 4; i++) out[j * rows + r + i] = w[i * D + j];
            }
        };
        std::vector<Look> look;
        {
            std::vector<float> s(D * n), length(n);
            share(threads, int((n + BLOCK - 1) / BLOCK), stop, [&](int b) {
                const size_t from = size_t(b) * BLOCK, rows = std::min(BLOCK, n - from);
                std::vector<float> own(D * rows);
                columns(rows, [&](size_t r) { return sample(from + r); }, own.data(), &length[from], nullptr);
                for (size_t j = 0; j < D; j++) std::copy_n(&own[j * rows], rows, &s[j * n + from]);
            });
            for (int i = 0; i < SieveFile::LOOKS; i++) {
                std::vector<double> energy(D);
                for (size_t j = 0; j < D; j++) energy[j] = double(dot(&s[j * n], &s[j * n], n)) / double(n);
                look.emplace_back(energy, GROUPS_OF[i]);
                Look& o = look.back();
                share(threads, int(o.first.size()), stop, [&](int g) {
                    thread_local std::vector<uint8_t> code;
                    code.resize(n);
                    o.take(size_t(g), s.data(), n, true, code.data());
                });
            }
        }

        // The places of all parts.
        SieveFile h{};
        std::memcpy(h.magic, "ZDSIEVE1", 8);
        h.dim = t.dim;
        h.words = int32_t(V);
        h.lines = int32_t(LINES);
        h.rule = 1;
        h.ahead = ahead;
        int64_t at = SieveFile::HEAD;
        const auto lay = [&](size_t bytes, int64_t unit = SPACE) {
            const int64_t from = (at + unit - 1) / unit * unit;
            at = from + int64_t(bytes);
            return from;
        };
        h.aim = lay(LINES * D * 4);
        h.back = lay(LINES * D * 4);
        h.fit = lay(D * 4);
        for (size_t i = 0; i < SieveFile::LOOKS; i++) {
            h.most[i] = Sieve::USUAL.most[i];
            h.allow[i] = Sieve::USUAL.allow[i];
            h.margin[i] = Sieve::USUAL.margin[i];
            std::copy_n(look[i].groups, SieveFile::KINDS, h.groups[i]);
        }
        for (int64_t& p : h.order) p = lay(D * 2);
        for (size_t i = 0; i < SieveFile::LOOKS; i++) h.centre[i] = lay(look[i].centre.size() * 4);
        for (int64_t& p : h.scale) p = lay(V * 2);
        for (int64_t& p : h.miss) p = lay(V * 2);
        const size_t G[] = {look[0].first.size(), look[1].first.size()}, panel = size_t(R) * LINES + 16 * G[0];
        h.code[0] = lay(V / size_t(R) * panel, WHOLE);
        h.code[1] = lay(V * G[1] / 2);
        h.bytes = at;
        std::memcpy(h.model, t.model, sizeof h.model);
        const int64_t pieces = (at - SieveFile::HEAD + SieveFile::PIECE - 1) / SieveFile::PIECE;
        need(pieces <= (SieveFile::HEAD - SieveFile::CHECKS) / 4, "the token table is too large for a rough copy");
        std::vector<uint8_t> image(static_cast<size_t>(at));
        uint8_t* const to = image.data();
        const auto put = [&](int64_t place, const auto& v) { std::memcpy(to + place, v.data(), v.size() * sizeof v[0]); };
        for (size_t i = 0; i < SieveFile::LOOKS; i++) {
            put(h.order[i], look[i].order);
            put(h.centre[i], look[i].centre);
        }

        // The codes of all words.
        std::vector<float> line(V * LINES);
        constexpr float LEAST[] = {.15f, .3f};
        share(threads, int((V + BLOCK - 1) / BLOCK), stop, [&](int b) {
            const size_t from = size_t(b) * BLOCK, rows = std::min(BLOCK, V - from);
            thread_local std::vector<float> w, left;
            thread_local std::vector<uint8_t> code;
            w.resize(D * rows);
            left.resize(D * rows);
            code.resize(rows);
            float size[BLOCK];
            columns(rows, [&](size_t r) { return from + r < T ? int64_t(from + r) : -1; }, w.data(), size, &line[from * LINES]);
            std::copy_n(w.begin(), D * rows, left.begin());
            for (size_t i = 0; i < SieveFile::LOOKS; i++) {
                for (size_t g = 0; g < G[i]; g++) {
                    look[i].take(g, left.data(), rows, false, code.data());
                    if (i)
                        for (size_t r = 0; r < rows; r++) {
                            uint8_t& c = to[size_t(h.code[1]) + (from + r) * (G[1] / 2) + g / 2];
                            c = uint8_t(c | (g % 2 ? code[r] << 4 : code[r]));
                        }
                    else
                        for (size_t r = 0; r < rows; r++) {
                            uint8_t& c = to[size_t(h.code[0]) + (from + r) / size_t(R) * panel + size_t(R) * LINES + 16 * g + r % 16];
                            c = uint8_t(c | (r % size_t(R) < 16 ? code[r] : code[r] << 4));
                        }
                }
                // The copy is too short. A factor makes up for that, and what is missing then says how wrong a score can be.
                float with[BLOCK] = {}, rest[BLOCK] = {};
                for (size_t j = 0; j < D; j++) {
                    const float *const a = &w[j * rows], *const c = &left[j * rows];
                    for (size_t r = 0; r < rows; r++) {
                        with[r] += a[r] * c[r];
                        rest[r] += c[r] * c[r];
                    }
                }
                auto* const scale = reinterpret_cast<float16_t*>(to + h.scale[i]) + from;
                auto* const miss = reinterpret_cast<float16_t*>(to + h.miss[i]) + from;
                for (size_t r = 0; r < rows; r++) {
                    const bool there = from + r < T;
                    const float same = 1 - with[r], own = std::max(1 - 2 * with[r] + rest[r], 0.f), k = 1 / std::max(same, LEAST[i]);
                    const float wrong = std::sqrt(std::max(1 - 2 * k * same + k * k * own, 0.f));
                    scale[r] = float16_t(there ? std::min(k * size[r], FAR) : 0.f);
                    miss[r] = float16_t(there ? std::min(wrong * size[r] / std::sqrt(float(D)), FAR) : -FAR);
                }
            }
        });

        // The bytes for the directions, with a unit for each of them.
        float most[LINES] = {};
        for (size_t i = 0; i < V * LINES; i++) most[i % LINES] = std::max(most[i % LINES], std::fabs(line[i]));
        for (float& v : most) v = v / 127 + 1e-9f;
        for (size_t w = 0; w < V; w++)
            for (size_t k = 0; k < LINES; k++)
                to[size_t(h.code[0]) + w / size_t(R) * panel + (k / 4 * size_t(R) + w % size_t(R)) * 4 + k % 4] =
                    uint8_t(int8_t(std::clamp(std::nearbyint(line[w * LINES + k] / most[k]), -127.f, 127.f)));
        for (size_t k = 0; k < LINES; k++)
            for (size_t j = 0; j < D; j++) {
                aim[k * D + j] *= most[k];
                back[k * D + j] /= most[k];
            }
        for (float& v : usual) v = 1 / v;
        put(h.aim, aim);
        put(h.back, back);
        put(h.fit, usual);
        std::memcpy(to, &h, sizeof h);
        for (int64_t i = 0; i < pieces; i++) {
            const int64_t from = SieveFile::HEAD + i * SieveFile::PIECE;
            const uint32_t c = checksum(to + from, size_t(std::min<int64_t>(SieveFile::PIECE, at - from)));
            std::memcpy(to + SieveFile::CHECKS + 4 * i, &c, 4);
        }
        Sha sha;
        sha.add(to, size_t(SieveFile::HEAD));
        sha.end(to + offsetof(SieveFile, digest));
        return image;
    } catch (const Stopped&) {
        return {};
    }
}

namespace {
// The token table of a model, as numbers.
Rows rows(const zd_model& m) {
    Rows t{int(m.h.dim), m.h.vocab, m.h.vocab, nullptr, m.h.digest};
    if (m.guest) {
        const Guest::Table& last = m.guest->last;
        t.there = last.count;
        t.read = [&last, D = size_t(t.dim)](int64_t w, float* y) { last.read(w, D, y); };
    } else
        t.read = [&m](int64_t w, float* y) {
            alignas(16) int16_t x[8192];
            const float unit = m.column(m.table, int(m.where[w]), x);
            for (size_t i = 0; i < size_t(m.h.dim); i++) y[i] = float(x[i]) * unit;
        };
    return t;
}

// Writes the file, so that either all of it is there or nothing.
void write(const std::string& path, const std::vector<uint8_t>& image) {
    const std::string part = path + "." + std::to_string(getpid());
    const int f = open(part.c_str(), O_CREAT | O_TRUNC | O_WRONLY | O_CLOEXEC, 0600);
    need(f >= 0, "cannot write the rough copy of the token table");
    size_t at = 0;
    while (at < image.size()) {
        const ssize_t n = ::write(f, image.data() + at, image.size() - at);
        if (n < 0 && errno == EINTR) continue;
        if (n <= 0) break;
        at += size_t(n);
    }
    if (close(f) || at < image.size() || rename(part.c_str(), path.c_str())) {
        unlink(part.c_str());
        fail("cannot write the rough copy of the token table");
    }
}
} // namespace

Apprentice::Apprentice(zd_model& model, std::string path) : file(std::move(path)), m(model), both(model.flare != nullptr) {}

Apprentice::~Apprentice() {
    stop = true;
    if (worker.joinable()) worker.join();
}

bool Apprentice::add(const float* x, int n, bool ahead) {
    if (count == STATES) return over;
    int& own = kind[ahead];
    const size_t D = size_t(m.h.dim), old = seen.size(), more = size_t(std::min(n, (both ? STATES / 2 : STATES) - own));
    own += int(more);
    seen.resize(old + more * D);
    for (size_t i = 0; i < more * D; i += 4) save(reinterpret_cast<float16_t*>(&seen[old + i]), vld1q_f32(x + i));
    count += int(more);
    if (count < STATES) return false;
    // The file as it is made, what the words have in the few directions, and the states.
    const size_t need = size_t(m.h.vocab) * (2 * 192 + 4 * LINES + 8) + STATES * D * sizeof(float);
    if (m.purse.limited() && !m.purse.lend(need)) return over = true; // there is no memory to spare
    if (m.purse.limited()) lent = need;
    try {
        worker = std::thread([this] { work(); });
    } catch (const std::exception&) {
        over = true;
    }
    return over;
}

std::shared_ptr<const Sieve> Apprentice::take() {
    m.purse.give(std::exchange(lent, size_t(0)));
    return std::move(made);
}

void Apprentice::work() {
    try {
        std::vector<float> x(seen.size());
        for (size_t i = 0; i < x.size(); i += 4) vst1q_f32(&x[i], load(reinterpret_cast<const float16_t*>(&seen[i])));
        seen = std::vector<uint16_t>();
        {
            const std::vector<uint8_t> image = sift(rows(m), x.data(), STATES, both, 2, stop);
            if (image.empty()) return;
            write(file, image);
        }
        Pool pool(1);
        made = std::make_shared<const Sieve>(file.c_str(), m, pool);
    } catch (const std::exception&) {
        // Then this model looks at the whole table, as before.
    }
    over = true;
}

extern "C" int zd_sift(zd_model* m, const char* file, const float* states, int64_t count) {
    try {
        need(m && file && states && count >= 256 && count <= 1 << 20 && !m->guide && !m->card && m->compact, "invalid arguments");
        write(file, sift(rows(*m), states, int(count), m->flare != nullptr, std::max(1, m->threads), std::atomic<bool>{false}));
        return 0;
    } catch (const std::exception& e) {
        report(e.what());
        return 1;
    }
}
