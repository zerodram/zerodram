#include "grip.hpp"
#include "system.hpp"
#include <algorithm>
#ifdef __APPLE__
#include <mach/mach.h>
#include <sys/mman.h>
#endif

namespace zd {
#ifdef __APPLE__
static Grip::Clock::time_point after(std::chrono::seconds t) { return Grip::Clock::now() + (pretended() ? t / 20 : t); } // tests do not wait that long

Grip::Grip(std::vector<Piece> pieces) {
    const uintptr_t page = vm_kernel_page_size;
    std::sort(pieces.begin(), pieces.end());
    uintptr_t end = 0; // two of them can begin and end in the same page
    for (const auto& [p, n] : pieces) {
        uintptr_t at = std::max(end, reinterpret_cast<uintptr_t>(p) / page * page);
        for (end = std::max(end, (reinterpret_cast<uintptr_t>(p) + n + page - 1) / page * page); at < end; at += STEP)
            part.emplace_back(reinterpret_cast<const uint8_t*>(at), std::min(STEP, size_t(end - at)));
    }
}

Grip::~Grip() {
    {
        std::lock_guard<std::mutex> g(lock);
        over = true;
    }
    wake.notify_all();
    if (guard.joinable()) guard.join();
    give(0);
}

void Grip::enter() {
    busy.fetch_add(1);
    if (all) return;
    std::lock_guard<std::mutex> g(lock);
    if (Clock::now() >= look) take();
}

void Grip::leave() {
    free = after(REST).time_since_epoch().count();
    busy.fetch_sub(1);
}

size_t Grip::held() {
    std::lock_guard<std::mutex> g(lock);
    size_t n = 0;
    for (size_t i = 0; i < count; i++) n += part[i].second;
    return n;
}

void Grip::take() {
    for (; count < part.size(); count++) {
        const Neighbours others = neighbours();
        if (others.known && others.calm >= int64_t(part[count].second) && !exhausted() && !mlock(part[count].first, part[count].second)) continue;
        look = after(std::chrono::seconds(5));
        break;
    }
    if (count && !guard.joinable()) try {
            guard = std::thread([this] { watch(); });
        } catch (const std::exception&) { // nobody could give them back in time
            give(0);
            look = after(std::chrono::seconds(60));
        }
    all = count == part.size();
    wake.notify_all();
}

void Grip::give(size_t to) {
    if (count > to) all = false;
    while (count > to) {
        count--;
        munlock(part[count].first, part[count].second);
    }
}

void Grip::watch() {
    std::unique_lock<std::mutex> g(lock);
    while (!over) {
        if (!count) {
            wake.wait(g);
            continue;
        }
        wake.wait_for(g, std::chrono::milliseconds(500));
        if (over) return;
        const Neighbours others = neighbours();
        if (!busy && Clock::now() > Clock::time_point(Clock::duration(free))) give(0);
        else if (others.known && (others.calm < 0 || exhausted())) { // the system warns all programs, or will do so soon
            give(count - std::min(count, size_t(std::max<int64_t>(-others.calm, 0)) / STEP + 4));
            look = after(std::chrono::seconds(30));
        }
    }
}
#else
Grip::Grip(std::vector<Piece>) {}
Grip::~Grip() = default;
void Grip::enter() {}
void Grip::leave() {}
size_t Grip::held() { return 0; }
#endif
} // namespace zd
