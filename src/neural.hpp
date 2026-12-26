// The neural engine of a Mac multiplies many rows with a matrix, in half precision and with little energy. The weights come with
// every call, in memory that it shares with the processor: it needs no files of its own, and one small program for every shape.
// This is a library that is loaded only for long texts, see neural.mm.
#pragma once
#include <cstddef>

namespace zd {
class Neural {
public:
    // Numbers in half precision. The rows follow each other after `stride` numbers.
    struct Sheet {
        void* p = nullptr;
        size_t stride = 0;
        int rows = 0, columns = 0;
        void* own = nullptr;
    };

    virtual ~Neural() = default;
    // Memory for both, for as long as this object lives. All functions return null, or what went wrong.
    virtual const char* sheet(int rows, int columns, Sheet& o) = 0;
    // y = x w. The processor must not touch the sheets meanwhile, except for w, which it may read.
    virtual const char* product(const Sheet& x, const Sheet& w, const Sheet& y) = 0;
    // [g, u] = x w + b, y = (silu(g) u) v + c. b and c have one row.
    virtual const char* expert(const Sheet& x, const Sheet& w, const Sheet& b, const Sheet& v, const Sheet& c, const Sheet& y) = 0;
};
} // namespace zd

// Null if this computer has no neural engine, or the system would not use it.
extern "C" zd::Neural* zd_neural();
