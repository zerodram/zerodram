// See posix.hpp.
#pragma once
struct dirent {
    char d_name[1024];
};
struct DIR;
DIR* opendir(const char* path);
dirent* readdir(DIR* d);
int closedir(DIR* d);
