import sys
exec(open('/private/tmp/claude-501/s/054643510231/scratchpad/t/edit33.py').read().split("f = F('src/text.hpp')")[0])
f = F('src/decoder.hpp')
f.ch('#include "card.hpp"\n', '#include "bridge.hpp"\n#include "card.hpp"\n')
f.ch('''    std::atomic<bool> broken{false};
''', '''    std::atomic<bool> broken{false};
    Bridge* net = nullptr; // the neural engine computes the products of this pass
''')
f.ch('''    template <class Fn> void encode(int k, int stride, Fn&& make) {
''', '''    template <class Fn> void encode(int k, int stride, Fn&& make) {
        if (net) {
            net->inputs(n, k);
            rows([&](int r, int c, Arena& a) {
                Range own[R];
                const float* v = make(r, c, a, own);
                for (int i = 0; i < c; i++) net->put(r + i, v + size_t(i) * size_t(stride));
            });
            return;
        }
''')
f.ch('''    // f(panel, scratch, first row, rows) for all panels.''', '''    // The product of the encoded inputs and a matrix, by the neural engine. While it computes, the threads unpack the next
    // weights and move the last results.
    void distant(Matrix& t, float* out, size_t stride) {
        using B = Bridge;
        const int K = t.t.k, P = t.t.panels, tiles = (P + B::OUTER - 1) / B::OUTER, per = (P + tiles - 1) / tiles, parts = net->parts,
                  blocks = int(net->x.size()) / parts;
        struct Open {
            int64_t number;
            int tile, block, part;
            const B::Sheet* y;
        };
        std::deque<Open> open;
        int64_t count = 0;
        const Columns none{};
        std::vector<Columns> of(size_t(P), none);
        const auto close = [&] {
            const Open o = open.front();
            net->finish(o.number);
            open.pop_front();
            const int from = o.block * B::BLOCK, some = std::min(B::BLOCK, n - from), first = o.tile * per, last = std::min(P, first + per);
            z.pool.run((some + 15) / 16, [&](int i, int) {
                for (int r = i * 16; r < std::min(some, (i + 1) * 16); r++)
                    for (int p = first; p < last; p++) {
                        const float16_t* v = B::row(*o.y, r) + (p - first) * R;
                        float* const to = out + size_t(from + r) * stride + p * R;
                        const Columns& c = of[size_t(p)];
                        for (int d = 0; d < R; d += 4) {
                            const F e = vcvt_f32_f16(vld1_f16(v + d));
                            vst1q_f32(to + d, o.part ? vaddq_f32(vld1q_f32(to + d), e) : vfmaq_n_f32(e, vcvt_f32_f16(vld1_f16(c.bias + d)), c.base));
                        }
                    }
            }, true);
        };
        const auto weights = [&](int tile, int part) -> const B::Sheet& {
            return net->sheet(B::WEIGHTS, tile % 2 * 8 + part, std::min(B::INNER, K - part * B::INNER), per * R);
        };
        const auto send = [&](int tile) {
            for (int b = 0; b < blocks; b++)
                for (int j = 0; j < parts; j++) {
                    if (open.size() == 3) close();
                    const B::Sheet &x = *net->x[size_t(b * parts + j)], &w = weights(tile, j),
                                   &y = net->sheet(B::RESULTS, int(count++ % 3), x.rows, per * R);
                    open.push_back({net->start([&x, &w, &y](Neural& e) { return e.product(x, w, y); }), tile, b, j, &y});
                }
        };
        int filled = 0; // panels
        const auto fill = [&](int first, int last) { // these are in memory
            while (first < last) {
                const int tile = first / per, stop = std::min(last, (tile + 1) * per);
                while (!open.empty() && open.front().tile <= tile - 2) close(); // its weights are no longer in use
                const B::Sheet* w[8];
                for (int j = 0; j < parts; j++) w[j] = &weights(tile, j);
                z.pool.run(stop - first, [&](int i, int id) {
                    Arena& a = z.arena[size_t(id)];
                    const int p = first + i;
                    a.unfold(t.t, p);
                    of[size_t(p)] = t.columns(p, nullptr);
                    B::spread(a, K, of[size_t(p)], [&](int k, float16_t** o) {
                        o[0] = B::row(*w[k / B::INNER], k % B::INNER) + (p - tile * per) * R;
                        o[1] = o[0] + 16;
                    });
                });
                filled += stop - first;
                first = stop;
                if (filled == P || filled == (tile + 1) * per) send(tile);
            }
        };
        if (!m.feed)
            fill(0, P);
        else
            for (const Part& p : t.part) {
                t.t.base = m.feed->take(p.piece);
                fill(p.first, p.last);
                while (!open.empty()) close(); // the scales of the columns lie there, too
                m.feed->drop(p.piece);
            }
        while (!open.empty()) close();
    }

    // f(panel, scratch, first row, rows) for all panels.''')
f.ch('''        for (Job& j : job) j.away = m.aide && m.store->far(j.expert);
''', '''        for (Job& j : job) j.away = m.aide && m.store->far(j.expert);
        if (net) {
            fleet();
            return;
        }
''')
f.ch('''    // Up to CHUNKS rows of an expert.
    struct Chore {''', '''    // The experts on the neural engine. Every thread prepares one, waits until it is its turn, and adds the results in the order
    // of the experts.
    void fleet() {
        using B = Bridge;
        constexpr int MOST = 2048, SLOTS = 6;
        struct Task {
            int job, at, count;
        };
        std::vector<Task> task;
        for (int i = 0; i < int(job.size()); i++)
            for (int k = 0; k < job[size_t(i)].count; k += MOST) task.push_back({i, k, std::min(MOST, job[size_t(i)].count - k)});
        std::mutex door;
        std::condition_variable next;
        int turn = 0, due = 0;
        const char* wrong = nullptr;
        const auto pass = [&](int& v) {
            {
                std::lock_guard<std::mutex> g(door);
                v++;
            }
            next.notify_all();
        };
        const auto wait = [&](const int& v, int i) {
            std::unique_lock<std::mutex> g(door);
            next.wait(g, [&] { return v >= i; });
        };
        z.pool.run(int(task.size()), [&](int i, int id) {
            Arena& a = z.arena[size_t(id)];
            const Task& t = task[size_t(i)];
            const Job& j = job[size_t(t.job)];
            const User* const u = &user[size_t(j.first + t.at)];
            const int slot = i % SLOTS, high = B::height(t.count);
            wait(due, i - SLOTS + 1);
            const uint8_t* const p = broken ? nullptr : ask(j.expert, t.at);
            const B::Sheet &x4 = net->sheet(B::ROWS, slot, high, D), &w = net->sheet(B::FIRST, slot, D, 2 * M), &b = net->sheet(B::SHIFT, slot, 1, 2 * M),
                           &v = net->sheet(B::SECOND, slot, M, D), &c = net->sheet(B::SHIFT2, slot, 1, D), &y4 = net->sheet(B::SUMS, slot, high, D);
            if (p) {
                const Expert e = expert(p);
                for (int q = 0; q < e.t[0].panels; q++) { // every panel has the gates of 16 hidden units, and what they multiply
                    a.unfold(e.t[0], q);
                    const Columns o = e.columns(0, q, nullptr);
                    B::spread(a, D, o, [&](int k, float16_t** to) {
                        to[0] = B::row(w, k) + 16 * q;
                        to[1] = to[0] + M;
                    });
                    for (int d = 0; d < 16; d++) {
                        B::row(b, 0)[16 * q + d] = float16_t(float(o.bias[d]) * o.base);
                        B::row(b, 0)[M + 16 * q + d] = float16_t(float(o.bias[16 + d]) * o.base);
                    }
                }
                for (int q = 0; q < e.t[1].panels; q++) {
                    a.unfold(e.t[1], q);
                    const Columns o = e.columns(1, q, nullptr);
                    B::spread(a, M, o, [&](int k, float16_t** to) {
                        to[0] = B::row(v, k) + R * q;
                        to[1] = to[0] + 16;
                    });
                    float less[R] = {};
                    for (int k = 0; k < M; k++)
                        for (int d = 0; d < R; d += 4)
                            vst1q_f32(less + d, vfmaq_n_f32(vld1q_f32(less + d), vcvt_f32_f16(vld1_f16(B::row(v, k) + R * q + d)), float(e.mean[k])));
                    for (int d = 0; d < R; d++) B::row(c, 0)[R * q + d] = float16_t(float(o.bias[d]) * o.base - less[d]);
                }
                for (int k = 0; k < t.count; k++) net->get(u[k].row, B::row(x4, k));
                m.store->drop(j.expert, t.at + t.count < j.count);
            }
            wait(turn, i);
            const char* const bad = p ? net->engine->expert(x4, w, b, v, c, y4) : nullptr;
            if (bad) {
                std::lock_guard<std::mutex> g(door);
                wrong = bad;
            }
            pass(turn);
            wait(due, i);
            if (p && !bad)
                for (int k = 0; k < t.count; k++) {
                    const float16_t* const from = B::row(y4, k);
                    float* const o = x + size_t(u[k].row) * size_t(D);
                    for (int d = 0; d < D; d += 4)
                        vst1q_f32(o + d, vfmaq_n_f32(vld1q_f32(o + d), vcvt_f32_f16(vld1_f16(from + d)), u[k].share));
                }
            pass(due);
        });
        if (wrong) fail(wrong);
    }

    // Up to CHUNKS rows of an expert.
    struct Chore {''')
f.save()
f = F('src/hybrid.hpp')
f.ch('''    void multiply(Matrix& t, float* out, size_t stride) {
''', '''    void multiply(Matrix& t, float* out, size_t stride) {
        if (net) {
            distant(t, out, stride);
            return;
        }
''')
f.ch('''        pass(cancel);
        for (Part& p : part) {
''', '''        net = n >= Bridge::LEAST && !line[0].hidden ? m.bridge() : nullptr;
        pass(cancel);
        net = nullptr;
        for (Part& p : part) {
''')
f.ch('''        if (last) results();
        if (!n) return;
''', '''        if (last) {
            results();
            net = nullptr;
        }
        if (!n) return;
''')
f.save()
f = F('src/model.hpp')
f.ch('''    std::unique_ptr<zd::Aide> aide;   // some of the experts, on a GPU
''', '''    std::unique_ptr<zd::Aide> aide;   // some of the experts, on a GPU
    std::shared_ptr<zd::Bridge> way;  // to the neural engine, for long texts
    bool asked = false;               // whether there is one
    zd::Bridge* bridge();
''')
f.ch('''struct zd_model {
''', '''namespace zd {
class Bridge;
}

struct zd_model {
''')
f.save()
f = F('src/engine.cpp')
f.ch('''int zd_unfold(zd_model* m, int l, int i, int16_t* o) {
''', '''zd::Bridge* zd_model::bridge() {
    if (!std::exchange(asked, true)) way = Bridge::make();
    return way.get();
}

int zd_unfold(zd_model* m, int l, int i, int16_t* o) {
''')
f.save()
f = F('build.sh')
f.ch('''    "$cxx" "${apple[@]}" "$@" src/reader.mm''', '''    "$cxx" "${apple[@]}" "$@" -dynamiclib src/neural.mm -framework CoreML -framework CoreVideo -framework Foundation -o "$out/libzerodram_neural.dylib"
    "$cxx" "${apple[@]}" "$@" src/reader.mm''')
f.save()
