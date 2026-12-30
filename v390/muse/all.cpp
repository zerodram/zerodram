// all MODEL IDS OUT FLAGS DIM: the states of the last token when all tokens come in one piece
#include <cstdio>
#include <cstdlib>
#include <vector>
#include "zerodram.h"
int main(int, char** argv) {
    std::vector<int64_t> t;
    FILE* f = fopen(argv[2], "rb");
    for (int64_t x; fread(&x, 8, 1, f) == 1;) t.push_back(x);
    fclose(f);
    zd_model* m = zd_open(argv[1], 6, atoi(argv[4]), 0);
    if (!m) return printf("cannot open: %s\n", zd_error()), 1;
    zd_session* s = zd_session_open(m, 400);
    std::vector<float> h(size_t(atoi(argv[5])));
    if (zd_append(s, t.data(), int(t.size()), 0, h.data(), nullptr)) return printf("%s\n", zd_error()), 1;
    f = fopen(argv[3], "wb");
    fwrite(h.data(), 4, h.size(), f);
    fclose(f);
    zd_session_close(s);
    zd_close(m);
}
