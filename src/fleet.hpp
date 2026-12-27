// The experts of a long text on the neural engine, for all large models. engine.cpp includes this after decoder.hpp.
//
// The weights of an expert cost the engine as much time as some hundred rows, and it is fastest with a few thousand rows at once.
// So the rows of an expert are cut into pieces of 128, 256, 512 ... rows, and pieces of the same size go to the engine together.
// Large experts go alone, and their pieces one after the other, so the weights are unpacked once.
// The processor unpacks the weights, computes the hidden units between the two products, and adds the results. An expert with a few
// rows takes it less time than its weights would for the engine, so it computes these itself while it waits.
#pragma once
#include "decoder.hpp"

namespace zd {
namespace {
#ifdef __aarch64__
struct Fleet {
    using B = Bridge;
    using Sheet = B::Sheet;
    static constexpr int PARTS = 4,     // products with many inputs add the results of so many parts of them
                         LEAST = 128,   // rows of a piece
                         TOGETHER = 4,  // most pieces of a group
                         WEIGHTS = 256, // the weights of a piece cost as much as so many rows
                         SOME = 32,     // rows that a thread takes at once
                         FEWER = 64,    // experts with fewer rows stay with the processor
                         SLICE = 12;    // so many of them at once
    struct Sizes {
        int most = 4096, together = TOGETHER; // rows and pieces that go to the engine at once
        int slots = 4;                        // groups that are between the first and the last step at the same time
        int parts = 1;                        // of the second product

        Sizes(size_t dim, size_t hidden, int room) {
            most = std::min(most, room);
            if (dim * hidden > size_t(4 << 20)) most = 1024, together = 1;
            if (hidden > 1024) parts = PARTS;
        }
    };

    struct Piece {
        int job, at, count, rows; // the users at .. at + count - 1 of a job, and rows of the products
    };
    struct Group {
        int first, count, rows, room; // its pieces, and for how many of them the products have room
        int bed;                      // which weights: groups that follow each other can have the same
    };

    // The weights of a group, besides those in the sheets. Everything for every piece.
    struct Bed {
        int now = -1;                               // it has these
        std::vector<float> scale, bias, down, plus; // of the columns of both products
        std::vector<float16_t> mean, size;          // of the hidden units
    };

    Decoder& d;
    Bridge& net;
    const int D, M;
    const Sizes size;
    std::vector<Piece> piece;
    std::vector<Group> group;
    std::vector<Bed> bed;
    std::vector<std::vector<float>> less; // [pieces][rows] of the groups on their way: what the hidden units of a row were divided by
    std::vector<Decoder::Job> few;        // the processor computes these itself
    std::vector<uint8_t> rough;           // are they good enough without their last bits?
    size_t made = 0;                      // so many of them are done

    explicit Fleet(Decoder& o)
        : d(o), net(*o.net), D(o.D), M(o.M), size(size_t(D), size_t(M), net.room), bed(size_t(size.slots)), less(size_t(size.slots)) {
        if (d.apart) {
            size_t k = 0;
            for (size_t i = 0; i < d.job.size(); i++) {
                if (d.job[i].count < FEWER) {
                    few.push_back(d.job[i]);
                    rough.push_back(d.vague[i]);
                } else {
                    d.job[k] = d.job[i];
                    d.vague[k++] = d.vague[i];
                }
            }
            d.job.resize(k);
            d.vague.resize(k);
        }
        arrange();
    }

    // Computes some of the experts with a few rows, or all that are left. False: there is nothing to do now.
    bool fill(bool rest) {
        size_t e = made;
        while (e < few.size() && (rest || (e < made + SLICE && d.m.store->ready(few[e].expert)))) e++;
        if (e == made) return false;
        std::vector<Decoder::Job> some(few.begin() + ptrdiff_t(made), few.begin() + ptrdiff_t(e));
        some.swap(d.job);
        float* const x = d.x;
        if (!group.empty()) d.x = d.apart; // else nobody adds to it at the same time
        d.crowd();
        d.x = x;
        some.swap(d.job);
        made = e;
        return true;
    }

    // The rows of the products for the next piece of an expert that has c rows left. price: of all pieces that they need.
    int next(int c, int* price = nullptr) const {
        int all = LEAST;
        while (all < c && all < size.most) all *= 2;
        int best = all + WEIGHTS, take = all;
        if (c <= all && all > LEAST) { // perhaps two smaller ones
            int rest;
            next(c - all / 2, &rest);
            if (all / 2 + WEIGHTS + rest < best) {
                best = all / 2 + WEIGHTS + rest;
                take = all / 2;
            }
        }
        if (price) *price = best;
        return take;
    }

    // Cuts the rows of the jobs into pieces, and orders the jobs as their experts are needed.
    void arrange() {
        std::vector<Piece> all;
        for (int i = 0; i < int(d.job.size()); i++)
            for (int at = 0, c = d.job[size_t(i)].count; c > 0;) {
                const int rows = next(c), count = std::min(c, rows);
                all.push_back({i, at, count, rows});
                at += count;
                c -= count;
            }
        const bool alone = size.together == 1;
        for (int i = 0; alone && i < int(all.size()); i++) {
            const bool same = i && all[size_t(i)].job == all[size_t(i - 1)].job;
            group.push_back({i, 1, all[size_t(i)].rows, 1, i ? group.back().bed + !same : 0});
        }
        if (!alone) std::stable_sort(all.begin(), all.end(), [](const Piece& a, const Piece& b) { return a.rows > b.rows; });
        for (size_t i = 0; !alone && i < all.size();) {
            const int rows = all[i].rows, room = std::min(size.together, size.most / rows);
            size_t e = i;
            while (e < all.size() && all[e].rows == rows) e++;
            // The last group may have room for what would be a group of its own.
            size_t more = e;
            while (more < all.size() && all[more].rows * 2 == rows) more++;
            const size_t free = (size_t(room) - (e - i) % size_t(room)) % size_t(room), rest = (more - e) % size_t(std::min(size.together, size.most / (rows / 2)));
            if (rest <= free) {
                for (size_t k = e; k < e + rest; k++) all[k].rows = rows;
                e += rest;
            }
            for (; i < e; i += size_t(room)) group.push_back({int(i), int(std::min(size_t(room), e - i)), rows, room, int(group.size())});
            i = e;
        }
        // Whose first piece comes first.
        std::vector<int> place(d.job.size(), -1);
        std::vector<Decoder::Job> job;
        std::vector<uint8_t> vague;
        for (Piece& p : all) {
            int& k = place[size_t(p.job)];
            if (k < 0) {
                k = int(job.size());
                job.push_back(d.job[size_t(p.job)]);
                vague.push_back(d.vague[size_t(p.job)]);
            }
            p.job = k;
        }
        piece = std::move(all);
        d.job = std::move(job);
        d.vague = std::move(vague);
        d.order.clear();
        d.crew.clear();
        for (const auto* from : {&d.job, &few})
            for (const Decoder::Job& j : *from) d.order.push_back(j.expert), d.crew.push_back(j.count);
        d.vague.insert(d.vague.end(), rough.begin(), rough.end());
    }

    // Bytes that this can need, for texts with so many rows.
    static size_t bytes(size_t dim, size_t hidden, int room = B::FULL) {
        const Sizes s(dim, hidden, room);
        size_t rows = 0, pieces = 0;
        for (int r = LEAST; r <= s.most; r *= 2) {
            const int fits = std::min(s.together, s.most / r);
            if (fits * 2 > s.together) rows += size_t(fits * r); // else others need the same memory
            if (r * s.together >= s.most) pieces += size_t(fits);
        }
        return size_t(s.slots) * 2 * (rows * (dim + size_t(PARTS) * 2 * hidden + hidden + size_t(s.parts) * dim) + pieces * 3 * dim * hidden);
    }

    const Sheet& first(int what, const Group& g, int k, int columns) { return net.sheet(what, k, PARTS * g.room * g.rows, columns); }
    const float16_t* input(int row) const { return B::row(*net.x[size_t(row / B::BLOCK)], row % B::BLOCK); }
    const Decoder::User* users(const Piece& p) const { return &d.user[size_t(d.job[size_t(p.job)].first + p.at)]; }

    // Are the weights there?
    bool there(int i) const {
        const Group& g = group[size_t(i)];
        return bed[size_t(g.bed % size.slots)].now == g.bed || std::all_of(&piece[size_t(g.first)], &piece[size_t(g.first)] + g.count, [&](const Piece& p) { return d.m.store->ready(d.job[size_t(p.job)].expert); });
    }

    // The weights and the inputs of a group.
    int64_t load(int i) {
        const Group& g = group[size_t(i)];
        const int k = i % size.slots, place = g.bed % size.slots, P1 = 2 * M / R, P2 = D / R;
        const size_t up = size_t(2 * M), down = size_t(D), units = size_t(M);
        Bed& s = bed[size_t(place)];
        const bool fresh = s.now != g.bed; // else a group before it has unpacked them
        if (fresh) {
            s.now = -1;
            for (auto* v : {&s.scale, &s.bias}) v->resize(size_t(g.count) * up);
            for (auto* v : {&s.down, &s.plus}) v->resize(size_t(g.count) * down);
            for (auto* v : {&s.mean, &s.size}) v->resize(size_t(g.count) * units);
        }
        less[size_t(k)].resize(size_t(g.count) * size_t(g.rows));
        const Sheet &in = first(B::ROWS, g, k, D / PARTS), &a = net.sheet(B::FIRST, place, g.room * D, 2 * M), &b = net.sheet(B::SECOND, place, g.room * M, D);

        struct Taken { // their weights stay where they are
            Fleet& f;
            const Group& g;
            const bool once; // for all pieces of an expert
            const uint8_t* at[TOGETHER];
            int count = 0;
            Taken(Fleet& o, const Group& which, bool some) : f(o), g(which), once(f.size.together == 1) {
                try {
                    for (; some && count < g.count; count++) {
                        const Piece& p = f.piece[size_t(g.first + count)];
                        at[count] = f.d.m.store->take(f.d.job[size_t(p.job)].expert, !once && p.at > 0);
                    }
                } catch (...) {
                    drop();
                    throw;
                }
            }
            ~Taken() { drop(); }
            void drop() {
                while (count) {
                    const Piece& p = f.piece[size_t(g.first + --count)];
                    const Decoder::Job& j = f.d.job[size_t(p.job)];
                    f.d.m.store->drop(j.expert, !once && p.at + p.count < j.count);
                }
            }
        } taken(*this, g, fresh);

        int bundles[TOGETHER + 1] = {}; // of rows
        for (int q = 0; q < g.count; q++) bundles[q + 1] = bundles[q] + (piece[size_t(g.first + q)].count + SOME - 1) / SOME;
        const int A = fresh ? g.count * P1 : 0, all = fresh ? A + g.count * P2 : 0;
        d.z.pool.run(all + bundles[g.count], [&](int t, int id) {
            Arena& w = d.z.arena[size_t(id)];
            if (t >= all) {
                t -= all;
                const int q = int(std::upper_bound(bundles, bundles + g.count + 1, t) - bundles) - 1, from = (t - bundles[q]) * SOME;
                const Piece& p = piece[size_t(g.first + q)];
                const Decoder::User* const u = users(p);
                for (int r = from; r < std::min(p.count, from + SOME); r++) {
                    if (r + 1 < p.count) B::soon(input(u[r + 1].row), size_t(D) * 2);
                    const float16_t* const v = input(u[r].row);
                    for (int j = 0; j < PARTS; j++) B::copy(B::row(in, (q * PARTS + j) * g.rows + r), v + j * (D / PARTS), D / PARTS);
                }
                return;
            }
            const bool back = t >= A;
            const int q = back ? (t - A) / P2 : t / P1, p = back ? (t - A) % P2 : t % P1, inputs = back ? M : D;
            const Expert e = d.expert(taken.at[q]);
            if (!back && !p) {
                std::memcpy(&s.mean[size_t(q) * units], e.mean, units * 2);
                if (e.size) std::memcpy(&s.size[size_t(q) * units], e.size, units * 2);
            }
            float16_t level[R];
            w.unfold(e.t[back], p);
            B::levels(w, inputs, level);
            const Sheet& o = back ? b : a;
            B::spread(w, inputs, level, [&](int n, float16_t** to) {
                to[0] = B::row(o, q * inputs + n) + p * R;
                to[1] = to[0] + 16;
            });
            const Columns c = e.columns(back, p, nullptr);
            const size_t n = size_t(q) * (back ? down : up) + size_t(p * R);
            float *const scale = (back ? s.down : s.scale).data() + n, *const bias = (back ? s.plus : s.bias).data() + n;
            for (int j = 0; j < R; j++) {
                scale[j] = float(c.scale[j]) * c.unit * B::DIGITS / float(level[j]);
                bias[j] = float(c.bias[j]) * c.base;
            }
        });
        s.now = g.bed;
        return net.start([&in, &a, &y = first(B::RESULTS, g, k, 2 * M), n = PARTS * g.room](Neural& e) { return e.product(in, a, y, n); });
    }

    // f(piece of the group, its first and its last row + 1), for all rows.
    template <class Fn> void rows(const Group& g, Fn&& f) {
        int bundles[TOGETHER + 1] = {};
        for (int q = 0; q < g.count; q++) bundles[q + 1] = bundles[q] + (piece[size_t(g.first + q)].count + SOME - 1) / SOME;
        d.z.pool.run(bundles[g.count], [&](int t, int) {
            const int q = int(std::upper_bound(bundles, bundles + g.count + 1, t) - bundles) - 1, from = (t - bundles[q]) * SOME;
            f(q, from, std::min(piece[size_t(g.first + q)].count, from + SOME));
        });
    }

    int64_t units(int i) {
        const Group& g = group[size_t(i)];
        const int k = i % size.slots, place = g.bed % size.slots, parts = size.parts, some = M / parts;
        const Bed& s = bed[size_t(place)];
        std::vector<float>& units = less[size_t(k)];
        const Sheet &y = first(B::RESULTS, g, k, 2 * M), &to = net.sheet(B::UNITS, k, g.room * parts * g.rows, some);
        const bool sized = d.m.h.kind == 3;
        rows(g, [&](int q, int from, int end) {
            const Decoder::User* const u = users(piece[size_t(g.first + q)]);
            const float *const scale = &s.scale[size_t(q) * size_t(2 * M)], *const bias = &s.bias[size_t(q) * size_t(2 * M)];
            const float16_t *const mean = &s.mean[size_t(q) * size_t(M)], *const sizes = sized ? &s.size[size_t(q) * size_t(M)] : nullptr;
            float h[8192];
            for (int r = from; r < end; r++) {
                const float by = net.grow[size_t(u[r].row)];
                const float16_t* v[PARTS];
                for (int j = 0; j < PARTS; j++) v[j] = B::row(y, (q * PARTS + j) * g.rows + r);
                Decoder::Extent none{vdupq_n_f32(0), vdupq_n_f32(0)};
                for (int c = 0; c < 2 * M; c += R) {
                    float t[R];
                    for (int o = 0; o < R; o += 4) {
                        F sum = zd::load(v[0] + c + o);
                        for (int j = 1; j < PARTS; j++) sum = vaddq_f32(sum, zd::load(v[j] + c + o));
                        vst1q_f32(t + o, vfmaq_f32(vld1q_f32(bias + c + o), sum, vmulq_n_f32(vld1q_f32(scale + c + o), by)));
                    }
                    d.gate(t, mean + c / 2, sizes ? sizes + c / 2 : nullptr, h + c / 2, none);
                }
                const float most = units[size_t(q * g.rows + r)] = B::size(h, M);
                for (int j = 0; j < parts; j++) B::half(h + j * some, some, 1 / most, B::row(to, (q * parts + j) * g.rows + r));
            }
        });
        return net.start([&to, &w = net.sheet(B::SECOND, place, g.room * M, D), &o = net.sheet(B::SUMS, k, g.room * parts * g.rows, D), n = g.room * parts](Neural& e) {
            return e.product(to, w, o, n);
        });
    }

    // Every row gets the results in the order of the groups, so the sums do not depend on the threads.
    int64_t add(int i) {
        const Group& g = group[size_t(i)];
        const int k = i % size.slots, parts = size.parts, shards = std::max(1, d.n / 256);
        const Bed& s = bed[size_t(g.bed % size.slots)];
        const std::vector<float>& units = less[size_t(k)];
        const Sheet& y = net.sheet(B::SUMS, k, g.room * parts * g.rows, D);
        d.z.pool.run(shards, [&](int part, int) {
            const int low = int(int64_t(d.n) * part / shards), high = int(int64_t(d.n) * (part + 1) / shards);
            for (int q = 0; q < g.count; q++) {
                const Piece& p = piece[size_t(g.first + q)];
                const Decoder::User* const all = users(p); // in the order of their rows
                const float *const scale = &s.down[size_t(q) * size_t(D)], *const bias = &s.plus[size_t(q) * size_t(D)];
                for (const auto* u = std::lower_bound(all, all + p.count, low, [](const auto& a, int row) { return a.row < row; }); u < all + p.count && u->row < high; u++) {
                    const int r = q * g.rows + int(u - all);
                    const float16_t* v[PARTS];
                    for (int j = 0; j < parts; j++) v[j] = B::row(y, (q * parts + j) * g.rows + int(u - all));
                    float* const o = d.x + size_t(u->row) * size_t(D);
                    if (u + 1 < all + p.count) B::soon(d.x + size_t(u[1].row) * size_t(D), size_t(D) * 4, true);
                    const float share = u->share, by = share * units[size_t(r)];
                    for (int c = 0; c < D; c += 4) {
                        F sum = zd::load(v[0] + c);
                        for (int j = 1; j < parts; j++) sum = vaddq_f32(sum, zd::load(v[j] + c));
                        vst1q_f32(o + c, vfmaq_f32(vfmaq_n_f32(vld1q_f32(o + c), vld1q_f32(bias + c), share), sum, vmulq_n_f32(vld1q_f32(scale + c), by)));
                    }
                }
            }
        });
        return 0;
    }

    void run() {
        const size_t some = size_t(d.n) * size_t(D);
        const bool both = !few.empty() && !group.empty();
        const auto all = [&](auto&& f) { // f(first number, count) for all rows
            d.z.pool.run((d.n + SOME - 1) / SOME, [&](int i, int) { f(size_t(i * SOME) * size_t(D), std::min(some - size_t(i * SOME) * size_t(D), size_t(SOME * D))); });
        };
        if (both) all([&](size_t at, size_t count) { std::fill_n(d.apart + at, count, 0.f); });
        d.m.store->plan(d.order.data(), d.crew.data(), int(d.order.size()), d.vague.data());
        net.chain(int(group.size()), size.slots, {{false, [&](int i) { return load(i); }, [&](int i) { return there(i); }},
                                             {false, [&](int i) { return units(i); }},
                                             {true, [&](int i) { return add(i); }}}, [&] { return fill(false); });
        fill(true);
        if (both) all([&](size_t at, size_t count) {
            for (size_t i = at; i < at + count; i += 4) vst1q_f32(d.x + i, vaddq_f32(vld1q_f32(d.x + i), vld1q_f32(d.apart + i)));
        });
    }
};

void Decoder::fleet() { Fleet(*this).run(); }
#else
void Decoder::fleet() {}
#endif
} // namespace
} // namespace zd
