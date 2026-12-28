// Grids whose blocks have all their bits, for experts that are read again and again.
//
// Sections, groups and the numbers t*(2y+1) are those of grid.hpp, but bit 1 of y is free and stored like the others. So a
// block of b bits has b vectors of 16 bytes, with the codes y+2^(b-1) of its eight lanes packed as in lanes.hpp. The same
// error takes about a fifth of a bit more than in a grid, but the parities would take most of the time of a product.
//
// The codes of up to 4 bits do not have to be taken apart either: a byte with codes of 3 bits is v = a+8b+64c, so the inputs
// are multiplied with v&7, v&63 and v, and the three sums give those for a, b and c by subtraction, once for a panel. In
// such blocks, and in those of 8 bits, the highest bit of every byte is turned: that makes it a number with a sign.
#pragma once
#include "grid.hpp"

namespace zd {
struct Joint {
    static constexpr Kind kind(int i) { return i < 8 ? Kind{i + 1, 2} : i < 15 ? Kind{i - 7, 3} : Kind{0, 0}; } // the last one is free
    static constexpr int vectors(int bits) { return bits; }
    static constexpr bool turned(int bits) { return bits < 5 || bits == 8; }
};

void joint_dot(const Tree&, int panel, int rows, const Row*, int32_t* acc, int from, int to);
} // namespace zd
