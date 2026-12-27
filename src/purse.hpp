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
    void fill(int64_t unused, Store* store);
    size_t spare() const;
    // False: there is not so much. Nobody may call this during a pass.
    bool lend(size_t bytes);
    void give(size_t bytes);

private:
    mutable std::mutex lock;
    size_t left = 0, owed = 0; // owed: to the experts
    Store* experts = nullptr;
};
} // namespace zd
