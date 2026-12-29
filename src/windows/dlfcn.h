// See posix.hpp.
#pragma once
#define RTLD_NOW 0
#define RTLD_LAZY 0
#define RTLD_LOCAL 0
struct Dl_info {
    const char* dli_fname;
};
void* dlopen(const char* path, int how);
void* dlsym(void* library, const char* name);
const char* dlerror();
int dladdr(const void* of, Dl_info* to); // the path of the program or the library that has this function
