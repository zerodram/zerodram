// spin2.mm: ways for the GPU to see what the processor writes while the GPU program runs. spin2 WAY LINES DELAY ROUNDS GAP_US
#import <Metal/Metal.h>
#include <atomic>
#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <algorithm>
#include <thread>
#include <vector>
static double now() { return std::chrono::duration<double>(std::chrono::steady_clock::now().time_since_epoch()).count(); }
static NSString* const TEXT = @R"M(
#include <metal_stdlib>
using namespace metal;
struct Job { uint rounds, lines, patience, way, delay; };
inline uint rest(uint n, uint v) { for (uint i = 0; i < n; i++) v = v * 1664525u + 1013904223u; return v; }
kernel void talk(device coherent(device) atomic_uint* ask [[buffer(0)]], device coherent(device) atomic_uint* answer [[buffer(1)]], constant Job& j [[buffer(2)]], device uint* seen [[buffer(3)]], uint id [[thread_position_in_grid]]) {
    uint junk = 1;
    for (uint r = 0; r < j.rounds; r++) {
        uint k = 0, v = 0;
        for (; k < j.patience; k++) {
            const uint line = k % j.lines;
            device coherent(device) atomic_uint* a = &ask[(r * j.lines + line) * 32];
            if (j.way == 0) v = atomic_load_explicit(a, memory_order_relaxed);
            else if (j.way == 1) v = atomic_fetch_or_explicit(a, 0u, memory_order_relaxed);
            else if (j.way == 2) v = atomic_fetch_add_explicit(a, 0u, memory_order_relaxed);
            else if (j.way == 3) { v = *(device volatile uint*)a; }
            else if (j.way == 4) { atomic_thread_fence(mem_flags::mem_device, memory_order_seq_cst, thread_scope_device); v = *(device volatile uint*)a; }
            else { uint x = r + 1; atomic_compare_exchange_weak_explicit(a, &x, r + 1, memory_order_relaxed, memory_order_relaxed); v = x; }
            if (v == r + 1) break;
            junk = rest(j.delay, junk);
        }
        seen[r] = k + (junk == 77);
        if (v != r + 1) { seen[j.rounds] = r; return; }
        atomic_store_explicit(&answer[r * 32], r + 1, memory_order_relaxed);
        atomic_thread_fence(mem_flags::mem_device, memory_order_seq_cst, thread_scope_device);
    }
    seen[j.rounds] = j.rounds;
}
)M";
int main(int argc, char** argv) {
    @autoreleasepool {
        id<MTLDevice> d = MTLCreateSystemDefaultDevice();
        NSError* e = nil;
        MTLCompileOptions* o = [MTLCompileOptions new];
        o.languageVersion = MTLLanguageVersion3_2;
        id<MTLLibrary> lib = [d newLibraryWithSource:TEXT options:o error:&e];
        if (!lib) { printf("%.600s\n", e.localizedDescription.UTF8String); return 1; }
        id<MTLComputePipelineState> p = [d newComputePipelineStateWithFunction:[lib newFunctionWithName:@"talk"] error:&e];
        id<MTLCommandQueue> q = [d newCommandQueue];
        const uint32_t way = atoi(argv[1]), lines = atoi(argv[2]), delay = atoi(argv[3]), rounds = atoi(argv[4]); const double gap = atof(argv[5]) * 1e-6;
        struct { uint32_t rounds, lines, patience, way, delay; } j{rounds, lines, delay > 50 ? 100000u : 400000u, way, delay};
        id<MTLBuffer> ask = [d newBufferWithLength:size_t(j.rounds) * j.lines * 128 options:MTLResourceStorageModeShared], answer = [d newBufferWithLength:size_t(j.rounds) * 128 options:MTLResourceStorageModeShared], seen = [d newBufferWithLength:4 * (j.rounds + 1) options:MTLResourceStorageModeShared];
        memset(ask.contents, 0, ask.length); memset(answer.contents, 0, answer.length);
        id<MTLCommandBuffer> c = [q commandBuffer];
        id<MTLComputeCommandEncoder> x = [c computeCommandEncoder];
        [x setComputePipelineState:p]; [x setBuffer:ask offset:0 atIndex:0]; [x setBuffer:answer offset:0 atIndex:1]; [x setBytes:&j length:sizeof j atIndex:2]; [x setBuffer:seen offset:0 atIndex:3];
        [x dispatchThreads:MTLSizeMake(1, 1, 1) threadsPerThreadgroup:MTLSizeMake(1, 1, 1)];
        [x endEncoding]; [c commit];
        auto* A = static_cast<volatile uint32_t*>(ask.contents); auto* B = static_cast<volatile uint32_t*>(answer.contents);
        const double t0 = now(); std::vector<double> t; bool lost = false;
        for (uint32_t r = 0; r < j.rounds && !lost; r++) {
            for (const double w = now(); now() - w < gap;) {}
            const double a = now();
            for (uint32_t l = 0; l < j.lines; l++) A[(size_t(r) * j.lines + l) * 32] = r + 1;
            std::atomic_thread_fence(std::memory_order_seq_cst);
            while (B[r * 32] != r + 1) if (now() - a > 1) { lost = true; break; }
            t.push_back(now() - a);
        }
        const double all = now() - t0; [c waitUntilCompleted]; auto* s = static_cast<uint32_t*>(seen.contents);
        if (t.size() > 1) t.erase(t.begin());
        std::sort(t.begin(), t.end()); std::vector<uint32_t> k(s + 1, s + j.rounds); std::sort(k.begin(), k.end());
        printf("way %u, %4u lines, delay %3u, gap %5.0f us: GPU saw %u of %u%s, round trip median %.1f us, 10%% %.1f, 90%% %.1f, worst %.1f; polls median %u\n", way, lines, delay, gap * 1e6, s[j.rounds], j.rounds, lost ? ", LOST" : "", t[t.size() / 2] * 1e6, t[t.size() / 10] * 1e6, t[t.size() * 9 / 10] * 1e6, t.back() * 1e6, k[k.size() / 2]);
    }
}
