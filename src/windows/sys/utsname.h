// See ../posix.hpp.
#pragma once
struct utsname {
    char release[64];
};
int uname(utsname* to);
