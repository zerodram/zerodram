#include <metal_stdlib>
using namespace metal;
#define ONES 0x01010101u
struct Job { ulong base, grid; uint k, x, out, pad; };
// Third kernel. A thread does one word of each lane, so 8 columns of a block, and 8 blocks share a group of 32 threads. One product
// of 32 bits gives a sum of two products: (a + b 2^16)(y + x 2^16) = ay + 2^16 (ax + by) modulo 2^32.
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
struct Eight { int a[8]; };
template <int B, int EACH> inline void run3(thread Eight& s, thread Eight& high, thread int& fix, int rest, device const uchar* group, device const uchar* p, uint n, uint tid, device const short4* x, uint first) {
  constexpr int L = B > 8 ? 6 : B - 1;
  const uint c = tid & 3, before = (c + 3) & 3, after = (c + 1) & 3;
  uint sum[8] = {}; int open = 0;
  for (uint i = tid >> 2; i < n; i += 8) {
    device const uint* q = (device const uint*)(p + size_t(i) * 16 * (B - 1));
    const int4 e = int4(x[first + group[i]]);
    uint v[7], g[8];
    for (int l = 0; l < L; l++) v[l] = q[4 * l + c];
    spread1<L>(v, g);
    // The lowest bits of the lanes -1 and 8, 9, 10.
    const uint m = L == 1 ? q[before] >> 7 : L == 2 ? q[4 + before] >> 6 : L == 3 ? q[8 + before] >> 6 : L == 4 ? q[12 + before] >> 4 : L == 5 ? q[12 + before] >> 5 : L == 6 ? q[20 + before] >> 6 : q[24 + before] >> 7;
    const uint n0 = q[after], n1 = L == 1 ? n0 >> 1 : q[4 + after], n2 = L == 1 ? n0 >> 2 : L == 2 ? n0 >> 2 : q[8 + after];
    const uint f[12] = {m, g[0], g[1], g[2], g[3], g[4], g[5], g[6], g[7], n0, n1, n2};
    const uint even = (uint(e.x) << 16) + uint(e.z), odd = (uint(e.y) << 16) + uint(e.w);
    for (int j = 0; j < 8; j++) {
      const uint w = g[j], z = f[j] ^ f[j + 3] ^ f[j + 4];
      uint y = ((w & 0xFEFEFEFEu) << 1) | (w & ONES) | ((z & ONES) << 1);
      if (B == 2) y ^= ONES * 2;
      if (B <= 6) sum[j] += (y & 0x00FF00FFu) * even + ((y >> 8) & 0x00FF00FFu) * odd;
      else if (B == 8) { y ^= 0x80808080u; s.a[j] += (int(y << 24) >> 24) * e.x + (int(y << 16) >> 24) * e.y + (int(y << 8) >> 24) * e.z + (int(y) >> 24) * e.w; }
      else s.a[j] += int(y & 255) * e.x + int((y >> 8) & 255) * e.y + int((y >> 16) & 255) * e.z + int(y >> 24) * e.w;
    }
    if (B <= 6 && ++open == EACH) { for (int j = 0; j < 8; j++) { s.a[j] += int(sum[j] + 0x8000u) >> 16; sum[j] = 0; } open = 0; }
    fix += rest * (e.x + e.y + e.z + e.w);
    if (B > 8) {
      constexpr int H = B > 8 ? B - 7 : 1;
      for (int l = 0; l < H; l++) v[l] = q[4 * (L + l) + c];
      spread1<H>(v, g);
      for (int j = 0; j < 8; j++) { const uint y = g[j]; high.a[j] += int(y & 255) * e.x + int((y >> 8) & 255) * e.y + int((y >> 16) & 255) * e.z + int(y >> 24) * e.w; }
    }
  }
  if (B <= 6) for (int j = 0; j < 8; j++) s.a[j] += int(sum[j] + 0x8000u) >> 16;
}

// A panel is a group of threads. Every section of 1,024 inputs has 32 of them, and in the end the sections are added.
kernel void grid(device const uchar* file [[buffer(0)]], constant Job& job [[buffer(1)]], device const short4* input [[buffer(2)]], device int* out [[buffer(3)]],
    threadgroup int* part [[threadgroup(0)]], uint panel [[threadgroup_position_in_grid]], uint tid [[thread_index_in_simdgroup]], uint turn [[simdgroup_index_in_threadgroup]], uint turns [[simdgroups_per_threadgroup]]) {
  device const uchar* base = file + job.base;
  device const uchar* p = base + size_t(((device const uint*)(file + job.grid))[panel]) * 16;
  device const short4* x = input + job.x;
  Eight a = {}, b = {}, c = {}; int fix = 0;
  for (uint s = 0; s <= turn; s++) {
    ushort count[16]; uint n = 0, size = 0;
    for (int i = 0; i < 16; i++) { count[i] = ((device const ushort*)p)[i]; n += count[i]; }
    device const uchar* group = p + 32;
    p = group + (n + 15) / 16 * 16;
    if (s < turn) {
      const uint bits[16] = {1, 2, 3, 4, 5, 6, 7, 1, 2, 3, 4, 5, 6, 8, 10, 12};
      for (int i = 0; i < 16; i++) size += count[i] * bits[i];
      p += size_t(size) * 16;
      continue;
    }
    const uint first = s * 256;
#define RUN(I, B, T, S, EACH) if (count[I]) { run3<B, EACH>(S, c, fix, B == 8 ? T : -T * ((1 << B) - 1), group, p, count[I], tid, x, first); group += count[I]; p += size_t(count[I]) * 16 * (B - 1); }
    RUN(0, 2, 2, a, 10) RUN(1, 3, 2, a, 4) RUN(2, 4, 2, a, 2) RUN(3, 5, 2, a, 1) RUN(4, 6, 2, a, 1) RUN(5, 7, 2, a, 1) RUN(6, 8, 2, a, 1)
    RUN(7, 2, 3, b, 10) RUN(8, 3, 3, b, 4) RUN(9, 4, 3, b, 2) RUN(10, 5, 3, b, 1) RUN(11, 6, 3, b, 1) RUN(12, 7, 3, b, 1) RUN(13, 9, 2, a, 1) RUN(14, 11, 2, a, 1) RUN(15, 13, 2, a, 1)
  }
  fix = simd_sum(fix) / 4;
  for (int j = 0; j < 8; j++) {
    int v = a.a[j] * 4 + b.a[j] * 6 + c.a[j] * 512;
    v += simd_shuffle_xor(v, 4); v += simd_shuffle_xor(v, 8); v += simd_shuffle_xor(v, 16);
    if (tid < 4) part[turn * 32 + 4 * j + tid] = v + fix;
  }
  threadgroup_barrier(mem_flags::mem_threadgroup);
  if (turn == 0) { int v = 0; for (uint s = 0; s < turns; s++) v += part[s * 32 + tid]; out[job.out + panel * 32 + tid] = v; }
}
