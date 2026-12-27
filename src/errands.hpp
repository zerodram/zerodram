// Many small pieces of the file that will be needed soon. They lie far apart, and a disk answers many such questions at the
// same time nearly as fast as one. So a few threads of their own ask for them while the pass computes something else. Whoever
// needs the pieces helps with those that are left.
//
// A piece is a row of a sheet, the smallest part of the file that has a check sum. Pieces of one sheet, and of sheets that lie
// close to each other, come with one question. In a long text most of them have such neighbours.
#pragma once
#include <algorithm>
#include <condition_variable>
#include <cstdint>
#include <functional>
#include <memory>
#include <mutex>
#include <thread>
#include <vector>
#include "power.hpp"

namespace zd {
class Errands {
public:
    static constexpr size_t SHEET = 4096;

    // A piece has `bytes` bytes, a sheet `each` of them.
    // load(first, count, to): copies sheets of the file. good(sheet): is it undamaged? Both may throw.
    Errands(size_t bytes, int each, std::function<void(int64_t, int, uint8_t*)> l, std::function<bool(const uint8_t*)> g)
        : size(bytes), rows(each), load(std::move(l)), good(std::move(g)) {}

    ~Errands() {
        {
            std::lock_guard<std::mutex> g(lock);
            stop = true;
            next = piece.size();
        }
        work.notify_all();
        for (auto& t : thread) t.join();
    }

    Errands(const Errands&) = delete;
    Errands& operator=(const Errands&) = delete;

    // These are wanted from now on, instead of the ones before.
    void want(const std::vector<int64_t>& p) {
        {
            std::unique_lock<std::mutex> g(lock);
            next = piece.size();
            done.wait(g, [&] { return !busy; });
            piece = p;
            order.resize(p.size());
            for (size_t i = 0; i < p.size(); i++) order[i] = uint64_t(p[i]) << 32 | uint64_t(i);
            std::sort(order.begin(), order.end());
            room.resize(piece.size() * size);
            next = 0;
            failed = false;
            while (thread.size() < THREADS) thread.emplace_back([this] { run(); });
        }
        work.notify_all();
    }

    // Are the first ones these?
    bool wanted(const std::vector<int64_t>& p) const {
        return p.size() <= piece.size() && std::equal(p.begin(), p.end(), piece.begin());
    }

    // Fetches some of those that nobody has taken yet. False: there are none.
    bool help() {
        std::unique_lock<std::mutex> g(lock);
        return some(g);
    }

    // Waits for the last ones. False: one could not be read.
    bool wait() {
        std::unique_lock<std::mutex> g(lock);
        done.wait(g, [&] { return !busy && next == piece.size(); });
        return !failed;
    }

    const uint8_t* at(size_t i) const { return room.data() + i * size; }

private:
    // GAP: sheets that nobody wants between two that come together. A disk needs less time for them than for a question.
    static constexpr size_t THREADS = 16;
    static constexpr int64_t MOST = 16, GAP = 3;
    struct alignas(SHEET) Sheet {
        uint8_t x[SHEET];
    };
    const size_t size;
    const int64_t rows;
    const std::function<void(int64_t, int, uint8_t*)> load;
    const std::function<bool(const uint8_t*)> good;
    std::vector<int64_t> piece;
    std::vector<uint64_t> order; // the pieces as they lie in the file, and their numbers
    std::vector<uint8_t> room;
    size_t next = 0, busy = 0; // busy: threads that fetch something
    bool failed = false, stop = false;
    std::mutex lock;
    std::condition_variable work, done;
    std::vector<std::thread> thread;

    int64_t sheet(size_t i) const { return int64_t(order[i] >> 32) / rows; }

    bool some(std::unique_lock<std::mutex>& g) {
        if (next == piece.size()) return false;
        const size_t from = next;
        next += std::clamp<size_t>((piece.size() - from) / (4 * THREADS), 1, 64);
        while (next < piece.size() && sheet(next) == sheet(next - 1)) next++;
        const size_t to = next;
        busy++;
        g.unlock();
        bool fine = true;
        try {
            for (size_t i = from; i < to && fine;) i = fetch(i, to, fine);
        } catch (...) { fine = false; }
        g.lock();
        failed |= !fine;
        if (!--busy) done.notify_all();
        return true;
    }

    // One question, for the pieces from `from` to the returned one.
    size_t fetch(size_t from, size_t to, bool& fine) {
        thread_local std::unique_ptr<Sheet[]> own;
        if (!own) own.reset(new Sheet[size_t(MOST)]);
        const int64_t first = sheet(from);
        int64_t last = first;
        size_t end = from + 1;
        for (; end < to; end++) {
            const int64_t s = sheet(end);
            if (s > last + 1 + GAP || s >= first + MOST) break;
            last = s;
        }
        load(first, int(last - first + 1), own[0].x);
        last = -1;
        for (size_t i = from; i < end; i++) {
            const int64_t row = int64_t(order[i] >> 32), s = row / rows;
            const uint8_t* const p = own[size_t(s - first)].x;
            if (s != last) fine &= good(p);
            last = s;
            std::copy_n(p + size_t(row % rows) * size, size, room.data() + size_t(uint32_t(order[i])) * size);
        }
        return end;
    }

    void run() {
        std::unique_lock<std::mutex> g(lock);
        for (;;) {
            work.wait(g, [&] { return stop || next < piece.size(); });
            if (stop) return;
            Power::follow();
            some(g);
        }
    }
};
} // namespace zd
