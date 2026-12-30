// Which part of the inner loop costs so much? One matrix that fits into the cache, again and again, kinds of blocks as in the real file.
#include "kernel.cpp"
#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <pthread.h>
static double now() { return std::chrono::duration<double>(std::chrono::steady_clock::now().time_since_epoch()).count(); }
int main(int, char** v) {
    pthread_set_qos_class_self_np(QOS_CLASS_USER_INTERACTIVE, 0);
    using namespace pl;
    const int K = 2048, P = 16;
    // count of the sets with 2 to 6 planes and more, for every panel
    const int kinds[][8] = {{64, 0, 0, 0, 0, 0, 0, 0}, {0, 64, 0, 0, 0, 0, 0, 0}, {0, 0, 64, 0, 0, 0, 0, 0}, {0, 0, 0, 64, 0, 0, 0, 0}, {0, 0, 0, 0, 64, 0, 0, 0}, {4, 8, 12, 20, 20, 0, 0, 0}, {5, 9, 13, 19, 18, 0, 0, 0}, {0, 0, 0, 0, 64, 16, 0, 0}, {0, 0, 0, 0, 64, 0, 16, 0}};
    for (auto& c : kinds) {
        Planes t; t.k = K; t.sets = K / 32;
        size_t bytes = 0; double work = 0;
        for (int p = 0; p < P; p++) {
            Panel a{};
            a.data = uint32_t(bytes / 128); a.set = uint32_t(t.set.size()); a.three = uint32_t(t.mask.size());
            for (int s = 0; s < t.sets; s++) t.set.push_back(uint16_t((s * 37) % t.sets)), t.mask.push_back(uint32_t(rand()));
            for (int B = 2; B <= 6; B++) a.count[B] = uint16_t(c[B - 2]), bytes += size_t(c[B - 2]) * 128 * size_t(B - 1), work += 2 * c[B - 2] * B;
            for (int H = 1; H <= 2; H++) a.more[H] = uint16_t(c[4 + H]), bytes += size_t(c[4 + H]) * 128 * size_t(H), work += 2 * c[4 + H] * H;
            for (uint16_t x : a.more) a.high += x;
            t.panel.push_back(a);
        }
        t.data = static_cast<uint8_t*>(aligned_alloc(16384, (bytes + 65536) / 16384 * 16384));
        for (size_t i = 0; i < bytes; i++) t.data[i] = uint8_t(rand());
        std::vector<uint32_t> room(size_t(P / 4 * t.sets * 32), 0x12345678);
        std::vector<int32_t> out(P * 32); int32_t* o[1] = {out.data()};
        double best = 1e9;
        for (int j = 0; j < 5; j++) { const double a = now(); for (int i = 0; i < 1000; i++) inner(t, 0, P, 1, room.data(), o); best = std::min(best, now() - a); }
        const double ns = best / 1000 * 1e9;
        printf("%2d %2d %2d %2d %2d | %2d %2d: %.0f KB, %.1f ns a set, %.2f bmopa in a ns, %.0f GB/s\n", c[0], c[1], c[2], c[3], c[4], c[5], c[6], bytes / 1e3, ns / P / t.sets, work / ns, bytes / ns);
        free(t.data);
    }
}
