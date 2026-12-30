// Memory for large tables and scratch.
#pragma once
#include <algorithm>
#include <cstddef>
#include <cstdint>
#include <new>
#include <stdexcept>
#include <sys/mman.h>
#include <unistd.h>

namespace zd {
// Anonymous pages. They take memory only when they are touched.
struct Map {
    uint8_t* p = nullptr;
    size_t n = 0;
    Map() = default;

    // later: most pages may never be used, so each one needs ready() before anybody touches it.
    explicit Map(size_t bytes, bool later = false) {
        if (!bytes) return;
        const size_t q = size_t(sysconf(_SC_PAGESIZE));
        n = (bytes + q - 1) / q * q;
        void* m = mmap(nullptr, n, PROT_READ | PROT_WRITE, how(later), -1, 0);
        if (m == MAP_FAILED) throw std::bad_alloc();
        p = static_cast<uint8_t*>(m);
    }

    Map(Map&& o) noexcept : p(o.p), n(o.n) {
        o.p = nullptr;
        o.n = 0;
    }

    Map& operator=(Map&& o) noexcept {
        std::swap(p, o.p);
        std::swap(n, o.n);
        return *this;
    }

    ~Map() {
        if (p) munmap(p, n);
    }

    // Zeros again, without memory.
    void clear() {
        if (p) renew(p, n);
    }

    // The same for a part that has been renewed before as a whole: a mapping of its own. For other parts this is not enough
    // on a Mac: their pages do not belong to the process any more, but macOS keeps them, and even moves them to the disk,
    // until all of the old mapping is gone.
    static void renew(void* at, size_t size, bool later = false) {
        if (mmap(at, size, PROT_READ | PROT_WRITE, how(later) | MAP_FIXED, -1, 0) == MAP_FAILED) throw std::bad_alloc();
    }

    // Windows counts the pages that somebody could use, and all programs together can only have as many as there is memory and room in its
    // file for them. So it wants to be asked for those that really are used. False: there are no more.
    static bool ready([[maybe_unused]] void* at, [[maybe_unused]] size_t size) {
#ifdef _WIN32
        return !size || !mprotect(at, size, PROT_READ | PROT_WRITE);
#else
        return true;
#endif
    }

    // Any pages: the system may take them when it needs memory. They need reuse() before they are written again, and may
    // contain anything until then.
    static void release(void* at, size_t size) {
#ifdef __APPLE__
        const int how = MADV_FREE_REUSABLE;
#else
        const int how = MADV_DONTNEED;
#endif
        if (size && madvise(at, size, how)) throw std::bad_alloc();
    }

    // The same if it is possible. A Mac refuses it for pages that two mappings share.
    static bool offer(void* at, size_t size) noexcept {
#ifdef __APPLE__
        return !size || !madvise(at, size, MADV_FREE_REUSABLE);
#else
        return !size || !madvise(at, size, MADV_DONTNEED);
#endif
    }

    static void reuse([[maybe_unused]] void* at, [[maybe_unused]] size_t size) {
#ifdef __APPLE__
        if (size) madvise(at, size, MADV_FREE_REUSE);
#endif
        if (!ready(at, size)) throw std::bad_alloc();
    }

private:
    static int how([[maybe_unused]] bool later) {
#ifdef _WIN32
        if (!later) return MAP_PRIVATE | MAP_ANON;
#endif
        return MAP_PRIVATE | MAP_ANON | MAP_NORESERVE;
    }
};
} // namespace zd
