// How fast can the GPU read memory at all? wide GIGABYTES
#import <Foundation/Foundation.h>
#import <Metal/Metal.h>
#include <algorithm>
#include <cstdio>
#include <cstdlib>
#include <sys/mman.h>
#include <vector>
int main(int, char** v) { @autoreleasepool {
    id<MTLDevice> d = MTLCreateSystemDefaultDevice(); NSError* e = nil; const size_t n = size_t(atof(v[1]) * 1e9) / 16384 * 16384;
    NSString* text = @"#include <metal_stdlib>\nusing namespace metal; kernel void add(device const uint4* p [[buffer(0)]], device uint4* out [[buffer(1)]], uint i [[thread_position_in_grid]]) { uint4 s = 0; device const uint4* q = p + size_t(i) * 1024; for (int k = 0; k < 1024; k += 8) s += (q[k] ^ q[k + 1]) + (q[k + 2] ^ q[k + 3]) + (q[k + 4] ^ q[k + 5]) + (q[k + 6] ^ q[k + 7]); if (all(s == 12345)) out[0] = s; }";
    id<MTLLibrary> lib = [d newLibraryWithSource:text options:nil error:&e]; if (!lib) { puts(e.localizedDescription.UTF8String); return 1; } id<MTLComputePipelineState> f = [d newComputePipelineStateWithFunction:[lib newFunctionWithName:@"add"] error:&e];
    auto* p = (uint32_t*)mmap(nullptr, n, PROT_READ | PROT_WRITE, MAP_ANON | MAP_PRIVATE, -1, 0); for (size_t i = 0; i < n / 4; i++) p[i] = uint32_t(i * 2654435761u);
    id<MTLBuffer> b = [d newBufferWithBytesNoCopy:p length:n options:MTLResourceStorageModeShared deallocator:nil], o = [d newBufferWithLength:4096 options:0]; id<MTLCommandQueue> q = [d newCommandQueue]; std::vector<double> t;
    for (int k = 0; k < 60; k++) { id<MTLCommandBuffer> c = [q commandBuffer]; id<MTLComputeCommandEncoder> x = [c computeCommandEncoder]; [x setComputePipelineState:f]; [x setBuffer:b offset:0 atIndex:0]; [x setBuffer:o offset:0 atIndex:1]; [x dispatchThreads:MTLSizeMake(n / 16384, 1, 1) threadsPerThreadgroup:MTLSizeMake(32, 1, 1)]; [x endEncoding]; [c commit]; [c waitUntilCompleted]; t.push_back(c.GPUEndTime - c.GPUStartTime); }
    std::sort(t.begin(), t.end()); printf("the GPU reads %.1f GB/s (median), best %.1f\n", n / t[30] / 1e9, n / t[0] / 1e9); } }
