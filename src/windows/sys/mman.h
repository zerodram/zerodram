// See ../posix.hpp. Memory that nobody has touched yet costs nothing here either. But Windows counts it, unless it was mapped with MAP_NORESERVE: then
// mprotect() has to ask for its pages before they are used.
#pragma once
#include <cstddef>
#include <cstdint>
#define PROT_READ 1
#define PROT_WRITE 2
#define MAP_SHARED 1
#define MAP_PRIVATE 2
#define MAP_FIXED 16
#define MAP_ANON 32
#define MAP_NORESERVE 64
#define MAP_FAILED (reinterpret_cast<void*>(-1))
#define MADV_NORMAL 0
#define MADV_RANDOM 1
#define MADV_WILLNEED 3
#define MADV_DONTNEED 4
#define MS_INVALIDATE 2
#define MS_SYNC 4
void* mmap(void* at, size_t n, int allowed, int kind, int file, int64_t from);
int munmap(void* p, size_t n);
int madvise(void* p, size_t n, int how);
int mprotect(void* p, size_t n, int allowed);
int msync(void* p, size_t n, int how);
inline int mlock(const void*, size_t) { return -1; }
inline int munlock(const void*, size_t) { return 0; }
