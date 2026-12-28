// io FILE: speed of reading parts of 33,280 bytes at a distance of 344,064, and of whole megabytes, with 1, 4, 8 and 16 threads, past the cache of the system.
#include <atomic>
#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <fcntl.h>
#include <sys/stat.h>
#include <thread>
#include <unistd.h>
#include <vector>
int main(int c, char** v) {
    const int f = open(v[1], O_RDONLY); fcntl(f, F_NOCACHE, 1); struct stat s; fstat(f, &s);
    const auto now = [] { return std::chrono::duration<double>(std::chrono::steady_clock::now().time_since_epoch()).count(); };
    for (const auto [piece, step] : {std::pair<size_t, size_t>{33280, 344064}, {32768, 344064}, {16384, 344064}, {49152, 344064}, {344064, 344064}, {1 << 20, 1 << 20}})
        for (const int T : {1, 4, 8, 16}) {
            static size_t from = 0; from += 777 * 16384; // other places than before
            const size_t many = std::min<size_t>((size_t(s.st_size) - 2e9) / step, piece > 100000 ? 1200 : 6000); std::atomic<size_t> next{0}; std::vector<std::thread> t; const double a = now();
            for (int i = 0; i < T; i++) t.emplace_back([&] { char* b = static_cast<char*>(aligned_alloc(16384, 2 << 20)); for (size_t k; (k = next++) < many;) if (pread(f, b, piece, off_t((from + k * step) % (size_t(s.st_size) - 2000000))) != ssize_t(piece)) std::printf("bad\n"); free(b); });
            for (auto& x : t) x.join();
            const double d = now() - a; std::printf("%7zu bytes, %2d threads: %6.0f MB/s, %5.0f us each\n", piece, T, double(many * piece) / d / 1e6, d * T / double(many) * 1e6);
        }
}
