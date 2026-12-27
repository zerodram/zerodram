// many LIBRARY: throughput with several threads that give work to the neural engine at the same time.
#include "../../big/neural/src/neural.hpp"
#include <atomic>
#include <functional>
#include <string>
#include <chrono>
#include <cstdio>
#include <dlfcn.h>
#include <thread>
#include <vector>
using namespace zd;
static double now() { return std::chrono::duration<double>(std::chrono::steady_clock::now().time_since_epoch()).count(); }
int main(int, char** v) {
    Neural* n = reinterpret_cast<decltype(zd_neural)*>(dlsym(dlopen(v[1], RTLD_NOW), "zd_neural"))();
    const auto fill = [](Neural::Sheet& s, float a) {
        for (int r = 0; r < s.rows; r++)
            for (int c = 0; c < s.columns; c++) static_cast<__fp16*>(s.p)[size_t(r) * s.stride + size_t(c)] = __fp16(a * float((r * 31 + c * 17) % 101 - 50) / 50);
    };
    const auto test = [&](const char* name, double macs, auto&& make) {
        std::printf("%-26s", name);
        for (int threads : {1, 2, 3, 4}) {
            std::vector<std::function<const char*()>> job;
            for (int i = 0; i < threads; i++) job.push_back(make(i));
            for (auto& j : job) if (const char* e = j()) { std::printf("%s\n", e); return; }
            std::atomic<int> count{0};
            const double t = now(), end = t + .4;
            std::vector<std::thread> all;
            for (auto& j : job) all.emplace_back([&] { while (now() < end) j(), count++; });
            for (auto& a : all) a.join();
            const double each = (now() - t) / count;
            std::printf("  %d: %.3f ms %.2f T/s", threads, each * 1e3, macs / each / 1e12);
        }
        std::printf("\n");
    };
    const auto product = [&](int r, int k, int c) {
        return [=](int) {
            auto* s = new Neural::Sheet[3];
            n->sheet(r, k, s[0]), n->sheet(k, c, s[1]), n->sheet(r, c, s[2]);
            fill(s[0], 4), fill(s[1], .1f);
            return [=] { return n->product(s[0], s[1], s[2]); };
        };
    };
    const auto expert = [&](int r) {
        return [=](int) {
            auto* s = new Neural::Sheet[8];
            const int D = 2048, M = 512;
            n->sheet(r, D, s[0]), n->sheet(D, 2 * M, s[1]), n->sheet(r, 1, s[2]), n->sheet(1, 2 * M, s[3]), n->sheet(1, 2 * M, s[4]), n->sheet(1, M, s[5]), n->sheet(M, D, s[6]), n->sheet(r, D, s[7]);
            for (int i = 0; i < 7; i++) fill(s[i], i == 0 ? 4 : .1f);
            return [=] { return n->expert(s[0], s[1], s[2], s[3], s[4], s[5], s[6], s[7]); };
        };
    };
    const auto mac = [](double r, double k, double c) { return r * k * c; };
    test("1024 x 2048 x 4128", mac(1024, 2048, 4128), product(1024, 2048, 4128));
    test("1024 x 256 x 4096", mac(1024, 256, 4096), product(1024, 256, 4096));
    test("1024 x 2048 x 288", mac(1024, 2048, 288), product(1024, 2048, 288));
    test("256 x 2048 x 4128", mac(256, 2048, 4128), product(256, 2048, 4128));
    for (int r : {64, 128, 256, 512, 1024, 2048}) test(("expert " + std::to_string(r)).c_str(), mac(r, 2048, 1536), expert(r));
}
