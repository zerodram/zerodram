// talk MODEL MEMORY_MB POWER ROUNDS [WORDS]: five answers through the scheduler, with and without the scout in turns
#include <algorithm>
#include <atomic>
#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <fstream>
#include <map>
#include <string>
#include <vector>
#define private public
#include "power.hpp"
#include "heat.hpp"
#include "experts.hpp"
#include "scheduler.hpp"
#undef private
#include "host.hpp"
#include "zerodram.h"
#include <unistd.h>
static std::vector<int64_t> load(const std::string& p) { std::ifstream f(p, std::ios::binary | std::ios::ate); std::vector<int32_t> t(size_t(f.tellg()) / 4); f.seekg(0); f.read((char*)t.data(), long(t.size() * 4)); return {t.begin(), t.end()}; }
int main(int c, char** v) {
    try {
        zd::Settings s; s.model = v[1]; s.memory = int64_t(atof(v[2]) * 1e6); s.power = zd::power_named(v[3]); s.learn = false; const int rounds = atoi(v[4]), words = c > 5 ? atoi(v[5]) : 200;
        zd::Host h(s, 1); h.work(); zd_model* m = h.model.get(); zd::Scheduler& q = *h.scheduler; const bool have = q.scout; zd_model* const scout = q.scout; const char* const only1 = getenv("SIDE");
        const double t0 = zd::now(); while (!getenv("COLD") && zd::now() - t0 < 20 && (zd::now() - t0 < 5 || m->store->away || m->store->filled < m->store->usual.size())) usleep(100000);
        printf("ready after %.1f s, scout %d\n", zd::now() - t0, have);
        struct Sum { double t = 0, j = 0; int n = 0, passes = 0; long tried = 0, right = 0, reads = 0; }; Sum all[2]; std::map<std::string, Sum> each[2]; std::map<std::string, std::string> text;
        const std::string at = std::string(getenv("S")) + "/t/mtpq/"; static const char* NAME[] = {"foto", "code", "tabella", "story", "riassunto"}; const char* only = getenv("ONLY");
        zd::Options o; o.temperature = getenv("T") ? atof(getenv("T")) : .6; o.top_p = .95; o.top_k = 40; o.limit = words; o.keep = false;
        for (int r = getenv("COLD") ? 0 : -1; r < rounds; r++) for (int i = 0; i < 5; i++) for (int k = 0; k < 2; k++) {
            if (r < 0 && i > 1) continue; if (only && !strstr(only, NAME[i])) continue;
            const int with = (k + r + i) & 1; if ((with && !have) || (only1 && atoi(only1) != with)) continue; q.scout = with ? scout : nullptr; o.seed = uint64_t(100 * r + i);
            const zd::Scheduler::Totals a = q.totals(); int64_t x[12], y[12]; auto w = q.ask(load(at + "p-" + NAME[i] + ".i32"), o, std::to_string(r * 100 + i * 10 + k)); std::string t; double from = 0, j = 0; int left = 0;
            for (zd::Answer::State e = zd::Answer::OPEN; e == zd::Answer::OPEN;) { e = w->read(t, 1000); if (!from && !t.empty()) { from = zd::now(); j = zd::Power::joules(); left = w->numbers.written; zd_stats(m, x); } if (e == zd::Answer::FAILED) return printf("%s\n", w->error.c_str()), 1; }
            const double d = zd::now() - from, u = zd::Power::joules() - j; zd_stats(m, y); const zd::Scheduler::Totals b = q.totals(); const int n = w->numbers.written - left; auto& old = text[std::string(NAME[i]) + std::to_string(r)]; if (old.empty()) old = t; else if (old != t) printf("DIFFERENT TEXT %s\n", NAME[i]);
            if (r < 0) continue; for (Sum* z : {&all[with], &each[with][NAME[i]]}) z->t += d, z->j += u, z->n += n, z->passes += w->numbers.passes, z->tried += b.drafted - a.drafted, z->right += b.drafted_right - a.drafted_right, z->reads += y[9] - x[9];
            if (getenv("ALL")) printf("%-10s %s %.1f words/s %.3f J, %d words %d passes, %ld of %ld; pass %.1f %.1f %.1f %.1f scout %.2f ms look %.1f, %.0f degrees\n", NAME[i], with ? "with" : "    ", n / d, u / n, n, w->numbers.passes, long(b.drafted_right - a.drafted_right), long(b.drafted - a.drafted), q.pace[0] * 1e3, q.pace[1] * 1e3, q.pace[2] * 1e3, q.pace[3] * 1e3, q.step * 1e3, q.glance * 1e3, zd::hottest());
            fflush(stdout);
        }
        for (int i = 0; i < 5; i++) for (int k = 0; k < 2; k++) if (const Sum& z = each[k][NAME[i]]; z.n) printf("%-10s %-4s %.1f words/s %.3f J %.2f words a pass, right %ld of %ld, %.1f read\n", NAME[i], k ? "with" : "", z.n / z.t, z.j / z.n, double(z.n) / z.passes, z.right, z.tried, double(z.reads) / z.n);
        for (int k = 0; k < 2; k++) if (const Sum& z = all[k]; z.n) printf("all %-4s %.2f words/s %.3f J %.1f W %.2f words a pass, right %ld of %ld = %.3f, %.1f read per word\n", k ? "with" : "", z.n / z.t, z.j / z.n, z.j / z.t, double(z.n) / z.passes, z.right, z.tried, double(z.right) / double(std::max(1l, z.tried)), double(z.reads) / z.n);
        printf("%.0f degrees\n", zd::hottest()); h.close();
    } catch (const std::exception& e) { return printf("%s\n", e.what()), 1; }
}
