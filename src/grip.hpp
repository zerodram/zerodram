#pragma once
#include <atomic>
#include <chrono>
#include <condition_variable>
#include <cstddef>
#include <cstdint>
#include <mutex>
#include <thread>
#include <utility>
#include <vector>

namespace zd {
// A model without experts needs all of its weights for every token, always in the same order. If the memory is short of only some of them, the system
// takes the oldest pages of the file first. These are the ones that come next, so every token waits for nearly the whole file. Therefore the pages stay
// where they are while somebody waits for an answer: as many as the other programs can spare. Only the rest comes from the disk for every token.
// A program may hold so many only on a Mac. Elsewhere this does nothing.
class Grip {
public:
    using Clock = std::chrono::steady_clock;
    using Piece = std::pair<const uint8_t*, size_t>;
    static constexpr size_t STEP = size_t(64) << 20;
    static constexpr std::chrono::seconds REST{20}; // after the last pass, then all of it is free for others

    explicit Grip(std::vector<Piece> pieces);
    ~Grip();
    Grip(const Grip&) = delete;
    Grip& operator=(const Grip&) = delete;

    void enter(); // a pass begins, and waits for the pages
    void leave();
    size_t held(); // bytes

private:
    std::vector<Piece> part; // whole pages, at most STEP bytes each
    size_t count = 0;        // the first ones are held
    std::atomic<bool> all{false};
    std::atomic<int> busy{0};
    std::atomic<Clock::rep> free{0}; // from then on nobody needs them any more
    Clock::time_point look{}; // not before
    std::mutex lock;
    std::condition_variable wake;
    std::thread guard;
    bool over = false;

    void take();
    void give(size_t to);
    void watch();
};
} // namespace zd
