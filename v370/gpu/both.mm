// both.mm: how much do processor and GPU read from memory, alone and at the same time? both THREADS GPU(0/1) SECONDS
#import <Metal/Metal.h>
#include <arm_neon.h>
#include <atomic>
#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <pthread.h>
#include <sys/mman.h>
#include <thread>
#include <vector>
static double now() { return std::chrono::duration<double>(std::chrono::steady_clock::now().time_since_epoch()).count(); }
int main(int argc, char** argv) {
    @autoreleasepool {
        const int threads = atoi(argv[1]), gpu = atoi(argv[2]); const double secs = atof(argv[3]);
        id<MTLDevice> d = MTLCreateSystemDefaultDevice(); NSError* e = nil;
        NSString* text = @"#include <metal_stdlib>\nusing namespace metal; kernel void add(device const uint4* p [[buffer(0)]], device uint4* out [[buffer(1)]], uint i [[thread_position_in_grid]]) { uint4 s = 0; device const uint4* q = p + size_t(i) * 1024; for (uint k = 0; k < 1024; k++) s += q[k]; if (all(s == 77u)) out[0] = s; }";
        id<MTLLibrary> lib = [d newLibraryWithSource:text options:nil error:&e]; if (!lib) { puts(e.localizedDescription.UTF8String); return 1; }
        id<MTLComputePipelineState> f = [d newComputePipelineStateWithFunction:[lib newFunctionWithName:@"add"] error:&e]; id<MTLCommandQueue> q = [d newCommandQueue];
        const size_t n = size_t(1) << 30;
        const auto fresh = [&] { auto* p = (uint32_t*)mmap(nullptr, n, PROT_READ | PROT_WRITE, MAP_ANON | MAP_PRIVATE, -1, 0); for (size_t i = 0; i < n / 4; i++) p[i] = uint32_t(i * 2654435761u); return p; };
        uint32_t *a = fresh(), *b = fresh();
        id<MTLBuffer> B = [d newBufferWithBytesNoCopy:b length:n options:MTLResourceStorageModeShared deallocator:nil], O = [d newBufferWithLength:4096 options:0];
        std::atomic<bool> stop{false}, go{false}; std::atomic<uint64_t> read{0}; std::atomic<uint32_t> junk{0}; std::vector<std::thread> t; std::atomic<size_t> next{0};
        for (int i = 0; i < threads; i++) t.emplace_back([&] {
            pthread_set_qos_class_self_np(QOS_CLASS_USER_INTERACTIVE, 0);
            while (!go) {}
            constexpr size_t PART = 1 << 20; uint32x4_t s = vdupq_n_u32(0); uint64_t mine = 0;
            while (!stop) { const uint32_t* p = a + (next++ % (n / PART)) * (PART / 4); for (size_t k = 0; k < PART / 4; k += 32) { for (int j = 0; j < 8; j++) s = vaddq_u32(s, vld1q_u32(p + k + 4 * j)); } mine += PART; }
            read += mine; junk += vaddvq_u32(s); });
        uint64_t done = 0; double from = now(), last = 0, first = 0; go = true;
        if (gpu) {
            std::vector<id<MTLCommandBuffer>> v; dispatch_semaphore_t room = dispatch_semaphore_create(3); __block std::atomic<uint64_t>* total = new std::atomic<uint64_t>(0); std::atomic<uint64_t>* T = total;
            while (now() - from < secs) { dispatch_semaphore_wait(room, DISPATCH_TIME_FOREVER); id<MTLCommandBuffer> c = [q commandBuffer]; id<MTLComputeCommandEncoder> x = [c computeCommandEncoder]; [x setComputePipelineState:f]; [x setBuffer:B offset:0 atIndex:0]; [x setBuffer:O offset:0 atIndex:1]; [x dispatchThreads:MTLSizeMake(n / 16384, 1, 1) threadsPerThreadgroup:MTLSizeMake(64, 1, 1)]; [x endEncoding]; [c addCompletedHandler:^(id<MTLCommandBuffer>) { *T += n; dispatch_semaphore_signal(room); }]; [c commit]; v.push_back(c); }
            for (auto c : v) [c waitUntilCompleted];
            first = v[0].GPUStartTime; last = v.back().GPUEndTime; done = *T;
        } else std::this_thread::sleep_for(std::chrono::duration<double>(secs));
        const double end = now(); stop = true; for (auto& x : t) x.join();
        const double G = gpu ? done / (last - first) / 1e9 : 0, C = read / (end - from) / 1e9;
        printf("%2d threads%s: processor %.1f GB/s, GPU %.1f, together %.1f\n", threads, gpu ? " + GPU" : "      ", C, G, C + G);
    }
}
