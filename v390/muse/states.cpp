// states LIB... : opens MODEL, appends the tokens of IDS (int64) in one piece, writes the states to OUT
#include <cstdio>
#include <cstdlib>
#include <vector>
#include "zerodram.h"
int main(int argc, char** argv) {
    const char *model = argv[1], *ids = argv[2], *out = argv[3];
    std::vector<int64_t> t;
    FILE* f = fopen(ids, "rb");
    for (int64_t x; fread(&x, 8, 1, f) == 1;) t.push_back(x);
    fclose(f);
    zd_model* m = zd_open(model, 6, argc > 4 ? atoi(argv[4]) : 0, 0);
    if (!m) return printf("cannot open: %s\n", zd_error()), 1;
    int64_t info[13];
    zd_info(m, info);
    int dim = atoi(argv[5]);
    zd_session* s = zd_session_open(m, 400);
    std::vector<float> h(dim);
    f = fopen(out, "wb");
    for (int64_t x : t) {
        if (zd_append(s, &x, 1, 0, h.data(), nullptr)) return printf("%s\n", zd_error()), 1;
        fwrite(h.data(), 4, dim, f);
    }
    fclose(f);
    zd_session_close(s);
    zd_close(m);
}
