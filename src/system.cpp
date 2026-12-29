#include "system.hpp"
#ifdef __APPLE__
#include <algorithm>
#include <mach/mach.h>
#include <sys/resource.h>
#include <sys/sysctl.h>
#else
#include <fstream>
#include <string>
#include <string_view>
#endif

namespace zd {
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

Neighbours neighbours() {
    static const mach_port_t host = mach_host_self();
    vm_statistics64_data_t v{};
    mach_msg_type_number_t n = HOST_VM_INFO64_COUNT;
    int64_t all = 0;
    size_t k = sizeof all;
    if (host_statistics64(host, HOST_VM_INFO64, reinterpret_cast<host_info64_t>(&v), &n) != KERN_SUCCESS ||
        sysctlbyname("hw.memsize", &all, &k, nullptr, 0))
        return {};
    const auto bytes = [](int64_t pages) { return pages * int64_t(vm_kernel_page_size); };
    return {bytes(int64_t(v.free_count) + v.purgeable_count) - all / 16, bytes(v.external_page_count),
            bytes(int64_t(v.decompressions) - info().decompressions), bytes(int64_t(v.compressions)), true, all / 16};
}

void patient(bool yes) { setiopolicy_np(IOPOL_TYPE_DISK, IOPOL_SCOPE_THREAD, yes ? IOPOL_UTILITY : IOPOL_DEFAULT); }
#else
static int64_t info(const char* file, std::string_view key) {
    std::ifstream f(file);
    std::string k;
    int64_t v;
    while (f >> k) {
        if (k == key && f >> v) return v * 1024;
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
Neighbours neighbours() { return {}; }
void patient(bool) {}
#endif
} // namespace zd
