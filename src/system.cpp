#include "system.hpp"
#include <algorithm>
#include <atomic>
#include <mutex>
#include <unistd.h>
#ifdef __APPLE__
#include <mach/mach.h>
#include <sys/resource.h>
#include <sys/sysctl.h>
#else
#include <fstream>
#include <string>
#include <string_view>
#include <utility>
#include <vector>
#endif

namespace zd {
static std::mutex guard;
static Neighbours story;
static std::atomic<bool> told{false};

void pretend(const Neighbours* n) {
    std::lock_guard<std::mutex> g(guard);
    if (n) story = *n;
    told = n != nullptr;
}

bool pretended() { return told; }

#if defined(__linux__)
// The groups of this process that may only have so much memory: their folders and limits. Those around its own count as well.
static const std::vector<std::pair<std::string, int64_t>>& groups() {
    static const auto all = [] {
        std::vector<std::pair<std::string, int64_t>> o;
        std::ifstream own("/proc/self/cgroup");
        for (std::string line; std::getline(own, line);) {
            if (line.compare(0, 3, "0::")) continue;
            for (std::string at = line.substr(3);; at.erase(at.rfind('/'))) {
                std::ifstream f("/sys/fs/cgroup" + at + "/memory.max");
                if (int64_t most; f >> most && most > 0) o.emplace_back("/sys/fs/cgroup" + at, most); // the word "max" is not a number
                if (at.find('/') == std::string::npos) break;
            }
        }
        return o;
    }();
    return all;
}
#endif

#if !defined(_WIN32) // see windows/system.cpp
int64_t installed() {
    const long pages = sysconf(_SC_PHYS_PAGES), page = sysconf(_SC_PAGESIZE);
    int64_t all = pages > 0 && page > 0 ? int64_t(pages) * page : 0;
#if defined(__linux__)
    for (const auto& [_, most] : groups()) all = std::min(all, most);
#endif
    return all;
}

static
#endif
Neighbours truth();
Neighbours neighbours() {
    if (!told) return truth();
    std::lock_guard<std::mutex> g(guard);
    return story;
}

#ifdef __APPLE__
static task_vm_info_data_t info() {
    task_vm_info_data_t v{};
    mach_msg_type_number_t n = TASK_VM_INFO_COUNT;
    if (task_info(mach_task_self(), TASK_VM_INFO, reinterpret_cast<task_info_t>(&v), &n) != KERN_SUCCESS) {
        v.phys_footprint = uint64_t(-1);
        v.ledger_phys_footprint_peak = -1;
    }
    return v;
}

int64_t footprint() { return int64_t(info().phys_footprint); }
int64_t footprint_peak() { return info().ledger_phys_footprint_peak; }
int64_t displaced() { return int64_t(info().compressed_lifetime); }

bool exhausted() {
    int level = 0; // 1: normal, 2: programs should give memory back, 4: critical
    size_t n = sizeof level;
    return !sysctlbyname("kern.memorystatus_vm_pressure_level", &level, &n, nullptr, 0) && level > 1;
}

int64_t unused() {
    unsigned pages = 0;
    int64_t all = 0;
    size_t n = sizeof pages, k = sizeof all;
    if (sysctlbyname("vm.page_free_count", &pages, &n, nullptr, 0) || sysctlbyname("hw.memsize", &all, &k, nullptr, 0)) return 0;
    return std::max<int64_t>(0, int64_t(pages) * int64_t(vm_kernel_page_size) - all / 8);
}

// A number of the kernel, which has 4 or 8 bytes. False: this version of the system does not have it.
static bool ask(const char* name, int64_t& to) {
    uint64_t v = 0;
    size_t n = sizeof v;
    if (sysctlbyname(name, &v, &n, nullptr, 0) || (n != 4 && n != 8)) return false;
    to = int64_t(v); // little endian
    return true;
}

static Neighbours truth() {
    int64_t all, free, ahead, purgeable, files, programs, packed, inside, pages, wired, small;
    const auto bytes = [](int64_t pages) { return pages * int64_t(vm_kernel_page_size); };
    // host_statistics64() would tell all this with one call, but only a few times in a second to all programs together. Then it repeats the
    // last answer.
    if (ask("vm.page_free_count", free) && ask("vm.page_speculative_count", ahead) && ask("vm.page_purgeable_count", purgeable) &&
        ask("vm.page_pageable_external_count", files) && ask("vm.page_pageable_internal_count", programs) &&
        ask("vm.compressor_input_bytes", packed) && ask("vm.compressor.pages_compressed", inside)) {
        packed /= int64_t(vm_kernel_page_size);
        inside = packed - inside;
        // What is left is packed.
        small = ask("vm.pages", pages) && ask("vm.page_wired_count", wired) ? pages - wired - free - files - programs : 0;
        if (ask("vm.page_wired_unmanaged_count", wired)) small += wired;
        free += ahead;
    } else {
        static const mach_port_t host = mach_host_self();
        vm_statistics64_data_t v{};
        mach_msg_type_number_t n = HOST_VM_INFO64_COUNT;
        if (host_statistics64(host, HOST_VM_INFO64, reinterpret_cast<host_info64_t>(&v), &n) != KERN_SUCCESS) return {};
        free = v.free_count, purgeable = v.purgeable_count, files = v.external_page_count, programs = v.internal_page_count;
        packed = int64_t(v.compressions), inside = int64_t(v.decompressions), small = v.compressor_page_count;
    }
    if (!ask("hw.memsize", all)) return {};
    const task_vm_info_data_t own = info();
    return {bytes(free + purgeable) - std::max<int64_t>(all / 48, 384 << 20), bytes(files), bytes(inside - own.decompressions),
            bytes(packed), true, all / 16, bytes(programs) - int64_t(own.internal), bytes(free + files + programs - small - small / 4)};
}

void patient(bool yes) { setiopolicy_np(IOPOL_TYPE_DISK, IOPOL_SCOPE_THREAD, yes ? IOPOL_UTILITY : IOPOL_DEFAULT); }
#elif !defined(_WIN32)
static int64_t info(const std::string& file, std::string_view key, int64_t unit = 1024) {
    std::ifstream f(file);
    std::string k;
    int64_t v;
    while (f >> k) {
        if (k == key && f >> v) return v * unit;
        f.ignore(1000, '\n');
    }
    return -1;
}

int64_t footprint() { return info("/proc/self/status", "RssAnon:"); }
int64_t footprint_peak() { return info("/proc/self/status", "VmHWM:"); }
int64_t displaced() { return info("/proc/self/status", "VmSwap:"); }

bool exhausted() {
    const int64_t left = info("/proc/meminfo", "MemAvailable:");
    return left >= 0 && left < info("/proc/meminfo", "MemTotal:") / 50;
}

int64_t unused() { return 0; }

static Neighbours truth() {
    const int64_t all = installed(), own = std::max<int64_t>(0, info("/proc/self/status", "RssFile:"));
    int64_t left = info("/proc/meminfo", "MemAvailable:");
    if (all <= 0 || left < 0) return {};
#if defined(__linux__)
    for (const auto& [at, most] : groups()) {
        std::ifstream f(at + "/memory.current");
        int64_t now, files = 0;
        if (!(f >> now)) continue;
        for (const char* k : {"active_file", "inactive_file"}) files += std::max<int64_t>(0, info(at + "/memory.stat", k, 1));
        left = std::min(left, most - now + files);
    }
#endif
    // Pages of files count as memory that is left. But every pass needs those that this process has mapped.
    Neighbours o;
    o.room = left - own - std::clamp<int64_t>(all / 16, 384 << 20, int64_t(2) << 30);
    o.known = true;
    return o;
}

void patient(bool) {}
#endif
} // namespace zd
