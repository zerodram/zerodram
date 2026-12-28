// How long an expert of 1.16 MB takes from the disk, with different ways to ask for it. Only pages that are not in memory
#include <atomic>
#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <algorithm>
#include <fcntl.h>
#include <random>
#include <sys/mman.h>
#include <sys/stat.h>
#include <thread>
#include <unistd.h>
#include <vector>
#include <semaphore>
static double now() { return std::chrono::duration<double>(std::chrono::steady_clock::now().time_since_epoch()).count(); }
int main(int, char** v) {
    const int fd = open(v[1], O_RDONLY), raw = open(v[1], O_RDONLY); fcntl(raw, F_NOCACHE, 1); struct stat s; fstat(fd, &s); const size_t N = 71 * 16384; uint8_t* base = static_cast<uint8_t*>(mmap(nullptr, size_t(s.st_size), PROT_READ, MAP_SHARED, fd, 0));
    std::mt19937_64 r(std::random_device{}()); uint8_t* room = static_cast<uint8_t*>(mmap(nullptr, 1 << 24, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANON, -1, 0)); for (size_t i = 0; i < 1 << 24; i += 16384) room[i] = 1;
    const size_t from = size_t(4e9), pages = (size_t(s.st_size) - from - N) / 16384;
    const auto fresh = [&] { for (;;) { const size_t at = (from / 16384 + r() % pages) * 16384; bool in = false; for (size_t i = 0; i < N && !in; i += 16384) { char c = 0; mincore(base + at, 1, &c); mincore(base + at + i, 1, &c); in = c & 1; } if (!in) return at; } };
    // helpers for parallel reads
    struct Helper { std::counting_semaphore<8> go{0}, done{0}; off_t at = 0; size_t n = 0; uint8_t* to = nullptr; std::thread t; bool stop = false; }; static Helper h[8];
    for (auto& x : h) x.t = std::thread([&x, raw] { for (;;) { x.go.acquire(); if (x.stop) return; if (pread(raw, x.to, x.n, x.at) < 0) perror("pread"); x.done.release(); } });
    const char* name[] = {"advice, then mlock (now)", "touch pages only", "pread, not cached", "2 preads at once", "4 preads at once", "8 preads at once", "advice in 4 parts, then mlock"};
    std::vector<double> t[7];
    for (int k = 0; k < atoi(v[2]); k++) for (int w = 0; w < 7; w++) {
        const size_t at = fresh(); usleep(3000); const double a = now();
        if (w == 0 || w == 6) { const int parts = w ? 4 : 1; for (int i = 0; i < parts; i++) { const size_t a0 = N / 16384 * size_t(i) / size_t(parts) * 16384, a1 = N / 16384 * size_t(i + 1) / size_t(parts) * 16384; radvisory p{off_t(at + a0), int(a1 - a0)}; fcntl(fd, F_RDADVISE, &p); } mlock(base + at, N); t[w].push_back(now() - a); munlock(base + at, N); msync(base + at, N, MS_INVALIDATE); }
        else if (w == 1) { volatile uint8_t x = 0; for (size_t i = 0; i < N; i += 16384) x = x + base[at + i]; t[w].push_back(now() - a); msync(base + at, N, MS_INVALIDATE); }
        else if (w == 2) { if (pread(raw, room, N, off_t(at)) < 0) perror("pread"); t[w].push_back(now() - a); }
        else { const int parts = 1 << (w - 2); for (int i = 0; i < parts; i++) { const size_t a0 = N / 16384 * size_t(i) / size_t(parts) * 16384, a1 = N / 16384 * size_t(i + 1) / size_t(parts) * 16384; h[i].at = off_t(at + a0); h[i].n = a1 - a0; h[i].to = room + a0; h[i].go.release(); } for (int i = 0; i < parts; i++) h[i].done.acquire(); t[w].push_back(now() - a); }
    }
    for (int w = 0; w < 7; w++) { std::sort(t[w].begin(), t[w].end()); double m = 0; for (double x : t[w]) m += x; printf("%-30s median %4.0f us, mean %4.0f, 90%% %4.0f\n", name[w], t[w][t[w].size() / 2] * 1e6, m / double(t[w].size()) * 1e6, t[w][t[w].size() * 9 / 10] * 1e6); }
    for (auto& x : h) x.stop = true, x.go.release(), x.t.join();
}
