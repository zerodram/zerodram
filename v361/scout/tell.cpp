// tell MODEL PROMPTS.i32 COUNTS TOKENS OUT: writes TOKENS words greedily after each prompt; the tokens go to OUT.k.i32, the states of all positions to STATES (env)
#include "zerodram.h"
#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <fstream>
#include <string>
#include <vector>
int main(int c, char** v) {
    zd_model* m = zd_open(v[1], 8, 1, int64_t(8590) * 1000000); if (!m) return printf("%s\n", zd_error()), 1;
    int64_t o[13]; zd_info(m, o); const int D = int(o[1]);
    std::ifstream f(v[2], std::ios::binary | std::ios::ate); std::vector<int32_t> t(size_t(f.tellg()) / 4); f.seekg(0); f.read((char*)t.data(), long(t.size() * 4));
    std::vector<int64_t> ids(t.begin(), t.end()); const int most = atoi(v[3]);
    zd_session* s = zd_session_open(m, 4000); std::vector<float> h(size_t(D), 0.f); uint32_t id; float score;
    for (int at = 0; at < int(ids.size());) { const int k = std::min(32, int(ids.size()) - at); const bool last = at + k == int(ids.size());
        std::vector<zd_lane> lane; std::vector<std::vector<float>> all; for (int i = 0; i < k; i++) all.emplace_back(size_t(D), 0.f);
        for (int i = 0; i < k; i++) { zd_lane x{}; x.session = s; x.token = ids[size_t(at + i)]; x.hidden = all[size_t(i)].data(); lane.push_back(x); }
        if (zd_run(lane.data(), k)) return printf("%s\n", zd_error()), 1; at += k; if (last) h = all.back(); }
    for (int i = 0; i < most; i++) { if (zd_select(m, h.data(), 1, 1, 1, &id, &score)) return 1; const int64_t next = id; ids.push_back(next); if (id == 248044 || id == 248046) { break; }
        if (zd_append(s, &next, 1, 0, h.data(), nullptr)) return printf("%s\n", zd_error()), 1; }
    std::vector<int32_t> w(ids.begin(), ids.end()); FILE* g = fopen(v[4], "wb"); fwrite(w.data(), 4, w.size(), g); fclose(g); printf("%s: %zu of %zu\n", v[4], w.size() - t.size(), w.size());
}
