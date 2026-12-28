// four.mm: hand-overs within one long GPU program. Way 1: Metal 4 barriers that flush the caches. Way 2: small command buffers that were given before, each waits for the processor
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
constant uint LINES = 512, FIELD = 4096;
inline uint rest(uint n, uint v) { for (uint i = 0; i < n; i++) v = v * 1664525u + 1013904223u; return v; }
kernel void await(device atomic_uint* ask [[buffer(0)]], device uint* polls [[buffer(1)]], constant uint& r [[buffer(2)]]) {
    uint junk = 1;
    for (uint k = 0; k < 200000; k++) {
        if (atomic_load_explicit(&ask[(r * LINES + k * 37 % LINES) * 32], memory_order_relaxed) == r + 1) { polls[r] = k + (junk == 77); return; }
        junk = rest(20, junk);
    }
    polls[r] = 1u << 30;
}
kernel void work(device const uint* in [[buffer(3)]], device uint* out [[buffer(4)]], constant uint& r [[buffer(2)]], uint i [[thread_position_in_grid]]) { out[r * FIELD + i] = in[r * FIELD + i] * 3 + 1; }
kernel void tell(device uint* answer [[buffer(5)]], constant uint& r [[buffer(2)]]) { answer[r * 32] = r + 1; }
)M";
int main(int argc, char** argv) {
    @autoreleasepool {
        const int way = atoi(argv[1]); const uint32_t ROUNDS = 300, LINES = 512, FIELD = 4096; const double gap = atof(argv[2]) * 1e-6; const int kind = argc > 3 ? atoi(argv[3]) : 2;
        id<MTLDevice> d = MTLCreateSystemDefaultDevice(); NSError* e = nil; MTLCompileOptions* o = [MTLCompileOptions new]; o.languageVersion = MTLLanguageVersion3_2;
        id<MTLLibrary> lib = [d newLibraryWithSource:TEXT options:o error:&e]; if (!lib) { printf("%.500s\n", e.localizedDescription.UTF8String); return 1; }
        const auto pipe = [&](NSString* n) { return [d newComputePipelineStateWithFunction:[lib newFunctionWithName:n] error:nil]; }; id<MTLComputePipelineState> A = pipe(@"await"), W = pipe(@"work"), T = pipe(@"tell");
        const auto room = [&](size_t n) { id<MTLBuffer> b = [d newBufferWithLength:n options:MTLResourceStorageModeShared]; memset(b.contents, 0, n); return b; };
        id<MTLBuffer> ask = room(size_t(ROUNDS) * LINES * 128), polls = room(ROUNDS * 4), number = room(ROUNDS * 256), in = room(size_t(ROUNDS) * FIELD * 4), out = room(size_t(ROUNDS) * FIELD * 4), answer = room(ROUNDS * 128);
        for (uint32_t r = 0; r < ROUNDS; r++) *(uint32_t*)((uint8_t*)number.contents + r * 256) = r;
        id<MTLSharedEvent> event = [d newSharedEvent]; double enc = now(); id<MTLCommandBuffer> last = nil;
        if (way == 1) {
            id<MTL4CommandQueue> q = [d newMTL4CommandQueue]; id<MTL4CommandAllocator> al = [d newCommandAllocator]; id<MTL4CommandBuffer> c = [d newCommandBuffer]; MTLResidencySetDescriptor* rd = [MTLResidencySetDescriptor new]; id<MTLResidencySet> set = [d newResidencySetWithDescriptor:rd error:&e];
            for (id<MTLBuffer> b : {ask, polls, number, in, out, answer}) [set addAllocation:b]; [set commit]; [q addResidencySet:set];
            MTL4ArgumentTableDescriptor* td = [MTL4ArgumentTableDescriptor new]; td.maxBufferBindCount = 6; id<MTL4ArgumentTable> t = [d newArgumentTableWithDescriptor:td error:&e];
            [t setAddress:ask.gpuAddress atIndex:0]; [t setAddress:polls.gpuAddress atIndex:1]; [t setAddress:in.gpuAddress atIndex:3]; [t setAddress:out.gpuAddress atIndex:4]; [t setAddress:answer.gpuAddress atIndex:5];
            [c beginCommandBufferWithAllocator:al]; id<MTL4ComputeCommandEncoder> x = [c computeCommandEncoder]; [x setArgumentTable:t];
            const auto wall = [&](MTL4VisibilityOptions v) { [x barrierAfterEncoderStages:MTLStageDispatch beforeEncoderStages:MTLStageDispatch visibilityOptions:v]; };
            const MTL4VisibilityOptions full = kind == 0 ? MTL4VisibilityOptionNone : kind == 1 ? MTL4VisibilityOptionDevice : kind == 2 ? MTL4VisibilityOptionResourceAlias : MTL4VisibilityOptionDevice | MTL4VisibilityOptionResourceAlias;
            for (uint32_t r = 0; r < ROUNDS; r++) {
                [t setAddress:number.gpuAddress + r * 256 atIndex:2];
                [x setComputePipelineState:A]; [x dispatchThreads:MTLSizeMake(1, 1, 1) threadsPerThreadgroup:MTLSizeMake(1, 1, 1)]; wall(MTL4VisibilityOptionDevice);
                [x setComputePipelineState:W]; [x dispatchThreads:MTLSizeMake(FIELD, 1, 1) threadsPerThreadgroup:MTLSizeMake(256, 1, 1)]; wall(full);
                [x setComputePipelineState:T]; [x dispatchThreads:MTLSizeMake(1, 1, 1) threadsPerThreadgroup:MTLSizeMake(1, 1, 1)]; wall(full);
            }
            [x endEncoding]; [c endCommandBuffer]; enc = now() - enc; [q commit:&c count:1]; [q signalEvent:event value:1000000];
        } else {
            id<MTLCommandQueue> q = [d newCommandQueueWithMaxCommandBufferCount:1024];
            for (uint32_t r = 0; r < ROUNDS; r++) {
                id<MTLCommandBuffer> c = [q commandBufferWithUnretainedReferences]; id<MTLComputeCommandEncoder> x = [c computeCommandEncoder]; [x setBuffer:ask offset:0 atIndex:0]; [x setBuffer:polls offset:0 atIndex:1]; [x setBuffer:number offset:r * 256 atIndex:2]; [x setBuffer:in offset:0 atIndex:3]; [x setBuffer:out offset:0 atIndex:4]; [x setBuffer:answer offset:0 atIndex:5];
                [x setComputePipelineState:A]; [x dispatchThreads:MTLSizeMake(1, 1, 1) threadsPerThreadgroup:MTLSizeMake(1, 1, 1)];
                [x setComputePipelineState:W]; [x dispatchThreads:MTLSizeMake(FIELD, 1, 1) threadsPerThreadgroup:MTLSizeMake(256, 1, 1)];
                [x setComputePipelineState:T]; [x dispatchThreads:MTLSizeMake(1, 1, 1) threadsPerThreadgroup:MTLSizeMake(1, 1, 1)];
                [x endEncoding]; if (way == 3) [c encodeSignalEvent:event value:r + 1]; [c commit]; last = c;
            }
            enc = now() - enc;
        }
        auto* K = static_cast<volatile uint32_t*>(ask.contents); auto* I = static_cast<uint32_t*>(in.contents); auto* O = static_cast<volatile uint32_t*>(out.contents); auto* B = static_cast<volatile uint32_t*>(answer.contents);
        std::vector<double> t; size_t wrong = 0; bool lost = false; const double begin = now();
        for (uint32_t r = 0; r < ROUNDS && !lost; r++) {
            for (const double w = now(); now() - w < gap;) {}
            const double a = now();
            for (uint32_t i = 0; i < FIELD; i++) I[r * FIELD + i] = i * 7 + r;
            std::atomic_thread_fence(std::memory_order_seq_cst);
            for (uint32_t l = 0; l < LINES; l++) K[(size_t(r) * LINES + l) * 32] = r + 1;
            while (B[r * 32] != r + 1) if (now() - a > 1) { lost = true; break; }
            std::atomic_thread_fence(std::memory_order_seq_cst);
            t.push_back(now() - a);
            for (uint32_t i = 0; i < FIELD; i++) wrong += O[r * FIELD + i] != (i * 7 + r) * 3 + 1;
        }
        const double all = now() - begin; auto* p = static_cast<uint32_t*>(polls.contents); std::vector<uint32_t> k(p, p + ROUNDS); std::sort(k.begin(), k.end()); const size_t n = t.size(); std::sort(t.begin(), t.end());
        printf("way %d kind %d gap %3.0f us: %zu rounds%s, round trip median %.1f us, 10%% %.1f, 90%% %.1f, worst %.1f; %zu results were not there yet; orders %.2f ms, all %.1f ms; polls %u\n", way, kind, gap * 1e6, n, lost ? " LOST" : "", t[n / 2] * 1e6, t[n / 10] * 1e6, t[n * 9 / 10] * 1e6, t.back() * 1e6, wrong, enc * 1e3, all * 1e3, k[ROUNDS / 2]);
        if (way == 1) [event waitUntilSignaledValue:1000000 timeoutMS:3000]; else [last waitUntilCompleted];
    }
}
