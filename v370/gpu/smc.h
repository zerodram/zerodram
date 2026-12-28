#pragma once
#include <IOKit/IOKitLib.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <time.h>
typedef struct { uint8_t major, minor, build, reserved; uint16_t release; } Vers;
typedef struct { uint16_t version, length; uint32_t cpu, gpu, mem; } Limit;
typedef struct { uint32_t size, type; uint8_t attributes; } Info;
typedef struct { uint32_t key; Vers vers; Limit limit; Info info; uint8_t result, status, data8; uint32_t data32; uint8_t bytes[32]; } Data;
static io_connect_t smc4;
static int call4(Data* in, Data* out) { size_t n = sizeof *out; return IOConnectCallStructMethod(smc4, 2, in, sizeof *in, out, &n); }
static double smc_get(const char* name) {
    Data in{}, out{}; in.key = (uint32_t)name[0] << 24 | (uint32_t)name[1] << 16 | (uint32_t)name[2] << 8 | (uint32_t)name[3]; in.data8 = 9;
    if (call4(&in, &out) || out.result) return -1;
    in.info.size = out.info.size; const uint32_t type = out.info.type; in.data8 = 5; memset(&out, 0, sizeof out);
    if (call4(&in, &out) || out.result) return -1;
    if (type == ('f' << 24 | 'l' << 16 | 't' << 8 | ' ')) { float f; memcpy(&f, out.bytes, 4); return f; }
    return -2;
}
#include <atomic>
#include <thread>
// The mean power of the whole computer while it lives
struct Watts { std::atomic<bool> stop{false}; double sum = 0; int n = 0; std::thread t;
    Watts() { if (!smc4) { io_service_t s = IOServiceGetMatchingService(0, IOServiceMatching("AppleSMC")); IOServiceOpen(s, mach_task_self(), 0, &smc4); }
        t = std::thread([this] { for (int i = 0; i < 100 && !stop; i++) usleep(50000); while (!stop) { sum += smc_get("PSTR"); n++; usleep(50000); } }); }
    double end() { if (t.joinable()) { stop = true; t.join(); } return n ? sum / n : 0; } ~Watts() { end(); } };
