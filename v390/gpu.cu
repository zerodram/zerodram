// Two jobs for the graphics card. unpack(): the 4-bit weights of gpt-oss as they were published, in half precision. settle(): rounds a matrix so that
// its errors fall where they matter least: the error of an entry is made up for by the inputs that follow and by the columns that follow. Every block of
// 4 inputs x 32 columns is tried with all 16 kinds of joint.hpp at once, two in every group of 32 threads.
#include <cstdint>
#include <cuda_fp16.h>
#include <cuda_runtime.h>

constexpr int C = 32, ROWS = 64, KINDS = 16;

// blocks [groups][16]: 32 codes of 4 bits, the first one in the low half; scales [groups]: powers of two + 127. out [groups][32]
__global__ void unpack_(const uint8_t* blocks, const uint8_t* scales, __half* out, int64_t groups) {
    static const __device__ float value[8] = {0, .5f, 1, 1.5f, 2, 3, 4, 6};
    const int64_t g = int64_t(blockIdx.x) * blockDim.x + threadIdx.x;
    if (g >= groups) return;
    const float by = exp2f(float(scales[g]) - 127.f);
    const uint32_t* w = reinterpret_cast<const uint32_t*>(blocks + 16 * g);
    for (int i = 0; i < 4; i++) {
        const uint32_t x = w[i];
        for (int j = 0; j < 8; j++) {
            const uint32_t c = x >> 4 * j & 15;
            const float v = value[c & 7] * by;
            out[32 * g + 8 * i + j] = __float2half(c & 8 ? -v : v);
        }
    }
}

struct Job {
    const float* T;   // [units][ROWS][C]: what 64 inputs should be, with what the inputs before have done wrong
    const float* F;   // [units][ROWS][C] or null: what the columns before have done wrong
    const float* U;   // [experts][ROWS][ROWS]: the factor of the inputs, upper
    const float* V;   // [units][C][C] or null: the factor of these columns, upper
    const float* iv;  // [units][C]: one by its diagonal, or how much an error in a column matters
    const float* c;   // [units][C]: steps
    const float* bit; // [experts]: what a bit may cost
    int16_t* q;       // [units][ROWS][C]
    uint8_t* kind;    // [units][ROWS / 4]
    float* err;       // [units][ROWS][C] or null: for the columns after these
    float* G;         // [units][ROWS][C]: for the inputs after these
    float* sum;       // [units]: the weighted error is added
    int units, panels, most, zeros;
};

__device__ __forceinline__ int bits(int m) { return m < 8 ? m + 1 : m < 15 ? m - 7 : 0; }
__device__ __forceinline__ int step(int m) { return m < 8 ? 2 : m < 15 ? 3 : 0; }

__global__ void settle_(Job j) {
    __shared__ float t[ROWS * C], f[ROWS * C], w[ROWS * ROWS], v[C * C], d[4 * C], score[KINDS], least;
    __shared__ int best;
    const int u = blockIdx.x, e = u / j.panels, id = threadIdx.x, lane = id & 31, wp = id >> 5;
    const size_t at = size_t(u) * ROWS * C;
    for (int i = id; i < ROWS * C; i += 256) t[i] = j.T[at + i], f[i] = j.F ? j.F[at + i] : 0;
    for (int i = id; i < ROWS * ROWS; i += 256) w[i] = j.U[size_t(e) * ROWS * ROWS + i];
    if (j.V)
        for (int i = id; i < C * C; i += 256) v[i] = j.V[size_t(u) * C * C + i];
    const float unit = j.c[size_t(u) * C + lane], iv = j.iv[size_t(u) * C + lane], bit = j.bit[e];
    const bool two = j.V;
    float all = 0;
    __syncthreads();
    for (int g = 0; g < ROWS; g += 4) {
        float x0[4][2], val[4][2], er[4][2], gg[4][2], cost[2] = {0, 0};
        for (int r = 0; r < 4; r++) x0[r][0] = x0[r][1] = t[(g + r) * C + lane];
        for (int r = 0; r < 4; r++) {
            const float iu = 1 / w[(g + r) * ROWS + g + r], off = f[(g + r) * C + lane];
            for (int m = 0; m < 2; m++) {
                const int k = 2 * wp + m, b = bits(k), s = step(k);
                const float lo = b ? -float(1 << (b - 1)) : 0, hi = b ? float(1 << (b - 1)) - 1 : 0, by = b ? 1 / (unit * s) : 0;
                float x = x0[r][m] - off, y = 0, back = 0;
                if (two)
                    for (int l = 0; l < C; l++) {
                        y = fminf(fmaxf(rintf((x * by - 1) * .5f), lo), hi);
                        back = float(s) * (1 + 2 * y) * unit;
                        const float got = __shfl_sync(~0u, (x - back) * iv, l);
                        if (lane > l) x -= got * v[l * C + lane];
                    }
                y = fminf(fmaxf(rintf((x * by - 1) * .5f), lo), hi);
                val[r][m] = float(s) * (1 + 2 * y);
                back = val[r][m] * unit;
                er[r][m] = (x - back) * iv;
                gg[r][m] = x0[r][m] - back;
                cost[m] += er[r][m] * er[r][m] * iu * iu;
            }
            for (int q = r + 1; q < 4; q++) {
                const float h = w[(g + r) * ROWS + g + q] * iu;
                for (int m = 0; m < 2; m++) x0[q][m] -= gg[r][m] * h;
            }
        }
        for (int m = 0; m < 2; m++) {
            float s = cost[m];
            for (int o = 16; o; o >>= 1) s += __shfl_xor_sync(~0u, s, o);
            const int k = 2 * wp + m, b = bits(k);
            cost[m] = s;
            if (!lane) score[k] = b > j.most || (!b && !j.zeros) ? 1e30f : s + bit * float(b ? 128 * b + 8 : 8);
        }
        __syncthreads();
        if (!id) {
            int k = 0;
            for (int i = 1; i < KINDS; i++)
                if (score[i] < score[k]) k = i;
            best = k;
            const int b = bits(k);
            j.kind[size_t(u) * (ROWS / 4) + g / 4] = uint8_t(b ? b + 16 * (step(k) - 2) : 0);
            all += score[k] - bit * float(b ? 128 * b + 8 : 8);
        }
        __syncthreads();
        if (wp == best >> 1) {
            const int m = best & 1;
            for (int r = 0; r < 4; r++) {
                const size_t i = size_t(g + r) * C + lane;
                j.q[at + i] = int16_t(val[r][m]);
                if (j.err) j.err[at + i] = er[r][m];
                j.G[at + i] = d[r * C + lane] = gg[r][m] / w[(g + r) * ROWS + g + r];
            }
        }
        __syncthreads();
        for (int i = id; i < (ROWS - g - 4) * C; i += 256) {
            const int l = g + 4 + i / C, col = i % C;
            float x = t[l * C + col];
            for (int r = 0; r < 4; r++) x -= w[(g + r) * ROWS + l] * d[r * C + col];
            t[l * C + col] = x;
        }
        __syncthreads();
    }
    if (!id) j.sum[u] += all;
}

extern "C" int unpack(const uint8_t* blocks, const uint8_t* scales, void* out, int64_t groups) {
    unpack_<<<unsigned((groups + 255) / 256), 256>>>(blocks, scales, static_cast<__half*>(out), groups);
    return int(cudaGetLastError());
}

extern "C" int settle(const Job* j) {
    settle_<<<unsigned(j->units), 256>>>(*j);
    return int(cudaGetLastError());
}
