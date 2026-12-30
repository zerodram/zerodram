// See ../system.hpp.
#include "inside.hpp"
#include "../system.hpp"
#include <algorithm>
#include <psapi.h>

namespace zd {
// Memory of our own: what the system would have to write to the disk before somebody else gets it. Pages of files are not in it.
static PROCESS_MEMORY_COUNTERS_EX own() {
    PROCESS_MEMORY_COUNTERS_EX m{};
    m.cb = sizeof m;
    GetProcessMemoryInfo(GetCurrentProcess(), reinterpret_cast<PROCESS_MEMORY_COUNTERS*>(&m), sizeof m);
    return m;
}

int64_t footprint() { return int64_t(own().PrivateUsage); }
int64_t footprint_peak() { return int64_t(own().PeakPagefileUsage); }
int64_t displaced() { return 0; } // the system does not tell it

static MEMORYSTATUSEX state() {
    MEMORYSTATUSEX m{};
    m.dwLength = sizeof m;
    GlobalMemoryStatusEx(&m);
    return m;
}

int64_t installed() { return int64_t(state().ullTotalPhys); }
bool exhausted() {
    const MEMORYSTATUSEX m = state();
    return m.ullAvailPhys < m.ullTotalPhys / 50;
}

int64_t unused() { return 0; }

Neighbours truth();
Neighbours truth() {
    const MEMORYSTATUSEX m = state();
    const int64_t all = int64_t(m.ullTotalPhys);
    Neighbours o;
    // What is free or has old pages of files, and what all programs together may still ask for.
    o.room = int64_t(std::min(m.ullAvailPhys, m.ullAvailPageFile)) - std::clamp<int64_t>(all / 12, 512 << 20, int64_t(2) << 30);
    o.known = all > 0;
    return o;
}

void patient(bool) {}
} // namespace zd
