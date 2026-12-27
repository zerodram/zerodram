class F:
    def __init__(s, p): s.p = p; s.t = open(p).read()
    def ch(s, a, b, n=1):
        assert s.t.count(a) == n, (s.p, s.t.count(a), a[:120]); s.t = s.t.replace(a, b)
    def w(s): open(s.p, 'w').write(s.t)
f = F('src/neural.hpp')
f.ch('''        int rows = 0, columns = 0;
        void* own = nullptr;''','''        int rows = 0, columns = 0;
        void* own = nullptr;
        bool bytes = false; // whole numbers from -128 to 127 in place of half precision''')
f.ch('''    virtual const char* sheet(int rows, int columns, Sheet& o) = 0;''','''    virtual const char* sheet(int rows, int columns, bool bytes, Sheet& o) = 0;''')
f.w()
f = F('src/neural.mm')
f.ch('enum Type { BOOL = 1, STRING = 2, HALF = 10 };','enum Type { BOOL = 1, STRING = 2, HALF = 10, BYTE = 21 };')
f.ch('''std::string halves(Shape s) { return part(2, tensor(HALF, {1, s[0], s[1], s[2]})); }''','''std::string of(Type t, Shape s) { return part(2, tensor(t, {1, s[0], s[1], s[2]})); }
std::string halves(Shape s) { return of(HALF, s); }''')
f.ch('std::string write(Shape x, Shape w, Shape y) {','std::string write(Shape x, Shape w, Shape y, bool bytes) {')
f.ch('''    const auto feature = [](const char* name, Shape s) {''','''    const auto feature = [](const char* name, Shape s, int type = 65552) {''')
f.ch('number(2, 65552)));','number(2, uint64_t(type))));')
f.ch('''                      product = part(3, part(1, "matmul") + input("x", "x") + input("y", "w") +''','''                      wide = !bytes ? std::string() : part(3, part(1, "const") + part(3, part(1, "by") + part(2, tensor(HALF, {}))) + name("by") + item(5, "val", part(2, tensor(HALF, {})) + part(3, part(1, part(7, part(1, std::string("\\x00\\x24", 2))))))) + // 1/64
                             part(3, part(1, "dequantize") + input("input", "w") + input("scale", "by") + part(3, part(1, "wide") + halves(w)) + name("wide")),
                      product = part(3, part(1, "matmul") + input("x", "x") + input("y", bytes ? "wide" : "w") +''')
f.ch('''part(1, feature("w", w)) +''','''part(1, feature("w", w, bytes ? 0x20000 | 8 : 65552)) +''')
f.ch('''part(1, part(1, "w") + halves(w)) + part(2, "CoreML8") +
                                 item(3, "CoreML8", part(2, "y") + no + product);
    return number(1, 9)''','''part(1, part(1, "w") + of(bytes ? BYTE : HALF, w)) + part(2, bytes ? "CoreML9" : "CoreML8") +
                                 item(3, bytes ? "CoreML9" : "CoreML8", part(2, "y") + no + wide + product);
    return number(1, bytes ? 10 : 9)''')
f.ch('const char* sheet(int rows, int columns, Sheet& o) override {','const char* sheet(int rows, int columns, bool bytes, Sheet& o) override {')
f.ch('size_t(rows), kCVPixelFormatType_OneComponent16Half,','size_t(rows), bytes ? kCVPixelFormatType_OneComponent8 : kCVPixelFormatType_OneComponent16Half,')
f.ch('o = {CVPixelBufferGetBaseAddress(b), CVPixelBufferGetBytesPerRow(b) / 2, rows, columns, r};','o = {CVPixelBufferGetBaseAddress(b), CVPixelBufferGetBytesPerRow(b) / (bytes ? 1 : 2), rows, columns, r, bytes};')
f.ch('program({x.rows, x.columns, w.columns, parts});','program({x.rows, x.columns, w.columns, parts, w.bytes});')
f.ch('using Key = std::array<int, 4>; // rows, inputs and columns, parts','using Key = std::array<int, 5>; // rows, inputs and columns, parts, bytes')
f.ch('const auto [rows, inputs, columns, parts] = k;','const auto [rows, inputs, columns, parts, bytes] = k;')
f.ch('{parts, rows / parts, columns});','{parts, rows / parts, columns}, bytes);')
f.ch('''        if (asset) {
            [MLModel loadModelAsset''','''        if (bytes) {
            NSURL* const at = [NSURL fileURLWithPath:[NSTemporaryDirectory() stringByAppendingPathComponent:[NSUUID.UUID.UUIDString stringByAppendingString:@".mlmodel"]]];
            [[NSData dataWithBytes:text.data() length:text.size()] writeToURL:at atomically:YES];
            NSURL* const made = [MLModel compileModelAtURL:at error:&e];
            model = made ? [MLModel modelWithContentsOfURL:made configuration:c error:&e] : nil;
            [NSFileManager.defaultManager removeItemAtURL:at error:nil];
            if (made) [NSFileManager.defaultManager removeItemAtURL:made error:nil];
            return programs[k] = model;
        }
        if (asset) {
            [MLModel loadModelAsset''')
f.w()
f = F('src/bridge.hpp')
f.ch('const Sheet& sheet(int role, int index, int high, int wide) {','const Sheet& sheet(int role, int index, int high, int wide, bool bytes = false) {')
f.ch('engine->sheet(high, wide, s)) stop(e);','engine->sheet(high, wide, bytes, s)) stop(e);')
f.ch('''    std::vector<const Sheet*> x; // the inputs of the experts''','''    // The unfolded panel of a in bytes. Columns with larger numbers get a factor, which this leaves in `by`.
    template <class To> static void bytes(const Arena& a, int k, float* by, To&& to) {
        int most[R] = {};
        for (int c = 0; c < R; c += 4) {
            int16x8_t v = vdupq_n_s16(0);
            for (int g = 0; g < k / 4; g++) {
                const int8x16_t u = vabsq_s8(vld1q_s8(a.panel + 128 * g + 4 * c));
                v = vmaxq_s16(v, vreinterpretq_s16_u16(vpaddlq_u8(vreinterpretq_u8_s8(u)))); // not exact, for a trial
            }
            (void)v;
            for (int j = 0; j < 4; j++) most[c + j] = 127;
        }
        for (int i = 0; i < a.two; i++)
            for (int c = 0; c < R; c++)
                for (int j = 0; j < 4; j++) most[c] = std::max(most[c], std::abs(a.panel[128 * a.list[i] + 4 * c + j] + 128 * a.second[size_t(i) * 128 + size_t(4 * c + j)]));
        bool wide = false;
        for (int c = 0; c < R; c++) by[c] = 127.f / float(most[c]), wide |= most[c] > 127;
        const auto group = [&](int g, const int8_t* more) {
            int8_t* o[4];
            for (int j = 0; j < 4; j++) to(4 * g + j, o[j]);
            const int8x16x4_t v = vld4q_s8(a.panel + 128 * g), w = vld4q_s8(a.panel + 128 * g + 64);
            if (!wide) {
                for (int j = 0; j < 4; j++) __asm__("stnp %q1, %q2, [%0]" : : "r"(o[j]), "w"(v.val[j]), "w"(w.val[j]) : "memory");
                return;
            }
            const int8x16x4_t t = more ? vld4q_s8(more) : v, u = more ? vld4q_s8(more + 64) : v;
            for (int j = 0; j < 4; j++) {
                int8x16_t out[2];
                for (int h = 0; h < 2; h++) {
                    const int8x16_t x = h ? w.val[j] : v.val[j], y = h ? u.val[j] : t.val[j];
                    int16x8_t lo = vmovl_s8(vget_low_s8(x)), hi = vmovl_high_s8(x);
                    if (more) lo = vaddq_s16(lo, vshll_n_s8(vget_low_s8(y), 7)), hi = vaddq_s16(hi, vshll_n_s8(vget_high_s8(y), 7));
                    const auto part = [&](int16x4_t q, int at) { return vcvtnq_s32_f32(vmulq_f32(vcvtq_f32_s32(vmovl_s16(q)), vld1q_f32(by + 16 * h + at))); };
                    out[h] = vcombine_s8(vqmovn_s16(vcombine_s16(vqmovn_s32(part(vget_low_s16(lo), 0)), vqmovn_s32(part(vget_high_s16(lo), 4)))),
                                         vqmovn_s16(vcombine_s16(vqmovn_s32(part(vget_low_s16(hi), 8)), vqmovn_s32(part(vget_high_s16(hi), 12)))));
                }
                __asm__("stnp %q1, %q2, [%0]" : : "r"(o[j]), "w"(out[0]), "w"(out[1]) : "memory");
            }
        };
        for (int g = 0; g < k / 4; g++) group(g, nullptr);
        for (int i = 0; i < a.two; i++) group(a.list[i], a.second + size_t(i) * 128); // in any order
    }

    std::vector<const Sheet*> x; // the inputs of the experts''')
f.w()
f = F('src/fleet.hpp')
f.ch('&a = net.sheet(B::FIRST, place, g.room * D, 2 * M), &b = net.sheet(B::SECOND, place, g.room * M, D);','&a = net.sheet(B::FIRST, place, g.room * D, 2 * M, true), &b = net.sheet(B::SECOND, place, g.room * M, D, true);')
f.ch('&w = net.sheet(B::SECOND, place, g.room * M, D),','&w = net.sheet(B::SECOND, place, g.room * M, D, true),')
f.ch('''            float16_t level[R];
            w.unfold(e.t[back], p);
            B::levels(w, inputs, level);
''','''            float level[R];
            w.unfold(e.t[back], p);
''')
f.ch('''            B::spread(w, inputs, level, [&](int n, float16_t** to) {
                to[0] = B::row(o, q * inputs + n) + p * R;
                to[1] = to[0] + 16;
            });''','''            B::bytes(w, inputs, level, [&](int n, int8_t*& to) { to = static_cast<int8_t*>(o.p) + size_t(q * inputs + n) * o.stride + p * R; });''')
f.ch('c.unit * B::DIGITS / float(level[j]);','c.unit * 64 / level[j];')
f.w()
