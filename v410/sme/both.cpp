// both MODEL time UNITS NEONS SECONDS MATRICES ROWS: some threads with the matrix unit, some without, in classes of their own. UNITS, NEONS: 1h, 6b, 10l ... (interactive, background, utility)
#include "make.cpp"
#include "pool.hpp"
#include "zerodram.h"
#include "experts.hpp"
#include <chrono>
#include <string>
#include <cstring>
#include <thread>
#include <atomic>
#include <arm_acle.h>
static double now() { return std::chrono::duration<double>(std::chrono::steady_clock::now().time_since_epoch()).count(); }
#ifndef PACKS
#define PACKS 64
#endif
int main(int n, char** v) {
    const std::string what = v[2];
    zd_model* m = zd_open(v[1], 4, 0, int64_t(4e9));
    if (!m) { puts(zd_error()); return 1; }
    std::vector<const zd::Tree*> t;
    const int some = n > 6 ? atoi(v[6]) : 1000, R = n > 7 ? atoi(v[7]) : 1;
    if (m->h.kind == 4) { for (auto& l : m->hybrid) for (auto& x : l.m) if (x.t.grid && x.t.panels && int(t.size()) < some) t.push_back(&x.t); }
    else for (auto& l : m->l) for (auto& x : l.m) if (x.t.grid && x.t.panels && !x.t.fours && int(t.size()) < some) t.push_back(&x.t);
    size_t room = 0;
    for (auto* x : t) room += size_t(x->k) * size_t(x->panels) * 32 * 2;
    uint8_t* place = static_cast<uint8_t*>(mmap(nullptr, room, PROT_READ | PROT_WRITE, MAP_ANON | MAP_PRIVATE | MAP_NORESERVE, -1, 0));
    std::vector<pl::Planes> w(t.size());
    std::vector<size_t> from(t.size());
    size_t at = 0;
    double t0 = now();
    for (size_t i = 0; i < t.size(); i++) from[i] = at, at += size_t(t[i]->k) * size_t(t[i]->panels) * 32 * 2;
    std::atomic<bool> good{true};
    { zd::Pool pool(8); pool.run(int(t.size()), [&](int i, int) { if (!pl::make(*t[size_t(i)], w[size_t(i)], place + from[size_t(i)])) good = false; }); }
    size_t bytes = 0, most = 0, panels = 0, old = 0, more = 0;
    for (auto& x : w) { bytes += x.bytes; panels += x.panel.size(); most = std::max(most, size_t(x.sets)); for (auto& p : x.panel) { int c = 0; for (int i = 1; i <= pl::MOST - pl::LOW; i++) c += p.more[i]; more += c != 0; } }
    for (auto* x : t) for (int p = 0; p < x->panels; p++) { const auto f = [&]<int B, int T>(int, const uint8_t*, int c, const uint8_t*) { old += size_t(c) * 16 * size_t(x->joint ? B : B - 1); }; if (x->joint) zd::blocks<zd::Joint>(*x, p, f); else zd::blocks<zd::Grid>(*x, p, f); }
    printf("%zu matrices, %.1f MB, %.1f MB as planes, %zu panels, %zu of them with more than 6 planes, made in %.1f s, %s\n", t.size(), old / 1e6, bytes / 1e6, panels, more, now() - t0, good ? "good" : "BAD");
    if (!good) return 1;
    constexpr int ROWS = 8;
    std::vector<std::vector<int8_t>> x(ROWS, std::vector<int8_t>(32768 + 64)), z = x;
    std::vector<std::vector<int32_t>> sum(ROWS, std::vector<int32_t>(8192));
    zd::Row row[ROWS];
    uint32_t r = 12345;
    const auto next = [&] { r ^= r << 13; r ^= r >> 17; r ^= r << 5; return r; };
    for (int q = 0; q < ROWS; q++) {
        for (auto& a : x[size_t(q)]) a = int8_t(int(next() % 255) - 127);
        for (size_t i = 0; i < z[0].size(); i++) if (next() % 200 == 0) { int8_t& a = x[size_t(q)][i]; z[size_t(q)][i] = int8_t(a < 0 ? -int(next() % 129) : int(next() % 128)); a = a < 0 ? -127 : 127; }
        for (size_t g = 0; g < 8192; g++) for (int i = 0; i < 4; i++) sum[size_t(q)][g] += x[size_t(q)][4 * g + size_t(i)] + z[size_t(q)][4 * g + size_t(i)];
        row[q] = {x[size_t(q)].data(), z[size_t(q)].data(), sum[size_t(q)].data()};
    }
    std::vector<std::vector<uint64_t>> tab(ROWS, std::vector<uint64_t>(2 * 8193));
    const uint64_t* tabs[ROWS];
    for (int q = 0; q < ROWS; q++) tabs[q] = tab[size_t(q)].data();
    constexpr int MANY = 64;
    const auto size = [&](int rows) { return size_t(rows) * (MANY / pl::SHARE + 1) * most * 32; };
    if (what == "check") {
        std::atomic<size_t> wrong{0}, count{0};
        for (int rows : {1, 3})
            for (size_t i = 0; i < t.size(); i++) {
                for (int q = 0; q < rows; q++) pl::table(x[size_t(q)].data(), z[size_t(q)].data(), t[i]->k, tab[size_t(q)].data());
                std::vector<uint32_t> room2(size(rows));
                std::vector<int32_t> a(size_t(rows) * MANY * 32), b(size_t(rows) * 32);
                for (int p = 0; p < t[i]->panels; p += 12) {
                    const int e = std::min(p + 12, t[i]->panels);
                    int32_t* o[ROWS]; for (int q = 0; q < rows; q++) o[q] = a.data() + size_t(q) * MANY * 32;
                    pl::dot(w[i], p, e, rows, tabs, room2.data(), o);
                    for (int q = p; q < e; q++) for (int c = 0; c < rows; c++) { zd::grid_dot(*t[i], q, 1, &row[c], b.data()); count += 32; for (int j = 0; j < 32; j++) wrong += o[c][32 * (q - p) + j] != b[size_t(j)]; }
                }
            }
        printf("%zu of %zu sums are wrong\n", wrong.load(), count.load());
        return wrong != 0;
    }
    const int U = atoi(v[3]), N = atoi(v[4]);
    const auto kind = [](const char* w) { const char c = w[strlen(w) - 1]; return c == 'h' ? QOS_CLASS_USER_INTERACTIVE : c == 'l' ? QOS_CLASS_UTILITY : QOS_CLASS_BACKGROUND; };
    const qos_class_t uq = kind(v[3]), nq = kind(v[4]);
    const double seconds = atof(v[5]);
    const int T = U + N;
    std::vector<std::vector<uint32_t>> rooms(size_t(T), std::vector<uint32_t>(size(R)));
    std::vector<std::vector<int32_t>> out(ROWS, std::vector<int32_t>(1 << 20));
    // One word: the first panel that is left, and the end of them
    alignas(128) static std::atomic<uint64_t> range{0};
    alignas(128) static std::atomic<int> left{0};
    alignas(128) static std::atomic<int64_t> job{0};
    alignas(128) static std::atomic<bool> stop{false};
    static std::atomic<int64_t> units{0}, neons{0};
    int64_t now_job = 0; (void)now_job;
    // matrix, first, end: 16, 24, 24 bits
    const auto word = [](size_t i, int lo, int hi) { return uint64_t(i) << 48 | uint64_t(lo) << 24 | uint64_t(hi); };
    const auto work = [&](int id) {
        int did = 0;
        if (id < U) for (uint64_t r = range.load(std::memory_order_acquire);;) {
            const size_t i = size_t(r >> 48); const int lo = int(r >> 24 & 0xffffff), hi = int(r & 0xffffff);
            if (lo >= hi) break;
            const int to = std::min(lo + PACKS, hi);
            if (!range.compare_exchange_weak(r, word(i, to, hi), std::memory_order_acq_rel)) continue;
            int32_t* o[ROWS]; for (int q = 0; q < R; q++) o[q] = out[size_t(q)].data() + 32 * lo;
            pl::dot(w[i], lo, to, R, tabs, rooms[size_t(id)].data(), o);
            did += to - lo; units.fetch_add(to - lo, std::memory_order_relaxed);
            r = range.load(std::memory_order_acquire);
        } else for (uint64_t r = range.load(std::memory_order_acquire);;) {
            const size_t i = size_t(r >> 48); const int lo = int(r >> 24 & 0xffffff), hi = int(r & 0xffffff);
            // units begin at multiples of SHARE, so these take whole groups; with few left the unit does them alone
            const int from = std::max(lo, (hi - 1) / pl::SHARE * pl::SHARE);
            if (lo >= hi || (U && hi - lo < 24)) break;
            if (!range.compare_exchange_weak(r, word(i, lo, from), std::memory_order_acq_rel)) continue;
            for (int p = from; p < hi; p++) { int32_t o[ROWS * 32]; zd::grid_dot(*t[i], p, R, row, o); }
            did += hi - from; neons.fetch_add(hi - from, std::memory_order_relaxed);
            r = range.load(std::memory_order_acquire);
        }
        if (did) left.fetch_sub(did, std::memory_order_acq_rel);
    };
    std::vector<std::thread> threads;
    for (int id = 1; id < T; id++) threads.emplace_back([&, id] {
        pthread_set_qos_class_self_np(id < U ? uq : nq, 0);
        int64_t seen = 0;
        for (;;) {
            int64_t e;
            for (zd::Moment moment; (e = job.load(std::memory_order_acquire)) == seen;) { if (!moment.over()) zd::doze(job, seen); else job.wait(seen); }
            if (stop) return;
            seen = e;
            work(id);
        }
    });
    pthread_set_qos_class_self_np(U ? uq : nq, 0);
    int passes = 0;
    t0 = now();
    while (now() - t0 < seconds) {
        for (size_t i = 0; i < t.size(); i++) {
            if (U) for (int q = 0; q < R; q++) pl::table(x[size_t(q)].data(), z[size_t(q)].data(), t[i]->k, tab[size_t(q)].data());
            left.store(t[i]->panels, std::memory_order_relaxed);
            range.store(word(i, 0, t[i]->panels), std::memory_order_release);
            job.fetch_add(1, std::memory_order_release); job.notify_all();
            work(0);
            for (int v; (v = left.load(std::memory_order_acquire)) > 0;) zd::doze(left, v);
        }
        passes++;
    }
    const double s = (now() - t0) / passes;
    stop = true; job.fetch_add(1); job.notify_all(); for (auto& x : threads) x.join();
    printf("%s %s, %d rows: %.2f passes/s, %.2f ms, %.0f%% of the panels by the unit\n", v[3], v[4], R, 1 / s, s * 1e3, 100. * double(units) / double(units + neons));
}
