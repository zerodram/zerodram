// split.mm: all products of tokens of Qwen4, divided between processor and GPU, with real hand-overs after every step. split MODEL PICKS TOKENS SECONDS ROWS THREADS SHARE...   (SHARE: percent for the processor)
#import <Foundation/Foundation.h>
#import <Metal/Metal.h>
#include "grid.hpp"
#include "model.hpp"
#include "pool.hpp"
#include <atomic>
#include <chrono>
#include <cstdio>
#include <fcntl.h>
#include <libgen.h>
#include <libproc.h>
#include "gpu.h"
#include "smc.h"
#include <sys/resource.h>
#include <map>
#include <sys/mman.h>
#include <thread>
#include <unistd.h>
using namespace zd;
static double now() { return std::chrono::duration<double>(std::chrono::steady_clock::now().time_since_epoch()).count(); }
struct Job { uint64_t base, starts; uint32_t x, out, first, parts, panel, stride; };
struct Order { uint32_t units, jobs, pad[2]; Job job[12]; uint32_t more[4]; };
static_assert(sizeof(Job) == 40 && sizeof(Order) == 512);
struct Product { const uint8_t* base; const uint32_t* starts; uint64_t gbase, gstarts; int k, panels, parts; uint32_t x, out; }; // one matrix
static double joule() { rusage_info_v6 u; proc_pid_rusage(getpid(), RUSAGE_INFO_V6, (rusage_info_t*)&u); return double(u.ri_energy_nj) / 1e9; }
#include <pthread/qos.h>
static void classed(int id) { static thread_local bool done = false; if (done) return; done = true; static const char* q = getenv("QOS"); if (!q || size_t(id) >= strlen(q)) return;
    const char k = q[id]; pthread_set_qos_class_self_np(k == 'b' ? QOS_CLASS_BACKGROUND : k == 'u' ? QOS_CLASS_UTILITY : k == 'd' ? QOS_CLASS_DEFAULT : k == 'i' ? QOS_CLASS_USER_INITIATED : QOS_CLASS_USER_INTERACTIVE, 0); }
struct Step { std::vector<Product> piece; int units = 0; const char* name; size_t first = 0; };
static bool load(int fd, uint8_t* to, size_t n, int64_t at) { for (size_t i = 0; i < n;) { const ssize_t r = pread(fd, to + i, std::min(n - i, size_t(64) << 20), at + int64_t(i)); if (r <= 0) return false; i += size_t(r); } return true; }
int main(int argc, char** arg) {
    @autoreleasepool {
        const int fd = open(arg[1], O_RDONLY), TOKENS = atoi(arg[3]), ROWS = atoi(arg[5]), T = atoi(arg[6]); const double seconds = atof(arg[4]); fcntl(fd, F_NOCACHE, 1); Header h; HybridFile hy;
        if (!load(fd, (uint8_t*)&h, sizeof h, 0) || !load(fd, (uint8_t*)&hy, sizeof hy, sizeof h)) return 1;
        auto room = [](size_t n) { return (uint8_t*)mmap(nullptr, n, PROT_READ | PROT_WRITE, MAP_ANON | MAP_PRIVATE, -1, 0); }; auto pages = [](size_t n) { return (n + 16383) / 16384 * 16384; };
        const size_t dense = pages(size_t(h.far)); uint8_t* file = room(dense); if (!load(fd, file, size_t(h.far), 0)) return 1;
        const auto* layer = (const HybridLayerFile*)(file + hy.layer); std::vector<ExpertFile> all(size_t(h.layers * (h.experts + 1))); if (!load(fd, (uint8_t*)all.data(), all.size() * 16, h.expert)) return 1;
        const int E = int(h.experts), L = int(h.layers); std::vector<int32_t> pick(size_t(TOKENS + 1) * 39 * 8); { FILE* f = fopen(arg[2], "rb"); std::vector<int32_t> one(39 * 8); for (int t = 0; t <= TOKENS; t++) { fseek(f, long(700 + 40 * t) * 39 * 8 * 4, SEEK_SET); if (fread(one.data(), 4, one.size(), f) != one.size()) return 1; std::copy(one.begin(), one.end(), pick.begin() + t * 39 * 8); } fclose(f); }
        std::map<int, size_t> place; size_t need = 0; auto want = [&](int id) { if (!place.count(id)) place[id] = need, need += pages(all[size_t(id)].bytes); };
        auto ids = [&](int t, int l) { std::vector<int> v{l * (E + 1) + E}; for (int r = 0; r < ROWS; r++) for (int k = 0; k < 8; k++) if (const int p = pick[size_t(((t + r) * 39 + l) * 8 + k)]; p >= 0) { const int id = l * (E + 1) + p; if (std::find(v.begin(), v.end(), id) == v.end()) v.push_back(id); } return v; };
        for (int t = 0; t < TOKENS; t++) for (int l = 0; l < 39; l++) for (int id : ids(t, l)) want(id);
        uint8_t* experts = room(need); for (auto& [id, at] : place) if (!load(fd, experts + at, all[size_t(id)].bytes, all[size_t(id)].at())) return 1;
        id<MTLDevice> d = MTLCreateSystemDefaultDevice(); NSError* e = nil; const auto shared = [&](size_t n) { id<MTLBuffer> b = [d newBufferWithLength:n options:MTLResourceStorageModeShared]; memset(b.contents, 0, n); return b; };
        id<MTLBuffer> F = [d newBufferWithBytesNoCopy:file length:dense options:MTLResourceStorageModeShared deallocator:nil], X2 = [d newBufferWithBytesNoCopy:experts length:need options:MTLResourceStorageModeShared deallocator:nil];
        // Where the sections begin.
        std::vector<uint32_t> starts; std::map<const uint8_t*, size_t> known; auto sections = [&](const uint8_t* base, const uint32_t* grid, int k, int panels) { const int parts = (k + 1023) / 1024; const size_t at = starts.size(); if (auto i = known.find((const uint8_t*)grid); i != known.end()) return i->second; known[(const uint8_t*)grid] = at;
            for (int p = 0; p < panels; p++) { const uint8_t* q = base + size_t(grid[p]) * 16; for (int s = 0; s < parts; s++) { starts.push_back(uint32_t((q - base) / 16)); const auto* c = (const uint16_t*)q; int n = 0, size = 0; for (int i = 0; i < KINDS; i++) n += c[i], size += c[i] * (KIND[i].bits - 1); q += 32 + (n + 15) / 16 * 16 + size_t(size) * 16; } } return at; };
        // Inputs: numbers of 9 bits as the engine has them. One long list; every matrix starts somewhere else in it.
        const int LONG = 65536; uint32_t seed = 7; auto rnd = [&] { seed = seed * 1664525 + 1013904223; return seed >> 16; }; std::vector<int16_t> xs(LONG); std::vector<int8_t> x(LONG), rest(LONG); std::vector<int32_t> sum(LONG / 4); for (int i = 0; i < LONG; i++) { const int v = i % 97 ? int(rnd() % 101) - 50 : int(rnd() % 401) - 200; xs[i] = int16_t(v); x[size_t(i)] = int8_t(std::clamp(v, -128, 127)); rest[size_t(i)] = int8_t(v - x[size_t(i)]); sum[size_t(i / 4)] += v; }
        const int64_t four = 4 * h.dim, V = hy.keys * hy.twins * 128, A = h.heads * h.head; auto padded = [](int64_t n) { return (n + 31) / 32 * 32; }; std::vector<std::vector<Step>> token(static_cast<size_t>(TOKENS)); uint32_t most = 0; double bytes = 0;
        for (int t = 0; t < TOKENS; t++) { auto& steps = token[size_t(t)];
            auto add = [&](Step& s, const uint8_t* base, const uint32_t* grid, int k, int panels, uint64_t g) { Product p{base, nullptr, g, sections(base, grid, k, panels), k, panels, (k + 1023) / 1024, uint32_t(rnd() % 8000), uint32_t(s.units) * 32 * ROWS}; s.units += p.panels * p.parts; s.piece.push_back(p); };
            auto matrix = [&](const MatrixFile& m, int64_t k, int64_t n, const char* name) { Step s; s.name = name; add(s, file, (const uint32_t*)(file + m.tree), int(k), int(n / 32), F.gpuAddress); steps.push_back(s); };
            for (int l = 0; l < L; l++) { const bool looks = hy.looks[l / 64] >> l % 64 & 1; const auto& m = layer[l].m;
                matrix(m[1], four, padded(hy.rank + 4), "gate down"); matrix(m[2], hy.rank, four, "gate up"); matrix(m[3], h.dim, looks ? 9856 : 12352, "in"); matrix(m[4], looks ? A : V, h.dim, "out"); matrix(m[5], four, padded(hy.rank + 4), "gate down"); matrix(m[6], hy.rank, four, "gate up"); matrix(m[7], h.dim, padded(E + 1), "router");
                if (l == 39) continue; auto v = ids(t, l); if (v.size() > 12) v.resize(12);
                for (int half = 0; half < 2; half++) { Step s; s.name = half ? "experts down" : "experts up"; for (int id : v) { const uint8_t* p = experts + place.at(id); const Expert g(p, int(h.dim), int(h.hidden), h.kind == 3); add(s, p, g.t[half].grid, g.t[half].k, g.t[half].panels, X2.gpuAddress + uint64_t(p - experts)); if (!half) bytes += double(all[size_t(id)].bytes) / TOKENS; } steps.push_back(s); } }
            uint32_t sum4 = 0; for (auto& s : steps) { s.first = size_t(sum4) * 32 * size_t(ROWS); sum4 += uint32_t(s.units); } most = std::max(most, sum4); }
        const int STEPS = int(token[0].size()); id<MTLBuffer> S = [d newBufferWithBytes:starts.data() length:starts.size() * 4 options:MTLResourceStorageModeShared];
        for (auto& t : token) for (auto& s : t) for (auto& p : s.piece) { p.gstarts = S.gpuAddress + p.gstarts * 4; p.starts = (const uint32_t*)S.contents + (p.gstarts - S.gpuAddress) / 4; }
        std::map<std::string, double> size4; for (auto& s4 : token[0]) for (auto& p4 : s4.piece) for (int k4 = 0; k4 < p4.panels * p4.parts; k4++) { const auto* q4 = p4.base + size_t(p4.starts[k4]) * 16; const auto* c4 = (const uint16_t*)q4; int n4 = 0, z4 = 0; for (int i = 0; i < KINDS; i++) n4 += c4[i], z4 += c4[i] * (KIND[i].bits - 1); size4[s4.name] += 32 + (n4 + 15) / 16 * 16 + z4 * 16; } for (auto& [a4, b4] : size4) printf("%s %.0f MB  ", a4.c_str(), b4 / 1e6); puts(""); printf("%d steps, matrices %.2f GB, experts of a pass %.0f MB, %zu sections known; most units %u\n", STEPS, dense / 1e9, bytes / 1e6, starts.size(), most);
        // The GPU's side.
        MTLCompileOptions* how = [MTLCompileOptions new]; how.languageVersion = MTLLanguageVersion3_2; id<MTLLibrary> lib = [d newLibraryWithSource:[NSString stringWithContentsOfFile:[NSString stringWithFormat:@"%s/%s", dirname(arg[0]), getenv("KERNEL") ? getenv("KERNEL") : "unit.metal"] encoding:NSUTF8StringEncoding error:&e] options:how error:&e]; if (!lib) { printf("%.900s\n", e.localizedDescription.UTF8String); return 1; }
        MTLFunctionConstantValues* fc = [MTLFunctionConstantValues new]; [fc setConstantValue:&ROWS type:MTLDataTypeInt atIndex:0]; const auto pipe = [&](NSString* n) { id<MTLFunction> f = [lib newFunctionWithName:n constantValues:fc error:&e]; id<MTLComputePipelineState> p = f ? [d newComputePipelineStateWithFunction:f error:&e] : nil; if (!p) { printf("%.900s\n", e.localizedDescription.UTF8String); exit(1); } return p; };
        bool again = false; [fc setConstantValue:&again type:MTLDataTypeBool atIndex:1]; id<MTLComputePipelineState> A1 = pipe(@"await"); again = true; [fc setConstantValue:&again type:MTLDataTypeBool atIndex:1]; id<MTLComputePipelineState> A2 = pipe(@"await"), U1 = pipe(@"unit"), T1 = pipe(@"tell"), W1 = pipe(@"wake");
        id<MTLBuffer> flag = shared(512 * 128), order = shared(size_t(STEPS) * 512), go = shared(64), number = shared(size_t(STEPS) * 256), answer = shared(64 * 128), in = shared(LONG * 2 * 2), in5 = shared(LONG * 2 * 2), out = shared(size_t(most) * 32 * 4 * ROWS + 4096);
        for (int r = 0; r < STEPS; r++) *(uint32_t*)((uint8_t*)number.contents + r * 256) = uint32_t(r); memcpy(in.contents, xs.data(), LONG * 2); for (int i = 0; i < LONG; i++) ((__fp16*)in5.contents)[i] = __fp16(xs[size_t(i)]);
        id<MTL4CommandQueue> q = [d newMTL4CommandQueue]; MTLResidencySetDescriptor* rd = [MTLResidencySetDescriptor new]; id<MTLResidencySet> set = [d newResidencySetWithDescriptor:rd error:&e]; for (id<MTLBuffer> b : {F, X2, S, flag, order, go, number, answer, in, out, in5}) [set addAllocation:b]; [set commit]; [set requestResidency]; [q addResidencySet:set];
        MTL4ArgumentTableDescriptor* td = [MTL4ArgumentTableDescriptor new]; td.maxBufferBindCount = 8; id<MTL4ArgumentTable> tab = [d newArgumentTableWithDescriptor:td error:&e]; int at = 0; for (id<MTLBuffer> b : {flag, order, go, number, answer, in, out, in5}) [tab setAddress:b.gpuAddress atIndex:NSUInteger(at++)];
        id<MTLSharedEvent> over = [d newSharedEvent]; constexpr int DEEP = 3; id<MTL4CommandAllocator> al[DEEP]; id<MTL4CommandBuffer> cb[DEEP]; for (int i = 0; i < DEEP; i++) al[i] = [d newCommandAllocator], cb[i] = [d newCommandBuffer];
        std::vector<double> enc; uint64_t given = 0;
        auto send = [&] { const uint64_t id0 = ++given; const int i = int(id0 % DEEP); if (id0 > DEEP) [over waitUntilSignaledValue:id0 - DEEP timeoutMS:5000]; const double a = now(); [al[i] reset]; id<MTL4CommandBuffer> c = cb[i]; [c beginCommandBufferWithAllocator:al[i]]; id<MTL4ComputeCommandEncoder> k = [c computeCommandEncoder]; [k setArgumentTable:tab];
            const auto wall = [&](MTL4VisibilityOptions v) { [k barrierAfterEncoderStages:MTLStageDispatch beforeEncoderStages:MTLStageDispatch visibilityOptions:v]; }; const MTLSize one = MTLSizeMake(1, 1, 1);
            [k barrierAfterQueueStages:MTLStageDispatch beforeStages:MTLStageDispatch visibilityOptions:MTL4VisibilityOptionResourceAlias]; [k setComputePipelineState:W1]; [k dispatchThreadgroups:one threadsPerThreadgroup:one]; wall(MTL4VisibilityOptionDevice);
            for (int r = 0; r < STEPS; r++) { [tab setAddress:number.gpuAddress + uint64_t(r) * 256 atIndex:3]; [k setComputePipelineState:A1]; [k dispatchThreadgroups:one threadsPerThreadgroup:one]; wall(MTL4VisibilityOptionResourceAlias); if (!getenv("ONE")) { [k setComputePipelineState:A2]; [k dispatchThreadgroups:one threadsPerThreadgroup:one]; wall(MTL4VisibilityOptionDevice); }
                [k setComputePipelineState:U1]; [k dispatchThreadgroupsWithIndirectBuffer:go.gpuAddress threadsPerThreadgroup:MTLSizeMake(32, 1, 1)]; wall(MTL4VisibilityOptionResourceAlias);
                [k setComputePipelineState:T1]; [k dispatchThreadgroups:one threadsPerThreadgroup:one]; wall(MTL4VisibilityOptionResourceAlias); }
            [k endEncoding]; [c endCommandBuffer]; enc.push_back(now() - a); [q commit:&c count:1]; [q signalEvent:over value:id0]; };
        // The processor's side.
        static std::atomic<int> never{0}; static std::atomic<bool> enough{false}; std::vector<std::thread> dozer; for (int i = 0; i < (getenv("DOZERS") ? atoi(getenv("DOZERS")) : 0); i++) dozer.emplace_back([] { pthread_set_qos_class_self_np(QOS_CLASS_USER_INTERACTIVE, 0); while (!enough) for (int j = 0; j < 1000; j++) doze(never, 0); }); struct Finally { std::vector<std::thread>& d; ~Finally() { enough = true; for (auto& t : d) t.join(); } } finally4{dozer};
        Pool pool(T); auto* K = (volatile uint32_t*)flag.contents; auto* R4 = (Order*)order.contents; auto* B = (std::atomic<uint32_t>*)answer.contents; auto* O = (int32_t*)out.contents; std::vector<int32_t> own(size_t(most) * 32 * size_t(ROWS)); std::vector<int32_t> right(own.size());
        const auto mine = [&](const Step& s, int from, int to, int32_t* o) { // some units
            pool.run(to - from, [&](int i, int id4) { classed(id4); const int u = from + i; int base = 0; for (const Product& p : s.piece) { const int n = p.panels * p.parts; if (u < base + n) { const int k = u - base; Tree g; uint32_t start[1] = {p.starts[k]}; g.base = p.base; g.grid = start; g.k = std::min(1024, p.k - k % p.parts * 1024); g.panels = 1; g.compact = true; Row row[2]; for (int r = 0; r < ROWS; r++) { const uint32_t f = p.x + uint32_t(r) * 5000 + uint32_t(k % p.parts) * 256; row[r] = {x.data() + f * 4, rest.data() + f * 4, sum.data() + f}; } alignas(64) int32_t acc[64]; grid_dot(g, 0, ROWS, row, acc); memcpy(o + (s.first + size_t(p.out) + size_t(k * ROWS) * 32), acc, size_t(128 * ROWS)); return; } base += n; } }, true); };
        std::vector<int> split4(static_cast<size_t>(STEPS)); size_t wrong = 0, seen = 0; double waited = 0, mines = 0; int gaveup = 0;
        const auto step = [&](int r, const Step& s, int percent, bool check) {
            const int c = percent >= 100 ? s.units : int(int64_t(s.units) * percent / 100); const bool gpu = percent < 100;
            if (gpu) { Order& w = R4[r]; uint32_t n = 0, units = 0; int base = 0; for (const Product& p : s.piece) { const int count = p.panels * p.parts, from = std::max(0, c - base); if (from < count) { // whole panels are not needed: a unit is a section
                        const int panel = from / p.parts; Job& j = w.job[n++]; j = {p.gbase, p.gstarts, p.x, uint32_t(s.first) + p.out + uint32_t(panel * p.parts * ROWS) * 32, units, uint32_t(p.parts), uint32_t(panel), 5000}; units += uint32_t(count - panel * p.parts); } base += count; }
                w.units = units; w.jobs = n; std::atomic_thread_fence(std::memory_order_release); for (int l = 0; l < 512; l++) K[l * 32] = (uint32_t(r) + 1) | units << 12; std::atomic_thread_fence(std::memory_order_seq_cst); }
            const double a = now(); if (c) mine(s, 0, c, own.data()); const double b = now(); mines += b - a;
            if (gpu) { uint32_t v; while (((v = B[r % 64 * 32].load(std::memory_order_acquire)) & 0x7fffffff) != uint32_t(r) + 1 && !(v >> 31 && (v & 0x7fffffff) > uint32_t(r))) { if (now() - b > 2) { printf("lost at step %d\n", r); exit(1); } } gaveup += v >> 31; waited += now() - b; }
            split4[size_t(r)] = c; (void)check; };
        for (int a = 7; a < argc; a++) { const int percent = atoi(arg[a]); const bool gpu = percent < 100; wrong = seen = 0; gaveup = 0; for (int l = 0; l < 512; l++) K[l * 32] = 0; for (int l = 0; l < 64; l++) B[l * 32] = 0;
            if (gpu && a == 7) { send(); for (int r = 0; r < STEPS; r++) step(r, token[0][size_t(r)], percent, true); for (int r = 0; r < STEPS; r++) { const Step& s = token[0][size_t(r)]; mine(s, 0, s.units, right.data()); const size_t n = size_t(32 * ROWS); for (size_t i = 0; i < size_t(s.units) * n; i++) { const int32_t v = int(i / n) < split4[size_t(r)] ? own[s.first + i] : O[s.first + i]; const bool bad = v != right[s.first + i]; wrong += bad; seen++; if (bad && !(i % 32) && getenv("SHOW")) { static int shown = 0; if (shown++ < 12) printf("step %d %s unit %zu of %d: %d instead of %d (%d %d)\n", r, s.name, i / n, s.units, v, right[s.first + i], O[s.first + i + 1], right[s.first + i + 1]); } } } printf("share %d: %zu of %zu sums wrong, gave up %d\n", percent, wrong, seen, gaveup); }
            std::map<std::string, double> lap; std::vector<double> t; waited = mines = 0; enc.clear(); const double J0 = joule(), G0 = gpu_joules(), T0 = now(); Watts watts; const double pace = getenv("PACE") ? atof(getenv("PACE")) / 1e3 : 0; const double begin = now(); double next4 = begin; if (gpu && !pace) send(); int n = 0;
            for (int i = 0; now() - begin < seconds; i++, n++) { if (pace) { if (gpu && given) [over waitUntilSignaledValue:given timeoutMS:5000]; next4 = std::max(next4 + pace, now()); std::this_thread::sleep_for(std::chrono::duration<double>(next4 - now())); } const double w = now(); if (gpu) send(); const double w2 = now(); double at4 = w2; for (int r = 0; r < STEPS; r++) { const Step& s4 = token[size_t(i % TOKENS)][size_t(r)]; step(r, s4, percent, false); const double z = now(); lap[s4.name] += z - at4; at4 = z; } t.push_back(now() - w2); (void)w; }
            if (gpu && !pace) { for (int r = 0; r < STEPS; r++) step(r, token[0][size_t(r)], percent, false); [over waitUntilSignaledValue:given timeoutMS:5000]; }
            std::sort(t.begin(), t.end()); std::sort(enc.begin(), enc.end()); printf("rows %d threads %d processor %3d %%: a pass %.2f ms (10%% %.2f, 90%% %.2f); its own part %.2f, then waits %.2f; orders %.2f ms; gave up %d; %d passes; cores %.3f + GPU %.3f J a pass; WHOLE computer %.1f W = %.3f J a pass\n", ROWS, T, percent, t[t.size() / 2] * 1e3, t[t.size() / 10] * 1e3, t[t.size() * 9 / 10] * 1e3, mines / (n + 1) * 1e3, waited / (n + 1) * 1e3, enc.empty() ? 0 : enc[enc.size() / 2] * 1e3, gaveup, n, (joule() - J0) / (n + 1), (gpu_joules() - G0) / (n + 1), watts.end(), watts.end() * (now() - T0) / (n + 1)); if (getenv("LAPS")) { for (auto& [a4, b4] : lap) printf("  %s %.2f", a4.c_str(), b4 / n * 1e3); puts(""); } fflush(stdout); }
    }
}
