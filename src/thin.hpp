// A fine-tuned model that is another one plus little. Training with thin matrices (LoRA) changes the matrices of the attention by
// products of two of them, and nothing else. Then a file with these is all that it needs beside that of the other model: where that
// one has the matrix M, this one has M + D*U, where D has a few dozen columns and U as many rows. So x*M becomes x*M + (x*D)*U, which
// costs nearly nothing. The changes are much smaller than the steps of the rounded weights of M. Here they stay as they are.
#pragma once
#include "map.hpp"
#include "math.hpp"
#include "kernels.hpp"
#include <string>
#include <vector>

struct zd_model;

namespace zd {
// The start of the file, then a ThinPart for each of the two matrices of every layer. All numbers are little endian, and what a part
// has begins at multiples of 64 bytes.
struct ThinFile {
    static constexpr int HEAD = 256, PARTS = 2;
    char magic[8];      // ZDTHIN01
    int64_t bytes;      // of the file
    int64_t layers;
    uint8_t model[32];  // what the file of the other model has as its digest
    uint8_t digest[32]; // SHA-256 of this file, with zeros here
    char base[64];      // the usual name of the other file
};
static_assert(sizeof(ThinFile) == 152);

// For the matrix of a layer that makes queries, keys, values and gates, or that of its results: 3 or 4 of HybridLayer. Its inputs are
// those of M in the file of the other model. rank 0: nothing changes.
struct ThinPart {
    int32_t inputs, rank, outputs, rest; // rank, outputs: multiples of 32
    int64_t unit;                        // float [2][rank]: what x*D is multiplied with, and what is added then
    int64_t down, up;                    // half precision: [rank/32][inputs][32], [outputs/32][rank][32]
};
static_assert(sizeof(ThinPart) == 40);

class Thin {
public:
    static constexpr int MOST = 128; // columns of D

    struct Part {
        int inputs = 0, rank = 0, outputs = 0;
        const float *unit = nullptr, *base = nullptr;
        const float16_t *in = nullptr, *out = nullptr;

        // o [rank] = base + unit * x*D. No file can make numbers from which the rest of the pass gets something infinite.
        void down(const float* x, float* o) const {
            const F most = vdupq_n_f32(1e6f);
            std::fill_n(o, rank, 0.f);
            for (int c = 0; c < rank; c += R) sum(in + size_t(c) * size_t(inputs), x, inputs, o + c);
            for (int k = 0; k < rank; k += 4)
                vst1q_f32(o + k, vmaxq_f32(vminq_f32(vfmaq_f32(vld1q_f32(base + k), vld1q_f32(o + k), vld1q_f32(unit + k)), most), vnegq_f32(most)));
        }

        // o [32] += v*U for the outputs of a panel
        void up(const float* v, int panel, float* o) const { sum(row(panel), v, rank, o); }

        const float16_t* row(int panel) const { return out + size_t(panel) * size_t(rank) * R; }

        // o [32][inputs]: columns 32*c .. of D
        void turn(int c, float* o) const {
            const float16_t* const d = in + size_t(c) * R * size_t(inputs);
            for (int i = 0; i < inputs; i++)
                for (int k = 0; k < R; k++) o[size_t(k) * size_t(inputs) + size_t(i)] = float(d[size_t(i) * R + size_t(k)]);
        }

    private:
        // o [32] += the sum of n rows w [n][32] times x. n is even. The order of the steps decides the last bits, so it is the same on
        // every computer.
        static void sum(const float16_t* w, const float* x, int n, float* o) {
            F s[2][R / 4];
            for (int j = 0; j < R / 4; j++) s[0][j] = vld1q_f32(o + 4 * j), s[1][j] = vdupq_n_f32(0);
            for (int i = 0; i < n; i += 2)
                UNROLL
                for (int j = 0; j < 2 * (R / 4); j++) {
                    F& u = s[j / (R / 4)][j % (R / 4)];
                    u = vfmaq_n_f32(u, load(w + size_t(i) * R + 4 * j), x[i + j / (R / 4)]);
                }
            for (int j = 0; j < R / 4; j++) vst1q_f32(o + 4 * j, vaddq_f32(s[0][j], s[1][j]));
        }
    };

    static bool known(const char* path);       // is it such a file?
    static std::string base(const char* path); // the other file, which lies beside this one. Throws if there is none

    // Throws if this file does not belong to the model, or is damaged.
    Thin(const char* path, const zd_model&);

    // What layer l adds to its matrix i, or null.
    const Part* part(int l, int i) const {
        const Part& p = parts[size_t(l * ThinFile::PARTS + i - 3)];
        return p.rank ? &p : nullptr;
    }

    ThinFile h{};
    uint8_t digest[32]; // of both files

private:
    Map room;
    std::vector<Part> parts;
};
} // namespace zd
