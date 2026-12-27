// names MODEL OUT: the token of every place of the table of the next words
#include "zerodram.h"
#include "model.hpp"
#include <cstdio>
#include <vector>
int main(int, char** v) {
    zd_model* m = zd_open(v[1], 8, 64, int64_t(5e9)); if (!m) return printf("%s\n", zd_error()), 1;
    const zd::Matrix& w = m->table; printf("panels %d inputs %d wide %d parts %zu grid %d; first table panels %d; vocab %lld\n", w.t.panels, w.t.k, m->where.wide, w.part.size(), int(bool(w.t.grid)), m->first.t.panels, (long long)m->h.vocab);
    std::vector<uint32_t> o; std::vector<float> scale;
    if (m->feed) m->feed->start(w.part[0].piece);
    for (const auto& a : w.part) { if (m->feed) m->table.t.base = m->feed->take(a.piece); for (int p = a.first; p < a.last; p++) { const zd::Names& n = *m->table.side<zd::Names>(p); for (int i = 0; i < 32; i++) o.push_back(n.number(i, m->where.wide)); } if (m->feed) m->feed->drop(a.piece); }
    FILE* f = fopen(v[2], "wb"); fwrite(o.data(), 4, o.size(), f); fclose(f);
}
