// All products of a token of Qwen4 on the GPU, in their order, with exact sums that are compared with the engine's. token MODEL PICKS TOKENS SECONDS [parts]
#import <Foundation/Foundation.h>
#import <Metal/Metal.h>
#include "../../../next/src/grid.hpp"
#include "../../../next/src/model.hpp"
#include <atomic>
#include <chrono>
#include <cstdio>
#include <fcntl.h>
#include <map>
#include <sys/mman.h>
#include <thread>
#include <unistd.h>
using namespace zd; using Clock = std::chrono::steady_clock;
static double ms(Clock::time_point t) { return std::chrono::duration<double>(Clock::now() - t).count() * 1e3; }
struct Job { uint64_t base, grid; uint32_t k, x, out, pad; };
struct Step { std::vector<std::pair<Job, int>> job; std::vector<const uint8_t*> from; int which = 0; const char* name; }; // which: buffer of the weights
static bool load(int fd, uint8_t* to, size_t n, int64_t at) { for (size_t i = 0; i < n;) { const ssize_t r = pread(fd, to + i, std::min(n - i, size_t(64) << 20), at + int64_t(i)); if (r <= 0) return false; i += size_t(r); } return true; }
int main(int argc, char** arg) {
    @autoreleasepool {
        const int fd = open(arg[1], O_RDONLY), TOKENS = atoi(arg[3]); const double seconds = atof(arg[4]); fcntl(fd, F_NOCACHE, 1); Header h; HybridFile hy;
        if (!load(fd, (uint8_t*)&h, sizeof h, 0) || !load(fd, (uint8_t*)&hy, sizeof hy, sizeof h)) return 1;
        const size_t dense = (size_t(h.far) + 16383) / 16384 * 16384; auto room = [](size_t n) { return (uint8_t*)mmap(nullptr, n, PROT_READ | PROT_WRITE, MAP_ANON | MAP_PRIVATE, -1, 0); };
        uint8_t* file = room(dense); if (!load(fd, file, size_t(h.far), 0)) return 1;
        const auto* layer = (const HybridLayerFile*)(file + hy.layer); std::vector<ExpertFile> all(size_t(h.layers * (h.experts + 1))); if (!load(fd, (uint8_t*)all.data(), all.size() * 16, h.expert)) return 1;
        std::vector<int32_t> pick(size_t(TOKENS) * 39 * 8); { FILE* f = fopen(arg[2], "rb"); std::vector<int32_t> one(39 * 8); for (int t = 0; t < TOKENS; t++) { fseek(f, long(700 + 40 * t) * 39 * 8 * 4, SEEK_SET); if (fread(one.data(), 4, one.size(), f) != one.size()) return 1; std::copy(one.begin(), one.end(), pick.begin() + t * 39 * 8); } fclose(f); }
        std::map<int, size_t> place; size_t need = 0; auto want = [&](int id) { if (!place.count(id)) place[id] = need, need += (all[size_t(id)].bytes + 16383) / 16384 * 16384; };
        const int E = int(h.experts); for (int t = 0; t < TOKENS; t++) for (int l = 0; l < 39; l++) { want(l * (E + 1) + E); for (int k = 0; k < 8; k++) if (const int p = pick[size_t((t * 39 + l) * 8 + k)]; p >= 0) want(l * (E + 1) + p); }
        uint8_t* experts = room(need); for (auto& [id, at] : place) if (!load(fd, experts + at, all[size_t(id)].bytes, all[size_t(id)].at())) return 1;
        printf("%.2f GB of matrices, %zu experts with %.2f GB\n", dense / 1e9, place.size(), need / 1e9);
        // Inputs: numbers of 9 bits as the engine has them, few beyond 7. One long list; every matrix starts somewhere else in it.
        const int LONG = 65536; id<MTLDevice> d = MTLCreateSystemDefaultDevice(); NSError* e = nil; id<MTLBuffer> X = [d newBufferWithLength:LONG * 2 options:0]; auto* xs = (int16_t*)X.contents; uint32_t seed = 7; auto rnd = [&] { seed = seed * 1664525 + 1013904223; return seed >> 16; };
        std::vector<int8_t> x(LONG), rest(LONG); std::vector<int32_t> sum(LONG / 4); for (int i = 0; i < LONG; i++) { const int v = i % 97 ? int(rnd() % 101) - 50 : int(rnd() % 401) - 200; xs[i] = int16_t(v); x[size_t(i)] = int8_t(std::clamp(v, -128, 127)); rest[size_t(i)] = int8_t(v - x[size_t(i)]); sum[size_t(i / 4)] += v; }
        // The steps of a token.
        const int64_t four = 4 * h.dim, V = hy.keys * hy.twins * 128, A = h.heads * h.head; auto padded = [](int64_t n) { return (n + 31) / 32 * 32; }; double bytes = 0;
        std::vector<std::vector<Step>> token(static_cast<size_t>(TOKENS)); uint32_t out = 0, most = 0;
        for (int t = 0; t < TOKENS; t++) { auto& steps = token[size_t(t)]; out = 0;
            auto matrix = [&](const MatrixFile& m, int64_t k, int64_t n, const char* name) { Step s; s.name = name; s.job.push_back({Job{0, uint64_t(m.tree), uint32_t(k), uint32_t(rnd() % 12000), out, 0}, int(n / 32)}); s.from.push_back(file); out += uint32_t(n); steps.push_back(s); };
            for (int l = 0; l < h.layers; l++) { const bool looks = hy.looks[l / 64] >> l % 64 & 1; const auto& m = layer[l].m;
                matrix(m[1], four, padded(hy.rank + 4), "gate down"); matrix(m[2], hy.rank, four, "gate up"); matrix(m[3], h.dim, looks ? 9856 : 12352, "in"); matrix(m[4], looks ? A : V, h.dim, "out"); matrix(m[5], four, padded(hy.rank + 4), "gate down"); matrix(m[6], hy.rank, four, "gate up"); matrix(m[7], h.dim, padded(E + 1), "router");
                std::vector<int> ids{l * (E + 1) + E}; const int from = std::min(l, 38); for (int k = 0; k < 8; k++) if (const int p = pick[size_t((t * 39 + from) * 8 + k)]; p >= 0 && l < 39) ids.push_back(l * (E + 1) + p); if (l == 39) ids.clear();
                for (int half = 0; half < 2 && ids.size(); half++) { Step s; s.name = half ? "experts down" : "experts up"; s.which = 1; for (int id : ids) { const uint8_t* p = experts + place.at(id); const Expert g(p, int(h.dim), int(h.hidden), h.kind == 3); s.job.push_back({Job{uint64_t(p - experts), uint64_t((const uint8_t*)g.t[half].grid - experts), uint32_t(g.t[half].k), uint32_t(rnd() % 12000), out, 0}, g.t[half].panels}); s.from.push_back(p); out += uint32_t(g.t[half].panels * 32); if (!half) bytes += all[size_t(id)].bytes / double(TOKENS); } steps.push_back(s); } }
            matrix(h.table, h.dim, padded(h.vocab), "table"); most = std::max(most, out); }
        printf("%zu steps for a token, %u results, %.0f MB of experts\n", token[0].size(), most, bytes / 1e6);
        // The same on the processor, for the first token.
        std::vector<int32_t> right(most); std::map<std::string, double> size; { std::vector<std::thread> crew; std::atomic<size_t> next{0}; for (int c = 0; c < 8; c++) crew.emplace_back([&] { alignas(64) int32_t acc[32]; for (size_t i; (i = next++) < token[0].size();) { const Step& s = token[0][i]; for (size_t j = 0; j < s.job.size(); j++) { const Job& J = s.job[j].first; Tree g; g.base = s.which ? experts + J.base : file; g.grid = (const uint32_t*)((s.which ? experts : file) + J.grid); g.k = int(J.k); g.panels = s.job[j].second; g.compact = true; const Row row{x.data() + J.x * 4, rest.data() + J.x * 4, sum.data() + J.x}; for (int p = 0; p < g.panels; p++) { grid_dot(g, p, 1, &row, acc); memcpy(&right[J.out + size_t(p) * 32], acc, 128); } } } }); for (auto& c : crew) c.join(); }
        MTLCompileOptions* how = [MTLCompileOptions new]; NSString* text = [NSString stringWithContentsOfFile:@"token.metal" encoding:NSUTF8StringEncoding error:&e]; id<MTLLibrary> lib = [d newLibraryWithSource:text options:how error:&e]; if (!lib) { printf("%s\n", e.localizedDescription.UTF8String); return 1; }
        id<MTLComputePipelineState> grid = [d newComputePipelineStateWithFunction:[lib newFunctionWithName:@"grid"] error:&e]; if (!grid) { printf("%s\n", e.localizedDescription.UTF8String); return 1; }
        printf("%s, width %lu, most threads %lu\n", d.name.UTF8String, grid.threadExecutionWidth, grid.maxTotalThreadsPerThreadgroup);
        id<MTLBuffer> F = [d newBufferWithBytesNoCopy:file length:dense options:MTLResourceStorageModeShared deallocator:nil], X2 = [d newBufferWithBytesNoCopy:experts length:need options:MTLResourceStorageModeShared deallocator:nil], O = [d newBufferWithLength:size_t(most) * 4 options:0]; id<MTLCommandQueue> q = [d newCommandQueue]; if (!F || !X2) { puts("no buffer"); return 1; }
        MTLResidencySetDescriptor* rd = [MTLResidencySetDescriptor new]; id<MTLResidencySet> set = [d newResidencySetWithDescriptor:rd error:&e]; [set addAllocation:F]; [set addAllocation:X2]; [set commit]; [set requestResidency]; [q addResidencySet:set];
        auto encode = [&](const std::vector<Step>& steps, size_t from, size_t to) { id<MTLCommandBuffer> b = [q commandBufferWithUnretainedReferences]; id<MTLComputeCommandEncoder> c = [b computeCommandEncoderWithDispatchType:MTLDispatchTypeConcurrent]; [c setComputePipelineState:grid]; [c setBuffer:X offset:0 atIndex:2]; [c setBuffer:O offset:0 atIndex:3]; int now = -1;
            for (size_t i = from; i < to; i++) { const Step& s = steps[i]; if (i > from) [c memoryBarrierWithScope:MTLBarrierScopeBuffers]; if (now != s.which) [c setBuffer:s.which ? X2 : F offset:0 atIndex:0], now = s.which;
                for (auto& [J, panels] : s.job) { const uint32_t parts = (J.k + 1023) / 1024; [c setBytes:&J length:sizeof J atIndex:1]; [c setThreadgroupMemoryLength:parts * 128 atIndex:0]; [c dispatchThreadgroups:MTLSizeMake(size_t(panels), 1, 1) threadsPerThreadgroup:MTLSizeMake(32 * parts, 1, 1)]; } }
            [c endEncoding]; return b; };
        { memset(O.contents, 0, O.length); id<MTLCommandBuffer> b = encode(token[0], 0, token[0].size()); [b commit]; [b waitUntilCompleted]; if (b.error) printf("%s\n", b.error.localizedDescription.UTF8String); size_t wrong = 0; for (size_t i = 0; i < right.size(); i++) wrong += ((int32_t*)O.contents)[i] != right[i]; printf("%zu of %zu sums wrong\n", wrong, right.size()); }
        std::vector<double> gpu, wall, enc; const auto begin = Clock::now(); id<MTLCommandBuffer> before = nil;
        for (int i = 0; ms(begin) < seconds * 1e3; i++) { @autoreleasepool { const auto w = Clock::now(); id<MTLCommandBuffer> b = encode(token[size_t(i % TOKENS)], 0, token[0].size()); enc.push_back(ms(w)); [b commit]; [b waitUntilCompleted]; gpu.push_back((b.GPUEndTime - b.GPUStartTime) * 1e3); wall.push_back(ms(w)); } } (void)before;
        auto mid = [](std::vector<double> v) { std::sort(v.begin(), v.end()); return v[v.size() / 2]; }; printf("a token: GPU %.2f ms, with giving orders and waiting %.2f ms (orders %.2f); %zu tokens; the last tenth %.2f ms\n", mid(gpu), mid(wall), mid(enc), gpu.size(), mid(std::vector<double>(gpu.end() - long(gpu.size() / 10 + 1), gpu.end())));
        if (argc > 5) { std::map<std::string, double> t; for (int turn = 0; turn < 12; turn++) { const auto& steps = token[size_t(turn % TOKENS)]; std::map<std::string, double> one; for (const char* name : {"gate down", "gate up", "in", "out", "router", "experts up", "experts down", "table"}) { std::vector<Step> some; for (auto& s : steps) if (!strcmp(s.name, name)) some.push_back(s); id<MTLCommandBuffer> b = encode(some, 0, some.size()); [b commit]; [b waitUntilCompleted]; one[name] = (b.GPUEndTime - b.GPUStartTime) * 1e3; } for (auto& [n, v] : one) t[n] += v / 12; } double all = 0; for (auto& [n, v] : t) printf("  %-14s %.2f ms\n", n.c_str(), v), all += v; printf("  together %.2f ms\n", all); }
    }
}
