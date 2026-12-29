// What the files for Windows share. It brings the names of Windows along, so nothing else includes it.
#pragma once
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <winsock2.h>
#include <ws2tcpip.h>
#include <windows.h>
#include <string>
#include <string_view>

namespace zd::windows {
std::wstring wide(std::string_view s);
std::string narrow(std::wstring_view s);
std::wstring place(const std::string& path); // as the functions of Windows want it
HANDLE handle(int file);                     // of an open file, or INVALID_HANDLE_VALUE
int bad(DWORD error = GetLastError());       // sets errno. Always -1
} // namespace zd::windows
