// Where the old part of long conversations goes with files of kind 4. A token reads the keys and values of the 512 groups of 4 tokens
// that suit it best, and those of a long text are too many for the memory. So the oldest ones move to a file, 1024 tokens at a time,
// with those of a layer side by side. What the tokens read from there stays in memory until others need the place, in parts of one
// page: a disk reads many small places at the same speed as a few large ones, and most of a larger part is not needed. The numbers do
// not change on the way, so neither do the results.
#pragma once
#include "cipher.hpp"
#include "history.hpp"
#include "pool.hpp"
#include <atomic>
#include <mutex>
#include <string>

namespace zd {
class Attic;

// The file. Every place is written once, and what is there is unreadable without the key, which exists only in memory unless a text in
// shelf.hpp needs the file.
struct Spool {
    int f = -1;
    int64_t end = 0;
    Cipher cipher;
    std::string path;               // none: it has no name, so it is gone with the last record in it
    std::atomic<bool> kept{false};  // a text needs it, so the name stays

    explicit Spool(const std::string& folder); // a new one, perhaps with a name in this folder
    Spool(std::string path, const Cipher&);    // it is there. Only to read
    ~Spool();
    Spool(const Spool&) = delete;
    Spool& operator=(const Spool&) = delete;
    bool named() const; // and the name is still there

private:
    void begin();
};
constexpr const char* PAST = ".past"; // how the names end

// What 32 tokens leave in all layers with an attention. Copies of a conversation share it.
struct Record {
    std::unique_ptr<Block> here; // in memory
    std::shared_ptr<Spool> file; // in a file, perhaps only there: those of the first layer are at `at`, the next ones Attic::unit further on
    int64_t at = 0;
    std::vector<uint32_t> sum;   // of these parts
    std::vector<int> slot;       // where Attic has them if they are not here, -1: nowhere
    Attic* attic = nullptr;      // then it counts this one

    Record() = default;
    ~Record();
    Record(const Record&) = delete;
    Record& operator=(const Record&) = delete;
};

class Attic {
public:
    static constexpr int SPAN = 1024;                 // tokens that go to the file together
    static constexpr size_t EACH = SPAN / R;          // their records
    static constexpr size_t MOST = size_t(512) << 20; // bytes of records that are all in memory
    const int layers, some, threads; // some: parts that a layer has of a record
    const size_t part, body, unit;   // bytes of a part, of a record in memory, and of a layer for SPAN tokens in the file
    std::string folder;              // where the files get names. "": they have none

    // bytes: of a part, whole pages. most: parts of a layer that a token reads.
    Attic(size_t bytes, int parts, int count, int most, int team)
        : layers(count), some(parts), threads(team), part(bytes), body(bytes * size_t(count * parts)), unit(bytes * size_t(parts) * EACH),
          least((size_t(most) + 2 * GROW - 1) / GROW * GROW), works(Cipher::usable()) {}

    // The memory that a conversation with so many records needs, here and for them. The longest ones are in the file but for the end,
    // and there is place for what one layer has of them: else a long text would read all of it again for every few of its tokens.
    size_t room(size_t records) const {
        const size_t all = (records + EACH) * body + desks();
        return works ? std::min(all, floor() + 4 * EACH * body + (records * size_t(some) + GROW - 1) / GROW * GROW * part) : all;
    }
    // How many bytes its records may have in memory. filed: the older ones are in the file, or go there now.
    size_t hold(const Store&, bool filed) const;
    bool open(Store&); // memory for put() and bring(). False: there is none now
    void rest();       // gives it back if no record is only in a file

    // Before a pass that needs the file: memory for what comes from there. It grows as long as that is too little. many: the pass has
    // many tokens, which read nearly all that a layer has for so many records.
    void ready(Store&, size_t many);
    size_t extra(const Store&, size_t many) const; // so many bytes more than now

    // A piece: EACH records, and what else belongs to their tokens, which stays in memory.
    struct Piece {
        const std::shared_ptr<Record>* record;
        const uint8_t* rest;
        size_t bytes; // of the rest, whole pages
    };
    struct Kept { // the rest in a file
        std::shared_ptr<Spool> file;
        int64_t at;
        uint32_t sum;
    };
    // Writes pieces to the file. Records that are in one already stay where they are. Nothing: there is no room on the disk.
    std::vector<Kept> put(const std::vector<Piece>&, std::shared_ptr<Spool>& file, Pool&);
    void move(Record&); // from now on it is only there

    // Reads bytes that lie together in a file. False: they are not what was written, or cannot be read.
    struct Load {
        const Spool* file;
        int64_t at;
        size_t bytes; // at most `unit`
        uint8_t* to;
        uint32_t sum;
        int slot = -1;
    };
    bool bring(std::vector<Load>&, Pool&);
    void whole(const Record&, uint8_t* to, std::vector<Load>&) const; // all parts of a record

    // Reads these parts, unless they are there. They stay until the next call. False: they are too many.
    struct Want {
        Record* r;
        int part; // [layers][some]
    };
    bool fetch(const std::vector<Want>&, Pool&);
    bool any() const { return away.load(std::memory_order_relaxed); } // records that are only in files
    const uint8_t* at(const Want& w) const { return place(w.r->slot[size_t(w.part)]); }
    void copy(const Record&, uint8_t* to) const; // all parts of a record that is in a file

    void leave(Record&); // nobody needs it any more
    size_t bytes() const;
    int64_t reads() const { return done.load(std::memory_order_relaxed); } // bytes from the file

private:
    static constexpr size_t GROW = 128; // parts that come at a time
    const size_t least;                 // more than one token can need
    const bool works;                   // the CPU has AES instructions

    struct Slot {
        Record* r = nullptr;
        int part = 0, before = -1, after = -1; // in the order of their last use
    };

    int64_t from(const Record& r, size_t p) const { return r.at + int64_t(p / size_t(some) * unit + p % size_t(some) * part); }
    uint8_t* place(int s) const { return slab[size_t(s) / GROW]->data.p + size_t(s) % GROW * part; }
    size_t parts() const { return size_t(layers * some); } // of a record
    size_t held() const { return slab.size() * GROW * part + (desk ? desk->data.n : 0); }
    size_t desks() const { return size_t(threads) * unit; }
    size_t floor() const { return least * part + desks(); }
    size_t slabs() const {
        std::lock_guard<std::mutex> g(lock);
        return slab.size();
    }
    void drop();                               // the last one
    std::vector<std::unique_ptr<Block>> all(); // out of here if no record needs them
    void out(int s);                           // of the order
    void first(int s);                         // the most recent one
    void clear(int s);

    mutable std::mutex lock;                  // conversations may be closed during a pass
    std::vector<std::unique_ptr<Block>> slab; // of GROW parts
    std::unique_ptr<Block> desk;              // [threads][unit]
    std::vector<Slot> slot;
    std::vector<int> empty;
    int newest = -1, oldest = -1;
    std::atomic<size_t> away{0};
    size_t lacks = 0; // parts that had to go for others in the last pass
    std::vector<Load> load;
    std::vector<std::pair<size_t, size_t>> read;
    std::atomic<int64_t> done{0};
};
} // namespace zd
