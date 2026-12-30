# Large models: state on 2026-12-23, 18:00

Engine: branch `large` (c5214f7). Files of kind 2 run on ARM, x86-64 (AVX2) and NVIDIA GPUs (`--gpu`, `--gpu-memory`) with the
same bits: equal digests on a T4 and on the CPU for three synthetic files, Qwen3-0.6B and the first two layers of
Qwen3-30B-A3B-Instruct-2507. 434 tokens of Qwen3-0.6B: 12.6 s on 2 vCPUs, .57 s on the T4 (other jobs were running).
`zerodram bench` on the T4 machine: first two layers of the 30B, prompt of 1,024 tokens 54.9 ms and next token 1.47 to 1.67 ms
on the GPU, 819.5 and 42.8 to 43.9 ms on 2 vCPUs. Qwen3-0.6B: next token at 1,024 7.26 ms on the GPU.
To change: without `--gpu-memory` the pool for Qwen3-0.6B took 14,990 MB, because it has room for eight of the longest
conversations. It should grow on demand.
`tests/test_gpu.py` uses an emulation when there is no GPU (26 s on the Mac). After the last change of test_full only the
other four tests were run, and not the rest of the suite.

Qwen3-0.6B, big.npz, 4 test rows of every source, loss of the original 1.9365. KL divergence from the original:

| weights | GB | KL |
|---|---|---|
| GGUF Q2_K | .29 | .6949 |
| GGUF Q3_K_M | .34 | .1993 |
| GGUF Q4_K_M | .39 | .0632 |
| ours, step 1e-4 | .281 | .4497, tuned (60 steps) .3825 |
| ours, step 3e-5, cache 5.25 bits | .468 | .0542 |
| the same, cache 6.5 bits | .468 | .0462 |
| the same, cache 8 bits | .468 | .0449 |
| the same, --exact (no 8-bit inputs, no compressed cache) | .468 | .0294 |

Ours holds the token table twice here (it is shared in this model), GGUF once: about .09 GB at 4.6 bits.

## The 30B, whole model (A100 80 GB on Colab, 13.1 units per hour)

24 test rows (4 of every source), loss of the original 1.6364, no tuning, 256 rows unless noted, 280 s per run:

| step / table | options | GB | bits | KL | loss | same first choice |
|---|---|---|---|---|---|---|
| 3e-5 / 2e-5 | | .677 | .177 | 3.868 | 5.146 | .337 |
| 7e-6 / 5e-6 | | 5.003 | 1.311 | .4000 | 1.8836 | .783 |
| 7e-6 / 7e-6 | floor 4e-6, dense 1.5 (d15) | 4.809 | 1.260 | .4212 | 1.9002 | .779 |
| 7e-6 / 7e-6 | floor 4e-6, prior 4096 (d1p) | 4.754 | 1.246 | .4601 | 1.9364 | .770 |
| 4e-6 / 3e-6 | | 8.340 | 2.185 | .1040 | 1.6869 | .893 |

KL goes with step^2. 256 rows overfit: error .012-.03 on the calibration texts, .13-.17 on new ones. Run A (next13.sh A
--data big2.npz --step 7e-6 --table 7e-6 --floor 4e-6 --dense 1.5) has 2,048 rows: 57-59 GB of GPU memory, 34 s per layer.
big2.npz = big.npz + 96 rows with 979 questions of MMLU (mmlu.py), counted by compare().

Real routes (ahead.py, policy.cpp): see the comments there. With room for 5/10/20/30/50 % of the experts a token reads
231/165/89/46/11 of its 384. Half-life of the uses 10*P^.6 tokens for passes of P tokens. Router 3 layers early: 81 % of its
first 8 are right, 91 % of the right ones are in its first 12.

Mac (mock one.zdram, everything in memory): 13.0 ms per token with 10 threads, 14.4 with 8; passes with 2/3/4/8 rows take
1.72/2.21/2.71/4.61 times as long as one, so guesses hardly pay (random routes: real ones share more experts).
Limit of 300 MB: 194 ms, 1,500 MB: 61 ms (random routes; random weights of 1 bit, .64 MB per expert).

### 23 December, evening

big2.npz: 24 test rows and 979 questions of MMLU (original .788 to .792 right). "all" does not include mmlu.

| weights | GB | KL | loss | same first choice | KL mmlu | right answers |
|---|---|---|---|---|---|---|
| GGUF UD-TQ1_0 | 8.09 | .2426 | 1.7322 | .820 | .2723 | .724 |
| GGUF UD-IQ2_M | 10.84 | .0815 | 1.6862 | .899 | .0946 | .763 |
| GGUF UD-Q2_K_XL | 11.79 | .0801 | 1.6747 | .899 | .0866 | .767 |
| A: 2,048 rows, 7e-6/7e-6, floor 4e-6, dense 1.5 | 4.485 | .4351 | 1.9686 | .783 | .8758 | .459 |

A is too lossy to be of use: quality first, the file may have 8 to 10 GB, since the experts stay on the disk. MMLU is unlike
the sample texts, its KL is 1.2 to 1.5 times as high as it should be. 2,048 rows instead of 256: only 8 % less KL.

Leaving out weak experts (drop.py, original weights, 24 texts, 248 questions, original .794). Share below: experts per token,
KL, right answers. .05: 7.78, .0031, .806. .07: 6.90, .0120, .794. .08: 6.16, .0227, .794. .09: 5.35, .0406, .786. .10: 4.58,
.0642, .794. .11: 3.91, .0965, .786. .12: 3.35, .1470, .782. Shares of the others stay as they are (renormalised: worse).
The rule "the last ones that have together less than x" is 7 % better, not worth it. Reads per token with room for
5/10/20/40 % of the experts: 164/89/46/23 without the rule, .08: 171/119/63/34 of 6.28 per layer (other texts), .10:
118/80/41/21.

The sample texts are fitted too closely. 12 layers, 4e-6/5e-6, 256 rows: error .0092 on the sample texts, .0425 on new ones,
.0768 on mmlu. next16.sh compares --hold .3 (.0094/.0374/.0769), --broad .2, --damp .1, --correct 0, --damp .01. --honest 1:
every sample gets the error of a fit that has not seen it (leave one out), so later layers see errors of the usual size.
data3.py: sample texts from more sources.

Results of 12 layers (4e-6/5e-6, floor 4e-6, dense 1.5; error on sample texts / new texts / questions, bits per weight):

| run | texts, rows | options | errors | bits |
|---|---|---|---|---|
| q0 | big2, 256 | damp .03 | .0092/.0425/.0768 | 2.146 |
| q1 | big2, 256 | hold .3 | .0094/.0374/.0769 | 2.143 |
| q2 | big2, 256 | broad .2 | .0096/.0348/.0777 | 2.140 |
| q3 | big2, 256 | damp .1 | .0086/.0316/.0718 | 2.219 |
| q4 | big2, 256 | correct 0 | .0160/.0374/.0823 | 2.135 |
| q5 | big2, 256 | damp .01 | .0095/.0349/.0787 | 2.124 |
| v0 | big3, 256 | damp .03 | .0096/.0428/.0494 | 2.141 |
| q8 | big3, 256 | damp .1 | .0089/.0392/.0451 | 2.213 |
| v1 | big3, 256 | damp .1, usage .5 | .0091/.0338/.0460 | 2.269 |
| v2 | big3, 1,024 | damp .1 | .0139/.0289/.0383 | 2.226 |
| w0 | big3, 256 | damp .1, apart | .0581/.0598/.0680 | 2.171 |

Errors at equal bits: times 2^(2*difference). So the mix of the sample texts (big3.npz, data3.py) and their number matter, the
other options hardly do. The new texts have the sources of big2.npz.

apart (branch `apart`): every sample text gets the results of a fit without it (leave one text out, computed exactly from
the moments). The errors on the sample texts are then as large as those on new texts, as intended, but both are larger than before:
the later layers learn to correct errors that nobody can predict. Not used.

More of these, with 1,024 rows of big3 and damp .1: pull 1, hold .3 (x0) .0161/.0303/.0410, 2.203 bits: no gain. Inputs without
rounding to 8 bits (x2) .0129/.0275/.0369, 2.228 bits: the 8 bits cost 5 % of the error, so they stay.

Whole model, 256 rows of big2, 4e-6/5e-6 (e1, 8.13 GB): KL chat/world/code/math/web/wiki .0436/.0941/.0863/.1344/.1117/.1790,
mmlu .2560, right answers .680. With prior 4096 (e2, 8.10 GB): .0449/.0905/.0844/.1377/.1120/.1854, .2660, .678.
GGUF Q4_K_M (18.55 GB): KL chat/world/code/math/web/wiki .0127/.0321/.0104/.0096/.0131/.0183, all .0161, same first choice .955, loss
1.6445 (original 1.6375), mmlu .0194, right answers .785 (original .788).
GGUF UD-Q3_K_XL (13.83 GB): KL .0375, same first choice .933, loss 1.6516, mmlu .0428, right answers .785.

The first whole file (A.zdram, 4.57 GB) opens and writes sensible text. Its token table had columns longer than 65,504
quarter steps: the lengths have a unit now.

Next, in this order:
1. tune.py: experts in batches (sorted by their number of rows, 16 at a time, padded, torch.bmm). `codes` over the last
   dimension. Compare with the first test of m2 (KL .8406).
2. zlab.py stats: more rows with the forward pass only (last states kept) as texts for the tuning. Pack experts in the
   background.
3. The 30B on the G4 (96 GB; read its price first): get.py (61 GB), data.py with 4608 rows, stats 512 rows (105 GB of RAM),
   runs with 256 rows to choose --step, run with 2048 rows --half --cache 6.5, join in its own process, tune.py, check.py,
   GGUF files of the same model with the same evaluator.
4. Measurements with 8, 4, 2 and 1 GB on the Mac (needs an OK for the download of the file) and on the GPU.
5. docs/format.md for version 6, README, version 2.0, release. Remove the branch `lab`.

## The final file (B)

Statistics s3.pt: 384 rows of big3 (the last ones), and 2,048 rows for the tuning, 22 minutes. Compression with next21.sh: 2,048 rows of
big3, step 3.2e-6, tables 5e-6, floor 4e-6, dense 1.5, share .07, damp .1, pull .3.

Kernels for AVX-512 (x86.sh, Xeon with 12 threads, A.zdram, 434 tokens with random numbers): 8.8 to 10.2 s, AVX2 12.8 s; with 6 threads 11.2,
AVX-VNNI 15.7, AVX2 17.0 s. The same digests. Opening took 5.5 s without SHA instructions, now .18 s (CRC-32C of every mebibyte).

Result of B: 10.05 GB of weights, file 10.13 GB, 2.633 bits per weight, 26 minutes. KL chat/world/code/math/web/wiki
.0239/.0875/.0422/.0407/.0490/.2465, all .0816, same first choice .909, loss 1.6921 (original 1.6374). MMLU: KL .0835, right answers
.774 of 979 (original .791). Better than UD-Q2_K_XL (11.78 GB) in everything but `wiki`. rows.py shows why: the four texts of
`wiki` have .046 (Russian), .407, .389 (Chinese) and .144 (Japanese). The new mix had less than 3 % of Chinese, and Qwen has many experts
for it. An expert that is rarely used gets few bits: a third of the weight is .8 bits less. So the share of a language
in the sample texts decides about its quality. e1 had 20 % `wiki` and was better there (.179) with an eighth of the texts and less bits.

New mix (texts.py in `large/` of the main repository, texts4.npz): 11 % in Chinese (web, Wikipedia, chats), Wikipedia in 30 and web pages in
28 languages, the ten main ones twice as often, less English chat. Statistics s4.pt, then run C with the published compressor.

The published programs (large/) against the lab: texts.py gives big3.npz exactly, compress.py the same numbers on two layers (not the
same bytes: some sums on the GPU have no fixed order).

B0.zdram (B without tuning) on the A100 machine: digest 0f5dc08468f759f0 with AVX-512, on the GPU, with a limit of 3 GB. 434 tokens with random
numbers: 10.0 s on 10 threads, .58 s on the GPU, 22.9 s with 3 GB. join takes 50 s, opening .23 s.
b.zdram on the Mac (mock2.py: random weights with the widths of B, 1.62 MB per expert): 22 ms per token, prompt 404 tokens per second.

Whole answers with B0 on the A100 machine (speed.sh, 8 questions, 1,128 tokens, engine of 24ba8fd, the same text in all variants, another
program used some of the processor): GPU without limit 87.8 tokens per second, first token after 54 ms. --gpu-memory 8000: 46.8, 4000:
27.1, 2000: 14.1. RAM 4000 and GPU 4000: 18.9, 4,040 MB for the process. Without the GPU 14.5. The local disk there reads .74 GB/s with
any number of threads, so tests with little RAM belong on the Mac.
With 4,000 MB on the GPU about 33 experts per token are missing. One thread copied each of them to the pinned memory (about .2 ms). Since
e3cfa83 up to eight threads do it. To be measured again.

parts.sh FILE FOLDER: parts for a download through the browser, with their SHA-256.

## Dec 23, 21:20 (20:20 UTC): state when the work stopped (usage limit)

* `compare --file` was hopeless (zd_scores decoded a panel for every column). Now all scores of many states at once: 2 minutes.
* B0 (untuned), the engine itself on unused texts (`--after 4`): KL chat .0608 world .0864 code .0296 math .0496 web .0510
  wiki .2609 mmlu .0928, all .0897, loss 1.4667 -> 1.5231, same first choice .896, right answers .768 (original .788).
  GGUF UD-Q2_K_XL on the same: all .0732, loss 1.5086, .898, .767. Others: /content/cmp*.log.
* Open question: the simulation gave .0835 for the same mmlu texts, the engine .0928. /content/checkB.log compares both with the same
  original (check.py). If the engine is really worse, find out why before the release.
* On Colab: window 1 run C (starts when 63 GB of the GPU are free), window 4 `chain.sh`: C0.zdram, tuning, C.zdram, check, comparisons,
  logs in /content/{C,tuneC,checkC,cmp_*}.log. Two hours after the end it gives the machine back. `touch /content/stay` prevents that.
* NEXT IN THE ENGINE (not started): conversations in memory within the limit. With --memory all records are read from the temporary
  file in every pass, 41 KB per token of the conversation with the 30B: 2,000 tokens = 81 MB per token written. Plan: `held` first
  panels of a session in `ram` (own(), read(), fetch(), rewind(), fork), Spill::load/store only from `held` on (start rounded down
  to a page), without a file access if all are held. `Store::lend(bytes)` takes the room from the experts (never below the least
  buffer) and `give` returns it. Grow `held` at the start of a pass while before/R <= held. Then the automatic limit can use it too
  (main.cpp: a.ram = true is not needed any more).
* Review of the 2.0 code finished except tests/cuda.hpp. main.cpp, cuda.cu, tokenizer fixes are pushed (large e695be4).

## Dec 23, 20:47 UTC: run C (new mix texts4, final settings)

* 10.636 GB of weights, 2.787 bits, 1,801 s. Layer 47: a 5.48 o 4.59 r 8.35 m 2.54 m* 3.00 d 2.90 d* 3.40, 6.61 experts per token,
  error .0143 / new .0256 / exam .0549.
* First 24 test texts (simulation): KL chat .0248 world .0543 code .0375 math .0397 web .0476 wiki .0646, all .0447 (B: .0816), loss
  1.6364 -> 1.6569, same first choice .926; mmlu KL .0844, right answers .760 (original .790). The encyclopedia in other languages is
  as good as the rest now.
* GGUF on the unused texts (--after 4): UD-IQ2_M all .0718, loss 1.5139, .901, right .763; UD-Q3_K_XL chat .0363 world .0516 code .0214
  math .0186 web .0265 wiki .0530 mmlu .0428, all .0346, loss 1.4868, .930, right .785 (original 1.4667, .788).
* check.py on B0 (320 places): engine against simulation median .0107, simulation against the original .0120, KL engine .0732,
  simulation .0657. The engine agrees with the numpy reference of the tests, which has the same rounding, so this is probably how
  strongly routes react to any small change; the simulation has 16-bit states (--fast). To be settled with an exact simulation.

## Dec 23, from 21:00 UTC

* The tuning of C ran out of GPU memory (74.7 GB of 79.3 before the first step was done). tune.py keeps the weights as whole numbers of 8 bits
  now: 34.8 GB instead of 62.3, 54.7 GB with 16 rows, products are exact like those of the engine. 14.2 s per step next to a comparison of
  a GGUF.
* C0 (untuned) by the engine on the unused texts (--after 4): KL chat .0635 world .0765 code .0296 math .0447 web .0471 wiki .1023 mmlu
  .0949, all .0606, loss 1.4667 -> 1.4972, same first choice .910, right answers .773 (original .788). UD-IQ2_M (10.84 GB) .0718 / .763,
  UD-Q2_K_XL (11.78 GB) .0732 / .767.
* Exact simulation of C0 on the first 24 texts (whole-number products, bf16 states): all .0443, mmlu .0836, right .768. With 16-bit products it was
  .0447. So the products are not the reason for the difference between engine and simulation.
* Engine: conversations in memory within the limit (a2c15b0). one.zdram, 4,096 tokens, limit 2.5 GB: 103.4 -> 60.6 ms per token; with 6 GB at
  1,024 tokens no difference (the disk of the Mac reads 39 MB in less time than the layers take).
* Download through the browser: one part 2 to 4 MB/s, two together 6.5, three 7.3 (the line). patch.py: C differs from C0 only in scales and
  biases, so only this difference has to be downloaded.

## Dec 23, 21:50 to 22:15 UTC

* Tuning of C, 300 steps of 16 rows, rate 1e-3 (68 minutes, 56 GB, partly next to other work): first 24 texts KL chat .0239 world .0488 code .0328
  math .0322 web .0388 wiki .0572, all .0389 (untuned .0443; step 100 .0428, step 200 .0395), mmlu .0718 (.0836), loss 1.6363 -> 1.6212, right
  answers .790 -> .777 (untuned .768). The second half of the steps gave little.
* GGUF Q4_K_M (18.55 GB) on the unused texts: all .0138, loss 1.4797, same first choice .956, right .785.
* C0 on the Mac (one.sh, uncached clone, 150 tokens, raw disk 1.8 GB/s): 6 GB 17.5 tok/s (35.8 reads per token), 4 GB 14.8 to 19 (61 to 79), 2 GB
  6.9 to 7.6 (185 to 195), 1 GB 3.2 (355), 500 MB 1.9, 200 MB 1.5 with a peak of 142 MB. First token after 1.5 s in all cases.
* Linux: `ram` was rounded to pages of 4 KB but given back in units of 16 KB (test_room_in_the_limit failed only there). Rosetta has 4-KB pages, too, so
  test changes of the memory with it before a push.
* One read at a time already uses the whole SSD of the Mac (1.87 GB/s for pieces of 1.6 MB, split.cpp; two or more threads for one piece are
  slower). With 4 GB, 80 tokens: 1 reader 14.3 to 16.3 tok/s, 2 readers 18.0 to 18.6, 3 readers 16.9 to 18.0, 5 readers 15.1. One reader makes the first
  token late (2.35 s instead of 1.5), because a prompt has so many reads. Foresight 0/1/2/3/5 layers: 12.1/15.0/15.3/15.6/14.9 tok/s.
  Asking early only for experts whose share would be above 1.25/1.5/1.75 times the limit: 15 % fewer reads at the same speed (795dc70).

### Qwen4-35B-A3B

* q4check.py and q4whole.py: q4net.py is the same net as the one of transformers 5.27.1. One layer: relative error (energy) 1e-14, for all 40 layers on real
  texts. The n-gram constants and rows are the same.
* The net reacts strongly to tiny changes. When one token gets another expert (the 8th and the 9th nearly equal), that changes the whole text: in
  q4whole.py one such event in layer 3 (1e-6) grows to 6.6e-3 in layer 39, KL .0033 for that text. So the KL has a floor for any other
  arithmetic: other block sizes of the recurrence .0018, 16-bit inputs of the convolution .0153, keys .0140, new values .0137, states .0109
  (loss + .003 to .005, right answers the same). KL is a poor measure below .1 for this model: use the loss and the exam, too.
* n-gram table (error = part of the energy): .3 -> KL .147, .1 -> .095, .03 -> .067; loss 2.0618 -> 2.0753 with .3, right .764 -> .785 (242 questions).
  Without the table 1.83, loss 3.25. So 1 to 1.5 bits per number are enough.
* The original: loss 2.06 on the first 24 texts (more characters per token than the 30B), right answers .764 of 242.
* 42 texts (loss 2.0869, right .764 of 242): experts below a share of .07 left out (7.66 of 8 stay) KL .060, loss 2.0916, right .752; experts with 5 % error
  .247, **loss 2.0598**, right .789; 10 % .405, **2.0510**, .764. Everything else with 1 % error .186, 2.0940, .731; 3 % .470, 2.2483, .723. So the
  experts take 5 to 10 % (about 2 bits) without harm, the weights that every token uses need less than 1 % (4.5 to 6 bits).

## Dec 23, from 22:15 UTC: the final file of the 30B (C, tuned)

* qwen3-30b.zdram, 10,718,756,864 bytes, SHA-256 5d4b427219d60009fd7b51024a218a1a7b9cf24f99b1ad18ab411d99000b1de1.
* By the engine on the unused texts (--after 4): KL chat .0606 world .0649 code .0283 math .0375 web .0417 wiki .0962 mmlu .0816, all .0549, loss 1.4667 ->
  1.4657, same first choice .914 (.906 .903 .955 .953 .905 .864 .901), right answers .788 -> .775 of 979.
* The files of others by kind (chat world code math web wiki mmlu): Q4_K_M .0172 .0166 .0097 .0091 .0103 .0195 .0194; UD-Q3_K_XL .0363 .0516 .0214 .0186
  .0265 .0530 .0428; UD-Q2_K_XL .0842 .1145 .0360 .0393 .0522 .1129 .0866; UD-IQ2_M .0773 .1026 .0396 .0435 .0545 .1133 .0946. So ours is closer than
  both files of about its size in every kind.
* Digest of the results (bits.cpp) edacbd5107602ae4 on the A100 (all in its memory), with 3 GB + 2 GB and 1 GB + 1 GB, on the Xeon (AVX-512) without a limit and
  with 3 GB, on the Mac (SME2) with 4 GB.

## Dec 24: what is in 2.1, and why

### Speed of the final 30B file (Mac M4, 16 GB)

* bench: prompt of 1,024 tokens 3,433 ms with 4 GB and 3,306 ms with 8 GB, next token 41.5/38.3 ms at 32 and 38.7/39.1 ms at 1,024, opening .93 s. Text of
  2,707 tokens: first token after 10.8/11.4 s, then 8.1/21.3 tok/s.
* Whole answers with 2.0, a new process each: 8 GB 15.85 tok/s (first token 1.8 s, 50 MB read per token), 4 GB 15.27 (124 MB), 2 GB 6.87 (338 MB), 1 GB
  2.80 (776 MB), 400 MB 1.47, 200 MB 1.32. --skip .1: 21.75, 9.57, 3.79 tok/s with 4, 2, 1 GB; KL .0955 instead of .0549, exam .769 instead of .775.
* Colab: A100 87.9 tok/s, with --gpu-memory 8000/4000/2000 48.6/32.7/19.4; Xeon with 8 threads 14.5.

### Memory that macOS keeps without counting it

* Replacing or unmapping only a PART of an anonymous mapping lowers the footprint of the process, but the old pages stay until the whole VM object is gone.
  2.0 did this with the buffer for experts: 1.80 GB reported with a limit of 2 GB, 8.25 GB missing on the computer; 10.9 GB with a limit of 4 GB; 10.1 with 8.
  Remedy: every frame of the buffer is a mapping of its own. A test compares what the system has before and after. Linux was never affected.
* "Breathing": while pages are taken away by the system (macOS: compressed_lifetime of the task), the buffer gives back four times as much, at most an eighth of
  itself, looks again after 250 ms, and grows by 1/64 per second after 10 quiet seconds (doubling up to 64 times that). While the buffer grows itself by at least a
  quarter of what the system took, it is enough that it stops growing (c4db161). Another program that needs 4 GB for 45 s, server at 8 GB: nothing swapped,
  12 to 15 tok/s meanwhile; without breathing 7.5 GB swapped out and 5.5 to 13 tok/s.
* Open server, final program (8 questions, tok/s, first token, memory that comes back at the end): see results/raw/large-open-v2.1.0.jsonl.

### Reading the popular experts ahead

* The low 14 bits of an expert's place say how often it is used (format 7). An open server fills its buffer with the most popular ones while nobody asks. Only the
  empty buffer profits: in the eviction rule popularity and size do not help (simulation decay.py; half-life of 10 passes stays best).

### Models without experts: a few tokens with huge states

* The first token (and some others) of a text has a state with 100 to 1000 times the norm of the others ("massive activations"). With squared errors they rule
  every fit, and the covariance is so badly conditioned that Cholesky fails. Remedy: weight 1/rms^2 of the state after the layer. For R1 that changed the KL from
  useless to .09 at the same size.
* 1,024 sample rows is what 80 GB allow with 8B models and 1,024 tokens each.

### DeepSeek-R1-0528-Qwen3-8B (step 1.35e-5, table 1.1e-5, 1,024 rows, 1,273 s)

* 3,592,101,888 bytes, 3.495 bits per weight. YaRN: the table of cosines is in the file, the engine did not need a change.
* Unused texts (KL, loss from 1.6958, same first choice, exam from .689): ours .1221, 1.7458, .860, .682; UD-IQ3_XXS 3.40 GB .2120, 1.7629, .820, .659; Q3_K_M 4.12 GB
  .1166, 1.7229, .871, .677; Q4_K_M 5.02 GB .0342, 1.7085, .926, .697.
* So for models without experts we save about 13 % of the bytes at equal quality around 3.5 bits, much less than for models with experts. Q4_K_M is a hard
  opponent there: from 3.5 to 4.9 bits the KL falls by a factor of 3.6, that is 2.5 per bit.

### Nemotron-Cascade-8B

* Same net as Qwen3-8B. Same options give 4.156 bits: its outputs react more strongly. In matrix D of layers 0, 4 and 5 single columns had sums of |numbers| that
  could leave 32 bits (a sum times 255 above 2^31 - 1); the file writer refused them. fcee2ae: such columns are rounded again with larger steps.
* Chat: ChatML, " /think" or " /no_think" at the end of every user message, "You are a helpful and harmless assistant." as default system prompt.
* The first two files had a KL of .275 on unused texts. My first explanation (layers 0, 4 and 5 made again alone) was WRONG: a complete new run was as bad.
  The cause: the file keeps the vectors n1 z1 n2 z2 ao zo zd and the scales of the columns in half precision, and in real models they are 1e-7 to 1e-5. Below 6e-5
  the step of half precision is 6e-8 for all numbers, so `ao` had errors of 13 % rms, and half of the columns of M up to 1.7 %. The simulation keeps 32 bits and
  did not see it. student.py (the net in torch from the parts, every vector rounded alone): exact .1860, all rounded .2703, only the scales of M .2352, only ao
  .2183; bfloat16 states and TF32 products in the simulation do not matter (.1845, .1890). ranges.py shows the ranges. Repair in the writer only
  (next d60753e): vectors times a power of two, the units of the matrices divided by it; `halves` uses the range up to 2^15. The engine did not change.
  The 30B file of 2.0 has the same mistake (ao: 4 to 19 steps). Lesson: always compare the engine with the simulation on the same texts (check.py).
* Unused texts (KL, loss from 2.5778, same first choice, exam from .708): Q3_K_M 4.12 GB .2759, 2.6245, .818, .697; IQ4_XS 4.56 GB .1113, 2.6002, .886, .707;
  Q4_K_M 5.02 GB .0651, 2.6009, .908, .711. Ours: results/raw/large-nemotron-v2.1.0.txt.

### DeepSeek-V4-Flash-0731 (284 B numbers, 166.9 GB)

* large/deepseek.py check: our net gives the same states as the reference code in kernels and in one layer.
* Statistics with 64 rows; trials of the first layers: step 1e-6 with 3 times as much for the matrices that every token needs. A first run stopped in layer 18
  ("weights out of range"): `valid` finds such columns and rounds them again with doubled steps.
* The engine part (kind 3, format 8): src/deep.hpp, src/past.hpp. Records of 32 tokens per block, copies of the running sums every 256 tokens to go back.
* Tokenizer: the names have the lowest numbers in the original; in our file all names come last, so tokens are renumbered when the file is written.
* The patterns in tokenizer.json of V4 contain real line breaks, not escapes (from_deepseek accepts both since 72e8811).
* Conversations of kind 3 live in the buffer of the experts and nowhere else. Those that do not fit together: idle ones go, then the one that began last
  waits (Scheduler::less, 776eecf). Test: 8 long prompts, 3 sessions, smallest limit, the answers are those without a limit.
* laps.py puts stop watches into a layer. Real layer 0 on the Xeon (8 threads): 5.7 ms per token, 3.5 of them for the 7 experts, .4 b, .6 o, .4 x, .3 attention, .3 mixing
  of the branches. Synthetic layers of the real size on the M4 (4 threads): 3.7 ms per layer. So 43 layers take about 160 ms per token on the M4: with little
  memory the disk decides (about 1.5 GB per token).

## Dec 24, morning: speed of the engine (2.2, branch deep)

### Where the time goes, 30B on the M4, everything in memory, 8 threads

* 2.1: 31.2 ms per token. Stop watches in a copy of the tree (`$S/big/try/prof.sh`), kernels alone (`micro.cpp`), instructions of the loops (`count.py`).
* With a memory limit every matrix was split into pieces of 512 KB, also those that stay: 1,800 jobs per token, the threads waited for each other. Neighbours
  that stay are one piece now. Also saves the padding between them.
* Routers of the next three layers: layers x panels tasks instead of 3. Head: 8 parts per thread instead of 4.
* clang turns `vbslq_u8` with a constant mask into and/and/orr (3 instructions instead of 1) inside of loops, also with an opaque mask, because it moves the NOT
  out of the loop. Inline assembly `bif`: 25 % less time for all blocks with 3 bits or more (3.85 to 2.87 ns per block).
* Result, bench with 9,000 MB: 8 threads 29.0 to 20.6 ms, 4 threads 34.5 to 27.2, 1 thread 100 to 79. The memory traffic is 60 to 80 GB/s now, near the limit
  of the M4. What is left: experts 8.6 ms, attention in 3.9, head 2.8, attention out 2.5, serial 1.3, attention 1.3, foresee .8, routers .25.
* No gain: prefetch instructions, four 2-bit numbers per lookup for B = 2 (1.5 % with one thread, nothing with four).

### Memory that waits for long prompts

* A pass with many rows needs up to 176 MB (4,096 rows, 8 threads) of the limit, and one with a few rows nothing of it. It was reserved all the time.
  Now the experts have it, and a long pass borrows it back (`borrow`, `loan`, Store::ROWS). Three kinds of borrowers, each leaves the parts of the later ones,
  so a long pass can never fail because of a conversation.

### Which experts stay: how much is left to gain (Dec 24, bound.cpp, learn.py, play.cpp)

Reads per token of the 30B model (384 uses) with room for 5/10/20/30/50 % of the experts. Counts that fade with a half life of 10
tokens, as in the engine: 231/165/89/46/11. A rule that knows the future: 161/95/43/21/4.5, so 30 to 55 % less would be possible
in theory. Tried to come closer with what is known (24 texts that the fit has not seen, 273/179/101/56/17.5 with the rule of the
engine there): four half lives per expert with weights of its own 272/176/99/55/16.9; and a linear guess from the counts of all
other experts, all 6,144 x 6,144 numbers: 271/173/93/51/15.3, rank 64: 272/175/95/52/15.0, rank 16: nothing. So 5 to 8 % fewer
reads for about 1 MB more in the file. Not worth it. Fewer reads need fewer uses (sticky.py).

### Weak experts only if they were needed just before (Dec 24, stickysim.py, measured with sticky.py; sticky4.py has not run)

Rule a:b:W: an expert is asked if its share is at least a, or at least b and it was among the best 8 of one of the last W tokens (q: and was
asked). Depends on the text only, never on the memory. From the routes of drop.py, divergence guessed from the squares left out:

| rule | asked | divergence | reads with room for 5/10/20/30/50 % |
|---|---|---|---|
| .07 (now) | 336 | .0120 | 195 137 74 39 10 |
| .08 / .09 / .10 for all | 302 / 263 / 225 | .0227 / .0406 / .0642 | 171 120 64 33 9 / 144 100 52 27 7 / 118 81 40 21 5 |
| .1:.07:32q | 313 | .0208 | 173 116 54 23 5 |
| .1:.07:32 | 326 | .0160 | 185 127 64 30 7 |
| .12:.05:32 | 356 | .0113 | 204 139 69 30 7 |

With 4 GB (30 %) 40 % fewer reads for +.009, which costs +.04 with the plain rule. With 2 GB and less hardly better than the plain rule. A good
next step for `--skip`: needs the best 8 of every token and layer in the session (384 bytes per token), two passes in Decoder::experts, the GPU part,
the NumPy reference. The library came first.

Measured on the 30B with sticky.py (loss of the original 1.6371, exam .794 of 248 for the rule of the file):

| rule | asked per token and layer | reads per token with room for 5/10/20/30/50 % | KL | loss | same first choice | exam |
|---|---|---|---|---|---|---|
| all | 8.00 | 230 163 90 49 13 | | | | |
| .07:.07:0 (now) | 6.90 | 194 137 74 39 10 | .0120 | 1.6419 | .964 | .794 |
| .1:.07:32q | 6.40 | 172 116 54 23 5.4 | .0242 | 1.6458 | .951 | .790 |
| .12:.07:32q | 5.97 | 151 96 38 12 3.1 | .0412 | 1.6519 | .933 | .782 |
| .1:.1:0 | 4.58 | 116 79 40 20 5.2 | .0642 | 1.6665 | .913 | .794 |

So for the same reads the rule costs a third to a half of the divergence of the plain limit, if there is room for 20 % of the experts or more.

### Files of which only a part is on the disk (Dec 24, branch qwen4: source.cpp, --disk, --local)

* `often.py FILE`: from the uses in the file, how much of the uses is covered if the most used experts are on the disk. V4 (258 uses per token of 10 MB): 50 %
  of the file 77 %, 75 % 92 %, 90 % 98 %. The 30B: 50 % 66 %, 75 % 87 %, 90 % 96 %. Keeping what was used just before is about ten times better on real texts.
* From the network (shelf.py: 6 MB/s, .3 s for every request; the 30B with 90 % of its file on the disk, 4 GB of memory): the first question loads 261 experts,
  388 MB: 51 s to the first word, then .6 tokens per second. So this is for the experts that are missing now and then, not for half of a model.
* `--local`: the missing experts are not asked, the best ones that are there take their place. Same idea as pruning by use (REAP and others). Quality: below.

  The 30B without the network, always the most used experts, 8 texts of 128 tokens of each kind, divergence and same first choice against the whole file:

  | part on the disk | chat | English books | other languages | Python | tables | mean | same first choice |
  |---|---|---|---|---|---|---|---|
  | 50 % | 3.56 | 2.99 | 2.89 | 4.88 | 2.13 | 3.29 | .30 |
  | 60 % | 2.20 | 2.06 | 1.91 | 3.62 | 1.15 | 2.19 | .42 |
  | 75 % | .89 | .73 | .81 | 2.09 | .54 | 1.01 | .63 |
  | 90 % | .34 | .63 | .43 | .92 | .27 | .52 | .74 |

  Bad, although with 90 % only 4 % of the uses are missing: the experts that are rarely asked matter very much when they are. Three experts that react to the first
  token (layer, expert: 1,68 2,92 3,82) always kept: 75 % 1.07 .31 .59 1.99 .52, no real help. So --local is for emergencies, and the program begins to use a file
  from three quarters on.
* With a fast network (50 MB/s, .05 s for every request), limit 4 GB, 60 tokens each: with 90 % of the file first word after 8.4, 7.4, 5.0, 3.7 s, then 4.0, 1.5, 4.7,
  8.3 tokens per second; with 75 % 22.4, 20.4, 13.7 s and 1.4, .65, 1.5 tokens per second.
* V4 on a computer with less than 114 GB of free disk: no way that is worth it. An SSD at the USB port is.

### Qwen4-35B-A3B (Dec 24)

113.6 GB in 55 files -> 12.6 to 13.5 GB and the n-gram table (3.84 GB with 8 numbers per row). Layers with the weights of the original before them, texts of 9 kinds.

| | size | KL | loss | same first choice | exam |
|---|---|---|---|---|---|
| trial A: step 1e-5, dense 2, table 2e-5, 128 rows | 10.889 GB, 2.485 bits | .3300 | 2.0646 -> 2.1159 | .804 | .770 -> .758 of 265 |
| trial B: 3e-5, 2, 3e-5 | stopped at layer 20: error .1685, same experts .595 | | | | |
| 8e-6, 2, 1.6e-5, 1024 rows | 12.583 GB, 2.871 bits | .2395 | 2.0606 -> 2.0928 | .841 | .777 -> .755 of 489 |

The last one kind by kind (KL, loss, same first choice): chat .1018 1.6712 -> 1.6929 .897; other languages .4047 3.1241 -> 3.1778 .770; code .2163 1.3655 -> 1.3420 .910;
math .1427 1.0301 -> 1.0659 .906; web .1696 2.3503 -> 2.3935 .819; wiki .4017 2.8226 -> 2.8845 .742; exam .2465 1.7028 -> 1.8093 .840. The divergence of this model is large
even where the loss hardly changes (hyper-connections and gates multiply small errors), so loss and exam count.

## Long prompts (Dec 24)

`tilebench.cpp`: products of 256 rows with a panel, T products per second of all threads together. s: matrix unit (SME2), n: sdot, m: usmmla.
s 1.92, ss 2.31, 8 s 2.29; n .20, 8 n .98; m .24, 8 m 1.16, 10 m 1.24; s and 7 m 2.12; smmmsmmm 3.01. One thread per cluster keeps the matrix unit busy.

The 30B, 4,096 tokens, limit 4.5 GB, 8 threads (`stopwatch.py` puts stop watches into a copy of the source):

| ms | in | attention | out | experts | whole, ms per token |
|---|---|---|---|---|---|
| experts wait for their turn (2.3) | 1446 | 4109 | 940 | 8811 | 3.89 |
| results that come too early are put aside | 1424 | 4082 | 932 | 3856 | 2.64 |

Before, 52 of 70 seconds of the threads went into waiting for the turn. Now the products reach 1.8 T per second, 80 % of what the matrix unit can do, attention 1.6.
What is left:

* Matrix unit and other cores at the same time (smmmsmmm): up to a quarter less time, but the threads would have to know their cluster.
* Attention, real texts: of the weights in two digits, 63 % of the groups of 4 positions x 16 rows have no first digit and 6 % none at all. A kernel with a list of groups
  would save a fifth of the products of the attention: 6 % of the time with 4,096 tokens, perhaps 15 % with 16,384.
* Passes of 4,096 instead of 1,024 rows for the kind of Qwen4: 7 % less time for four times the memory. No.

## Single tokens after long texts (Dec 24)

`step.cpp`: a prompt, then single tokens, also with other settings after the same prompt. The 30B, 8 threads, limit 6 GB, experts of the text in memory, median ms per token:

| | after 4,096 tokens | attention | after 8,192 | attention |
|---|---|---|---|---|
| before | 35.0 | 11.7 | 40.4 | 21 |
| softmax shared by the threads, next records asked for ahead | 33.0 | 9.7 | | |
| products on the matrix unit | 28.0 | 6.25 | | |

Best tenth: 30.9 -> 28.7 -> 24.2. Parts of a head for 8 threads: 2 26.5, 4 24.1, 6 24.4, 8 23.6 ms (40 repeated steps).

`look.cpp`, one fast core, 128 positions x 128 numbers x 8 queries of two digits, ns: unpack the keys 208 to 330, products 1,309 with sdot and 146 with the matrix
unit, scores and the largest one 83, powers 255, unpack the values 210, digits 73, 16 rows side by side 24, values 1,264 to 1,345 and 178. smmla (7.5 G per second) is no
faster than sdot (16 G per second) on an M4.

* A lambda with `__arm_streaming` but nothing about ZA makes the compiler save and restore the unit around every use, in calls: 13.6 ns each, more than the products.
  A function with `__arm_preserves("za")` does not.
* Two traps. (1) The unit adds to 16 rows at a time, so the sums of a part need room for a multiple of 8 queries: with 3 or 4 queries per head two threads wrote to the same
  place. (2) A scale beyond the end of the text can be any bits if the record lies in memory that held an encrypted layer before, also infinite, and 0 times infinite is no
  number: the mask has to come after the product. Only conversations on the disk showed it; the quick digests now have a run with them.
* Left: threads share heads only if they do not divide evenly (4 threads: never), kinds 3 and 4 still use sdot for single tokens.

## Qwen4 with little memory (Dec 24, evening)

`walk.cpp` (a prompt, then single tokens; COLD=1 drops the file from the cache first, TELL=s prints the memory, PREFER=x), `ahead.cpp` (simulator of what is read ahead and of what stays),
`rows.cpp` (passes with several tokens), `cached.cpp` (costs of file pages). MacBook Air M4, 8 threads, English text after a prompt of 512 tokens.

Where a token goes with everything in memory, ms: table of n-grams 1.9, forecast 1.9, gates 5.4, matrix in 7.0, recurrence .9, attention .6, matrix out 2.8, router .5, experts 6.3; 28 together, 24.8 at the end of the day.
The parts that wait for the memory already run at 83 to 95 GB/s.

* **Forecast.** The four states of this model change fast. Three layers ahead: 46 experts read per token at 6 GB, only 15 of them were needed and absent. Now one layer ahead, plus the mean of what
  the forecasts missed so far (per layer, rate 1/8): 27. Precision for absent experts .51 one layer ahead, .45 two, .41 three (before .40, .26, .20). The same correction for the 30B: 160.4 -> 158.3 read per token
  at 2 GB, no gain in time, taken back. One layer ahead for the 30B: fewer reads (157), but 173 ms instead of 145, as its layers are shorter than a read.
* **Who stays.** Uses with a half-life of 10 tokens + .1 x uses with a half-life of 200: 3 to 5 % fewer reads in the simulator, 38.5 instead of 42 at 5 GB. The place in the file (prior) and the size do not help.
* **macOS packs programs before it drops files.** It keeps about 37 % of the uncompressed memory for pages of files (`vm.vm_page_filecache_min`). An anonymous buffer of 6 GB is packed as a whole within 2 s when free memory runs
  out, and packed experts have the same size. Growing only into free memory: 2.4 to 3.8 GB of 8 used, 65 to 115 ms per token. Now the buffer consists of pages of the mapped file: F_RDADVISE + touching
  reads 2.2 GB/s with two threads, as fast as reads past the cache; msync(MS_INVALIDATE) drops an expert in 25 to 38 us; mincore of one page .6 us tells whether the system has taken it. 8 GB: 29.8 ms per token, 10 read.
* **Do not trust compressed_lifetime** with such a buffer: when it fills up, macOS packs a few idle pages of the process, and the engine gave half of its buffer back (server: 14 to 18 tokens/s instead of 25 to 27).
  `kern.memorystatus_vm_pressure_level` > 1 is the word of the system.
* **Searching the worst expert** looked at 7,500 frames with the lock held, once per read. One search now remembers 16. The disk is asked for the new expert before the old one is dropped. 73.1 -> 69.0 ms at 3.5 GB.
* Rows of the n-gram table asked for when the pass begins: 25.6 -> 24.8 ms.

### Groups of experts instead of waiting (idea of the user)

Tokens take what is in memory if the better expert is not much better. Qwen4, 4 GB, 160 tokens, divergence from the states with the best experts:

| rule | ms per token | divergence |
|---|---|---|
| best experts | 59.5 | 0 |
| absent experts with a share < .1 left out | 50.1 | .031 |
| ... < .13 / replaced by the best ones there | 42.9 / 42.7 | .067 / .058 |
| ... < .2 / replaced | 34.4 / 35.5 | .155 / .143 |
| absent ones need a score higher by .2 / .4 / .8 | 47.4 / 41.7 / 37.5 | .043 / .062 / .094 |
| the same, and the forecast follows the rule | 45.4 / 40.7 / 38.4 | .032 / .044 / .078 |
| `--skip` .1 / .12 | 46.6 / 34.3 | .085 / .230 |

The scores of the 30B are spread twice as wide (deviation 1.2 to 1.5, Qwen4 .57), so the margin is in deviations: 1 is a good value for both. 30B at 3 GB: 86.7 -> 48.7 ms, divergence .039; 1.5: 37.0 ms, .127;
`--skip .12` 44.0 ms, .159. The experts that a token went without are read when nothing else is to do, by one reader only: with two, a needed one waits (43.8 instead of 39.4 ms).
A profile of the subject is not necessary: the prompt is read with the best experts, so its group is in memory when the answer begins. The first 60 tokens are as fast as the later ones.

## A server instead of one text (Dec 24, night)

`talk.cpp` (eight different conversations, single tokens, a hash of all tokens), `stay.cpp` (simulator of who stays, from recorded uses), `busy.sh` (a program that reads large files next to the engine).
One English text (`walk`) had made the engine look better than it was: a server answers questions about different subjects, one after another.

* **Who stays.** The second, slow count (.1 x half-life 200) keeps the experts of the last subject. Reads per token over eight conversations:

  | rule | 30B, 3 GB of buffer | Qwen4, 2.4 GB | Qwen4, 1 GB | Qwen4, 5 GB |
  |---|---|---|---|---|
  | half-life 10 + .1 x 200 (3.0 until now) | 63.4 | 75.5 | 145.5 | 25.2 |
  | half-life 10, a pass counts at most ... (2.1) | 46.1 | | | |
  | half-life 8, a pass of n tokens counts n^.7 (now) | 44.4 | 55.5 | 120 | 20.7 |
  | the best possible, which knows the future | 23.2 | 32.0 | | |

  Half-lives of 4 to 11 are within 5 %. A long text about one thing would like 11 to 16 (44.8 instead of 46.5). The chances that the routers give to all experts, not only to the ones they take, do not help.
  In the real server with 4 GB: 30B 15.3 -> 17.8 tokens/s, Qwen4 12.8 -> 14.2.
* **Room for conversations.** Kinds 3 and 4 keep their states in the buffer, and the engine had set aside room for as many conversations as the server may have. With 3 GB the weights that every token needs did not fit any more, and
  215 MB of them were read per token. Now room for one with 8,192 tokens: Qwen4 with 3 GB 5.1 -> 10.7 tokens/s.
* **Conversations that wait** for the next question may have an eighth of the memory (a conversation of Qwen4 has about 50 MB), the oldest is forgotten first. Later: write them to the encrypted file instead.
* **Guesses with 4 GB** cost as much as they bring (30B: 17.84 with them, 18.09 without, four questions), and the scheduler knows that: nothing to gain.
* **Holding pages.** macOS drops pages of files that nobody has used for one or two seconds as soon as another program reads much (2 GB/s: grep, a backup). An expert is used every few seconds, so half of the buffer was gone all the time:
  1 to 3 tokens/s. `mlock` for what is in the buffer, while the engine works (user_wire_limit is 13 GB of 16); an expert that was used less than 250 ms ago is not held (two thirds of those come and go). `munlock` before `msync(MS_INVALIDATE)`.
  Next to such a program, 8 GB: 30B 31.4 tokens/s (2.1.0: 2.2), Qwen4 6.6. Nothing is held five minutes after the last pass.
* **When does macOS want memory back?** `kern.memorystatus_vm_pressure_level` rises when pages that are neither held nor packed get fewer than those of the packer. Held pages make this come earlier. Then the engine holds half as many, so that the system can
  take the others, and gives back an eighth per second as long as the level is up. `scarce.cpp`, `eat.cpp`, `level.cpp`, `watch8.py`.
* **Two short cuts in a row** (taking back tokens twice within 32 of them) could leave a wrong state in kind 4: `reach` in `flow.hpp`. Found with `wander` over 230 random histories, not by the test suite; it is in the tests now.

## Reading pictures: candidates (Dec 24, web search only, nothing tried)

| model | size | licence | score as reported |
|---|---|---|---|
| DeepSeek-OCR 2 (arXiv 2601.20552) | SAM compressor 80 M + encoder from Qwen2-0.5B 500 M + decoder with experts 3 B, 500 M in use; 256 to 1,120 tokens for a page | not checked | 91.1 on OmniDocBench 1.5 |
| GLM-OCR | .9 B | MIT | 94.6 on OmniDocBench 1.5 |
| PaddleOCR-VL-1.6 | .9 B, with a second model for the layout | Apache-2.0 | 96.3 on OmniDocBench 1.6 |
| LightOnOCR-2-1B | 1 B | Apache-2.0 | 83.2 on olmOCR-Bench |

The decoder of DeepSeek-OCR has experts and a plain attention, so it is near to kind 2. The two parts that see are new work for the engine: windows of attention, two-dimensional positions, convolutions.

## V4 with little memory, on Linux (Dec 24, 21:37 to 22:13 UTC)

* Colab machine without a GPU, 8 threads of an EPYC 7B12, 55 GB, disk 230 to 250 MB/s for one reader at random places. `bits` with 24 GB: fe868e8b1a454c4d, 434
  tokens in 938 s. `open.py`, 2 questions, 32 tokens each: 24 / 16 / 8 / 4 GB: 3.9 / 3.2 / 3.6 / 4.2 s per token, first token 69 / 55 / 53 / 46 s. More memory does
  not help within two short answers: opening leaves the buffer empty, and the answers end before the experts repeat.
* **4 GB work**: VmHWM 3.997 GB, all of it anonymous. Always needed are 3.3 GB, so .7 GB are left for experts: about 70 of 11,008.
* On Linux there is more than the limit: after 16 tokens 2.2 GB of the file are in the cache of the system, after 64 tokens 2.6 GB. Probably read-ahead past the
  end of an expert, which `POSIX_FADV_DONTNEED` for the range does not reach. The system takes it back when it needs it. To try for 3.1: `POSIX_FADV_RANDOM` for
  the descriptor that reads experts, or `O_DIRECT` (frames begin at multiples of 16 KB already). Measure the speed with a fast disk, too.

## A fault that only GitHub's machines showed (Dec 24, 22:18 UTC)

`test_network` failed once on ubuntu-24.04 with g++: the connection was back, and the next pass still ended with "(52) Empty reply from server". Two readers of
the buffer wait for the network. When it fails both hear of it; the first one ends the pass, and the second one, if it wakes up late, wrote the old error into the
next pass. With a reader that is 30 ms late on purpose: 163 of 175 rounds wrong, after the correction 0 of 58. The store now counts passes, and an error of an
older pass makes the reader ask again. Way to look for such things: 404 instead of a dead connection, it fails at once and hundreds of rounds take seconds.

## Three faults that the picture for the front page showed (Dec 24, 23:25)

* **Qwen4 stopped after its thoughts.** Its tokenizer marks `<think>` and `</think>` as special, that of Qwen3 does not. A special token ends an answer here, so
  the page, which lets the model think at first, showed thoughts and nothing else. All quality and speed tests of Qwen4 had asked for answers without
  thoughts, and the synthetic model of the server tests marked the two as ordinary text. Now they are text in every file, whatever the tokenizer says, and the
  synthetic models mark them as Qwen4 does. Lesson: look at one whole answer of every new model in the real page before anything is written about it.
* The panel showed NaN tokens per second: two questions for the numbers within the same millisecond, 0 / 0.
* The page knew only the kind "large", not "deep" and "hybrid": the limit read "no limit" where the program chooses half of the memory.

Qwen4 also runs with less than the 3 GB that the texts named as the least: 5.5 tokens per second with 2 GB, 1.5 with 1 GB. Below about 1.3 GB the weights that
every token needs do not fit: 1.4 GB are read for every token. The engine accepts limits from 384 MB (1.2 tokens per second for a short answer).
Idea for 3.1: at 1 GB the attention, the recurrence and the routers could get the memory first, the experts only what remains, or fewer rows per pass.

## 3.0.1: tables, and what a real conversation showed (Dec 25, 00:30)

* The first long conversation of a user in the app (a spreadsheet with a quiz, Qwen4) showed three faults of tables: no blank line between a line of text and the
  table (Qwen4 writes that often) left it as text; `overflow-wrap: anywhere` of the text is inherited by the cells, and an automatic table layout then makes
  columns one letter wide; the last row's line and `---` right below looked like an empty row. The page had tests for tables, but only with blank lines, and
  nobody had looked at a table with nine columns. The check that finds it: one `Range` per word of every cell, more than one line box means broken (24 before, 0 after).
* The README's example for curl had no `Content-Type` and got HTTP 415. Idea for 3.1: a test that takes the examples out of both READMEs and runs them.
* `test_pressure` failed once on GitHub's Intel Mac (6,804,480 held, less than 5,783,859 wanted), and passed twice with the same code. `zd_press` moves the clock of
  the store by itself, but the real watcher goes on next to it; on a machine that needs 936 s for the tests it may report "no pressure" in between. For 3.1:
  the watcher should rest after the first call of `zd_press`.
* GitHub had no Mac with an Apple chip for two hours ("not acquired by Runner"): such a job counts as cancelled, and the whole run as failed.
* Not cleaned up on the Mac: `ZeroDRAM-v0.9.2-Quantum.zip` cannot be made online-only while iCloud is busy.

## 3.1: long texts are read faster (Dec 25, 01:30 to 03:46)

Text of 3,485 tokens, Qwen4 35B, MacBook Air M4, time until the first token of the answer. Stop watches in 3.0.1 with 8.59 GB: attention and recurrence 45 %,
experts 35 % (of which a third was waiting for the disk), n-grams 6 %.

* **Read-ahead of two layers and a fixed set of the experts used most.** A pass of 1,024 tokens wants nearly all experts of a layer. Least recently used is the
  worst rule then: a sliding window in which every expert leaves just before it is needed again. Now those that the text uses most stay, the others pass through.
  17.65 -> 15.96 s with 8.59 GB, 20.11 -> 16.65 with 4 GB, 20.7 -> 19.1 with 2 GB.
* **Attention over groups of four tokens** (`quads.hpp`): -> 13.93 s. **Recurrence in blocks** of 32 tokens, on the matrix unit where there is one: -> 13.20 s.
* The next pass of the same text is announced (`soon`): its n-grams and experts are fetched before their turn. It must have its exact size, so all passes of a
  prompt have the same.
* In turns on a warm Mac: 18.59, 19.61 (3.0.1) against 14.42, 15.12 s with 8.59 GB; 19.05 against 16.43 with 4 GB; 20.72, 20.71 against 18.51, 19.49 with 2 GB.
* `bench/document.py`, 4,131 tokens, 3.0.1 against 3.1: 21.1 -> 15.8 s with 8 GB, 23.2 -> 20.6 with 4 GB, 24.7 -> 24.4 with 2 GB. Writing is as fast as before
  (`bench/open.py`: 27.0 and 26.8 tokens per second with 8 GB, 14.9 and 15.1 with 4 GB).
* Qwen3 30B: 11.30, 10.34 against 10.31, 11.37 s with 8 GB, 13.10 against 11.11 with 4 GB, 13.12 against 13.25 with 2 GB. So nothing that is worth a word.
* Not worth it: matrix unit and NEON cores at the same time (the clock goes down as much as the work is shared); passes of 2,048 or 4,096 tokens with 2 GB
  (19.7, 19.2 against 17.5 s, and with 4 GB 18.6 against 16.4).
* **The GPU of the Mac.** Products of 7-bit and 8-bit numbers with exact sums, as the engine needs them, kernels in `gpu.mm` (not in the project): .30 trillion per
  second as whole numbers, .88 as matrices of 8 x 8 floats whose sums stay below 2^24. The matrix unit of two cores does 2.3. With perfect sharing and no costs
  for waiting the products of a long text would be a quarter faster, less than 10 % of the whole time, and the chip has one budget of heat for both. For writing,
  one token at a time, the disk and the memory decide, not the products. No.

## 3.1: conversations that never get full (Dec 25, 02:00 to 04:30)

* The notes are written as a continuation of the conversation that is already in the cache: nothing is read twice, only written (480 tokens or so).
* The wording decides. "Say that you no longer have it instead of guessing" made the model deny facts that were in the notes: 17 of 24. "What follows is your
  memory of the earlier part of this conversation": 20, and longer notes that go through the conversation in order: 22 to 23.
* Passages of old messages, word for word: 23 to 24 of 24. An old passage contradicted a later decision until the label said that the notes are right, and a
  question of the model without the reply of the user to it was misleading, so both come together now.
* Tried and taken back: passages only for words that the notes do not have. A third less waiting, but 45 instead of 48 of 48.
* **Fault, since 3.0: a question was sometimes read again from the beginning (7 to 17 s instead of 1 to 2).** Several conversations of one user begin alike. The
  scheduler took the one with most tokens in common, but those of kind 4 can only go back to the ends of their last two prompts, and that one could not. Now the
  conversation counts that needs the least reading, and `cached_tokens` says what is really used again. It hits edited questions and several answers at once, too.
* The fair test is a conversation written after all of this: 27 of 28 with notes and passages, 27 with the notes alone, 28 with the whole chat.
* Known limit: with an old long file in a compressed chat the page first asks the model for words to look for. That took 7 s with Qwen3 30B.
* **Fault, since 3.0: with a limit below 3 GB a long conversation of kind 4 failed after minutes** ("does not fit into the memory limit" at 18,900 tokens with 2 GB),
  while the page counted on 65,536. `Scheduler::fits` is the longest that has room with four states: 8,256 tokens with 1 GB, 12,384 with 2, 52,576 with 2.5, all with 3.
  With 2 GB in the app: 9,293 -> 2,868 tokens by itself, but the notes took 205 s, as it writes 4 to 5 tokens per second.
* A long chat hardly slows Qwen4 down (8.59 GB): 26 to 30 tokens per second at 840 tokens, 23 to 25 at 8,800, 20 to 24 at 28,000, 19.5 to 20 at 47,000. About 20 KB per token.
* The Intel half of the app under Rosetta gives the same answer with the real Qwen4, but it needs 35 s for what the other half does in 2.3.
* Next: marks every 8,192 tokens or so for kind 4 (30 MB each), so an edited question far back in a long chat is not read from the beginning.

## 3.2: DeepSeek V4 on a Mac with 16 GB (Dec 25, 07:20 to 11:00)

All with a part of the file (45 to 65 % of the experts, `--local`), limit 6.5 GB, one text or two, programs in `v32/`. Not the whole model.

* **Only the bytes per token count.** The SSD gives 2.2 GB/s for data that has been there for a while, and the engine gets 2.13. Data that has just been written
  comes with 3.2, in one piece or not, written fast or slowly: a file rewritten in one piece is not faster for long. Exact: 200 reads, 2.1 GB, 1.0 s per token,
  12 % of the reads are forecasts that nobody used. Products are 78 ms of it.
* Lossless: experts in tight form 0.898 of the size (3.4 ms per expert on a fast core), a reader stops in the middle of one that has become useless (`vain`).
* **Who stays in memory** (`policy.cpp`, 344 experts, reads per token): last use 161, uses with a half-life of 8 tokens (the engine) 143, 4 or 16: 144, two half-lives 141,
  with those that were nearly chosen 142, with the turn of the layers 140, with all forecasts for the next 20 layers right 137, perfect foresight 91. Nothing to gain.
* **Rules for experts that are not in memory** (`sim.py`, imagined memory): leave out below a share, the same with the rest scaled up, the best ones in memory instead,
  a margin for the scores as in zd_prefer, combinations, tilts, thresholds by layer: all on one curve, reads against divergence. In the engine the best ones instead
  below a share of 0.15 and `--prefer 1` give the same: 0.64 s, 129 reads, divergence 0.066. So no new option.
* In an answer that the model has written itself the divergence is higher than in a text (0.08 for 0.05 at 91 of 160 reads), so `--prefer` costs more than it seemed.
* Two speeds (`two.py`: a loose rule, once more with a strict one where the best next token has less than 0.9): the divergence of sure tokens is 6 to 8 times lower,
  but half of the tokens needed the second pass. 100 reads and 0.058 against 0.065 on the curve. No.
* Stand-ins for absent experts: the mean result explains 4 to 21 % of the power, linear maps of rank 8 7 to 47 %, half of the hidden units leaves 12 to 24 %. No.
* **Prompts: half of the experts serve a token or two.** Without those that have the smallest sum of shares (5, 10, 20 % of all shares; the best of the others
  take their place) 61, 48, 33 % of 95 experts per layer are left for 512 tokens, the divergence of the next 256 is 0.010, 0.016, 0.034. In the engine: 27 tokens
  13.1 -> 9.3 s and 0.011 in the 128 tokens of the answer, 64 tokens 17.5 -> 10.4 s but 0.12 at the beginning of a text.
* **The GPU of the Mac, second try** (`one.mm`): one 32-bit product for two inputs, 8 blocks for 32 threads, sums all right: 0.108 ms per expert against 0.170 with four
  fast cores and 0.585 with one, 0.100 with both (85 GB/s, the memory is the limit). An empty round trip takes 0.08 ms with a shared event, 0.16 without. For V4
  that is 3 to 5 % of a token, for prompts the matrix unit is faster (see above).

## 3.2: a GPU beside the computer (idea of the user; Dec 25, 09:50 to 12:10)

The question was how to use a GPU for a model that does not fit there without waiting for the bus all the time. Answer: move the inputs of an expert (4 KB) and its
results (16 KB), not its weights (10 MB), and let every expert be computed where it is. Branch v33, programs in `v33/`.

* **Who is on the GPU**: those with the most uses over a longer time (half-life 128 tokens and 16 x the usual share), while the memory of the computer follows the last
  tokens (half-life 8). With both half-lives at 8, or without exchanges, the disk reads 30 to 60 % more. `tiers.cpp` with a trace of the complete V4 (768 tokens of README.it.md):

  | experts in memory | on the GPU | MB from the disk per token |
  | --- | --- | --- |
  | 4.4 GB (limit 8) | - | 1,438 |
  | 7.4 GB (limit 11) | - | 1,190 |
  | 20.5 GB (limit 24) | - | 680 |
  | 20.5 GB | 11.5 GB | 435 |
  | 32 GB | - | 461 |
  | 20.5 GB | 23 GB | 291 |
  | 36 GB | 21 GB | 143 |

  So a GPU with 12 GB is worth as much as 12 GB more memory. 57 % of the uses are on the GPU, 1.6 experts move per token. Hardly anything changes with the margin (1.2 to 3),
  the half-life (64 to 256), the prior (4 to 16) or the number of moves (4 to 100 per token; 2 is a bit worse).
* **On a real one** (NVIDIA L4, PCIe 3, 12 threads of a Xeon with 2.2 GHz, disk 0.5 GB/s; `card.py`, `warm.py`, results in `v33/results.txt`): all tests right, the
  states of the complete V4 have the same checksum with and without the GPU. If everything a token needs is at hand: 197 ms without, 144 ms with 12 GB of the GPU, 136 ms with 21 GB.
  So 130 ms are not experts but the rest, which the processor does alone. On a real text 1.47 s and 71 reads, all of it waiting for this slow disk.
* The next step for PCs would be the attention on the GPU, too: 3.3 GB, and then a token takes perhaps 30 ms and the disk.
* The units of Colab were nearly gone (1.03), so there was no time for more.

## 3.2: experts that know each other, habits, forecasts that learn (Dec 26; `v32b/dna`, `v32b/hab`)

Ideas of the user: a "fingerprint" of every expert, prediction of whole groups 5 to 10 layers ahead, a profile of the person, partial downloads.

* **Which experts go together** (counts of pairs within a layer and between layers, from texts of other kinds): of the experts that a token really asks, .45 to .55 are among the
  guesses. The forecast that the engine has (the router of the next layer with the state of this one) gives .83 one layer ahead, .70 two, .61 three. Mixing both adds < .01.
  Five to ten layers ahead nothing is better than how often an expert is used.
* **Forecasts learn**: every layer keeps a running estimate of its error per expert score (mean and size) and subtracts it: .86/.75/.68. With 4 GB 14 % fewer bytes, but the same speed,
  because the bytes arrive while others are computed anyway.
* **Habits** (`MODEL.uses`, 44 KB for Qwen4): with 8 GB the first question after a start 1.30 -> .96 s, English .83 -> .81, code 1.31 -> .95. With 5 GB nothing (-9, +3, -7 %).
* Experts specialise by the kind of text, not by the person: likeness of the use (cosine) of V4 for Italian and the mean of all texts .52, English .90, code .86.
* **A profile does not make V4 smaller**: the best 60 GB of experts for a kind of text cover 68 % (English), 77 % (code) and 83 % (mathematics) of its uses. The rest would come over the network.

## 3.2: heat (Dec 26; `v32b/joule`, `v32b/cool`)

* A fast core of the M4 takes 5 W at 4 GHz, a slow one .55 W at 2.8 GHz, and needs 2.7 times less energy for the same work. The chip gets about 2.1 °C warmer per watt.
* First regulator: steps by the watts of the last seconds. It kept 6 to 7 W and still came to 62 to 65 °C, because other programs heat as well. So the engine asks the sensors now
  (IOKit, 24 places called tdie, 17 ms for all, from a thread of its own once per second). Law: watts = away + .3 (58 - hottest), away moves slowly with the same difference, steps
  follow the watts. 53 to 59 °C from the second ten seconds on, no pauses.
* **Waiting costs as much as working**: threads that wait for each other in a loop take full power. `ldaxr` + `wfe` instead: 9 % less energy for the same speed (10, 50 and 300 µs before that
  make no difference).
* A slow core gets hardly any work done when a fast one waits for it, so the shares of a pass are taken from one counter, never given out before.

## 3.2: lighter copies (Dec 26; `v32b/light`, `v32b/four`, `v32b/kinds`)

* The harm of a coarser step and its size are the same function of the bits for all experts, so a table is enough and the weights are never read twice.
* I expected a divergence of .04 to .11 for V4 at 70 to 85 GB and measured .48 to .81: the estimate added the harm of single experts, but errors of many layers grow with each other.
  Always measure a whole copy.
* Qwen4 35B at 15.4 GB: .55, with subjects .51, for texts like the counted ones .19. V4 (experts on the disk only, six texts): 85 GB .48, 70 GB .81, 60 GB 1.19, 50 GB 1.69.
  Italian suffers twice as much as the mean, and the statistics of V4's compressor had no Italian at all (its own divergence there is .18, in chats .012).
* So V4 below 104 GB needs a new compression on a GPU, with several languages among the samples: 20 to 30 units, and even then 82 GB would be about .15 and 70 GB .25.
* 250 real experts of V4 packed and unpacked: the same bytes, .898 of the size, so 102.8 GB for the whole file.

## gpt-oss (Dec 26; `oss`, branch v34)

* The experts have 4 bits (0 1 2 3 4 6 8 12 times a power of two for 32 inputs) and stay as they are. Everything else is ours. First file: divergence .086 in four texts of 160 tokens.
* **What causes it** (`parts.py`: all variants at once through the original in FP32): the first table .072 (!), inputs of the attention .026, its weights .017, inputs of the experts .010,
  keys and values .009, inputs of the second matrices .007, last table .0005.
* **The states begin at a size of 2.6 and end at 520.** The first layers hear every error in the token vectors, above all in dimensions that hardly change. A step for every dimension
  after its spread: .072 -> .008 with the same bits, .0035 with 1.6 bits more.
* **63 % of the energy of what the attention gets is constant**: a few dimensions are always far from zero. Without their mean and with steps after the spread .026 -> .004.
* All together .013.
* The real file: .0067 in the answers of 16 conversations (`check3.py`), .055 in the marks and questions before them, .023 all together. The estimate of .013 came from the ends of
  conversations, so it was too good for whole ones. A model hardly learns to expect a question, so differences there say little.
* **Who stays in memory** (`routes.py`, `policy.cpp`: 14,320 tokens, 390 of 768 experts fit): a half-life of 8 tokens gives 8.4 reads per token, LRU 8.7, 16 tokens 9.4, perfect foresight 3.4.
  Mixtures and the subject of the conversation bring nothing.
* The 4-bit numbers have an entropy of 3.78 bits, stored 4.16 with their scales (`entropy.py`): packing without loss would save 8 to 9 % and cost 5 to 6 ms of a fast core per expert. Not done.
* **Forecasts that learn** (`walk.py`, one token after the other, a fixed text): 8 GB 38.7 -> 33.2 ms and 5.8 -> 3.0 reads per token, 6 GB 84.3 -> 68.4 and 16.0 -> 10.5, 4 GB 173 -> 151 and
  35 -> 27. In **whole answers of the server** only 6 % (8 GB) and 4 % (6 GB), with 46 % and 31 % less reading: the misses come later, so the processor waits for more of them.
  Measure answers, not only tokens. What could bring more: read the sure ones earlier, not fewer.
* **The same file on a free Colab machine** without a GPU (2 cores, 12 GB): `colab.sh`, 15 minutes and the same SHA-256; on the MacBook Air 2.3 minutes. `hf download --include A B` takes B for a file name: write
  `--include` before every pattern. A `git pull` in the terminal is quick, but tmux still shows its name while the next command runs.
* The tests on GitHub took 46 minutes on the Mac with an Intel processor, 2,380 seconds of them tests. In shares (`tests/share.py`) three machines need about 20.

## 3.6: the neural engine (Dec 26, 22:40 to Dec 27, 07:30; scripts in `v36/`, branch neural)

What is in the program stands in `docs/architecture.md`, section 8, and the numbers in `docs/results.md`. Here is what else was tried, and what went wrong.

**The engine itself (M4, Core ML, macOS 27; `ane/run.mm`, `many.cpp`, `dyn.py`, `forms*.py`)**
* 6.5 to 6.8 TMAC/s for products of 1,024 x 2,048 x 2,048 in half precision, against 1.25 on the GPU and about .9 on all cores (SME2, 4-bit weights). The best form is a `matmul` or a 1x1
  convolution whose weights are an *input*: nothing has to be compiled for a file. More than 2,048 inputs or 12,288 results per product get slow or go to the processor without saying so: cut.
* A call takes .1 to .3 ms, so it helps from about 200 rows on. For one token it can never help this way. Compiled layers with fixed weights could, but a file of 17 GB would need a second copy.
* Input and output are IOSurfaces, the columns of the stride are padded to 64 bytes. Handing over a surface instead of copying saves 1.5 ms for each block.
* The heat is a third of the processor's for the same work: 17 W instead of 14 W, for a quarter of the time.
* Core ML writes to the error stream; `CFLOG_FORCE_DISABLE_STDERR=YES` before the first call ends that. An app with a signature needs `disable-library-validation` to load our library.
* While a text is read, Core ML holds 110 MB of small allocations (the list of all operators of its language), found with `MallocStackLogging=lite` and `heap -s`. They go with the last program.

**Errors of the night, in the order in which they were found. None was published.**
1. Groups of more than 1,024 rows for one expert wrote beyond a sheet.
2. A table of Qwen4 with 12,352 columns was cut at 12,288. All numeric tests passed, because small models have small tables. **Reading one real answer about a real document showed it.**
3. A text too long for the memory went the old way without a word. Since then `stats()['neural']` says how many rows were helped, and the tests ask for it.
4. The count of the memory forgot 100 MB of states, so texts of 130,000 tokens never went to the neural engine. Too low a count only showed when it was made wrong on purpose.
5. V4's kind wrote outside its memory when a long text began in the middle of a block.
6. On Linux with ARM processors the branch did not compile: `float16_t` in a header without the flag for it.
7. A click on *Read all of it* was lost if the model was still loading.
8. `/web` took an address in octal numbers for a public one.

**Wrong diagnoses.** Three times I named a cause for a slow step before I had measured the whole program: too few threads, 3.6 ms per product, lost pages. The real one was the first layer, which
reads its experts from the disk while nothing else can begin. A processor that is busy for 40 % says nothing without the clock of each core. Measure in the whole program, and change one thing.

**Thoughts (`think/`)**: 14 questions with a known answer, Qwen4, 1,000 tokens at most. Without a first sentence 7 of 7 and 843 tokens on average; "write every step only once, check the result
once" 14 of 14 and 572; a more drastic one 387, but only 11 of 14. So the careful one is in.

**Quality (`quality2.py`, `oss/answer.py`)**: the way of the neural engine is at least as close to exact numbers as the one of the processor, because it adds up in half precision but
multiplies unrounded weights and inputs, while the processor rounds inputs to 8 bits. gpt-oss was compared with the original of OpenAI in FP32: .0115 for both ways in answers of 743 tokens.

**Other things that brought nothing**: starting the temperature regulator earlier; slow cores beside the neural engine (2 to 3 %); the GPU beside it (same memory, more heat).

**GitHub**: a job on a Mac with an Intel processor stood still for 40 minutes and did not even react to its end; no log. The commit before had passed there 40 minutes earlier, and only
texts and the version were new. From 3.6.1 on every file of tests has a time limit and shows where it waits.

## 3.6.1: waiting, heat, guesses (Dec 27, 09:00 to 21:00; scripts in `v361/`, branch next)

What is in the program stands in `docs/`. Here is what else was found, and what went wrong.

**Where the waiting came from (`lag/`, `doc/`, `far/`)**
* The whole computer was slow because the engine had filled its memory: the system had packed 7.9 GB of other programs, and every click had to unpack some of it. The buffer for experts now grows only
  into memory that nobody needs, and gives back when the system unpacks more than 16 MB in a quarter of a second. Then .4 GB were packed. The price: right after that Qwen4 is up to 28% slower.
* Reading ahead warms the chip. The heat control then slowed the engine down exactly when the question came. Now it knows who waits.
* Apple's text recognition is prepared once for every new program, 28 s. Two processes that did this at the same time got errors, and each picture left 3 MB in the cache.
* With 8.59 GB as the limit the memory went up to 9.01 GB for tenths of a second if every message brought a page. Now 8.62 at most.
* WebKit: `Blob.stream()` fails above 128 MB, there are six connections per host, and the timers of a page that nobody sees tick once a second: a time measured in a hidden window is wrong.
* Reading weights ahead with a third thread, or more of them at once, brought nothing: 28.0 and 28.1 tokens per second.

**What limits one token (`pre/`)**: a pass of 25.8 ms has 7.44 ms of experts. For each thread that is 5.68 ms of products, .83 ms of waiting for the disk, .10 of floats. 90% busy. The same panel once more, from the
first cache, is only 8 to 10% faster, and prefetching 512 to 4,096 bytes ahead changes nothing. So it is arithmetic: unpacking the weights. Neither the memory nor the division into tasks.

**Two rows at once (`two/`)**: 1.21 to 1.26 times one row on a fast core, in the whole model 1.33 at full power and 1.38 to 1.46 with `cool`; before 1.55. It only worked when everything stayed in registers. The
small cores need short chains of dependent steps, so the parities are made from lanes that nothing has changed yet. In one giant function the compiler ran out of registers: a function for each size.
The first measurements of the ratio were wrong, because my loop took rows back and read them again.

**Heat (`small/`, `lag/`)**: one thread in a higher class raises the clock of all fast cores. With all of them in the same step: 18.1 instead of 17.2 tokens per second at 58 °C, .290 instead of .380 J. The quiet class
has 65% of the full speed for a third of the power. With `auto` the same answer varies by 30% between two runs. So variants are compared in alternating blocks with `full` or `cool`.

**The layer that guesses (`scout/`)**
* Its files do not say how the state of the model enters. Found by trying on five answers: the four branches after the last layer are added up, divided by 4. Without the division 66.6% of its guesses were right,
  with it 77%, with our table of 65,536 tokens 72.9%, after rounding 71.5%.
* Its probabilities are honest: of the guesses with .65, 60% are right, with .85 74%, with .94 92%. The scheduler can rely on them.
* Making it smaller costs too much: with 4 of 8 experts for a token 62.6 instead of 66.6%, with 2 56.4, with 1 44.2, without 38.2. With the 128, 64 or 32 experts that are used most 63.7, 58.2, 54.6. (Before the division by 4.)
* What it can bring depends on the price of the second row: with 1.55 times 0 to 15%, with 1.33 11 to 32%, with 1.2 19 to 43%, depending on the text.
* A token of the text as another candidate would bring 73 to 75.5%. Not in the program.
* The first table, from the texts of macOS, was good for English and programs, 98% of the tokens, and weaker for Italian: 85 to 93%.
* **Times that learn wrongly.** The scheduler measures passes with 1, 2, 3 .. rows. After a cold start the first passes wait for the disk. A pass with two rows then looked as cheap as one with a single row, so guesses were
  tried that did not pay: 347 tried, 87 right. When another program took memory back it was the other way round: 9 guesses in 397 passes. Now passes with one row say how fast the computer is, and the others only what
  their size costs against that.

**The layer that guesses learns (`again/`)**, everything in numpy on the MacBook Air. Five answers that it never saw, guesses that are right for the first, second and third token of a line, and how many tokens a line of three brings:

| | first | second | third | together |
| --- | --- | --- | --- | --- |
| original weights, table from the texts of macOS | .722 | .670 | .663 | 1.53 |
| original weights, table from the model's own answers | .746 | .688 | .684 | 1.61 |
| trained with 28,000 tokens | .768 | .699 | .687 | 1.68 |
| trained with 67,000 tokens, 16,000 of them answers | .764 | .700 | .693 | 1.67 |

* The table: every token counts that is among the best 64 of the model anywhere in an answer, and the fourth root of how often instead of how often. Tested with texts that were not counted, Italian goes from 92.0 to 97.5%.
  With the plain counts 94.9%.
* Answers teach more than other text (loss 1.26 → .84 with 16,000 tokens of answers, 1.00 with 11,500 of other texts), but cost several times as much to make: 25 tokens per second at 58 °C, against 85 when it only reads.
  After 28,000 tokens more of them hardly help. What is left is what a single layer cannot know.
* Steps of .001 of the size of a matrix are good, .002 are worse (loss .80 instead of .76). The experts need no memory for their steps: rows are divided by the usual sizes of inputs and gradients, all experts together.
* Teaching the second and third guess of a line from the layer's own states, with the first right one taken as given, costs three times as much time and is why the later ones do not fall behind.
* Rounding with the settings of the original weights: 78.5 → 77.3% (before 72.9 → 71.5). With steps five times as large the file has 48 MB, and 60.9% are right.
* **How to draw.** One random number for all tokens, in the order of the scores: 74.4% of the guesses agree with what the model draws at a temperature of .6, and 70.3% at 1. The most likely token without any dice: 76.2 and 75.4%.
  A time for every token (Gumbel): 76.1 and 73.7%, and if the layer that guesses uses half of the temperature 76.9 and 76.8%. It is less sure than the model, so it should be bolder. That is in the program.
* Its probabilities stay honest after the training, for answers it has not seen (offset .09 and -.05). With texts of the training among the tests the offset looked like .7, the scheduler tried too many guesses, and the speed fell from 36.6 to 36.0.
* 8.6 GB for the model and 8 GB for the training do not fit at the same time.

**A download that never ended (`hang2/`)**: a small file with a wrong checksum hung in one of eight cases, in 3.6.0 as well. Pieces that had arrived and were thrown away again were counted twice. 160 times without a fault since then.

**Letters that arrive in pieces**: a token can end in the middle of a letter. The server sent a replacement character for each of its bytes when an answer stopped there. Now what is no whole letter waits, or is left out at the end.

**Short summaries (`doc/`)**: "in five points" does not need 22,000 tokens. The passages that together hold the most of the words that come up again and again, the beginning of the file among them, 5,000 tokens: 10 instead of 49 s, and
all topics are there. A greedy cover. Without the rule that a word everywhere says nothing it only took headings.

**Another project's cache and the graphics unit (`metal/`)**, for the question whether version 4 should compute there. [MoEShift](https://github.com/davide-troiani/moeshift) (MIT) runs Qwen4-35B-A3B in 3 bits on the GPU of a Mac and keeps two
groups of experts for every layer: those used last, and protected ones. None of its code is here. Its rule and ours were run over the same choices, 15 texts of 1,536 tokens, experts read per token:

| experts in memory | 819 | 1,365 | 1,989 (4 GB) | 3,510 (6 GB) | 5,850 (8.6 GB) |
| --- | --- | --- | --- | --- | --- |
| used last | 100.7 | 69.9 | 45.8 | 18.9 | 4.2 |
| two groups for each layer | 91.5 | 63.7 | 44.6 | 20.1 | 5.5 |
| ZeroDRAM, uses with a half-life of 8 tokens, all layers together | 99.0 | 64.7 | 44.2 | 18.6 | 4.2 |
| who knew the future | 55.5 | 34.0 | 21.3 | 7.7 | 1.6 |

* A sum of a short and a long memory, 4 tokens + .1 times 64, and a clock for each layer: 4 to 8% fewer reads, 1 to 2% more speed. Not in the program.
* A token of Qwen4 takes 30.3 ms and 3.2 for the choice of the word. The experts are 12.1 of it. So a GPU that has only the experts wins little, and each of 40 layers would wait .08 to .16 ms for it. It is everything or nothing.
* All products of a token (1.49 GB of matrices and .48 GB of experts, `token.mm`, the sums are the same integers) on the 8 cores of the GPU of a MacBook Air M4: 25.7 to 28.1 ms. The processor needs about as long. The GPU reads at most
  95 GB/s (`wide.mm`), so no program can do it in less than 21 ms: 48 tokens per second are the end for these weights without guesses.
* But it needs less energy: 10.1 W and .26 J for the products of a token. The processor needs .50 J for a whole token at full power and .36 J at 7 W, 19 tokens per second, 57 to 61 °C. After a minute at 38 tokens per second the GPU had 64 °C.
  The two counters are not the same, but the temperatures agree with them. An estimate for long answers at the same temperature: a quarter to 40% more. All of the pass has to be written again for that.
* Two people measured MoEShift on small Macs: 15 to 20 tokens per second on a MacBook Air M4 with 24 GB (issue 23, version alpha 8), 27.7 on an M1 Pro with 16 GB (issue 33, alpha 13). ZeroDRAM 3.6.1 on a MacBook Air M4 with 16 GB: 36 for answers of 200 tokens, 21 to 23 for long ones.

**Wrong on the way**: a comparison in the hidden window of the app (answers of different lengths); a comparison with an old server that still answered on the port; a test with an identity matrix that is no valid file.

## 3.7: Qwen4 sees (Dec 27, 21:20 to Dec 28; scripts in `v370/`, branch v370)

**What it is.** The part for pictures of Qwen4-35B-A3B: squares of 16 x 16 pixels, 27 layers with 1,152 numbers and 16 heads, 4,304 in between, then four squares become one vector of 2,048. 893 MB in bfloat16. Text
rotary positions have three parts (time, row, column) while a picture is read, and go on after it at the start plus the larger side. Our file of the model has its 2,048 numbers in another order than the original (sorted, so that
panels need fewer bits), so the eye writes its result in that order.

**First in numpy (`vit.py`), then in the engine**: the engine with exact weights gives the vectors of numpy, and the model names shapes, colours, the total of a receipt and the title of a chart.

**Rounding (`round.py`, `mom.py`, `grad.py`, `pack3.py`)**
* Whole numbers with a factor for each input and output, as for the experts. Weights are rounded one input after the other, and what an error changes goes into the next ones (second moments of the inputs, from 46 pictures: 41 user
  pictures of macOS, which are not here, and five of our own).
* How much an output matters was measured from the end: gradients of random directions of the result through all layers. With them, and with sorted columns, the vectors of five pictures are off by .106 to .170 of their length at 4.98 bits, 287 MB.
* Files of 250 and 203 MB (4.5 and 3.7 bits) were made on the way. Nobody has judged how they read.
* Sums must fit into 32 bits, so the numbers of a matrix must not get too large: `L` in `pack3.py`.

**The error of the vectors says little, reading says a lot (`reads*.py`)**: how surprised is the model by the text that stands in a picture, token by token? See docs/results.md.

**How many tokens (`auto.py`, `auto2.py`)**: the original takes as many as the pixels allow. More are not better. With small print the right number is where a letter has 12 pixels or more; below, words get lost. The rule that agrees with that:
make the picture smaller and larger again, and look which 32 x 32 places lose more than 30% of their contrast. The errors of a whole picture say nothing: a page is mostly white.

**An answer about a receipt began with a wrong word** ("a registration form") in 8% of the draws at a temperature of .6, with the exact eye in 1.4% with 256 tokens, 4.5% with 400, 10.8% with 1,024. So it is the model, and everything after the first wrong word is
invented to fit. At .3 it never happened in 8 answers. The page takes .3 for pictures when the model does not think first.

**The neural engine could look, too (`net/`)**: programs of our own take .3 s for 1,024 squares, where the processor needs .7, and 1.9 s for 4,096, after .4 s for loading them, and the processor stays cool. Not in the program: the bits would differ again.

**Pages of a PDF as pictures**: 1.6 megapixels are enough for print, 784 tokens at most. A page that was named goes alone: other passages made the answers worse. Adding the page to the old question made the model read everything again (11.3 s until the first word);
as a new message it takes 6.7 s for two pages.

**A fault of 3.6.1**: a regular expression with `g` keeps its place after `.test()`, and `matchAll` begins there. So "explain page 5" found no page.

**Letters of other scripts (`stray/`)**: twelve Italian answers with 5,040 tokens at a temperature of .6. In 344 places letters of other scripts had more than a thousandth of all chances before the draw, up to .15, mostly Chinese words with the right
meaning. After top k and top p that makes one slip in 38,000 tokens. In none of these places the model was sure of them (more than .5), so the rule "only if sure" would have caught all of them.

**Is the small eye as good? (`eye/reads3.py`, `eye/quiz/`)** The first reading test used texts of which three had a part in the rounding, so four new ones were written: 12 of 500 tokens wrong instead of 10. The quiz, 28 drawings and 40 questions: original weights with the
number of tokens of the original rule 32, with ours 31, the small eye 33. Mostly the same mistakes: p-xylene is toluene, benzoic acid is salicylic acid, cyclohexane is benzene. An answer with a small "f" instead of a large one costs 4 of loss, so the mean loss says little here.

**Short thoughts (`brief/`)**: the engine looked for the token that begins thoughts in the answer, but the chat format of Qwen4 has put it into the prompt already. So the limit never applied. And a message that ended inside of its thoughts
had no text at all. 26 questions with known answers, automatic power: a limit of 1,000 tokens 25 right, the answer begins after 16.5 s on average; 500: 25, 10.2 s; 250: 24, 7.8 s. 200 seeds give the texts of a plain version.

**More words for the same energy.** The power of the whole computer (sensor PSTR) counts, not the counter of the process: that one misses the memory. The sensor lags for seconds, so only windows of 9 to 12 s after the first 5 count.
An idle computer with a dark display: 0.98 W.

| what was tried | result |
| --- | --- |
| Fast cores only coordinate, slow ones compute (`roles/`) | the cores need .310 J instead of .481, but over three minutes the computer writes less: 18.2 passes/s at 14.5 W against 19.8 at 13.6 W |
| Two more threads that never get more than the class of long tasks | two rows: 26.5 → 28.6 passes/s, 1.12 → 1.05 J. **Taken.** All ten high: 28.0; 4 high and 6 low: 28.3 |
| Deadlines for the threads (work intervals), tiers of latency and throughput | no influence on the clock: utility always 15.3 passes/s, interactive 31 to 34 |
| The products on the GPU (`g4/split`), steady state | one row 23.2 ms and .546 J against 18.7 ms and .581 J of the processor, two rows 31.1 ms, .766 J against 25.6 ms, .716 J |
| The GPU at a steady pace, one pass every 50 or 70 ms | it works at its highest step and is off in between: .51 and .49 J for the products alone, a complete pass of the processor in automatic mode needs .64 J |
| More memory, 10.2 GB instead of 8.6 | 39.7 → 40.0 words/s |
| Looking one or three layers ahead for experts | no clear difference between 4.3 and 8.6 GB |
| The best possible agreement of guess and model (`again/couple4.py`) | tests .747 → .749, own answers .784 → .786, a story .596 → .601: nothing to gain |

Net energy of a pass in J at the class of slow cores, of long tasks, and at full power: cores .063 / .164 / .428, the rest of the computer .167 / .32 / .37; 7.9 / 15.2 / 34.3 passes per second. The three lie on one line, so mixing them brings nothing.
Of the time of a thread 70% are products, 20 to 25% waiting for blocks and tickets, 6% everything else.

**GPU operations of an M4 with 8 cores (`g4/ops`)**, 10⁹ per second: fma of 32 bits 1,170 to 1,465, of 16 bits 1,410, products and shifts of whole numbers 235 to 373, conversions 375, `unpack_unorm4x8_to_float` 480 or more. It sees what the
processor writes only in lines that it has not read since the last flush; a barrier of Metal 4 with `MTL4VisibilityOptionResourceAlias` makes a round trip in 4.6 µs.

**Lag (`lag/`)**
* Other programs: one that draws 60 pictures per second with 7 ms of work each has 0 late ones of 780 while the engine writes (3.6.1: 1), 0 while it reads or opens a model.
* The page: groups of words came every 36 to 61 ms (99%: 66 to 122). Marks were seen raw and jumped, tables and formulas were missing until their end: up to 1.35 s without anything new. Every drawing made all messages again: 190 ms with 400
  of them. Now 95% of all steps come within 41 to 70 ms, the longest pause is .1 s, and .4 s at the second line of a table; drawing again takes 4 ms.
* After a long reading the first 10 passes take 100 ms instead of 30: 1.8 GB for the rows of the text come back to the experts and have to be filled (.6 s of the disk). Other rules for what comes first, or for how much the text counts, changed
  nothing (`lag/passes.py`).
* Measuring wrong: a hidden window never draws, so `requestAnimationFrame` has to be replaced; a loop that waits for messages takes a core from the engine, 25 instead of 35 words/s. A timer of the program that calls the page does not.

## 3.8: a million tokens (Dec 28, 04:00 to 07:30; scripts in `v380/`, branch v380)

**What a long conversation costs.** Qwen4 looks back in 10 of 40 layers, and every token chooses 512 groups of 4 there, with 4 questions each, by an index of 128 bytes for a group. So of 11 KB for a token only .5 are needed to choose.
131,000 tokens with 3.7: 263 s to read them, then 12.0 tokens/s, 1.41 GB.

**Traces of real answers (`trace.py`, `sim*.py`)**: after 524,288 tokens a token wants 4,200 to 6,700 parts of 16 tokens in all layers together. Most of them were wanted by one of the last tokens, too: with .5 to 1 GB for what was read, 392 to 657
have to come from the disk. The hits grow slowly with the memory, the experts need it more, so the memory for the parts grows with the square root of what is in the file, 160 MB × bytes.

**The disk (`io/`)**: single parts of 16 KB 1.04 to 1.15 GB/s, 63,000 to 70,000 a second, the same with 8 and with 64 threads. Pieces of 2 MB 2.1 to 2.2 GB/s. A part across the border of two pages costs twice as much, parts of 32 KB that are not on the
borders three times as much. So a part is one page, and its scales, 1% of the numbers, stay in memory with the index. A layout by layer would save at most half of the time for reading parts: not done.

**The search (`bench/search.cpp`)**, 8 rows against 32 keys: 97 ns in the matrix unit while the keys are in the cache, 178 from memory. The float part, 4 questions together and scales, took 161 to 308 ns until a sample of 4,096 groups said what a good
score is: whatever is below needs no more work. In 6 of 1,000 searches the sample had promised too much, they run again.
`-march=armv9-a+sme2` makes illegal instructions on an M4: it has SME without SVE. `armv8.6-a+sme2` is right.

| | 3.7 | 3.8 |
| --- | --- | --- |
| 131,000 tokens: reading | 263 s | 214 s |
| words/s after that | 12.0 | 20.4 |
| 524,000 tokens: words/s | – | 15.3 to 16.9 (first version 8.7) |
| 1,045,000 tokens: second half read | – | 1,458 s |
| words/s after that | – | 11.8 at once, 13 to 21 later |
| saving 139,000 tokens | 1.5 GB | 70 MB |

A pass with 524,000 tokens, 56 to 58 ms: choose 5, gather 13 to 15, experts 18 to 20, first halves of the experts 13 to 15.

**What it finds (`ask.py`, `page/near.py`)**. A note hidden in a million tokens was found if the question named its subject, or not at all. The model says "there is no such note", quite sure of itself. With the passages of the page's own search
beside the question: 5 of 5, and a sixth question without an answer in the text got "no information". They cost 517 to 1,046 new tokens, 7.6 to 9.2 s at a million (of 9.5 s: choose 1.9, gather 3.7, the experts most of the rest).

**The search for passages (`page/quiz.py`, `page/vary.py`)**: stems of 6 letters swallow the difference between *referenced* and *reference*. Whole words besides them, weighted by how much rarer they are than their stem: 20 → 22 of 34 questions about the
manual within 1,200 tokens, 24 → 25 and 23 → 25 with other limits; notes in Italian 28 → 27, 28 → 28, 28 → 28 of 32. Powers of 1.5 and 2, the original formula of BM25, other saturation: no better on both. Very rare words first: +1 and −3, so only
for the passages beside a text that was read.

**A wish for a summary, or a question? (`page/wish.py`, 180 sentences)** The page looked for *sintesi*, *appunti*, *traduzione*, *test*, *notes* anywhere: 66 of 167 wrong ("Spiegami la sintesi proteica", "traduzione dell'mRNA", "rispondi a queste domande").
Now it takes the sentence apart: does it order something to be made, of the whole, and is there anything else that it is about? 0 of 180 wrong, but the rules were written with these sentences.

**Measuring wrong**: the script of the last measurement did not say `--power auto`, so the chip was at 82 °C for a minute and a half. The server's own default is full power; the app says auto.

**Thoughts in the middle of a chat (`exam.py`)**: the first words of the prompt say whether Qwen4 shall think, so a change made the whole chat new to it. With the words for "none" and thoughts all the same: 16 of 16 right, 5,406 tokens instead of 4,361.
Without thoughts after the words for thoughts: 16 of 16, 1,878 tokens instead of 2,328. In the app with a manual of 250 pages the first thought comes after .8 s, before it was 3 minutes.

**The time for reading (`bench/million.py` on v380)**: 560 tokens/s at the beginning, with 1.2 million tokens half as fast: n / 560 × (1 + n / 2.4e6) s fits all marks from 35,000 to a million within 4%.

**3.8.0 is out (28 December, 08:31).** Merge 6e7cd30, 19 of 19 checks. Normal answers of 260-300 tokens, automatic power, each from a cool chip: 3.8.0 40.4, 42.5, 34.4, 42.0, 39.3, 38.6 tokens/s,
3.7.0 35.9, 39.7, 41.5, 40.5, 38.9.

## After 3.8: where the seconds go before the first word

- **A question in another language than the text** waited 8.5 s: 3.5 s for the other words (60 tokens at most), 4.6 s for the passages. Branch `v381` asks for the words while the question is being written:
  6.0 s with Enter at once, 3.8 s with a pause of three seconds, 7.1 s if the first words say little ("Come faccio a cercare all'..."). To do: leave out words like *faccio, senza, uno, all* (`quiz2.py` tells
  whether the search for passages suffers), and a test.
- **Some passages after 91,000 tokens** (`tail.py`): 20 new tokens .8 s, 253 2.3 s, 452 2.9 s, 871 3.6 s, 2,059 4.9 s, 4,129 7.5 s. Not the disk: with 11.5 GB instead of 8.59 a third less is read and the time stays.
  The disk gives 3.45 GB/s to two readers of whole experts, more readers bring nothing (`io/wide.cpp`).
- **The memory of the neural engine** goes back 50 ms after a text, and macOS needs 1 to 3 s to take it. A text that comes meanwhile waits in `Bridge::kept()`. The page sends long files in blocks with a small pause, so
  every block waits .7 to 1.5 s. With `moment.patch` (the memory stays for two seconds, or until an answer begins) blocks are read 6 % faster (605-631 against 577-586 tokens/s), but a question in the middle of the
  reading gets its first word no sooner (3.2 to 5.0 s against 3.3 to 3.7 s). Not in the engine yet.

# 3.8.1: a real predictor for gpt-oss, and what a word costs (Dec 28)

**Where the time of gpt-oss goes** (real answers, 8.59 GB, full power, cool): a pass with 1, 2, 3, 4 words takes 24.8, 40.5, 42.4, 49.6 ms (median; the mean of
one word is 35.1, because 3 of its 96 experts come from the disk). With 12.2 GB, when nearly all experts are in memory: 19.4, 28.6, 36.1, 43.5 ms (mean of one
word 21.9). Then the choice of the word: 3.9 ms for one state, 1.75 ms for every other one in the same look, since the whole table of 201,088 rows is read.
For Qwen4 the choice takes 2.8 ms. So there are three brakes that have nothing to do with each other: experts that are missing, the look at the table, one word per pass.

**Trained predictors** (`draft.py`, `accept.py`; twelve new answers, 8 in Italian, 667 places, the random numbers of the answer as the engine uses them). Right up to
place 1, 2, 3, 4: DFlash (z-lab, MIT) .712 .445 .289 .175, 2.91 words per pass; DFlare (AngelSlim, Apache-2.0) .757 .514 .315 .201, 3.09. The table of the 3.8 is
right in 40% of its guesses at best. DFlare it is. `trim.py`: a block of 4 or 5 is as good as one of 8. A window of the last 64 tokens alone loses a lot
(.520), but the first 16 tokens and the last 256 lose nothing (.722 .512 .310 against .728 .509 .307). Plain 4 bits: .725 .480 .259. No layer can be left out.
When it is 99% sure (half of all places), it is right in 97%. `policy.py`: with that, 80 to 83% of the guesses that are worth their time are right.

**A quick look** (`sieve4.py`): 16 strong directions of the states with 8 bits each, the rest in groups of 1 to 16 numbers with 16 centres (4 bits), a scale for every
word; 192 bytes a word for the first look at all words, 192 more for the second one at the best 2048, exact scores for the best 128. 39 MB are read in place of 290.
gpt-oss: no word of the nucleus was lost in 1,024 states. Qwen4: in 2 of 1,800 states, and both were frequent words with long rows ("."), so a fixed list of
frequent words must always come into the second look.

**A lighter file** (`v390/README.md`): 8.46 GB, all of it in memory. **A block without the trellis** (`v381/joint/`, `src/joint.hpp`) costs .1 to .2 bits a weight and takes a third less time in a product: an expert with 2.69 bits .073 ms with 10
threads and one word, the exact one .114.

**In an open server** (`v381/time/eight.py`, eight questions, up to 300 tokens, 8 s between them, automatic power): gpt-oss fast with the predictor median 58.0 and 53.6 (41 to 81), without it 55.9 (52 to 63). So the predictor halves the
passes and gains next to nothing on average: passes with three or four words cost 28 to 34 ms instead of 16, the network 4 ms every time, and in half of all answers too few guesses are right. It chose the best number of guesses against the
speed that it had, not against the speed that it would have without the network. `Scheduler::judge` compares with the latter, and lets the network rest.

**Qwen4**, the same eight questions, 3.8.0, new, new, 3.8.0: 35.7, 42.7, 41.8, 32.5.

**The first word** (`v381/time/ask.py`, in the real page, eight letters per second): .42 to 1.3 s with 3.8.0, .21 to .28 now, since the question is read while it is written. `v381/time/typing.py`, the server alone: all at once 330 to 550 ms after
Enter; the question read word by word before, 160 to 236 ms for the last word and the marks before an answer; everything read, 43 to 58 ms. What remains is experts from the disk, 200 of them for ten tokens. Reading the marks with
the first word brings nothing, as their experts depend on what stands before.
An error on the way: at Enter the page broke off a reading that was nearly done and began again (.46 s). Now it keeps one that reads the beginning of this very question, and the scheduler lets a request wait for the reading of its own beginning.

**Swift Qwen4** (`v381/time/think.py`, twelve questions with one right answer, deep thoughts): 12 of 12 right for both, 5,568 tokens instead of 6,055, thoughts 4,479 letters instead of 5,680, 160 s instead of 194.

**Clocks in the scheduler** (23:33, open server with the app's own memory plan, automatic power, eight questions of `eight.py`, ms). gpt-oss fast: a pass with one word 13.2 to 15.5, two 19.0 to 21.9, three 25.8 to 29.4, four 31.1 to 35.0;
the network 4.4 every time that it is asked, its three choices .8 to 1.5; the choice of the words .6 to 1.1 per pass; everything else .0. With `judge` it is asked in 24 to 104 of about 200 passes where it does not pay, in 92 of 93
where it does. Words per second: 23.4 (the file came from the disk), 60.9, 79.1, 66.4, 69.8, 60.6, 73.9, 89.8, median 68.1. So the 5 ms per pass that were missing in the sums of the afternoon were the guesses that did not pay, and the
limit of 8,000 MB.
Qwen4, the same plan: one word 24.2 to 26.4 (22.0 when all experts are in memory), two 31.4 to 42.3 (27.1), three 43.4 to 58.2, four 51.7 to 68.3. Every further word waits for experts from the disk: that, not the products, is what makes
long guesses dear. The scout .8 to 1.2 for a guess, its choice .2, the choice of the words .8 to 1.3. Words per second: 24.6 (cold), 50.1, 45.0, 47.9, 54.4, 44.8, 60.3, 54.8, median 49.0.

**The tables** (`bench/open.py`, eight other questions, 150 tokens, automatic power, 8 s between them): Qwen4 with 8 GB 41.2, 3.8.0 37.5, again 42.2; 6 GB 31.9; 4 GB 18.0. So the gain is 11 to 24%, depending on the questions.

# The lighter gpt-oss cannot program (Dec 29, 00:16)

One whole answer of the new file in the real page was a function for the longest palindrome that could not work. So `v390/code/code.py`: 16 small tasks, every program is run. Exact file 16 of 16, lighter file 4, with short thoughts 5, Qwen4 14.
With the network, the sieve and the neural engine switched off the lighter file writes the same words, so it is the file. `codekl.py`, `talks.py`: divergence .025 in talk, .036 in Italian, .076 in mathematics, .26 in code. `uses.py`, `who.py`:
235 of the 768 experts work nearly only for code (65% of what code asks, 5% of what talk asks), and these have 2.1 bits on average, those for talk 3.9. 74% of what code asks goes to lighter experts, 27% of what talk asks.

What was wrong with the way there:
- the texts for the rounding were 184 conversations, few with code, and the harm was summed up over all words. An expert that is asked by a few words only gets few bits, however much these words need it. The sum must be taken for every kind of text, and the worst
  kind must count.
- the texts of the test had the same shares, so the average hid it. 700 questions with one letter as the answer do not ask the experts that write.
- the numbers were known before anybody had read a whole answer. The rule from now on: 16 programs, some mathematics, some Italian, beside the original, before a file leaves the machine.

The first 120 of the lighter experts by their share in code would bring the exact ones to 76% of what code asks, for .85 GB more (9.3 GB).

# 3.8.1 is out (Dec 29, 04:22)

All 31 groups of tests passed on the Mac (slow cores), and all checks of the pull request. In the real page: a document of 113,000 tokens read in 184 s, the first word 3.2 s after Enter, the right answer; a reading that 3.8.0 had saved is used by
3.8.1 (60 KB of text ready in .8 s, first word .14 s). Swift: 15 of 16 programs right.

# Where the bytes of a word go, and what others do (Dec 29, morning)

**Qwen4's dense part** (`v390/qwen/bits4.py`): 1,191 MB in our file. 30 layers with a recurrence: the matrix 2048 -> 12,352 has 16.7 MB (5.3 bits), the one back 6.6, gates and router 7.0. 10 layers with attention: 13.5, 6.5, the same rest. The
n-grams' matrix 16 MB. ISTA's own GGUF files (`v390/ista/gguf.py`, only the heads are read): recurrences 4.8 to 5.5 bits, attention 4.6 to 6.1, gates and the shared expert 8.4, routers not rounded at all. So their dense part is no smaller
than ours, and there is nothing to gain by copying their choice.

**Public predictors for Qwen4**, from their cards: DFlash 2 of RadixArk (5 layers, .79 GB) has 2.8 to 3.0 words a pass in talk, 4.5 to 5.8 in code and mathematics, with 7 guesses; DSpine 2 of Tencent 2.7 in talk, 4.25 in the mean of eight
tests. The scout of our file is right in .768, .699, .687 of its guesses at places 1 to 3, that is 2.7 words a pass with three. In talk there is nothing to gain. For code and mathematics it has not been measured. A row more costs 5 ms, and 10 to 13 if
its experts come from the disk: that is what limits long guesses here, not the guesses.

# Muse Glimmer 1.5 (Dec 29, morning)

**The predictor with the true weights** (four whole conversations, three answers of the model itself and one text with code; the network as published, states of the original; 176 places, only while the text is what the model says itself, so this is what
an open conversation would see at best). Right up to place 1, 2, 3 ..: 15 empty places .85 .70 .66 .63 .59 .53 .52 .48 .47 .44 .42 .41 .39 .39 .39, 7.86 in the sum; 7 places .84 .71 .65 .61 .58 .53 .52, 4.43; 4 places .85 .72 .66 .60, 2.83.
Without the tables of pairs 7.73. With only the first 16 and the last 256 tokens, as in the engine: 7.98 and 4.51, so nothing is lost; with 16 and 64: 3.68. The right word is among the sixteen in .93 .82 .70 .62 .55 .48 .43. On texts that are cut anywhere
it is only 1.68: such texts are no test for a predictor.

**A pass on the Mac** (`v390/muse/make.py`, `pass.py`: four layers of the true shape with random numbers, 2.39 bits stored, 7.8 GB for 52 layers; open, 40 to 54 °C). 1, 2, 3, 4, 5, 6, 8, 12, 16 rows: 107.5, 120.8, 166.5, 185.9, 216.3, 236.8, 285.6, 377.8, 383.3 ms.
So 9.3 words a second without guesses, and 16 rows cost as much as 12: with 15 places a pass could bring 9 words in about 420 ms, 21 a second at best. One row reads 73 GB/s.

**Reading** (`v390/muse/long.py`): the processor alone 111 tokens a second. The neural engine was closed to models with more than 16,384 hidden units because of one array. With 4,096 tokens and three blocks at once: 218, but 3.1 GB of memory for a while; two blocks 221
and 2.5 GB; one block 203 and 1.85 GB. It is one block now. A layer has 484 million weights, .97 GB in half precision, and that is most of it.

**Layers with a window** give back their old records (`zd_session::trim`): 26.6 -> 6.7 KB a token for Muse Glimmer in long conversations. What stays: the last window + 1,024 tokens, and the same before the place where the last answer began.

**What I removed from the Mac**: 776 files of my own experiments, 71 GB by their names, 41 GB on the disk: old tables of n-grams, statistics, clones. All of them can be computed again.

# A finer table of n-grams for Qwen4 is not worth its place (Dec 29, 05:28)

`v390/qwen/harm.py`: our file reads 16 texts of 256 tokens (six answers of Qwen4 itself, two each: Italian, code, pages, public code, public talk), and only the 48,882 rows of the table that they use are exchanged. Everything else is the file of
today. Divergence from the run with the original rows, same first word, loss of the text:

| rows | share of the energy that is lost, in these texts | states differ by | divergence | same first word | loss |
| --- | ---: | ---: | ---: | ---: | ---: |
| original | 0 | 0 | 0 | 1 | 1.4616 |
| 3 bits (7.68 GB) | .0224 | .031 | .0240 | .943 | 1.4737 |
| 2 bits (5.12 GB) | .0787 | .044 | .0367 | .932 | 1.4601 |
| 1.5 bits, rounded once more (3.84 GB) | .1519 | .058 | .0507 | .923 | 1.4765 |
| 1.5 bits, those of the file | .15 | .111 | .1139 | .890 | 1.4446 |

- The file is best with its own rows: the layers after them were fitted while these errors were there. With the original rows it is no better, in no kind of text but the pages (2.19 against 2.22).
- Errors of the table grow into the answers slowly: a seventh of the energy (3 bits for 1.5) halves the divergence. So of the .24 that the whole file has, 2 bits could take away about .014 and 3 bits .027, if all layers were fitted again,
  for 1.3 and 3.8 GB more on the disk. The bits are worth more in the layers.

# Blocks without the trellis for matrices that every token needs (Dec 29, 05:28)

`v390/joint/weigh.py`: all products of a pass, once with the blocks of the file, once with blocks of the same widths that have all their bits (random numbers, a fifth of them with a bit more, so that the error would be the same). Four layers of the
shape of Muse Glimmer, 2.39 bits stored, a cool MacBook Air M4, ten threads:

| rows | trellis, ms | GB/s | all bits, ms | GB/s |
| ---: | ---: | ---: | ---: | ---: |
| 1 | 7.27 | 79 | 6.0 to 6.2 | 101 to 104 |
| 2 | 9.15 | 63 | 6.5 | 96 |
| 4 | 15.5 | 37 | 11.6 | 54 |
| 8 | 24.5 | 23 | 22.4 | 28 |

With one row the memory is the limit now (about 105 GB/s), no longer the arithmetic.

The same with the matrices of Qwen4 that every token needs (1.17 GB, 5.52 bits stored; a joint block has 8 bits at most, so the 0.2 bits more for the same error are lost to the blocks of 9 to 13 bits, and the size stays the same):

| rows | trellis, ms | all bits, about the same size, ms | all bits, one more for every weight (1.32 GB), ms |
| ---: | ---: | ---: | ---: |
| 1 | 13.2 to 14.6 | 12.7 | 13.9 |
| 2 | 14.4 | 13.2 | 14.4 |
| 3 | 19.5 | 16.2 | 17.1 |
| 4 | 21.8 | 17.7 | 18.5 |

- Here the memory is the limit even with one row (81 to 92 GB/s), so the blocks bring less than in a file with 2.4 bits: 3 to 4 ms of a pass with three or four words, about a millisecond of the others.
- The last column could be made from the file of today without any loss when it is opened (bit 1 written down instead of following from its neighbours), at the price of .15 GB of memory.

# The lighter gpt-oss: its experts are to blame (Dec 29, 04:30 to 08:00)

Scripts in `v390/repair/`. The exact file writes 1,354 words of code and mathematics, and the other files say how likely each of them is (`kl2.py`). Divergence, and how often the first word is the same:

| file | experts as published | code | mathematics | GB on the disk |
| --- | ---: | ---: | ---: | ---: |
| the lighter file | 343 | .2145, 86.5% | .0857, 93.1% | 8.46 |
| dense part as published, lighter experts | 343 | .2171, 86.5% | .0827, 93.1% | |
| `v-15` | 580 | .0219, 96.1% | .0120, 97.2% | 9.92 |
| `v-10` | 626 | .0157, 96.5% | .0097, 97.6% | 10.20 |
| `v-05` | 681 | .0077, 98.2% | .0073, 97.8% | 10.54 |
| `v-00`, the lighter dense part alone | 767 | .0034, 98.6% | .0031, 98.4% | 11.22 |
| the exact one | 768 | 0 | 0 | 11.45 |

- **The lighter dense part costs nothing** (.003), though it has 4.9 bits instead of 8 and more. The lighter experts cost everything. 57% of the experts that code asks for are lighter ones, 59% for mathematics, 28% for talk: the texts of the
  calibration were mostly talk, so the experts that only code needs counted for little.
- First I had measured the opposite, and told the user so: `v-00` was an unchanged clone of the lighter file then. **Check that the measured file is what its name says** (`look.py`, `heads.py`: checksums of the records).
- `pick` gives back the experts that lose most per byte, by how often the seven kinds of text use them. The first record of the file stays where it is, since the engine takes the end of the first token table from its place.
- 40 small programs that are run and 40 sums, no thoughts (`exam.py`): `v-15` 38 of 40 and 36 of 40, the exact one 40 of 40 and 36 of 40. The lighter file: 4 of 16 programs.

# MiniCPM5-15B-A2.5B (Dec 29, 05:50 to 08:00; branch mini)

- **Is it good enough?** A GGUF with 4 bits (Q4_K_M, llama.cpp on a machine without a graphics card, no thoughts): 39 of the 40 programs. The one that failed was cut off after 700 words. Its Italian is understandable, with some wrong facts.
- **My reading of its shape** (`tests/test_minicpm.py reference`) against the published code in transformers 5.27: at most 3.1e-6 of a state. The engine against it: 2.3e-4, a divergence of 2.3e-8.
- **The vocabulary** (`v390/mini/vocab.py`): 6,959 texts with 4,937,949 letters, none different, and all 510 names.
- **A pass on the Mac** (`v390/mini/make.py`, `pass.py`: seven layers of the true shape with random numbers, 2.71 bits stored in the experts and 4.61 in the rest; a cool MacBook Air M4). 1, 2, 3, 4, 5, 6, 8, 12, 16 rows: 14.9, 16.3, 21.8, 26.4, 30.2, 34.8, 45.3, 72.9,
  81.1 ms for 28 layers. So 67 words a second without guesses, and a second word costs hardly anything. The last table is not in it.
- **Its predictor** is a DSpark network (0.43 billion weights, Apache 2.0): five layers, seven places, that of the last word guesses, too; a table of rank 256 for pairs of words. The card says 3.4 words in a pass with random numbers and 3.8 without them (no thoughts).
- **Two faults of the compressor** that only its slow way had: blocks of at most 12 bits instead of 13, and `X[t].float()` is a view when the states have 32 bits, so the output of the attention was fitted to a state in which it was already added. The published files were
  made with `--fast`, where neither happens.

**Speeds of the repaired gpt-oss** (eight questions in an open server, MacBook Air M4, a start below 43 °C, `--power auto`, no guesses; median words per second, the variants in turn): `v-15` 45.9, 45.1, 45.4, 45.4, 44.2; `v-05` 45.2, 43.2, 45.0 (and 37.8 while other programs
were running); `v-00` 41.3, 39.2; the exact file 37.6, 36.5. So the experts that `v-05` gives back in addition cost no speed, and `v-05` it will be: 10.54 GB, 20% faster than the exact one, with a third of the divergence of `v-15`.

**The exam of `v-05`** (no thoughts, temperature .6, `--power cool`, 7:52 to 8:41): the first round 39 of 40 programs and 38 of 40 sums, two more rounds of the programs 79 of 80. The exact file in the same rounds: 40 of 40 and 36 of 40, then 80 of 80. So 118 of 120
programs against 120 of 120, and 38 of 40 sums against 36. The two wrong ones: a variable that is used before it has a value, and `nlargest` in place of the smallest ones. The first lighter file had 4 of 16 right.
**Its divergence by kind of text** (3,850 words that the exact file has written; in brackets the first lighter file): code .0077 (.2145), maths .0073 (.0857), data .0069 (.0176), Italian .0116 (.0193), talk .0198 (.0298), science .0209 (.0471), languages .0124 (.0263),
all .0127 (.0753), the same first word in 96.1% of the places.
**Packed**: 10,544,218,112 bytes, sha256 `41b6b30096abacf5d74b13581b3a752f45fe2371422bf9339142a8ba28408275`. The engine takes the end of the table of the input words from the place of the first expert **of the directory** (`src/engine.cpp`: `first.end`), so that one must be the
first in the file, too: before this the packed file could not read its last words, among them all marks of a conversation. `join.py` and `join.sh` make the same file in one step from the two files on Hugging Face, `resieve.py` its `.sieve`
(the output table is the one of the exact file, bit by bit, so only the digests change).

# Two faults found by tests (Dec 29, 8:13 to 8:40)

- `large/spark.py` gave the states of MiniCPM5's network the weights of the model's own last norm, which are only for states of the model. It would have guessed much worse, while the numbers that it prints were right. `tests/test_minicpm.py` makes the whole network now, from a small random
  MiniCPM5, and compares the scores of the engine: .018 away from the original with the correction, 1.99 without it (their spread is 1.29).
- `tests/test_glimmer.py` failed once with .531 where .5 was allowed. It looked at one place of one text. With eight texts the old version (daaa12b) gives .406 .310 .293 .298 .294 .311 .334 for the seven places and the new one .372 .333 .294 .309 .289 .301 .341 (medians): no fault, a bad test.
  The words of the small random model get vectors of one length for the network, like those of the real one: all 202,048 of Muse Glimmer have the length .0625 (`muse/length.py`).

# 4.0: GGUF files, Windows, documents (Dec 29, 09:00 to Dec 30, 03:30; branches v383, v400, windows)

**Memory of a Mac beside other programs.** The buffer grows and shrinks by what its last megabytes are worth: bytes that the passes read against bytes that other programs read back from what macOS has packed (`Store::balance`). gpt-oss fast 18.2 → 25.8 words a second beside a busy
program, Qwen4 20.3 → 32.9. `host_statistics64` is rate-limited by the system, so ask sysctls for fresh numbers. A forgotten `llama-server` of mine held 3.5 GB for five hours and made all measurements of that afternoon worthless: look for own leftovers before every measurement.

**GGUF files as they are.**
- A row of a matrix is a strip of blocks. MXFP4 for gpt-oss, 192 words, against single precision: divergence .038 at first, .0089 (typical word .0013) with two digits for the large inputs of a product and a unit of its own for every number of a key, `(K³/Q)^¼`. That is closer than our own exact file (.0278).
  The same two changes would do our own files good, but they need a new version of the format.
- Which words go on after a rough look at the output table: compare with the best word that is *for sure* that good, not with the best estimate. Lost words of 3,354 states 10 → 2 (gpt-oss) and 0 → 0 (Qwen4), at the same speed.
- The program makes the small file for the quick look itself, from the first 1,024 words that the model writes. None of six files made that way lost a word in 3,386 choices.
- The exact choice for greedy answers: a rounded product with a bound for its error, then exact products for the few words that can still win. 34.4 → 6.1 ms, bit-identical.
- A mapped file must not be touched beyond the last page of the system that has something of it. Pages of a Mac with an Intel processor have 4 KB, ours are 16: SIGBUS there, and only there (7d5fe65, seen before and gone after on GitHub's i7).
- Threads that read must start after everything that they need is there: they began in the constructor, before the parts of the file were known. Only Linux showed it.

**Windows.** A thin layer (`src/windows/`) has the functions of POSIX that are missing, and the engine stays as it is.
- One `__declspec(dllexport)` in a DLL switches the automatic export of all others off. NTFS gives and frees 64 KB at a time. macOS fills holes below 16 MB in a sparse file with zeros, unless the end is written first and synced.
- **Wrong results, now and then, on some Intel processors.** Memory was committed at the first touch, by an exception handler. Where Windows has switched the matrix unit AMX on (xcr0 600e7), a vector register could be lost in it. 32 of 45 runs wrong before, 0 of 90 after: memory is asked for before it is used.
  It showed only because the same test ran many times on many machines. **Repeat a test of a new system on several machines before you believe it.**

**x86.** Products of GGUF blocks with VNNI want one side without a sign: raise the weights until none is negative, and take away what that was too much. Reading 2 KB ahead in the packed weights: +8% (our files) and +12 to 20% (GGUF) on Intel, +10 to 12% on Zen 5, nothing on Zen 3 and 4, so it depends on the processor.
Huge pages: +5 to 8% on AMD under Linux, left out because of small limits. Zen 3 to 5 and four Intels give the same bits as the M4.

**The limit follows the free memory** on Linux and Windows: half of the memory belongs to the engine, and up to seven eighths while nobody else needs it. A computer with 8 GB: gpt-oss 1.2 → 8.7 to 10.5 words a second.

**llama.cpp** can leave experts on the disk since December 28 (PR 33248), the version for the Mac is being written (36132, 36149). On the M4 with 16 GB: gpt-oss with a cache of 3 GB 4.2 words a second and 5.4 GB taken, 9.0 with 6 GB; Qwen4 12.6 with 3 GB. `--no-repack` keeps it from copying its experts.
With the same GGUF both write 34 words a second, and in an answer of 1,500 words llama.cpp keeps 33 on the graphics unit while we fall to 16 at 58 °C. **Idea:** experts of a GGUF file could go into our own order when they are read (`Store::expand` does that for packed files). Then they would be as quick as in our exact file
(48), and Windows, where every expert is a copy anyway, would gain most (13 → 23).

**Programs written by the models** (chat page). A model that adds up numbers in its head gets them wrong: Qwen4 28,152.40 instead of 32,027.69 for 24 invoices. gpt-oss even invents sums. What works for both: the answer begins with "```run", so it cannot begin with a claim; the first rows of the files as the program will get them;
the program says which files it could not read, and then the model gets the text at the place where its pattern begins to fit. A hint in words ("some files are missing") is not enough: it repeats the same pattern. 298 invoices of two programs in a ZIP file: right to the cent in 34 s (Qwen4) and 17 s (gpt-oss).

**PDFKit** has wrong positions for the letters of PDFs that cups makes. Lines are joined by the text itself (`flowing`).

**GitHub's computers** are free for public projects: 7 GB Mac (virtual M1), 16 GB Linux and Windows with many different processors, at most 20 jobs at once, 5 of them Macs. No tokens and no logs of foreign programs in public workflows.

# Muse Glimmer 1.5 and MiniCPM5: the files (Dec 29, 10:00 to 23:30; Kaggle, two T4)

- **Only words that the model writes itself count** in the statistics: before, texts of users and tools made half of them. Twice the step takes about 1.2 bits away.
- **MiniCPM5**: 7,216,660,480 bytes, 3.82 bits a weight (the first try had 9.59 GB). Divergence .0406, agent .035, code .010, maths .007, talk .057, Italian .068, pages .085. 38 of 40 programs with the engine (Python 29 of 30, JavaScript 4 of 5, SQL 5 of 5), without thoughts.
  Its predictor is weak on our texts: .320 .136 .071 .038 .023 .012 .007, so about 1.6 words in a pass (the card says 3.4 to 4.1).
- **Muse**: 8,725,700,608 bytes, 2.56 bits. Same first word 84%, divergence .233, by kind: code .040, agent .053, own .22, world .42, pages .43. Predictor .455 .267 .173 .128 .093 .076 .060, about 2.25 words in a pass (on texts of others; on its own answers it should be better, see the morning's table).
  **Its exam** (Dec 30, 8:15 to 10:12; the engine on two old x86 cores of Kaggle, .9 words per second, no thoughts, temperature .6): 38 of 40 programs, Python 28 of 30 (`top_k`, `median` wrong), JavaScript 5 of 5, SQL 5 of 5. Three answers in Italian are sensible (mitosis, a formal mail, how long a journey takes).
  It needs no published quick table: the program makes one from the first 1,024 words (`zd_study`).
- A cloud machine's disk can become read-only, a private place has a limit of 100 GB and counts old versions, and a new machine has only what was kept: every step must ask for its result, not for its working files.
- The scratch folder of the Mac loses files that nobody has touched for three days (every midnight). What must stay belongs into a branch.

# The night before 4.0 (Dec 30)

- **The page must run in the browser engine of macOS 12.** `(?<!…)` and `(?<=…)` came with Safari 16.4: one such expression, and the whole script is a syntax error, so the window stays white. Nine of them had come in with the programs. `(?:^|[^\p{L}])(?:…)` does the same where only a hit counts; 400,000 made-up sentences gave the same
  answers. `CompressionStream` is missing there, too: Word and Excel files are stored unpacked then. `tests/test_page.py` looks for both.
- **Tests about a lack of memory meet a real one** when compilers and a model of 17 GB work beside them: macOS had packed 29 to 457 MB of the test's own process. They ask the system now how much it has really taken (`taken()` in `tests/test_engine.py`), wait for a quiet moment, and are skipped if there is none.
- **Work in the background starves** (`QOS_CLASS_BACKGROUND`) while every processor has a normal program: 4.9 s instead of 0.2 for the quick table of a small model. That is what we want on a computer in use, but a test must wait a minute, not five seconds. GitHub's Mac has three processors.
- Sometimes GitHub has no free Mac with an Apple chip for hours ("The job was not acquired by Runner"). The package is made on an Intel Mac as well: same source, both architectures.
- `install.sh`: one line in the terminal. curl does not mark a file as downloaded, so macOS does not ask. An app that is already there may be protected (App Management), then `mv` is refused: say what to do. A script that comes through a pipe must do nothing before its last line is there.
- Ollama's own file of gpt-oss 20B (13.79 GB) has `gpt-oss` as its architecture now, and 16 bits for the attention and both tables, like the "F16" files of others. `v400/wide.py` makes such a file from the usual one.
- **The exam of Qwen4 beside a GGUF file** (`v400/exam`): ours 112, 114 and 114 of 120 with three ways to draw words, 38 of 40 sums; UD-IQ2_XXS in llama.cpp 118 and 40. If an answer has several blocks of code, all of them together, the first and the last are tried: without that rule the file whose
  answers bring examples along loses four.
- **What the table of n-grams costs** (`v400/table`). Ours has 1.5 bits for a number, that of the GGUF file 4.5. With their rows in our file (`hook.patch`, `ZD_TABLE`) the wrong letter for the month of a date falls from .67 to .18, and that task from 1 of 6 right to 5 of 6. On average over seven kinds of text the rounding of the table costs only
  .012 of .21: a change of 2% in the rows already moves the result by .020, because other experts are chosen. So a finer table repairs single things, and better experts are the real cure. `fine.cpp` writes a table with 2, 2.5 or 3 bits (5.2, 6.4, 7.7 GB); it could lie in a file beside the model, so nobody has to load the
  model again.
- **llama.cpp and a file that is larger than the memory** (Qwen3 30B Q4_K_M, 18.6 GB, 16 GB of memory): the best of its five settings is the processor alone with the pages of the system (13 tokens per second), then `--cpu-moe` (7.3), the new cache with 6 and 3 GB (5.8, 3.4). Its own choice swaps. Ours: 26.
- **A compressed file is not good because PyTorch says so.** Muse had a divergence of .23 there, and in the engine it writes nonsense (loss 14.5). Its small test passes. Compute some texts with the real file in the engine before anything else is built on it (`v390/muse/why.py`, `where.py`).
- **Why Muse wrote nonsense.** Its file is right. The products of whole texts for x86-64 (`tiles()` in `src/avx.cpp`) list the blocks of a panel that are not zero, those with small and those with large weights apart. The lists had 4,096 places, for up to 16,380 inputs, and Muse has 19,968: with few bits nearly all blocks are
  small, so one list ran into the other. Version 4.0 does not open files with so many inputs, so nothing that was published is touched. The tests had wide models, too, but with random weights of all sizes, which fill both lists alike, and on the Mac, whose kernels need no list. `v390/muse/probe.cpp` compares every product of a real
  file with plain sums and names the wrong one in a minute: run it first. A limit that is raised (`h.hidden`) needs a look at every table that has the old one as its size.

# 4.0.1: a program of its own on Windows (Dec 30, 08:45 to 09:40; `v401`)

- Somebody opened 4.0.0 on Windows: first a warning, then a black window with text. A program for the console is the wrong thing for a double click. `ZeroDRAM.exe` is the same engine linked with `-mwindows`, and the chat is a window of Edge (or Chrome) with `--app=` and a folder of its own, so its process ends with the
  window and we know when to end. With the usual folder of the browser the process that we start hands over and ends at once, and nobody knows when the chat was closed.
- **What the first seconds are made of**: `connect` to a port of this computer where nobody listens needs two seconds on Windows, not nothing. Ask with `bind` first. Icon after .1 s, chat after .4 to 1.3.
- **One program at a time** by a mutex that its first thread owns. The system gives it up when that thread ends, and that is *before* the sockets of the process are closed: whoever waited for it sees the old port still in use. Only with a large model, whose memory takes a while to give back. Found by "opened, closed,
  and opened at once again" with a real model on three computers; without a model it always passed. Two traps of the same kind in one morning: a check that says "it runs already" must also ask whether it is just ending.
- A program without a window must never stay: five seconds after its chat was closed it ends itself, whatever a thread is still doing. All files are written beside and renamed, so nothing breaks.
- Microsoft Defender on GitHub's computers: `MpCmdRun` hangs for ever on Windows Server, and works on `windows-11-arm`. Scan a file with the known test text first, else "found no threats" means nothing. Logs of a job can only be read when it has ended, so a step that hangs hides everything before it.
- Pressing keys in a test is worthless there: the first-run questions of Windows and Edge lie over everything. Ask the page by HTTP, look at windows with `EnumWindows`, and keep pictures of the screen.
- PowerShell and curl do not mark files as downloaded, so SmartScreen does not ask. A script for `irm … | iex` must not need modules that are scripts themselves (`Get-FileHash`, `Expand-Archive`): the policy "Restricted" of a new Windows refuses them. .NET has both.

# The matrix unit of the M4 (Dec 30, night; `v410/sme`), for 4.1

Our trellis weights as bit planes: weight `t(2y+1) = t·Σ 2^p s_p` with `s_p = ±1`, inputs in 16 planes, and `BMOPA` counts equal bits of 32 × 32 in one instruction. 0 of 1,117,056 sums wrong on 60 dense matrices of Qwen4 (1.17 GB). The fixed cost was the end of every panel, where the compiler spilled the registers; by hand it is
3.6 ns a set of planes, 131 GB/s from the cache.

| dense matrices of Qwen4 | passes a second | whole computer | J a pass, without the rest of the Mac |
| --- | --- | --- | --- |
| unit, one thread | 40.6 | 14.2 W | .324 |
| unit, two threads | 48.6 | 16.7 W | .324 |
| NEON, 4 threads | 52.7 | 30.1 W | .552 |
| NEON, 10 threads | 75.5 | 33.8 W | .435 |
| three rows at once: unit / NEON 10 | 20.1 / 44.1 | 12.7 / 34.3 W | .581 / .756 |
| NEON on the slow cores (`taskpolicy -b`), 10 threads | 16.4 | 1.6 W | **.036** |
| unit from there | 8.0 | 2.1 W | .139 |

- Cold it is slower than NEON, because the memory feeds one cluster with at most 74 GB/s. Hot, where the watts decide (6 W without a fan), it does a third more work for the same heat.
- **The slow cores are twelve times as thrifty as the fast ones** for these products. They get a fifth of the speed. What a long answer needs is the best mix: the unit on one fast core and NEON on the slow ones, perhaps .25 J instead of .435.
- **Both clusters together** (`both.cpp`, `powerboth.sh`; from the battery, 10:00): threads with the unit take panels from the front of a matrix, those with NEON from its end.

| who computes | passes a second | whole computer | J a pass, without the rest of the Mac |
| --- | --- | --- | --- |
| unit, one thread, class of a waiting user | 39.8 | 13.2 W | .308 |
| NEON, six threads in the class of the background | 15.4 | 2.3 W | .082 |
| both | 49.2 | 14.5 W | .274 |
| two threads with the unit and the six | 55.4 | 16.3 W | .276 |
| the unit and six threads of the class of long tasks | 59.6 | 22.9 W | .368 |
| NEON, ten threads, class of long tasks / of a waiting user | 71.6 / 71.5 | 30.6 / 31.5 W | .413 / .426 |

- **Where a whole pass on the slow cores loses** (`v410/slow`): 7.7 passes a second with six threads, 7.0 with ten, .15 to .18 J; 810 million cycles at 1.04 GHz, of which the products need about 535. At full power 26% of the time of all threads is waiting for the next job (`sample`), at 27 ms a pass.
- **Not taken.** In a long answer the Mac gives away about 12.6 W more than when it rests. For the dense products that is 37 passes a second with what we have (a mix of the background and full power) and 47 with the unit, so a quarter more; they are not half of the energy of a pass. That leaves about 10% in an answer of 1,500 words,
  and it would cost 1.2 GB of memory for a second copy of these matrices, which the experts need more. It could pay for a model without experts, like Muse Glimmer: there the products are nearly everything, and only one of the two layouts has to be in memory if all threads use the unit or none does.
