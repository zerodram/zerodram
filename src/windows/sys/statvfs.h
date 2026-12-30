// See ../posix.hpp.
#pragma once
#include <cstdint>
struct statvfs {
    uint64_t f_frsize, f_bavail;
};
int statvfs(const char* path, struct statvfs* to);
int fstatvfs(int file, struct statvfs* to);
