// wide FILE THREADS KILOBYTES COUNT [mapped]: random reads of whole experts from the file, past the cache: gigabytes per second
#include <atomic>
#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <fcntl.h>
#include <random>
#include <sys/mman.h>
#include <sys/stat.h>
#include <thread>
#include <unistd.h>
#include <vector>
int main(int, char** v) {
    const int fd = open(v[1], O_RDONLY), threads = atoi(v[2]), count = atoi(v[4]);
    const size_t size = size_t(atoi(v[3])) << 10;
    const bool mapped = v[5] && !strcmp(v[5], "mapped");
    struct stat s; fstat(fd, &s);
    if (!mapped) fcntl(fd, F_NOCACHE, 1);
    char* base = mapped ? (char*)mmap(nullptr, size_t(s.st_size), PROT_READ, MAP_SHARED, fd, 0) : nullptr;
    std::mt19937_64 rng(std::random_device{}());
    std::vector<size_t> at(static_cast<size_t>(count));
    for (auto& a : at) a = (rng() % (size_t(s.st_size) - size)) & ~size_t(16383);
    std::atomic<int> next{0};
    std::atomic<long> sum{0};
    const auto t = std::chrono::steady_clock::now();
    std::vector<std::thread> pool;
    for (int i = 0; i < threads; i++) pool.emplace_back([&] {
        char* b = (char*)mmap(nullptr, size, PROT_READ | PROT_WRITE, MAP_ANON | MAP_PRIVATE, -1, 0);
        for (int k; (k = next++) < count;) {
            if (mapped) {
                madvise(base + at[size_t(k)], size, MADV_WILLNEED);
                long n = 0;
                for (size_t o = 0; o < size; o += 16384) n += base[at[size_t(k)] + o];
                sum += n;
            } else if (pread(fd, b, size, off_t(at[size_t(k)])) != ssize_t(size)) perror("read");
        }
    });
    for (auto& p : pool) p.join();
    const double d = std::chrono::duration<double>(std::chrono::steady_clock::now() - t).count();
    printf("%d threads, %zu KB, %s: %.2f GB/s, %.2f ms each\n", threads, size >> 10, mapped ? "mapped" : "copied", double(size) * count / d / 1e9, d / count * 1e3 * threads);
}
