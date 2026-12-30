// The forward pass of dense models with recurrences and attentions, such as Qwen3.8-27B: files of kind 4 and version 13. The
// state of a token is a single vector, and after the recurrence or the attention of a layer come all its hidden units, as
// ordinary matrices that stay in memory. Nothing is chosen, so every token reads all weights once, and the rows of a pass share
// that: the more of them, the cheaper each one.
//
// Recurrences, attentions and the history of a conversation are those of hybrid.hpp, with the SiLU of the gates after a
// recurrence. An attention sees the whole text: the file says that its index reaches so far.
#pragma once
#include "hybrid.hpp"

namespace zd {
namespace {
struct Dense : Hybrid {
    using Hybrid::Hybrid;

    // The state of a row is the first of its branches.

    // The normalised state times n minus z: the input of the next product, in y.
    void input(const Gate& g) {
        encode(D, D, [&](int r, int c, Arena&, Range* v) {
            for (int i = r; i < r + c; i++) {
                const float* s = state(i);
                float* o = y + size_t(i) * size_t(D);
                const float q = inverse(s, D, 1.f / float(D));
                for (int d = 0; d < D; d += 4)
                    vst1q_f32(o + d, vsubq_f32(vmulq_f32(vmulq_n_f32(vld1q_f32(s + d), q), load(g.n + d)), load(g.z + d)));
                v[i - r] = span(o, D);
            }
            return y + size_t(r) * size_t(D);
        });
    }

    // Adds the results of a matrix to the states.
    void add(Matrix& t) {
        product(t, 1, [&](int p, Arena& s, int r, int c) { times(t, p, s, r, c, 1, 1, state(r) + p * R, BRANCHES * D, true); });
    }

    // The first half of a layer up to what later tokens need, and the rest.
    void learn(int l) {
        HybridLayer& f = m.hybrid[size_t(l)];
        input(f.gate[0]);
        multiply(f.m[3], a, wa);
        if (f.looks)
            remember(l);
        else
            recurrence(l);
    }
    void rest(int l) {
        HybridLayer& f = m.hybrid[size_t(l)];
        if (f.looks) attend(l);
        const int wide4 = f.looks ? A : V * UNIT;
        encode(wide4, int(wb), [&](int r, int c, Arena&, Range* v) {
            for (int i = 0; i < c; i++) v[i] = span(second(r + i), wide4);
            return second(r);
        });
        add(f.m[4]);
    }

    // The hidden units: 16 from every panel of matrix 5, silu(gate) * what it multiplies - zd, and then matrix 6. Every thread notes
    // the largest ones that it has seen of a row.
    void units(int l) {
        HybridLayer& f = m.hybrid[size_t(l)];
        input(f.gate[1]);
        reach.assign(z.arena.size() * size_t(n), Extent{vdupq_n_f32(0), vdupq_n_f32(0)});
        product(f.m[5], 2, [&](int p, Arena& s, int r, int c) {
            times(f.m[5], p, s, r, c, 1, 1, s.row, R, false);
            Extent* v = &reach[size_t(&s - z.arena.data()) * size_t(n) + size_t(r)];
            for (int i = 0; i < c; i++) Decoder::gate(s.row + i * R, f.zd + p * 16, nullptr, first(r + i) + p * 16, v[i]);
        });
        encode(M, int(wa), [&](int r, int c, Arena&, Range* v) {
            for (int i = 0; i < c; i++) {
                Extent e = reach[size_t(r + i)];
                for (size_t t = size_t(n + r + i); t < reach.size(); t += size_t(n)) {
                    e.lo = vminq_f32(e.lo, reach[t].lo);
                    e.hi = vmaxq_f32(e.hi, reach[t].hi);
                }
                v[i] = {vminvq_f32(e.lo), vmaxvq_f32(e.hi)};
            }
            return first(r);
        });
        add(f.m[6]);
    }

    void pass(const int32_t* cancel) override {
        const int L = int(m.h.layers);
        if (m.feed) m.feed->start(0);
        begin();
        single([&](int r, Arena&) { angles(line[size_t(r)].s, line[size_t(r)].pos, &angle[size_t(r) * 3 * PAIRS]); });
        for (int l = 0; l < L; l++) {
            need(!(cancel && __atomic_load_n(cancel, __ATOMIC_RELAXED)), "cancelled");
            need(l != 1 || !m.fault.exchange(false, std::memory_order_relaxed), "interrupted");
            learn(l);
            if (l + 1 == L) break;
            rest(l);
            units(l);
        }
        results();
        end();
    }

    // The second half of the last layer, for the rows that want a result, and the last normalisation. A state that a row wants is
    // its vector, and zeros where other models have more branches.
    void end() {
        if (!n) return;
        const int l = int(m.h.layers) - 1;
        rest(l);
        units(l);
        if (std::any_of(line.begin(), line.end(), [](const Line& i) { return i.state; })) {
            single([&](int r, Arena&) {
                if (float* const to = line[size_t(r)].state) {
                    std::memcpy(to, state(r), size_t(D) * 4);
                    std::fill_n(to + D, size_t((BRANCHES - 1) * D), 0.f);
                }
            });
            only([](const Line& i) { return i.hidden; });
            if (!n) return;
        }
        const float* const w = m.at<float>(m.h.norm);
        single([&](int r, Arena&) {
            const float* s = state(r);
            const float q = inverse(s, D, 1.f / float(D));
            float* o = line[size_t(r)].hidden;
            for (int d = 0; d < D; d += 4) vst1q_f32(o + d, vmulq_f32(vmulq_n_f32(vld1q_f32(s + d), q), vld1q_f32(w + d)));
        });
    }

    // The neural engine does not know these layers yet.
    int most(int, int) override { return 0; }
};
} // namespace
} // namespace zd
