// Products with the weights of GGUF files as they lie there: a strip has all weights of one output, in blocks of 32 or 256 weights that follow each
// other. A block has whole numbers of a few bits and one or two factors for every 16 or 32 of them.
#pragma once
#include "math.hpp"
#include <cstddef>
#include <cstdint>
#include <vector>

namespace zd {
// A row of k inputs: whole numbers from -16256 to 16256 with a unit for every 32 of them, each as 128*high + low. One byte would do for most inputs, but in
// many models a few are a hundred times as large as the others, and then nothing would be left of the 31 beside each. The weights are read from memory
// once for both bytes, and that is what takes the time. Some blocks add the same number to 16 or 32 weights, so the sums of so many inputs are there, too,
// already times the unit.
struct Fed {
    static constexpr int MOST = 127 * 128;
    const int8_t* x;                // [k/32][high 32, low 32]
    const float *unit, *sum, *half; // [k/32], [k/32], [k/16]
    const int32_t *total, *part;    // [k/32], [k/16]: the sums as whole numbers

    Fed() = default;
    Fed(const uint8_t* p, size_t k)
        : x(reinterpret_cast<const int8_t*>(p)), unit(reinterpret_cast<const float*>(p + 2 * k)), sum(unit + k / 32), half(sum + k / 32),
          total(reinterpret_cast<const int32_t*>(half + k / 16)), part(total + k / 32) {}
    static constexpr size_t bytes(size_t k) { return (2 * k + 7 * k / 8 + 63) & ~size_t(63); }
    // The length of the difference to the inputs from which it was made.
    float left(const float* from, size_t k) const;
};

// k: a multiple of 32. out: Fed::bytes(k), on a multiple of 4.
void feed(const float* x, size_t k, uint8_t* out);

// The matrix unit is quicker if there are many rows, but it needs whole numbers with one unit for all weights of an output, and codes with one unit for all
// inputs of a row. So that nothing gets lost each input is divided by its largest size in all rows, and its weights are multiplied with that. These are the
// sizes of k inputs.
class Sizes {
    std::vector<float> seen, less; // [threads][k], and 1/size
    size_t k = 0;

public:
    std::vector<int16_t> part;         // [k]: 32767 * size / the largest one of 32
    std::vector<float> top[2], mean[2]; // the largest one of 32 and their mean, for every 32 inputs and for every 16

    void start(size_t inputs, size_t threads);
    void look(size_t thread, const float* x, int rows, size_t stride);
    void end();
    // The codes of a row.
    Quant code(const float* x, uint8_t* out) const;
};

// One number for each of up to Blocks::ROWS rows of inputs. It does not depend on the other rows.
using Product = void (*)(const uint8_t* strip, size_t k, const Fed* in, int rows, float* y);
#if !defined(__aarch64__)
const Product* products(); // the ones for this CPU, in the order of foreign::All
#endif

// A kind of blocks.
struct Blocks {
    static constexpr int ROWS = 4;
    const char* name;
    int type;         // its number in GGUF files
    int count, bytes; // weights in a block, and its size
    void (*read)(const uint8_t* strip, size_t k, float* w);
    Product dot; // null: weights that are ordinary numbers
    // The weights times the sizes are low + 128*high times the unit that it returns. It is a small part of their usual size, so nearly all have no high
    // part, and rounding costs much less than the few bits of the file have cost. mark [k/4]: not 0 where one of four has it. In high
    // and mark nothing else may change, both begin with zeros.
    // sum: of these numbers. All rows' sums of products fit into 32 bits. Null: as above.
    float (*whole)(const uint8_t* strip, size_t k, const Sizes& size, int8_t* low, int8_t* high, uint32_t* mark, int32_t* sum);

    size_t strip(size_t k) const { return k / size_t(count) * size_t(bytes); }
};

const Blocks* blocks(uint32_t type); // null: not known here
} // namespace zd
