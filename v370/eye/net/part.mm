// part P G MODE [H]: which part of the attention takes the time? G queries at once. MODE: 1 q k, 2 + softmax, 3 + v, 4: only softmax and v on scores
#include "net.hpp"
#define main other
#include "eye.mm"
#undef main
int main(int c, char** a) { setenv("CFLOG_FORCE_DISABLE_STDERR", "YES", 1); @autoreleasepool {
    const int P = atoi(a[1]), G = atoi(a[2]), mode = atoi(a[3]), heads = c > 4 ? atoi(a[4]) : 16, extra = c > 5 ? atoi(a[5]) : 0;
    Net n; const auto no = n.flag(false), yes = n.flag(true), last = n.whole(-1); const Net::Shape Q{1, heads, G, U}, K{1, heads, P, U}, Kt{1, heads, U, P}, A{1, heads, G, P};
    n.in("q", Q); const bool turned = extra & 1; n.in("k", turned ? Kt : K); if ((mode == 3 || mode >= 6)) n.in("v", K); std::string s;
    if (mode == 9 || mode == 10) { // the other way round: the keys are the rows
        const Net::Shape B{1, heads, P, G}; const auto ax = n.whole(2); s = n.one("matmul", {{"x", {"k"}}, {"y", {"q"}}, {"transpose_x", {no}}, {"transpose_y", {yes}}}, "s", B);
        s = n.one("softmax", {{"x", {s}}, {"axis", {ax}}}, "p", B); s = n.one("matmul", {{"x", {s}}, {"y", {"v"}}, {"transpose_x", {yes}}, {"transpose_y", {no}}}, "h", Q);
    } else if (mode == 11) { // the softmax over the channels: every head on its own, keys as channels
        std::vector<std::string> all; const auto hs = n.whole(heads), one = n.whole(1), perm = n.wholes({0, 2, 1, 3}); std::vector<std::pair<std::string, Net::Shape>> qs, ks, vs;
        for (int i = 0; i < heads; i++) { const auto k = std::to_string(i); qs.push_back({"q" + k, {1, 1, G, U}}); ks.push_back({"k" + k, {1, 1, P, U}}); vs.push_back({"v" + k, {1, 1, P, U}}); }
        n.op("split", {{"x", {"q"}}, {"num_splits", {hs}}, {"axis", {one}}}, qs); n.op("split", {{"x", {"k"}}, {"num_splits", {hs}}, {"axis", {one}}}, ks); n.op("split", {{"x", {"v"}}, {"num_splits", {hs}}, {"axis", {one}}}, vs);
        for (int i = 0; i < heads; i++) { const auto k = std::to_string(i); auto t = n.one("matmul", {{"x", {"k" + k}}, {"y", {"q" + k}}, {"transpose_x", {no}}, {"transpose_y", {yes}}}, "s" + k, {1, 1, P, G}); t = n.one("transpose", {{"x", {t}}, {"perm", {perm}}}, "t" + k, {1, P, 1, G}); t = n.one("softmax", {{"x", {t}}, {"axis", {one}}}, "p" + k, {1, P, 1, G}); t = n.one("transpose", {{"x", {t}}, {"perm", {perm}}}, "u" + k, {1, 1, P, G}); all.push_back(n.one("matmul", {{"x", {t}}, {"y", {"v" + k}}, {"transpose_x", {yes}}, {"transpose_y", {no}}}, "h" + k, {1, 1, G, U})); }
        s = n.one("concat", {{"values", all}, {"axis", {one}}, {"interleave", {no}}}, "h", Q);
    } else {
    s = n.one("matmul", {{"x", {"q"}}, {"y", {"k"}}, {"transpose_x", {no}}, {"transpose_y", {turned ? no : yes}}}, "s", A);
    if (mode == 2 || mode == 3) s = n.one("softmax", {{"x", {s}}, {"axis", {last}}}, "p", A);
    if (mode == 5 || mode == 6) s = n.one("exp", {{"x", {s}}}, "p", A);
    if (mode == 7) { const auto ax = n.wholes({3}); const auto top = n.one("reduce_max", {{"x", {s}}, {"axes", {ax}}, {"keep_dims", {yes}}}, "t", {1, heads, G, 1}); s = n.one("sub", {{"x", {s}}, {"y", {top}}}, "u", A); s = n.one("exp", {{"x", {s}}}, "p", A); }
    if (mode == 12 || mode == 13) s = n.one("elu", {{"x", {s}}, {"alpha", {n.half(1)}}}, "p", A);
    if (mode == 13) s = n.one("add", {{"x", {s}}, {"y", {n.half(1)}}}, "p2", A);
    if (mode == 14) { const auto ax = n.wholes({3}); const auto top = n.one("reduce_max", {{"x", {s}}, {"axes", {ax}}, {"keep_dims", {yes}}}, "t", {1, heads, G, 1}); s = n.one("sub", {{"x", {s}}, {"y", {top}}}, "u", A); s = n.one("elu", {{"x", {s}}, {"alpha", {n.half(1)}}}, "p", A); s = n.one("add", {{"x", {s}}, {"y", {n.half(1)}}}, "p2", A); }
    if (mode == 15) s = n.one("sigmoid", {{"x", {s}}}, "p", A);
    if (mode == 16) { s = n.one("mul", {{"x", {s}}, {"y", {n.half(1 / 16.f)}}}, "p0", A); s = n.one("add", {{"x", {s}}, {"y", {n.half(1)}}}, "p", A); s = n.one("relu", {{"x", {s}}}, "p1", A); for (int i = 0; i < 4; i++) s = n.one("mul", {{"x", {s}}, {"y", {s}}}, "z" + std::to_string(i), A); }
    if (mode == 17) s = n.one("sqrt", {{"x", {s}}}, "p", A);
    if (mode == 8) s = n.one("relu", {{"x", {s}}}, "p", A);
    // a small result: only the engine's own time counts
    if ((mode == 3 || mode >= 6)) s = n.one("matmul", {{"x", {s}}, {"y", {"v"}}, {"transpose_x", {no}}, {"transpose_y", {no}}}, "h", Q);
    else { const auto ax = n.wholes({3}); s = n.one("reduce_max", {{"x", {s}}, {"axes", {ax}}, {"keep_dims", {yes}}}, "h", {1, heads, G, 1}); }
    }
    n.out(s); MLModel* m = load(n, "part");
    const auto big = [&](const Net::Shape& t) { Sheet s = sheet(t[1] * t[2], t[3]); for (int r = 0; r < s.rows; r++) for (int j = 0; j < s.cols; j++) s.row(r)[j] = half(drand48() - .5); s.v = [[MLMultiArray alloc] initWithPixelBuffer:s.b shape:@[ @(t[0]), @(t[1]), @(t[2]), @(t[3]) ]]; return s; };
    Sheet q = big(Q), k = big(turned ? Kt : K), v = big(K), h = big((mode == 3 || mode >= 6) ? Q : Net::Shape{1, heads, G, 1});
    for (int i = 0; i < 3; i++) { double t = now(); const int times = P / G; for (int j = 0; j < times; j++) @autoreleasepool { NSError* e = nil; MLPredictionOptions* o = [MLPredictionOptions new]; o.outputBackings = @{@"h" : h.v}; auto g = [m predictionFromFeatures:[[MLDictionaryFeatureProvider alloc] initWithDictionary:((mode == 3 || mode >= 6) ? @{@"q" : q.v, @"k" : k.v, @"v" : v.v} : @{@"q" : q.v, @"k" : k.v}) error:&e] options:o error:&e]; if (!g) { NSLog(@"%@", e); return 1; } }
        if (i == 2) printf("P %d G %d heads %d mode %d %s: %.1f ms for all queries, %.0f GMAC/s\n", P, G, heads, mode, turned ? "turned" : "", (now() - t) * 1e3, double(P) * P * heads * U * ((mode == 3 || mode >= 6) ? 2 : 1) / (now() - t) / 1e9); }
} }
