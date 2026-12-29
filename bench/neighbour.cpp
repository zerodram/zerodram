// Another program beside the model: how long does it have to wait for its own memory?
//   neighbour SECONDS [BLOCKS 12] [MB 100]      0 seconds: until its input ends
// It has BLOCKS parts of MB megabytes, like the tabs of a browser. Every two seconds it reads one: mostly one of the first three, else any. If
// the system has packed it in the meantime, that takes longer. Sixty times a second it takes 2 MB of new memory and gives
// them back, like a program that draws: if no memory is free, it has to wait, too.
#include <algorithm>
#include <atomic>
#include <chrono>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <random>
#include <sys/mman.h>
#include <thread>
#include <vector>

using Clock = std::chrono::steady_clock;
static double ms(Clock::time_point from) { return std::chrono::duration<double, std::milli>(Clock::now() - from).count(); }
static double part(std::vector<double> v, double p) {
    std::sort(v.begin(), v.end());
    return v.empty() ? 0 : v[std::min(v.size() - 1, size_t(p * double(v.size())))];
}

int main(int count, char** word) {
    const double seconds = count > 1 ? atof(word[1]) : 60;
    const int blocks = count > 2 ? atoi(word[2]) : 12;
    const size_t size = size_t(count > 3 ? atoi(word[3]) : 100) << 20, page = 16384;
    std::vector<uint8_t*> block;
    std::mt19937 rng(1);
    for (int i = 0; i < blocks; i++) {
        uint8_t* p = static_cast<uint8_t*>(mmap(nullptr, size, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANON, -1, 0));
        if (p == MAP_FAILED) return 1;
        // A third of it is random, the rest repeats: the system packs that to about a third, like the memory of usual programs.
        for (size_t at = 0; at < size; at += 48)
            for (size_t k = 0; k < 48 && at + k + 8 <= size; k += 8) *reinterpret_cast<uint64_t*>(p + at + k) = k < 16 ? uint64_t(rng()) << 32 | rng() : k;
        block.push_back(p);
    }
    std::atomic<bool> stop{false}, over{false};
    if (!seconds)
        std::thread([&] {
            while (getchar() != EOF) {}
            over = true;
        }).detach();
    std::vector<double> frame, visit, again;
    std::thread drawing([&] {
        auto next = Clock::now();
        while (!stop) {
            const auto t = Clock::now();
            const size_t n = 2 << 20;
            uint8_t* p = static_cast<uint8_t*>(mmap(nullptr, n, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANON, -1, 0));
            for (size_t i = 0; i < n; i += page) p[i] = 1;
            munmap(p, n);
            frame.push_back(ms(t));
            next = std::max(next + std::chrono::microseconds(16667), Clock::now());
            std::this_thread::sleep_until(next);
        }
    });
    const auto start = Clock::now();
    volatile uint64_t sum = 0;
    while (seconds ? ms(start) < 1e3 * seconds : !over) {
        const int i = rng() % 10 < 6 ? int(rng() % 3) : int(rng() % unsigned(blocks));
        const auto t = Clock::now();
        uint64_t s = 0;
        for (size_t at = 0; at < size; at += page) s += block[size_t(i)][at];
        sum = sum + s;
        (i < 3 ? visit : again).push_back(ms(t));
        std::this_thread::sleep_for(std::chrono::seconds(2));
    }
    stop = true;
    drawing.join();
    printf("{\"seconds\":%.0f,\"blocks\":%d,\"mb\":%zu,\"frames\":%zu,\"frame_ms\":%.2f,\"frame_ms_99\":%.2f,\"frame_ms_most\":%.1f,\"late\":%d,"
           "\"often_ms\":%.1f,\"often_ms_most\":%.1f,\"rarely_ms\":%.1f,\"rarely_ms_most\":%.1f}\n",
           ms(start) / 1e3, blocks, size >> 20, frame.size(), part(frame, .5), part(frame, .99), part(frame, 1), int(std::count_if(frame.begin(), frame.end(), [](double x) { return x > 8; })),
           part(visit, .5), part(visit, 1), part(again, .5), part(again, 1));
}
