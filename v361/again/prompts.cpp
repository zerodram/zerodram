// prompts MODEL LIST OUT: every line "NAME MODE QUESTION" (tabs) becomes OUT/p-NAME.i32, as the app would ask. MODE: a without thoughts, b with short ones, d with long ones
#include <cstdio>
#include <fstream>
#include <sstream>
#include <string>
#include <vector>
#define private public
#include "scheduler.hpp"
#undef private
#include "host.hpp"
#include "zerodram.h"
int main(int c, char** v) {
    zd_model* m = zd_open(v[1], 1, 1, int64_t(3) << 30); if (!m) return printf("%s\n", zd_error()), 1;
    std::ifstream f(v[2]); std::string line; int n = 0; long all = 0;
    while (std::getline(f, line)) {
        const size_t a = line.find('\t'), b = line.find('\t', a + 1); const std::string name = line.substr(0, a), mode = line.substr(a + 1, b - a - 1); std::string q = line.substr(b + 1);
        for (size_t i; (i = q.find("\\n")) != q.npos;) q.replace(i, 2, "\n");
        const auto ids = m->text.prompt({{"user", q}}, mode != "a", false, mode == "b"); std::vector<int32_t> w(ids.begin(), ids.end());
        std::ofstream(std::string(v[3]) + "/p-" + name + ".i32", std::ios::binary).write((const char*)w.data(), long(w.size() * 4)); n++; all += long(w.size());
    }
    printf("%d prompts, %ld tokens\n", n, all);
}
