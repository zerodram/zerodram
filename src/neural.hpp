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
    // Memory for both, until forget() or the end of this object. The functions return null, or what went wrong.
    virtual const char* sheet(int rows, int columns, Sheet& o) = 0;
    virtual void forget(Sheet& o) = 0;
    // y = x w. The processor must not touch the sheets meanwhile, except for w, which it may read. parts: so many products at
    // once, and each has its part of the rows of all three.
    virtual const char* product(const Sheet& x, const Sheet& w, const Sheet& y, int parts = 1) = 0;
    // No more products for a while: nothing takes memory until then. wake(): there will be some soon, most likely like the ones
    // before. It returns at once.
    virtual void rest() = 0;
    virtual void wake() = 0;

    // After an installation or an update the system may need half a minute until it has prepared everything, and others may wait
    // for the same service. product() says this instead of waiting for it. Later it may be ready.
    static constexpr const char* LATE = "the neural engine is not ready yet";
};
} // namespace zd

// Null if this computer has no neural engine, or the system would not use it.
extern "C" zd::Neural* zd_neural();
