// The eye of a model: it turns a picture into the vectors that take the places of tokens, see picture.hpp.
//
// The picture is cut into squares of 16 x 16 pixels. All of them look at each other in every layer, and in the end four neighbours
// become one vector. The weights are in a file of their own that is read while the eye works: only a few pieces of it are in memory
// at the same time, and nothing after the last one.
#pragma once
#include "feed.hpp"
#include "grid.hpp"
#include "history.hpp"
#include <string>

namespace zd {
// The start of the file. All numbers are little endian, and places are counted from the start of the file.
struct EyeFile {
    static constexpr int PARTS = 96;
    char magic[8];
    int64_t bytes;                      // of the file
    int32_t dim, heads, layers, hidden; // of a layer
    int32_t out;                        // numbers of a vector
    int32_t patch, side, table;         // pixels of a square. A vector is for [side][side] of them. [table][table] places are learned
    int32_t least, most;                // vectors of a picture
    int32_t token[3];                   // of the model: before a picture, for each of its vectors, and after it
    float eps, base;                    // of the normalisations and of the angles
    float mean[3], range[3];            // a colour from 0 to 1 becomes (it - mean) / range
    uint8_t model[32];                  // what the file of the model has as its digest
    uint8_t digest[32];                 // of this header, with zeros here
    // A matrix [k][n]: whole numbers as in grid.hpp, times in[k], times out[n]. bias [n] is added to the results. These are floats.
    // Columns of the same size lie side by side, since then they need fewer bits. to [n], uint16: where a result belongs.
    struct Matrix {
        int32_t k, n;
        int64_t in, out, bias, to;
        int64_t grid; // [n / 32]: places of the panels after `from` of the part, in units of 16 bytes
    };
    // Is read in one go. First the one before the layers, then two for every layer, attention and the rest, and the one after them.
    struct Part {
        int64_t from, to;
        int64_t scale, shift; // floats: normalised numbers times this plus that. In the first part shift is the table of places
        Matrix m[2];          // the first part has only one. The columns of an attention: queries, keys and values of the first heads
                              // that fill whole panels, then of the next ones. `to` counts within these
        uint32_t check, none; // CRC-32C
    } part[PARTS];
};

class Eye {
public:
    static constexpr int PAGES = 16384; // bytes for the header

    // Throws if this is not the eye of the model.
    Eye(const char* path, const zd_model&);

    EyeFile h;

    // Rows and columns of the vectors for a picture with this size in pixels, `most` of them.
    std::array<int, 2> size(int height, int width, int most) const;

    // The same for this picture: only as many as its details need. And whether some of them are lost all the same.
    // rgb: [height][width][3]
    std::array<int, 3> size(zd_model&, const uint8_t* rgb, int height, int width, int most) const;

    // The vectors of a picture with this size. Passes of others go in between.
    std::shared_ptr<const Picture> see(zd_model&, const uint8_t* rgb, int height, int width, std::array<int, 2> size, const int32_t* cancel) const;

private:
    std::string path;
    mutable std::atomic<bool> known[EyeFile::PARTS] = {}; // parts whose check sums were right
};

// Changes the size of a picture as the model has learned it: with cubic curves, that become wider when it gets smaller.
std::vector<uint8_t> fit(const uint8_t* pixel, int height, int width, int to_height, int to_width, Pool&);
} // namespace zd
