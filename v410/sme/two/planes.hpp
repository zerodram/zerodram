// Weights as planes of bits, for the matrix unit. A set has 8 blocks (4 inputs x 32 columns); its planes have a word of 32 bits for every
// column, the even places of the circle first. SHARE panels take their inputs in the same order, so that these are gathered once.
#pragma once
#include <cstddef>
#include <cstdint>
#include <vector>
namespace pl {
constexpr int SHARE = 4, LOW = 6, MOST = 13;
struct Panel {
    uint32_t data;        // place of the planes, in units of 128 bytes: 0 to 5 of all sets, then the others
    uint32_t set;         // place of the numbers of its sets, by their planes
    uint32_t three, some; // places of the masks, in the same order: which blocks count three times, which are there. some = 0: all
    uint16_t count[LOW + 1], more[MOST - LOW + 1]; // sets with so many of the planes 0 to 5, and with so many of the others
    uint32_t high;        // all sets with others
    int32_t fix[32], more_fix[32]; // in the order of the planes: what the planes 0 to 5 need, and the others
};
struct Planes {
    int k = 0, sets = 0;
    bool whole = false; // all planes are there. Else the second one follows from the first
    std::vector<Panel> panel;
    std::vector<uint16_t> list; // [bundle][sets][8]: group, or k/4 for nothing
    std::vector<uint32_t> mask;
    std::vector<uint16_t> set;
    uint8_t* data = nullptr;
    size_t bytes = 0;
};
constexpr int SLOT[8] = {0, 1, 4, 5, 2, 3, 6, 7}; // of the block in a word, in units of 4 bits
void table(const int8_t* x, const int8_t* rest, int k, uint64_t* out); // [2][k/4+1]
void gather(const Planes&, int bundle, const uint64_t* x, uint32_t* in); // [sets][2][16]
// The products with the panels from..to of n rows. x: their tables. room: [n][bundles][sets][2][16]. out: [n][to-from][32]
void dot(const Planes&, int from, int to, int n, const uint64_t* const* x, uint32_t* room, int32_t* const* out);
void inner(const Planes&, int from, int to, int n, const uint32_t* room, int32_t* const* out);
} // namespace pl
