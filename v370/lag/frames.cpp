// frames SECONDS: a program that draws 60 pictures per second as a page does: three threads one after the other, 2 + 3 + 2 ms of work on a fast core. How late is a picture ready?
// Prints one line per second: time, median and worst time (ms) from the tick to the picture, how many needed more than 16.7 and more than 33 ms
#include <algorithm>
#include <atomic>
#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <dispatch/dispatch.h>
#include <mach/mach_time.h>
#include <pthread/qos.h>
#include <thread>
#include <vector>
using C = std::chrono::steady_clock;
static double now() { return std::chrono::duration<double, std::milli>(C::now().time_since_epoch()).count(); }
static volatile double sink;
static void work(double units) { double x = 1.1; for (long i = 0; i < long(units); i++) x = x * 1.0000001 + 1e-9; sink = x; }
int main(int, char** v) {
    pthread_set_qos_class_self_np(QOS_CLASS_USER_INTERACTIVE, 0);
    double per = 1e30;
    for (int i = 0; i < 30; i++) { const double a = now(); work(1e6); per = std::min(per, now() - a); }
    const double ms = 1e6 / per;
    dispatch_semaphore_t s[3]; for (auto& x : s) x = dispatch_semaphore_create(0);
    std::atomic<bool> stop{false}; double begun = 0;
    std::vector<std::thread> t;
    for (int i = 1; i < 3; i++) t.emplace_back([&, i] { pthread_set_qos_class_self_np(QOS_CLASS_USER_INTERACTIVE, 0); for (;;) { dispatch_semaphore_wait(s[i - 1], DISPATCH_TIME_FOREVER); if (stop) { dispatch_semaphore_signal(s[i]); return; } work((i == 1 ? 3 : 2) * ms); dispatch_semaphore_signal(s[i]); } });
    mach_timebase_info_data_t b; mach_timebase_info(&b); const double tick = 1e9 / 60 * b.denom / b.numer; const uint64_t t0 = mach_absolute_time(); std::vector<double> d; long n = 1;
    for (const double end = now() + atof(v[1]) * 1e3; now() < end;) {
        mach_wait_until(t0 + uint64_t(tick * double(n))); const double due = double(t0 + uint64_t(tick * double(n))) * b.numer / b.denom / 1e6;
        work(2 * ms); dispatch_semaphore_signal(s[0]); dispatch_semaphore_wait(s[2], DISPATCH_TIME_FOREVER);
        const double at = double(mach_absolute_time()) * b.numer / b.denom / 1e6; d.push_back(at - due); begun = due; const long next = long((double(mach_absolute_time() - t0)) / tick) + 1; n = std::max(n + 1, next);
        if (d.size() >= 60) { std::sort(d.begin(), d.end()); printf("%.1f %.1f %.1f %ld %ld\n", std::chrono::duration<double>(std::chrono::system_clock::now().time_since_epoch()).count(), d[d.size() / 2], d.back(), long(std::count_if(d.begin(), d.end(), [](double x) { return x > 16.7; })), long(std::count_if(d.begin(), d.end(), [](double x) { return x > 33.3; }))); fflush(stdout); d.clear(); }
    }
    stop = true; dispatch_semaphore_signal(s[0]); for (auto& x : t) x.join(); return begun == 42;
}
