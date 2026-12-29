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
#include <atomic>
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

// How the keys of a head become bytes. Their numbers differ in size: some are ten times as large as the others, and with one unit for all of them, which has
// to fit the largest one, the small ones would lose the bits that decide where a head looks. That was by far the largest error of the whole calculation.
//
// So every number has a unit of its own. With K, its usual size, and Q, that of the number of the queries that it meets, the unit K would be the best if only
// the largest number of a key decided how much room there is, and (K/Q)^(1/2) if it was the sum of their squares. The truth lies between, and so does
// the mean of both: (K^3/Q)^(1/4). The sizes follow from the weights alone, as if the inputs were noise, so nothing has to be learned or stored.
//
// The two pairs of numbers that are the largest get a second digit, 15 bits in all: then they need no room that the others could use. With this the error of
// the scores is a sixth of what it was, for four bytes more in every key.
struct Scale {
    static constexpr int MORE = 4;           // second digits
    static constexpr float MARGIN = 16;      // so many times finer, for their size, are the steps of the numbers that have them
    static constexpr float LARGEST = 127 * 128;

    alignas(16) float by[WIDE], limit[WIDE], times[WIDE + 16]; // of a key, for its largest one, and of a query with its second digits
    int wide[MORE];

    // k, q: the mean squares of the numbers of a key and of the queries. Those of a pair, which turn together, are 16 apart.
    void set(const double* k, const double* q, int hd);

    // Whole numbers, with the second digits behind them. Returns their unit.
    float16_t key(const float* x, int hd, int8_t* y) const {
        F m = vdupq_n_f32(0);
        for (int i = 0; i < hd; i += 4) m = vmaxq_f32(m, vabsq_f32(vmulq_f32(vld1q_f32(x + i), vld1q_f32(limit + i))));
        const float peak = vmaxvq_f32(m);
        const float16_t unit = float16_t(peak > 1e-4f ? std::min(peak, 65504.f) : 1.f);
        const F u = vdupq_n_f32(1.f / float(unit));
        alignas(16) int32_t n[WIDE];
        for (int i = 0; i < hd; i += 4) vst1q_s32(n + i, vcvtnq_s32_f32(vmulq_f32(vmulq_f32(vld1q_f32(x + i), vld1q_f32(by + i)), u)));
        for (int i = 0; i < MORE; i++) {
            int32_t& a = n[wide[i]];
            a = std::clamp(a, -16319, 16319);
            const int32_t top = (a + 64) >> 7;
            y[hd + i] = int8_t(a - top * 128);
            a = top;
        }
        const auto f = [&](int i) { return vcombine_s16(vqmovn_s32(vld1q_s32(n + i)), vqmovn_s32(vld1q_s32(n + i + 4))); };
        for (int i = 0; i < hd; i += 16) vst1q_s8(y + i, vcombine_s8(vqmovn_s16(f(i)), vqmovn_s16(f(i + 8))));
        return unit;
    }

    // A query as it meets these numbers. y: hd + 16.
    void query(const float* x, int hd, float* y) const {
        for (int i = 0; i < hd; i += 4) vst1q_f32(y + i, vmulq_f32(vld1q_f32(x + i), vld1q_f32(times + i)));
        std::fill_n(y + hd, 16, 0.f);
        for (int i = 0; i < MORE; i++) y[hd + i] = x[wide[i]] * times[hd + i];
    }

    // The number that byte d of a key stands for, in units of the key. more: its second digits.
    float number(int d, int8_t code, const int8_t* more) const {
        for (int i = 0; i < MORE; i++)
            if (wide[i] == d) return float(code * 128 + more[i]) / by[d];
        return float(code) / by[d];
    }
};

struct Guest {
    // Changes whenever a conversation in the memory looks different, since a saved one cannot be read then.
    static constexpr uint32_t LAYOUT = 1;

    // Is this the start of such a file?
    static bool known(const uint8_t* top) { return !std::memcmp(top, "GGUF", 4); }
    // Has it the name of one?
    static bool named(const std::string& path) { return path.size() > 5 && !path.compare(path.size() - 5, 5, ".gguf"); }
    // All files of a model: a large one can have several, whose names end with -00001-of-00003.gguf and so on. path: any of them.
    static std::vector<std::string> files(const std::string& path);
    // The path without its ending.
    static std::string stem(const std::string& path);
    // The bytes of all its files, 0 if one of them is missing.
    static int64_t size(const std::string& path);
    // Does every word need all weights? Then nothing would be gained by a limit for the memory. Throws if it cannot be read.
    static bool dense(const std::string& path);

    // One row of blocks for every token.
    struct Table {
        const Blocks* kind = nullptr;
        const uint8_t* at = nullptr;
        size_t strip = 0;
        int64_t count = 0; // the vocabulary can end before ours, which is a multiple of 32

        void read(int64_t token, size_t k, float* w) const { kind->read(at + size_t(token) * strip, k, w); }
    };
    Table words, last; // of the input tokens, and of the results

    // The table of the results stays in memory only as long as somebody looks at all of it. With a rough copy of it (see sieve.hpp) that is
    // seldom, and until then the experts have this memory. See zd_model::look().
    struct Loan {
        static constexpr double LONG = 60;            // seconds
        static constexpr size_t MUCH = 64 << 20;      // for the pages of single words at most
        size_t some = 0;                              // for these pages here
        size_t bytes = 0;                             // what the experts get, or 0: the table always stays
        std::atomic<bool> taken{false};               // it is in memory
        double asked = -1e9;                          // when somebody has looked at all of it
        std::vector<uint8_t> seen;                    // its pages that single words have brought into memory
        size_t pages = 0;
    } loan;

    struct Level { // the experts of a layer
        const float *router = nullptr, *lean = nullptr; // [experts][dim], and what is added, or null
        // Of the gates, of what they multiply, and of the results: the blocks, the size of a strip, and what is added [experts][..], or null.
        const Blocks* kind[3] = {};
        size_t strip[3] = {};
        const float* bias[3] = {};
    };
    std::vector<Level> level;
    std::vector<std::array<uint32_t, 3>> part; // where these three begin in the place of an expert

    std::vector<Scale> scale; // [layers][key/value heads]
    std::deque<Strips> matrix;
    std::vector<uint8_t> section; // the vocabulary, see NamedFile
    Map small;                    // vectors, angles, and the list of the experts
    Map region;                   // the experts, one after the other
    Slices slices;                // and where they are in the files

    struct Volume {
        int fd = -1;
        int64_t bytes = 0;
        Map map;

        explicit Volume(const std::string& path); // throws if it is no such file
        Volume(Volume&& o) noexcept : fd(std::exchange(o.fd, -1)), bytes(o.bytes), map(std::move(o.map)) {}
        ~Volume();
    };
    std::vector<Volume> volume;
    std::vector<std::vector<float>> numbers; // those that had to be unpacked
    std::vector<std::vector<uint8_t>> made;  // and tables whose weights are ordinary numbers, with 8 bits

    // The scores of the experts of a layer for a row of inputs.
    void route(int layer, const float* x, int dim, int experts, float* score) const;
    // The likely words of some rows, the best one first, and the scores of all words.
    void select(Pool& pool, int dim, const float* x, int rows, int count, bool strict, uint32_t* ids, float* scores);
    // The same, but only of the words in likely[row], see Sieve::find.
    void select(Pool& pool, int dim, const float* x, int rows, int count, const std::vector<uint32_t>* likely, uint32_t* ids, float* scores);
    void scores(Pool& pool, int dim, int64_t vocab, const float* x, int rows, float* out) const;

private:
    void touch(const std::vector<uint32_t>* likely, int rows);
    float longest = 0; // the length of the longest row of the last table, or 0: nobody has looked yet
};
} // namespace zd
