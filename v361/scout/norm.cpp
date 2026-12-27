#include "model.hpp"
#include "zerodram.h"
#include <cstdio>
int main(int c, char** v) {
    zd_model* m = zd_open(v[1], 2, 1, int64_t(5) << 30);
    if (!m) { puts(zd_error()); return 1; }
    FILE* f = fopen("w.f32", "wb"); fwrite(m->at<float>(m->h.norm), 4, size_t(4 * m->h.dim), f); fclose(f);
    printf("dim %d layers %d vocab %d\n", int(m->h.dim), int(m->h.layers), int(m->h.vocab));
}
