// oneway.mm: each direction alone. 1: the GPU writes a line every few microseconds, when does the processor see it? 2: the processor writes, the GPU looks once at every line in turn
#import <Metal/Metal.h>
#include <atomic>
#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <algorithm>
#include <vector>
static double now() { return std::chrono::duration<double>(std::chrono::steady_clock::now().time_since_epoch()).count(); }
static NSString* const TEXT = @R"M(
#include <metal_stdlib>
using namespace metal;
inline uint rest(uint n, uint v) { for (uint i = 0; i < n; i++) v = v * 1664525u + 1013904223u; return v; }
struct Job { uint count, delay, stride, fence; };
kernel void tell(device atomic_uint* out [[buffer(0)]], constant Job& j [[buffer(1)]], device uint* junk [[buffer(2)]]) {
    uint v = 1;
    for (uint i = 0; i < j.count; i++) { v = rest(j.delay, v); atomic_store_explicit(&out[i * 32], i + 1 + (v == 77), memory_order_relaxed); if (j.fence) atomic_thread_fence(mem_flags::mem_device, memory_order_seq_cst, thread_scope_device); }
    junk[0] = v;
}
// Looks at line i * stride at step i. The processor writes to all lines "now it is time t" again and again; the value that it finds says how old the news are.
kernel void look(device atomic_uint* in [[buffer(0)]], constant Job& j [[buffer(1)]], device uint* found [[buffer(2)]]) {
    uint v = 1;
    for (uint i = 0; i < j.count; i++) { v = rest(j.delay, v); found[i] = atomic_load_explicit(&in[(i * j.stride % j.count) * 32], memory_order_relaxed) + (v == 77); }
}
)M";
int main(int argc, char** argv) {
    @autoreleasepool {
        id<MTLDevice> d = MTLCreateSystemDefaultDevice(); NSError* e = nil; MTLCompileOptions* o = [MTLCompileOptions new]; o.languageVersion = MTLLanguageVersion3_2;
        id<MTLLibrary> lib = [d newLibraryWithSource:TEXT options:o error:&e]; if (!lib) { printf("%.500s\n", e.localizedDescription.UTF8String); return 1; }
        id<MTLCommandQueue> q = [d newCommandQueue];
        const auto run = [&](NSString* name, id<MTLBuffer> x, const void* j, id<MTLBuffer> y) { id<MTLComputePipelineState> p = [d newComputePipelineStateWithFunction:[lib newFunctionWithName:name] error:nil]; id<MTLCommandBuffer> c = [q commandBuffer]; id<MTLComputeCommandEncoder> k = [c computeCommandEncoder]; [k setComputePipelineState:p]; [k setBuffer:x offset:0 atIndex:0]; [k setBytes:j length:16 atIndex:1]; [k setBuffer:y offset:0 atIndex:2]; [k dispatchThreads:MTLSizeMake(1, 1, 1) threadsPerThreadgroup:MTLSizeMake(1, 1, 1)]; [k endEncoding]; [c commit]; return c; };
        for (uint32_t fence = 0; fence < 2; fence++) {
            struct { uint32_t count, delay, stride, fence; } j{4000, 300, 1, fence}; id<MTLBuffer> x = [d newBufferWithLength:j.count * 128 options:0], y = [d newBufferWithLength:64 options:0]; memset(x.contents, 0, x.length);
            auto* X = static_cast<volatile uint32_t*>(x.contents); id<MTLCommandBuffer> c = run(@"tell", x, &j, y); std::vector<double> t; const double from = now();
            for (uint32_t i = 0; i < j.count; i++) { while (!X[i * 32]) if (now() - from > 4) break; t.push_back(now()); }
            [c waitUntilCompleted]; std::vector<double> gap; for (size_t i = 1; i < t.size(); i++) gap.push_back(t[i] - t[i - 1]); std::sort(gap.begin(), gap.end());
            printf("GPU tells, fence %u: the GPU needs %.2f us for each; the processor sees them with gaps of median %.2f us, 90%% %.2f, 99%% %.1f, worst %.1f; the last one %.1f us before the end of the program\n", fence, (c.GPUEndTime - c.GPUStartTime) / j.count * 1e6, gap[gap.size() / 2] * 1e6, gap[gap.size() * 9 / 10] * 1e6, gap[gap.size() * 99 / 100] * 1e6, gap.back() * 1e6, (now() - t.back()) * 1e6);
        }
        for (uint32_t stride : {1u, 7u, 129u, 1025u}) {
            struct { uint32_t count, delay, stride, fence; } j{4096, 300, stride, 0}; id<MTLBuffer> x = [d newBufferWithLength:j.count * 128 options:0], y = [d newBufferWithLength:j.count * 4 options:0]; memset(x.contents, 0, x.length);
            auto* X = static_cast<volatile uint32_t*>(x.contents); id<MTLCommandBuffer> c = run(@"look", x, &j, y); const double from = now(); uint32_t rounds = 0; std::vector<double> when;
            while (c.status < MTLCommandBufferStatusCompleted) { rounds++; when.push_back(now()); for (uint32_t i = 0; i < j.count; i++) X[i * 32] = rounds; }
            auto* f = static_cast<uint32_t*>(y.contents); const double g0 = c.GPUStartTime, each = (c.GPUEndTime - g0) / j.count; std::vector<double> age; const double host = [NSProcessInfo processInfo].systemUptime - now(); // both clocks run together
            for (uint32_t i = 0; i < j.count; i++) { const double at = g0 + each * (i + 1); age.push_back(f[i] ? at - (when[f[i] - 1] + host) : 9); }
            std::sort(age.begin(), age.end()); printf("the GPU looks, stride %u: each %.2f us; a round of the processor %.1f us; the news are old: median %.1f us, 90%% %.1f, 99%% %.1f, worst %.1f\n", stride, each * 1e6, (when.back() - when[0]) / rounds * 1e6, age[age.size() / 2] * 1e6, age[age.size() * 9 / 10] * 1e6, age[age.size() * 99 / 100] * 1e6, age.back() * 1e6);
        }
    }
}
