// Guesses for several next words at once, for gpt-oss-20b.
//
// A file beside the model has a small network (DFlare, see docs/scout.md and large/flare.py). It gets the last word and some empty
// places after it, and fills all of them in one go. What it knows of the text comes from the model: every layer of it has keys and
// values, made from the states that a word had after some of the model's layers. A conversation keeps those of its first and of its
// last words. The weights have 4 bits. What comes out are states for the same table of words. They are only guesses, so nothing here
// has to be exact: the model checks every one.
#pragma once
#include "map.hpp"
#include "port.hpp"
#include <memory>
#include <vector>

struct zd_model;

namespace zd {
class Pool;

// The start of the file. All numbers are little endian. At CHECKS: the CRC-32C of every megabyte after the first 4096 bytes. From
// there on, every part at the next multiple of 64 bytes, with floats of 32 bits:
//   what an empty place begins with [dim]; the shares of the states in the input of every layer [layers][states]; how fast the pairs of
//   a head turn, as floats of 64 bits [32]; what the last states are multiplied with [dim]; the first words of a chat, int32 [FIRST],
//   and what a conversation keeps of them [FIRST][record].
//   For every layer: what queries and keys are multiplied with [2][64], then its products, see Product.
struct FlareFile {
    static constexpr int HEAD = 4096, CHECKS = 512, PIECE = 1 << 20, STATES = 16, PLACES = 8;
    char magic[8];           // ZDFLARE1
    int64_t bytes;           // of the file
    int32_t dim, heads, kv, hidden, layers;
    int32_t places;          // the last word and the empty ones
    int32_t states;          // the layers of the model whose results it uses
    int32_t after[STATES];   // these
    float swell;             // times the sines and cosines
    float sure[PLACES][2];   // the log odds that the guess for a place is right: the first number and the second one times those of its share
    uint8_t model[32];       // what the file of the model has as its digest
    uint8_t digest[32];      // SHA-256 of the first 4096 bytes, with zeros here
};
static_assert(sizeof(FlareFile) == 240);

class Flare {
public:
    static constexpr int FIRST = 16, LAST = 256, SLOTS = FIRST + LAST, HD = 64;

    // What it knows of a conversation. A word has the place of its position: the first ones stay, the others take turns.
    struct Past {
        Map all;                      // for every layer and head: keys [SLOTS / 8][HD][8], values [SLOTS][HD]
        int where[SLOTS];             // the position of the word that is there, -1: none
        std::vector<float16_t> tried; // records of the rows of a pass with branches, until one way is kept
        Past() { cut(0); }
        Past(const Past&);
        void cut(int n) { // forgets the positions from n on
            for (int& p : where)
                if (p >= n || n == 0) p = -1;
        }
        static int slot(int position) { return position < FIRST ? position : FIRST + (position - FIRST) % LAST; }
    };

    // Throws if this file does not belong to the model, or is damaged.
    Flare(const char* path, const zd_model&, Pool&);
    ~Flare();
    Flare(const Flare&) = delete;
    Flare& operator=(const Flare&) = delete;

    FlareFile h;

    // Is there such a network in this file?
    static bool known(const char* path);
    // The number of the layer among those that it uses, or -1.
    int state(int number) const {
        for (int i = 0; i < h.states; i++)
            if (h.after[i] == number) return i;
        return -1;
    }
    size_t record() const { return size_t(h.layers) * size_t(h.kv) * 2 * HD; } // numbers that a conversation keeps of a word

    // Their records, from the states of the words at these positions [rows][states][dim].
    void learn(Pool&, const float16_t* states, const int* position, int rows, float16_t* records) const;
    void put(Past&, int position, const float16_t* record) const;
    // For a conversation that comes from a file, so nobody has seen the states of its words. Every chat begins with the same ones.
    void greet(std::unique_ptr<Past>&, const std::vector<int32_t>& word) const;
    // The states for the `count` places after a word, `count` < places. word: what the table of the model says about it [dim]. It has the
    // position `at`, and the conversation has those before it.
    void guess(Pool&, const Past&, int at, const float* word, int count, float* out) const;

private:
    // Codes of 4 bits: panels of 16 outputs, 64 bytes for every 8 inputs. 16 bytes: in the low halves of the first 8 bytes one output,
    // of the others the next one, and two more in the high halves. output = step * codes * (fit * input) + bias.
    struct Product {
        int inputs, outputs;
        const float *fit, *step, *bias;
        const uint8_t* code;
    };
    enum { STATE, HEADS, JOIN, GATES, DOWN, PRODUCTS }; // a layer: k v of the text; q k v of the places; the heads; gate and up; down
    struct Layer {
        const float *ask, *key;
        Product p[PRODUCTS];
    };
    struct Desk;

    void multiply(const Product&, int panel, const int8_t* const* x, const float* scale, int rows, float* out, size_t stride, bool add) const;
    void turn(int position, float* o) const;
    void look(const Past&, const Layer&, int l, int j, int half, const float* bar, const float* turned, int rows, Desk&) const;

    const uint8_t* base = nullptr;
    const float *empty, *mix, *end;
    const double* speed;
    const int32_t* hello;
    const float16_t* greeting;
    std::vector<Layer> layer;
    bool matrix = false; // the processor multiplies pairs of rows
};
} // namespace zd
