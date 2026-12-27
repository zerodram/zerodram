import sys
S = '/private/tmp/claude-501/s/054643510231/scratchpad'
sys.path.insert(0, S + '/t')
from edit import F
f = F(S + '/t/pre/grid.cpp')
f.ch('''namespace zd {
namespace {
inline uint8x16_t parity(''', '''int zd_far = 0;
namespace zd {
namespace {
inline uint8x16_t parity(''')
f.ch('''        int64_t s = 0;
        for (int i = 0; i < n; i++, p += 16 * (B - 1)) {
            const size_t g = group[i];
            uint8x16_t o[8], h[8];
''', '''        int64_t s = 0;
        const size_t far = size_t(zd_far);
        for (int i = 0; i < n; i++, p += 16 * (B - 1)) {
            const size_t g = group[i];
            if (far) __builtin_prefetch(p + far, 0, 3);
            uint8x16_t o[8], h[8];
''')
f.ch('''    if constexpr (HIGH) p += 16 * L;
    for (int i = 0; i < n; i++, p += 16 * (B - 1)) {
        const size_t g = group[i];
''', '''    if constexpr (HIGH) p += 16 * L;
    const size_t far = size_t(zd_far);
    for (int i = 0; i < n; i++, p += 16 * (B - 1)) {
        const size_t g = group[i];
        if (far) __builtin_prefetch(p + far, 0, 3);
''')
f.w()
