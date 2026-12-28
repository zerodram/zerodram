// What does an operation cost on this GPU? Every thread does ROUNDS turns with 8 independent chains.
#import <Metal/Metal.h>
#include <cstdio>
#include <string>
#include <vector>
struct Op { const char *name, *type, *init, *body; int ops; };
int main() {
    @autoreleasepool {
        id<MTLDevice> d = MTLCreateSystemDefaultDevice();
        id<MTLCommandQueue> q = [d newCommandQueue];
        const std::vector<Op> ops = {
            {"iadd32", "uint", "", "a = a + k;", 1}, {"iadd32 shifted", "uint", "", "a = k + (a << 3);", 1}, {"a + a", "uint", "", "a = (a + a) ^ k;", 1},
            {"and32", "uint", "", "a = (a & k) ; a = a ^ m;", 2}, {"shl const", "uint", "", "a = (a << 5) ^ k;", 1}, {"shr const", "uint", "", "a = (a >> 5) ^ k;", 1},
            {"shr 8 and mask", "uint", "", "a = ((a >> 8) & 0x00FF00FFu) ^ k;", 1},
            {"shl 1", "uint", "", "a = (a << 1) ^ k;", 1}, {"imul32", "uint", "", "a = a * k;", 1}, {"imad32", "uint", "", "a = a * k + m;", 1}, {"imad32 sum", "uint", "", "a = (a ^ m) * k + a;", 1},
            {"imul16", "ushort", "", "a = a * ushort(k);", 1}, {"imad16", "ushort", "", "a = a * ushort(k) + ushort(m);", 1}, {"iadd16", "ushort", "", "a = a + ushort(k);", 1}, {"and16", "ushort", "", "a = (a & ushort(k)); a = a ^ ushort(m);", 2},
            {"shr16 const", "ushort", "", "a = (a >> 5) ^ ushort(k);", 1},
            {"fma32", "float", "", "a = fma(a, fk, fm);", 1}, {"fma32 of halves", "float", "", "a = fma(float(hk), float(hm), a);", 1}, {"fma32 half*float", "float", "", "a = fma(float(hk), fm, a);", 1}, {"fma16", "half", "", "a = fma(a, hk, hm);", 1}, {"fadd32", "float", "", "a = a + fk;", 1},
            {"u8 to float", "uint", "", "a = as_type<uint>(float(a & 255)) ^ k;", 1}, {"u32 to float", "uint", "", "a = as_type<uint>(float(a)) ^ k;", 1}, {"char4 to float4", "uint", "", "{ float4 f = float4(as_type<uchar4>(a)); a = as_type<uint>(f.x + f.y + f.z + f.w); }", 4},
            {"u16 to half", "ushort", "", "a = as_type<ushort>(half(a)) ^ ushort(k);", 1}, {"unpack_unorm4x8", "uint", "", "{ float4 f = unpack_unorm4x8_to_float(a); a = as_type<uint>(f.x + f.y + f.z + f.w); }", 4}, {"unpack to half", "uint", "", "{ half4 f = unpack_unorm4x8_to_half(a); a = as_type<uint>(half2(f.x + f.y, f.z + f.w)); }", 4},
            {"extract_bits", "uint", "", "a = extract_bits(a, 5, 9) ^ k;", 1}, {"insert_bits", "uint", "", "a = insert_bits(a, k, 5, 9);", 1}, {"insert_bits 0", "uint", "", "a = insert_bits(a ^ m, k, 0, 9);", 1}, {"select", "uint", "", "a = (a & 1) ? k : a ^ m;", 1}, {"popcount", "uint", "", "a = popcount(a) ^ k;", 1},
            {"shuffle", "uint", "", "a = simd_shuffle(a, (t + 5) & 31) ^ k;", 1}, {"shuffle var", "uint", "", "a = simd_shuffle(a, a & 31) ^ k;", 1}, {"quad_shuffle", "uint", "", "a = quad_shuffle_xor(a, 1) ^ k;", 1},
            {"fma32 + iadd32", "Two", "", "a.f = fma(a.f, fk, fm); a.u = a.u + k;", 2}, {"fma32 + fma16", "Two", "", "a.f = fma(a.f, fk, fm); a.h = fma(a.h, hk, hm);", 2}, {"fma32 + imad32", "Two", "", "a.f = fma(a.f, fk, fm); a.u = a.u * k + m;", 2},
            {"fma32 + 2 and", "Two", "", "a.f = fma(a.f, fk, fm); a.u = a.u & k; a.u = a.u ^ m;", 3}, {"2 fma32 + 2 and + shr", "Two", "", "a.f = fma(a.f, fk, fm); a.u = a.u & k; a.f = fma(a.f, fk, fm); a.u = (a.u >> 5) ^ m;", 5}};
        std::string src = "#include <metal_stdlib>\nusing namespace metal;\nstruct Two { float f; uint u; half h; };\ntemplate <class T> inline T make(uint i) { return T(i); }\ntemplate <> inline Two make<Two>(uint i) { Two t; t.f = float(i); t.u = i; t.h = half(i & 255); return t; }\ninline uint flat(uint x) { return x; } inline uint flat(ushort x) { return x; } inline uint flat(float x) { return as_type<uint>(x); } inline uint flat(half x) { return as_type<ushort>(x); } inline uint flat(Two x) { return as_type<uint>(x.f) + x.u + as_type<ushort>(x.h); }\n";
        for (size_t i = 0; i < ops.size(); i++) {
            src += "kernel void op" + std::to_string(i) + "(device uint* out [[buffer(0)]], constant uint* c [[buffer(1)]], uint t [[thread_position_in_grid]]) {\n const uint k = c[0], m = c[1], n = c[2]; const float fk = as_type<float>(c[3]), fm = as_type<float>(c[4]); const half hk = half(fk), hm = half(fm); (void)hk; (void)hm; (void)fk; (void)fm; (void)m; (void)k;\n " + ops[i].type + " x[8];\n for (int j = 0; j < 8; j++) x[j] = make<" + ops[i].type + ">(t * 8 + j);\n for (uint r = 0; r < n; r++) {\n";
            for (int u = 0; u < 4; u++)
                for (int j = 0; j < 8; j++) { std::string b = ops[i].body, o; for (size_t p = 0; p < b.size(); p++) { const bool w = b[p] == 'a' && (p == 0 || !isalnum(b[p - 1])) && (p + 1 == b.size() || (!isalnum(b[p + 1]) && b[p + 1] != '_')); if (w) o += "x[" + std::to_string(j) + "]"; else o += b[p]; } src += "  " + o + "\n"; }
            src += " }\n uint s = 0; for (int j = 0; j < 8; j++) s += flat(x[j]); if (s == 12345) out[t] = s;\n}\n";
        }
        NSError* e = nil; MTLCompileOptions* o = [MTLCompileOptions new]; o.mathMode = MTLMathModeSafe;
        id<MTLLibrary> l = [d newLibraryWithSource:@(src.c_str()) options:o error:&e];
        if (!l) return printf("%s\n", e.localizedDescription.UTF8String), 1;
        id<MTLBuffer> out = [d newBufferWithLength:1 << 22 options:0];
        const float fk = .999f, fm = .001f; uint32_t c[5] = {0x7FF7FBFDu, 0x12345677u, 256, 0, 0}; memcpy(c + 3, &fk, 4); memcpy(c + 4, &fm, 4);
        for (size_t i = 0; i < ops.size(); i++) {
            id<MTLComputePipelineState> p = [d newComputePipelineStateWithFunction:[l newFunctionWithName:[NSString stringWithFormat:@"op%zu", i]] error:&e];
            if (!p) { printf("%s: %s\n", ops[i].name, e.localizedDescription.UTF8String); continue; }
            double best = 1; const int threads = 1 << 17;
            for (int round = 0; round < 4; round++) {
                id<MTLCommandBuffer> b = [q commandBuffer]; id<MTLComputeCommandEncoder> x = [b computeCommandEncoder];
                [x setComputePipelineState:p]; [x setBuffer:out offset:0 atIndex:0]; [x setBytes:c length:sizeof c atIndex:1];
                [x dispatchThreads:MTLSizeMake(threads, 1, 1) threadsPerThreadgroup:MTLSizeMake(256, 1, 1)]; [x endEncoding]; [b commit]; [b waitUntilCompleted];
                best = fmin(best, b.GPUEndTime - b.GPUStartTime);
            }
            printf("%-24s %6.2f G/s, %5.1f per core and cycle at 1.47 GHz\n", ops[i].name, 1e-9 * threads * 32. * c[2] * ops[i].ops / best, 1e-9 * threads * 32. * c[2] * ops[i].ops / best / 8 / 1.47);
        }
    }
}
