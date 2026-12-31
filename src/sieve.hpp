// The likely next words of a state, without a look at all of the token table.
//
// A file beside the model has a rough copy of the rows of this table in two parts, 192 bytes a word in each, where the rows have
// 1100 to 1500. large/sieve.py makes it. Three looks: the first part for all words, the second one for those that can still be among
// the best, and then the table itself for the few that are left. Only these get a score, so what comes out has the same scores as
// after a look at the whole table. A word that belongs there can be missing in theory. docs/selection.md says how often it happens.
#pragma once
#include "map.hpp"
#include "math.hpp"
#include <cstdint>
#include <memory>
#include <string>
#include <vector>

struct zd_model;

namespace zd {
class Pool;

// The start of the file. All numbers are little endian, and places are counted from the start of the file. At CHECKS: the CRC-32C of
// every megabyte after the first 4096 bytes.
struct SieveFile {
    static constexpr int LOOKS = 2, KINDS = 5, HEAD = 4096, CHECKS = 512, PIECE = 1 << 20;
    static constexpr int GROUP[KINDS] = {1, 2, 4, 8, 16};
    char magic[8];
    int64_t bytes;           // of the file
    int32_t dim, words;      // numbers of a state, words of the model
    int32_t lines;           // the directions that have most of the score: a byte for each and every word
    int32_t most[LOOKS];     // so many words at most go on after each look
    // The numbers of a row, divided by their usual size in a state, are in groups, and every group has a code of 4 bits: the
    // number of its nearest centre. So many groups have 1, 2, 4, 8 and 16 numbers.
    int32_t groups[LOOKS][KINDS];
    float allow[LOOKS];      // the score of a word can be so much wrong, times `miss` and the size of the state
    float margin[LOOKS];     // the words that go on may have this much less than one of them has for sure
    int32_t rule;            // 1. In files from before version 4 it is 0, and their three limits belong to another rule
    int64_t aim, back, fit;  // floats: [lines][dim], what the lines get of a state and what they take from it, and [dim], times the rest
    int64_t order[LOOKS];    // uint16 [dim]: the numbers in the order of the groups
    int64_t centre[LOOKS];   // floats, for every number in this order 16
    int64_t scale[LOOKS];    // half precision [words]: times the sum of a word
    int64_t miss[LOOKS];     // half precision [words]: how wrong it usually is
    // The first: panels of 32 words, [lines / 4][32][4] bytes and for every group 16 bytes, words 16 to 31 in the high bits.
    // The second: for every word one byte for two groups, the first of them in the low bits.
    int64_t code[LOOKS];
    uint8_t model[32];       // what the file of the model has as its digest
    uint8_t digest[32];      // SHA-256 of the first 4096 bytes, with zeros here
    int32_t ahead;           // 1: made for the states of a network that guesses several words, too, see flare.hpp
    int32_t rest;            // 0
};
static_assert(sizeof(SieveFile) == 272);

// Which words go on after a look.
struct Limits {
    float allow[SieveFile::LOOKS], margin[SieveFile::LOOKS];
    int most[SieveFile::LOOKS];
    bool sure; // the best score counts without what it can be wrong, otherwise with it
};

// A network that guesses for a model knows only some of its words, and its states belong to rows that are nearly the same but for their
// size. So this has the first part of these words side by side, and what is right for the model finds likely guesses, too.
struct Narrow {
    std::vector<uint32_t> word; // their numbers in the model
    std::vector<float16_t> scale, miss;
    Map code;
    Limits limits;
};

class Sieve {
public:
    static constexpr int MOST = 64; // words that somebody can ask for
    static constexpr int ROWS = 16; // for more states at once the look at the whole table is as quick

    // What a file made today has. Half of the time at most 50 words then need the table, on average 160 for gpt-oss-20b and 90 for Qwen4-35B-A3B.
    static constexpr Limits USUAL{{1.5f, 1}, {8, 8}, {8192, 512}, true};

    // Throws if this file does not belong to the model, or is damaged.
    Sieve(const char* path, const zd_model&, Pool&);
    ~Sieve();
    Sieve(const Sieve&) = delete;
    Sieve& operator=(const Sieve&) = delete;

    int64_t bytes() const { return h.bytes; }
    bool ahead() const { return h.ahead; } // it knows the states of zd_ahead. Another one would miss most of their words

    // small: a score of the network, against that of the model for the same state.
    std::unique_ptr<const Narrow> narrow(Pool&, std::vector<uint32_t> words, float small) const;

    // For every one of these states [rows][dim] the words that need a look at the table, at least k of them. False: ask the table for
    // everything. The result does not depend on the number of threads. only: the states and the words are those of the network.
    bool find(Pool&, const float* x, int rows, int k, std::vector<uint32_t>* words, const Narrow* only = nullptr) const;

private:
    static constexpr int ABREAST = 4, PANELS = 8; // states and panels that a thread takes in one go
    struct State;
    struct First { // what the first look goes through
        const uint8_t* code;
        const float16_t *scale, *miss;
        int panels;
    };
    template <class T> const T* at(int64_t place) const { return reinterpret_cast<const T*>(base + place); }
    int count(int look) const;
    void prepare(const float* x, State&) const;
    size_t panel() const; // bytes for 32 words
    // The highest scores that the words of a panel can have, and the best that one of them has for sure.
    template <int N> void scan(const State* const* s, const First&, const Limits&, int panel, float* out, float* sure) const;
    float second(const State&, const Limits&, uint32_t word, float score, float& sure) const;

    SieveFile h;
    Limits limits;
    const uint8_t* base = nullptr;
};
} // namespace zd
