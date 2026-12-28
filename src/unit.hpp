// Which threads use the matrix unit. Every group of cores has one. That of the slow ones is no faster than two of them without
// it, so only one uses it.
#pragma once
#include "power.hpp"
#include <atomic>

namespace zd {
struct Unit {
    std::atomic<bool>* taken = nullptr;
    bool use, quick = true; // quick: this is one of the fast cores

    Unit(bool there, std::atomic<bool>& slow) : use(there) {
        if (!use) return;
        quick = !Power::slow();
        if (quick) return;
        use = !slow.exchange(true, std::memory_order_acquire);
        if (use) taken = &slow;
    }
    ~Unit() {
        if (taken) taken->store(false, std::memory_order_release);
    }
    Unit(const Unit&) = delete;
    Unit& operator=(const Unit&) = delete;
};
} // namespace zd
