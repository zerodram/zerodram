// The rows of a long text in blocks, and their products with the matrices of a layer on the neural engine. sweep.hpp and
// whole.hpp say in which order.
//
// All rows go through a layer before the next one begins, so every expert is read and unpacked once, and has hundreds of rows. The
// neural engine only multiplies: every other step costs it as much as a product, since its results go through the memory. While
// it multiplies one block, the processor does the small steps for others.
#pragma once
#include "fleet.hpp"

namespace zd {
namespace {
#ifdef __aarch64__
struct Blocks {
    using B = Bridge;
    using Sheet = B::Sheet;
    using Step = B::Step;
    static constexpr int BLOCK = B::BLOCK, SMALL = 256,
                         WIDEST = 12288, // most columns of a product, if there can be several
                         SOME = 32;      // rows that a thread takes at once
    static constexpr int TABLE = 90;     // the sheets with the weights

    // A matrix in the memory of the engine, or some of its columns. The engine multiplies with at most B::INNER inputs at once, so
    // there can be parts.
    struct Table {
        const Sheet* w = nullptr;
        int parts = 1, columns = 0;
        std::vector<float> scale, bias; // of the columns of the result
    };

    zd_model& m;
    Scratch& z;
    Bridge& net;
    const int n, blocks, slots; // slots: blocks that are between the first and the last step at the same time

    Blocks(zd_model& model, Scratch& s, int rows, int most) : m(model), z(s), net(*model.bridge()), n(rows), blocks((n + BLOCK - 1) / BLOCK), slots(most) {}

    static int pieces(int inputs) {
        int p = (inputs + B::INNER - 1) / B::INNER;
        while (inputs % (16 * p)) p++;
        return p;
    }
    int rows(int b) const { return std::min(BLOCK, n - b * BLOCK); }
    int high(int b) const { return rows(b) > SMALL ? BLOCK : SMALL; }

    // f(row of the text, row of the block), and the number of the thread if it wants that.
    template <class Fn> void each(int b, Fn&& f) {
        const int c = rows(b), from = b * BLOCK;
        z.pool.run((c + SOME - 1) / SOME, [&](int i, int id) {
            for (int r = i * SOME; r < std::min(c, (i + 1) * SOME); r++)
                if constexpr (std::is_invocable_v<Fn, int, int, int>)
                    f(from + r, r, id);
                else
                    f(from + r, r);
        });
    }

    // f(row, vector) with the vectors of all tokens. The table is on the disk. Asked for one after the other, the tokens of a long
    // text wait longer than its first layer takes. So those that lie together are read together, and each one only once.
    template <class Fn> void tokens(Decoder& all, Fn&& f) {
        const bool first = m.first.t.panels;
        const Matrix& w = first ? m.first : m.table;
        const Index& place = first ? m.seat : m.where;
        std::vector<std::pair<uint32_t, int>> row; // the place in the table
        std::vector<int> other;                    // these belong to pictures, see Sights::look()
        for (int r = 0; r < n; r++)
            if (all.line[size_t(r)].token < 0)
                other.push_back(r);
            else
                row.push_back({place[all.line[size_t(r)].token], r});
        z.pool.run(int(other.size()), [&](int i, int) {
            const auto& o = all.line[size_t(other[size_t(i)])];
            const float16_t* const x = o.s->past->sights.vector(o.pos, size_t(all.D));
            float v[8192];
            for (int d = 0; d < all.D; d += 4) vst1q_f32(v + d, load(x + d));
            f(other[size_t(i)], v);
        });
        const int words = int(row.size());
        std::sort(row.begin(), row.end());
        std::vector<int> panel; // where its rows begin
        for (int i = 0; i < words; i++)
            if (!i || row[size_t(i)].first / R != row[size_t(i - 1)].first / R) panel.push_back(i);
        panel.push_back(words);
        z.pool.run(int(panel.size()) - 1, [&](int i, int) {
            const int from = panel[size_t(i)], to = panel[size_t(i + 1)];
            float v[8192];
            try {
                const uint8_t* const base = m.panel(w, int(row[size_t(from)].first / R));
                for (int j = from; j < to; j++) {
                    const auto [at, r] = row[size_t(j)];
                    if (j == from || at != row[size_t(j - 1)].first) all.token(all.line[size_t(r)].token, v, base);
                    f(r, v);
                }
            } catch (...) { all.broken = true; }
        });
        need(!all.broken, "the weight file is damaged or cannot be read");
    }

    // number: of the matrix, so tables that are needed at the same time have different ones. g: the inputs are not yet v n - z, so
    // this becomes a part of the weights. times: what the weights are multiplied with.
    Table table(Matrix& t, int number, int parts, const Gate* g = nullptr, float times = 1, const Thin::Part* more = nullptr) {
        return std::move(tables(t, number, parts, g, times, t.t.panels * R, more)[0]);
    }

    // One for every `widest` columns.
    std::vector<Table> tables(Matrix& t, int number, int parts, const Gate* g = nullptr, float times = 1, int widest = WIDEST,
                              const Thin::Part* more = nullptr) {
        const int K = t.t.k, all = t.t.panels * R;
        std::vector<Table> to(size_t((all + widest - 1) / widest));
        for (int i = 0; i < int(to.size()); i++) {
            Table& o = to[size_t(i)];
            o.parts = parts;
            o.columns = std::min(widest, all - i * widest);
            o.w = &net.sheet(TABLE + i, number, K, o.columns);
            o.scale.resize(size_t(o.columns));
            o.bias.resize(size_t(o.columns));
        }
        std::vector<float> down; // [rank][K]
        if (more) {
            down.resize(size_t(more->rank) * size_t(K));
            z.pool.run(more->rank / R, [&](int c, int) { more->turn(c, &down[size_t(c) * R * size_t(K)]); });
        }
        const auto some = [&](int first, int last) {
            z.pool.run(last - first, [&](int i, int id) {
                Table& o = to[size_t((first + i) / (widest / R))];
                const int p = (first + i) % (widest / R);
                Arena& a = z.arena[size_t(id)];
                a.unfold(t.t, first + i);
                float16_t level[R];
                float less[R] = {}, much[R];
                if (g)
                    std::fill_n(level, R, float16_t(1));
                else
                    B::levels(a, K, level);
                const auto at = [&](int k) { return B::row(*o.w, k) + p * R; };
                B::spread(a, K, level, [&](int k, float16_t** v) {
                    v[0] = at(k);
                    v[1] = v[0] + 16;
                });
                const Columns c = t.columns(first + i, nullptr);
                float extra[R] = {}; // of the bias
                if (more) {
                    std::vector<float> up(size_t(more->rank) * R), sum(size_t(K) * R);
                    const float16_t* const u = more->row(first + i);
                    float fit[R]; // the numbers of a column in units of those of the table
                    for (int d = 0; d < R; d++) {
                        const float one = float(c.scale[d]) * c.unit * times * B::DIGITS;
                        fit[d] = one ? float(level[d]) / one : 0;
                    }
                    for (int j = 0; j < more->rank; j++)
                        for (int d = 0; d < R; d++) {
                            const float v = float(u[j * R + d]);
                            up[size_t(j * R + d)] = v * fit[d] * more->unit[j];
                            extra[d] += more->base[j] * v;
                        }
                    (m.isa->sums ? m.isa->sums : sums4)(down.data(), size_t(K), K, up.data(), R, R, more->rank, sum.data(), R, false);
                    for (int k = 0; k < K; k++)
                        for (int d = 0; d < R; d += 4) save(at(k) + d, vaddq_f32(load(at(k) + d), vld1q_f32(&sum[size_t(k) * R + size_t(d)])));
                }
                if (g) {
                    float square[R] = {};
                    for (int k = 0; k < K; k++) {
                        const F by = vdupq_n_f32(float(g->n[k])), zero = vdupq_n_f32(float(g->z[k]));
                        for (int d = 0; d < R; d += 4) {
                            const F v = load(at(k) + d), u = vmulq_f32(v, by);
                            vst1q_f32(less + d, vfmaq_f32(vld1q_f32(less + d), v, zero));
                            vst1q_f32(square + d, vfmaq_f32(vld1q_f32(square + d), u, u));
                        }
                    }
                    for (int d = 0; d < R; d++) much[d] = B::level(square[d] / float(o.parts));
                    for (int k = 0; k < K; k++)
                        for (int d = 0; d < R; d += 4) save(at(k) + d, vmulq_f32(load(at(k) + d), vmulq_n_f32(vld1q_f32(much + d), float(g->n[k]))));
                } else
                    for (int d = 0; d < R; d++) much[d] = float(level[d]);
                for (int d = 0; d < R; d++) {
                    const float by = float(c.scale[d]) * c.unit * times * B::DIGITS;
                    o.scale[size_t(p * R + d)] = by / much[d];
                    o.bias[size_t(p * R + d)] = float(c.bias[d]) * c.base - less[d] * by + extra[d];
                }
            });
        };
        if (!m.feed) {
            some(0, t.t.panels);
            return to;
        }
        for (const zd::Part& p : t.part) {
            t.t.base = m.feed->take(p.piece);
            some(p.first, p.last);
            m.feed->drop(p.piece);
        }
        return to;
    }

    int64_t start(const Table& t, const Sheet& x, const Sheet& y) {
        return net.start([w = t.w, &x, &y, parts = t.parts](Neural& e) { return e.product(x, *w, y, parts); });
    }

    // A sheet of a block that others use after it.
    const Sheet& sheet(int what, int b, const Table& t) { return net.sheet(what, b % slots, t.parts * high(b), t.columns); }

    // A row of the results, or the columns from .. to-1 of it. by: what its inputs were divided by.
    static void fetch(const Table& t, const Sheet& y, int i, float by, float* o) { fetch(t, y, i, by, o, 0, t.columns); }
    static void fetch(const Table& t, const Sheet& y, int i, float by, float* o, int from, int to) {
        const int step = y.rows / t.parts;
        for (int d = from; d < to; d += 4) {
            F v = load(B::row(y, i) + d);
            for (int p = 1; p < t.parts; p++) v = vaddq_f32(v, load(B::row(y, p * step + i) + d));
            vst1q_f32(o + d, vfmaq_f32(vld1q_f32(&t.bias[size_t(d)]), v, vmulq_n_f32(vld1q_f32(&t.scale[size_t(d)]), by)));
        }
    }

    // A row of the inputs, for a table with parts. Returns what it is divided by.
    static float send(const float* v, int count, const Sheet& to, int parts, int i) {
        const int step = to.rows / parts, some = count / parts;
        const float by = B::size(v, count);
        for (int p = 0; p < parts; p++) B::half(v + p * some, some, 1 / by, B::row(to, p * step + i));
        return by;
    }
};
#endif
} // namespace
} // namespace zd
