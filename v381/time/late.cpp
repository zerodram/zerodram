// Does the disk answer later after a pause? Reads of different sizes after pauses of different lengths
#include <algorithm>
#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <fcntl.h>
#include <random>
#include <sys/mman.h>
#include <sys/stat.h>
#include <unistd.h>
#include <vector>
static double now() { return std::chrono::duration<double>(std::chrono::steady_clock::now().time_since_epoch()).count(); }
int main(int, char** v) {
    const int raw = open(v[1], O_RDONLY); fcntl(raw, F_NOCACHE, 1); struct stat s; fstat(raw, &s); std::mt19937_64 r(std::random_device{}());
    uint8_t* room = static_cast<uint8_t*>(mmap(nullptr, 1 << 24, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANON, -1, 0)); for (size_t i = 0; i < 1 << 24; i += 16384) room[i] = 1;
    uint8_t* base = static_cast<uint8_t*>(mmap(nullptr, size_t(s.st_size), PROT_READ, MAP_SHARED, raw, 0));
    const auto fresh = [&](size_t N) { const size_t from = size_t(4e9), pages = (size_t(s.st_size) - from - N) / 16384; for (;;) { const size_t at = (from / 16384 + r() % pages) * 16384; bool in = false; for (size_t i = 0; i < N && !in; i += 16384) { char c = 0; mincore(base + at + i, 1, &c); in = c & 1; } if (!in) return at; } };
    for (int pause : {0, 100, 1000, 10000}) for (size_t kb : {16, 128, 512, 1136, 4096}) {
        std::vector<double> t; for (int i = 0; i < 60; i++) { const size_t at = fresh(kb * 1024); const double p = now(); while (now() - p < pause * 1e-6) if (pause > 500) usleep(200); const double a = now(); if (pread(raw, room, kb * 1024, off_t(at)) < 0) perror("pread"); t.push_back(now() - a); }
        std::sort(t.begin(), t.end()); printf("%s%5zu KB after %5d us: median %5.0f us (%.2f GB/s), 90%% %5.0f\n", kb == 16 ? "\n" : "", kb, pause, t[30] * 1e6, double(kb) * 1024 / t[30] / 1e9, t[54] * 1e6);
    }
}
