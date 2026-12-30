// The part of a memory limit that conversations and long texts share: first what neither the weights nor the experts can use, then
// memory of the experts, see Store::lend().
#pragma once
#include <cstddef>
#include <cstdint>
#include <mutex>

namespace zd {
class Store;

class Purse {
public:
    void fill(int64_t unused, Store* store, int64_t limit = 0);
    // So much of the limit is only for memory that nobody else needs, see Store::ease. Before anybody has borrowed something.
    bool ease(size_t bytes);
    size_t spare() const;
    bool limited() const { return limit > 0; }
    // False: there is not so much. Nobody may call this during a pass.
    bool lend(size_t bytes);
    void give(size_t bytes);
    // What the experts can have more until the whole program, as the system counts it now, is at the limit. Less than 0: it is above.
    int64_t under() const;

private:
    mutable std::mutex lock;
    size_t left = 0, owed = 0; // owed: to the experts
    int64_t limit = 0;
    Store* experts = nullptr;
};
} // namespace zd
