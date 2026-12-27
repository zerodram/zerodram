// See eye.hpp.
#include "eye.hpp"
#include "port.hpp"
#include "sha.hpp"
#include <cmath>
#include <limits>
#include <sys/stat.h>

namespace zd {
std::string Picture::name() const {
    char s[64];
    std::snprintf(s, sizeof s, "%dx%d-%016llx", rows, columns, (unsigned long long)seed);
    return s;
}

bool Picture::named(std::string_view s) {
    int n[2] = {};
    size_t at = 0;
    for (int i = 0; i < 2; i++) {
        const size_t from = at;
        while (at < s.size() && s[at] >= '0' && s[at] <= '9' && at - from < 5) n[i] = 10 * n[i] + s[at++] - '0';
        if (at == from || at >= s.size() || s[at++] != (i ? '-' : 'x')) return false;
    }
    if (s.size() - at != 16 || n[0] < 1 || n[1] < 1 || n[0] > (1 << 16) / n[1]) return false;
    uint64_t v = 0;
    for (; at < s.size(); at++) {
        const char c = s[at];
        if (!((c >= '0' && c <= '9') || (c >= 'a' && c <= 'f'))) return false;
        v = v << 4 | uint64_t(c <= '9' ? c - '0' : c - 'a' + 10);
    }
    rows = n[0];
    columns = n[1];
    seed = v;
    return true;
}

void Picture::mark(const void* p, size_t bytes) {
    const uint64_t before[3] = {uint64_t(rows), uint64_t(columns), seed};
    uint8_t d[32];
    Sha sum;
    sum.add(reinterpret_cast<const uint8_t*>(before), sizeof before);
    sum.add(static_cast<const uint8_t*>(p), bytes);
    sum.end(d);
    std::memcpy(&seed, d, 8);
}

namespace {
constexpr const char* DAMAGED = "the file of the eye is damaged";

// A matrix of the part that is in memory.
struct Weights {
    Tree t;
    const float *in, *out, *bias;
    const uint16_t* to;

    Weights(const uint8_t* base, const EyeFile::Part& p, int i) {
        const EyeFile::Matrix& w = p.m[i];
        const auto at = [&](int64_t place) { return reinterpret_cast<const float*>(base + place); };
        in = at(w.in);
        out = at(w.out);
        bias = at(w.bias);
        to = reinterpret_cast<const uint16_t*>(base + w.to);
        t.base = base + p.from;
        t.grid = reinterpret_cast<const uint32_t*>(base + w.grid);
        t.k = w.k;
        t.panels = w.n / R;
    }
};

// Are the panels inside the part, and has every result its own place in a row?
void check(const Weights& w, const EyeFile::Part& p, int row) {
    std::vector<char> seen;
    for (int i = 0; i < w.t.panels * R; i++) {
        if (i % row == 0) seen.assign(size_t(row), 0);
        need(w.to[i] < row && !seen[w.to[i]]++, DAMAGED);
    }
    for (int i = 0; i < w.t.panels; i++) need(tree_check(w.t, i, 0, p.to - p.from), DAMAGED);
}

// Memory in place of experts.
class Loan {
public:
    Loan(zd_model& m, size_t bytes) : purse(m.feed ? &m.purse : nullptr), n(bytes) { need(!purse || purse->lend(n), "there is no memory for a picture"); }
    ~Loan() {
        if (purse) purse->give(n);
    }
    Loan(const Loan&) = delete;

private:
    Purse* const purse;
    const size_t n;
};

// Four rows become four columns.
inline void turned(const F* a, float* o, size_t stride) {
    const float32x4x2_t t = vtrnq_f32(a[0], a[1]), u = vtrnq_f32(a[2], a[3]);
    vst1q_f32(o, vcombine_f32(vget_low_f32(t.val[0]), vget_low_f32(u.val[0])));
    vst1q_f32(o + stride, vcombine_f32(vget_low_f32(t.val[1]), vget_low_f32(u.val[1])));
    vst1q_f32(o + 2 * stride, vcombine_f32(vget_high_f32(t.val[0]), vget_high_f32(u.val[0])));
    vst1q_f32(o + 3 * stride, vcombine_f32(vget_high_f32(t.val[1]), vget_high_f32(u.val[1])));
}

// x times the share of a normal distribution below x, or the usual approximation of it.
inline F gelu(F x, bool exact) {
    if (!exact) return vmulq_f32(x, sigmoid(vmulq_f32(x, vfmaq_f32(vdupq_n_f32(1.5957691216f), vmulq_f32(x, x), vdupq_n_f32(.0713548163f)))));
    const F z = vmulq_n_f32(vabsq_f32(x), .7071067812f), t = vdivq_f32(vdupq_n_f32(1), vfmaq_f32(vdupq_n_f32(1), z, vdupq_n_f32(.3275911f)));
    F p = vfmaq_f32(vdupq_n_f32(-1.453152027f), t, vdupq_n_f32(1.061405429f));
    p = vfmaq_f32(vdupq_n_f32(1.421413741f), p, t);
    p = vfmaq_f32(vdupq_n_f32(-.284496736f), p, t);
    p = vfmaq_f32(vdupq_n_f32(.254829592f), p, t);
    const F tail = vmulq_n_f32(vmulq_f32(vmulq_f32(p, t), expo(vnegq_f32(vmulq_f32(z, z)))), .5f); // the share beyond |x|
    return vsubq_f32(vmaxq_f32(x, vdupq_n_f32(0)), vmulq_f32(vabsq_f32(x), tail));
}

// The way of one picture through the eye. The rows of all arrays are its squares, and those of a vector follow each other.
struct Glance {
    static constexpr int ROWS = 512, // that go through the two matrices of a layer at once
                         ASK = 64;   // queries of a task
    static constexpr float ROUGH = 200; // eight bits are enough up to this square of the range of a row, against its mean square

    const EyeFile& h;
    zd_model& m;
    Lease& z;
    const int D, unit, wide, some, group, rows, columns, n, high; // some: heads at once, their numbers fill whole panels
    Map room;
    float *x, *told, *line, *key, *value, *hidden, *cos, *sin;
    uint8_t* codes;
    std::vector<float> scale;
    std::vector<int32_t> shift;
    std::vector<char> rough;
    std::vector<int> fine; // the rough rows, in order

    static int together(const EyeFile& f) {
        int k = 1;
        while (k * (f.dim / f.heads) % R || f.heads % k) k++;
        return k;
    }
    static int up(int v) { return (v + R - 1) / R * R; }

    Glance(const EyeFile& f, zd_model& model, Lease& lease, std::array<int, 2> size)
        : h(f), m(model), z(lease), D(f.dim), unit(D / f.heads), wide(up(unit)), some(together(f)), group(f.side * f.side), rows(size[0] * f.side),
          columns(size[1] * f.side), n(rows * columns), high(up(n)), scale(size_t(2 * high)), shift(size_t(2 * high)) {
        size_t all = 0;
        const auto take = [&](size_t count) { return std::exchange(all, all + (count + 31) / 32 * 32); };
        const size_t N = size_t(high), at[] = {take(N * size_t(D)), take(N * size_t(D)), take(N * size_t(3 * some * unit)), take(N * size_t(some * unit)),
                                               take(N * size_t(some * wide)), take(size_t(ROWS * h.hidden)), take(N * size_t(unit / 2)), take(N * size_t(unit / 2))},
                     first = most() / 4;
        take(first);
        room = Map(all * 4);
        float* const o = reinterpret_cast<float*>(room.p);
        float** const to[] = {&x, &told, &line, &key, &value, &hidden, &cos, &sin};
        for (int i = 0; i < 8; i++) *to[i] = o + at[i];
        codes = room.p + (all - first) * 4;
    }

    // Bytes for the inputs of a product.
    size_t most() const {
        const auto of = [](int count, int k) { return size_t(up(count)) * size_t(k); };
        return (2 * std::max({of(n, D), of(n, 3 * h.patch * h.patch), of(std::min(n, ROWS), h.hidden), of(std::min(n / group, ROWS), D * group)}) + 127) / 128 * 128;
    }
    // Of a thread: queries and their scores.
    size_t own() const { return size_t(ASK) * size_t(unit + n + wide) * 4 + 256; }

    // Eight bits for every number of a row. False: some numbers are so much larger than the others that this is too coarse for those.
    bool code(const float* v, size_t K, int at, uint8_t* o) {
        F lo = vdupq_n_f32(0), hi = lo, all = lo;
        for (size_t k = 0; k < K; k += 4) {
            const F u = vld1q_f32(v + k);
            lo = vminq_f32(lo, u);
            hi = vmaxq_f32(hi, u);
            all = vfmaq_f32(all, u, u);
        }
        const Range range{vminvq_f32(lo), vmaxvq_f32(hi)};
        const Quant q = quant(range);
        scale[size_t(at)] = q.scale;
        shift[size_t(at)] = m.isa->bias - q.zero;
        zd::encode<false>(v, o, K, q);
        const float all_of_it = range.hi - range.lo;
        return all_of_it * all_of_it * float(K) <= ROUGH * vaddvq_f32(all);
    }

    // Rows of inputs become whole numbers. make(row, o) writes one. What eight bits miss of the rough ones becomes a row of its own.
    template <class Fn> void encode(int count, const Weights& w, Fn&& make) {
        const size_t K = size_t(w.t.k);
        const auto each = [&](int from, int many, auto&& one) {
            z->pool.run((many + R - 1) / R, [&](int g, int id) {
                Arena& a = z->arena[size_t(id)];
                const int c = std::min(R, many - g * R);
                for (int r = 0; r < c; r++) one(g * R + r, a, a.codes + size_t(r) * K);
                m.isa->pack(a.codes, c, K, codes + size_t(from + g * R) * K);
            });
        };
        const auto inputs = [&](int r, float* v) {
            make(r, v);
            for (size_t k = 0; k < K; k += 4) vst1q_f32(v + k, vmulq_f32(vld1q_f32(v + k), vld1q_f32(w.in + k)));
        };
        rough.assign(size_t(count), 0);
        each(0, count, [&](int r, Arena& a, uint8_t* o) {
            inputs(r, a.row);
            rough[size_t(r)] = !code(a.row, K, r, o);
        });
        fine.clear();
        for (int r = 0; r < count; r++)
            if (rough[size_t(r)]) fine.push_back(r);
        each(up(count), int(fine.size()), [&](int i, Arena& a, uint8_t* o) {
            const int r = fine[size_t(i)], zero = m.isa->bias - shift[size_t(r)];
            inputs(r, a.row);
            code(a.row, K, r, o);
            for (size_t k = 0; k < K; k++) a.row[k] -= float(int(o[k]) - zero) * scale[size_t(r)];
            code(a.row, K, up(count) + i, o);
        });
    }

    // y = (or +=) their products with some panels.
    void times(int count, const Weights& w, int first, int number, float* y, size_t stride, bool add = false) {
        const size_t K = size_t(w.t.k);
        z->pool.run(number, [&](int i, int id) {
            Arena& a = z->arena[size_t(id)];
            a.unfold(w.t, first + i);
            const float *s = w.out + (first + i) * R, *b = w.bias + (first + i) * R;
            const uint16_t* const to = w.to + (first + i) * R;
            const auto part = [&](int from, int many, const int* row) { // row: only adds to these
                for (int r = 0; r < many; r += CHUNKS) {
                    const int c = std::min(CHUNKS, many - r);
                    a.multiply(*m.isa, codes + size_t(from + r) * K, c, K);
                    for (int j = 0; j < c; j++) {
                        const size_t at = size_t(from + r + j);
                        float u[R];
                        UNROLL
                        for (int d = 0; d < R; d += 4) {
                            const F v = vmulq_n_f32(vcvtq_f32_s32(vmlaq_n_s32(vld1q_s32(a.acc + j * R + d), vld1q_s32(a.sum + d), shift[at])), scale[at]);
                            vst1q_f32(u + d, row ? vmulq_f32(v, vld1q_f32(s + d)) : vfmaq_f32(vld1q_f32(b + d), v, vld1q_f32(s + d)));
                        }
                        float* const o = y + size_t(row ? row[r + j] : r + j) * stride;
                        if (add || row)
                            for (int d = 0; d < R; d++) o[to[d]] += u[d];
                        else
                            for (int d = 0; d < R; d++) o[to[d]] = u[d];
                    }
                }
            };
            part(0, count, nullptr);
            part(up(count), int(fine.size()), fine.data());
        });
    }

    // y = v with mean 0 and size 1, times `by`, plus `plus`.
    void normal(const float* v, const float* by, const float* plus, float* y) const {
        F s[4], q[4];
        for (int j = 0; j < 4; j++) s[j] = q[j] = vdupq_n_f32(0);
        for (int d = 0; d < D; d += 16)
            for (int j = 0; j < 4; j++) s[j] = vaddq_f32(s[j], vld1q_f32(v + d + 4 * j));
        const F mean = vdupq_n_f32(vaddvq_f32(merged(s, false)) / float(D));
        for (int d = 0; d < D; d += 16)
            for (int j = 0; j < 4; j++) {
                const F u = vsubq_f32(vld1q_f32(v + d + 4 * j), mean);
                q[j] = vfmaq_f32(q[j], u, u);
            }
        const F size = vdupq_n_f32(1 / std::sqrt(vaddvq_f32(merged(q, false)) / float(D) + h.eps));
        for (int d = 0; d < D; d += 4) vst1q_f32(y + d, vfmaq_f32(vld1q_f32(plus + d), vmulq_f32(vsubq_f32(vld1q_f32(v + d), mean), size), vld1q_f32(by + d)));
    }

    // Row and column of a square.
    std::array<int, 2> place(int r) const {
        const int g = r / group, i = r % group, c = columns / h.side;
        return {g / c * h.side + i / h.side, g % c * h.side + i % h.side};
    }

    // The squares, with what the eye has learned about their places.
    void begin(const uint8_t* pixel, const EyeFile::Part& p, const uint8_t* base) {
        const Weights w(base, p, 0);
        const int P = h.patch, T = h.table;
        float shade[3][256];
        for (int c = 0; c < 3; c++)
            for (int v = 0; v < 256; v++) shade[c][v] = (float(v) / 255 - h.mean[c]) / h.range[c];
        encode(n, w, [&](int r, float* o) {
            const auto [row, column] = place(r);
            for (int i = 0; i < P; i++) {
                const uint8_t* const v = pixel + 3 * (size_t(row * P + i) * size_t(columns * P) + size_t(column * P));
                for (int j = 0; j < P; j++)
                    for (int c = 0; c < 3; c++) o[(c * P + i) * P + j] = shade[c][v[3 * j + c]];
            }
        });
        times(n, w, 0, w.t.panels, x, size_t(D));
        const float16_t* const learned = reinterpret_cast<const float16_t*>(base + p.shift);
        const int half = unit / 2, quarter = unit / 4;
        const auto between = [&](int i, int count, int* at) { // two learned rows or columns, and the share of the second one
            const float v = count > 1 ? float(i) * (float(T - 1) / float(count - 1)) : 0;
            at[0] = std::min(int(v), T - 1);
            at[1] = std::min(at[0] + 1, T - 1);
            return v - float(at[0]);
        };
        z->pool.run((n + R - 1) / R, [&](int g, int) {
            for (int r = g * R; r < std::min(n, (g + 1) * R); r++) {
                const auto at = place(r);
                int a[2], b[2];
                const float down = between(at[0], rows, a), right = between(at[1], columns, b);
                float* const o = x + size_t(r) * size_t(D);
                for (int i = 0; i < 2; i++)
                    for (int j = 0; j < 2; j++) {
                        const float16_t* const v = learned + size_t(a[i] * T + b[j]) * size_t(D);
                        const float by = (i ? down : 1 - down) * (j ? right : 1 - right);
                        for (int d = 0; d < D; d += 4) vst1q_f32(o + d, vfmaq_n_f32(vld1q_f32(o + d), load(v + d), by));
                    }
                for (int j = 0; j < half; j++) {
                    const double angle = at[size_t(j / quarter)] * std::pow(double(h.base), -double(j % quarter) / quarter);
                    cos[size_t(r) * size_t(half) + size_t(j)] = float(std::cos(angle));
                    sin[size_t(r) * size_t(half) + size_t(j)] = float(std::sin(angle));
                }
            }
        });
    }

    // The queries or keys of four squares, turned by their places and times `by`, become four columns. The halves of a head turn together.
    void turn(const float* v, int r, float by, float* o, size_t stride) const {
        const int half = unit / 2;
        const size_t step = size_t(3 * some * unit);
        for (int d = 0; d < half; d += 4) {
            F a[4], b[4];
            for (int i = 0; i < 4; i++) {
                const F p = vmulq_n_f32(vld1q_f32(v + size_t(i) * step + d), by), q = vmulq_n_f32(vld1q_f32(v + size_t(i) * step + half + d), by);
                const F c = vld1q_f32(cos + size_t(r + i) * size_t(half) + d), s = vld1q_f32(sin + size_t(r + i) * size_t(half) + d);
                a[i] = vfmsq_f32(vmulq_f32(p, c), q, s);
                b[i] = vfmaq_f32(vmulq_f32(q, c), p, s);
            }
            turned(a, o + size_t(d) * stride, stride);
            turned(b, o + size_t(half + d) * stride, stride);
        }
    }

    // What the heads from `first` on find out. `line` has their queries, keys and values.
    void attend(int first) {
        const int S = some * unit;
        const auto sums = m.isa->sums ? m.isa->sums : sums4;
        z->pool.run(high / R, [&](int g, int) {
            for (int k = 0; k < some; k++) {
                for (int r = g * R; r < std::min(n, (g + 1) * R); r += 4) {
                    const float* const v = line + size_t(r) * size_t(3 * S) + k * unit;
                    turn(v + S, r, 1, key + size_t(k * unit) * size_t(high) + r, size_t(high));
                    for (int i = 0; i < 4; i++)
                        std::memcpy(value + (size_t(k) * size_t(high) + size_t(r + i)) * size_t(wide), v + size_t(i) * size_t(3 * S) + 2 * S, size_t(unit) * 4);
                }
            }
        });
        const int parts = (n + ASK - 1) / ASK;
        z->pool.run(some * parts, [&](int task, int id) {
            const int k = task / parts, from = task % parts * ASK, count = std::min(ASK, n - from);
            float* const ask = reinterpret_cast<float*>(mine.p + size_t(id) * own());
            float *const score = ask + ASK * unit, *const y = score + size_t(ASK) * size_t(n);
            for (int r = 0; r < count; r += 4) turn(line + size_t(from + r) * size_t(3 * S) + k * unit, from + r, 1 / std::sqrt(float(unit)), ask + r, ASK);
            sums(key + size_t(k * unit) * size_t(high), size_t(high), n, ask, ASK, ASK, unit, score, ASK, false); // [squares][queries]
            float all[ASK];
            for (int q = 0; q < ASK; q += 32) {
                F most[8], sum[8];
                for (int j = 0; j < 8; j++) most[j] = vdupq_n_f32(-std::numeric_limits<float>::infinity()), sum[j] = vdupq_n_f32(0);
                for (int r = 0; r < n; r++)
                    for (int j = 0; j < 8; j++) most[j] = vmaxq_f32(most[j], vld1q_f32(score + size_t(r) * ASK + q + 4 * j));
                for (int r = 0; r < n; r++) {
                    float* const v = score + size_t(r) * ASK + q;
                    for (int j = 0; j < 8; j++) {
                        const F e = expo(vsubq_f32(vld1q_f32(v + 4 * j), most[j]));
                        vst1q_f32(v + 4 * j, e);
                        sum[j] = vaddq_f32(sum[j], e);
                    }
                }
                for (int j = 0; j < 8; j++) vst1q_f32(all + q + 4 * j, sum[j]);
            }
            sums(score, ASK, ASK, value + size_t(k) * size_t(high) * size_t(wide), size_t(wide), wide, n, y, size_t(wide), false);
            for (int q = 0; q < count; q++) {
                float* const o = told + size_t(from + q) * size_t(D) + (first + k) * unit;
                for (int d = 0; d < unit; d += 4) vst1q_f32(o + d, vmulq_n_f32(vld1q_f32(y + size_t(q) * size_t(wide) + d), 1 / all[q]));
            }
        });
    }

    void look(const EyeFile::Part& p, const uint8_t* base) {
        const Weights ask(base, p, 0), tell(base, p, 1);
        const float *by = reinterpret_cast<const float*>(base + p.scale), *plus = reinterpret_cast<const float*>(base + p.shift);
        const int S = some * unit;
        for (int first = 0; first < h.heads; first += some) {
            if (!first) encode(n, ask, [&](int r, float* o) { normal(x + size_t(r) * size_t(D), by, plus, o); });
            times(n, ask, 3 * first * unit / R, 3 * S / R, line, size_t(3 * S));
            attend(first);
        }
        encode(n, tell, [&](int r, float* o) { std::memcpy(o, told + size_t(r) * size_t(D), size_t(D) * 4); });
        times(n, tell, 0, tell.t.panels, x, size_t(D), true);
    }

    // The two matrices of a layer, or those after the last one: there a row has the squares of a vector, and the results go there.
    void think(const EyeFile::Part& p, const uint8_t* base, float16_t* last) {
        const Weights in(base, p, 0), out(base, p, 1);
        const float *by = reinterpret_cast<const float*>(base + p.scale), *plus = reinterpret_cast<const float*>(base + p.shift);
        const int each = last ? group : 1, all = n / each, H = in.t.panels * R, O = out.t.panels * R;
        for (int from = 0; from < all; from += ROWS) {
            const int count = std::min(ROWS, all - from);
            encode(count, in, [&](int r, float* o) {
                for (int i = 0; i < each; i++) normal(x + size_t((from + r) * each + i) * size_t(D), by, plus, o + i * D);
            });
            times(count, in, 0, in.t.panels, hidden, size_t(H));
            encode(count, out, [&](int r, float* o) {
                const float* const v = hidden + size_t(r) * size_t(H);
                for (int d = 0; d < H; d += 4) vst1q_f32(o + d, gelu(vld1q_f32(v + d), last));
            });
            times(count, out, 0, out.t.panels, last ? told : x + size_t(from) * size_t(O), size_t(O), !last);
            if (last)
                z->pool.run(count, [&](int r, int) {
                    for (int d = 0; d < O; d += 4) save(last + size_t(from + r) * size_t(O) + d, vld1q_f32(told + size_t(r) * size_t(O) + d));
                });
        }
    }

    Map mine; // of the threads
};
} // namespace

Eye::Eye(const char* file, const zd_model& m) : path(file) {
    static_assert(sizeof(EyeFile) <= PAGES);
    const int f = open(file, O_RDONLY | O_CLOEXEC);
    need(f >= 0, "cannot open the file of the eye");
    struct Handle {
        int f;
        ~Handle() { close(f); }
    } own{f};
    struct stat s;
    need(!fstat(f, &s) && s.st_size >= PAGES, "this is not the file of an eye");
    transfer(f, false, reinterpret_cast<uint8_t*>(&h), sizeof h, 0, "cannot read the file of the eye");
    need(!std::memcmp(h.magic, "ZDEYES01", 8), "this is not the file of an eye");
    uint8_t digest[32], was[32];
    std::memcpy(was, h.digest, 32);
    std::memset(h.digest, 0, 32);
    Sha sum;
    sum.add(reinterpret_cast<const uint8_t*>(&h), sizeof h);
    sum.end(digest);
    std::memcpy(h.digest, was, 32);
    need(!std::memcmp(digest, was, 32) && h.bytes == s.st_size, DAMAGED);
    need(!std::memcmp(h.model, m.h.digest, 32) && h.out == m.h.dim, "this eye belongs to another model");
    const auto in = [](int64_t v, int64_t lo, int64_t hi) { return v >= lo && v <= hi; };
    need(in(h.dim, R, 4096) && h.dim % R == 0 && in(h.heads, 1, 64) && h.dim % h.heads == 0 && h.dim / h.heads % 8 == 0 && in(h.layers, 1, (EyeFile::PARTS - 2) / 2) &&
             in(h.hidden, R, 16384) && h.hidden % R == 0 && in(h.side, 1, 4) && in(h.patch, 4, 32) && 3 * h.patch * h.patch % 16 == 0 && in(h.table, 1, 256) &&
             in(h.least, 1, h.most) && in(h.most, 1, 4096) && h.eps > 0 && h.base > 1 && h.dim * h.side * h.side <= 4 * GROUPS &&
             h.out <= h.dim * h.side * h.side, // there is room for the result
         DAMAGED);
    for (int v : h.token) need(in(v, 0, m.h.vocab - 1), DAMAGED);
    for (float v : h.range) need(v > 0, DAMAGED);
    const int D = h.dim, last = 2 * h.layers + 1;
    for (int i = 0; i <= last; i++) {
        const EyeFile::Part& p = h.part[i];
        const auto inside = [&](int64_t at, int64_t bytes) { return at % 4 == 0 && at >= p.from && bytes <= p.to - at; };
        need(p.from >= PAGES && p.from % 64 == 0 && p.to > p.from && p.to <= h.bytes, DAMAGED);
        const auto matrix = [&](int j, int64_t k, int64_t n) {
            const EyeFile::Matrix& w = p.m[j];
            need(w.k == k && w.n == n && inside(w.in, 4 * k) && inside(w.out, 4 * n) && inside(w.bias, 4 * n) && inside(w.to, 2 * n) && inside(w.grid, n / R * 4), DAMAGED);
        };
        if (!i) {
            matrix(0, 3 * h.patch * h.patch, D);
            need(inside(p.shift, int64_t(h.table) * h.table * D * 2), DAMAGED);
            continue;
        }
        need(inside(p.scale, 4 * D) && inside(p.shift, 4 * D), DAMAGED);
        const int64_t four = int64_t(D) * h.side * h.side;
        if (i == last) {
            matrix(0, four, h.part[i].m[0].n);
            need(in(p.m[0].n, R, h.hidden * 2) && p.m[0].n % R == 0, DAMAGED);
            matrix(1, p.m[0].n, h.out);
        } else if (i % 2) {
            matrix(0, D, 3 * D);
            matrix(1, D, D);
        } else {
            matrix(0, D, h.hidden);
            matrix(1, h.hidden, D);
        }
    }
}

std::array<int, 2> Eye::size(int height, int width, int most) const {
    need(height > 0 && width > 0 && height <= 1 << 16 && width <= 1 << 16, "this picture has no size that the eye can use");
    const double unit = h.patch * h.side, H = height, W = width;
    most = std::clamp(most, h.least, h.most);
    const auto fit = [](double v) { return std::max(1, int(v)); };
    int r = fit(std::nearbyint(H / unit)), c = fit(std::nearbyint(W / unit));
    if (int64_t(r) * c > most) {
        const double by = std::sqrt(H * W / (most * unit * unit));
        r = fit(std::floor(H / by / unit));
        c = fit(std::floor(W / by / unit));
        r = std::min(r, most); // a very long strip
        c = std::min(c, most / r);
    } else if (int64_t(r) * c < h.least) {
        const double by = std::sqrt(h.least * unit * unit / (H * W));
        r = fit(std::ceil(H * by / unit));
        c = fit(std::ceil(W * by / unit));
    }
    need(int64_t(r) * c <= h.most, "this picture is too long");
    return {r, c};
}

// What is lost when a picture gets this size: the share of its places, 32 x 32 pixels each, in which a third of what can be seen is
// gone, and in which nearly half of it is. Letters of at least 17 pixels keep more than that, and the model reads larger ones no better.
// What is hardly visible does not count.
static std::array<double, 2> lost(const uint8_t* rgb, int height, int width, int to_height, int to_width, Pool& pool) {
    constexpr int PLACE = 32;
    const int rows = height / PLACE, columns = width / PLACE;
    if (!rows || !columns) return {};
    const std::vector<uint8_t> back = fit(fit(rgb, height, width, to_height, to_width, pool).data(), to_height, to_width, height, width, pool);
    std::atomic<int> count[2] = {};
    pool.run(rows, [&](int r, int) {
        const auto light = [](const uint8_t* v) { return .299f * float(v[0]) + .587f * float(v[1]) + .114f * float(v[2]); };
        for (int c = 0; c < columns; c++) {
            float sum = 0, squares = 0, error = 0;
            for (int y = r * PLACE; y < (r + 1) * PLACE; y++)
                for (size_t i = (size_t(y) * size_t(width) + size_t(c * PLACE)) * 3, end = i + PLACE * 3; i < end; i += 3) {
                    const float v = light(rgb + i), d = v - light(&back[i]);
                    sum += v;
                    squares += v * v;
                    error += d * d;
                }
            constexpr float N = PLACE * PLACE;
            const float gone = error / N, share = gone / (squares / N - sum / N * (sum / N) + 50);
            if (gone > 200 && share > .3f) count[0].fetch_add(1, std::memory_order_relaxed);
            if (gone > 200 && share > .4f) count[1].fetch_add(1, std::memory_order_relaxed);
        }
    });
    return {double(count[0]) / (rows * columns), double(count[1]) / (rows * columns)};
}

std::array<int, 3> Eye::size(zd_model& m, const uint8_t* rgb, int height, int width, int most) const {
    const int unit = h.patch * h.side;
    std::array<int, 2> o{};
    std::array<double, 2> gone{};
    Lease z(&m);
    most = most > 0 ? std::min(most, h.most) : h.most;
    for (const int n : {256, 400, 576, 784, most}) {
        o = size(height, width, std::min(n, most));
        gone = {};
        if (double(o[0]) * o[1] * unit * unit > .95 * height * width) break; // hardly smaller than it is
        gone = lost(rgb, height, width, o[0] * unit, o[1] * unit, z->pool);
        if (n >= most || gone[0] < .003) break;
    }
    return {o[0], o[1], gone[1] > .01};
}

std::shared_ptr<const Picture> Eye::see(zd_model& m, const uint8_t* rgb, int height, int width, std::array<int, 2> size, const int32_t* cancel) const {
    const int last = 2 * h.layers + 1, unit = h.patch * h.side;
    Lease z(&m);
    const std::vector<uint8_t> pixel = fit(rgb, height, width, size[0] * unit, size[1] * unit, z->pool);
    auto p = std::make_shared<Picture>();
    p->rows = size[0];
    p->columns = size[1];
    p->mark(h.digest, sizeof h.digest); // another eye sees something else
    p->mark(pixel.data(), pixel.size());
    if (auto old = m.gallery.find(p->id(0))) return old;

    std::vector<Piece> piece;
    for (int i = 0; i <= last; i++) piece.push_back({h.part[i].from, h.part[i].to});
    const int f = open(path.c_str(), O_RDONLY | O_CLOEXEC);
    need(f >= 0, "cannot open the file of the eye");
    Feed feed(f, piece, 3);
    Glance g(h, m, z, size);
    const size_t own = g.own() * size_t(z->pool.size());
    const Loan loan(m, g.room.n + own + feed.bytes());
    const auto block = std::make_shared<Block>(size_t(p->size()) * size_t(h.out) * 2, m.feed ? m.store.get() : nullptr);
    float16_t* const vector = reinterpret_cast<float16_t*>(block->data.p);
    p->vector = {block, vector};
    g.mine = Map(own);
    feed.start(0);
    for (int i = 0; i <= last; i++) {
        need(!(cancel && __atomic_load_n(cancel, __ATOMIC_RELAXED)), "cancelled");
        const EyeFile::Part& o = h.part[i];
        const uint8_t* const base = feed.take(i);
        if (!known[i].load(std::memory_order_acquire)) {
            need(crc32c(base + o.from, size_t(o.to - o.from)) == o.check, DAMAGED);
            for (int j = 0; j < (i ? 2 : 1); j++)
                check(Weights(base, o, j), o, i % 2 && i < last && !j ? 3 * g.some * g.unit : o.m[j].n);
            known[i].store(true, std::memory_order_release);
        }
        if (!i)
            g.begin(pixel.data(), o, base);
        else if (i == last)
            g.think(o, base, vector);
        else if (i % 2)
            g.look(o, base);
        else
            g.think(o, base, nullptr);
        feed.drop(i);
        z.rest();
    }
    for (size_t i = 0; i < size_t(p->size()) * size_t(h.out); i++) need(std::isfinite(float(vector[i])), "nonfinite result");
    m.gallery.add(p);
    return p;
}

std::vector<uint8_t> fit(const uint8_t* pixel, int height, int width, int to_height, int to_width, Pool& pool) {
    struct Way { // a new number is a sum of old ones
        std::vector<int> first;
        std::vector<std::vector<float>> by;
        Way(int from, int to) : first(size_t(to)), by(size_t(to)) {
            const double step = double(from) / to, w = std::max(step, 1.);
            for (int i = 0; i < to; i++) {
                const double at = (i + .5) * step;
                const int lo = std::max(int(at - 2 * w + .5), 0), hi = std::min(int(at + 2 * w + .5), from);
                std::vector<double> v;
                double all = 0;
                for (int j = lo; j < hi; j++) {
                    const double d = std::fabs((j + .5 - at) / w), y = d < 1 ? (1.5 * d - 2.5) * d * d + 1 : d < 2 ? ((2.5 - .5 * d) * d - 4) * d + 2 : 0;
                    v.push_back(y);
                    all += y;
                }
                first[size_t(i)] = lo;
                for (double y : v) by[size_t(i)].push_back(float(y / all));
            }
        }
    };
    const auto byte = [](float v) { return uint8_t(std::nearbyintf(std::clamp(v, 0.f, 255.f))); };
    std::vector<uint8_t> now(pixel, pixel + size_t(height) * size_t(width) * 3);
    if (width != to_width) {
        const Way way(width, to_width);
        std::vector<uint8_t> o(size_t(height) * size_t(to_width) * 3);
        pool.run(height, [&](int y, int) {
            const uint8_t* const v = &now[size_t(y) * size_t(width) * 3];
            uint8_t* const to = &o[size_t(y) * size_t(to_width) * 3];
            for (int i = 0; i < to_width; i++) {
                float s[3] = {};
                const auto& by = way.by[size_t(i)];
                const uint8_t* const a = v + 3 * way.first[size_t(i)];
                for (size_t j = 0; j < by.size(); j++)
                    for (size_t c = 0; c < 3; c++) s[c] += by[j] * float(a[3 * j + c]);
                for (int c = 0; c < 3; c++) to[3 * i + c] = byte(s[c]);
            }
        });
        now = std::move(o);
    }
    if (height != to_height) {
        const Way way(height, to_height);
        const size_t line = size_t(to_width) * 3;
        std::vector<uint8_t> o(size_t(to_height) * line);
        pool.run(to_height, [&](int i, int) {
            std::vector<float> s(line);
            const auto& by = way.by[size_t(i)];
            for (size_t j = 0; j < by.size(); j++) {
                const uint8_t* const v = &now[(size_t(way.first[size_t(i)]) + j) * line];
                for (size_t d = 0; d < line; d++) s[d] += by[j] * float(v[d]);
            }
            for (size_t d = 0; d < line; d++) o[size_t(i) * line + d] = byte(s[d]);
        });
        now = std::move(o);
    }
    return now;
}
} // namespace zd
