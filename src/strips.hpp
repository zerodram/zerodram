// Products with the weights of GGUF files as they lie there: a strip has all weights of one output, in blocks of 32 or 256 weights that follow each
// other. A block has whole numbers of a few bits and one or two factors for every 16 or 32 of them.
#pragma once
#include <cstddef>
#include <cstdint>

namespace zd {
// A row of k inputs: whole numbers from -127 to 127, with a unit for every 32 of them. Some blocks add the same number to 16 or 32 weights, so the sums
// of so many inputs are there, too, already times the unit.
struct Fed {
    const int8_t* x;
    const float *unit, *sum, *half; // [k/32], [k/32], [k/16]

    Fed() = default;
    Fed(const uint8_t* p, size_t k)
        : x(reinterpret_cast<const int8_t*>(p)), unit(reinterpret_cast<const float*>(p + k)), sum(unit + k / 32), half(sum + k / 32) {}
    static constexpr size_t bytes(size_t k) { return (k + k / 2 + 63) & ~size_t(63); }
};

// k: a multiple of 32. out: Fed::bytes(k), on a multiple of 4.
void feed(const float* x, size_t k, uint8_t* out);

// A kind of blocks.
struct Blocks {
    static constexpr int ROWS = 4;
    const char* name;
    int type;         // its number in GGUF files
    int count, bytes; // weights in a block, and its size
    void (*read)(const uint8_t* strip, size_t k, float* w);
    // One number for each of up to ROWS rows of inputs. It does not depend on the other rows. Null: weights that are ordinary numbers.
    void (*dot)(const uint8_t* strip, size_t k, const Fed* in, int rows, float* y);

    size_t strip(size_t k) const { return k / size_t(count) * size_t(bytes); }
};

const Blocks* blocks(uint32_t type); // null: not known here
} // namespace zd
