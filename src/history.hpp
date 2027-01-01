// What a conversation keeps with models whose layers need more than keys and values: past.hpp for files of kind 3,
// flow.hpp for those of kind 4. The memory consists of blocks that copies of a conversation share. It comes from the
// buffer for experts if there is a limit.
#pragma once
#include "experts.hpp"
#include "model.hpp"
#include "picture.hpp"
#include <memory>
#include <vector>

namespace zd {
class Pool;
struct Block {
    Map data;
    Store* store;

    Block(size_t bytes, Store* from) : store(from) {
        need(!store || store->lend(bytes) || (store->debtor && store->debtor() && store->lend(bytes)), NO_ROOM);
        try {
            data = Map(bytes);
        } catch (...) {
            if (store) store->give(bytes);
            throw;
        }
    }
    ~Block() {
        const size_t n = data.n;
        data = Map();
        if (store && n) store->give(n);
    }
    Block(const Block&) = delete;
    Block& operator=(const Block&) = delete;
};

using Shared = std::shared_ptr<Block>;

// Vectors of bytes with a scale for each.
struct Bytes {
    int8_t* x;
    float* scale;
    int size;

    int8_t* row(int i) const { return x + i * size; }
};

inline Bytes rows_at(uint8_t* p, int count, int size) {
    return {reinterpret_cast<int8_t*>(p), reinterpret_cast<float*>(p + count * size), size};
}

// Room for them.
inline size_t rows_size(int count, int size) { return (size_t(count) * size_t(size + 4) + 63) / 64 * 64; }

inline size_t whole_pages(size_t n) { return (n + size_t(PAGE) - 1) / size_t(PAGE) * size_t(PAGE); }

struct Spool; // a file with records, see attic.hpp

// The first tokens of a text, if their records are in files of their own.
struct Elsewhere {
    int tokens = 0;
    std::vector<std::shared_ptr<Spool>> file;
    std::vector<uint8_t> place; // where in these files
};

struct History {
    std::vector<int32_t> token; // all tokens
    Sights sights;              // and the pictures among them
    int done = 0;               // so many are in the records. The others must be computed again

    virtual ~History() = default;
    virtual size_t bytes() const = 0;             // in memory
    virtual size_t filed() const { return 0; }    // in a temporary file
    virtual void cut(int n) = 0;                  // forgets the tokens from n on
    virtual int left(int n) const = 0;            // so many need not be computed again after that
    virtual int back() const { return 0; }        // so many that follow the next one in its pass can be forgotten for free
    virtual void follow(const History& other) = 0; // becomes a copy

    // For files, see shelf.hpp. The places up to n where the text can go on, in order, the state of one of them, and the records
    // of 32 tokens, as they are in the file.
    virtual std::vector<int> places(int n) const = 0;
    virtual uint8_t* state_at(int place) = 0;
    virtual void save(int number, uint8_t* to) = 0;
    // Puts what it can of so many first tokens into files of their own, unless it is there.
    virtual Elsewhere elsewhere(int, Store*, Pool&) { return {}; }
    // Becomes a conversation of the tokens before a place. Its state is filled afterwards. Then the records come in order, first those
    // that are elsewhere: grow() makes room for those of the tokens before n, load() can be called by several threads, and thin()
    // follows. Then it has begun.
    virtual void begin(int place, const int32_t* text, Store*) = 0;
    virtual void begin(const Elsewhere&, Store*, Pool&) {}
    virtual void grow(int n, Store*) = 0;
    virtual void load(int number, const uint8_t* from) = 0;
    virtual void thin(Store*, Pool&) {}
    virtual void begun() {}
    virtual void apart() {} // what comes now belongs to another conversation: it goes into another file
};

struct HistoryShape {
    size_t bytes = 0; // of the records of 32 tokens

    virtual ~HistoryShape() = default;
    virtual std::unique_ptr<History> make() const = 0;
    virtual size_t room(int tokens) const = 0; // that a conversation of this length can need
    virtual size_t state_bytes() const = 0;
    virtual void files(const std::string&) {} // the folder where the records may get files with names
};
} // namespace zd
