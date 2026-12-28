// spin.mm: can a running GPU program and the processor talk through shared memory, and how fast?
#import <Metal/Metal.h>
#include <atomic>
#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <thread>
#include <vector>
static double now() { return std::chrono::duration<double>(std::chrono::steady_clock::now().time_since_epoch()).count(); }
static NSString* const TEXT = @R"M(
#include <metal_stdlib>
using namespace metal;
struct Job { uint rounds, lines, patience, mode; };
// round r: wait until the processor has written r + 1 into one of the lines of this round, answer with r + 1
kernel void talk(device atomic_uint* ask [[buffer(0)]], device atomic_uint* answer [[buffer(1)]], constant Job& j [[buffer(2)]], device uint* seen [[buffer(3)]], uint id [[thread_position_in_grid]]) {
    for (uint r = 0; r < j.rounds; r++) {
        uint k = 0, v = 0;
        for (; k < j.patience; k++) {
            const uint line = j.mode ? k % j.lines : 0;
            v = atomic_load_explicit(&ask[(r * j.lines + line) * 32], memory_order_relaxed);
            if (v == r + 1) break;
        }
        seen[r] = k;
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
        if (!lib) { printf("%s\n", e.localizedDescription.UTF8String); return 1; }
        id<MTLComputePipelineState> p = [d newComputePipelineStateWithFunction:[lib newFunctionWithName:@"talk"] error:&e];
        id<MTLCommandQueue> q = [d newCommandQueue];
        for (uint32_t mode = 0; mode < 2; mode++) {
            struct { uint32_t rounds, lines, patience, mode; } j{200, 256, 3000000, mode};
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
                const double a = now();
                if (mode) for (uint32_t l = 0; l < j.lines; l++) A[(size_t(r) * j.lines + l) * 32] = r + 1; else A[size_t(r) * j.lines * 32] = r + 1;
                std::atomic_thread_fence(std::memory_order_seq_cst);
                while (B[r * 32] != r + 1) if (now() - a > 1.5) { lost = true; break; }
                t.push_back(now() - a);
            }
            const double all = now() - t0; [c waitUntilCompleted]; auto* s = static_cast<uint32_t*>(seen.contents);
            std::sort(t.begin(), t.end());
            printf("%s: rounds seen by the GPU %u of %u, by the processor %s, median round trip %.1f us, best %.1f, worst %.1f, all %.1f ms, GPU %.1f ms, status %ld; polls %u %u %u %u\n", mode ? "fresh lines" : "one line", s[j.rounds], j.rounds, lost ? "NOT all" : "all", t[t.size() / 2] * 1e6, t[0] * 1e6, t.back() * 1e6, all * 1e3, (c.GPUEndTime - c.GPUStartTime) * 1e3, long(c.status), s[0], s[1], s[2], s[3]);
        }
    }
}
