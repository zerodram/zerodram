// probe SECONDS: a program like others on a Mac: it has 400 MB, and ten times per second it uses 48 MB of them and 16 MB of new memory, as if somebody
// clicked. How long does that take? Prints one line per second: time, median, worst (ms)
#include <algorithm>
#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <pthread/qos.h>
#include <sys/mman.h>
#include <thread>
#include <vector>
int main(int, char** v) {
    using C = std::chrono::steady_clock;
    pthread_set_qos_class_self_np(QOS_CLASS_USER_INTERACTIVE, 0);
    const size_t all = 400u << 20, page = 16384;
    auto* p = static_cast<unsigned char*>(mmap(nullptr, all, PROT_READ | PROT_WRITE, MAP_ANON | MAP_PRIVATE, -1, 0));
    unsigned x = 1;
    for (size_t i = 0; i < all; i += 8) { x = x * 1664525 + 1013904223; *reinterpret_cast<unsigned*>(p + i) = x >> 9; }
    size_t at = 0;
    unsigned long sum = 0;
    const auto start = C::now();
    std::vector<double> t;
    for (int n = 0; n < atoi(v[1]) * 10; n++) {
        const auto a = C::now();
        for (int k = 0; k < 3072; k++, at = (at + page) % all) sum += p[at], p[at] = (unsigned char)(sum);
        const size_t fresh = 16u << 20;
        auto* q = static_cast<unsigned char*>(mmap(nullptr, fresh, PROT_READ | PROT_WRITE, MAP_ANON | MAP_PRIVATE, -1, 0));
        for (size_t i = 0; i < fresh; i += page) q[i] = 1;
        munmap(q, fresh);
        t.push_back(std::chrono::duration<double, std::milli>(C::now() - a).count());
        if (t.size() == 10) {
            std::sort(t.begin(), t.end());
            printf("%.1f %.1f %.1f\n", std::chrono::duration<double>(std::chrono::system_clock::now().time_since_epoch()).count(), t[5], t[9]);
            fflush(stdout);
            t.clear();
        }
        std::this_thread::sleep_until(start + std::chrono::milliseconds(100) * (n + 1));
    }
    return sum == 42;
}
