// The forward pass of all models whose layers are an attention and a feed-forward network or experts. engine.cpp includes
// this once.
#pragma once
#include "bridge.hpp"
#include "card.hpp"
#include "experts.hpp"
#include "guest.hpp"
#include "session.hpp"
#include <exception>
#include <utility>

namespace zd {
namespace {
constexpr float ALPHA = 0.1249999925494194f; // 1/sqrt(64) as the exported graph computes it
constexpr int ROWS = 256; // most rows of zd_run
constexpr int PARTS = 8;  // most parts of the attention with one head of the cache, see Look

// Attention of a few rows of a session with the heads that share a key/value head. The results replace the queries.
// Threads can share the scores, for some cache panels, and the sums, for some dimensions (exact files) or panels (compact
// files, whose integers can be added in any order). The softmax lies between: in exact files for one thread, in compact
// ones the threads share the powers, and one of them adds these in the order of the positions.
struct Look {
    static constexpr int MOST = 32; // queries, rows times heads
    const zd_session* s;
    int l, r, e, j, end, panels, parts = 1;
    int window = 0, from = 0; // the last tokens that a row sees, 0: all. No row sees the first `from` chunks of panels
    size_t stride;
    float *score, *scale;
    int32_t* sum;
    float unit[MOST], top[MOST], none[MOST] = {}, most[PARTS][MOST]; // none: see SINKS, most: of the positions of a part
    std::atomic<int> left{1};

    // Positions that row i sees.
    int last(int i) const { return end - (e - r) + i + 1; }
    int first(int i) const { return window ? std::max(0, last(i) - window) : 0; }
    // Compact files: rows of digits in the sums of a part. The matrix unit adds to 16 rows at once.
    int rows(int group) const { return 2 * (((e - r) * group + 7) & ~7); }
};

// Before a pass with n rows: the memory that a long one needs, or the end of this.
inline void borrow(zd_model& m, Scratch& z, int n, bool few) {
    if (few && z.big) {
        z.work = Map();
        for (auto& a : z.arena) a.raw.clear();
    }
    z.big = !few;
    if (!m.store || !m.feed) return;
    const size_t want = few ? 0 : loan(m, n);
    if (few && z.lent) {
        m.store->give(z.lent, Store::ROWS);
        z.lent = 0;
    } else if (want > z.lent) {
        need(m.store->lend(want - z.lent, Store::ROWS), "no memory for a long pass");
        z.lent = want;
    }
}

// One pass over the layers for the rows in `line`. Every step is a loop over independent tasks for all threads, either
// over rows or over the panels of a matrix. A thread unpacks one panel, multiplies it with all rows and forgets it, so
// the memory of a pass does not grow with the size of a layer. A few rows are multiplied with packed weights (direct).
struct Decoder {
    struct Line {
        zd_session* s;
        int pos;
        int64_t token;
        float* hidden;
        int place;                // in the cache, the same as pos if there are no branches
        const int* way = nullptr; // with branches: the places of the rows that it follows, and its own
        // Kind 4: where its state after the last layer goes. A scout starts from what is there. Kind 2: those after some layers, see note().
        float* state = nullptr;
    };

    // A session whose rows do not simply follow each other. Its cache stays as it is. In every layer the records from
    // the open one on are built in other memory, with one place for every row, and a row sees the history and its way.
    struct Branch {
        zd_session* s;
        int first, count;  // rows
        uint32_t size = 0; // exact files: of the open record
    };

    struct Extent {
        F lo, hi;
    };

    static constexpr int C = zd_session::SPAN; // panels of the compact cache in one go, few rows
    zd_model& m;
    Scratch& z;
    const int D, M, H, G, group;
    const int hd, S, A, width; // dimensions of a head, its slices, dimensions of all heads, floats of a row of w
    const float root;          // 1/sqrt(hd)
    const int slots;           // most experts of a token
    const float limit;         // files of kind 3: of the gates and of what they multiply
    const bool bounded, gated, closed, sigmoids; // see Ways
    const Guest* const guest;  // if the weights are those of another program: it has them
    const int kd;              // bytes of a key in the cache: hd, and the second digits of a guest, see Scale
    Sizes sizes;               // then, in passes with many rows: of the inputs of the next product
    bool sizing = false;              // this is the first look at the inputs, for that
    std::vector<Line> line; // the rows of the pass
    std::vector<Branch> branch;
    std::vector<int> ways;
    std::vector<int> run;   // where rows of another session or of another cache panel begin
    std::unique_ptr<Look[]> look;
    std::vector<uint8_t> bits;  // exact files: widths of the records of every run
    std::vector<Range> range;   // of the inputs of every row
    std::vector<float> scale;   // of the quantised inputs
    std::vector<int32_t> shift; // zero points of the rows
    std::vector<Extent> reach;  // largest entries that every thread has seen
    int n = 0;                  // rows
    int total = 0;              // length of the prompt in the prompt domain, otherwise 0
    bool direct = false;        // a few rows, multiplied with packed weights
    bool loose = false;         // the pass has only a few rows and prefers experts that are in memory, see zd_prefer
    float faint = 0;           // experts with smaller shares do without their last bits, also only then, see zd_rough
    std::atomic<bool> broken{false};
    Bridge* net = nullptr; // the neural engine computes the products of this pass
    float* apart = nullptr; // [n][D]: working space, if the processor shall compute experts beside it. Then `plain` must be filled
    Row few[FEW] = {};
    float* x = nullptr;       // [n][D]: residual stream
    float* w = nullptr;       // [n][..]: queries, keys and values, then what attention returns, then hidden units
    uint8_t* codes = nullptr; // packed inputs of the next product
    // Layers of experts.
    uint8_t* plain = nullptr; // [n][D]: the codes before they are packed. Null: not needed
    bool copied = false;      // the next product fills it, or `raw`
    std::vector<uint8_t> raw; // the same for a few rows, if a GPU needs them, and their zero points
    int32_t origin[FEW] = {};
    uint8_t* extra = nullptr; // other working space, see crowd() and couple()
    float* shelf = nullptr;   // memory that nobody needs while the experts work, for so many rows of their results
    size_t shelves = 0;

    // For guesses of several words at once: rows whose states after some layers are kept until the end of the pass.
    struct Note {
        zd_session* s;
        int row, pos, branch; // branch: the number of the row in one with branches, or -1
        float* state;
    };
    std::shared_ptr<const Flare> flare;
    std::vector<Note> notes;
    std::vector<float16_t> noted; // [notes][states][D]
    int goal = 0;                 // the position where the text ends, if it needs several passes

    Decoder(zd_model& model, Scratch& s)
        : m(model),
          z(s),
          D(int(m.h.dim)),
          M(int(m.h.hidden)),
          H(int(m.h.heads)),
          G(int(m.h.kv)),
          group(H / G),
          hd(m.hd),
          S(hd / HD),
          A(H * hd),
          width((H + 2 * G) * hd + (m.h.ways & GATED ? A : 0)),
          root(m.sharp / std::sqrt(float(hd))),
          slots(int(m.h.top) + m.shared),
          limit(m.d.limit),
          bounded(m.h.ways & BOUNDED),
          gated(m.h.ways & GATED),
          closed(m.h.ways & CLOSED),
          sigmoids(m.h.ways & SIGMOIDS),
          guest(m.guest.get()),
          kd(guest ? hd + Scale::MORE : hd),
          flare(m.flare) {}

    // f(task, scratch). Small steps for one or two rows stay on this thread.
    template <class Fn> void each(int count, Fn&& f) {
        if (n < 3)
            for (int i = 0; i < count; i++) f(i, z.arena[0]);
        else
            z.pool.run(count, [&](int i, int id) { f(i, z.arena[size_t(id)]); });
    }

    // f(first row, rows, scratch).
    template <class Fn> void rows(Fn&& f) {
        const int s = direct ? 2 : R;
        each((n + s - 1) / s, [&](int g, Arena& a) { f(g * s, std::min(s, n - g * s), a); });
    }

    // The inputs of a product of a few rows, in two steps: how large they are, from `range`, and then the numbers from..from+count of
    // these k, a multiple of 16. Different threads can take different ones.
    Quant unit4[FEW];
    void measure(int k) {
        const Arena& to = z.arena[0];
        for (int r = 0; r < n; r++) {
            const size_t at = size_t(r) * size_t(k);
            unit4[r] = quant(range[size_t(r)]);
            scale[size_t(r)] = unit4[r].scale;
            shift[size_t(r)] = 0;
            few[r] = {reinterpret_cast<int8_t*>(to.codes + at), to.rest + at, to.xs + at / 4};
        }
    }
    void code(int r, const float* v, int from, int count) {
        const Row& to = few[r];
        uint8_t* const o = reinterpret_cast<uint8_t*>(const_cast<int8_t*>(to.x)) + from;
        (m.compact ? zd::encode<false> : zd::encode<true>)(v + from, o, size_t(count), unit4[r]);
        if (copied) {
            std::memcpy(raw.data() + size_t(r) * size_t(D) + from, o, size_t(count));
            origin[r] = unit4[r].zero;
        }
        halve(o, count, unit4[r].zero, o, const_cast<int8_t*>(to.rest) + from, const_cast<int32_t*>(to.sum) + from / 4);
    }

    // Quantises the inputs of the next product. make(first row, rows, scratch, ranges) returns the values and sets
    // their ranges. In the prompt domain all rows share one scale: the ranges come first, and the values are made a
    // second time.
    template <class Fn> void encode(int k, int stride, Fn&& make) {
        if (guest) {
            const size_t K = size_t(k), wide = Fed::bytes(K), step = size_t(stride);
            if (!direct) {
                sizes.start(K, z.arena.size());
                sizing = true;
                rows([&](int r, int c, Arena& a) { sizes.look(size_t(&a - z.arena.data()), make(r, c, a, &range[size_t(r)]), c, step); });
                sizing = false;
                sizes.end();
            }
            rows([&](int r, int c, Arena& a) {
                const float* v = make(r, c, a, &range[size_t(r)]);
                for (int i = 0; i < c && (direct || copied); i++) feed(v + size_t(i) * step, K, codes + size_t(r + i) * wide);
                if (direct) return;
                for (int i = 0; i < c; i++) {
                    const Quant q = sizes.code(v + size_t(i) * step, copied ? plain + size_t(r + i) * K : a.codes + size_t(i) * K);
                    scale[size_t(r + i)] = q.scale;
                    shift[size_t(r + i)] = m.isa->bias - q.zero;
                }
                if (!copied) m.isa->pack(a.codes, c, K, codes + size_t(r) * K);
            });
            return;
        }
        if (total) {
            rows([&](int r, int c, Arena& a) { make(r, c, a, &range[size_t(r)]); });
            Range u;
            for (auto& v : range) {
                u.lo = std::min(u.lo, v.lo);
                u.hi = std::max(u.hi, v.hi);
            }
            std::fill(range.begin(), range.end(), u);
        }
        rows([&](int r, int c, Arena& a) {
            Range own[R];
            const float* v = make(r, c, a, total ? own : &range[size_t(r)]);
            for (int i = 0; i < c; i++) {
                const Quant q = quant(range[size_t(r + i)]);
                scale[size_t(r + i)] = q.scale;
                shift[size_t(r + i)] = direct ? 0 : m.isa->bias - q.zero;
                Arena& to = direct ? z.arena[0] : a;
                const size_t at = size_t(direct ? r + i : i);
                uint8_t* o = to.codes + at * size_t(k);
                (m.compact ? zd::encode<false> : zd::encode<true>)(v + size_t(i) * size_t(stride), o, size_t(k), q);
                if (copied && direct) {
                    std::memcpy(raw.data() + at * size_t(k), o, size_t(k));
                    origin[at] = q.zero;
                }
                if (direct) few[at] = halve(o, k, q.zero, o, to.rest + at * size_t(k), to.xs + at * size_t(k / 4));
            }
            if (direct) return;
            m.isa->pack(a.codes, c, size_t(k), codes + size_t(r) * size_t(k));
            if (copied) std::memcpy(plain + size_t(r) * size_t(k), a.codes, size_t(c) * size_t(k));
        });
    }

    // Do the experts need the codes of their inputs besides the packed ones?
    bool kept() {
        if (!direct) return plain; // the last layer of a long pass can have a few rows
        if (m.aide) raw.resize(size_t(FEW) * size_t(D));
        return bool(m.aide);
    }

    // Code - zero as a sum of two signed bytes.
    static Row halve(const uint8_t* code, int k, int offset, uint8_t* x, int8_t* rest, int32_t* sum) {
        const uint8x8_t zero = vdup_n_u8(uint8_t(offset));
        for (int j = 0; j < k; j += 16) {
            const uint8x16_t y = vld1q_u8(code + j);
            const int16x8_t e = vreinterpretq_s16_u16(vsubl_u8(vget_low_u8(y), zero)),
                            d = vreinterpretq_s16_u16(vsubl_u8(vget_high_u8(y), zero));
            const int8x8_t s = vqmovn_s16(e), t = vqmovn_s16(d);
            vst1q_s8(reinterpret_cast<int8_t*>(x + j), vcombine_s8(s, t));
            vst1q_s8(rest + j, vcombine_s8(vqmovn_s16(vsubw_s8(e, s)), vqmovn_s16(vsubw_s8(d, t))));
            vst1q_s32(sum + j / 4, vpaddlq_s16(vpaddq_s16(e, d)));
        }
        return {reinterpret_cast<int8_t*>(x), rest, sum};
    }

    // f(panel, scratch, first row, rows) for all panels. Weights that are not in memory come in pieces, one after the
    // other.
    template <class Fn> void product(Matrix& t, int step, Fn&& f) {
        const auto some = [&](int first, int last) {
            z.pool.run((last - first + step - 1) / step, [&](int i, int id) {
                Arena& a = z.arena[size_t(id)];
                for (int p = first + i * step, e = std::min(last, p + step); p < e; p++) {
                    if (!direct && guest)
                        t.strips->unfold(p, sizes, *m.isa, a);
                    else if (!direct)
                        a.unfold(t.t, p);
                    for (int r = 0; r < n; r += CHUNKS) f(p, a, r, std::min(CHUNKS, n - r));
                }
            }, direct);
        };
        if (!m.feed || guest) {
            some(0, t.t.panels);
            return;
        }
        for (const Part& p : t.part) {
            t.t.base = m.feed->take(p.piece);
            some(p.first, p.last);
            m.feed->drop(p.piece);
        }
    }

    void dots(const Matrix& t, int p, Arena& a, int r, int c) {
        if (direct)
            tree_dot(t.t, p, c, few, a.acc);
        else
            a.multiply(*m.isa, codes + size_t(r) * size_t(t.t.k), c, size_t(t.t.k));
    }

    // Rows r .. r+c-1 times panel p, in units of the scale of the row times low, or high for the upper half of the
    // columns.
    void times(const Matrix& t, int p, Arena& a, int r, int c, float low, float high, float* out, int stride,
               bool add) {
        if (guest && direct) {
            t.strips->times(p, codes + size_t(r) * Fed::bytes(size_t(t.t.k)), c, out, size_t(stride), add);
            return;
        }
        dots(t, p, a, r, c);
        if (guest) {
            Crowd::results(a, c, &shift[size_t(r)], &scale[size_t(r)], t.strips->bias.data() + size_t(p) * size_t(R), out, size_t(stride), add);
            return;
        }
        neon_floats(a.acc, c, t.columns(p, direct ? nullptr : a.sum), &shift[size_t(r)], &scale[size_t(r)], low, high,
                    out, size_t(stride), add);
    }

    // The row of the input table for a token, compact files.
    void token(int64_t id, float* y, const uint8_t* from = nullptr) const { token(m, id, y, from); }

    static void token(const zd_model& m, int64_t id, float* y, const uint8_t* from = nullptr) {
        const int D = int(m.h.dim);
        if (m.guest) {
            need(id < m.guest->words.count, "invalid token");
            m.guest->words.read(id, size_t(D), y);
            return;
        }
        alignas(16) int16_t e[8192];
        float by;
        if (from || !m.recent.get(id, e, by)) {
            by = m.first.t.panels ? m.column(m.first, int(m.seat[id]), e, from) : m.column(m.table, int(m.where[id]), e, from);
            if (!from) m.recent.put(id, e, by);
        }
        const F u = vdupq_n_f32(by);
        const float* in = m.at<float>(m.h.input);
        for (int d = 0; d < D; d += 4)
            vst1q_f32(y + d, vmulq_f32(vcvtq_f32_s32(vmovl_s16(vld1_s16(e + d))), vmulq_f32(vld1q_f32(in + d), u)));
    }

    void embed(int first, int c, float* out, Range* v) {
        const F sc = vdupq_n_f32(m.h.scale);
        const float* n1 = m.l[0].n1;
        alignas(16) int16_t e[8192];
        for (int r = 0; r < c; r++) {
            const int64_t id = line[size_t(first + r)].token;
            float *y = x + size_t(first + r) * size_t(D), *b = out + size_t(r) * size_t(D);
            if (m.compact) {
                try {
                    token(id, y);
                } catch (...) {
                    broken = true;
                    return;
                }
                norm(y, m.l[0].h1, m.l[0].z1, b, 1, D, m.h.eps, v + r);
                continue;
            }
            m.column(m.table, int(id), e);
            // Squares in the order of the reference.
            const int16x8_t off = vdupq_n_s16(int16_t(m.table.t.top));
            F s[2] = {vdupq_n_f32(0), vdupq_n_f32(0)};
            for (int d = 0; d < D; d += 8) {
                const int16x8_t i = vsubq_s16(vld1q_s16(e + d), off);
                const F f[2] = {vmulq_f32(vcvtq_f32_s32(vmovl_s16(vget_low_s16(i))), sc),
                                vmulq_f32(vcvtq_f32_s32(vmovl_high_s16(i)), sc)};
                for (int j = 0; j < 2; j++) {
                    vst1q_f32(y + d + 4 * j, f[j]);
                    s[j] = vaddq_f32(s[j], vmulq_f32(f[j], f[j]));
                }
            }
            const F q = vdupq_n_f32(std::sqrt(vaddvq_f32(vaddq_f32(s[0], s[1])) / float(D) + m.h.eps));
            for (int d = 0; d < D; d += 4)
                vst1q_f32(b + d, vmulq_f32(vld1q_f32(n1 + d), vdivq_f32(vld1q_f32(y + d), q)));
            v[r] = span(b, D);
        }
    }

    // The inputs of the first product of a half of a layer.
    void input(int l, bool second) {
        const Layer& f = m.l[size_t(l)];
        encode(D, D, [&](int r, int c, Arena& a, Range* v) {
            const float* i = x + size_t(r) * size_t(D);
            if (!l && !second)
                embed(r, c, a.row, v);
            else if (m.compact)
                norm(i, second ? f.h2 : f.h1, second ? f.z2 : f.z1, a.row, c, D, m.h.eps, v);
            else
                norm(i, second ? f.n2 : f.n1, a.row, c, D, m.h.eps, v);
            for (int j = 0; j < c && guest && second && m.h.experts && !sizing; j++) // the router of a guest has ordinary numbers
                guest->route(l, a.row + size_t(j) * size_t(D), D, int(m.h.experts), reinterpret_cast<float*>(extra) + size_t(r + j) * size_t(m.h.experts));
            return a.row;
        });
    }

    // 16 hidden units from the 32 columns of a panel: silu(gate)*up*size-mean. In files of kind 3 the gates and what
    // they multiply have a limit. See also BOUNDED.
    void gate(const float* y, const float16_t* mean, const float16_t* size, float* o, Extent& e) const {
        for (int g = 0; g < 16; g += 4) {
            F u = vld1q_f32(y + g), v = vld1q_f32(y + 16 + g);
            if (size) {
                const F most = vdupq_n_f32(limit);
                u = vminq_f32(u, most);
                v = vmulq_f32(vmaxq_f32(vminq_f32(v, most), vnegq_f32(most)), load(size + g));
            } else if (bounded) {
                u = vminq_f32(u, vdupq_n_f32(BOUND));
                v = vaddq_f32(vmaxq_f32(vminq_f32(v, vdupq_n_f32(BOUND)), vdupq_n_f32(-BOUND)), vdupq_n_f32(1));
            }
            F t = vmulq_f32(vmulq_f32(u, sigmoid(bounded ? vmulq_n_f32(u, STEEP) : u)), v);
            if (mean) t = vsubq_f32(t, load(mean + g));
            vst1q_f32(o + g, t);
            e.lo = vminq_f32(e.lo, t);
            e.hi = vmaxq_f32(e.hi, t);
        }
    }

    // The option zd_prefer: a row takes experts that are in memory instead of others that are not much better. expert: the
    // best ones. If some of them are not there, `again` chooses with other scores. first: the first expert of the layer.
    // want: these others are useful for the next tokens. Else it is a forecast.
    template <class F>
    void prefer(const float* score, int first, const int* expert, bool want, F&& again) {
        const int E = int(m.h.experts), K = int(m.h.top);
        int best[32];
        std::copy_n(expert, K, best);
        const auto near = [&](int e) { return e < 0 || m.store->near(first + e); };
        if (std::all_of(best, best + K, near)) return;
        float v[1024], sum = 0, square = 0;
        for (int e = 0; e < E; e++) {
            sum += score[e];
            square += score[e] * score[e];
        }
        const float less = m.prefer * std::sqrt(std::max(0.f, square / float(E) - sum / float(E) * (sum / float(E))));
        for (int e = 0; e < E; e++) v[e] = near(e) ? score[e] : score[e] - less;
        again(v);
        for (int i = 0; want && i < K; i++)
            if (!near(best[i]) && std::find(expert, expert + K, best[i]) == expert + K) m.store->want(first + best[i]);
    }

    void prefer(const float* score, const uint8_t* gone, int first, int* expert, float* share, bool want, const float* real = nullptr) {
        prefer(score, first, expert, want, [&](const float* v) { choose(v, 1, gone, expert, share, real ? real : score); });
    }

    // Layers of experts. Every row goes to the `top` experts with the highest scores of the router and adds their
    // results, weighted by the softmax of these scores, in the order of the experts. SIGMOIDS: see there.

    struct User {
        int row, slot; // the expert is this one of the row
        float share;
    };

    struct Job {
        int expert, first, count; // users
        const uint8_t* at = nullptr;
        bool away = false; // it is on the GPU
    };

    std::vector<Job> job;
    std::vector<User> user;

    // SIGMOIDS: what decides who is taken, in place of the scores of a row, and the sigmoids, which the shares are made of.
    void judge(const Layer& f, float* score, float* real) const {
        for (int e = 0; e < int(m.h.experts); e += 4) {
            const F v = sigmoid(vld1q_f32(score + e));
            vst1q_f32(real + e, v);
            vst1q_f32(score + e, vaddq_f32(v, vld1q_f32(f.bias + e)));
        }
    }

    // The experts of c rows [c][slots] from their scores [c][experts]. -1: its share is too small.
    // gone: experts that cannot be asked, or null. real: the scores for the shares, if others decide who is taken. SIGMOIDS: see judge().
    void choose(const float* score, int c, const uint8_t* gone, int* expert, float* share, const float* real = nullptr) const {
        const int E = int(m.h.experts), K = int(m.h.top);
        for (int r = 0; r < c; r++, score += E, expert += slots, share += slots, real += real ? E : 0) {
            // The best ones so far, sorted. Equal scores: the lower number first.
            int k = 0;
            for (int e = 0; e < E; e++) {
                const float v = score[e];
                if ((k == K && !(v > share[K - 1])) || (gone && gone[e])) continue;
                int i = k < K ? k++ : K - 1;
                for (; i && v > share[i - 1]; i--) {
                    share[i] = share[i - 1];
                    expert[i] = expert[i - 1];
                }
                share[i] = v;
                expert[i] = e;
            }
            float top = share[0];
            for (int i = 1; i < K; i++) // by number
                for (int j = i; j && expert[j] < expert[j - 1]; j--) {
                    std::swap(expert[j], expert[j - 1]);
                    std::swap(share[j], share[j - 1]);
                }
            if (real) {
                for (int i = 0; i < K; i++) share[i] = real[expert[i]];
                top = *std::max_element(share, share + K);
            }
            float sum = 0;
            for (int i = 0; i < K; i++) {
                if (!sigmoids) share[i] = vgetq_lane_f32(power(vdupq_n_f32((share[i] - top) * 1.44269504f)), 0);
                sum += share[i];
            }
            for (int i = 0; i < K; i++) {
                share[i] /= sum;
                if (share[i] < m.skip) expert[i] = -1;
                if (sigmoids) share[i] *= m.muse.scale;
            }
            if (sigmoids) expert[K] = E, share[K] = 1;
        }
    }

    void experts(int l) {
        const Layer& f = m.l[size_t(l)];
        const int E = int(m.h.experts), K = slots, N = E + m.shared;
        float* score = reinterpret_cast<float*>(extra);
        float* const real = sigmoids ? score + size_t(n) * size_t(E) : nullptr;
        const auto of = [&](int r) { return real ? real + size_t(r) * size_t(E) : nullptr; };
        int* pick = reinterpret_cast<int*>(score + size_t(sigmoids ? 2 * n : n) * size_t(E));
        float* share = reinterpret_cast<float*>(pick + n * K);
        uint8_t* more = reinterpret_cast<uint8_t*>(share + n * K);
        if (!guest) // else these scores are there, see input()
            product(m.l[size_t(l)].m[2], 1, [&](int p, Arena& a, int r, int c) {
                times(f.m[2], p, a, r, c, 1, 1, score + size_t(r) * size_t(E) + p * R, E, false);
            });
        rows([&](int r, int c, Arena&) {
            for (int i = r; i < r + c && sigmoids; i++) judge(f, score + size_t(i) * size_t(E), of(i));
            choose(score + size_t(r) * size_t(E), c, m.without(l), pick + r * K, share + r * K, of(r));
        });
        if (foretold) m.foresight.learn(l, score + size_t(n - 1) * size_t(E));
        for (int r = 0; r < n && loose; r++)
            prefer(score + size_t(r) * size_t(E), m.without(l), l * N, pick + r * K, share + r * K, true, of(r));
        mixture(l, N, pick, share, more);
    }

    // Adds the results of these experts to x. E: experts of a layer in the file. more: working space.
    void mixture(int l, int E, const int* pick, const float* share, uint8_t* more) {
        const int K = slots;
        // The rows of every expert.
        std::vector<int>& at = seen;
        at.assign(size_t(E) + 1, 0);
        for (int i = 0; i < n * K; i++)
            if (pick[i] >= 0) at[size_t(pick[i]) + 1]++;
        job.clear();
        order.clear();
        crew.clear();
        for (int e = 0; e < E; e++) {
            const int c = at[size_t(e) + 1];
            at[size_t(e) + 1] += at[size_t(e)];
            if (!c) continue;
            job.push_back({l * E + e, at[size_t(e)], c});
            order.push_back(l * E + e);
            crew.push_back(c);
        }
        user.resize(size_t(n * K));
        for (int i = 0; i < n * K; i++)
            if (pick[i] >= 0) user[size_t(at[size_t(pick[i])]++)] = {i / K, i % K, share[i]};
        // An expert that counts little for all of a few rows does without its last bits.
        vague.assign(order.size(), 0);
        for (size_t i = 0; faint > 0 && i < job.size() - size_t(m.shared); i++) {
            const User* const its = &user[size_t(job[i].first)];
            vague[i] = std::all_of(its, its + job[i].count, [&](const User& u) { return u.share < faint; });
        }
        if (net) { // see fleet.hpp
            fleet();
            return;
        }
        m.store->plan(order.data(), crew.data(), int(order.size()), vague.data());
        for (Job& j : job) j.away = m.aide && m.store->far(j.expert);
        if (direct)
            couple(more);
        else
            crowd();
    }

    void fleet();

    std::vector<int> seen, order, crew; // crew: rows of every expert
    std::vector<uint8_t> vague;         // is it good enough without its last bits, see zd_rough?
    std::vector<float> hope, likely;    // largest share that an expert will probably have, how sure that is
    std::vector<float> certain;         // the same for every row
    bool foretold = false;

    // Before layer l: asks for the experts that this layer and the next ones will probably take. The routers know most
    // of them from the state that is there now, so the disk works while the attention is computed. Foresight says how sure
    // that is. One that is less sure than LIMIT is not read: it would take the place of others, also at the disk.
    static constexpr int AHEAD = Foresight::FAR;

    void foresee(int l) {
        static constexpr float LIMIT[AHEAD] = {1, 1.5f, 1.5f}; // measured with gpt-oss-20b
        foretold = m.store && m.ways.n && m.store->scarce();
        if (!foretold) return;
        // slots, K: those of a row, and those that the router chooses. The others are always there.
        const int E = int(m.h.experts), K = int(m.h.top), N = E + m.shared, layers = std::min(int(m.h.layers) - l, direct ? AHEAD : 1);
        const auto side = [&](int t) { return reinterpret_cast<const float16_t*>(m.ways.p) + size_t(t) * size_t(2 * D); };
        float* score = reinterpret_cast<float*>(extra);
        if (guest) {
            const auto one = [&](int i, Arena& a) {
                Range v;
                const int t = l + i / n;
                norm(x + size_t(i % n) * size_t(D), side(t), side(t) + D, a.row, 1, D, m.h.eps, &v);
                guest->route(t, a.row, D, E, score + size_t(i) * size_t(E));
            };
            z.pool.run(layers * n, [&](int i, int id) { one(i, z.arena[size_t(id)]); }, direct);
        } else if (direct) {
            const size_t wide = size_t(D);
            uint8_t* code = reinterpret_cast<uint8_t*>(score + size_t(layers * n) * size_t(E));
            Row in[AHEAD][FEW];
            float unit[AHEAD][FEW];
            const int32_t no[FEW] = {};
            for (int i = 0; i < layers; i++)
                for (int r = 0; r < n; r++, code += 7 * wide) {
                    Range v;
                    float* y = reinterpret_cast<float*>(code + 3 * wide);
                    norm(x + size_t(r) * wide, side(l + i), side(l + i) + D, y, 1, D, m.h.eps, &v);
                    const Quant q = quant(v);
                    zd::encode<false>(y, code, wide, q);
                    in[i][r] = halve(code, D, q.zero, code, reinterpret_cast<int8_t*>(code + wide),
                                     reinterpret_cast<int32_t*>(code + 2 * wide));
                    unit[i][r] = q.scale;
                }
            const int panels = E / R;
            z.pool.run(layers * panels, [&](int task, int id) {
                Arena& a = z.arena[size_t(id)];
                const int i = task / panels, p = task % panels;
                const Matrix& router = m.l[size_t(l + i)].m[2]; // in one piece that stays
                tree_dot(router.t, p, n, in[i], a.acc);
                neon_floats(a.acc, n, router.columns(p, nullptr), no, unit[i], 1, 1,
                            score + size_t(i * n) * size_t(E) + p * R, size_t(E), false);
            });
        } else {
            const bool keep = std::exchange(copied, false);
            encode(D, D, [&](int r, int c, Arena& a, Range* v) {
                norm(x + size_t(r) * size_t(D), side(l), side(l) + D, a.row, c, D, m.h.eps, v);
                return a.row;
            });
            copied = keep;
            product(m.l[size_t(l)].m[2], 1, [&](int p, Arena& a, int r, int c) {
                times(m.l[size_t(l)].m[2], p, a, r, c, 1, 1, score + size_t(r) * size_t(E) + p * R, E, false);
            });
        }
        const int count = layers * n;
        float* const real = score + size_t(count) * size_t(E); // SIGMOIDS
        int* pick = reinterpret_cast<int*>(real + size_t(sigmoids ? count : 0) * size_t(E));
        float* share = reinterpret_cast<float*>(pick + count * slots);
        certain.resize(size_t(count * slots));
        const auto some = [&](int r, int c) {
            for (const int end = r + c; r < end; r++) {
                const int i = r / n, t = l + i;
                const uint8_t* gone = m.without(t);
                float* const s = score + size_t(r) * size_t(E);
                float* const v = sigmoids ? real + size_t(r) * size_t(E) : nullptr;
                if (v) judge(m.l[size_t(t)], s, v);
                const float* miss = m.foresight.missed(t, i);
                for (int e = 0; e < E; e++) s[e] += miss[e];
                if (r % n == n - 1) m.foresight.tell(t, i, s);
                const auto decide = [&](const float* by) {
                    int* const p = pick + r * slots;
                    const float* const part = share + r * slots;
                    choose(by, 1, gone, p, share + r * slots, v ? v : by == s ? nullptr : s);
                    float next = -1e30f; // the best one of the others
                    for (int e = 0; e < E; e++)
                        if (!(gone && gone[e]) && std::find(p, p + K, e) == p + K) next = std::max(next, by[e]);
                    for (int k = 0; k < K; k++) {
                        if (p[k] < 0) continue;
                        // its share must be large enough, too
                        const float above = m.skip <= 0 ? 1e30f : v ? v[p[k]] * (1 - m.skip * m.muse.scale / part[k]) : std::log(part[k] / m.skip);
                        certain[size_t(r * slots + k)] = m.foresight.sure(t, i, std::min(by[p[k]] - next, above));
                    }
                };
                decide(s);
                if (loose) prefer(s, t * N, pick + r * slots, false, decide);
            }
        };
        if (direct)
            some(0, count);
        else
            rows([&](int r, int c, Arena&) { some(r, c); });
        order.clear();
        vague.clear();
        for (int i = 0; i < layers; i++) {
            hope.assign(size_t(N), 0);
            likely.assign(size_t(N), -1);
            for (int j = i * n * slots; j < (i + 1) * n * slots; j++)
                if (pick[j] >= 0) {
                    hope[size_t(pick[j])] = std::max(hope[size_t(pick[j])], share[j]);
                    likely[size_t(pick[j])] = pick[j] == E ? 1e30f : std::max(likely[size_t(pick[j])], std::max(certain[size_t(j)], 0.f));
                }
            const size_t first = order.size();
            for (int e = 0; e < N; e++)
                if (likely[size_t(e)] >= 0) order.push_back((l + i) * N + e);
            std::sort(order.begin() + ptrdiff_t(first), order.end(), [&](int a, int b) {
                const float u = likely[size_t(a % N)], v = likely[size_t(b % N)];
                return u != v ? u > v : a < b;
            });
            for (size_t j = first; j < order.size(); j++) {
                const size_t e = size_t(order[j] % N);
                vague.push_back(uint8_t((hope[e] < faint ? 1 : 0) | (likely[e] < LIMIT[i] ? 2 : 0)));
            }
        }
        m.store->foresee(order.data(), int(order.size()), vague.data());
    }

    // The weights of a job. False: the pass has failed.
    bool fetch(Job& j) {
        j.at = ask(j.expert, false);
        return j.at;
    }

    const uint8_t* ask(int expert, bool more) {
        try {
            return m.store->take(expert, more);
        } catch (...) {
            broken = true;
            return nullptr;
        }
    }

    // Up to CHUNKS rows of an expert.
    struct Chore {
        int job, at, count;
        int place;   // where its results wait on the shelf, in rows. -1: they have no room there
        int before;  // so many chores must be added before this place is free
        int lap;     // how often the places had begun again
        const float* from;
        int trip = -1, spot = 0; // if a GPU computes it: with which others, and its number among them
    };

    // Many rows of experts that are on the GPU: it gets as many chores at once as there is room for, and the next ones when
    // the results of these have been fetched.
    struct Trip {
        std::vector<AideJob> job;
        int left = 0; // chores whose results are still there
    };

    std::vector<Trip> trips;
    std::vector<int> theirs; // the rows of all users

    void travel() {
        trips.clear();
        if (std::none_of(job.begin(), job.end(), [](const Job& j) { return j.away; })) return;
        theirs.resize(user.size());
        for (size_t i = 0; i < user.size(); i++) theirs[i] = user[i].row;
        int full = m.aide->most();
        for (Chore& t : chore) {
            const Job& j = job[size_t(t.job)];
            if (!j.away) continue;
            const int c = (t.count + 7) / 8 * 8;
            if (full + c > m.aide->most()) {
                trips.emplace_back();
                full = 0;
            }
            full += c;
            t.trip = int(trips.size()) - 1;
            t.spot = trips.back().left++;
            trips.back().job.push_back({j.expert, t.count, &theirs[size_t(j.first + t.at)], 0});
        }
    }

    std::vector<Chore> chore;
    std::vector<uint8_t> stage; // of the chores: OPEN, then READY, or FAILED
    std::vector<int> undone;    // chores of every job that are not computed yet
    enum : uint8_t { OPEN, READY, FAILED };

    // Many rows: every thread takes some rows of an expert. The results are added in the order of the experts, so the
    // sums do not depend on the threads. But nobody waits for that: results that come too early are put aside, and who
    // finishes those before them adds them, too.
    void crowd() {
        chore.clear();
        undone.clear();
        // The places follow each other in the order of the chores and begin again at the end of the room. The chores
        // before `done` are in the way of the next place.
        const int rows = int(std::min(shelves, size_t(1) << 20));
        int at = 0, lap = 0, done = 0;
        for (int i = 0; i < int(job.size()); i++) {
            undone.push_back((job[size_t(i)].count + CHUNKS - 1) / CHUNKS);
            for (int k = 0; k < job[size_t(i)].count; k += CHUNKS) {
                const int c = std::min(CHUNKS, job[size_t(i)].count - k), t = int(chore.size());
                if (at + c > rows) at = 0, lap++;
                const bool fits = c <= rows;
                const auto way = [&](const Chore& o) { return o.lap < lap - 1 || (o.lap == lap - 1 && o.place < at + c); };
                while (fits && done < t && way(chore[size_t(done)])) done++;
                chore.push_back({i, k, c, fits ? at : -1, fits ? done : t, lap, nullptr});
                if (fits) at += c;
            }
        }
        const int all = int(chore.size());
        stage.assign(size_t(all), OPEN);
        travel();
        std::vector<int32_t> zero;
        for (int r = 0; r < n && !trips.empty(); r++) zero.push_back(m.isa->bias - shift[size_t(r)]);
        std::mutex door;
        std::condition_variable next;
        int trip = 0;                 // the one that the GPU has now
        const float* there = nullptr; // its results
        std::string wrong;
        const auto check = [&](const char* error) {
            if (!error) return;
            broken = true;
            if (wrong.empty()) wrong = error;
        };
        const auto send = [&] {
            Trip& o = trips[size_t(trip)];
            there = nullptr;
            check(m.aide->start(plain, scale.data(), zero.data(), n, o.job.data(), int(o.job.size())));
        };
        if (!trips.empty()) send();
        const auto back = [&](const Chore& t, float* to) { // the results of a chore from there
            Trip& o = trips[size_t(t.trip)];
            const float* from;
            {
                std::unique_lock<std::mutex> g(door);
                next.wait(g, [&] { return trip == t.trip; });
                if (!there && !broken) check(m.aide->finish(&there));
                from = broken ? nullptr : there;
            }
            if (from) std::memcpy(to, from + size_t(o.job[size_t(t.spot)].place) * size_t(D), size_t(t.count) * size_t(D) * 4);
            std::lock_guard<std::mutex> g(door);
            if (--o.left || ++trip == int(trips.size())) return;
            if (!broken) send();
            next.notify_all();
        };
        std::atomic<int> due{0}; // the chore that is added next
        std::atomic<bool> adding{false};
        const auto add = [&](const Chore& t, const float* y) {
            const User* u = &user[size_t(job[size_t(t.job)].first + t.at)];
            for (int k = 0; k < t.count; k++, y += D) {
                float* o = x + size_t(u[k].row) * size_t(D);
                for (int d = 0; d < D; d += 4)
                    vst1q_f32(o + d, vfmaq_n_f32(vld1q_f32(o + d), vld1q_f32(y + d), u[k].share));
            }
        };
        // Adds everything that is due, if nobody else does that now.
        const auto drain = [&] {
            const auto now = [&](int i) { return i < all ? __atomic_load_n(&stage[size_t(i)], __ATOMIC_SEQ_CST) : uint8_t(OPEN); };
            int i;
            do {
                if (adding.exchange(true)) return;
                i = due.load(std::memory_order_relaxed);
                for (uint8_t s; (s = now(i)) != OPEN;) {
                    if (s == READY) add(chore[size_t(i)], chore[size_t(i)].from);
                    publish(due, ++i);
                }
                adding.store(false);
            } while (now(i) != OPEN); // it came in between, and who made it has gone
        };
        const auto patient = [&](auto&& enough) { // waits until `due` is enough
            for (Moment moment;;) {
                const int v = due.load(std::memory_order_acquire);
                if (enough(v)) return v;
                if (!moment.over())
                    doze(due, v);
                else
                    due.wait(v, std::memory_order_acquire);
            }
        };
        z.pool.run(all, [&](int i, int id) {
            Arena& a = z.arena[size_t(id)];
            Chore& t = chore[size_t(i)];
            const Job& j = job[size_t(t.job)];
            const uint8_t* p = nullptr;
            if (j.away)
                back(t, a.sent);
            else if (!broken)
                p = ask(j.expert, t.at);
            if (p && guest)
                visit(j.expert, p, &user[size_t(j.first + t.at)], t.count, a);
            else if (p)
                chunk(expert(p), &user[size_t(j.first + t.at)], t.count, a);
            const bool last = __atomic_sub_fetch(&undone[size_t(t.job)], 1, __ATOMIC_RELAXED) == 0, good = p || (j.away && !broken);
            if (p) m.store->drop(j.expert, !last);
            if (j.away && last) m.store->release(j.expert);
            // Not their turn: they are put aside as soon as there is room.
            t.from = a.sent;
            if (good && patient([&](int v) { return v == i || v >= t.before; }) != i) {
                float* o = shelf + size_t(t.place) * size_t(D);
                std::memcpy(o, a.sent, size_t(t.count) * size_t(D) * 4);
                t.from = o;
            }
            __atomic_store_n(&stage[size_t(i)], good ? READY : FAILED, __ATOMIC_SEQ_CST);
            drain();
            // Its own memory is free again if these results were added from there.
            if (t.from == a.sent) patient([&](int v) { return v > i; });
        });
        if (!wrong.empty()) fail(wrong.c_str());
    }

    Expert expert(const uint8_t* p) const { return {p, D, M, m.h.kind == 3, m.h.ways}; }

    // The results of an expert for c rows, into a.sent.
    void chunk(const Expert& e, const User* u, int c, Arena& a) {
        float own[CHUNKS];
        int32_t move[CHUNKS];
        const bool light = c <= FEW && !(m.flags & ZD_SCALAR);
        Row some[FEW];
        // Rows k .. k+31 of codes in a.codes, with these zero points.
        const auto give = [&](int k, int count, int size, const int* zero) {
            if (!light) {
                for (int i = 0; i < count; i++) move[k + i] = m.isa->bias - zero[i];
                m.isa->pack(a.codes, count, size_t(size), a.many + size_t(k) * size_t(size));
                return;
            }
            for (int i = 0; i < count; i++) {
                move[i] = 0;
                uint8_t* o = a.codes + i * size;
                some[i] = halve(o, size, zero[i], o, a.rest + i * size, a.xs + i * (size / 4));
            }
        };
        const auto panel = [&](int part, int p) {
            const Tree& t = e.t[part];
            if (light)
                tree_dot(t, p, c, some, a.acc);
            else {
                a.unfold(t, p);
                a.multiply(*m.isa, a.many, c, size_t(t.k));
            }
            neon_floats(a.acc, c, e.columns(part, p, light ? nullptr : a.sum), move, own, 1, 1, a.row, R, false);
        };
        int zero[R];
        for (int k = 0; k < c; k += R) {
            const int count = std::min(R, c - k);
            for (int i = 0; i < count; i++) {
                const size_t r = size_t(u[k + i].row);
                std::memcpy(a.codes + i * D, plain + r * size_t(D), size_t(D));
                own[k + i] = scale[r];
                zero[i] = m.isa->bias - shift[r];
            }
            give(k, count, D, zero);
        }
        Extent v[CHUNKS];
        std::fill_n(v, c, Extent{vdupq_n_f32(0), vdupq_n_f32(0)});
        for (int p = 0; p < e.t[0].panels; p++) {
            panel(0, p);
            for (int i = 0; i < c; i++)
                gate(a.row + i * R, e.mean + p * 16, e.size ? e.size + p * 16 : nullptr, a.units + i * M + p * 16, v[i]);
        }
        for (int k = 0; k < c; k += R) {
            const int count = std::min(R, c - k);
            for (int i = 0; i < count; i++) {
                const Quant q = quant({vminvq_f32(v[k + i].lo), vmaxvq_f32(v[k + i].hi)});
                own[k + i] = q.scale;
                zero[i] = q.zero;
                zd::encode<false>(a.units + (k + i) * M, a.codes + i * M, size_t(M), q);
            }
            give(k, count, M, zero);
        }
        for (int p = 0; p < e.t[1].panels; p++) {
            panel(1, p);
            for (int i = 0; i < c; i++) std::memcpy(a.sent + i * D + p * R, a.row + i * R, R * 4);
        }
    }

    // Parts of an expert of a guest: 16 hidden units from 16*p on, into a.row and from there to units [c][M], and 32 results from 32*p on into a.row.
    void inner(int id, const uint8_t* at, int p, const Fed* in, int c, Arena& a, float* units) {
        const size_t E = size_t(m.h.experts), e = size_t(id) % E;
        const Guest::Level& y = guest->level[size_t(id) / E];
        Extent unused{vdupq_n_f32(0), vdupq_n_f32(0)};
        for (size_t j = 0; j < 2; j++)
            strips(*y.kind[j], at + guest->part[size_t(id)][j] + size_t(p) * 16 * y.strip[j], y.strip[j], D, 16, in, c,
                   y.bias[j] ? y.bias[j] + e * size_t(M) + size_t(p) * 16 : nullptr, a.row + 16 * j, size_t(R));
        for (int i = 0; i < c; i++) gate(a.row + i * R, nullptr, nullptr, units + size_t(i) * size_t(M) + p * 16, unused);
    }
    void outer(int id, const uint8_t* at, int p, const Fed* in, int c, Arena& a) {
        const size_t E = size_t(m.h.experts), e = size_t(id) % E;
        const Guest::Level& y = guest->level[size_t(id) / E];
        strips(*y.kind[2], at + guest->part[size_t(id)][2] + size_t(p * R) * y.strip[2], y.strip[2], M, R, in, c,
               y.bias[2] ? y.bias[2] + e * size_t(D) + p * R : nullptr, a.row, size_t(R));
    }

    // chunk() for an expert of a guest.
    void visit(int id, const uint8_t* at, const User* u, int c, Arena& a) {
        if (c > FEW) {
            visits(id, at, u, c, a);
            return;
        }
        Fed in[FEW];
        for (int i = 0; i < c; i++) in[i] = Fed(codes + size_t(u[i].row) * Fed::bytes(size_t(D)), size_t(D));
        for (int p = 0; p < M / 16; p++) inner(id, at, p, in, c, a, a.units);
        for (int i = 0; i < c; i++) {
            uint8_t* const o = a.many + size_t(i) * Fed::bytes(size_t(M));
            feed(a.units + size_t(i) * size_t(M), size_t(M), o);
            in[i] = Fed(o, size_t(M));
        }
        for (int p = 0; p < D / R; p++) {
            outer(id, at, p, in, c, a);
            for (int i = 0; i < c; i++) std::memcpy(a.sent + i * D + p * R, a.row + i * R, R * 4);
        }
    }

    // The same with unpacked weights.
    void visits(int id, const uint8_t* at, const User* u, int c, Arena& a) {
        const size_t E = size_t(m.h.experts), e = size_t(id) % E;
        const Guest::Level& y = guest->level[size_t(id) / E];
        const auto& part = guest->part[size_t(id)];
        float own[CHUNKS], bias[R] = {};
        int32_t move[CHUNKS];
        for (int k = 0; k < c; k += R) {
            const int count = std::min(R, c - k);
            for (int i = 0; i < count; i++) {
                const size_t r = size_t(u[k + i].row);
                std::memcpy(a.codes + i * D, plain + r * size_t(D), size_t(D));
                own[k + i] = scale[r];
                move[k + i] = shift[r];
            }
            m.isa->pack(a.codes, count, size_t(D), a.many + size_t(k) * size_t(D));
        }
        // Products with the strips that begin at these 32 places, for inputs with these sizes. Results [c][32] in a.row.
        const uint8_t* strip[R];
        const auto once = [&](const Blocks* const* kind, int k, const Sizes& of) {
            Crowd::unfold(kind, strip, size_t(k), of, *m.isa, a);
            a.multiply(*m.isa, a.many, c, size_t(k));
            Crowd::results(a, c, move, own, bias, a.row, R, false);
        };
        Extent unused{vdupq_n_f32(0), vdupq_n_f32(0)};
        for (int p = 0; p < M; p += 16) {
            for (size_t j = 0; j < 2; j++)
                for (size_t i = 0; i < 16; i++) {
                    strip[16 * j + i] = at + part[j] + (size_t(p) + i) * y.strip[j];
                    if (y.bias[j]) bias[16 * j + i] = y.bias[j][e * size_t(M) + size_t(p) + i];
                }
            once(y.kind, D, sizes);
            for (int i = 0; i < c; i++) gate(a.row + i * R, nullptr, nullptr, a.units + i * M + p, unused);
        }
        thread_local Sizes hidden;
        hidden.start(size_t(M), 1);
        hidden.look(0, a.units, c, size_t(M));
        hidden.end();
        for (int k = 0; k < c; k += R) {
            const int count = std::min(R, c - k);
            for (int i = 0; i < count; i++) {
                const Quant q = hidden.code(a.units + (k + i) * M, a.codes + i * M);
                own[k + i] = q.scale;
                move[k + i] = m.isa->bias - q.zero;
            }
            m.isa->pack(a.codes, count, size_t(M), a.many + size_t(k) * size_t(M));
        }
        const Blocks* const last[2] = {y.kind[2], y.kind[2]};
        std::fill_n(bias, R, 0.f);
        for (int p = 0; p < D; p += R) {
            for (size_t i = 0; i < size_t(R); i++) {
                strip[i] = at + part[2] + (size_t(p) + i) * y.strip[2];
                if (y.bias[2]) bias[i] = y.bias[2][e * size_t(D) + size_t(p) + i];
            }
            once(last, M, hidden);
            for (int i = 0; i < c; i++) std::memcpy(a.sent + i * D + p, a.row + i * R, R * 4);
        }
    }

    std::function<void()> meanwhile; // something else that one of the threads can do in couple()

    // A few rows: all threads share the panels of the experts. more: working space.
    void couple(uint8_t* more) {
        constexpr int A1 = 8, A2 = 8; // panels of a task
        const int K = slots, N = n * K, P1 = 2 * M / R, P2 = D / R, T1 = (P1 + A1 - 1) / A1, T2 = (P2 + A2 - 1) / A2;
        float *units = reinterpret_cast<float*>(more), *out = units + size_t(N) * size_t(M);
        uint8_t* code = reinterpret_cast<uint8_t*>(out + size_t(N) * size_t(D));
        int8_t* rest = reinterpret_cast<int8_t*>(code + size_t(N) * size_t(M));
        int32_t* sum = reinterpret_cast<int32_t*>(rest + size_t(N) * size_t(M));

        // One that is used now: its weights, tasks that are left of the first step.
        struct Live {
            std::atomic<int> taken{0}, left, ends;
            std::atomic<const uint8_t*> at{nullptr};
            Row row[FEW];
            float scale[FEW];
        };

        static const uint8_t none = 0;
        // The GPU computes its experts at the same time.
        const auto far = std::stable_partition(job.begin(), job.end(), [](const Job& j) { return !j.away; });
        std::vector<AideJob> sent;
        int rows[FEW * 32];
        for (auto j = far; j != job.end(); ++j) {
            for (int k = j->first; k < j->first + j->count; k++) rows[k] = user[size_t(k)].row;
            sent.push_back({j->expert, j->count, rows + j->first, 0});
        }
        if (!sent.empty()) {
            const char* error = m.aide->start(raw.data(), scale.data(), origin, n, sent.data(), int(sent.size()));
            if (error) fail(error);
        }
        const int J = int(far - job.begin()), most = std::min(J, m.store->fit());
        // Those that are in memory come first.
        std::stable_partition(job.begin(), far, [&](const Job& j) { return m.store->ready(j.expert); });
        std::unique_ptr<Live[]> live(new Live[size_t(most)]);
        const int32_t no[FEW] = {};
        for (int from = 0; from < J; from += most) {
            const int count = std::min(most, J - from);
            int here = 0;
            for (int i = 0; i < count; i++) {
                live[size_t(i)].taken = 0;
                live[size_t(i)].at = nullptr;
                live[size_t(i)].left = T1;
                live[size_t(i)].ends = T2;
                here += m.store->ready(job[size_t(from + i)].expert);
            }
            const int other = meanwhile && !from;
            z.pool.run(other + count * (T1 + T2), [&](int task, int id) {
                if (task < other) return meanwhile();
                task -= other;
                Arena& a = z.arena[size_t(id)];
                // First both steps of all experts that are in memory, then one after the other.
                int i, part;
                if (task < here * T1) {
                    i = task / T1;
                    part = task % T1;
                } else if (task < here * (T1 + T2)) {
                    i = (task - here * T1) / T2;
                    part = T1 + (task - here * T1) % T2;
                } else {
                    i = task / (T1 + T2);
                    part = task % (T1 + T2);
                }
                Live& y = live[size_t(i)];
                Job& j = job[size_t(from + i)];
                const User* u = &user[size_t(j.first)];
                const uint8_t* at = y.at.load(std::memory_order_acquire);
                if (!at) {
                    if (!y.taken.exchange(1, std::memory_order_acq_rel)) {
                        fetch(j);
                        publish(y.at, at = j.at ? j.at : &none);
                    } else
                        while (!(at = y.at.load(std::memory_order_acquire))) y.at.wait(nullptr, std::memory_order_acquire);
                }
                const bool good = at != &none;
                const int c = j.count;
                if (part < T1) {
                    if (good && guest) {
                        Fed in[FEW];
                        for (int k = 0; k < c; k++) in[k] = Fed(codes + size_t(u[k].row) * Fed::bytes(size_t(D)), size_t(D));
                        for (int p = part * A1; p < std::min(P1, (part + 1) * A1); p++) inner(j.expert, at, p, in, c, a, units + size_t(j.first) * size_t(M));
                    } else if (good) {
                        const Expert e = expert(at);
                        Row in[FEW];
                        float own[FEW];
                        Extent unused{vdupq_n_f32(0), vdupq_n_f32(0)};
                        for (int k = 0; k < c; k++) {
                            in[k] = few[u[k].row];
                            own[k] = scale[size_t(u[k].row)];
                        }
                        for (int p = part * A1; p < std::min(P1, (part + 1) * A1); p++) {
                            tree_dot(e.t[0], p, c, in, a.acc);
                            neon_floats(a.acc, c, e.columns(0, p, nullptr), no, own, 1, 1, a.row, R, false);
                            for (int k = 0; k < c; k++)
                                gate(a.row + k * R, e.mean + p * 16, e.size ? e.size + p * 16 : nullptr,
                                     units + size_t(j.first + k) * size_t(M) + p * 16, unused);
                        }
                    }
                    if (y.left.fetch_sub(1, std::memory_order_acq_rel) != 1) return;
                    for (int k = 0; k < c && good; k++) {
                        const size_t b = size_t(j.first + k) * size_t(M);
                        if (guest) {
                            feed(units + b, size_t(M), code + size_t(j.first + k) * Fed::bytes(size_t(M)));
                            continue;
                        }
                        const Quant q = quant(span(units + b, M));
                        zd::encode<false>(units + b, code + b, size_t(M), q);
                        y.row[k] = halve(code + b, M, q.zero, code + b, rest + b, sum + b / 4);
                        y.scale[k] = q.scale;
                    }
                    publish(y.left, -1);
                    return;
                }
                for (int v; (v = y.left.load(std::memory_order_acquire)) != -1;) y.left.wait(v, std::memory_order_acquire);
                if (good && guest) {
                    Fed in[FEW];
                    for (int k = 0; k < c; k++) in[k] = Fed(code + size_t(j.first + k) * Fed::bytes(size_t(M)), size_t(M));
                    for (int p = (part - T1) * A2; p < std::min(P2, (part - T1 + 1) * A2); p++) {
                        outer(j.expert, at, p, in, c, a);
                        for (int k = 0; k < c; k++)
                            std::memcpy(out + size_t(u[k].row * K + u[k].slot) * size_t(D) + p * R, a.row + k * R, R * 4);
                    }
                } else if (good) {
                    const Expert e = expert(at);
                    for (int p = (part - T1) * A2; p < std::min(P2, (part - T1 + 1) * A2); p++) {
                        tree_dot(e.t[1], p, c, y.row, a.acc);
                        neon_floats(a.acc, c, e.columns(1, p, nullptr), no, y.scale, 1, 1, a.row, R, false);
                        for (int k = 0; k < c; k++)
                            std::memcpy(out + size_t(u[k].row * K + u[k].slot) * size_t(D) + p * R, a.row + k * R, R * 4);
                    }
                }
                if (y.ends.fetch_sub(1, std::memory_order_acq_rel) == 1 && good) m.store->drop(j.expert);
            });
        }
        if (broken) return;
        float share[FEW * 32] = {}; // 0: left out
        const float* from[FEW * 32];
        for (int i = 0; i < N; i++) from[i] = out + size_t(i) * size_t(D);
        for (const Job& j : job)
            for (int k = j.first; k < j.first + j.count; k++) share[user[size_t(k)].row * K + user[size_t(k)].slot] = user[size_t(k)].share;
        if (!sent.empty()) {
            const float* there;
            if (const char* error = m.aide->finish(&there)) fail(error);
            for (size_t i = 0; i < sent.size(); i++) {
                const Job& j = far[ptrdiff_t(i)];
                for (int k = 0; k < j.count; k++) {
                    const User& u = user[size_t(j.first + k)];
                    from[u.row * K + u.slot] = there + size_t(sent[i].place + k) * size_t(D);
                }
                m.store->release(j.expert);
            }
        }
        // The results lie in the caches of many cores, so these add them up together, too.
        constexpr int SOME = 256;
        z.pool.run((D + SOME - 1) / SOME, [&](int i, int) {
            const int end = std::min(D, (i + 1) * SOME);
            for (int r = 0; r < n; r++) {
                float* o = x + size_t(r) * size_t(D);
                for (int k = 0; k < K; k++) {
                    const float *y = from[r * K + k], s = share[r * K + k];
                    for (int d = i * SOME; d < end && s; d += 4) vst1q_f32(o + d, vfmaq_n_f32(vld1q_f32(o + d), vld1q_f32(y + d), s));
                }
            }
        });
    }

    // The query of head h of row r, later its result.
    float* head(int r, int h) const { return w + size_t(r) * size_t(width) + h * hd; }

    // Exact files: the keys (even k) or values (odd k) of key/value head k/2 as integers.
    int32_t* sums(int r, int k) const { return reinterpret_cast<int32_t*>(head(r, H + (k & 1 ? G : 0) + k / 2)); }

    // Turns queries by their position and, in compact files, writes the cache rows. The rows share a session and 32
    // positions.
    void turn(int l, int r, int e) {
        const Layer& f = m.l[size_t(l)];
        const int first = line[size_t(r)].place % R;
        const int T = 32 * S; // pairs of dimensions
        const bool placed = m.placed(l);
        float t[R][2][WIDE / 2];
        for (int i = r; i < e; i++) {
            if (!placed) {
                for (int j = 0; j < H && f.nq; j++) unit(head(i, j), f.nq + j / group * hd, head(i, j), hd, m.h.eps);
                continue;
            }
            const size_t pos = size_t(line[size_t(i)].pos);
            float *c = t[i - r][0], *s = t[i - r][1];
            if (m.compact) {
                // Sum of two angles.
                const size_t near = pos % 128 * size_t(T), far = (128 + pos / 128) * size_t(T);
                const float *c0 = m.at<float>(m.h.cos) + near, *s0 = m.at<float>(m.h.sin) + near,
                            *c1 = m.at<float>(m.h.cos) + far, *s1 = m.at<float>(m.h.sin) + far;
                for (int d = 0; d < T; d += 4) {
                    const F a0 = vld1q_f32(c0 + d), b0 = vld1q_f32(s0 + d), a1 = vld1q_f32(c1 + d),
                            b1 = vld1q_f32(s1 + d);
                    vst1q_f32(c + d, vsubq_f32(vmulq_f32(a0, a1), vmulq_f32(b0, b1)));
                    vst1q_f32(s + d, vaddq_f32(vmulq_f32(b0, a1), vmulq_f32(a0, b1)));
                }
            } else {
                const float* o = m.at<float>(m.h.turn) + pos / 16 * 1024 + pos % 16;
                for (int d = 0; d < 32; d++) {
                    c[d] = o[d * 16];
                    s[d] = o[512 + d * 16];
                }
            }
            for (int j = 0; j < H; j++) {
                float* q = head(i, j);
                if (f.nq) unit(q, f.nq + j / group * hd, q, hd, m.h.eps);
                rope(q, q, c, s, m.compact ? 16 : 32, hd);
            }
        }
        if (!m.compact) return;
        const zd_session& s = *line[size_t(r)].s;
        for (int j = 0; j < G; j++) {
            const Slot& c = f.slot[size_t(j)];
            alignas(16) uint8_t room[R * Rows::MOST];
            // Rows that may be kept later stay in memory.
            Rows to(room, R, hd, kd);
            if (line[size_t(r)].way) to = tried(s, l, j).from(line[size_t(r)].place - s.n);
            for (int i = 0; i < e - r; i++) {
                float key[WIDE], *k = head(r + i, H + j);
                if (f.nk) unit(k, f.nk + j * hd, k, hd, m.h.eps);
                if (placed) rope(k, key, t[i][0], t[i][1], 16, hd);
                to.ks[i] = guest ? guest->scale[size_t(l * G + j)].key(placed ? key : k, hd, to.k + i * kd) : bytes(placed ? key : k, c.k, S, to.k + i * hd);
                to.vs[i] = bytes(head(r + i, H + G + j), c.v, S, to.v + i * hd);
            }
            put(c, s.record(l, line[size_t(r)].place / R), first, e - r, to);
        }
    }

    // Compact files: keys and values of one head as integers, before they are packed, and their scales.
    struct Rows {
        static constexpr size_t MOST = 2 * WIDE + 8; // bytes of a row

        int hd, kd;
        int8_t *k, *v;
        float16_t *ks, *vs;

        Rows(uint8_t* p, int count, int dimensions, int key) : hd(dimensions), kd(key) {
            k = reinterpret_cast<int8_t*>(p);
            v = k + count * kd;
            ks = reinterpret_cast<float16_t*>(v + count * hd);
            vs = ks + count;
        }

        Rows from(int row) const {
            Rows o = *this;
            o.k += row * kd;
            o.v += row * hd;
            o.ks += row;
            o.vs += row;
            return o;
        }
    };

    void put(const Slot& c, uint8_t* record, int first, int rows, const Rows& from) const {
        float16_t* top = reinterpret_cast<float16_t*>(record + c.at);
        uint8_t* to = record + c.at + Slot::scales;
        std::copy_n(from.ks, rows, top + first);
        std::copy_n(from.vs, rows, top + R + first);
        for (int i = 0; i < S; to += c.k[i++].bytes)
            cache_write(c.k[i], to, first, rows, from.k + i * HD, false, size_t(kd));
        if (kd > hd) {
            for (int i = 0; i < rows; i++) std::memcpy(to + (first + i) * Scale::MORE, from.k + i * kd + hd, size_t(Scale::MORE));
            to += R * Scale::MORE;
        }
        for (int i = 0; i < S; to += c.v[i++].bytes)
            cache_write(c.v[i], to, first, rows, from.v + i * HD, true, size_t(hd));
    }

    // Unpacks keys: [slices][16 groups][8 x 4 positions][4], and one more group with second digits.
    void keys(const Slot& c, const uint8_t* p, int8_t* to) const {
        for (int i = 0; i < S; p += c.k[i++].bytes) cache_read(c.k[i], p, to + i * R * HD, {8 * 4 * R, 4 * R, 16});
        if (kd > hd) std::memcpy(to + R * hd, p, size_t(R * Scale::MORE));
    }

    // A query as whole numbers of two digits, which meet the kd bytes of a key: first the high ones, then the others. Returns their unit.
    float asks(int l, int r, int h, int8_t* to) const {
        const float* q = head(r, h);
        if (!guest) return digits(q, to, to + hd, hd);
        alignas(16) float y[WIDE + 16];
        alignas(16) int8_t hi[WIDE + 16], lo[WIDE + 16];
        guest->scale[size_t(l * G + h / group)].query(q, hd, y);
        const float unit = digits(y, hi, lo, hd + 16);
        std::memcpy(to, hi, size_t(kd));
        std::memcpy(to + kd, lo, size_t(kd));
        return unit;
    }

    // Unpacks values. They become a part of panels that are `half` bytes apart, with 32 dimensions each.
    void values(const Slot& c, const uint8_t* p, int8_t* to, size_t half) const {
        for (int i = 0; i < S; p += c.v[i++].bytes) cache_read(c.v[i], p, to + size_t(2 * i) * half, {half, 16, 4 * R});
    }

    // The keys and values of a pass with branches, until some are kept. Exact files: for every layer the scales of the
    // rows, then their integers.
    Rows tried(const zd_session& s, int l, int j) const {
        const size_t count = s.parent.size();
        return {s.tried.p + size_t(l * G + j) * count * size_t(kd + hd + 4), int(count), hd, kd};
    }

    float* tried(const zd_session& s, int l) const {
        return reinterpret_cast<float*>(s.tried.p) + size_t(l) * s.parent.size() * size_t(1 + 2 * G * HD);
    }

    size_t room(int count) const { // for all of them
        return size_t(m.h.layers * count) * (m.compact ? size_t(G * (kd + hd + 4)) : size_t(1 + 2 * G * HD) * 4);
    }

    // Exact files. A new record needs three steps, because its size depends on the content and the next one follows it.
    // First: the widths of the blocks.
    void measure(int l, int i) {
        const int r = run[size_t(i)], at = line[size_t(r)].place;
        uint8_t* o = &bits[size_t(i) * size_t(32 * G)];
        const uint8_t* old = at % R ? line[size_t(r)].s->record(l, at / R) : nullptr;
        for (int k = 0; k < 2 * G; k++, o += 16) {
            if (old)
                std::memcpy(o, section(old, k), 16);
            else
                std::memset(o, 9, 16);
            exact_widths(sums(r, k), run[size_t(i + 1)] - r, size_t(width), o);
        }
    }

    void places(int l) {
        for (size_t i = 0; i + 1 < run.size(); i++) {
            size_t all = Exact::head(G) + size_t(2 * G) * 16;
            for (int k = 0; k < 32 * G; k++) all += 16 * size_t(bits[i * size_t(32 * G) + size_t(k)]);
            const Line& a = line[size_t(run[i])];
            a.s->at(l, a.place / R + 1) = a.s->at(l, a.place / R) + uint32_t(all / 16);
        }
    }

    void write(int l, int i, Arena& a) {
        const int r = run[size_t(i)], c = run[size_t(i + 1)] - r, at = line[size_t(r)].place, first = at % R;
        const zd_session& s = *line[size_t(r)].s;
        uint8_t* o = s.record(l, at / R);
        if (first) std::memcpy(a.old, o, s.size(l, o));
        float* sc = reinterpret_cast<float*>(o);
        std::copy_n(&scale[size_t(r)], c, sc + first);
        std::fill(sc + first + c, sc + R, 0.f);
        uint32_t* to = reinterpret_cast<uint32_t*>(sc + R);
        to[0] = uint32_t(Exact::head(G) / 16);
        for (int k = 0; k < 2 * G; k++) {
            uint8_t* p = o + size_t(to[k]) * 16;
            uint32_t size = 1;
            const uint8_t* b = &bits[size_t(i) * size_t(32 * G) + size_t(16 * k)];
            for (int g = 0; g < 16; g++) size += b[g];
            to[k + 1] = to[k] + size;
            std::memcpy(p, b, 16);
            if (c == R) {
                exact_write(p, sums(r, k), size_t(width), k & 1);
                continue;
            }
            // The rows that were there.
            alignas(16) int32_t v[R * HD];
            if (first) exact_read(section(a.old, k), v, k & 1);
            for (int j = 0; j < c; j++) std::memcpy(v + (first + j) * HD, sums(r + j, k), HD * 4);
            std::memset(v + (first + c) * HD, 0, size_t(R - first - c) * HD * 4);
            exact_write(p, v, HD, k & 1);
        }
    }

    static const uint8_t* section(const uint8_t* record, int k) {
        return record + size_t(reinterpret_cast<const uint32_t*>(record + R * 4)[k]) * 16;
    }

    // The keys (even k) or values (odd k) of 32 positions in the exact cache. Returns their place, or room with a copy,
    // and the scales of the rows.
    const uint8_t* piece(const zd_session& s, int l, int panel, int k, float* sc, uint8_t* room) const {
        alignas(16) uint8_t top[(128 * 8 + 4 + R * 4 + 15) / 16 * 16];
        const uint8_t* o = s.read(l, panel, 0, Exact::head(G), top);
        const uint32_t* at = reinterpret_cast<const uint32_t*>(o + R * 4) + k;
        const F u = vdupq_n_f32(k & 1 ? m.l[size_t(l)].v : m.l[size_t(l)].k);
        for (int i = 0; i < R; i += 4)
            vst1q_f32(sc + i, vmulq_f32(vld1q_f32(reinterpret_cast<const float*>(o) + i), u));
        return s.read(l, panel, size_t(at[0]) * 16, size_t(at[1] - at[0]) * 16, room);
    }

    // The cache of a head lies in small pieces far apart, which the hardware does not foresee. Asks for the next one,
    // or for the share of a thread, and for the start of the record that follows.
    static void soon(const uint8_t* p, size_t bytes) {
        for (size_t i = 0; i < bytes; i += 64) __builtin_prefetch(p + i, 0, 2);
    }

    static void soon(const Look& o, int panel, size_t from, size_t bytes) {
        if (panel < o.panels && (o.s->file < 0 || panel < o.s->held)) soon(o.s->record(o.l, panel) + from, bytes);
    }

    void ahead(const Look& o, int panel, int k, int part = 0, int parts = 1) const {
        if (panel >= o.panels || (o.s->file >= 0 && panel >= o.s->held)) return;
        const uint8_t* b = o.s->record(o.l, panel);
        const uint32_t* at = reinterpret_cast<const uint32_t*>(b + R * 4) + k;
        const size_t all = size_t(at[1] - at[0]) * 16;
        soon(b + size_t(at[0]) * 16 + all * size_t(part) / size_t(parts), all / size_t(parts));
        if (panel + 1 < o.panels) soon(o.s->record(o.l, panel + 1), Exact::head(G));
    }

    // keys [2][64][16], turned, or values [32][64].
    void floats(const zd_session& s, int l, int panel, int k, float* out) const {
        alignas(16) uint8_t room[Exact::PART];
        float sc[R];
        const uint8_t* p = piece(s, l, panel, k, sc, room);
        if (k & 1)
            exact_values(p, sc, out);
        else
            exact_keys(p, sc,
                       panel >= s.split ? s.turn + size_t(panel - s.split) * 2048
                                        : m.at<float>(m.h.turn) + size_t(panel) * 2048,
                       out);
    }

    // Reads scales of the compact cache.
    static void halves(const uint8_t* o, int first, float* to) {
        const float16_t* v = reinterpret_cast<const float16_t*>(o) + first;
        for (int i = 0; i < R; i += 4) vst1q_f32(to + i, load(v + i));
    }

    // Prepares a Look. Returns the bytes that it needs of room.
    size_t prepare(Look& o, int l, int r, int e, int j, int parts, uint8_t* room) const {
        const size_t Q = size_t((e - r) * group);
        uint8_t* p = room;
        const auto take = [&](size_t bytes) {
            uint8_t* at = p;
            p += (bytes + 63) / 64 * 64;
            return at;
        };
        o.s = line[size_t(r)].s;
        o.l = l;
        o.r = r;
        o.e = e;
        o.j = j;
        o.end = line[size_t(e - 1)].pos + 1;
        o.panels = (o.end + R - 1) / R;
        o.window = m.sight(l);
        o.from = o.first(0) / (C * R);
        o.stride = size_t(o.panels) * R;
        o.parts = parts;
        o.left = parts;
        o.score = reinterpret_cast<float*>(take(Q * o.stride * 4));
        if (!m.compact) return size_t(p - room);
        o.scale = reinterpret_cast<float*>(take(o.stride * 4));
        o.sum = reinterpret_cast<int32_t*>(take(size_t(parts * o.rows(group) * hd) * 4));
        return size_t(p - room);
    }

    // Compact files: the first panel of a part.
    static int cut(const Look& o, int part) { return (o.from + ((o.panels + C - 1) / C - o.from) * part / o.parts) * C; }

    void scores(Look& o, int part, Arena& a) const {
        const int c = o.e - o.r, Q = c * group;
        if (!m.compact) {
            float* open = reinterpret_cast<float*>(a.open);
            for (int p = o.panels * part / o.parts; p < o.panels * (part + 1) / o.parts; p++) {
                ahead(o, p + 1, 2 * o.j);
                floats(*o.s, o.l, p, 2 * o.j, open);
                for (int i = 0; i < c; i++)
                    if (p * R < o.last(i)) {
                        const float* q = head(o.r + i, o.j * group);
                        float* to = o.score + size_t(i * group) * o.stride + p * R;
                        int g = 0;
                        for (; g + 3 <= group; g += 3)
                            neon_qk3(q + g * HD, open, 2, to + size_t(g) * o.stride, o.stride);
                        for (; g < group; g++) neon_qk1(q + g * HD, open, 2, to + size_t(g) * o.stride);
                    }
            }
            return;
        }
        // Queries and weights have 14 bits in two digits. 128 positions at a time, so the unpacked cache does not leave
        // the first level.
        const Slot& t = m.l[size_t(o.l)].slot[size_t(o.j)];
        constexpr int MOST = WIDE + Scale::MORE;
        alignas(64) int8_t open[C * R * MOST], q[2 * Look::MOST * MOST + 16];
        alignas(64) uint8_t turned[2 * Look::MOST * MOST + 256];
        alignas(16) uint8_t room[Slot::scales + size_t(R * MOST)];
        float unit[Look::MOST], ks[C * R];
        for (int h = 0; h < Q; h++) unit[h] = asks(o.l, o.r + h / group, o.j * group + h % group, q + 2 * h * kd);
        const auto product16 = m.isa->keys;
        for (int h = 0; h < Q && product16; h += 8) beside(q + 2 * h * kd, 2 * std::min(8, Q - h), kd, turned + 2 * h * kd);
        if (!part) std::copy_n(unit, Q, o.unit);
        float* most = o.most[part];
        std::fill_n(most, Q, -std::numeric_limits<float>::infinity());
        for (int p = cut(o, part); p < std::min(o.panels, cut(o, part + 1)); p += C) {
            const int u = std::min(C, o.panels - p);
            for (int i = 0; i < u; i++) {
                soon(o, p + i + C, t.at, Slot::scales + size_t(t.keys));
                const uint8_t* b = o.s->read(o.l, p + i, t.at, Slot::scales + size_t(t.keys), room);
                halves(b, 0, ks + i * R);
                halves(b, R, o.scale + (p + i) * R);
                keys(t, b + Slot::scales, open + i * R * kd);
            }
            for (int h = 0; h < Q && product16; h += 8)
                product16(turned + 2 * h * kd, size_t(kd / 4), open, size_t(u + 1) & ~size_t(1), a.acc + h * C * R, C * R);
            if (!product16) neon_scores(q, 2 * Q, size_t(kd), size_t(kd), open, size_t(R * kd), size_t(u), a.acc, C * R);
            for (int h = 0; h < Q; h++) {
                const int32_t* hi = a.acc + (product16 ? h : 2 * h) * C * R;
                float* to = o.score + size_t(h) * o.stride + p * R;
                const int in = o.last(h / group) - p * R, out = o.first(h / group) - p * R;
                const float top = product16 ? rescale(hi, ks, to, u * R, in) : rescale(hi, hi + C * R, ks, to, u * R, in);
                most[h] = std::max(most[h], out > 0 ? hide(to, out, std::min(in, u * R)) : top);
            }
        }
    }

    // After the scores: what the powers are relative to.
    void weights(Look& o) const {
        const int Q = (o.e - o.r) * group;
        const float16_t* sink = m.l[size_t(o.l)].sink;
        for (int h = 0; h < Q && m.compact; h++) {
            o.top[h] = largest(o, h);
            if (!sink) continue;
            const float own = float(sink[o.j * group + h % group]), alpha = o.unit[h] * root;
            o.top[h] = over(o.top[h], own, alpha);
            o.none[h] = nothing(o.top[h], own, alpha);
        }
        for (int h = 0; h < Q && !m.compact; h++) {
            const int t = o.last(h / group);
            softmax(o.score + size_t(h) * o.stride, t, t, ALPHA);
            std::memset(head(o.r + h / group, o.j * group + h % group), 0, HD * 4);
        }
    }

    static float largest(const Look& o, int h) {
        float x = o.most[0][h];
        for (int k = 1; k < o.parts; k++) x = std::max(x, o.most[k][h]);
        return x;
    }

    // Compact files: the powers of the scores of a part, without the scales of the values, and their largest product.
    void powers(Look& o, int part) const {
        const int Q = (o.e - o.r) * group, from = cut(o, part) * R, to = std::max(from, std::min(o.panels, cut(o, part + 1)) * R);
        for (int h = 0; h < Q; h++) {
            float* p = o.score + size_t(h) * o.stride + from;
            const int t = std::clamp(o.last(h / group) - from, 0, to - from);
            o.most[part][h] = zd::powers(p, o.scale + from, t, o.top[h], o.unit[h] * root);
            std::fill_n(p, std::clamp(o.first(h / group) - from, 0, t), 0.f);
        }
    }

    // The end of the softmax. unit: what one unit of the integers stands for, top: from a product to an integer.
    void close(Look& o) const {
        const int Q = (o.e - o.r) * group, from = o.from * C * R;
        for (int h = 0; h < Q; h++) {
            const float peak = std::max(1e-30f, largest(o, h));
            o.top[h] = 16383.f / peak;
            o.unit[h] = peak / 16383.f / (added(o.score + size_t(h) * o.stride + from, o.last(h / group) - from) + o.none[h]);
        }
    }

    void sums(Look& o, int part) const {
        const int c = o.e - o.r, Q = c * group;
        if (!m.compact) { // at most four parts
            alignas(16) uint8_t room[Exact::PART];
            float sc[R];
            Want want[Look::MOST];
            for (int p = 0; p < o.panels; p++) {
                ahead(o, p + 1, 2 * o.j + 1, part, o.parts);
                const uint8_t* b = piece(*o.s, o.l, p, 2 * o.j + 1, sc, room);
                int k = 0;
                for (int h = 0; h < Q; h++)
                    if (const int t = std::min(R, o.last(h / group) - p * R); t > 0)
                        want[k++] = {o.score + size_t(h) * o.stride + p * R, size_t(t),
                                     head(o.r + h / group, o.j * group + h % group)};
                exact_sums(b, sc, 4 * part / o.parts, 4 * (part + 1) / o.parts, want, k);
            }
            return;
        }
        const Slot& t = m.l[size_t(o.l)].slot[size_t(o.j)];
        const size_t from = t.at + Slot::scales + size_t(t.keys);
        const int len = (o.end + 3) & ~3;
        alignas(64) int8_t open[C * R * WIDE], digit[2 * Look::MOST * C * R];
        alignas(64) uint8_t room[16 * 256], turned[2 * Look::MOST * C * R];
        alignas(16) int32_t y[2 * Look::MOST * WIDE];
        const int mine = o.rows(group) * hd;
        int32_t* sum = o.sum + size_t(part) * size_t(mine);
        std::fill_n(sum, mine, 0);
        for (int p = cut(o, part); p < std::min(o.panels, cut(o, part + 1)); p += C) {
            for (int i = 0; i < std::min(C, o.panels - p); i++) {
                soon(o, p + i + C, from, size_t(t.values));
                values(t, o.s->read(o.l, p + i, from, size_t(t.values), room), open + i * R * R, C * R * R);
            }
            for (int h = 0; h < Q; h++)
                whole(o.score + size_t(h) * o.stride + p * R, o.scale + p * R, std::min(C * R, o.last(h / group) - p * R),
                      C * R, o.top[h], digit + 2 * h * C * R, digit + (2 * h + 1) * C * R);
            if (m.isa->values) {
                for (int h = 0; h < Q; h += 8) {
                    beside(digit + 2 * h * C * R, 2 * std::min(8, Q - h), C * R, turned);
                    m.isa->values(turned, size_t(C * R / 4), open, C * R * R, 2 * S, sum + 2 * h * hd);
                }
                continue;
            }
            neon_scores(digit, 2 * Q, size_t(std::min(C * R, len - p * R)), size_t(C * R), open, C * R * R, size_t(2 * S),
                        y, size_t(hd));
            for (int i = 0; i < 2 * Q * hd; i += 4) vst1q_s32(sum + i, vaddq_s32(vld1q_s32(sum + i), vld1q_s32(y + i)));
        }
    }

    void finish(Look& o) const {
        if (!m.compact) return;
        const int Q = (o.e - o.r) * group, all = o.rows(group) * hd;
        for (int k = 1; k < o.parts; k++)
            for (int i = 0; i < all; i += 4)
                vst1q_s32(o.sum + i, vaddq_s32(vld1q_s32(o.sum + i), vld1q_s32(o.sum + k * all + i)));
        for (int h = 0; h < Q; h++)
            merge(o.sum + 2 * h * hd, o.sum + (2 * h + 1) * hd, o.unit[h], head(o.r + h / group, o.j * group + h % group), hd);
    }

    // Is this the faster way for so many rows?
    bool light(int count) const { return count <= (m.compact ? 2 : 4) && count * group <= Look::MOST; }

    // More rows use the matrix unit. Exact files: keys and values are unpacked for 256 positions at a time.
    void attention(int l, int r, int e, int j, Arena& a) {
        const int c = e - r;
        const bool tree = line[size_t(r)].way;
        if (light(c) && !total && !tree && !(m.compact && m.flags & ZD_SCALAR)) {
            Look o;
            prepare(o, l, r, e, j, 1, a.share);
            scores(o, 0, a);
            weights(o);
            if (m.compact) {
                powers(o, 0);
                close(o);
            }
            sums(o, 0);
            finish(o);
            return;
        }
        if (m.compact) {
            recall(l, r, e, j, a);
            return;
        }
        const zd_session& s = *line[size_t(r)].s;
        const int end = line[size_t(e - 1)].place + 1, panels = (end + R - 1) / R;
        const size_t stride = size_t(panels) * R, one = stride * R;
        const auto last = [&](int i) { return line[size_t(r + i)].pos + 1; };
        const int common = tree ? s.n : end; // what all rows see
        float* open = reinterpret_cast<float*>(a.open);
        const Isa& u = c == 1 ? *neon_isa() : *m.isa;
        constexpr int B = CHUNK / R;
        for (int h = 0; h < group; h++)
            for (int i = 0; i < c; i++) {
                const float* q = head(r + i, j * group + h);
                for (int d = 0; d < HD; d++) a.q[(h * HD + d) * R + i] = q[d];
            }
        for (int p = 0; p < panels; p += B) {
            const int v = std::min(B, panels - p);
            for (int i = 0; i < v; i++) floats(s, l, p + i, 2 * j, open + i * R * HD);
            for (int h = 0; h < group; h++)
                u.qk(a.q + h * HD * R, c, open, size_t(2 * v), a.score + size_t(h) * one + p * R, stride);
        }
        for (int h = 0; h < group; h++)
            for (int i = 0; i < c; i++) {
                float* p = a.score + size_t(h) * one + size_t(i) * stride;
                const int t = last(i), longest = last(std::min(c, i / 16 * 16 + 16) - 1);
                if (tree) gather(line[size_t(r + i)], p + s.n, p + s.n);
                softmax(p, t, total ? total : t, ALPHA);
                if (!tree) std::fill(p + t, p + longest, 0.f);
            }
        for (int p = 0; p * R < common; p += B) {
            const int v = std::min(B, panels - p);
            for (int i = 0; i < v; i++) floats(s, l, p + i, 2 * j + 1, open + i * R * HD);
            for (int h = 0; h < group; h++)
                for (int i = 0; i < c; i += 16) {
                    const int k = std::min(16, c - i), t = std::min({CHUNK, last(i + k - 1) - p * R, common - p * R});
                    if (t > 0)
                        u.pv(a.score + size_t(h) * one + size_t(i) * stride + p * R, stride, k, open, size_t(t),
                             a.y + (h * R + i) * HD, a.tmp,
                             !p      ? FIRST
                             : total ? ADD
                                     : GO_ON);
                }
        }
        if (tree) alone(l, r, e, j, a, one, stride);
        for (int h = 0; h < group; h++)
            for (int i = 0; i < c; i++) std::memcpy(head(r + i, j * group + h), a.y + (h * R + i) * HD, HD * 4);
    }

    // Numbers of the places after the history: moves those of the own way together.
    static void gather(const Line& q, const float* from, float* to) {
        const int first = q.s->n;
        for (int i = 0; i <= q.pos - first; i++) to[i] = from[q.way[i] - first];
    }

    // Exact files: every row adds the values on its own way, in the order of the text.
    void alone(int l, int r, int e, int j, Arena& a, size_t one, size_t stride) const {
        const zd_session& s = *line[size_t(r)].s;
        float* open = reinterpret_cast<float*>(a.open);
        const int from = s.split * R, panels = (line[size_t(e - 1)].place + R) / R - s.split;
        for (int i = 0; i < panels; i++) floats(s, l, s.split + i, 2 * j + 1, open + i * R * HD);
        for (int i = 0; i < e - r; i++) {
            const Line& q = line[size_t(r + i)];
            alignas(16) float v[R * HD];
            for (int p = s.n, k; p <= q.pos; p += k) {
                k = std::min(R, q.pos + 1 - p);
                for (int d = 0; d < k; d++) std::memcpy(v + d * HD, open + (q.way[p - s.n + d] - from) * HD, HD * 4);
                for (int h = 0; h < group; h++)
                    neon_isa()->pv(a.score + size_t(h) * one + size_t(i) * stride + p, stride, 1, v, size_t(k),
                                   a.y + (h * R + i) * HD, a.tmp, p ? GO_ON : FIRST);
            }
        }
    }

    // Compact files. Scores and weighted sums are exact integers, so the core and the tiles of the matrix unit cannot
    // differ. Unpacked keys act as a weight matrix with one column per position, values as one with one input per
    // position.
    void recall(int l, int r, int e, int j, Arena& a) {
        const zd_session& s = *line[size_t(r)].s;
        const Slot& c = m.l[size_t(l)].slot[size_t(j)];
        int8_t* digit = reinterpret_cast<int8_t*>(a.codes);
        // No row sees the first `skip` panels. From here on places count from there.
        const int window = m.sight(l), own = line[size_t(r)].way ? s.n : line[size_t(r)].pos,
                  skip = window ? std::max(0, std::min(own, line[size_t(r)].pos + 1 - window) / R) : 0, past = s.n - skip * R;
        const int k = e - r, end = line[size_t(e - 1)].place + 1 - skip * R, panels = (end + R - 1) / R, len = (end + 3) & ~3;
        const size_t stride = size_t(panels) * R, half = stride * R, L = size_t(len);
        const auto last = [&](int i) { return line[size_t(r + i)].pos + 1 - skip * R; };
        int8_t *key = a.open, *val = key + stride * size_t(kd);
        float *ks = reinterpret_cast<float*>(val + size_t(2 * S) * half), *vs = ks + stride;
        alignas(16) uint8_t room[Slot::scales + size_t(R * (2 * WIDE + Scale::MORE))];
        for (int p = 0; p < panels; p++) {
            const uint8_t* o = s.read(l, skip + p, c.at, c.bytes(), room);
            halves(o, 0, ks + p * R);
            halves(o, R, vs + p * R);
            keys(c, o + Slot::scales, key + p * R * kd);
            values(c, o + Slot::scales + c.keys, val + p * R * R, half);
        }
        for (int h = j * group; h < (j + 1) * group; h++)
            for (int i = 0; i < k; i += R / 2) {
                const int u = std::min(R / 2, k - i);
                const float16_t* sink = m.l[size_t(l)].sink ? m.l[size_t(l)].sink + h : nullptr;
                float qs[R / 2];
                for (int b = 0; b < u; b++) qs[b] = asks(l, r + i + b, h, digit + 2 * b * kd);
                m.isa->pack(a.codes, 2 * u, size_t(kd), a.packed);
                for (int p = 0; p < panels; p += 8) {
                    const int v = std::min(8, panels - p);
                    m.isa->pairs(a.packed, 2 * u, size_t(kd), key + p * R * kd, size_t(v), a.acc);
                    for (int g = 0; g < v; g++)
                        for (int b = 0; b < u; b++)
                            rescale(a.acc + (g * (R / 2) + b) * R, ks + (p + g) * R,
                                    a.score + size_t(b) * stride + (p + g) * R, R);
                }
                for (int b = 0; b < u; b++) {
                    float* p = a.score + size_t(b) * stride;
                    const Line& q = line[size_t(r + i + b)];
                    const int t = last(i + b), hidden = window ? std::max(0, t - window) : 0;
                    int8_t *hi = digit + size_t(2 * b) * L, *lo = hi + L;
                    if (!q.way) {
                        qs[b] = weigh(p, vs, t, len, qs[b] * root, hi, lo, hidden, sink);
                        continue;
                    }
                    // As if the other rows were not there. Then the weights go to the places of the values.
                    float saved[ROWS];
                    std::copy(vs + past, vs + end, saved);
                    gather(q, p + past, p + past);
                    gather(q, saved, vs + past);
                    qs[b] = weigh(p, vs, t, len, qs[b] * root, hi, lo, hidden, sink);
                    std::copy_n(saved, end - past, vs + past);
                    for (int8_t* to : {hi, lo}) {
                        int8_t moved[ROWS];
                        std::copy(to + past, to + t, moved);
                        std::fill(to + past, to + len, int8_t(0));
                        for (int d = 0; d < t - past; d++) to[q.way[d] - skip * R] = moved[d];
                    }
                }
                m.isa->pack(a.codes, 2 * u, L, a.packed);
                for (int d = 0; d < 2 * S; d++) {
                    m.isa->scores(a.packed, 2 * u, L, val + size_t(d) * half, 1, a.acc);
                    for (int b = 0; b < u; b++)
                        merge(a.acc + 2 * b * R, a.acc + (2 * b + 1) * R, qs[b], head(r + i + b, h) + d * R, R);
                }
            }
    }

    void attend(int l, bool disk) {
        const int looks = (int(run.size()) - 1) * G, T = z.pool.size();
        // The longest ones first.
        if (!direct || !light(n) || total || disk || !branch.empty() || looks % T == 0 || line[0].pos < 256) {
            z.pool.run(looks, [&](int i, int id) {
                i = looks - 1 - i;
                attention(l, run[size_t(i / G)], run[size_t(i / G + 1)], i % G, z.arena[size_t(id)]);
            });
            return;
        }
        // Enough parts for all threads, and small ones if there are slow cores.
        const int parts = looks * 2 < T ? PARTS : T > 2 ? 4 : 2, less = m.compact ? parts : std::min(parts, 4);
        if (!look) look.reset(new Look[size_t(looks)]);
        uint8_t* room = z.arena[0].share;
        for (int i = 0; i < looks; i++)
            room += prepare(look[i], l, run[size_t(i / G)], run[size_t(i / G + 1)], i % G, parts, room);
        const auto share = [&](int count, auto&& f, auto&& end) {
            z.pool.run(looks * count, [&](int i, int id) {
                Look& o = look[i / count];
                f(o, i % count, z.arena[size_t(id)]);
                if (o.left.fetch_sub(1, std::memory_order_acq_rel) == 1) {
                    o.left = o.parts = less;
                    end(o);
                }
            });
        };
        share(parts, [&](Look& o, int part, Arena& a) { scores(o, part, a); }, [&](Look& o) { weights(o); });
        if (m.compact) share(parts, [&](Look& o, int part, Arena&) { powers(o, part); }, [&](Look& o) { close(o); });
        share(less, [&](Look& o, int part, Arena&) { sums(o, part); }, [&](Look& o) { finish(o); });
    }

    // Room for the rows. Called after every change of them.
    void count() {
        n = int(line.size());
        direct = n <= FEW && (guest || !(m.flags & ZD_SCALAR)); // blocks of guests have only one way
        range.resize(size_t(n));
        scale.resize(size_t(n));
        shift.resize(size_t(n));
        reach.resize(size_t(n) * z.arena.size());
        run.clear();
        for (int r = 0; r < n; r++)
            if (!r || line[size_t(r)].s != line[size_t(r - 1)].s ||
                line[size_t(r)].place / R != line[size_t(r - 1)].place / R)
                run.push_back(r);
        run.push_back(n);
        if (!m.compact) bits.resize(run.size() * size_t(32 * G));
    }

    // Nothing follows the last layer: only rows with a result go on after their cache rows.
    void results() {
        size_t k = 0;
        for (size_t r = 0; r < line.size(); r++)
            if (line[r].hidden) {
                if (k < r) {
                    line[k] = line[r];
                    std::memcpy(x + k * size_t(D), x + r * size_t(D), size_t(D) * 4);
                    std::memcpy(w + k * size_t(width), w + r * size_t(width), size_t(gated ? width : A) * 4);
                }
                k++;
            }
        line.resize(k);
        count();
    }

    // Exact files: keeps the new keys and values. All: copies the record that is not full.
    void enter(int l, Branch& b) {
        zd_session& s = *b.s;
        for (int i = 0; i < b.count && !m.compact; i++) {
            float* to = tried(s, l);
            to[i] = scale[size_t(b.first + i)];
            std::memcpy(to + b.count + size_t(i) * size_t(2 * G * HD), head(b.first + i, H), size_t(2 * G * HD) * 4);
        }
        if (!(s.n % R)) return;
        const uint8_t* o = s.own(l, s.split);
        std::memcpy(s.side, o, s.size(l, o));
        if (!m.compact) b.size = s.at(l, s.split + 1);
    }

    void pass(Spill* spill, const int32_t* cancel) {
        loose = m.prefer > 0 && direct;
        faint = direct ? m.rough : 0;
        const int L = int(m.h.layers), qp = A / R;
        if (m.feed) m.feed->start(0);
        for (int l = 0; l < L; l++) {
            need(!(cancel && __atomic_load_n(cancel, __ATOMIC_RELAXED)), "cancelled");
            need(l != 1 || !m.fault.exchange(false, std::memory_order_relaxed), "interrupted");
            Layer& f = m.l[size_t(l)];
            m.enter(l);
            if (l) foresee(l);
            input(l, false);
            need(!broken, "the weight file is damaged or cannot be read");
            product(f.m[0], 1, [&](int p, Arena& a, int r, int c) {
                float* o = head(r, 0) + p * R;
                const float s = m.compact ? 1.f : f.q;
                if (m.compact || p < qp) {
                    times(f.m[0], p, a, r, c, s, s, o, width, false);
                    return;
                }
                dots(f.m[0], p, a, r, c);
                neon_whole(a.acc, c, direct ? nullptr : a.sum, &shift[size_t(r)], reinterpret_cast<int32_t*>(o),
                           size_t(width));
            });
            if (!l) foresee(l); // its rows have come from the token table just now
            if (spill) spill->acquire(l);
            for (Branch& b : branch) enter(l, b);
            const int runs = int(run.size()) - 1;
            each(runs, [&](int i, Arena&) {
                turn(l, run[size_t(i)], run[size_t(i + 1)]);
                if (!m.compact) measure(l, i);
            });
            if (!m.compact) {
                places(l);
                each(runs, [&](int i, Arena& a) { write(l, i, a); });
            }
            if (l + 1 == L && !total) results();
            onward(l, spill);
            if (!n) return;
            note(l);
        }
        end();
    }

    // What the heads of a row return becomes the input of the second matrix. Compact files.
    void leave(const Layer& f, float* b) const {
        const float* const by = b + width - A; // GATED
        for (int d = 0; d < A; d += 4) {
            F v = vld1q_f32(b + d);
            if (gated) v = vmulq_f32(v, sigmoid(vld1q_f32(by + d)));
            vst1q_f32(b + d, vsubq_f32(vmulq_f32(v, load(f.ao + d)), load(f.zo + d)));
        }
    }

    // CLOSED: the results of a product wait in w until all numbers of a row are known.
    void arrive(const float16_t* by) {
        rows([&](int r, int c, Arena&) {
            for (int i = r; i < r + c; i++) zd::arrive(w + size_t(i) * size_t(D), by, x + size_t(i) * size_t(D), D, m.muse.least);
        });
    }

    // The rest of a layer, when the cache has the keys and values of all rows.
    void onward(int l, Spill* spill) {
        Layer& f = m.l[size_t(l)];
        attend(l, spill);
        // The size that the session knows is that of its own record.
        if (!m.compact)
            for (Branch& b : branch)
                if (b.s->n % R) b.s->at(l, b.s->split + 1) = b.size;
        if (spill) spill->release(l);
        if (!n) return;
        encode(A, width, [&](int r, int c, Arena&, Range* v) {
            for (int i = 0; i < c; i++) {
                float* b = head(r + i, 0);
                if (m.compact) leave(f, b);
                v[i] = span(b, A);
            }
            return head(r, 0);
        });
        float* const to = closed ? w : x;
        product(f.m[1], 1, [&](int p, Arena& a, int r, int c) {
            times(f.m[1], p, a, r, c, f.so, f.so, to + size_t(r) * size_t(D) + p * R, D, !closed);
        });
        if (closed) arrive(f.c1);
        copied = kept();
        input(l, true);
        copied = false;
        if (m.h.experts) {
            experts(l);
            m.store->sure(!broken);
            return;
        }
        std::fill(reach.begin(), reach.end(), Extent{vdupq_n_f32(0), vdupq_n_f32(0)});
        // A panel holds 16 gate columns and the 16 matching up columns.
        product(f.m[2], 2, [&](int p, Arena& a, int r, int c) {
            times(f.m[2], p, a, r, c, f.g, f.u, a.row, R, false);
            Extent* v = &reach[size_t(&a - z.arena.data()) * size_t(n) + size_t(r)];
            for (int i = 0; i < c; i++)
                gate(a.row + i * R, f.zd ? f.zd + p * 16 : nullptr, nullptr, w + size_t(r + i) * size_t(M) + p * 16, v[i]);
        });
        encode(M, M, [&](int r, int c, Arena&, Range* v) {
            for (int i = 0; i < c; i++) {
                Extent y = reach[size_t(r + i)];
                for (size_t t = size_t(n + r + i); t < reach.size(); t += size_t(n)) {
                    y.lo = vminq_f32(y.lo, reach[t].lo);
                    y.hi = vmaxq_f32(y.hi, reach[t].hi);
                }
                v[i] = {vminvq_f32(y.lo), vmaxvq_f32(y.hi)};
            }
            return w + size_t(r) * size_t(M);
        });
        product(f.m[3], 1, [&](int p, Arena& a, int r, int c) {
            times(f.m[3], p, a, r, c, f.d, f.d, to + size_t(r) * size_t(D) + p * R, D, !closed);
        });
        if (closed) arrive(f.c2);
    }

    // The results of the rows that want them.
    void end() {
        for (int r = 0; r < n; r++)
            if (float* o = line[size_t(r)].hidden) {
                Range v;
                norm(x + size_t(r) * size_t(D), m.at<float>(m.h.norm), o, 1, D, m.h.eps, &v);
            }
    }

    // From the beginning to the end of a pass the buffer for experts gives nothing back to the system.
    struct Turn {
        Store* store;

        Turn(Store* s, int rows, bool more = false) : store(s) {
            if (store) store->clear(rows, more);
        }
        ~Turn() {
            if (store) store->rest();
        }
    };

    // Does the same text go on after this pass?
    bool more() const { return line.front().s == line.back().s && !line.front().s->soon.empty(); }

    // The pass on a GPU. The table of the input tokens stays in the file, so its rows come from here.
    void graphics(const int32_t* cancel) {
        Gpu& gpu = *m.card->operator->();
        n = int(line.size());
        const size_t wide = size_t(D), all = 2 * size_t(n) * wide * 4;
        if (z.work.n < all) z.work = Map(all);
        x = reinterpret_cast<float*>(z.work.p);
        float* last = x + size_t(n) * wide;
        z.pool.run((n + 15) / 16, [&](int i, int) {
            try {
                for (int r = 16 * i; r < std::min(n, 16 * i + 16); r++)
                    token(line[size_t(r)].token, x + size_t(r) * wide);
            } catch (...) {
                broken = true;
            }
        });
        need(!broken, "the weight file is damaged or cannot be read");
        const Turn turn(m.store.get(), n);
        std::vector<GpuRow> row;
        for (int r = 0; r < n; r++) {
            const Line& q = line[size_t(r)];
            row.push_back({q.s->cache, q.pos, q.place, q.way ? q.s->n : q.pos, q.way,
                           q.hidden ? last + size_t(r) * wide : nullptr});
        }
        for (int at = 0, c; at < n; at += c) {
            c = std::min(gpu.rows(), n - at);
            sure(gpu.pass(row.data() + at, c, x + size_t(at) * wide, cancel));
        }
        Range v;
        for (int r = 0; r < n; r++)
            if (float* o = line[size_t(r)].hidden)
                norm(last + size_t(r) * wide, m.at<float>(m.h.norm), o, 1, D, m.h.eps, &v);
    }

    // Layer l has ended, and x has its results.
    void note(int l) {
        const int t = flare ? flare->state(l) : -1;
        if (t < 0) return;
        const size_t T = size_t(flare->h.states), one = size_t(D);
        if (!t) {
            notes.clear();
            for (int r = 0, first = 0; r < n; r++) {
                const Line& q = line[size_t(r)];
                if (!r || line[size_t(r - 1)].s != q.s) first = r;
                if (q.state || q.pos < Flare::FIRST || q.pos >= goal - Flare::LAST) notes.push_back({q.s, r, q.pos, q.way ? r - first : -1, q.state});
            }
            noted.resize(notes.size() * T * one);
        }
        z.pool.run(int(notes.size() + 7) / 8, [&](int i, int) {
            for (size_t k = size_t(i) * 8; k < std::min(notes.size(), size_t(i + 1) * 8); k++) {
                const float* const from = x + size_t(notes[k].row) * one;
                float16_t* const to = noted.data() + (k * T + size_t(t)) * one;
                for (size_t d = 0; d < one; d += 4) save(to + d, vld1q_f32(from + d));
                if (notes[k].state) std::copy_n(from, one, notes[k].state + size_t(t) * one);
            }
        });
    }

    // After a pass: what the next guesses need of its rows.
    void recall() {
        if (notes.empty()) return;
        const size_t one = flare->record();
        std::vector<int> position;
        for (const Note& o : notes) position.push_back(o.pos);
        std::vector<float16_t> record(notes.size() * one);
        flare->learn(z.pool, noted.data(), position.data(), int(notes.size()), record.data());
        for (size_t i = 0; i < notes.size(); i++) {
            const Note& o = notes[i];
            if (!o.s->trace) o.s->trace = std::make_unique<Flare::Past>();
            Flare::Past& past = *o.s->trace;
            const float16_t* const from = &record[i * one];
            if (o.branch < 0)
                flare->put(past, o.pos, from);
            else {
                if (past.tried.size() < size_t(o.branch + 1) * one) past.tried.resize(size_t(o.branch + 1) * one);
                std::copy_n(from, one, &past.tried[size_t(o.branch) * one]);
            }
        }
        notes.clear();
    }

    // Runs the pass for the rows in line. Rows of a session follow each other.
    void go(const int32_t* cancel) {
        through(cancel);
        recall();
    }

    void through(const int32_t* cancel) {
        if (m.card) return graphics(cancel);
        int far = 0, last = 0;
        for (const Line& q : line) {
            far = std::max(far, q.pos);
            last = std::max(last, q.place);
        }
        m.reach(far + 1);
        z.reach(last + 1);
        // Single tokens need little memory.
        count();
        if (!sweeps) space(n);
        const Turn turn(m.store.get(), n, more());
        if (sweeps) {
            store(true, [&](Spill* spill) { sweep(spill, cancel); });
            return;
        }

        struct Undo {
            std::vector<Branch>& branch;

            ~Undo() {
                for (Branch& b : branch) b.s->split = zd_session::NONE;
            }
        } undo{branch};

        Map side = aside();
        store(true, [&](Spill* spill) { pass(spill, cancel); });
    }

    // A long text goes through every layer as a whole, see whole.hpp. most(): so many of `left` tokens, which follow after `from`
    // others, can do that, or 0.
    bool sweeps = false, unaided = false; // unaided: the neural engine does not help
    void sweep(Spill* spill, const int32_t* cancel);
    int most(zd_session& s, int from, int left);

    // Memory for the rows of a pass.
    void space(int rows) {
        borrow(m, z, rows, direct);
        const size_t N = size_t(rows), own = N * size_t(D) * 4, wide = N * size_t(std::max({width, M, closed ? D : 0})) * 4,
                     packed = guest    ? (N + R - 1) / R * R * Fed::bytes(size_t(std::max({D, M, A})))
                              : direct ? 0
                                       : (N + R - 1) / R * R * size_t(std::max({D, M, A})),
                     also = m.h.experts && !direct ? N * size_t(D) : 0, all = own + wide + packed + also + spare(N);
        if (z.work.n < all) z.work = Map(all);
        x = reinterpret_cast<float*>(z.work.p);
        w = reinterpret_cast<float*>(z.work.p + own);
        codes = z.work.p + own + wide;
        plain = also ? codes + packed : nullptr;
        extra = codes + packed + also;
        shelf = w;
        shelves = wide / 4 / size_t(D);
    }

    // Working space for experts: scores, choice and shares, and for a few rows the hidden units with their codes and all
    // results. The last layer of a long pass can have a few rows.
    size_t spare(size_t N) const {
        const size_t E = size_t(m.h.experts), K = size_t(slots), marks = sigmoids ? 2 * E : E;
        return E ? N * (marks + 2 * K) * 4 + std::min(N, size_t(FEW)) * (K * size_t(7 * M + 4 * D) +
                                                                     size_t(AHEAD) * (size_t(7 * D) + 4 * marks + 8 * K))
                 : 0;
    }

    // f(spill) while the temporary files are in use. f(null): all records are in memory.
    template <class Fn> void store(bool read, Fn&& f) {
        Spill* spill = m.spill.get();
        if (!spill) {
            for (const Line& q : line)
                if (!q.way) q.s->widen(q.place + 1);
            f(spill);
            return;
        }

        struct Part {
            zd_session* s;
            int first, count; // new records, none with branches
        };

        std::vector<Part> part;
        for (size_t r = 0, e; r < line.size(); r = e) {
            for (e = r + 1; e < line.size() && line[e].s == line[r].s;) e++;
            part.push_back({line[r].s, line[r].pos, line[r].way ? 0 : int(e - r)});
        }
        for (const Part& p : part) p.s->hold(p.first + p.count);
        if (std::all_of(part.begin(), part.end(), [](const Part& p) { return p.first + p.count <= p.s->held * R; })) {
            for (const Part& p : part) {
                need(p.first == p.s->stored, "unexpected position");
                p.s->sealed = 0;
            }
            f(nullptr);
            for (const Part& p : part) p.s->stored = p.first + p.count;
            return;
        }
        std::exception_ptr error;
        try {
            for (const Part& p : part) spill->begin(p.s, p.first, p.count, read);
            spill->run();
            f(spill);
        } catch (...) {
            error = std::current_exception();
        }
        spill->end(!error);
        if (error) std::rethrow_exception(error);
    }

    // The memory for the records of all branches and, in exact files, for what their keys are turned by.
    Map aside() {
        const auto panels = [](const Branch& b) { return size_t((b.s->n + b.count + R - 1) / R - b.s->n / R); };
        constexpr size_t TURN = 2048;
        size_t bytes = 0;
        for (Branch& b : branch) bytes += panels(b) * (m.most + (m.compact ? 0 : TURN * 4) + 64);
        Map all(bytes);
        uint8_t* p = all.p;
        for (Branch& b : branch) {
            zd_session& s = *b.s;
            const size_t c = panels(b);
            s.tried = Map(room(b.count));
            if (!m.compact) {
                float* to = reinterpret_cast<float*>(p);
                const float* from = m.at<float>(m.h.turn);
                const auto spot = [](int i) { return size_t(i / 16 * 1024 + i % 16); };
                const int start = s.n / R * R;
                for (int i = start; i < s.n + b.count; i++) {
                    const int pos = i < s.n ? i : line[size_t(b.first + i - s.n)].pos;
                    for (size_t d = 0; d < 64; d++) to[spot(i - start) + d * 16] = from[spot(pos) + d * 16];
                }
                s.turn = to;
                p += c * TURN * 4;
            }
            s.side = p;
            s.split = s.n / R;
            p += (c * m.most + 63) / 64 * 64;
        }
        return all;
    }

    // states: those of the last `wanted` tokens, see note().
    void append(zd_session& s, const int64_t* ids, int count, float* hidden, const int32_t* cancel, float* states = nullptr, int wanted = 0) {
        goal = s.n + count + int(s.soon.size());
        const auto state = [&](int i) { return i < count - wanted ? nullptr : states + size_t(i - (count - wanted)) * m.state(); };
        // Ends with a panel of cache rows, except for the last one.
        int bound = count; // so many may go together on the neural engine
        for (int at = 0, c; at < count; at += c) {
            const int some = most(s, s.n + at, count - at), many = some <= bound ? some : bound < Bridge::BLOCK ? 0 : bound;
            sweeps = many;
            c = std::min((many ? many : m.batch) - (s.n + at) % R, count - at);
            line.clear();
            for (int i = at; i < at + c; i++)
                line.push_back({&s, s.n + i, ids[i], i == count - 1 ? hidden : nullptr, s.n + i, nullptr, state(i)});
            try {
                go(cancel);
            } catch (const Bridge::Full&) {
                bound = many / 2 / R * R;
                c = 0;
            }
            if (c && at + c < count) s.trim(s.n + at + c, s.n + 1); // if it fails, the records from before are needed
        }
    }

    // parent: see zd_run_tree, or null. states: see zd_run_states, or null.
    void lanes(const zd_lane* v, const int32_t* parent, int count, float* const* states = nullptr) {
        for (int i = 0, k = 0; i < count; i++) {
            k = i && v[i - 1].session == v[i].session ? k + 1 : 0;
            line.push_back({v[i].session, v[i].session->n + k, v[i].token, v[i].hidden, v[i].session->n + k, nullptr, states ? states[i] : nullptr});
        }
        if (parent)
            for (int i = 0, e; i < count; i = e) {
                for (e = i + 1; e < count && v[e].session == v[i].session;) e++;
                if (parent[i] == -1) grow(parent, i, e - i);
            }
        go(nullptr);
    }

    void grow(const int32_t* parent, int first, int count) {
        zd_session& s = *line[size_t(first)].s;
        branch.push_back({&s, first, count});
        ways.reserve(line.size() * (line.size() + 1) / 2); // so nothing moves
        for (int i = first; i < first + count; i++) {
            Line& q = line[size_t(i)];
            const int* way = ways.data() + ways.size();
            if (i > first) {
                const Line& before = line[size_t(parent[i])];
                q.pos = before.pos + 1;
                ways.insert(ways.end(), before.way, before.way + (q.pos - s.n));
            }
            ways.push_back(q.place);
            q.way = way;
            s.parent.push_back(i > first ? parent[i] - first : -1);
        }
    }

    // Appends rows of the last pass with branches, whose keys and values are known.
    void keep(zd_session& s, const int32_t* row, int rows) {
        if (flare && s.trace && !s.trace->tried.empty())
            for (int i = 0; i < rows; i++) flare->put(*s.trace, s.n + i, &s.trace->tried[size_t(row[i]) * flare->record()]);
        for (int i = 0; i < rows; i++) line.push_back({&s, s.n + i, 0, nullptr, s.n + i});
        count();
        const size_t all = size_t(n) * size_t(width) * 4, step = size_t(2 * G * HD);
        if (!m.compact && z.work.n < all) z.work = Map(all);
        w = reinterpret_cast<float*>(z.work.p);
        store(false, [&](Spill* spill) {
            for (int l = 0; l < int(m.h.layers); l++) {
                if (spill) spill->acquire(l);
                const int runs = int(run.size()) - 1;
                if (m.compact) {
                    for (int i = 0; i < runs; i++) collect(s, l, row, run[size_t(i)], run[size_t(i + 1)]);
                } else {
                    const float* from = tried(s, l);
                    for (int i = 0; i < n; i++) {
                        scale[size_t(i)] = from[row[i]];
                        std::memcpy(head(i, H), from + s.parent.size() + size_t(row[i]) * step, step * 4);
                    }
                    for (int i = 0; i < runs; i++) measure(l, i);
                    places(l);
                    each(runs, [&](int i, Arena& a) { write(l, i, a); });
                }
                if (spill) spill->release(l);
            }
        });
    }

    void collect(const zd_session& s, int l, const int32_t* row, int r, int e) {
        const int at = line[size_t(r)].place;
        for (int j = 0; j < G; j++) {
            alignas(16) uint8_t room[R * Rows::MOST];
            const Rows to(room, R, hd, kd), all = tried(s, l, j);
            for (int i = r; i < e; i++) {
                const Rows one = all.from(row[i]);
                std::memcpy(to.k + (i - r) * kd, one.k, size_t(kd));
                std::memcpy(to.v + (i - r) * hd, one.v, size_t(hd));
                to.ks[i - r] = *one.ks;
                to.vs[i - r] = *one.vs;
            }
            put(m.l[size_t(l)].slot[size_t(j)], s.record(l, at / R), at % R, e - r, to);
        }
    }

    // Every activation tensor has one scale for the whole prompt.
    void prompt(zd_session& s, const int64_t* ids, int count, float* hidden, const int32_t* cancel) {
        total = count;
        for (int i = 0; i < count; i++) line.push_back({&s, i, ids[i], i == count - 1 ? hidden : nullptr, i});
        go(cancel);
    }
};
} // namespace
} // namespace zd
