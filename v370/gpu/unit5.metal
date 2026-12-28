#include <metal_stdlib>
using namespace metal;
#define ONES 0x01010101u
constant int ROWS [[function_constant(0)]];
constant uint LINES = 512, PATIENCE = 4096;
struct Job { ulong base, starts; uint x, out, first, parts, panel, stride; };
struct Order { uint units, jobs, pad[2]; Job job[12]; uint more[4]; };

inline uint rest(uint n, uint v) { for (uint i = 0; i < n; i++) v = v * 1664525u + 1013904223u; return v; }
// Waits until the processor has given order r. A line of memory that the GPU has read once stays as it was until the next barrier,
// so every look is at another one, and after some time a second turn begins behind a barrier. For the same reason the size of the
// order stands beside its number: nothing else may be read before the order is there.
// go: the size of the next dispatch, whether the GPU has given up, whether it still waits
constant bool AGAIN [[function_constant(1)]];
kernel void await(device atomic_uint* flag [[buffer(0)]], device uint* go [[buffer(2)]], constant uint& r [[buffer(3)]]) {
    if (AGAIN && !go[4]) return;
    uint units = 0, junk = 1, k = 0;
    if (!go[3]) {
        for (; k < LINES; k++) {
            const uint v = atomic_load_explicit(&flag[k * 37 % LINES * 32], memory_order_relaxed);
            if ((v & 4095) == r + 1) { units = v >> 12; break; }
            junk = rest(AGAIN ? 400 : 16, junk);
        }
        if (k == LINES && AGAIN) go[3] = 1 + (junk == 77);
    }
    go[0] = units; go[1] = 1; go[2] = 1; go[4] = k == LINES && !AGAIN;
}
kernel void tell(device uint* answer [[buffer(4)]], device const uint* go [[buffer(2)]], constant uint& r [[buffer(3)]]) { answer[r % 64 * 32] = (r + 1) | (go[3] ? 0x80000000u : 0u); }
kernel void wake(device uint* go [[buffer(2)]]) { go[3] = 0; }

template <int L> inline void spread1(thread const uint* v, thread uint* r) {
  if (L == 1) for (int k = 0; k < 8; k++) r[k] = (v[0] >> k) & ONES;
  else if (L == 2) for (int i = 0; i < 2; i++) for (int k = 0; k < 4; k++) r[2 * k + i] = (v[i] >> (2 * k)) & (ONES * 3);
  else if (L == 3) {
    for (int i = 0; i < 3; i++) { r[i] = v[i] & (ONES * 7); r[3 + i] = (v[i] >> 3) & (ONES * 7); }
    r[6] = ((v[0] >> 5) & (ONES * 6)) | ((v[2] >> 7) & ONES);
    r[7] = ((v[1] >> 5) & (ONES * 6)) | ((v[2] >> 6) & ONES);
  } else if (L == 4) for (int i = 0; i < 4; i++) { r[i] = v[i] & (ONES * 15); r[4 + i] = (v[i] >> 4) & (ONES * 15); }
  else if (L == 5) {
    for (int i = 0; i < 5; i++) r[i] = v[i] & (ONES * 31);
    r[5] = ((v[0] >> 3) & (ONES * 28)) | ((v[1] >> 6) & (ONES * 3));
    r[6] = ((v[2] >> 3) & (ONES * 28)) | ((v[3] >> 6) & (ONES * 3));
    r[7] = ((v[4] >> 3) & (ONES * 28)) | ((v[1] >> 4) & (ONES * 2)) | ((v[3] >> 5) & ONES);
  } else if (L == 6) {
    for (int i = 0; i < 6; i++) r[i] = v[i] & (ONES * 63);
    for (int k = 0; k < 2; k++) r[6 + k] = ((v[3 * k] >> 2) & (ONES * 48)) | ((v[3 * k + 1] >> 4) & (ONES * 12)) | ((v[3 * k + 2] >> 6) & (ONES * 3));
  } else {
    for (int i = 0; i < 7; i++) r[i] = v[i] & (ONES * 127);
    r[7] = ((v[0] >> 1) & (ONES * 64)) | ((v[1] >> 2) & (ONES * 32)) | ((v[2] >> 3) & (ONES * 16)) | ((v[3] >> 4) & (ONES * 8)) | ((v[4] >> 5) & (ONES * 4)) | ((v[5] >> 6) & (ONES * 2)) | ((v[6] >> 7) & ONES);
  }
}

// Weights as floats. unpack gives y/255 rounded to 24 bits; x has 9 bits. After a few blocks the sum is rounded to the integer
// that it stands for, long before the errors reach a half. So the result is exact.
template <int B, int EACH> inline void run5(thread float (&acc)[2][8], thread float (&high)[2][8], thread float* fix, float more, device const uchar* group, device const uchar* p, uint n, uint tid, device const half4* x, uint stride) {
  constexpr int L = B > 8 ? 6 : B - 1;
  const uint c = tid & 3;
  float s[2][8] = {}; int open = 0;
  for (uint i = tid >> 2; i < n; i += 8) {
    device const uint* q = (device const uint*)(p + size_t(i) * 16 * (B - 1));
    half4 e[2];
    for (int r = 0; r < ROWS; r++) e[r] = x[group[i] + r * stride];
    uint v[7], g[8];
    for (int l = 0; l < L; l++) v[l] = q[4 * l + c];
    spread1<L>(v, g);
    const uint f[12] = {quad_shuffle_rotate_up(g[7], 1), g[0], g[1], g[2], g[3], g[4], g[5], g[6], g[7], quad_shuffle_rotate_down(g[0], 1), quad_shuffle_rotate_down(g[1], 1), quad_shuffle_rotate_down(g[2], 1)};
    for (int j = 0; j < 8; j++) {
      const uint w = g[j], z = f[j] ^ f[j + 3] ^ f[j + 4];
      const uint y = B == 2 ? w + ((~z & ONES) << 1) : w + (w & 0xFEFEFEFEu) + ((z & ONES) << 1);
      const float4 u = unpack_unorm4x8_to_float(y);
      for (int r = 0; r < ROWS; r++) s[r][j] = fma(u.w, float(e[r].w), fma(u.z, float(e[r].z), fma(u.y, float(e[r].y), fma(u.x, float(e[r].x), s[r][j]))));
    }
    if (++open == EACH) { for (int r = 0; r < ROWS; r++) for (int j = 0; j < 8; j++) { acc[r][j] += rint(s[r][j] * 255.f); s[r][j] = 0; } open = 0; }
    for (int r = 0; r < ROWS; r++) fix[r] = fma(more, (float(e[r].x) + float(e[r].y)) + (float(e[r].z) + float(e[r].w)), fix[r]);
    if (B > 8) {
      constexpr int H = B > 8 ? B - 7 : 1;
      for (int l = 0; l < H; l++) v[l] = q[4 * (L + l) + c];
      spread1<H>(v, g);
      for (int j = 0; j < 8; j++) { const float4 u = unpack_unorm4x8_to_float(g[j]); for (int r = 0; r < ROWS; r++) high[r][j] += rint(255.f * fma(u.w, float(e[r].w), fma(u.z, float(e[r].z), fma(u.y, float(e[r].y), u.x * float(e[r].x))))); }
    }
  }
  if (open) for (int r = 0; r < ROWS; r++) for (int j = 0; j < 8; j++) acc[r][j] += rint(s[r][j] * 255.f);
}

// A group of 32 threads does a section of a panel. Its results stand by themselves; the processor adds the sections.
kernel void unit(device const Order* order [[buffer(1)]], constant uint& r0 [[buffer(3)]], device const half4* input [[buffer(7)]], device int* out [[buffer(6)]], uint u [[threadgroup_position_in_grid]], uint tid [[thread_index_in_threadgroup]]) {
  device const Order& o = order[r0];
  uint j = 0; while (j + 1 < o.jobs && u >= o.job[j + 1].first) j++;
  device const Job& job = o.job[j];
  const uint k = u - job.first, section = k % job.parts, panel = job.panel + k / job.parts;
  device const uchar* p = (device const uchar*)job.base + size_t(((device const uint*)job.starts)[panel * job.parts + section]) * 16;
  device const half4* x = input + job.x + section * 256;
  const uint stride = job.stride;
  float a[2][8] = {}, b[2][8] = {}, c[2][8] = {}, fix[2] = {};
  ushort count[16]; uint n = 0;
  for (int i = 0; i < 4; i++) { const ushort4 v = ((device const ushort4*)p)[i]; count[4 * i] = v.x; count[4 * i + 1] = v.y; count[4 * i + 2] = v.z; count[4 * i + 3] = v.w; n += v.x + v.y + v.z + v.w; }
  device const uchar* group = p + 32;
  p = group + (n + 15) / 16 * 16;
#define RUN(I, B, T, S, EACH) if (count[I]) { run5<B, EACH>(S, c, fix, -T * ((1 << B) - 1), group, p, count[I], tid, x, stride); group += count[I]; p += size_t(count[I]) * 16 * (B - 1); }
  RUN(0, 2, 2, a, 24) RUN(1, 3, 2, a, 16) RUN(2, 4, 2, a, 8) RUN(3, 5, 2, a, 7) RUN(4, 6, 2, a, 5) RUN(5, 7, 2, a, 3) RUN(6, 8, 2, a, 2)
  RUN(7, 2, 3, b, 24) RUN(8, 3, 3, b, 16) RUN(9, 4, 3, b, 8) RUN(10, 5, 3, b, 7) RUN(11, 6, 3, b, 5) RUN(12, 7, 3, b, 3) RUN(13, 9, 2, a, 3) RUN(14, 11, 2, a, 3) RUN(15, 13, 2, a, 3)
  for (int r = 0; r < ROWS; r++) {
    const int all = int(simd_sum(fix[r])) / 4;
    int v[8];
    for (int j = 0; j < 8; j++) v[j] = int(a[r][j]) * 4 + int(b[r][j]) * 6 + int(c[r][j]) * 512;
    // Threads with the same columns add their sums: every time a half of them goes to the partner.
    uint column = tid & 3, at = 0;
    for (int h = 4, bit = 4; h; h >>= 1, bit <<= 1) {
      const bool upper = tid & bit;
      for (int i = 0; i < h; i++) { const int give = upper ? v[i] : v[i + h], keep = upper ? v[i + h] : v[i]; v[i] = keep + simd_shuffle_xor(give, ushort(bit)); }
      at += upper ? h : 0;
    }
    out[job.out + (k * ROWS + r) * 32 + 4 * at + column] = v[0] + all;
  }
}
