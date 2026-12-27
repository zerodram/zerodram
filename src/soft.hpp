// The small steps of the attention of a long text, see whole.hpp: from products of queries and keys to weights, with 16 bits.
// They work for 32 rows and blocks of 32 positions, s [panels][32 rows][32 positions]. A row sees the positions from[i] .. to[i]-1.
#pragma once
#include "kernels.hpp"

namespace zd {
#ifdef __aarch64__
struct Sight {
    int panels;
    int from[R], to[R];
};

// Isa::match and Isa::blend, with the same numbers, for processors and cores without a fast matrix unit.
void soft_match(const uint8_t* xp, size_t k, const int8_t* w, size_t panels, int less, int16_t* o);
void soft_blend(const uint8_t* xp, const int8_t* w, const uint16_t* panel, size_t pieces, int32_t* o);

// 1. Products, at most 2^14, times the scale of their position, 32767 for the largest one. top: the largest one that a row sees.
void soft_scores(int16_t* s, const int16_t* scale, const Sight&, int16_t* top);
// 2. Two to the power of (score - top) * by, times SOFT and the scale of the value. sum: of the powers. peak: the largest product.
constexpr float SOFT = 4096;
void soft_powers(int16_t* s, const float16_t* scale, const Sight&, const int16_t* top, const float16_t* by, float* sum, float* peak);
// 3. These times `by` as whole numbers of up to 14 bits, high*256+low. They are not simply the next ones: what is lost at a
// position comes back at others near it, so the sum of many small weights stays right.
struct Digits {
    // The low digits, [8][32 rows][4] of every panel where not all numbers are zero, and which panels these are.
    uint8_t* low;
    uint16_t* panel;
    size_t count;
    // Few weights need the other one. For every row: the groups of four positions with some, and the four digits.
    struct High {
        int32_t digits, group;
    };
    High* high; // [32 rows][8*panels]
    int highs[R];
};
void soft_digits(const int16_t* s, const float16_t* by, int panels, Digits& o);
// Adds the products of the high digits of a row and 32 dimensions of the values.
void soft_highs(const Digits::High* high, int count, const int8_t* values, float* o, float by);
#endif
} // namespace zd
