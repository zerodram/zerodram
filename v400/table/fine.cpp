// fine.cpp: the table of word sequences of Qwen4 once more, with more bits. A row of 128 numbers is a ring of 64 * STEP bits;
// every two numbers are those of the book for 10 bits, which start STEP bits after those of the two before.
//   fine GGUF MODEL OUT STEP THREADS [ROWS]: learns a book, writes OUT (sheets of 4096 bytes) and OUT.book
#include <arm_neon.h>
#include <algorithm>
#include <atomic>
#include <chrono>
#include <cmath>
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
#include "port.hpp"
constexpr int UNIT = 128, PAIRS = 64, WINDOW = 10, SHEET = 4096;
constexpr float NL[16] = {-127, -104, -83, -65, -49, -35, -22, -10, 1, 13, 25, 38, 53, 69, 89, 113};
int STEP, NEW, OLD; // bits of a step, 2^STEP, 2^(WINDOW - STEP)
struct Book { float at[1 << WINDOW][2]; } book;
std::vector<float16_t> b0, b1; // [NEW][OLD]
void lay() {
    b0.resize(1 << WINDOW), b1.resize(1 << WINDOW);
    for (int c = 0; c < 1 << WINDOW; c++) b0[size_t((c & (NEW - 1)) * OLD + (c >> STEP))] = float16_t(book.at[c][0]), b1[size_t((c & (NEW - 1)) * OLD + (c >> STEP))] = float16_t(book.at[c][1]);
}
// The best way around the ring. from >= 0: it begins and ends in this state
void walk(const float* x, int laps, int from, uint8_t* back, float16_t* cost) {
    alignas(16) float16_t next[128], look[128];
    for (int s = 0; s < OLD; s++) cost[s] = from < 0 || s == from ? float16_t(0) : float16_t(1000);
    for (int i = 0; i < laps * PAIRS; i++, back += OLD) {
        const float16x8_t x0 = vdupq_n_f16(float16_t(x[i % PAIRS * 2])), x1 = vdupq_n_f16(float16_t(x[i % PAIRS * 2 + 1]));
        float least = 1e9f;
        for (int s = 0; s < OLD; s += 8) {
            float16x8_t best = vdupq_n_f16(float16_t(60000));
            uint16x8_t low = vdupq_n_u16(0);
            for (int j = 0; j < NEW; j++) {
                for (int k = 0; k < 8; k++) look[k] = cost[((s + k) << STEP | j) & (OLD - 1)];
                const float16x8_t d0 = vsubq_f16(x0, vld1q_f16(&b0[size_t(j * OLD + s)])), d1 = vsubq_f16(x1, vld1q_f16(&b1[size_t(j * OLD + s)]));
                const float16x8_t v = vaddq_f16(vfmaq_f16(vmulq_f16(d0, d0), d1, d1), OLD <= NEW ? vdupq_n_f16(cost[j & (OLD - 1)]) : vld1q_f16(look));
                const uint16x8_t less = vcltq_f16(v, best);
                best = vbslq_f16(less, v, best), low = vbslq_u16(less, vdupq_n_u16(uint16_t(j)), low);
            }
            vst1q_f16(next + s, best), vst1_u8(back + s, vmovn_u16(low));
            least = std::min(least, float(vminvq_f16(best)));
        }
        for (int s = 0; s < OLD; s += 8) vst1q_f16(cost + s, vsubq_f16(vld1q_f16(next + s), vdupq_n_f16(float16_t(least))));
    }
}
struct Room { uint8_t back[3 * PAIRS * 128]; float16_t cost[128]; int code[3 * PAIRS]; };
bool search(const float* x, int* o, Room& r) { // o [PAIRS]: numbers of the book. Is the ring closed?
    walk(x, 2, -1, r.back, r.cost);
    int s = int(std::min_element(r.cost, r.cost + OLD) - r.cost);
    for (int i = 2 * PAIRS - 1; i >= 0; i--) r.code[i] = s << STEP | r.back[i * OLD + s], s = r.code[i] & (OLD - 1);
    for (int i = 0; i < PAIRS; i++) o[(i + PAIRS / 2) % PAIRS] = r.code[i + PAIRS / 2];
    const auto closed = [&] { for (int i = 0; i < PAIRS; i++) if (o[i] >> STEP != (o[(i + 1) % PAIRS] & (OLD - 1))) return false; return true; };
    if (closed()) return true;
    const int at = o[0] & (OLD - 1); // once more, from a state to the same
    walk(x, 1, at, r.back, r.cost), s = at;
    for (int i = PAIRS - 1; i >= 0; i--) o[i] = s << STEP | r.back[i * OLD + s], s = o[i] & (OLD - 1);
    return closed();
}
struct Source {
    const uint8_t* p; int64_t rows, first[17]; float unit[16];
    int head(int64_t r) const { int h = 0; while (h < 15 && r >= first[h + 1]) h++; return h; }
    void plain(int64_t r, float* o) const {
        const uint8_t* b = p + 192 + r * 72;
        for (int k = 0; k < 4; k++, b += 18, o += 32) {
            float16_t d; std::memcpy(&d, b, 2);
            for (int j = 0; j < 16; j++) o[j * 2] = float(d) * NL[b[2 + j] & 15], o[j * 2 + 1] = float(d) * NL[b[2 + j] >> 4];
        }
    }
    void row(int64_t r, int h, float* o) const { plain(r, o); for (int i = 0; i < UNIT; i++) o[i] *= unit[h]; }
};
int main(int n, char** a) {
    if (n < 6) return 2;
    STEP = std::atoi(a[4]), NEW = 1 << STEP, OLD = 1 << (WINDOW - STEP);
    const int threads = std::atoi(a[5]);
    if (OLD % 8 || OLD > 128) return 2;
    Source g; int f = open(a[1], O_RDONLY); struct stat st; fstat(f, &st);
    g.p = static_cast<const uint8_t*>(mmap(nullptr, size_t(st.st_size), PROT_READ, MAP_SHARED, f, 0));
    int64_t prime[32]; int m = open(a[2], O_RDONLY); if (pread(m, prime, sizeof prime, 1497371968) != sizeof prime) return 3;
    for (int h = 0; h < 16; h++) g.first[h] = prime[2 * h + 1];
    g.rows = g.first[16] = prime[30] + prime[31];
    for (int h = 0; h < 16; h++) { double s = 0; float x[UNIT]; for (int r = 0; r < 4096; r++) { g.plain(g.first[h] + r, x); for (float v : x) s += double(v) * double(v); } g.unit[h] = float(1 / std::sqrt(s / 4096 / UNIT)); }
    std::printf("%lld rows, units %.4g .. %.4g\n", (long long)g.rows, 1 / g.unit[0], 1 / g.unit[15]);
    const auto run = [&](int64_t count, auto work) { std::atomic<int64_t> next{0}; std::vector<std::thread> t; for (int i = 0; i < threads; i++) t.emplace_back([&, i] { Room room; for (int64_t k; (k = next++) < count;) work(k, i, room); }); for (auto& x : t) x.join(); };
    const auto now = [] { return std::chrono::duration<double>(std::chrono::steady_clock::now().time_since_epoch()).count(); };
    const double start = now();
    const int SOME = 1 << 16, PART = 256; std::vector<float> x(size_t(SOME) * UNIT); std::mt19937_64 dice(1); std::normal_distribution<float> normal;
    for (int i = 0; i < SOME; i++) { const int64_t r = int64_t(dice() % uint64_t(g.rows)); g.row(r, g.head(r), &x[size_t(i) * UNIT]); }
    double size = 0; for (float v : x) size += double(v) * double(v);
    for (auto& c : book.at) c[0] = normal(dice), c[1] = normal(dice);
    for (int lap = 0; lap < 60; lap++) {
        lay(); std::vector<std::vector<double>> sum(size_t(threads), std::vector<double>(4 << WINDOW)); std::atomic<int> open_rings{0};
        run(SOME / PART, [&](int64_t k, int i, Room& room) {
            auto& s = sum[size_t(i)]; int o[PAIRS];
            for (int64_t r = k * PART; r < (k + 1) * PART; r++) {
                const float* y = &x[size_t(r) * UNIT]; if (!search(y, o, room)) open_rings++;
                for (int j = 0; j < PAIRS; j++) { double* t = &s[size_t(o[j]) * 4]; const double p = y[2 * j], q = y[2 * j + 1], u = p - book.at[o[j]][0], v = q - book.at[o[j]][1]; t[0] += p, t[1] += q, t[2] += 1, t[3] += u * u + v * v; }
            }
        });
        double error = 0; int lost = 0;
        for (int c = 0; c < 1 << WINDOW; c++) {
            double t[4] = {}; for (auto& s : sum) for (int j = 0; j < 4; j++) t[j] += s[size_t(c * 4 + j)];
            error += t[3];
            if (lap == 59) continue; // the error of this book
            if (t[2] < 8) { lost++; for (float& v : book.at[c]) v = .9f * v + .3f * normal(dice); }
            else book.at[c][0] = float(t[0] / t[2]), book.at[c][1] = float(t[1] / t[2]);
        }
        if (lap % 10 == 9 || !lap) std::printf("book %d: error %.5f, %d unused, %d open rings of %d, %.0f s\n", lap + 1, error / size, lost, open_rings.load(), SOME, now() - start), std::fflush(stdout);
    }
    char name[1024]; std::snprintf(name, sizeof name, "%s.book", a[3]); FILE* q = std::fopen(name, "wb"); std::fwrite(&book, sizeof book, 1, q); std::fclose(q);
    const int bytes = 8 * STEP, each = (SHEET - 4) / bytes, MANY = 256; const int64_t rows = n > 6 ? std::min<int64_t>(g.rows, std::atoll(a[6])) : g.rows, sheets = (rows + each - 1) / each;
    const int out = open(a[3], O_RDWR | O_CREAT | O_TRUNC, 0644); std::atomic<int64_t> done{0}, rings{0}; std::vector<double> err(size_t(threads) * 8), all(size_t(threads) * 8); std::atomic<bool> bad{false};
    run((sheets + MANY - 1) / MANY, [&](int64_t k, int i, Room& room) {
        std::vector<uint8_t> w(size_t(MANY) * SHEET); int o[PAIRS]; float y[UNIT]; const int64_t last = std::min<int64_t>(sheets, (k + 1) * MANY);
        for (int64_t s = k * MANY; s < last; s++) {
            uint8_t* p = &w[size_t(s - k * MANY) * SHEET];
            for (int64_t r = s * each; r < std::min<int64_t>(rows, (s + 1) * each); r++) {
                g.row(r, g.head(r), y); if (!search(y, o, room)) rings++;
                uint8_t* t = p + (r - s * each) * bytes;
                for (int j = 0; j < PAIRS; j++) { const uint32_t v = uint32_t(o[j] & (NEW - 1)); for (int b = 0; b < STEP; b++) if (v >> b & 1) t[(j * STEP + b) / 8] |= uint8_t(1 << (j * STEP + b) % 8); }
                if (r % 64 == 0) for (int j = 0; j < UNIT; j++) { const double e = y[j] - book.at[o[j / 2]][j % 2]; err[size_t(i) * 8] += e * e, all[size_t(i) * 8] += double(y[j]) * double(y[j]); }
            }
            const uint32_t sum = zd::crc32c(p, SHEET - 4); std::memcpy(p + SHEET - 4, &sum, 4);
        }
        const size_t length = size_t(last - k * MANY) * SHEET; if (pwrite(out, w.data(), length, k * MANY * SHEET) != ssize_t(length)) bad = true;
        const int64_t d = done += last - k * MANY; if (d % (int64_t(MANY) * 256) < MANY) std::printf("%.1f million rows, %.0f s\n", double(d) * each / 1e6, now() - start), std::fflush(stdout);
    });
    double e = 0, w = 0; for (size_t i = 0; i < err.size(); i++) e += err[i], w += all[i];
    std::printf("%lld rows, %lld sheets of %d rows, %.2f GB, error %.5f, %lld open rings, %.0f s%s\n", (long long)rows, (long long)sheets, each, double(sheets) * SHEET / 1e9, e / w, (long long)rings.load(), now() - start, bad ? " WRITING FAILED" : "");
    return bad || close(out);
}
