// eye P FILE: the 27 layers of the encoder on the neural engine. FILE: x0 [P][1152], cos, sin [P][72], expected x [P][1152], all FP32
#include "net.hpp"
#import <CoreML/CoreML.h>
#import <CoreVideo/CoreVideo.h>
#import <Accelerate/Accelerate.h>
#import <Foundation/Foundation.h>
#include <arm_neon.h>
#include <chrono>
#include <cmath>
#include <cstdio>
#include <fcntl.h>
#include <sys/mman.h>
#include <thread>
using half = __fp16;
static double now() { return std::chrono::duration<double>(std::chrono::steady_clock::now().time_since_epoch()).count(); }
constexpr int D = 1152, F = 4304, H = 16, U = 72;
struct Sheet { CVPixelBufferRef b; half* p; size_t stride; int rows, cols; MLMultiArray* v; half* row(int r) const { return p + size_t(r) * stride; } };
static Sheet sheet(int rows, int cols) {
    CVPixelBufferRef b = nullptr; CVPixelBufferCreate(nullptr, size_t(cols), size_t(rows), kCVPixelFormatType_OneComponent16Half, (__bridge CFDictionaryRef) @{(id)kCVPixelBufferIOSurfacePropertiesKey : @{}}, &b);
    if (!b) { puts("no memory"); exit(1); } CVPixelBufferLockBaseAddress(b, 0);
    return {b, (half*)CVPixelBufferGetBaseAddress(b), CVPixelBufferGetBytesPerRow(b) / 2, rows, cols, [[MLMultiArray alloc] initWithPixelBuffer:b shape:@[ @1, @1, @(rows), @(cols) ]]}; }
static const uint8_t* raw; static NSDictionary* dir;
static std::vector<float> tensor(NSString* n) { NSDictionary* x = dir[[@"model.visual." stringByAppendingString:n]]; const uint16_t* p = (const uint16_t*)(raw + [x[@"at"] longLongValue]); std::vector<float> o([x[@"bytes"] longLongValue] / 2); uint32_t* u = (uint32_t*)o.data(); for (size_t i = 0; i < o.size(); i++) u[i] = uint32_t(p[i]) << 16; return o; }
template <class Fn> static void each(int n, Fn&& f) { dispatch_apply(size_t(n), dispatch_get_global_queue(QOS_CLASS_USER_INTERACTIVE, 0), ^(size_t i) { f(int(i)); }); }
static MLModel* load(const Net& n, const char* name) {
    double t = now(); const std::string s = n.text(); NSError* e = nil; MLModelAsset* a = [MLModelAsset modelAssetWithSpecificationData:[NSData dataWithBytes:s.data() length:s.size()] error:&e]; if (!a) { NSLog(@"%@", e); exit(1); }
    MLModelConfiguration* c = [MLModelConfiguration new]; c.computeUnits = getenv("GPU") ? MLComputeUnitsCPUAndGPU : MLComputeUnitsCPUAndNeuralEngine; __block MLModel* m = nil; dispatch_semaphore_t w = dispatch_semaphore_create(0);
    [MLModel loadModelAsset:a configuration:c completionHandler:^(MLModel* x, NSError* e) { m = x; if (!x) fprintf(stderr, "%s: %s\n", name, e.description.UTF8String); dispatch_semaphore_signal(w); }]; dispatch_semaphore_wait(w, DISPATCH_TIME_FOREVER); if (!m) exit(1); double loaded = now() - t;
    __block std::string where; [MLComputePlan loadModelAsset:a configuration:c completionHandler:^(MLComputePlan* p, NSError*) { for (MLModelStructureProgramOperation* o in p.modelStructure.program.functions[@"main"].block.operations) { MLComputePlanDeviceUsage* u = [p computeDeviceUsageForMLProgramOperation:o]; if (u && ![o.operatorName containsString:@"const"]) where += [u.preferredComputeDevice isKindOfClass:MLNeuralEngineComputeDevice.class] ? 'N' : [u.preferredComputeDevice isKindOfClass:MLGPUComputeDevice.class] ? 'G' : 'C'; } dispatch_semaphore_signal(w); }]; dispatch_semaphore_wait(w, DISPATCH_TIME_FOREVER);
    printf("%s: loaded in %.3f s, computed by %s\n", name, loaded, where.c_str()); return m; }
static void run(MLModel* m, NSDictionary* in, const Sheet& y) {
    @autoreleasepool { NSError* e = nil; MLPredictionOptions* o = [MLPredictionOptions new]; o.outputBackings = @{@"y" : y.v}; auto f = [[MLDictionaryFeatureProvider alloc] initWithDictionary:in error:&e]; auto g = [m predictionFromFeatures:f options:o error:&e]; if (!g) { NSLog(@"%@", e); exit(1); } if ([g featureValueForName:@"y"].multiArrayValue != y.v) puts("copied"); } }
int main(int c, char** a) { setenv("CFLOG_FORCE_DISABLE_STDERR", "YES", 1); @autoreleasepool {
    const int P = atoi(a[1]), chunks = c > 3 ? atoi(a[3]) : 1; const std::string S = "$S/t/eye/";
    dir = [NSJSONSerialization JSONObjectWithData:[NSData dataWithContentsOfFile:@((S + "eye.bin.json").c_str())] options:0 error:nil]; const int fd = open((S + "eye.bin").c_str(), O_RDONLY); raw = (const uint8_t*)mmap(nullptr, 893142496, PROT_READ, MAP_PRIVATE, fd, 0);
    std::vector<float> x(size_t(P) * D), cs(size_t(P) * U), sn(cs), want(x); FILE* f = fopen(a[2], "rb"); fread(x.data(), 4, x.size(), f); fread(cs.data(), 4, cs.size(), f); fread(sn.data(), 4, sn.size(), f); fread(want.data(), 4, want.size(), f); fclose(f);
    Net n; { // attention
        const Net::Shape X{1, 1, P, D}, Q{1, H, P, U}, B{1, 1, 1, D}, W{1, 1, D, D};
        n.in("x", X); for (auto i : {"wq", "wk", "wv", "wo"}) n.in(i, W); for (auto i : {"bq", "bk", "bv"}) n.in(i, B); n.in("cs", {1, 1, P, U}); n.in("sn", {1, 1, P, U});
        const auto no = n.flag(false), yes = n.flag(true), to = n.wholes({1, P, H, U}), turn = n.wholes({0, 2, 1, 3}), last = n.whole(-1), two = n.whole(2), minus = n.half(-1), back = n.wholes({1, 1, P, D});
        for (std::string i : {"q", "k", "v"}) {
            n.one("matmul", {{"x", {"x"}}, {"y", {"w" + i}}, {"transpose_x", {no}}, {"transpose_y", {no}}}, i + "1", X); n.one("add", {{"x", {i + "1"}}, {"y", {"b" + i}}}, i + "2", X);
            n.one("reshape", {{"x", {i + "2"}}, {"shape", {to}}}, i + "3", {1, P, H, U}); n.one("transpose", {{"x", {i + "3"}}, {"perm", {turn}}}, i + "4", Q);
            if (i == "v") break;
            n.op("split", {{"x", {i + "4"}}, {"num_splits", {two}}, {"axis", {last}}}, {{i + "5", {1, H, P, U / 2}}, {i + "6", {1, H, P, U / 2}}});
            n.one("mul", {{"x", {i + "6"}}, {"y", {minus}}}, i + "7", {1, H, P, U / 2}); n.one("concat", {{"values", {i + "7", i + "5"}}, {"axis", {last}}, {"interleave", {no}}}, i + "8", Q);
            n.one("mul", {{"x", {i + "4"}}, {"y", {"cs"}}}, i + "9", Q); n.one("mul", {{"x", {i + "8"}}, {"y", {"sn"}}}, i + "a", Q); n.one("add", {{"x", {i + "9"}}, {"y", {i + "a"}}}, i + "b", Q);
        }
        std::vector<std::string> all; const int G = P / chunks; const auto axis = n.whole(2);
        if (chunks > 1) { std::vector<std::pair<std::string, Net::Shape>> o; for (int i = 0; i < chunks; i++) o.push_back({"g" + std::to_string(i), {1, H, G, U}}); n.op("split", {{"x", {"qb"}}, {"num_splits", {n.whole(chunks)}}, {"axis", {axis}}}, o); }
        for (int i = 0; i < chunks; i++) { const std::string k = std::to_string(i), q = chunks > 1 ? "g" + k : "qb";
            n.one("matmul", {{"x", {q}}, {"y", {"kb"}}, {"transpose_x", {no}}, {"transpose_y", {yes}}}, "s" + k, {1, H, G, P}); n.one("softmax", {{"x", {"s" + k}}, {"axis", {last}}}, "p" + k, {1, H, G, P});
            all.push_back(n.one("matmul", {{"x", {"p" + k}}, {"y", {"v4"}}, {"transpose_x", {no}}, {"transpose_y", {no}}}, "h" + k, {1, H, G, U})); }
        if (chunks > 1) n.one("concat", {{"values", all}, {"axis", {axis}}, {"interleave", {no}}}, "h", Q);
        n.one("transpose", {{"x", {chunks > 1 ? "h" : "h0"}}, {"perm", {turn}}}, "t", {1, P, H, U}); n.one("reshape", {{"x", {"t"}}, {"shape", {back}}}, "f", X);
        n.one("matmul", {{"x", {"f"}}, {"y", {"wo"}}, {"transpose_x", {no}}, {"transpose_y", {no}}}, "y", X); n.out("y"); }
    Net o; { const auto no = o.flag(false); o.in("x", {1, 1, P, D}); o.in("w1", {1, 1, D, F}); o.in("b1", {1, 1, 1, F}); o.in("w2", {1, 1, F, D});
        o.one("matmul", {{"x", {"x"}}, {"y", {"w1"}}, {"transpose_x", {no}}, {"transpose_y", {no}}}, "a", {1, 1, P, F}); o.one("add", {{"x", {"a"}}, {"y", {"b1"}}}, "b", {1, 1, P, F}); o.one("gelu", {{"x", {"b"}}, {"mode", {o.word("TANH_APPROXIMATION")}}}, "g", {1, 1, P, F});
        o.one("matmul", {{"x", {"g"}}, {"y", {"w2"}}, {"transpose_x", {no}}, {"transpose_y", {no}}}, "y", {1, 1, P, D}); o.out("y"); }
    MLModel *look = load(n, "look"), *think = load(o, "think");
    Sheet X = sheet(P, D), Y = sheet(P, D), wq = sheet(D, D), wk = sheet(D, D), wv = sheet(D, D), wo = sheet(D, D), bq = sheet(1, D), bk = sheet(1, D), bv = sheet(1, D), C = sheet(P, U), Z = sheet(P, U), w1 = sheet(D, F), b1 = sheet(1, F), w2 = sheet(F, D);
    for (int r = 0; r < P; r++) for (int d = 0; d < U; d++) C.row(r)[d] = half(cs[size_t(r * U + d)]), Z.row(r)[d] = half(sn[size_t(r * U + d)]);
    const auto put = [&](const Sheet& s, const float* w, float by) { each((s.rows + 31) / 32, [&](int b) { for (int i = b * 32; i < std::min(s.rows, b * 32 + 32); i++) for (int j = 0; j < s.cols; j++) s.row(i)[j] = half(w[size_t(j) * size_t(s.rows) + size_t(i)] * by); }); }; // transposed: the file has [out][in]
    const auto line = [&](const Sheet& s, const float* b, float by) { for (int j = 0; j < s.cols; j++) s.p[j] = half(b[j] * by); };
    float top = 0; const auto norm = [&](const std::vector<float>& w, const std::vector<float>& b) { each(P / 32, [&](int g) { for (int r = g * 32; r < g * 32 + 32; r++) { const float* v = &x[size_t(r) * D]; float m = 0, q = 0; for (int d = 0; d < D; d++) m += v[d]; m /= D; for (int d = 0; d < D; d++) q += (v[d] - m) * (v[d] - m); q = 1 / std::sqrt(q / D + 1e-6f); half* t = X.row(r); for (int d = 0; d < D; d++) t[d] = half((v[d] - m) * q * w[size_t(d)] + b[size_t(d)]); } }); };
    const auto join = [&](const std::vector<float>& b) { each(P / 32, [&](int g) { for (int r = g * 32; r < g * 32 + 32; r++) { float* v = &x[size_t(r) * D]; const half* t = Y.row(r); for (int d = 0; d < D; d++) v[d] += float(t[d]) + b[size_t(d)]; } }); };
    const float by = 1 / std::sqrt(72.f); double tw = 0, tl = 0, tt = 0, tn = 0; const std::vector<float> x0 = x;
    for (int round = 0; round < 2; round++) { x = x0; tw = tl = tt = tn = 0; 
        for (int l = 0; l < 27; l++) @autoreleasepool { NSString* const b = [NSString stringWithFormat:@"blocks.%d.", l]; const auto T = [&](NSString* s) { return tensor([b stringByAppendingString:s]); };
            double t = now(); auto q = T(@"attn.qkv.weight"), qb = T(@"attn.qkv.bias"), pw = T(@"attn.proj.weight"), pb = T(@"attn.proj.bias"), n1 = T(@"norm1.weight"), m1 = T(@"norm1.bias"), n2 = T(@"norm2.weight"), m2 = T(@"norm2.bias"), f1 = T(@"mlp.linear_fc1.weight"), g1 = T(@"mlp.linear_fc1.bias"), f2 = T(@"mlp.linear_fc2.weight"), g2 = T(@"mlp.linear_fc2.bias");
            put(wq, q.data(), by); put(wk, &q[size_t(D) * D], 1); put(wv, &q[size_t(2 * D) * D], 1); put(wo, pw.data(), 1); line(bq, qb.data(), by); line(bk, &qb[D], 1); line(bv, &qb[2 * D], 1); put(w1, f1.data(), 1); line(b1, g1.data(), 1); put(w2, f2.data(), 1); tw += now() - t;
            t = now(); norm(n1, m1); tn += now() - t; t = now(); run(look, @{@"x" : X.v, @"wq" : wq.v, @"wk" : wk.v, @"wv" : wv.v, @"wo" : wo.v, @"bq" : bq.v, @"bk" : bk.v, @"bv" : bv.v, @"cs" : C.v, @"sn" : Z.v}, Y); tl += now() - t;
            t = now(); join(pb); norm(n2, m2); tn += now() - t; t = now(); run(think, @{@"x" : X.v, @"w1" : w1.v, @"b1" : b1.v, @"w2" : w2.v}, Y); tt += now() - t; t = now(); join(g2); tn += now() - t;
        } 
        double e = 0, s = 0; for (size_t i = 0; i < x.size(); i++) e += (x[i] - want[i]) * (x[i] - want[i]), s += want[i] * want[i], top = std::max(top, std::fabs(x[i]));
        printf("weights %.3f s, attention %.3f, two layers %.3f, processor %.3f. Error %.5f, largest %.1f\n", tw, tl, tt, tn, std::sqrt(e / s), top); FILE* o = fopen("out.bin", "wb"); fwrite(x.data(), 4, x.size(), o); fclose(o); }
} }
