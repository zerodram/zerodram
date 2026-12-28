// batch FILE: time of batches of small random reads by a crew that waits in between, as in the attention of one layer; also beside two readers of whole megabytes
#include <atomic>
#include <chrono>
#include <condition_variable>
#include <cstdio>
#include <cstdlib>
#include <fcntl.h>
#include <mutex>
#include <pthread.h>
#include <random>
#include <sys/stat.h>
#include <thread>
#include <unistd.h>
#include <vector>
#include <algorithm>
static double now() { return std::chrono::duration<double>(std::chrono::steady_clock::now().time_since_epoch()).count(); }
struct Crew {
    std::vector<std::thread> t; std::mutex m; std::condition_variable go, end; int turn = 0, left = 0; bool stop = false; std::atomic<int> next{0}; int count = 0; void (*f)(int, void*) = nullptr; void* x = nullptr;
    Crew(int n, qos_class_t q) { for (int i = 0; i < n; i++) t.emplace_back([this, q] { pthread_set_qos_class_self_np(q, 0); int seen = 0; std::unique_lock<std::mutex> g(m); for (;;) { go.wait(g, [&] { return stop || turn != seen; }); if (stop) return; seen = turn; g.unlock(); for (int k; (k = next.fetch_add(1)) < count;) f(k, x); g.lock(); if (!--left) end.notify_one(); } }); }
    ~Crew() { { std::lock_guard<std::mutex> g(m); stop = true; } go.notify_all(); for (auto& i : t) i.join(); }
    template <class F> void run(int n, F&& fn) { { std::lock_guard<std::mutex> g(m); f = [](int k, void* p) { (*static_cast<std::remove_reference_t<F>*>(p))(k); }; x = &fn; count = n; next = 0; left = int(t.size()); turn++; } go.notify_all(); std::unique_lock<std::mutex> g(m); end.wait(g, [&] { return !left; }); }
};
int main(int, char** v) {
    const int fd = open(v[1], O_RDONLY); fcntl(fd, F_NOCACHE, 1); struct stat s; fstat(fd, &s); const int64_t pages = s.st_size / 16384;
    char* const slots = static_cast<char*>(aligned_alloc(16384, 16384 * 4096)); std::mt19937_64 r(7);
    for (const bool beside : {false, true}) {
        std::atomic<bool> quit{false}; std::vector<std::thread> big;
        if (beside) for (int i = 0; i < 2; i++) big.emplace_back([&, i] { char* b = static_cast<char*>(aligned_alloc(16384, 1 << 21)); std::mt19937_64 q(100 + unsigned(i)); while (!quit) { for (int k = 0; k < 2; k++) (void)!pread(fd, b, 1163264, int64_t(q() % uint64_t(pages - 200)) * 16384); usleep(2000); } free(b); });
        for (const int T : {8, 10, 16, 24, 32, 48}) {
            Crew c(T, QOS_CLASS_USER_INITIATED);
            for (const int n : {10, 40, 100}) {
                std::vector<double> d;
                for (int i = 0; i < 60; i++) { std::vector<int64_t> at(static_cast<size_t>(n)); for (auto& a : at) a = int64_t(r() % uint64_t(pages)) * 16384; usleep(3000); const double t = now(); c.run(n, [&](int k) { (void)!pread(fd, slots + k * 16384, 16384, at[size_t(k)]); }); d.push_back(now() - t); }
                std::sort(d.begin(), d.end()); std::printf("%s%2d threads, %3d reads: %5.2f ms (%3.0f us each)   ", n == 10 ? (beside ? "with large reads: " : "alone: ") : "", T, n, 1e3 * d[30], 1e6 * d[30] / n);
            }
            std::printf("\n");
        }
        quit = true; for (auto& t : big) t.join();
    }
}
