// The vectors of the tokens that came last. With a memory limit the table of all tokens stays on the disk, and for one of them a
// whole panel of it must be read, checked and unpacked. But two of three tokens of an answer have just been there, and a network that
// guesses the next ones asks for the same tokens as its model, right before it.
#pragma once
#include "map.hpp"
#include <cstdint>
#include <cstring>
#include <mutex>
#include <vector>

namespace zd {
class Recent {
public:
    // Room for so many tokens. 0: it remembers none.
    void shape(int64_t dim, int64_t count) {
        wide = size_t(dim) * sizeof(int16_t);
        sets = size_t(count) / WAYS;
        slot.assign(sets * WAYS, {});
        row = Map(slot.size() * wide);
    }

    size_t bytes() const { return row.n + slot.size() * sizeof(Slot); }

    // The numbers of a token and their scale. False: it is not here.
    bool get(int64_t id, int16_t* to, float& scale) {
        if (!sets) return false;
        std::lock_guard<std::mutex> g(lock);
        const size_t first = size_t(id) % sets * WAYS;
        for (size_t i = first; i < first + WAYS; i++)
            if (slot[i].id == id) {
                slot[i].turn = ++turns;
                scale = slot[i].scale;
                std::memcpy(to, row.p + i * wide, wide);
                return true;
            }
        return false;
    }

    // It takes the place of the one that has not been asked for the longest time.
    void put(int64_t id, const int16_t* from, float scale) {
        if (!sets) return;
        std::lock_guard<std::mutex> g(lock);
        const size_t first = size_t(id) % sets * WAYS;
        size_t to = first;
        for (size_t i = first; i < first + WAYS; i++) {
            if (slot[i].id == id) return;
            if (slot[i].turn < slot[to].turn) to = i;
        }
        slot[to] = {id, ++turns, scale};
        std::memcpy(row.p + to * wide, from, wide);
    }

private:
    static constexpr size_t WAYS = 8;
    struct Slot {
        int64_t id = -1;
        uint64_t turn = 0;
        float scale = 0;
    };
    std::mutex lock;
    std::vector<Slot> slot;
    Map row;
    size_t sets = 0, wide = 0;
    uint64_t turns = 0;
};
} // namespace zd
