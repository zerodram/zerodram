// Guesses for several next words at once, for gpt-oss-20b, Muse Glimmer 1.5 and MiniCPM 5.
//
// A file beside the model has a small network (DFlare, see docs/scout.md and large/flare.py, DFlash 2, see large/flash.py, or DSpark, see
// large/spark.py). It gets the last word and some empty places after it, and fills all of them in one go. What it knows of the text comes from the model: every layer of it has keys and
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
    char magic[8];           // ZDFLARE1, or ZDFLARE2 if it is a DFlash 2 or a DSpark network, see FlashFile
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

// What follows it in files of the second kind. The states of a word become one vector for all layers there. In a layer every place is
// mixed with the one before it, before and after the heads and the hidden units, and says itself how. Two tables say how well a word
// follows another one, so the words of the places are chosen one after the other from the best ones of each. At CHECKS: the CRC-32C of
// every two megabytes. The parts:
//   what an empty place begins with [dim]; for every number of a state of the model the one of the network that it is, int32 [dim]; speeds as
//   above [head / 2]; what the last states are multiplied with [dim]; the first words of a chat and what a conversation keeps of them, as
//   above; the product for the states of a word; the product that gives for the state of a place which numbers of a pair count; the first
//   table: scales [vocab], numbers of 8 bits [vocab][rank]; the second one.
//   For every layer: what queries and keys are multiplied with [2][head]; what the states are multiplied with before the heads and before
//   the hidden units [2][dim]; the usual shares of a place and of the one before it, before and after the heads [2][2][dim], and the same
//   for the hidden units; then its products as above, and those that say how much more or less these shares are: 4 for `group` numbers.
// A DSpark network mixes no places, so there a place counts with 1 and the one before it with 0, and all numbers of a pair count alike.
struct FlashFile {
    int32_t head;    // numbers of a head
    int32_t group;   // numbers of a state that are mixed in the same way
    int32_t rank;    // numbers of a word in the two tables
    int32_t vocab;   // words there
    float first;     // the vector of the last word is multiplied with this
    float raw;       // the network means the scores of the model times this, without their limit
    int32_t next;    // 1: every place guesses the word after it, that of the last word too. 0: the empty places guess what belongs there
    float eps;       // is added to the mean square of numbers before they are divided by their size
};
static_assert(sizeof(FlashFile) == 32);

class Flare {
public:
    static constexpr int FIRST = 16, LAST = 256, SLOTS = FIRST + LAST;

    // What it knows of a conversation. A word has the place of its position: the first ones stay, the others take turns.
    struct Past {
        Map all;                      // for every layer and head: keys [SLOTS / 8][head][8], values [SLOTS][head]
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
    FlashFile more; // files of the first kind: head is 64, eps is set, and the others are 0

    // Is there such a network in this file?
    static bool known(const char* path);
    // The number of the layer among those that it uses, or -1.
    int state(int number) const {
        for (int i = 0; i < h.states; i++)
            if (h.after[i] == number) return i;
        return -1;
    }
    int words() const { return h.places - 1 + more.next; }                                       // that it guesses at once
    size_t record() const { return size_t(h.layers) * size_t(h.kv) * 2 * size_t(more.head); } // numbers that a conversation keeps of a word

    // Their records, from the states of the words at these positions [rows][states][dim].
    void learn(Pool&, const float16_t* states, const int* position, int rows, float16_t* records) const;
    void put(Past&, int position, const float16_t* record) const;
    // For a conversation that comes from a file, so nobody has seen the states of its words. Every chat begins with the same ones.
    void greet(std::unique_ptr<Past>&, const std::vector<int32_t>& word) const;
    // The states for the `count` words after a word, not more than words(). word: what the table of the model says about it [dim]. It has the
    // position `at`, and the conversation has those before it.
    void guess(Pool&, const Past&, int at, const float* word, int count, float* out) const;
    // Files of the second kind: the n best words of a place with this state, and their scores with the limit `cap` (0: none), become those that
    // follow the word `last`, the best one first.
    bool chained() const { return more.rank > 0; }
    void follow(const float* state, int64_t last, int n, float cap, uint32_t* id, float* score) const;

private:
    // Codes of 4 bits: panels of 16 outputs, 64 bytes for every 8 inputs. 16 bytes: in the low halves of the first 8 bytes one output,
    // of the others the next one, and two more in the high halves. output = step * codes * (fit * input) + bias.
    struct Product {
        int inputs, outputs;
        const float *fit, *step, *bias;
        const uint8_t* code;
    };
    // A layer: k v of the text; q k v of the places; the heads; gate and up; down; how to mix at the heads, and at the hidden units.
    enum { STATE, HEADS, JOIN, GATES, DOWN, OWN, OTHER, PRODUCTS };
    struct Layer {
        const float *ask, *key, *size[2], *share[2];
        Product p[PRODUCTS];
    };
    struct Table { // of the pairs
        const float* scale;
        const int8_t* number;
    };
    struct Desk;

    void multiply(const Product&, int panel, const int8_t* const* x, const float* scale, int rows, float* out, size_t stride, bool add) const;
    void turn(int position, float* o) const;
    template <int K> void look(const Past&, const Layer&, int l, int j, int half, const float* bar, const float* turned, int rows, Desk&) const;
    void blend(const float* from, const float* share, const float* own, int rows, float* to, bool add) const;

    const uint8_t* base = nullptr;
    const float *empty, *mix = nullptr, *end;
    const int32_t* spot = nullptr;
    Product whole{}, gate{};
    Table before{}, after{};
    const double* speed;
    const int32_t* hello;
    const float16_t* greeting;
    std::vector<Layer> layer;
    bool matrix = false; // the processor multiplies pairs of rows
};
} // namespace zd
