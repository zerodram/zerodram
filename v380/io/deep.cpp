// how fast the parts of one layer come from the file of a long conversation: STRIDE between records, so many threads
#include <atomic>
#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <fcntl.h>
#include <pthread.h>
#include <random>
#include <thread>
#include <unistd.h>
#include <vector>
#include <algorithm>
int main(int c, char** v) {
    const int fd = open(v[1], O_RDONLY); fcntl(fd, F_NOCACHE, 1); const off_t size = lseek(fd, 0, SEEK_END), PAGE = 16384, REC = 21 * PAGE;
    std::mt19937_64 r(std::random_device{}());
    for (const int kind : {0, 1, 2, 3}) for (const int threads : {8, 16, 32, 64}) {
        std::vector<std::pair<off_t, size_t>> list; const off_t records = size / REC; const int layer = int(r() % 10);
        if (kind == 0) for (off_t k = 0; k < records; k++) for (int j = 0; j < 2; j++) { if (r() % 100 < 77) list.push_back({k * REC + (2 * layer + j) * PAGE, PAGE}); } // single parts
        if (kind == 1) for (off_t k = 0; k < records; k++) list.push_back({k * REC + 2 * layer * PAGE, 2 * PAGE}); // both parts of a layer at once
        if (kind == 2) for (off_t a = layer * (1 << 30) % (size - (1ll << 30)) / PAGE * PAGE, k = 0; k < 512; k++) list.push_back({a + k * (2 << 20), 2 << 20}); // as if they lay together
        if (kind == 3) { for (off_t k = 0; k < records; k++) for (int j = 0; j < 2; j++) if (r() % 100 < 20) list.push_back({k * REC + (2 * layer + j) * PAGE, PAGE}); } // few of them
        std::atomic<size_t> next{0}; std::atomic<int64_t> bytes{0}; std::vector<std::thread> t; const auto t0 = std::chrono::steady_clock::now();
        for (int i = 0; i < threads; i++) t.emplace_back([&] { pthread_set_qos_class_self_np(QOS_CLASS_USER_INITIATED, 0); void* b; posix_memalign(&b, 16384, 2 << 20); for (size_t k; (k = next++) < list.size();) bytes += pread(fd, b, list[k].second, list[k].first); free(b); });
        for (auto& x : t) x.join();
        const double s = std::chrono::duration<double>(std::chrono::steady_clock::now() - t0).count();
        printf("%s, %2d threads: %6zu reads, %.2f GB/s, %.0f thousand reads/s, %.3f s\n", kind == 0 ? "77%% of single parts" : kind == 1 ? "pairs" : kind == 2 ? "2 MB" : "20%% of single parts", threads, list.size(), double(bytes) / s / 1e9, double(list.size()) / s / 1e3, s);
    }
}
