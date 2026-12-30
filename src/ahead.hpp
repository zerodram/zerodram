// The memory that is read next, asked for before it is needed. A processor looks ahead by itself, but on many servers not as far as it could.
#pragma once
#if defined(__x86_64__)
#include "unroll.hpp"
#include <cstddef>
#include <cstdint>

namespace zd {
extern const size_t DISTANCE; // so many bytes ahead. 0: not at all

namespace {
template <size_t N> inline __attribute__((always_inline)) void ahead(const uint8_t* p) { // of the next N bytes
    if (const size_t far = DISTANCE) {
        UNROLL
        for (size_t i = 0; i < N; i += 64) __builtin_prefetch(p + far + i);
    }
}
} // namespace
} // namespace zd
#endif
