// disk.cpp: how fast the disk gives pieces of a file, F_NOCACHE, with this many threads. disk FILE BYTES THREADS TOTAL_GB
#include <atomic>
#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <fcntl.h>
#include <random>
#include <thread>
#include <unistd.h>
#include <vector>
int main(int c, char** v) {
    const size_t piece = size_t(atof(v[2])) / 16384 * 16384, total = size_t(atof(v[4]) * 1e9);
    const int f = open(v[1], O_RDONLY), T = atoi(v[3]);
    fcntl(f, F_NOCACHE, 1);
    const size_t size = size_t(lseek(f, 0, SEEK_END)), count = total / piece;
    std::mt19937_64 g(std::random_device{}());
    std::vector<size_t> at(count);
    for (auto& a : at) a = g() % (size / piece - 1) * piece;
    std::atomic<size_t> next{0};
    const auto t = std::chrono::steady_clock::now();
    std::vector<std::thread> all;
    for (int i = 0; i < T; i++) all.emplace_back([&] {
        void* p; posix_memalign(&p, 16384, piece);
        for (size_t k; (k = next++) < count;) if (pread(f, p, piece, off_t(at[k])) != ssize_t(piece)) puts("?");
        free(p);
    });
    for (auto& a : all) a.join();
    const double s = std::chrono::duration<double>(std::chrono::steady_clock::now() - t).count();
    printf("pieces of %.2f MB, %d threads: %.2f GB/s\n", piece / 1e6, T, double(count * piece) / 1e9 / s);
}
