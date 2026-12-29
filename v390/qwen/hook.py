"""hook.py TREE: a private copy of the engine whose table of n-grams can be replaced for some rows: zd_rows(rows, numbers, count), rows sorted. For harm.py only"""
import sys
T = sys.argv[1] + '/src/'
def change(file, pairs):
    s = open(T + file).read()
    for old, new in pairs: assert s.count(old) == 1, (file, old, s.count(old)); s = s.replace(old, new)
    open(T + file, 'w').write(s)
change('hybrid.hpp', [
    ('    // The numbers of a row, a ring of bits. After it its beginning once more.\n', '''    struct Other {
        std::vector<int64_t> row;
        std::vector<float> x;
        std::atomic<int64_t> used{0}, missing{0};
    };
    static Other& other() {
        static Other o;
        return o;
    }
    static void exchange(int64_t row, float* o) {
        Other& t = other();
        if (t.row.empty()) return;
        const auto i = std::lower_bound(t.row.begin(), t.row.end(), row);
        const bool good = i != t.row.end() && *i == row;
        if (good) std::copy_n(&t.x[size_t(i - t.row.begin()) * 128], 128, o);
        (good ? t.used : t.missing)++;
    }

    // The numbers of a row, a ring of bits. After it its beginning once more.
'''),
    ('for (int i = 0; i < many; i++) read(z.errands->at(size_t((std::max(from, 0) + r) * many + i)), second(r) + i * m.hy.size);',
     '''for (int i = 0; i < many; i++) {
                    read(z.errands->at(size_t((std::max(from, 0) + r) * many + i)), second(r) + i * m.hy.size);
                    exchange(entry[size_t((std::max(from, 0) + r) * many + i)], second(r) + i * m.hy.size);
                }'''),
    ('                    read(row, second(i / many) + i % many * m.hy.size);\n', '''                    read(row, second(i / many) + i % many * m.hy.size);
                    exchange(entry[size_t(i)], second(i / many) + i % many * m.hy.size);
''')])
change('engine.cpp', [('int zd_unfold(zd_model* m, int l, int i, int16_t* o) {\n', '''// Replaces rows of the table of n-grams. n 0: tells how many rows were found, and how many were not, since the last time.
int zd_rows(const int64_t* row, const float* x, int64_t n, int64_t* seen) {
    return guard([&] {
        auto& t = Hybrid::other();
        seen[0] = t.used.exchange(0), seen[1] = t.missing.exchange(0);
        t.row.assign(row, row + n), t.x.assign(x, x + n * 128);
    });
}

int zd_unfold(zd_model* m, int l, int i, int16_t* o) {
''')])
change('../include/zerodram.h', [('int zd_unfold(', 'int zd_rows(const int64_t* row, const float* x, int64_t n, int64_t* seen);\nint zd_unfold(')])
