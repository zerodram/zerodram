// Files of other programs, opened as they are: GGUF, which llama.cpp and many others use.
//
// Nothing is converted, and nothing is written. The weights stay where they are, in the blocks that they have there, see strips.hpp. What the engine
// expects besides of them, the vectors, the angles and the vocabulary, is made from the description at the start of the file when it is opened. After
// that a model is one of kind 2 like any other: its experts are read when a token needs them, and the same rules say how much memory they may have.
//
// An expert is three tables in different places of such a file. They are mapped one after the other, so for the store of the experts it is one piece
// again, which begins and ends with whole pages. Our own files are smaller for the same quality and faster, see docs/gguf.md.
//
// Such a file can come from anywhere. Nothing in it is believed before it has been checked, and what is wrong inside of the blocks can only spoil an
// answer.
#pragma once
#include "model.hpp"
#include "strips.hpp"
#include <array>
#include <deque>
#include <memory>
#include <string>
#include <vector>

namespace zd {
// Results of `count` strips that follow each other for some rows of inputs. bias: one for every strip, or null.
inline void strips(const Blocks& b, const uint8_t* at, size_t strip, int k, int count, const Fed* in, int rows, const float* bias, float* out,
                   size_t stride) {
    float y[Blocks::ROWS];
    for (int r = 0; r < rows; r += Blocks::ROWS) {
        const int some = std::min(Blocks::ROWS, rows - r);
        for (int j = 0; j < count; j++) {
            b.dot(at + size_t(j) * strip, size_t(k), in + r, some, y);
            for (int i = 0; i < some; i++) out[size_t(r + i) * stride + size_t(j)] = bias ? y[i] + bias[j] : y[i];
        }
    }
}

// Products of passes with many rows, see Sizes.
struct Crowd {
    // The weights of 32 outputs as Arena::unfold() leaves them, and their units. kind: of the first 16 and of the others. strip: of every output.
    static void unfold(const Blocks* const* kind, const uint8_t* const* strip, size_t k, const Sizes&, const Isa&, Arena&);
    // The results: sums of these numbers times codes, with a scale and a zero point for every row. bias: of every output, or null.
    static void results(const Arena&, int rows, const int32_t* shift, const float* scale, const float* bias, float* out, size_t stride, bool add);
};

// A matrix whose outputs come from one table or several.
struct Strips {
    int k = 0;                       // inputs
    std::vector<const Blocks*> kind; // of every 16 outputs
    std::vector<const uint8_t*> row; // of every output
    std::vector<float> bias;         // of every output

    // The outputs 32*p .. 32*p+31 for rows of inputs that feed() has made, one after the other.
    void times(int p, const uint8_t* fed, int rows, float* out, size_t stride, bool add) const;
    void unfold(int p, const Sizes& size, const Isa& isa, Arena& a) const {
        Crowd::unfold(kind.data() + 2 * p, row.data() + size_t(p) * size_t(R), size_t(k), size, isa, a);
    }
};

struct Guest {
    // Is this the start of such a file?
    static bool known(const uint8_t* top) { return !std::memcmp(top, "GGUF", 4); }

    // One row of blocks for every token.
    struct Table {
        const Blocks* kind = nullptr;
        const uint8_t* at = nullptr;
        size_t strip = 0;
        int64_t count = 0; // the vocabulary can end before ours, which is a multiple of 32

        void read(int64_t token, size_t k, float* w) const { kind->read(at + size_t(token) * strip, k, w); }
    };
    Table words, last; // of the input tokens, and of the results

    struct Level { // the experts of a layer
        const float *router = nullptr, *lean = nullptr; // [experts][dim], and what is added, or null
        // Of the gates, of what they multiply, and of the results: the blocks, the size of a strip, and what is added [experts][..], or null.
        const Blocks* kind[3] = {};
        size_t strip[3] = {};
        const float* bias[3] = {};
    };
    std::vector<Level> level;
    std::vector<std::array<uint32_t, 3>> part; // where these three begin in the place of an expert

    std::deque<Strips> matrix;
    std::vector<uint8_t> section; // the vocabulary, see NamedFile
    Map small;                    // vectors, angles, and the list of the experts
    Map region;                   // the experts, one after the other
    Slices slices;                // and where they are in the files

    struct Volume {
        int fd = -1;
        int64_t bytes = 0;
        Map map;

        Volume() = default;
        Volume(Volume&& o) noexcept : fd(std::exchange(o.fd, -1)), bytes(o.bytes), map(std::move(o.map)) {}
        ~Volume();
    };
    std::vector<Volume> volume;
    std::vector<std::vector<float>> numbers; // those that had to be unpacked
    std::vector<std::vector<uint8_t>> made;  // and tables whose weights are ordinary numbers, with 8 bits

    // The scores of the experts of a layer for a row of inputs.
    void route(int layer, const float* x, int dim, int experts, float* score) const;
    // The likely words of some rows, the best one first, and the scores of all words.
    void select(Pool& pool, int dim, const float* x, int rows, int count, bool strict, uint32_t* ids, float* scores) const;
    void scores(Pool& pool, int dim, int64_t vocab, const float* x, int rows, float* out) const;
};
} // namespace zd
