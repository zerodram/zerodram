// The memory that is read next, asked for before it is needed. A processor looks ahead by itself, but on many servers not as far as it could.
#pragma once
#if defined(__x86_64__)
#include "unroll.hpp"
#include <cstddef>
#include <cstdint>

namespace zd {
struct Distance {
    size_t own, foreign; // so many bytes, for the blocks of our files and for those of GGUF files. 0: not at all
};
extern const Distance DISTANCE;

namespace {
template <size_t N> inline __attribute__((always_inline)) void ahead(const uint8_t* p, size_t far) { // of the next N bytes
    if (!far) return;
    UNROLL
    for (size_t i = 0; i < N; i += 64) __builtin_prefetch(p + far + i);
}
} // namespace
} // namespace zd
#endif
