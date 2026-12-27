// A neural engine for tests on every computer: the interface of src/neural.hpp with plain loops. ZERODRAM_NEURAL names this library.
// It fails after NEURAL_FAILS products, or does not fail without this variable. One product comes too late: the one after NEURAL_LATE.
#include "../src/neural.hpp"
#include <cmath>
#include <cstdlib>
#include <memory>
#include <vector>

namespace {
using Half = _Float16;

class Loops : public zd::Neural {
    static int number(const char* name) { return std::getenv(name) ? std::atoi(std::getenv(name)) : -1; }
    int left = number("NEURAL_FAILS"), late = number("NEURAL_LATE");

public:
    const char* sheet(int rows, int columns, Sheet& o) override {
        const size_t wide = (size_t(columns) + 63) / 64 * 64;
        void* const p = std::aligned_alloc(16384, (size_t(rows) * wide * 2 + 16383) / 16384 * 16384);
        if (!p) return "no memory";
        for (size_t i = 0; i < size_t(rows) * wide; i++) static_cast<Half*>(p)[i] = Half(NAN); // whoever reads what nobody has written notices it
        o = {p, wide, rows, columns, p};
        return nullptr;
    }
    void forget(Sheet& o) override {
        std::free(o.own);
        o = {};
    }
    const char* product(const Sheet& x, const Sheet& w, const Sheet& y, int parts) override {
        if (!left) return "the engine of the tests fails";
        if (left > 0) left--;
        if (late >= 0 && !late--) return LATE;
        const int rows = x.rows / parts, inputs = x.columns, columns = w.columns;
        if (w.rows != parts * inputs || y.rows != x.rows || y.columns != columns || x.rows % parts) return "these sheets do not fit";
        const auto at = [](const Sheet& s, int r) { return static_cast<Half*>(s.p) + size_t(r) * s.stride; };
        std::vector<float> table(size_t(inputs) * size_t(columns)), sum(static_cast<size_t>(columns));
        for (int p = 0; p < parts; p++) {
            for (int i = 0; i < inputs; i++)
                for (int c = 0; c < columns; c++) table[size_t(i) * size_t(columns) + size_t(c)] = float(at(w, p * inputs + i)[c]);
            for (int r = 0; r < rows; r++) {
                std::fill(sum.begin(), sum.end(), 0.f);
                for (int i = 0; i < inputs; i++) {
                    const float v = float(at(x, p * rows + r)[i]), *const row = &table[size_t(i) * size_t(columns)];
                    for (int c = 0; c < columns; c++) sum[size_t(c)] += v * row[c];
                }
                for (int c = 0; c < columns; c++) at(y, p * rows + r)[c] = Half(sum[size_t(c)]);
            }
        }
        return nullptr;
    }
    void rest() override {}
    void wake() override {}
};
} // namespace

extern "C" zd::Neural* zd_neural() { return new Loops; }
