# Certified token selection

`zd_select(..., exact=1)` returns the k best tokens of a hidden state `x`. The result, tokens and scores, is bit for bit what a
full FP32 evaluation of all scores followed by a sort would give, although almost all scores are only bounded with integers.
This page shows why. The code is `src/head.cpp`.

## The reference

Token `t` has a row of integers `W` (the token table minus its zero point in exact files, trellis integers in compact files) and a
scale `c > 0` (1 in exact files). `s` is one more constant (the scale of the table in exact files, 1 in compact files). The
reference score `f(t)` is computed in FP32 with 16 fused multiply-add lanes, a fixed tree of additions, and one product with `c`.
Ties go to the lower token number. In exact arithmetic the score is `S(t) = s c Σ W_i x_i`.

## Bounds from integers

1. `x` is split into two vectors of signed bytes and a rest: `x = a q0 + b q1 + r`. The steps `a` and `b` have 12 significant
   bits, so every product `a q0_i` and every remainder is exact in FP64: if `q0_i` is not zero, `x_i` is at least half a step
   and both numbers are multiples of a unit that is at most 2^40 times smaller than the step.
2. `d0 = Σ W_i q0_i` and `d1 = Σ W_i q1_i` are exact 32-bit integers. The converter refuses tables that could overflow. Both come
   out of one pass over the packed table.
3. By Cauchy–Schwarz `|Σ W_i r_i| ≤ ‖W‖ ‖r‖`. The file holds `‖W‖` rounded upwards, in large files in a
   unit that is a power of two.
4. The FP32 evaluation differs from `S(t)` by at most `κ ‖W‖ s c` with `κ = 2 (n/16 + 12) 2^-24 (‖x‖ + ‖x - a q0‖)`: every entry passes
   through at most `n/16 + 12` rounded operations, and the factor 2 covers the terms of higher order. `TINY = 1e-24` covers
   underflow.
5. The bounds themselves are computed in FP32 with at most seven rounded operations. The term `(‖x‖ + ‖x - a q0‖ + ‖r‖) 2^-21`
   covers them, because each quantity in the sum is at most that norm times `‖W‖`.

Together, in units of `s a`:

    |f(t) / (s a) - c (d0 + d1 b/a)| ≤ c (e ‖W‖ + base)

with `e = ‖r‖/a + κ/a + rounding` and `base = TINY / (s a)`, both rounded upwards. The upper bound of a token is
`c (d0 + d1 b/a + e ‖W‖ + base)`, the lower bound has the minus signs. The scale `c` multiplies both sides, so the ordering
argument below is the same for exact and compact files.

## Selection

- `bar` is the k-th largest lower bound seen so far. A token whose upper bound is below `bar` has at least k tokens above it,
  whatever the rounding was, so it is dropped. `bar` only grows, so tokens dropped early stay dropped. Threads work on separate
  parts of the table and their lists are merged with the same rule.
- The remaining candidates are sorted by upper bound and evaluated with the reference function. The loop ends when k scores are
  known and the next upper bound is strictly below the k-th of them. Candidates that could tie are therefore evaluated, and
  the rule "lower token number first" is applied to real scores only.

The order of the work, the number of threads, the kernel tier and the storage change which candidates are evaluated, never the
result. With one byte per entry of `x` up to thousands of candidates remain when a few coordinates are large; with two bytes the
measured average is about 1.4 evaluations for k = 1. The number is in `zd_stats`.

The bounds need the default floating point environment (round to nearest, no flush to zero). `zd_select` checks the control
register and refuses to work otherwise. The build stops if fast-math is switched on.

## Quick scores

With `exact=0` the middle of the interval is returned instead: a function of the integers `d0` and `d1` only, so it is just as
reproducible, but it differs from the reference score by about 1e-3. The program uses it for sampling with a temperature, where
a full evaluation of up to 1,024 candidates would cost more than it is worth. Greedy answers always use the exact selection.

## Likely words without the whole table

A look at the whole table reads 350 MB for Qwen4 and 270 MB for gpt-oss: 3 and 4 milliseconds for one state, a tenth of the time of a word,
and nearly all of these words have no chance. A small file, `MODEL.sieve`, has a rough copy of the table, and the quick
scores (`exact=0`, k ≤ 64, at most 16 states at once) then need three looks:

1. **All words, 192 bytes each.** Sixteen directions of the state have most of the score, and every word has a byte for each of them. The rest
   of its row is divided by the usual size of every number in a state, so that an error counts as much as it matters. The numbers are in groups of
   1, 2, 4, 8 or 16, the important ones in small groups, and the word has 4 bits for a group: which of 16 centres is the nearest one. For
   a state the engine computes once what every centre would give, rounds that to a byte, and then an instruction of the processor looks up
   16 words at a time and the sums stay in 16 bits.
2. **Up to 8,192 of them, 192 bytes more.** The second part of the file describes in the same way what the first one has left over.
3. **Up to 512 of them in the table itself.** They get their real quick score, from the same integers `d0` and `d1` as in a look at the whole table.
   Half of the time these are at most 50 words, on average 90 for Qwen4 and 160 for gpt-oss.

So a score is never an estimate: every word that comes out has the same bits as without the file. What can happen is that a word is missing.

**Which words go on?** The file states for every word how wrong its estimate usually is. So a word has a highest score, its estimate and one and a half times
(after the second look: once) this error, and one that is as good as sure, its estimate less the same. It goes on if its highest score is at most 8 below the best
sure score of all words, and the k best go on in any case. Before version 4 the best estimate counted together with its error, and of the few words that were missing, most had lost against a
number that no word had: the table later gave the "best" one less. With the best *sure* score the same files lose far fewer, in the same time:

| | Qwen4 | gpt-oss-20b |
| --- | --- | --- |
| one state, without and with it | 2.7 and 0.6 ms | 4.0 and 1.1 ms |
| three states, without and with it | 5.8 and 1.4 ms | 6.8 and 2.0 ms |
| the first word is another one | 0 of 3,418 states | 0 of 3,354 states |
| a word is missing that could be drawn (temperature 0.6, top-p 0.95) | 0 of 3,418, before 0 | 2 of 3,354, before 10 |
| the file | 98 MB | 80 MB |

The states come from answers of the models that were not used for the file. Greedy answers, `exact=1`, do not ask it, and `--no-sieve` leaves it
out. The pages of the file are clean, so the system can take them back at any time. The idea to compare codes of a few bits with tables that fit
into a register is known as product quantization, from the search in large collections of pictures.

**A model without such a file makes one by itself.** This is what happens with [GGUF files](gguf.md). What the copy has to know about the states is which directions are large, and how large their numbers
usually are. The first 1,024 words that the model writes say that well enough: we made six copies for gpt-oss, each from 768 or 1,536 words of a few out of twelve conversations, and with none of them one of the
3,386 choices in all twelve lost a word that could be drawn. Two slow threads make the file while the model goes on writing. It is always the same one, bit for bit, and lies with the other
things that can be made again, on a Mac in `~/Library/Caches/ZeroDRAM`, so the next time it is there from the start. It has averages, and no words of yours. For our own large models [`large/sieve.py`](../large/sieve.py)
makes the file, from many more states.

**A network that guesses several words at once** ([scouts](scout.md)) chooses them from the same table, but its states are large in other places. With a copy that was made from states of the model alone, the engine found the best word of the
network for Muse Glimmer 1.5 in 2 to 10 of 100 places. With one made from both it finds it in 96 to 100, and for the model itself it is as good as before. So the file says whether it knows such states, and if not, it is not asked for them. A
model that makes its own file collects 512 states of each kind.
