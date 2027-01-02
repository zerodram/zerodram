# Results

How fast, how small and how exact the program is, and how that was measured. The raw data of every table are in [results/raw](../results/raw), and the scripts in [bench](../bench) repeat it.

| | |
| --- | --- |
| [Compared with other programs](#compared-with-other-programs) | the same questions for llama.cpp, MLX and Ollama |
| [Windows and Linux](#windows-and-linux) | also as a computer with 8 GB, and a small Mac |
| [How close to the originals](#how-close-to-the-originals) | what the models lose when they are compressed |
| [Qwen4 35B](#qwen4-35b), [gpt-oss 20B](#gpt-oss-20b), [Qwen3 30B](#large-models), [DeepSeek V4 Flash](#deepseek-v4-flash), [models with 8 billion weights](#models-with-8-billion-parameters-that-think) | speed, memory and quality of each one |
| [Hard problems](#hard-problems) | 40 of them, with 4.1.1 and with 4.1.2 |
| [Pictures](#pictures), [long texts](#long-texts), [shorter thoughts](#shorter-thoughts) | |
| [Power and heat](#power-and-heat), [other programs](#other-programs), [beside a busy program](#beside-a-busy-program) | how it gets on with the rest of the computer |
| [Small models](#small-models) | the engine alone, down to 6.6 MB |
| [Exactness](#exactness), [what is missing](#what-is-missing) | |

If nothing else is said, the computer is a MacBook Air (Mac16,12) with an Apple M4 (4 performance and 6 efficiency cores), 16 GB and no fan, macOS 27.3, on AC power. Numbers are medians, with the lowest and the
highest value in parentheses.

## Compared with other programs

`bench/rivals.py` starts one program after the other as a server, asks each the same six questions through the same interface, and stops it. It looks at all of them from outside, in the same way. Every program begins with its files on the SSD and not in memory, and every question waits
until the hottest place of the chip has 42 °C or less. Up to 150 tokens for an answer, temperature 0.6, short thoughts. This was in the night of December 30, 2026, on the MacBook Air. A browser and another app were open, but nobody used them. Our three files of gpt-oss and llama.cpp with the same model ran in three rounds with some time between them, Qwen4 (with both programs, also with the small limit and the cache) and Ollama in two, all others in one. In the first round our program was the first of all and had only 4 GB of free memory at the beginning, because the browser held the rest. It wrote 45 tokens per second there and 57 in the next round, and all these answers count. Raw results: [short questions](../results/raw/mac-rivals-v4.0.0.jsonl), [a long text](../results/raw/mac-rivals-text-v4.0.0.jsonl), [long answers](../results/raw/mac-rivals-answer-v4.0.0.jsonl).

| **gpt-oss 20B** | tokens per second | first word, s | of the first answer, s | memory taken, GB | of the program, GB | read for a token, MB |
| --- | --- | --- | --- | --- | --- | --- |
| **ZeroDRAM, our file** | **54 (31 to 60)** | 0.2 | 3.8 | 9.5 | 0.9 | 15 |
| **ZeroDRAM, exact file** | **48 (34 to 52)** | 0.2 | 4.1 | 9.9 | 1.1 | 19 |
| **ZeroDRAM, GGUF** | **35 (27 to 44)** | 0.3 | 5.5 | 10.0 | 0.1 | 23 |
| llama.cpp | 34 (31 to 35) | 0.5 | 20.1 | 12.1 | 0.8 | 26 |
| MLX | 33 (32 to 33) | 0.6 | 12.0 | 12.4 | 12.7 | 14 |
| Ollama | 34 (31 to 35) | 0.5 | 11.5 | 12.1 | 0.8 to 12.6 | 15 |
| llama.cpp, on the processor | 25 (21 to 26) | 0.7 | 15.5 | 10.5 | 0.7 | 20 |
| **ZeroDRAM, our file, limit of 6 GB** | **20 (9.3 to 30)** | 1.2 | 3.8 | 5.9 | 0.9 | 128 |
| **ZeroDRAM, our file, limit of 4 GB** | **7.2 (4.5 to 10)** | 1.9 | 3.9 | 4.0 | 0.9 | 345 |
| **ZeroDRAM, GGUF, limit of 4 GB** | **5.0 (3.6 to 6.2)** | 2.2 | 5.1 | 4.1 | 0.1 | 470 |
| llama.cpp, cache of 3 GB for experts | 4.2 (2.9 to 5.1) | 4.8 | 12.1 | 5.4 | 6.9 | 342 |
| llama.cpp, cache of 6 GB for experts | 9.0 (6.0 to 9.4) | 2.1 | 17.5 | 8.5 | 13.4 | 77 |
| llama.cpp, cache of its own size | stopped: macOS had to swap more than 4 GB | | | | | |

| **Qwen4 35B** | tokens per second | first word, s | of the first answer, s | memory taken, GB | of the program, GB | read for a token, MB |
| --- | --- | --- | --- | --- | --- | --- |
| **ZeroDRAM, our file** | **56 (37 to 58)** | 0.4 | 4.0 | 10.9 | 2.1 | 21 |
| llama.cpp, UD-IQ2_XXS | 22 (19 to 25) | 0.6 | 10.2 | 12.7 | 1.9 | 16 |
| **ZeroDRAM, our file, limit of 4 GB** | **17 (16 to 19)** | 2.1 | 4.0 | 4.2 | 1.8 | 142 |
| llama.cpp, UD-IQ2_XXS, cache of 3 GB for experts | 12 (9.4 to 15) | 1.0 | 5.4 | 7.6 | 5.7 | 41 |

| **Qwen3 30B, a GGUF file with 18.6 GB** | tokens per second | first word, s | of the first answer, s | memory taken, GB | of the program, GB | read for a token, MB |
| --- | --- | --- | --- | --- | --- | --- |
| **ZeroDRAM** | **26 (14 to 29)** | 1.9 | 4.1 | 10.4 | 0.1 | 70 |
| llama.cpp, on the processor | 13 (7.1 to 17) | 5.2 | 25.8 | 10.9 | 1.0 | 67 |
| llama.cpp, only the experts on the processor | 7.3 (4.9 to 8.4) | 6.4 | 13.7 | 10.9 | 1.1 | 62 |
| llama.cpp, cache of 6 GB for experts | 5.8 (3.8 to 8.2) | 2.0 | 8.7 | 8.7 | 10.9 | 126 |
| llama.cpp, cache of 3 GB for experts | 3.4 (2.8 to 3.8) | 2.7 | 7.6 | 5.5 | 5.9 | 317 |
| llama.cpp, with its own settings | stopped: macOS had to swap more than 4 GB | | | | | |
| **ZeroDRAM, limit of 8 GB** | **21 (13 to 25)** | 2.4 | 4.0 | 8.0 | 0.1 | 103 |
| **ZeroDRAM, limit of 4 GB** | **6.3 (4.7 to 7.7)** | 3.1 | 4.0 | 4.0 | 0.1 | 351 |

The last table has **the same file for both programs**: `Qwen3-30B-A3B-Instruct-2507-Q4_K_M.gguf` by Unsloth, larger than the memory of this computer. One round in the morning of the same day ([raw results](../results/raw/mac-rivals-larger-v4.0.0.jsonl)). *On the processor* is `-ngl 0 --no-repack`, where the system reads the pages of the file that it does not have in memory, and *only the experts on the processor* is `--cpu-moe --no-repack`.

* *Tokens per second*: in the middle of an answer, the median of all answers. *First word*: from the question to the first word. *Of the first answer*: from the start of the program, with everything that it reads for that.
* *Memory taken*: how much more memory the computer has when the program has ended and the system has dropped its copies of the files. So it does not matter in which way a program holds its weights. *Of the program* is the number that the Activity Monitor shows. Some programs leave their weights
  out there, because they are pages of a file, and others do not. *Read* is everything that came from the SSD, also at the start, divided by the tokens of all answers.
* ZeroDRAM 4.0 with `--power auto`, as in the app, on the processor. *Our file* is `gpt-oss-20b-fast.zdram` and `qwen4-35b.zdram`, *exact file* is `gpt-oss-20b.zdram` with the experts of OpenAI bit by bit, and *GGUF* is the same file that llama.cpp and Ollama got.
* llama.cpp b13797 of December 29, the program for macOS that the project publishes, with its own settings and a context of 8,192 tokens, on the graphics unit. The file is the one of the project, `gpt-oss-20b-MXFP4.gguf`. Ollama 0.40.26 with the same file and context. MLX 0.33.0 with mlx-lm 0.32.2 and
  the file `gpt-oss-20b-MXFP4-Q8`.
* *Cache for experts* is new in llama.cpp since December 28: `--cpu-moe --moe-cache-mib 3072 --no-repack` keeps 3 GB of the experts in memory and reads the others from the SSD, as ZeroDRAM does. There is also `--moe-cache-fit`, which is meant to find the right size by itself. With it macOS had to swap more than 4 GB, so we stopped the program. The project still works on this part for the Mac ([pull request 36132](https://github.com/ggml-org/llama.cpp/pull/36132)).
* For Qwen4 llama.cpp has no file that is as large as ours and made in the same way. It got `UD-IQ2_XXS` by Unsloth, which has about as many bits for each weight and a finer table of n-grams: 23.9 GB in all, ours has 17.8. It also [answers a little better](#qwen4-35b).

**Long texts and long answers.** One question about [a guide of this project](architecture.md), 4,700 words long, then a second one, and one answer of 1,500 tokens:

| | first word after a text of 6,200 tokens, s | after the next question about it, s | an answer of 1,500 tokens, tokens per second |
| --- | --- | --- | --- |
| **gpt-oss 20B: ZeroDRAM, our file** | 7.9 | 0.6 | 32 |
| **gpt-oss 20B: ZeroDRAM, GGUF** | 21.6 | 1.3 | 16 |
| gpt-oss 20B: llama.cpp | 21.2 | 1.2 | 33 |
| **Qwen4 35B: ZeroDRAM, our file** | 8.7 | 0.6 | 35 |
| Qwen4 35B: llama.cpp, UD-IQ2_XXS | 36.5 | 1.6 | 24 |

Our own files read a long text on the neural engine. A GGUF file is read on the processor, and that takes as long as llama.cpp on the graphics unit. In a long answer ZeroDRAM becomes slower, because it keeps the chip below 60 °C (`--power auto`): this computer has no fan. After the answer the chip had 50 °C, and 58 °C with llama.cpp, which knows no such limit. So **for long answers from a GGUF file llama.cpp is faster on a MacBook Air**, and our own files are about equal with gpt-oss, and faster with Qwen4.

**Where the others are better.** They run many more models, also those without experts, which need the graphics unit. On a computer with much more memory, or with a large graphics card, they are the better choice for long texts. And llama.cpp learns to work with little memory, too: whoever reads this
later should measure again.

## Windows and Linux

Anyone can repeat these measurements: `bench/github.sh` loads the programs and the models, measures one program after the other and prints the tables, and the workflow [`measure`](../.github/workflows/measure.yml) does that on the free computers that GitHub gives to public
projects. These are virtual machines with four threads of a server and 16 GB of memory. Six questions, up to 100 tokens for each answer, the median of all, and the lowest and the highest speed of an answer in parentheses. The columns mean the same as [above](#compared-with-other-programs), but the limits are those that each
program chooses. Raw results: gpt-oss on [Windows](../results/raw/github-windows-gpt-oss-v4.0.0.jsonl) and [Linux](../results/raw/github-linux-gpt-oss-v4.0.0.jsonl), Qwen4 on [Windows](../results/raw/github-windows-qwen4-v4.0.0.jsonl) and [Linux](../results/raw/github-linux-qwen4-v4.0.0.jsonl).

| **gpt-oss 20B** | tokens per second | first word, s | of the first answer, s | memory taken, GB | of the program, GB | read for a token, MB |
| --- | --- | --- | --- | --- | --- | --- |
| *Windows, AMD EPYC 9V45* | | | | | | |
| **ZeroDRAM, our file** | **23 (18 to 24)** | 0.3 | 15.8 | 10.4 | 10.2 | 17 |
| **ZeroDRAM, GGUF** | **13 (10 to 13)** | 0.9 | 20.5 | 11.7 | 10.4 | 18 |
| llama.cpp | 14 (12 to 14) | 1.0 | 83.5 | 17.2 | 10.8 | 0 |
| llama.cpp, --no-repack | 11 | 1.2 | 28.7 | 11.8 | 0.6 | 0 |
| *Linux, AMD EPYC 7763* | | | | | | |
| **ZeroDRAM, our file** | **12 (9.9 to 13)** | 0.8 | 21.2 | 12.0 | 10.1 | 19 |
| **ZeroDRAM, GGUF** | **7.8 (7.3 to 8.0)** | 1.7 | 28.4 | 13.3 | 10.3 | 22 |
| llama.cpp | 8.9 (8.7 to 9.2) | 1.6 | 65.5 | 17.3 | 10.6 | 27 |
| llama.cpp, --no-repack | 8.1 (7.9 to 8.2) | 1.9 | 36.6 | 12.5 | 0.4 | 21 |
| *Linux, AMD EPYC 7763, with 8 GB* | | | | | | |
| **ZeroDRAM, our file** | **10 (5.5 to 12)** | 2.0 | 21.5 | 8.5 | 7.4 | 59 |
| **ZeroDRAM, GGUF** | **3.4 (1.5 to 4.7)** | 7.8 | 26.8 | 8.6 | 5.4 | 192 |
| llama.cpp | Linux stopped it | | | | | |
| llama.cpp, --no-repack | 5.0 (3.1 to 5.7) | 5.3 | 56.2 | 8.6 | 0.4 | 106 |

| **Qwen4 35B** | tokens per second | first word, s | of the first answer, s | memory taken, GB | of the program, GB | read for a token, MB |
| --- | --- | --- | --- | --- | --- | --- |
| *Windows, AMD EPYC 7763* | | | | | | |
| **ZeroDRAM, our file** | **9.9 (7.1 to 11)** | 3.2 | 16.9 | 13.3 | 12.9 | 22 |
| **ZeroDRAM, our file, limit of 4 GB** | **8.3 (6.3 to 8.8)** | 3.7 | 18.0 | 4.6 | 3.7 | 174 |
| llama.cpp | 5.8 (5.8 to 5.9) | 2.1 | 37.3 | 12.2 | 3.0 | 0 |
| llama.cpp, --no-repack | 5.9 (5.7 to 6.0) | 2.1 | 37.0 | 11.9 | 2.5 | 0 |
| *Linux, Intel Xeon 6975P-C* | | | | | | |
| **ZeroDRAM, our file** | **16 (7.5 to 17)** | 1.4 | 13.5 | 14.7 | 14.1 | 25 |
| **ZeroDRAM, our file, limit of 4 GB** | **4.3 (3.9 to 5.0)** | 8.1 | 12.7 | 4.7 | 3.7 | 153 |
| llama.cpp | 5.5 (5.4 to 5.5) | 1.6 | 28.9 | 15.7 | 3.4 | 21 |
| llama.cpp, --no-repack | 4.6 | 1.6 | 29.0 | 14.2 | 1.8 | 21 |
| *Linux, Intel Xeon 6975P-C, with 8 GB* | | | | | | |
| **ZeroDRAM, our file** | **13 (9.5 to 14)** | 3.9 | 13.5 | 8.2 | 7.2 | 56 |
| llama.cpp | 4.8 (4.4 to 5.1) | 2.6 | 36.9 | 8.6 | 3.4 | 69 |
| llama.cpp, --no-repack | 4.1 (3.8 to 4.4) | 2.9 | 35.3 | 8.5 | 1.8 | 68 |

* llama.cpp is build b13797 of December 29 with its own settings and a context of 8,192 tokens. `--no-repack` keeps it from making its own copy of the weights of the experts.
* It has no file of Qwen4 of our size and kind, so it got the one that has about as many bits for each weight, `UD-IQ2_XXS` by Unsloth. With gpt-oss it has the file of the row *GGUF*. *Our file* is `gpt-oss-20b-fast.zdram` and `qwen4-35b.zdram`.
* *With 8 GB* is the same computer, but Linux gives the program 8 GB and no swap, as a computer of that size would. llama.cpp was stopped by Linux when it made its copy of the weights of gpt-oss.
* Windows does not say how much it reads for a program that touches the pages of a mapped file, so there is a 0 for llama.cpp.
* These computers are shared with others, and GitHub gives another processor every time, so compare only the rows below one computer. Three of these four disks read 0.33 to 0.46 GB per second. That of the Xeon began with 2, and gave about 0.65 while the program with the limit of 4 GB kept it busy. So a small limit costs more there than on a PC with an SSD of its own, and all first answers take long.

**A small Mac.** GitHub also has virtual Macs with three cores of an M1 and 7.5 GB of memory. Their disk reads 0.9 to 1.3 GB per second. The cache for experts of llama.cpp has 1.5 GB here
([Qwen4](../results/raw/github-macos-qwen4-v4.0.0.jsonl), [gpt-oss](../results/raw/github-macos-gpt-oss-v4.0.0.jsonl)):

| **Qwen4 35B** | tokens per second | first word, s | of the first answer, s | memory taken, GB | of the program, GB | read for a token, MB |
| --- | --- | --- | --- | --- | --- | --- |
| **ZeroDRAM, our file** | **5.9 (4.0 to 12)** | 4.2 | 8.4 | 4.4 | 1.9 | 160 |
| **ZeroDRAM, our file, limit of 4 GB** | **4.2 (2.2 to 5.7)** | 5.1 | 9.6 | 4.1 | 1.8 | 169 |
| llama.cpp | 1.0 (0.4 to 1.1) | 22.8 | 104.0 | 4.8 | 3.5 | 111 |
| llama.cpp, cache for experts | 0.2 (0.1 to 0.8) | 33.1 | 58.7 | 5.0 | 3.4 | 1192 |

| **gpt-oss 20B** | tokens per second | first word, s | of the first answer, s | memory taken, GB | of the program, GB | read for a token, MB |
| --- | --- | --- | --- | --- | --- | --- |
| **ZeroDRAM, our file** | **5.0 (1.8 to 7.2)** | 2.9 | 15.9 | 4.6 | 0.9 | 293 |
| **ZeroDRAM, GGUF** | **1.9 (1.3 to 2.4)** | 4.0 | 10.6 | 4.7 | 0.1 | 392 |
| llama.cpp | stopped: the system had to swap more than 4 GB | | | | | |
| llama.cpp, cache for experts | 0.2 (0.2 to 0.3) | 71.7 | 139.1 | 5.2 | 3.5 | 1102 |

**Exact files.** The workflow `.github/workflows/weights.yml` makes the exact 135M files on new virtual machines of GitHub
([parts of the log](../results/raw/linux-v1.1.0.txt), Ubuntu 24.04 with four cores of a Neoverse V3).
The files are the same as on the M4, byte for byte, and so are the results, bit for bit, with Clang and with GCC. `bench`, one run
each:

| file | compiler | limit | threads | peak, MB | prompt of 1,024 tokens, ms | next token after 32, ms | after 1,024, ms |
| --- | --- | --- | --- | --- | --- | --- | --- |
| exact-135m | Clang | smallest | 4 | 13 | 964 | 97.22 | 152.65 |
| exact-135m | GCC | smallest | 4 | 13 | 1023 | 94.69 | 142.23 |
| exact-135m-fast | Clang | none | 4 | unknown | 714 | 3.07 | 5.46 |
| exact-135m-fast | GCC | none | 4 | unknown | 730 | 3.18 | 5.70 |
| exact-135m-fast | Clang | none | 1 | unknown | 2767 | 8.62 | 13.97 |
| exact-135m-fast | GCC | none | 1 | unknown | 2823 | 10.63 | 16.57 |

* The peak includes the pages of the program and of its libraries. Linux does not give this number without the pages of a mapped
  weight file.
* With the smallest limit the disk of the machine decides the speed: every token reads 91 MB.
* These processors have no SME2. The program uses their dot product instructions.

## How close to the originals

*Divergence* says how far the predicted probabilities are from those of the original, on several kinds of text that no compressor has seen (0: equal). *Exam* is the share of right answers to questions of MMLU.

| | file | divergence | exam | exam of the original |
| --- | --- | --- | --- | --- |
| **[Qwen4 35B](#qwen4-35b)** | 17.8 GB instead of 114 | 0.213 | 76.9% | 77.7% |
| **[DeepSeek V4 Flash](#deepseek-v4-flash)** | 114 GB instead of 167 | 0.064 | 83.1% | 84.9% |
| **[Qwen3 30B](#quality)** | 10.7 GB instead of 61 | 0.054 | 77.9% | 78.8% |
| **[DeepSeek R1 8B](#models-with-8-billion-parameters-that-think)** | 3.6 GB instead of 16 | 0.096 | 69.2% | 68.9% |
| **[Nemotron Cascade 8B](#models-with-8-billion-parameters-that-think)** | 4.3 GB instead of 16 | 0.169 | 69.7% | 70.8% |

**[gpt-oss 20B](#gpt-oss-20b)** (11.5 GB instead of 13.8) keeps its experts as they are, bit by bit. In the answers of 16 conversations the divergence is 0.007, and the most likely word is the same 97 times out of 100. This is another test than the one above, and there was no exam.

**[gpt-oss 20B fast](#a-lighter-file)** (10.5 GB) keeps 681 of the 768 experts, and the 87 that are rarely asked have 1.6 bits per weight. We let both files write 120 small programs in Python, JavaScript and SQL and ran them all: 118 of the fast one were right, and 120 of the other. Of 40 calculations they had 38
and 36 right.

Compared with the common files of Qwen3 30B for llama.cpp, on the same texts:

| file | size | divergence | exam |
| --- | --- | --- | --- |
| Q4_K_M | 18.6 GB | 0.014 | 78.5% |
| UD-Q3_K_XL | 13.8 GB | 0.035 | 78.5% |
| **ZeroDRAM** | **10.7 GB** | **0.054** | **77.9%** |
| UD-IQ2_M | 10.8 GB | 0.072 | 76.3% |
| UD-Q2_K_XL | 11.8 GB | 0.073 | 76.7% |

ZeroDRAM opens the first two of them as well ([GGUF files](gguf.md)).

## Qwen4 35B

Qwen4-35B-A3B has 40 layers with 256 experts each, of which a token asks 8. Three layers of four have a recurrence instead of an attention.
With its 35.1 billion weights comes a table for the last two and three tokens, another 20.5 billion numbers. Raw results:
[large-qwen4-v3.0.0.txt](../results/raw/large-qwen4-v3.0.0.txt).

The original (114 GB, without the parts for pictures and for guesses) and the engine with the compressed file (17.8 GB: 3.17 bits for a weight, 1.5 for a number of the table)
read the same texts, which no decision has used:

| texts | divergence | loss | same best token |
| --- | --- | --- | --- |
| chats | 0.087 | 1.681 → 1.677 | 90.2% |
| many languages | 0.397 | 3.133 → 3.144 | 76.0% |
| programs | 0.203 | 1.364 → 1.369 | 90.7% |
| mathematics | 0.124 | 1.029 → 1.047 | 91.1% |
| web | 0.136 | 2.349 → 2.386 | 83.5% |
| encyclopedia | 0.334 | 2.822 → 2.876 | 75.7% |
| exam | 0.205 | 1.703 → 1.786 | 85.0% |
| all | 0.213 | 2.063 → 2.083 | 84.5% |

* Exam: 76.9% of 489 questions of MMLU are answered right, 77.7% by the original. The standard error is 1.9 points.
* The divergence is about four times that of Qwen3 30B, although the file has more bits for a weight. The original itself is less sure of
  these texts, and small errors move more of its probabilities. The loss says how much worse it predicts the texts: 1% on average.

30 small tasks in Python, 5 in JavaScript and 5 in SQL, where every program is run, and 40 calculations with one result. At once, without thoughts, at a temperature of 0.6 ([qwen4-exam-v4.0.0.txt](../results/raw/qwen4-exam-v4.0.0.txt)):

| | the weights | the table | programs, three rounds | calculations, one round |
| --- | --- | --- | --- | --- |
| ZeroDRAM, `qwen4-35b.zdram` | 13.9 GB | 3.9 GB | 112 of 120 | 38 of 40 |
| llama.cpp, `UD-IQ2_XXS`, a GGUF file | 12.4 GB | 11.5 GB | 118 of 120 | 40 of 40 |

So the larger GGUF file answers a little better. 3 of our 8 mistakes are one task of SQL: for the month of a date our file writes `%M`, and that is the minutes. The table is one cause. With the rows of the GGUF file in ours, `%M` has a probability of 18% there, in place of 67%.
A finer table needs more room on the disk, but no memory. It is planned. At a temperature of 0.3 our file has 114 right, and with the choice of words that the maker of the model recommends for answers without thoughts (`top_p` 0.8) 114: differences that 120 programs cannot tell from chance. llama.cpp added its usual `min_p` of 0.05.

On the MacBook Air a server that stays open answers the eight questions of `bench/open.py`, up to 150 tokens each, with automatic power and 8 seconds between them
([mac-qwen4-v3.8.1.jsonl](../results/raw/mac-qwen4-v3.8.1.jsonl)), in this order:

| version | limit | tokens per second | first token, s | memory | reported for the process | tokens per pass | experts read per token | read per token, MB |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 3.8.1 | 8 GB | 41.2 (39.5 to 46.4) | 0.9 (0.5 to 1.0) | 8.0 GB | 8.02 GB | 2.05 | 26 | 31 |
| 3.8.0 | 8 GB | 37.5 (35.0 to 40.2) | 0.8 (0.5 to 1.0) | 8.0 GB | 8.01 GB | 1.86 | 24 | 29 |
| 3.8.1 | 8 GB | 42.2 (39.8 to 45.3) | 0.9 (0.5 to 1.0) | 7.9 GB | 8.02 GB | 2.08 | 26 | 31 |
| 3.8.1 | 6 GB | 31.9 (28.9 to 34.3) | 1.3 (1.0 to 1.4) | 5.9 GB | 6.02 GB | 2.02 | 47 | 59 |
| 3.8.1 | 4 GB | 18.0 (15.4 to 21.8) | 1.6 (1.4 to 1.7) | 4.0 GB | 4.02 GB | 1.90 | 97 | 126 |
| 3.8.1 | 3 GB | 11.8 (11.0 to 14.3) | 1.7 (1.5 to 1.8) | 3.0 GB | 3.02 GB | 1.94 | 146 | 192 |

That is 11% more than version 3.8.0. Eight other questions, with up to 300 tokens each, both versions in turn ([mac-app-v3.8.1.txt](../results/raw/mac-app-v3.8.1.txt)). Both write the same texts:

| version | tokens per second | median | hottest sensor, before the first answer and after the last ones |
| --- | --- | --- | --- |
| 3.8.0 | 27 to 43 | 35.7 | 41 °C, 70 °C |
| 3.8.1 | 31 to 54 | 42.7 | 47 °C, 71 °C |
| 3.8.1 | 31 to 55 | 41.8 | 46 °C, 73 °C |
| 3.8.0 | 25 to 40 | 32.5 | 46 °C, 72 °C |

That is 24% more. With one word in a pass whose experts are all in memory, a pass takes 22 milliseconds, with two 27. The matrices that every word needs have 1.17 GB, its experts 0.42, and the memory of
this computer gives about 100 GB per second. So most of what is left is reading memory, and only smaller matrices would change that.

**Swift Qwen4**, the add-on, against Qwen4: twelve questions that need some thoughts and have one right answer, in the deep mode of the app (same file). Both have 12 of 12 right. Swift Qwen4 took 5,568 tokens in place of
6,055, its thoughts were 21% shorter, and it was done in 160 instead of 194 seconds. This is a small test. UkisAI [says more](https://huggingface.co/ukisai/Swift-Qwen4-35B-A3B) about the model in 16 bits.

Version 3.6.1, at full power, with the small file that
[guesses the next tokens](architecture.md#5-many-tokens-one-pass) and without it. The rows with 8 GB ran in the order with, without, before its training, with, without
([mac-qwen4-v3.6.1.jsonl](../results/raw/mac-qwen4-v3.6.1.jsonl), rows from 19:09 on. Those before are from the afternoon, with the file before its training and on battery):

|   | limit | tokens per second | first token, s | memory | reported for the process | tokens per pass | experts read per token | read per token, MB |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
|  | 8 GB | 35.8 (33.6 to 37.8) | 0.8 (0.4 to 1.0) | 8.0 GB | 8.01 GB | 1.80 | 24 | 29 |
|  | 8 GB | 36.0 (33.8 to 37.2) | 0.8 (0.4 to 1.0) | 8.0 GB | 8.01 GB | 1.86 | 24 | 28 |
| the file before its training | 8 GB | 34.1 (32.0 to 35.7) | 0.8 (0.5 to 1.0) | 8.0 GB | 8.01 GB | 1.74 | 24 | 29 |
| `--no-scout` | 8 GB | 29.3 (25.4 to 31.7) | 0.7 (0.4 to 0.9) | 8.2 GB | 8.00 GB | 1.03 | 22 | 26 |
| `--no-scout` | 8 GB | 28.8 (22.7 to 31.5) | 0.7 (0.4 to 0.9) | 8.2 GB | 8.00 GB | 1.03 | 22 | 26 |
|  | 6 GB | 29.2 (25.8 to 31.2) | 1.2 (1.0 to 1.4) | 6.0 GB | 6.01 GB | 1.72 | 43 | 54 |
| `--no-scout` | 6 GB | 25.1 (21.1 to 27.5) | 1.2 (1.0 to 1.4) | 6.2 GB | 6.00 GB | 1.02 | 40 | 50 |
|  | 4 GB | 17.2 (15.5 to 21.4) | 1.6 (1.4 to 1.7) | 4.0 GB | 4.01 GB | 1.60 | 88 | 114 |
| `--no-scout` | 4 GB | 16.6 (13.5 to 20.6) | 1.5 (1.3 to 1.7) | 3.0 GB | 4.00 GB | 1.02 | 81 | 106 |
|  | 3 GB | 11.9 (10.8 to 14.2) | 1.7 (1.5 to 1.8) | 3.0 GB | 3.01 GB | 1.66 | 136 | 180 |
| `--no-scout` | 3 GB | 12.0 (10.3 to 14.9) | 1.6 (1.5 to 1.8) | 3.2 GB | 3.00 GB | 1.02 | 124 | 162 |

* With 8 GB the guesses make answers 23% faster, before the file was [trained further](large.md) 17%. The answers are the same with and without it, letter by letter: `bench/open.py` compares them.
* Two tokens in a pass want more experts than one. So a guess helps where the experts are in memory: with 6 GB answers are 16% faster, and with 4 GB or less, where the disk decides, about as fast as before.
* The small file takes 240 MB of the limit, and the first token comes a tenth of a second later, because there is less room for experts.

Five other questions, with answers of 150 tokens, one after the other without a pause, at full power
([mac-scout-v3.6.1.txt](../results/raw/mac-scout-v3.6.1.txt), the second run). The energy is that of the processor cores:

| answer | tokens per second | with guesses | guesses that were right | energy per token |
| --- | --- | --- | --- | --- |
| about photography, Italian | 29.5 | 39.7 | 68 of 92 | 0.47 → 0.35 J |
| a program | 28.3 | 36.1 | 66 of 74 | 0.44 → 0.36 J |
| a table, Italian | 27.7 | 39.0 | 79 of 99 | 0.45 → 0.34 J |
| a story | 30.1 | 31.3 | 51 of 82 | 0.40 → 0.40 J |
| a summary, Italian | 30.4 | 35.3 | 45 of 58 | 0.39 → 0.34 J |
| all | 29.2 | 36.0 | 309 of 405 | 0.43 → 0.36 J |

Version 3.2 wrote 28.7 tokens per second with 8 GB, see [power and heat](#power-and-heat), and version 3.0
([mac-qwen4-v3.0.0.jsonl](../results/raw/mac-qwen4-v3.0.0.jsonl)):

|   | limit | tokens per second | first token, s | memory | reported for the process | experts used per token | read per token | read per token, MB |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
|  | 8 GB | 25.3 (24.1 to 28.4) | 0.7 | 8.1 GB | 8.0 GB | 368 | 27 | 33 |
|  | 8 GB | 20.9 (15.6 to 23.3) | 1.2 | 8.1 GB | 8.0 GB | 366 | 49 | 61 |
|  | 6 GB | 20.9 (18.3 to 22.8) | 1.2 | 6.3 GB | 6.0 GB | 368 | 48 | 59 |
|  | 4 GB | 15.2 (12.7 to 18.1) | 1.5 | 4.1 GB | 4.0 GB | 366 | 90 | 116 |
|  | 4 GB | 15.3 (12.4 to 17.9) | 1.5 | 4.1 GB | 4.0 GB | 367 | 90 | 116 |
|  | 3 GB | 10.9 (9.2 to 13.3) | 1.6 | 3.3 GB | 3.0 GB | 369 | 132 | 173 |
| `--prefer 1` | 4 GB | 21.3 (18.1 to 23.2) | 1.5 | 4.3 GB | 4.0 GB | 360 | 75 | 98 |
| `--prefer 1` | 3 GB | 18.7 (16.7 to 20.6) | 1.6 | 3.3 GB | 3.0 GB | 357 | 94 | 125 |
| later run | 3 GB | 10.5 (7.4 to 13.1) | 1.6 | 3.1 GB | 3.0 GB | 387 | 164 | 215 |
| later run | 2 GB | 5.5 (4.6 to 5.9) | 1.7 | 2.1 GB | 2.0 GB | 388 | 247 | 401 |
| later run | 1 GB | 1.5 (1.3 to 1.8) | 2.3 | 1.2 GB | 1.0 GB | 386 | 289 | 1405 |

* The last three rows come from a later run on battery, with answers of up to 60 tokens instead of 150, and while the system synchronised files
  with one of the cores. The row with 3 GB shows how much that matters.
* While another program read a large file at about 2 GB per second, it wrote 6.6 to 6.8 tokens per second with a limit of 8 GB.
* A text of 4,131 tokens and a question about it: the first token came after 22.0 s, and after 0.7 s if the model had read the text before.

Version 3.1 reads long texts faster. The same text on one night, 3.0.1 and 3.1 with the same file
([large-document-v3.1.0.jsonl](../results/raw/large-document-v3.1.0.jsonl), `bench/document.py`):

| version | limit | first token, text and question at once | the text alone | first token, text read before | tokens per second then |
| --- | --- | --- | --- | --- | --- |
| 3.1 | 8 GB | 15.8 s | 15.9 s | 0.6 s | 24.2 |
| 3.0.1 | 8 GB | 21.1 s | 20.6 s | 0.5 s | 24.6 |
| 3.1 | 4 GB | 20.6 s | 20.6 s | 1.4 s | 11.7 |
| 3.0.1 | 4 GB | 23.2 s | 23.2 s | 1.4 s | 12.5 |
| 3.1 | 2 GB | 24.4 s | 24.3 s | 2.1 s | 5.1 |
| 3.0.1 | 2 GB | 24.7 s | 24.0 s | 2.1 s | 5.1 |

The speed of writing is the same: with the eight questions of `bench/open.py` 26.8 tokens per second with 8 GB and 15.1 with 4 GB, and 27.0 and
14.9 with 3.0.1 ([large-open-v3.1.0.jsonl](../results/raw/large-open-v3.1.0.jsonl)).

## gpt-oss-20b

gpt-oss-20b by OpenAI has 20.9 billion weights: 24 layers with 32 experts each, of which a token asks four. Its experts have 4 bits in the original, and
the same numbers are in the file ([large.md](large.md#gpt-oss)). So only the attention, the routers and the token tables can make a difference. The original
(13.8 GB) in FP32 and the engine with the file (11.45 GB) read the same texts. Raw results: [gptoss-v3.3.0.txt](../results/raw/gptoss-v3.3.0.txt).

| texts | tokens | divergence | loss | same best token |
| --- | --- | --- | --- | --- |
| answers in 16 conversations | 2,435 | 0.007 | 1.306 → 1.306 | 97.2% |
| the questions and marks before them | 1,133 | 0.055 | 5.180 → 5.219 | 88.3% |
| six texts without a conversation: Italian, English, Russian, Chinese, Python, C++ | 1,146 | 0.017 | | 92.5% |

* The conversations are questions and answers in many languages, about mathematics and with programs, two of each of eight kinds. Qwen4 35B has written the
  answers. None of them was used to measure the inputs of the matrices.
* What a model expects in the question of somebody else is hardly trained, and nobody sees it. In answers the file is as good as the original.
* This is a small test. There was no exam as for the other models.
* The reference is `large/gptoss.py`, which computes what the published code computes ([test](../tests/test_gptoss.py)).

On the MacBook Air a server that stays open answers the eight questions of `bench/open.py` at full power, with 8 seconds between them as in a chat, so that the
computer does not get hot ([mac-gptoss-v3.3.0.jsonl](../results/raw/mac-gptoss-v3.3.0.jsonl)):

| limit | tokens per second | first token, s | memory | experts used per token | read per token | read per token, MB |
| --- | --- | --- | --- | --- | --- | --- |
| 8 GB | 17.2 to 36.2, median 30.8 | 0.5 to 1.2 | 8.0 GB | 99.7 | 2.9 | 38 |
| 8 GB, `--power auto` | 17.0 to 33.7, median 26.5 | 0.5 to 1.2 | 7.5 GB | 99.8 | 2.9 | 38 |
| 6 GB | 7.7 to 23.1, median 13.5 | 1.1 to 1.8 | 5.9 GB | 99.5 | 10.4 | 134 |
| 8 GB, forecasts of 3.2 | 15.2 to 35.6, median 29.1 | 0.5 to 1.1 | 7.9 GB | 99.8 | 5.5 | 70 |
| 6 GB, forecasts of 3.2 | 7.1 to 21.3, median 13.5 | 1.1 to 1.6 | 6.0 GB | 99.5 | 15.2 | 196 |
| 4 GB, forecasts of 3.2 | 4.1 to 9.0, median 5.8 | 1.5 to 2.1 | 4.0 GB | 99.3 | 35.6 | 458 |
| 3 GB, forecasts of 3.2 | 3.0 to 5.5, median 3.9 | 1.7 to 2.4 | 2.9 GB | 99.6 | 51.8 | 666 |

* An expert has 12.9 MB, eleven times as many as one of Qwen4. So a token that misses ten of them waits for 60 ms, and little memory costs more speed than with the
  other models.
* Before version 3.3 the forecasts of this kind of model did not learn. Now it reads 46% less with 8 GB and 31% less with 6 GB. Question by question the
  answers came 6% and 4% faster, although the SSD gave 1.9 instead of 2.2 GB per second in the later measurement.
* With a fixed text, one token after the other, the same change brought more: 33 instead of 39 ms per token with 8 GB, 68 instead of 84 with 6 GB, 151
  instead of 173 with 4 GB. So this is not what an answer gains.

### Version 3.8.1

The eight questions of `bench/open.py`, with automatic power and 8 seconds between them ([mac-gptoss-v3.8.1.jsonl](../results/raw/mac-gptoss-v3.8.1.jsonl)). Its guesses come from the text itself, without a [network](scout.md#what-it-costs-and-what-it-brings):

| gpt-oss-20b.zdram | limit | tokens per second | first token, s | memory | reported for the process | tokens per pass | experts read per token | read per token, MB |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 3.8.1 | 8 GB | 33.6 (18.5 to 43.9) | 1.0 (0.5 to 1.6) | 7.9 GB | 7.98 GB | 1.02 | 3.8 | 48 |
| 3.8.0 | 8 GB | 28.0 (15.2 to 38.8) | 0.9 (0.6 to 1.3) | 7.6 GB | 7.59 GB | 1.02 | 4.0 | 52 |

* The gain comes from the choice of a word, which takes 0.4 milliseconds in place of 4 ([how](selection.md#likely-words-without-the-whole-table)), and from less waiting between the steps of a pass.
* An expert has 12.9 MB, and with this limit a token misses four of them. The SSD needs about 15 milliseconds for that, half of the time of a token. That is why the answers differ so much: a subject whose experts are there is quick.
* Without a limit the app begins with half of the memory and takes some more while nobody else needs it ([how much](large.md)).

### A lighter file

`gpt-oss-20b-fast.zdram` has 10.54 GB, and 87 of its 768 experts are lighter than those of OpenAI ([which ones](large.md#a-lighter-file-and-why-its-first-version-could-not-program)). Eight questions in an open server without a limit for the memory, answers of 300 tokens,
8 seconds between them, automatic power, each with its [quick choice of words](selection.md#likely-words-without-the-whole-table), one file after the other:

| | tokens per second | first token, s |
| --- | --- | --- |
| `gpt-oss-20b-fast.zdram`, 10.54 GB | 49 (two rounds, 20 to 64) | 0.45 |
| `gpt-oss-20b.zdram`, 11.45 GB | 40 (one round, 20 to 47) | 0.8 |

The eight questions of `bench/open.py` with limits, as in the table above ([mac-gptoss-v3.8.2.jsonl](../results/raw/mac-gptoss-v3.8.2.jsonl)):

| gpt-oss-20b-fast.zdram | tokens per second | first token, s | memory | reported for the process | tokens per pass | experts read per token | read per token, MB |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 8 GB | 45.4 (26.2 to 52.0) | 0.6 (0.2 to 1.3) | 7.9 GB | 7.98 GB | 1.03 | 2.7 | 31 |
| 6 GB | 20.4 (10.1 to 38.4) | 1.2 (0.9 to 1.5) | 5.9 GB | 5.98 GB | 1.03 | 9.4 | 112 |
| 4 GB | 7.2 (5.0 to 13.4) | 1.8 (1.4 to 2.0) | 3.9 GB | 3.98 GB | 1.02 | 27.1 | 334 |

With 4 GB a token misses 27 experts, and they have 12.3 MB on average: nearly all of them are those with the weights of OpenAI. So the lighter file helps most where nearly all of it fits.

30 small tasks in Python, 5 in JavaScript and 5 in SQL, where every program is run, and 40 calculations with one result. At once, without thoughts, at a temperature of 0.6:

| | programs, three rounds | calculations, one round |
| --- | --- | --- |
| `gpt-oss-20b.zdram` | 120 of 120 | 36 of 40 |
| `gpt-oss-20b-fast.zdram` | 118 of 120 | 38 of 40 |

How far it is from the exact file, in 3,850 words that the exact file has written. In brackets the first version of the file, with 8.46 GB, which wrote wrong programs:

| | divergence | same best token |
| --- | --- | --- |
| code | 0.008 (0.215) | 98.2% (86.5%) |
| mathematics | 0.007 (0.086) | 97.8% (93.1%) |
| data and tables | 0.007 (0.018) | 96.5% |
| Italian | 0.012 (0.019) | 96.7% |
| other languages | 0.012 (0.026) | 94.5% |
| talk | 0.020 (0.030) | 94.2% |
| science | 0.021 (0.047) | 93.9% |
| all | 0.013 (0.075) | 96.1% |

Raw results: [gptoss-fast-v3.8.2.txt](../results/raw/gptoss-fast-v3.8.2.txt). Those of the first version: [gptoss-code-v3.8.1.txt](../results/raw/gptoss-code-v3.8.1.txt), [gptoss-fast-v3.8.1.txt](../results/raw/gptoss-fast-v3.8.1.txt).

## MiniCPM5 and Muse Glimmer 1.5

New in version 4.1. **MiniCPM5-15B-A2.5B** by OpenBMB has 15.0 billion weights in 28 layers with 160 experts each, of which a token asks 16, and one that every token uses: 2.5 billion weights for a token. **Muse Glimmer 1.5 30B** by Meta has 27.9 billion weights
in 52 layers without experts, so every token needs all of them. The files have 7.2 GB in place of 30.0, and 8.7 GB in place of 59.6 (there with the part for pictures, which ours leaves out).

The original and the compressed file read the same texts, which no decision has used:

| texts | MiniCPM5, divergence | Muse Glimmer 1.5, divergence |
| --- | --- | --- |
| mathematics | 0.007 | |
| programs | 0.010 | 0.040 |
| work with tools | 0.035 | 0.053 |
| talk, for Muse its own answers | 0.057 | 0.22 |
| Italian | 0.068 | 0.32 |
| facts about the world | | 0.42 |
| web | 0.085 | 0.43 |
| all | 0.041 | 0.208 |
| same best token | 93.6% | 84.1% |

The 40 small tasks and the 40 calculations that [Qwen4](#qwen4-35b) got, at once, without thoughts, at a temperature of 0.6, on a computer with four x86-64 processors and no graphics card ([kaggle-new-v4.1.0.txt](../results/raw/kaggle-new-v4.1.0.txt)):

| | programs, three rounds | calculations, one round |
| --- | --- | --- |
| MiniCPM5, `minicpm5-15b.zdram`, 7.2 GB | 116 of 120 | 40 of 40 |
| Muse Glimmer 1.5, `muse-glimmer-30b.zdram`, 8.7 GB | 114 of 120 | 37 of 40 |

In the first round both had 38 of 40. A GGUF file of MiniCPM5 with 9.1 GB (Q4_K_M) had 39 in llama.cpp. MiniCPM5 got two programs in Python and two in
JavaScript wrong, Muse Glimmer six in Python (one of them did not even close a string) and three calculations; all of their SQL was right.

On the MacBook Air a server that stays open answers the eight questions of `bench/open.py`, up to 150 tokens each, with automatic power and 8 seconds between them ([mac-new-v4.1.0.jsonl](../results/raw/mac-new-v4.1.0.jsonl)):

| model | limit | tokens per second | first token, s | memory | tokens per pass | read per token, MB |
| --- | --- | --- | --- | --- | --- | --- |
| MiniCPM5 | none | 66.0 (38.7 to 68.5) | 0.2 (0.1 to 2.8) | 7.4 GB, the whole file | 1.07 | 0 |
| | 4 GB | 24.2 (20.1 to 26.6) | 1.1 (0.9 to 1.1) | 3.9 GB | 1.03 | 78 |
| | 2 GB | 8.0 (6.9 to 8.3) | 1.5 (1.4 to 1.6) | 1.9 GB | 1.03 | 291 |
| | 1 GB | 3.5 (3.4 to 3.7) | 1.6 (1.6 to 1.8) | 0.9 GB | 1.03 | 640 |

The engine was that of 4.1 before its number was changed, so the file says 4.0.9. Muse Glimmer reads all of its two files, 10.2 GB, for every token.
On December 30, when both were held in memory, it wrote 6.8 to 7.7 tokens per second, the first one after 2.2 to 2.4 seconds. On December 31 a
browser, the app of Claude and a virtual machine used about 6 GB, the engine could hold only 4.5 to 5 GB of it, and macOS refused to hold more: 0.2 to
1.6 tokens per second, because nearly every token waited for the rest from the disk ([mac-muse-v4.1.0.txt](../results/raw/mac-muse-v4.1.0.txt)). So it
wants about 11 GB that other programs leave free. On Kaggle, with an older engine, one answer of it repeated a line 20 times; with this one, the same
question with the same seed did not.

## Writing in 4.1

Qwen4 35B with a limit of 6 GB, at a temperature of 0.6 ([mac-writing-v4.1.0.jsonl](../results/raw/mac-writing-v4.1.0.jsonl)):

* **How the chat asks the models to write.** Eight everyday questions, four in Italian and four in English, with and without the instruction for the
  language of the question: 110 lines of lists without it and 33 with it, 85 words in bold and 23, 35 headings and 3. Seven answers had a list before,
  three after. Neither began with praise for the question.
* **Chapters at the same time.** Four chapters of a manual, 300 tokens each, took 51 and 60 seconds one after the other and 40 and 41 seconds at the
  same time, with the same words both ways.
* **`steady` 0.5 against 0** (both with min p 0.1), 16 Italian texts of about 190 words: in eleven the words were the same. The dictionary of macOS
  found misspelled words in both, the same ones where the texts were the same. Where the texts parted inside a word, `steady` once made *clacson* of
  *clissoni* and once *deflusione* of *deflusso*. So the chat does not use it.

## Writing in 4.1.1

Swift Qwen4 35B with a limit of 8 GB on a MacBook Air M4 with 16 GB, nothing else running. The texts that are asked for are Italian.

### From Enter to the first word

`foresee()` and the functions around it in `src/page.inc`, run in Node.js with the engine behind them: six questions are typed with 6 letters per second, and the time counts from Enter to
the first word. Two runs with the page of 4.1.0 and three with the one of 4.1.1, on the same engine ([mac-enter-v4.1.1.jsonl](../results/raw/mac-enter-v4.1.1.jsonl)). The model was open. The last two columns: the whole question is pasted and sent at once.

| question | 4.1.0 | 4.1.1 | pasted, 4.1.0 | pasted, 4.1.1 |
| --- | --- | --- | --- | --- |
| how photosynthesis works | 2.5 to 2.6 s | **0.2 to 0.3 s** | 2.4 s | 0.5 s |
| and at night? (the same chat) | 0.2 s | 0.2 s | 0.3 s | 0.3 s |
| a letter to leave a gym | 2.2 to 2.5 s | **0.2 to 0.3 s** | 2.4 s | 1.2 s |
| the game Snake with three lives | 1.5 to 1.6 s | **0.2 to 0.3 s** | 1.6 s | 0.5 s |
| an invoice in Excel | 2.4 to 2.5 s | **0.2 s** | 2.5 s | 1.2 s |
| 22 % of 1,250 euros | 2.4 s | **0.3 s** | 2.4 s | 0.5 s |

* In 4.1.0 the model read the question while it was typed, but what the app tells it to do with it stood behind the question, so that came only after Enter: 210 to 550 tokens. Now it stands before the question and is read as soon as the first words
  say what is wanted.
* For the game the model now reads 1,397 tokens instead of 488, the kit and an example, and still begins six times sooner.

### Words that do not exist

A compressed model now and then writes a word that no dictionary has, or an English one. In answers of this model we took 90 words that the dictionary of macOS did not know, with their sentences: 38 are right (*tilacoidi*, *cloroplasti*), 52 are not. The model saw its own sentence
again and was asked what the word should be ([mac-words-v4.1.1.jsonl](../results/raw/mac-words-v4.1.1.jsonl)):

| | kept | mended | changed into something else |
| --- | --- | --- | --- |
| 38 right words | 35 | | 3 |
| 52 wrong words | 11 | 35 | 6 |

* The chat takes a proposal only if the dictionary knows it. The proposals of the dictionary itself did not help: with them in the question the model mended 31.
* The rules for small words of Italian ("un studio" becomes "uno studio", "nell'753" becomes "nel 753", "e economico" becomes "ed economico") changed 8 places in 1.5 million words of texts that come with macOS, and every time they were right.
* Of the words with a capital letter it asks only about foreign ones, such as *Explanation* in the middle of an Italian sentence, and about long ones, where less than every fifth letter may change. When it was asked about all of them, it changed
  *Romolo Augustolo* to *Romolo Augusto*. Names such as *Aristote*, which it took for Italian, have a list.
* All this only finds what is wrong as a word. A wrong date, a wrong name or a real word in the wrong place stays.

### With and without advice

Does a small model write better when it is told how to write a letter, an essay or a story? We tried eight ways on eight requests in Italian with two seeds each, 128 texts in all. Three judges, instances of a large language model and not people, read them in different orders, did not know which
text came from which way, put the texts of each request in an order and gave grades from 0 to 10 ([mac-texts-v4.1.1.jsonl](../results/raw/mac-texts-v4.1.1.jsonl)). The way of 4.1.0 was in both rounds.

| what stood beside the request | first round: grade, best text | second round: grade, best text |
| --- | --- | --- |
| how programs and files work here, as in 4.1.0 | **5.3**, 23 times | 5.1, 12 times |
| long advice for the kind of text | 4.0, 6 | |
| the same in Italian | 4.3, 3 | |
| long advice, and "only words that exist in Italian" | 4.7, 16 | |
| one sentence for the kind and a few rules | | 4.7, 4 |
| the few rules alone | | 5.3, 12 |
| nothing | | **5.5**, 12 |
| nothing, and temperature 0.25 | | 5.2, 8 |

* The more advice, the worse the language: the model carries the wording of the advice into the text, or avoids a plain word and invents another one. So a request for a text now goes to the model as it is. Only a speech gets the few rules, 5.4 against 4.6 without them,
  since it needs gaps for names and memories.
* The texts of a compact model are still far from those of somebody who writes well. Per 1,000 words the judges found about ten slips of language, and in texts about history several wrong dates or names. Read them before you send them.

## Hard problems

Chemistry and physics, chance, counting, puzzles, dates, money, and small programs to be read: 40 problems with one right answer, 36 in Italian and 4 in English. They were never used while we worked on 4.1.2, and a program has calculated the right answers. Swift Qwen4 35B with a limit of 8 GB on a MacBook Air M4 with 16 GB, in the app itself, a new chat for each problem, without thoughts, always with the same seed. Every question and every answer is in
[mac-problems-v4.1.2.jsonl](../results/raw/mac-problems-v4.1.2.jsonl).

| | 4.1.1 | 4.1.2 |
| --- | --- | --- |
| right | 36 of 40 | **38 of 40** |
| tokens of the text after the calculation, mean | 190 | 133 |
| seconds until the answer is complete, mean | 26 | 26 |
| median | 22 | 21 |
| longest | 60 | 80 |

A fraction and a percentage count like the decimal number. Two more of 40 can also be chance, so look at the others, too:

* On 40 other problems, which we had used all the time while we worked on it, it was 32 with 4.1.1 and 35 with a state of 4.1.2 shortly before its end, with 44 and 29 seconds on average.
* What is different: the model is told to let the program decide, with *if* and loops, and to try all possibilities, where it used to write down by hand what it only supposed. And the app does not let it write the same program again and again.
* Such a program is written at a temperature of 0.2, while the words around it keep the 0.6 of the settings. That comes from a comparison with everything at 0.2: on 14 of the hardest of the other problems, with four seeds each, the first program was right 34 times of 56 instead of 28, what had been calculated at the end 40 times instead of 35, and the answers had a quarter fewer tokens.
* What is still wrong is mostly wrong in the first program already: a law of physics that is used in the wrong way, a sentence that is misunderstood. A second program, written independently, does not help much. On 20 of the problems with four seeds the right results went from 74 to 76 %, since
  the same mistake comes again.
* You can look at how something was calculated: a click on *Program* above the answer shows the program and what it has printed.

## Large models

Qwen3-30B-A3B-Instruct-2507 by Alibaba: 30.5 billion parameters, 48 layers with 128 experts each, of which a token asks 8. The original
file has 61 GB. [large.md](large.md) explains how the engine and the compressor treat it. The raw results are in
[large-mac-v2.0.0.jsonl](../results/raw/large-mac-v2.0.0.jsonl) and [large-colab-v2.0.0.txt](../results/raw/large-colab-v2.0.0.txt). To
repeat them: `bench/answers.py`, `zerodram bench` and [large/](../large/README.md).

### Quality

The original and every file read the same texts, and their predictions are compared at every token:

| file | size | divergence | loss | same best token | exam |
| --- | --- | --- | --- | --- | --- |
| original | 61.1 GB | 0 | 1.4667 | 100% | 78.8% |
| Q4_K_M | 18.6 GB | 0.0138 | 1.4797 | 95.6% | 78.5% |
| UD-Q3_K_XL | 13.8 GB | 0.0346 | 1.4868 | 93.0% | 78.5% |
| **ZeroDRAM** | 10.7 GB | 0.0549 | 1.4657 | 91.4% | 77.5% |
| UD-IQ2_M | 10.8 GB | 0.0718 | 1.5139 | 90.1% | 76.3% |
| UD-Q2_K_XL | 11.8 GB | 0.0732 | 1.5086 | 89.8% | 76.7% |

* *Divergence* is the Kullback–Leibler divergence from the original per token, in nats, over 24 texts of 1,024 tokens, four of each kind:
  chats, questions and answers in many languages, programs, mathematics, web pages, encyclopedia in languages other than English. *Loss* is
  how well the real next token is predicted, less is better. *Same best token* counts how often both prefer the same one.
* *Exam*: 979 questions of MMLU with four possible answers, in 96 rows. Each row holds about ten questions with their
  answers, so that all but the first one come with examples. An answer counts if the right letter is the most likely one. By chance
  one would get 25%. The standard error of such a share is 1.3 points, but all files answer the same questions, so differences between
  files are more certain than that.
* The files for llama.cpp are those that Unsloth publishes, made with an importance matrix. They were decoded with the `gguf` package and
  evaluated by the same program as the original, with floating point activations. In llama.cpp itself they can be a little better or worse.
  Ours is what the engine itself answers with the finished file, with all its roundings.
* None of these texts were among the sample texts of our compressor, and neither was any question of MMLU. The 24 texts were not used
  for any decision either: other texts of the same kinds served for that. The exam did help to choose between versions of our file. The
  training parts of other exams were among the samples: ARC, SciQ, MedMCQA, RACE and OpenBookQA, a ninth of them. They teach no answers,
  because only the rounding errors are fitted to them, but a compressor without such samples does worse in this column.

By kind of text, divergence:

| file | chats | many languages | programs | mathematics | web | encyclopedia | exam |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Q4_K_M | 0.017 | 0.017 | 0.010 | 0.009 | 0.010 | 0.019 | 0.019 |
| UD-Q3_K_XL | 0.036 | 0.052 | 0.021 | 0.019 | 0.026 | 0.053 | 0.043 |
| ZeroDRAM | 0.061 | 0.065 | 0.028 | 0.037 | 0.042 | 0.096 | 0.082 |
| UD-IQ2_M | 0.077 | 0.103 | 0.040 | 0.043 | 0.054 | 0.113 | 0.095 |
| UD-Q2_K_XL | 0.084 | 0.115 | 0.036 | 0.039 | 0.052 | 0.113 | 0.087 |

The numbers of ZeroDRAM come from the engine with the finished file. The simulation on the GPU, which the compressor works with,
agrees with it: at 8,192 places of these texts the divergence is 0.055 for the simulation and 0.053 for the engine.

This is the file of version 2.0, with which all speeds below were measured. The compressor of 2.1 keeps small scales more exactly. The same
file written again has a divergence of 0.0539, a loss of 1.4707, 91.4% with the same best token, and 77.9% in the exam
([large-30b-scales-v2.1.0.txt](../results/raw/large-30b-scales-v2.1.0.txt)). It has the same size and structure, and it is the one that can be
downloaded.

### Speed and memory

MacBook Air with an M4 and 16 GB, 8 threads chosen by the program, 4 with a small limit. A server that stays open answers the same eight questions
as for the small models, one after the other, with up to 150 tokens each. The rows of a run wrote the same texts: `bench/open.py` compares them
and stops if they differ. Just before, the disk read this file at 1.7 to 1.8 GB per second. 3.0 and 2.1 in turns on one evening, raw results in
[large-open-v3.0.0.jsonl](../results/raw/large-open-v3.0.0.jsonl) and, for 2.0 and the last row of 2.1,
[large-open-v2.1.0.jsonl](../results/raw/large-open-v2.1.0.jsonl):

| version | limit | tokens per second | first token, s | memory | reported for the process | experts used per token | read per token | read per token, MB |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 3.0 | 8 GB | 40.0 (35.2 to 42.7) | 0.2 | 8.0 GB | 8.0 GB | 345 | 7 | 10 |
| 3.0 | 8 GB | 29.7 (22.1 to 30.6) | 0.4 | 7.3 GB | 8.0 GB | 346 | 13 | 19 |
| 3.0 | 4 GB | 18.8 (13.7 to 20.6) | 1.4 | 4.0 GB | 4.0 GB | 344 | 60 | 104 |
| 3.0 | 4 GB | 18.2 (11.8 to 20.0) | 1.4 | 4.0 GB | 4.0 GB | 345 | 60 | 104 |
| 3.0 | 2 GB | 6.9 (5.5 to 7.8) | 1.8 | 2.0 GB | 2.0 GB | 343 | 165 | 304 |
| 3.0 | 1 GB | 2.9 (2.7 to 3.2) | 1.9 | 1.0 GB | 1.0 GB | 347 | 278 | 694 |
| 2.1 | 8 GB | 27.2 (24.9 to 29.4) | 0.3 | 7.8 GB | 7.8 GB | 345 | 8 | 11 |
| 2.1 | 8 GB | 22.2 (7.5 to 25.6) | 1.1 | 7.4 GB | 7.4 GB | 340 | 48 | 81 |
| 2.1 | 4 GB | 14.9 (11.2 to 15.8) | 1.4 | 3.7 GB | 3.8 GB | 344 | 67 | 117 |
| 2.1 | 4 GB | 15.6 (11.7 to 16.9) | 1.4 | 3.8 GB | 3.8 GB | 344 | 67 | 117 |
| 2.1 | 2 GB | 6.4 (4.7 to 7.4) | 1.7 | 1.8 GB | 1.8 GB | 343 | 183 | 339 |
| 2.1 | 1 GB | 2.5 (2.4 to 2.8) | 1.9 | 0.7 GB | 0.8 GB | 347 | 331 | 792 |
| 2.0 | 8 GB | 24.1 (18.6 to 30.7) | 0.4 | 10.1 GB | 7.8 GB |  |  |  |
| 2.0 | 4 GB | 12.6 (9.0 to 16.1) | 1.8 | 10.9 GB | 3.8 GB |  |  |  |
| 2.0 | 2 GB | 6.4 (5.3 to 6.9) | 1.7 | 8.3 GB | 1.8 GB |  |  |  |

* *Memory* is what the computer gets back when the server ends: weights, conversations, tokenizer, program, and whatever the system keeps
  for the process without saying so. The column after it is the largest memory of the process as macOS counts it.
* **Version 2.0 took more than its limit on a Mac.** When an expert had to leave the buffer, its memory was given back in a way that macOS
  accepts, does not count any more, and nevertheless does not carry out. The computer missed up to 11 GB, whatever
  the limit was. With less free memory than that the system began to compress and swap, and the answers became slower. Linux was not
  affected. In 2.1 both columns agree.
* A server starts with the experts that most texts need while nobody asks anything, here for ten seconds before the first question.
* With a limit of 8 GB the speed depends on what the other programs of the computer need at that time. During the second rows with 8 GB the
  moving wallpaper of the locked screen took 1.1 GB, and the engine gave some of its memory back.
* With `--prefer 1`, see [large.md](large.md#the-group-in-memory), on the same evening:

|   | limit | tokens per second | first token, s | memory | reported for the process | experts used per token | read per token | read per token, MB |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `--prefer 1` | 4 GB | 28.1 (24.5 to 29.9) | 1.5 | 3.9 GB | 4.0 GB | 329 | 45 | 80 |
| `--prefer 1` | 2 GB | 11.7 (8.2 to 18.3) | 1.7 | 2.0 GB | 2.0 GB | 297 | 105 | 199 |

While another program read a large file again and again, at about 2 GB per second
([large-busy-v3.0.0.jsonl](../results/raw/large-busy-v3.0.0.jsonl)):

| version | limit | tokens per second | first token, s | memory | reported for the process | experts used per token | read per token | read per token, MB |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 3.0 | 8 GB | 31.4 (19.6 to 37.2) | 0.6 | 7.9 GB | 8.0 GB | 343 | 9 | 13 |
| 2.1 | 8 GB | 2.2 (1.7 to 4.3) | 3.6 | 2.1 GB | 4.5 GB | 344 | 228 | 419 |
| 3.0 | 8 GB | 15.6 (7.0 to 20.7) | 1.2 | 6.4 GB | 8.0 GB | 342 | 22 | 35 |
| 2.1 | 8 GB | 2.4 (1.8 to 3.6) | 3.6 | 1.4 GB | 3.2 GB | 344 | 232 | 426 |

A long text, and a question about it ([large-document-v3.0.0.jsonl](../results/raw/large-document-v3.0.0.jsonl), `bench/document.py`). *Before*: the
model gets the text first and the question later, as in the page, where it reads while somebody still writes:

| version | limit | the text comes | tokens | first token after the question | tokens per second then |
| --- | --- | --- | --- | --- | --- |
| 3.0 | 8 GB | with the question | 4,116 | 13.6 s | 31.3 |
| 3.0 | 8 GB | before | 4,116 | 0.3 s | 32.2 |
| 2.1 | 8 GB | with the question | 4,116 | 16.5 s | 17.4 |
| 3.0 | 4 GB | with the question | 4,116 | 15.9 s | 11.8 |
| 3.0 | 4 GB | before | 4,116 | 0.9 s | 12.0 |
| 2.1 | 4 GB | with the question | 4,116 | 17.0 s | 9.9 |

With a new process for every answer, version 2.0. The peaks in this table are those that macOS reported, see above:

|  | limit | tokens per second | first token, s | peak | experts used per token | read per token | read per token, MB | processor cores per token, mJ |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
|  | 8 GB | 15.8 (11.2 to 19.3) | 1.8 | 7.8 GB | 345 | 25 | 50 | 722 |
|  | 4 GB | 15.3 (11.9 to 17.9) | 1.7 | 3.8 GB | 345 | 67 | 124 | 713 |
|  | 2 GB | 6.9 (6.1 to 8.2) | 1.7 | 1.8 GB | 344 | 178 | 338 | 790 |
|  | 1 GB | 2.8 (2.6 to 3.5) | 1.7 | 812 MB | 346 | 339 | 776 | 937 |
|  | 400 MB | 1.5 (1.4 to 1.5) | 2.0 | 285 MB | 354 | 371 | 1,369 | 1,304 |
|  | 200 MB | 1.3 (1.3 to 1.4) | 2.1 | 142 MB | 355 | 391 | 1,535 | 1,163 |
| `--skip 0.1` | 4 GB | 21.7 (16.7 to 22.7) | 1.3 | 3.8 GB | 230 | 38 | 74 | 598 |
| `--skip 0.1` | 2 GB | 9.6 (8.5 to 11.8) | 1.3 | 1.8 GB | 230 | 112 | 217 | 657 |
| `--skip 0.1` | 1 GB | 3.8 (3.6 to 4.5) | 1.3 | 812 MB | 231 | 225 | 567 | 777 |

* Weights never go through the cache of the system. The disk read this file at 1.8 GB per second.
* Every answer starts with an empty buffer. In a longer conversation more of the experts are already there.
* With 1 GB or less, not even the weights that every token needs fit, and a part of them is read again for every token.
* The two rows with 400 and 200 MB answered two of the eight questions.
* `--skip 0.1` leaves out more experts, 4.7 per layer are left. This changes the answers: the divergence rises from 0.055 to
  0.096, and the share of right exam answers falls from 77.5% to 76.9%.

On a rented computer with an NVIDIA A100 (80 GB) and an Intel Xeon with AVX-512, the same questions:

|  | limits | tokens per second | first token, ms | experts copied to the GPU per token |
| --- | --- | --- | --- | --- |
| A100 | none | 87.9 (87.2 to 99.4) | 54 | 0 |
| A100 | `--gpu-memory 8000` | 48.6 (45.3 to 52.7) | 1,515 | 25 |
| A100 | `--gpu-memory 4000` | 32.7 (27.8 to 33.9) | 1,527 | 72 |
| A100 | `--gpu-memory 2000` | 19.4 (17.7 to 21.3) | 1,527 | 174 |
| A100 | `--gpu-memory 4000 --memory 4000` | 19.4 (14.7 to 22.1) | 1,847 | 75 |
| Xeon, 8 threads, no GPU | none | 14.5 (14.2 to 16.8) | 4,473 |  |

A prompt of 1,024 tokens and the tokens after it (`zerodram bench`). The MacBook with version 2.2
([large-prompt-v2.2.0.jsonl](../results/raw/large-prompt-v2.2.0.jsonl)), the others with 2.0:

|  | limit | prompt | tokens of the prompt per second | next token after 32 | after 1,024 |
| --- | --- | --- | --- | --- | --- |
| MacBook Air | 4 GB | 3.2 to 3.7 s | 275 to 318 | 24 ms | 26 ms |
| MacBook Air | 8 GB | 3.2 to 3.5 s | 295 to 320 | 23 to 24 ms | 26 ms |
| A100 | none | 0.43 s | 2,400 | 11 ms | 16 ms |
| A100 | `--gpu-memory 4000` | 0.97 s | 1,060 | 14 ms | 18 ms |
| Xeon, 8 threads | none | 17.9 s | 57 | 55 ms | 60 ms |

A text of 2,707 tokens, to be summarised: the answer began after 11 s with a limit of 4 GB and after 11 s with 8 GB, and then came
at 8.1 and 21.3 tokens per second.

On each computer all rows except those with `--skip` wrote the same texts. To compare the computers, a fixed sequence of prompts,
branches and steps runs on them, and the digest of all states and scores is the same on the M4, on the Xeon and on the A100, with
and without limits.

### A part of the file

`zerodram get MODEL --disk MB` keeps only a part of a file: what every token needs, and the experts that are used most. The answers are those
of the whole file, because missing experts come from the network when a token asks for them. This was measured on the MacBook Air with
Qwen3-30B-A3B, a limit of 4 GB and a simulated network of 50 MB per second that answers after 0.05 seconds. Four questions, one after the other:

| on the disk | seconds to the first token | tokens per second | loaded for a question |
| --- | --- | --- | --- |
| 90%, 9.6 GB | 8.4, 7.4, 5.0, 3.7 | 4.0, 1.5, 4.7, 8.3 | 178 to 843 MB |
| 75%, 8.0 GB | 22.4, 20.4, 13.7 | 1.4, 0.7, 1.5 | 1.2 to 2.6 GB |

With 6 MB per second and 0.3 seconds, a common line, the first token took 51 seconds with 90% of the file, and 0.6 came per second. So this is
for a disk that lacks the last tenth, and for the time while the file still arrives.

`--local` uses such a part without the network. The best experts that are there take the place of the missing ones, and the answers get worse. The
divergence from the whole file, for texts of five kinds:

| on the disk |  | chats | English books | other languages | Python | tables | all | same best token |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 90% | 9.6 GB | 0.34 | 0.63 | 0.43 | 0.92 | 0.27 | 0.52 | 74% |
| 75% | 8.0 GB | 0.89 | 0.73 | 0.81 | 2.09 | 0.54 | 1.01 | 63% |
| 60% | 6.4 GB | 2.20 | 2.06 | 1.91 | 3.62 | 1.15 | 2.19 | 41% |
| 50% | 5.4 GB | 3.56 | 2.99 | 2.89 | 4.88 | 2.13 | 3.29 | 30% |

For comparison: the whole file has a divergence of 0.05 from the original. Even with 90%, where only 4% of all requests for an expert miss,
the model is far from itself: the experts that are rarely asked matter very much when they are. Therefore a file is used from three
quarters on, and `--local` is for emergencies. Raw results: [large-part-v3.0.0.txt](../results/raw/large-part-v3.0.0.txt).

## DeepSeek V4 Flash

DeepSeek-V4-Flash-0731 has 284 billion parameters in 43 layers with 256 experts each, of which a token asks 6. The original file has 167 GB,
with 4 bits for most weights. Raw results: [large-v4-v2.2.0.txt](../results/raw/large-v4-v2.2.0.txt).

The original and the compressed model read the same texts, 1,024 tokens each, which no decision has used:

| texts | divergence | loss | same best token |
| --- | --- | --- | --- |
| chats | 0.012 | 1.671 → 1.672 | 94.4% |
| many languages | 0.181 | 1.770 → 1.842 | 87.4% |
| programs | 0.014 | 0.824 → 0.822 | 96.7% |
| mathematics | 0.017 | 0.966 → 0.963 | 96.7% |
| web | 0.051 | 2.013 → 2.030 | 89.4% |
| encyclopedia | 0.185 | 1.503 → 1.564 | 87.3% |
| thoughts | 0.017 | 0.978 → 0.981 | 96.0% |
| exam | 0.103 | 1.731 → 1.767 | 90.3% |
| all | 0.064 | 1.386 → 1.405 | 92.6% |

* Exam: 83.1% of 498 questions of MMLU are answered right, 84.9% by the original. The standard error is 1.7 points.
* These numbers come from the simulation on the GPU, which the compressor works with. The engine itself read the first 8 texts of five
  kinds: divergence 0.043, loss 1.366 → 1.374, the same best token in 93.8% of the cases.
* The model loses more in languages other than English than elsewhere.
* The file has 114 GB, 3.2 bits for a weight. We have not measured other files of this size, so there is no comparison here.
* **With little memory it is slow.** 3.3 GB always have to be in memory, and a token needs 258 experts of 10 MB; those that are not in
  memory come from the disk. On the virtual machine 434 tokens, prompts and single ones, took 124 seconds with the whole file in memory (8
  threads) and 325 seconds with a limit of 24 GB (5 threads), with the same bits.

Another virtual machine, 8 threads of an AMD EPYC 7B12, had a slow disk: 230 to 250 MB per second for one reader. A server answered two questions
with 32 tokens each ([large-v4-v3.0.0.jsonl](../results/raw/large-v4-v3.0.0.jsonl), `bench/open.py`):

| limit | seconds per token | first token, s | experts read per token | read per token | reported for the process | with the cache of the system |
| --- | --- | --- | --- | --- | --- | --- |
| 24 GB | 3.9 | 69 | 146 | 1.6 GB | 24.0 GB | 25.7 GB |
| 16 GB | 3.2 | 55 | 176 | 1.9 GB | 16.0 GB | 17.9 GB |
| 8 GB | 3.6 | 53 | 229 | 2.6 GB | 8.0 GB | 10.5 GB |
| 4 GB | 4.2 | 46 | 313 | 3.8 GB | 4.0 GB | 6.6 GB |

With two short answers and a rented disk that is not always equally fast, the differences between the limits say little. All of them are slow,
and all work. The last column also counts parts of the file that Linux keeps copies of after it has read them. It gives them up as soon as a
program needs the memory.

**On a MacBook Air** (M4, 16 GB, no fan, the whole file on its own SSD) it is three times as fast, because this SSD delivers more than 2 GB per second
([large-v4-mac-v3.2.0.jsonl](../results/raw/large-v4-mac-v3.2.0.jsonl)). A text goes on after a prompt that begins with an empty memory:

| limit | text | prompt | milliseconds per token | experts read per token | read per token |
| --- | --- | --- | --- | --- | --- |
| 8 GB | an Italian README | 64 tokens in 17.6 s | 713 | 163 | 1.6 GB |
| 11 GB | the same | 64 tokens in 21.8 s | 638 | 143 | 1.4 GB |
| 8 GB | an answer that V4 has written | 27 tokens in 12.7 s | 790 | 165 | 1.8 GB |

**With an NVIDIA GPU beside the computer** (L4 with 24 GB, 12 threads of a Xeon with 2.2 GHz,
[large-card-v3.2.0.txt](../results/raw/large-card-v3.2.0.txt)): when everything that a token needs is in one of the two memories, it takes 197
milliseconds without the GPU, 144 with 12 GB of it for experts and 136 with 21 GB. The states are the same, bit for bit. The rest of these times is
work that the processor does alone. While experts still have to come from a disk, the room on the card counts like more memory.

## Models with 8 billion parameters that think

DeepSeek-R1-0528-Qwen3-8B and Nemotron-Cascade-8B by NVIDIA write down their thoughts before they answer. They have no experts, so every
token needs all weights. Everything was measured like the model with 30 billion parameters, on texts that no decision has used, and with
one more kind of text: questions with the thoughts and the answers of DeepSeek-R1. Raw results:
[large-r1-v2.1.0.txt](../results/raw/large-r1-v2.1.0.txt) and [large-nemotron-v2.1.0.txt](../results/raw/large-nemotron-v2.1.0.txt).

DeepSeek-R1-0528-Qwen3-8B, files for llama.cpp by Unsloth:

| file | size | divergence | loss | same best token | exam |
| --- | --- | --- | --- | --- | --- |
| original | 16.4 GB | 0 | 1.6958 | 100% | 68.9% |
| Q4_K_M | 5.0 GB | 0.0342 | 1.7085 | 92.6% | 69.7% |
| **ZeroDRAM** | 3.6 GB | 0.0961 | 1.7183 | 88.4% | 69.2% |
| Q3_K_M | 4.1 GB | 0.1166 | 1.7229 | 87.1% | 67.7% |
| UD-IQ3_XXS | 3.4 GB | 0.2120 | 1.7629 | 82.0% | 65.9% |

| file | chats | many languages | programs | mathematics | web | encyclopedia | thoughts | exam |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Q4_K_M | 0.037 | 0.043 | 0.016 | 0.013 | 0.027 | 0.083 | 0.013 | 0.047 |
| ZeroDRAM | 0.103 | 0.119 | 0.038 | 0.032 | 0.083 | 0.240 | 0.034 | 0.130 |
| Q3_K_M | 0.126 | 0.157 | 0.055 | 0.042 | 0.096 | 0.278 | 0.041 | 0.153 |
| UD-IQ3_XXS | 0.235 | 0.279 | 0.100 | 0.089 | 0.193 | 0.462 | 0.090 | 0.283 |

Nemotron-Cascade-8B, files for llama.cpp by bartowski:

| file | size | divergence | loss | same best token | exam |
| --- | --- | --- | --- | --- | --- |
| original | 16.4 GB | 0 | 2.5778 | 100% | 70.8% |
| Q4_K_M | 5.0 GB | 0.0651 | 2.6009 | 90.8% | 71.1% |
| IQ4_XS | 4.6 GB | 0.1113 | 2.6002 | 88.6% | 70.7% |
| **ZeroDRAM** | 4.3 GB | 0.1692 | 2.6509 | 85.7% | 69.7% |
| Q3_K_M | 4.1 GB | 0.2759 | 2.6245 | 81.8% | 69.7% |

| file | chats | many languages | programs | mathematics | web | encyclopedia | thoughts | exam |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Q4_K_M | 0.054 | 0.084 | 0.051 | 0.026 | 0.076 | 0.079 | 0.085 | 0.080 |
| IQ4_XS | 0.065 | 0.118 | 0.164 | 0.058 | 0.098 | 0.110 | 0.166 | 0.108 |
| ZeroDRAM | 0.166 | 0.136 | 0.204 | 0.060 | 0.334 | 0.173 | 0.112 | 0.202 |
| Q3_K_M | 0.187 | 0.299 | 0.279 | 0.116 | 0.403 | 0.275 | 0.374 | 0.266 |

* The first table of each model has the averages, the second one the divergence by kind of text.
* In the exam the models answer at once, without thoughts. Their real strength does not show there. The differences between
  the files are about as large as the standard error of 1.5 points.
* DeepSeek-R1 in 3.6 GB is closer to the original than Q3_K_M with 4.1. The file of Nemotron is not better than those for
  llama.cpp: it lies between two of them, in size and in quality.
* With the compressor of version 2.0, which rounded small scales too much, the divergence was 0.122 for DeepSeek-R1 and 0.275 for
  Nemotron, at the same size.

Speed with a prompt of 984 tokens and for the tokens after it (`zerodram bench`), on the rented computer with an A100 and a Xeon. Raw results:
[large-8b-speed-v2.1.0.txt](../results/raw/large-8b-speed-v2.1.0.txt).

| model |  | prompt | tokens of the prompt per second | tokens per second |
| --- | --- | --- | --- | --- |
| DeepSeek-R1 | A100 | 0.78 s | 1,260 | 77 |
| DeepSeek-R1 | Xeon, 8 threads | 15.4 s | 64 | 8.7 |
| Nemotron | A100 | 0.82 s | 1,200 | 75 |
| Nemotron | Xeon, 8 threads | 18.8 s | 52 | 7.8 |

Without `--gpu-memory` the GPU also reserves room for the longest conversation, 32,768 tokens in 2.5 GB. These two files were not measured
on a Mac yet.

## Pictures

The part of Qwen4 that sees pictures has 893 MB. For ZeroDRAM it is a file of 287 MB ([how it was made](large.md)). All measurements are in
[mac-eyes-v3.7.0.txt](../results/raw/mac-eyes-v3.7.0.txt), and the pictures and scripts in the branch `lab`, folder `v370`.

**Small print.** Pictures of texts that we wrote, with letters of 13 to 17 pixels in seven fonts, and the request to copy the text. How much does the right text surprise the model, token by token? A
token that gets less than half of all chances counts as wrong.

| | loss | wrong tokens |
| --- | --- | --- |
| **four texts that had no part in the rounding** | | |
| original weights | 0.077 | 10 of 500 |
| ZeroDRAM | 0.081 | 12 of 500 |
| the model without the picture | 1.997 | 238 of 500 |
| **four others, three of which had a part in it** | | |
| original weights | 0.040 | 5 of 709 |
| ZeroDRAM | 0.043 | 5 of 709 |

**Drawings.** 40 questions with a short answer about 28 drawings of our own: molecules, charts, clocks, dots to count, a table, a graph, a plan of work. Without chance and without thoughts. The original decides by itself how many tokens a
picture gets, 324 here, ZeroDRAM takes 256:

| | right |
| --- | --- |
| original weights, 324 tokens | 32 of 40 |
| original weights, 256 tokens | 31 of 40 |
| ZeroDRAM, 256 tokens | 33 of 40 |

All three make mostly the same mistakes. Qwen4 takes *p*-xylene for toluene, benzoic acid for salicylic acid and cyclohexane for benzene, adds up four numbers of a chart wrongly, and counts one of 5 or 9 dots too few. It answers all questions
about clocks, tables, graphs and curves.

**How large must letters be?** The same four others from pictures with a high resolution, which the engine made smaller. The size is that of the font in the picture that the model gets:

| pixels | 11 | 12 | 14 | 17 | 20 | 26 |
| --- | --- | --- | --- | --- | --- | --- |
| loss | 0.066 | 0.043 | 0.056 | 0.023 | 0.029 | 0.027 |
| wrong, of 709 | 10 | 8 | 6 | 2 | 5 | 3 |

So a page with letters of 12 pixels or more can be read. The engine takes as many tokens as that needs, up to 1,024, and says when it is not enough.

**Time.** Own drawings through the server of the app on a MacBook Air with 16 GB, automatic power, no thoughts. The memory limit was that of the app, 8.59 GB. Looking happens once, while somebody writes the question:

| picture | tokens | looking, s | first word after that, s | next question, s |
| --- | --- | --- | --- | --- |
| four shapes, 640 × 640 | 256 | 0.84 | 2.1 | 0.23 |
| a bar chart, 640 × 640 | 256 | 0.68 | 1.6 | 0.22 |
| a receipt, 640 × 640 | 256 | 0.68 | 1.7 | 0.28 |
| a molecule, 640 × 640 | 256 | 0.70 | 1.7 | 0.25 |
| a timetable, 479 × 202 | 90 | 0.25 | 1.3 | 0.26 |
| a recipe, 705 × 182 | 132 | 0.37 | 2.0 | 0.25 |
| a screen full of small print, 2940 × 1912 | 748 | 2.59 | 3.1 | 0.32 |

What it says about pictures is not always right. In our tests it called a violin that was photographed from close by a cello, and it read a receipt as something else in 8% of the attempts when chance had a say (temperature 0.6). That is why
the page takes 0.3 at most for pictures if the model does not think first.

## Long texts

How long a model takes to read a text that is new to it, before its answer begins. Version 3.6 on the MacBook Air with a limit of 8.59 GB. The text consists of the documents and
sources of this repository, and before every row the chip had cooled down to 50 °C or less. *Processor* is the same program with `--no-neural`, which reads as version 3.3 did. A
chip that is warm at the start reads more slowly with `auto`: the rows with 26,600 tokens began at 35 to 39 °C, because the power of the computer at rest was measured before them,
and Qwen4 read 16,384 tokens in 23 seconds from 42 °C and in 33 from 48 °C. Raw results: [mac-reading-v3.6.0.jsonl](../results/raw/mac-reading-v3.6.0.jsonl), `bench/reading.py`.

| | tokens | neural engine, `auto` | hottest | neural engine, `full` | hottest | processor, `auto` | hottest |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Qwen4 35B | 4,096 | 6.5 s (627/s) | 63 °C | 6.5 s (629/s) | 65 °C | 25 s (163/s) | 65 °C |
| Qwen4 35B | 16,384 | 23 to 33 s (504 to 700/s) | 61 to 64 °C | 20 s (804/s) | 73 °C | 113 s (145/s) | 67 °C |
| Qwen4 35B | 26,600 | 45 s (591/s) | 63 °C | 32 s (828/s) | 77 °C | 159 s (167/s) | 62 °C |
| Qwen4 35B | 65,536 | 144 s (454/s) | 65 °C | 83 s (785/s) | 81 °C | – | – |
| gpt-oss 20B | 4,096 | 4.7 s (864/s) | 60 °C | 4.6 s (883/s) | 63 °C | 13 s (316/s) | 68 °C |
| gpt-oss 20B | 16,384 | 34 s (487/s) | 63 °C | 25 s (666/s) | 74 °C | 99 s (166/s) | 68 °C |
| gpt-oss 20B | 26,600 | 67 s (400/s) | 63 °C | 53 s (504/s) | 78 °C | 194 s (137/s) | 74 °C |
| gpt-oss 20B | 65,536 | 422 s (155/s) | 67 °C | – | – | – | – |

* For 26,600 tokens, about 50 pages, the whole computer needs 785 J more than at rest with Qwen4 and the neural engine, and 2,181 J with the processor alone.
* The time of Qwen4 grows nearly in proportion to the length. In the other models every token looks at all earlier ones, so very long texts take longer per token.
* This is about reading. An answer is written on the processor, as fast as the tables of the models say.

**How exact it is.** Neither way computes with full precision: the processor rounds the numbers that go into a large product to 8 bits, the neural engine rounds results to half
precision. The reference is the same engine with exact products. For every eighth one of the first 2,560 tokens of `README.md` and `README.it.md` in version 3.3.0, Qwen4 35B:

| text | way | divergence | same best token | loss |
| --- | --- | --- | --- | --- |
| `README.md` | neural engine | 0.0057 | 98.1% | 1.323 |
| | processor | 0.0094 | 95.9% | 1.305 |
| | exact products | 0 | 100% | 1.308 |
| `README.it.md` | neural engine | 0.0087 | 96.6% | 1.809 |
| | processor | 0.0171 | 95.9% | 1.808 |
| | exact products | 0 | 100% | 1.807 |

For gpt-oss-20b the reference is OpenAI's original in single precision, so what the compression of the weights changes is in the numbers, too. The model answered two questions
about `README.md`, 743 tokens after a prompt of 2,400. The divergence is 0.0115 in both ways, and the best token is the same in 96.1% of the places with the neural engine and in
96.2% with the processor.

**Very long conversations.** Qwen4 was made for 1,048,576 tokens, and since version 3.8 a conversation can have so many. The old part of its keys and values lies in a file
([architecture](architecture.md#9-a-million-tokens-the-old-part-in-a-file-page-by-page)). The text of this test is the manual of Perl as it comes with macOS, 3.9 million letters, with two invented notes after 540,000
and 800,000 tokens. Limit 8.59 GB, `auto`, `bench/million.py`, raw results in [mac-million-v3.8.0.jsonl](../results/raw/mac-million-v3.8.0.jsonl):

| tokens in the conversation | read, once | next question, first word | written, tokens per second | most memory of the process |
| --- | --- | --- | --- | --- |
| 133,519 | 3:59 | 0.7 to 1 s | 20 to 23 | 8.6 GB |
| 524,337 | 18:58 | 1.1 to 1.3 s | 10 to 20 | 8.9 GB |
| 1,045,093 | 43:16 | 1.4 to 1.9 s | 13 to 21 | 8.7 GB |

* The first half of the million was read in 1,138 seconds, and the second half in 1,458, some hours earlier and after a restart of the program. The hottest place of the chip, the neural engine, had 63 to 78 °C.
* Version 3.7 read 131,072 tokens in 263 seconds and wrote 12.0 tokens per second after that, with 1.41 GB of the memory for the conversation. More than 262,144 were not possible.
* The first words after a long reading are slower: the experts of the last answer have left the memory for the text, and come back from the disk. After the first sentence the
  conversation of a million tokens gets 13 to 21 tokens per second. After twenty minutes of reading a computer without a fan is warm, and the automatic power is lower for a while: one answer had only 9.8 per second.
* A conversation of 139,520 tokens that is opened after a restart answers after 0.95 seconds. Without the neural engine the answer has the same words as without the restart; with it some can differ, because the two
  ways of reading round at different places.
* With a limit of 2 GB a conversation can have 28,640 tokens, with 2.5 GB 153,568, with 3 GB 483,296, and from 4 GB on 1,048,576. In version 3.7 it was 10,784, 28,032, 74,528 and 167,552.

**What it finds there.** A model that has read a million tokens does not see all of them at the same time: in every layer that looks back a token chooses 2,048 earlier ones. With the bare model, without the page, one of the two notes was
found when the question named what it is about, and the other one only when the question quoted its beginning. Asked for *two notes for the archivist*, it said that they are not there.
So the chat page puts the passages that have most to do with a question beside it once more. With them five of five questions about single sentences of this text were answered correctly,
and to a sixth, whose answer is not in the text, the model said so. These are few questions: do not take the word of a model for something that matters if it has read a thousand pages.
Reading the passages again takes 7 to 9 seconds in a conversation of a million tokens. With a manual of 97,000 tokens the first word came after 2.8 seconds. The page does it while the question is being typed.

## Shorter thoughts

With `--brief` the thoughts of Qwen4 begin with a sentence: *I will work through this step by step, write every step only once, check the result once, and then answer.* 14
questions about arithmetic, logic and small programs, temperature 0, at most 1,000 tokens of thoughts:

| the thoughts begin with | right answers | tokens of thoughts, mean of the first 7 questions |
| --- | --- | --- |
| nothing | 7 of 7 | 843 |
| this sentence | 14 of 14 | 572 |
| a sentence that asks for a quick answer | 11 of 14 | 387 |

So the program uses the careful one. Few questions, one model: this shows a direction, not more.

**A chat that changes its mind.** The first words of a prompt tell Qwen4 *Reasoning effort is set to off*, or another level. Whoever switches thoughts on in the middle of a chat changes them, and the whole chat is new to the model. Since version 3.8
the chat page lets it keep the words that it was read with (`"reread": false`, [server](server.md)). Does it still think then, and well? 16 questions with one right answer each, in Italian and English, temperature 0:

| thoughts | first words of the prompt | right answers | tokens written |
| --- | --- | --- | --- |
| short | for thoughts | 16 of 16 | 4,361 |
| short | for none | 16 of 16 | 5,406 |
| none | for none | 16 of 16 | 2,328 |
| none | for thoughts | 16 of 16 | 1,878 |

So nothing is lost, but the thoughts are a quarter longer. Below 4,000 tokens the page has the chat read again instead, which takes a few seconds.

## Power and heat

A MacBook Air has no fan, so what the processor draws makes it warm. With `--power auto` or `cool` the engine asks the 24 sensors of the chip once per
second, reads from macOS how much energy its own threads have used, and chooses how many fast and slow cores the next passes get. It wants the hottest
sensor at 58 °C (`auto`, after the first seconds of an answer) or 52 °C (`cool`). It does not wait between the passes. A slow core needs about a third of the energy for the same work.

One answer of 1,500 tokens by Qwen4 35B, a story, with a limit of 8.59 GB, version 3.6.1 ([mac-long-v3.6.1.jsonl](../results/raw/mac-long-v3.6.1.jsonl), `bench/long.py`).
Every row began after a minute of rest. For the first ten seconds of an answer `auto` allows all of the power, as long as no sensor has more than 75 °C:

| `--power` | tokens per second, first 10 s | later | on average | processor cores, later | energy per token | hottest sensor, later | hottest of all |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `auto` | 32.5 | 19 to 23 | 22.7 | 6.1 W | 0.34 J | 58 to 60 °C | 70 °C |
| `auto`, again | 34.5 | 17 to 21 | 21.1 | 6.7 W | 0.38 J | 56 to 59 °C | 70 °C |
| `auto --no-scout` | 30.9 | 19 to 21 | 21.7 | 6.2 W | 0.36 J | 58 to 60 °C | 72 °C |
| `auto`, version 3.6.0 | 26.9 | 15 to 19 | 18.2 | 6.8 W | 0.42 J | 55 to 59 °C | 62 °C |
| `cool` | 19.1 | 13 to 16 | 14.8 | 4.1 W | 0.30 J | 50 to 54 °C | 60 °C |
| `full` | 33.1 | 37 to 39 | 37.0 | 15.5 W | 0.42 J | 73 to 77 °C | 78 °C |

A story is the hardest text for the file that [guesses the next tokens](#qwen4-35b): in the five answers above it wins 4% there, and 16 to 41% in the four others.

Version 3.2 read a text for two minutes, one token after the other as in an answer, on battery ([mac-power-v3.2.0.jsonl](../results/raw/mac-power-v3.2.0.jsonl), `bench/power.py`):
`auto` had 26.2 tokens per second in the first 10 seconds, 15 to 18 after a minute and 17.6 on average, `cool` 14.4, and `full` 30.3.

The eight questions of `bench/open.py`, one right after the other, with 1,120 tokens in all
([mac-qwen4-v3.2.0.jsonl](../results/raw/mac-qwen4-v3.2.0.jsonl)). The modes ran in this order, so `cool` began on a hot chip:

| `--power` | tokens per second | the first answer | first token, s |
| --- | --- | --- | --- |
| `auto` | 16.2 (13.3 to 26.5) | 26.5 | 0.8 |
| `full` | 28.7 (25.4 to 30.7) | 27.9 | 0.7 |
| `cool` | 11.0 (9.9 to 12.0) | 10.6 | 1.0 |

* The answers are the same in all modes, bit for bit.
* A chat answer mostly takes less than half a minute and is followed by a pause, so it is nearer to the first ten seconds. When the computer is warm already, or another program
  works at the same time, less is left for the engine: with a second program computing all the time it was 9 tokens per second.
* The watts are those of the processor cores in this process. Memory, disk and display are not in them.
* On other computers, and where the sensors do not answer, `auto` goes by its own energy instead. Macs with a fan have not been measured.
* The threads now let their cores sleep while they wait for each other. That alone saves 9% of the energy, at the same speed.

## Other programs

A model with 9 GB in memory is felt by everything else that is open, and by the next model. `bench/others.py` measures that on a MacBook Air M4 with 16 GB, on battery and with a browser open: fresh copies of the models,
`--power auto`, both versions in turn, three rounds (two for the last case) ([mac-others-v3.8.2.jsonl](../results/raw/mac-others-v3.8.2.jsonl)). *Packed* is what macOS compressed in the whole computer in that time. The numbers are medians, with the range of all rounds:

| | version | packed, GB | first token, s | tokens per second | answer of 150 tokens, s |
| --- | --- | --- | --- | --- | --- |
| **Qwen4 35B has answered, gpt-oss 20B fast is opened**, 4 seconds later comes a question | 3.8.1 | 1.5 (1.5 to 1.6) | 2.2 (2.2 to 2.8) | 7 (5 to 22) | 23.7 (9.1 to 33.2) |
| | 3.8.2 | 0.4 (0.1 to 0.6) | 0.4 | 56 (56 to 57) | **3.0** |
| **gpt-oss 20B fast has answered, Qwen4 35B is opened**, 4 seconds later comes a question | 3.8.1 | 2.0 (1.0 to 2.9) | 1.7 (1.7 to 1.9) | 22 (7 to 24) | 8.6 (7.9 to 23.4) |
| | 3.8.2 | 1.7 (0.8 to 1.8) | 1.1 (1.0 to 1.4) | 34 (33 to 35) | **5.4** (5.3 to 5.9) |
| **gpt-oss 20B fast is closed**, another program takes 4 GB at once | 3.8.1 | 0.7 (0.4 to 4.0) | | | |
| | 3.8.2 | **0** | | | |
| **gpt-oss 20B fast waits**, after 10 seconds another program takes 3 GB, then comes a question | 3.8.1 | 5.2 (4.3 to 5.4) | 0.7 (0.7 to 1.0) | 51 (49 to 53) | 3.8 (3.5 to 3.9) |
| | 3.8.2 | **0.9** (0.8 to 1.0) | 1.4 (1.3 to 1.4) | 42 (40 to 44) | 5.0 (4.6 to 5.1) |
| **gpt-oss 20B fast is closed and opened again**, 2 seconds later comes a question | 3.8.1 | 0 | 0.5 (0.4 to 0.5) | 56 (55 to 58) | 3.1 (3.0 to 3.3) |
| | 3.8.2 | 0.7 (0.2 to 1.1) | 1.3 | 50 (46 to 54) | 4.3 (4.1 to 4.5) |

* Two things are new in 3.8.2: a model that was closed leaves the memory at once, and one that waits for the next question gives memory back at the first sign that others need it ([how](large.md#experts-on-demand)).
* The last two cases show what this costs. Whoever needs a lot of memory for something else, or closes the app and opens it again, waits about a second longer for the next answer, as part of the experts has to be read again.

## Beside a busy program

How fast is an answer while you use the computer? `bench/beside.py` asks five questions through the page of the open app, 160 tokens for each answer. Beside it works a program that behaves like a browser: it has twelve tabs of 100 MB, goes to
another one every two seconds, mostly one of three, and draws 60 times a second. MacBook Air M4 with 16 GB, on battery, a real browser was open, too. The versions took turns,
three rounds with gpt-oss and two with Qwen4 ([mac-beside-v3.8.3.jsonl](../results/raw/mac-beside-v3.8.3.jsonl), which is what version 4.0 was called then). Medians of all answers, with their range:

| | version | tokens per second | first token, s | read per token, MB | an answer of 160 tokens, s |
| --- | --- | --- | --- | --- | --- |
| **gpt-oss 20B fast** | 3.8.2 | 18 (6 to 30) | 1.6 | 96 | 10.1 |
| | 4.0 | **26** (13 to 40) | 1.2 | 54 | 7.5 |
| **Qwen4 35B** | 3.8.2 | 20 (14 to 26) | 1.8 | 100 | 9.8 |
| | 4.0 | **33** (24 to 45) | 1.5 | 43 | 6.3 |

* Version 3.8.2 gave back an eighth of its memory, 1.2 GB, as soon as 0.3 GB of the other programs had been unpacked, and took it again after ten seconds to ten minutes. Now it gives back only what is
  missing, and takes free memory at once ([how](large.md#experts-on-demand)).
* The other program feels a bit more of the model than before. A tab that macOS had packed took 26 ms at most, and with 3.8.2 20 ms. Of 17,300 pictures drawn beside 4.0 six came more than 8 ms late,
  the worst one 33 ms. Beside 3.8.2 it was one of 17,200, 72 ms late.
* If the computer does nothing else, both models are faster ([gpt-oss](#a-lighter-file), [Qwen4](#qwen4-35b)).

## ZeroDRAM Code

Does it help to keep the experts of code in memory? `bench/code.py` asks the same question about code twice, in a normal chat and in
ZeroDRAM Code, each time after a question of a chat has filled the memory, and 20 seconds later, as if somebody wrote the question meanwhile.
Before that, three questions of each kind showed the engine what they take. Qwen4 35B, 160 tokens for each answer, MacBook Air M4 with 16 GB,
the app with the same model open beside it ([mac-code-v4.0.8.jsonl](../results/raw/mac-code-v4.0.8.jsonl)):

| memory | question | experts read, chat | in Code | tokens per second, chat | in Code | the same answer |
| --- | --- | --- | --- | --- | --- | --- |
| 6 GB | mean of a column of a CSV file | 8,254 | 7,553 (−8.5 %) | 24.1 | 24.6 | yes |
| 6 GB | primes with the sieve of Eratosthenes | 8,990 | 8,750 (−2.7 %) | 23.1 | 23.2 | yes |
| 4 GB | mean of a column of a CSV file | 15,072 | 14,841 (−1.5 %) | 16.1 | 16.2 | yes |
| 4 GB | primes with the sieve of Eratosthenes | 14,801 | 14,363 (−3.0 %) | 16.5 | 17.0 | yes |

* The answers were the same, word for word: which experts are in memory does not change what the model takes.
* It reads a little less, and the speed stays about the same. An answer of 160 tokens takes about 58,000 experts, and the memory holds a small
  part of those that code uses, so after a few dozen tokens it has changed anyway. What is there at the beginning helps only the beginning.

Could Code go faster if the model took the experts that are in memory when others are only a bit better (`--prefer 1`)? The 120 programs
of [the exam](#qwen4-35b), in Code with 6 GB, the same seeds ([mac-code-exam-v4.0.8.jsonl](../results/raw/mac-code-exam-v4.0.8.jsonl)):

| | programs right | Python | JavaScript | SQL | time for all |
| --- | --- | --- | --- | --- | --- |
| Code | **112 of 120** | 86 of 90 | 14 of 15 | 12 of 15 | 849 s |
| Code with `--prefer 1` | 106 of 120 | 81 of 90 | 13 of 15 | 12 of 15 | 614 s |

It is 1.4 times as fast, but makes six more mistakes, among them three programs that Python cannot even read. So Code does not do that.
Code has the same 112 as the exam in a chat, as it should.

Code chats also give the model a short instruction of their own. The first one asked for a few words on how a program works, and the model
wrote them even where the question wanted only the code: in 116 of 120 answers, with 29 % more tokens and 108 programs right. Now it says that
somebody who wants only the code gets only the code: 112 right (Python 85, JavaScript 12, SQL 15), 18 answers with words after the code,
and 12,690 tokens in place of 12,884.

## Small models

Measured on December 23, 2026 with nothing else running. The weight files are those of `tools/make.sh`, and `bench/tables.py` turns the raw results into these tables.

### Whole answers

Eight questions, answers of up to 150 tokens with the usual sampling (temperature 0.2), a new process for each answer
(`bench/answers.py`). All variants of a table wrote the same texts. *Peak* is the largest memory of the process as macOS counts it,
including the code, the tokenizer and all buffers, for the worst of the eight answers.

|  | limit | tokens per pass | tokens per second | peak, MB | read per 1,000 tokens, GB | processor cores per token, mJ |
| --- | --- | --- | --- | --- | --- | --- |
| compact-135m | smallest | 1.81 | 54.0 (23.9 to 71.0) | 6.6 | 38.6 | 95.1 |
| compact-135m without the table | smallest | 1.18 | 34.6 (30.1 to 48.9) | 6.5 | 58.7 | 108.3 |
| compact-135m | 20 MB | 1.83 | 59.9 (52.3 to 90.4) | 12.8 | 35.7 | 92.9 |
| compact-135m | 30 MB | 1.82 | 77.3 (55.7 to 99.4) | 22.7 | 30.5 | 91.3 |
| compact-135m | 50 MB | 1.83 | 115 (92 to 158) | 42.7 | 19.4 | 87.9 |
| compact-135m-fast | none | 1.39 | 770 (701 to 827) | 6.9 | 0.0 | 27.7 |
| exact-135m | smallest | 1.66 | 38.0 (27.6 to 43.2) | 9.0 | 59.0 | 101.5 |
| exact-135m-fast | none | 1.39 | 703 (606 to 845) | 10.6 | 0.0 | 26.7 |
| compact-360m | smallest | 1.87 | 21.6 (13.8 to 40.7) | 7.9 | 106.9 | 228.8 |
| compact-360m without the table | smallest | 1.28 | 12.2 (9.9 to 37.8) | 7.9 | 155.6 | 253.6 |
| compact-360m with the draft model compact-135m | smallest | 2.16 | 18.2 (12.7 to 36.9) | 12.9 | 115.4 | 236.0 |
| compact-360m-fast | none | 1.50 | 351 (288 to 684) | 9.7 | 0.0 | 60.8 |
| exact-360m | smallest | 1.60 | 14.1 (12.0 to 23.0) | 10.8 | 150.9 | 248.1 |
| exact-360m-fast | none | 1.38 | 338 (294 to 399) | 14.4 | 0.0 | 58.5 |

* "Smallest" is `--memory 1`: the program takes as much as it needs and not more. The weights then come from the disk in every pass, at
  2.3 GB per second. The files were not in the cache of the system, which the measurement checks before every run.
* The disk decides the speed with a limit, and it varies: it read copies of the same files at 3.3 GB per second when they had just
  been written. A pass then takes about a quarter less time.
* Without a limit the file is mapped. Its pages belong to the cache of the system and are not in these numbers: add the size of the file
  to see what the computer has in memory. The system takes them back when another program needs memory.
* The energy is what macOS counts for the processor cores of the process. The disk, the memory chips and other units are not in it.
* The draft model saves passes of the large model, but it is not faster here: both share the limit, and the draft model reads its own
  weights for every token that it writes. It is meant for models that are much larger than their draft.

### One prompt, one token

Every run is a new process (`bench/program.py`, five rounds, all configurations in turns, the number of threads that the program
chooses): it opens the file, reads a prompt of 1,024 tokens and then writes single tokens, without guessing. *Afterwards* is the
memory that it still holds at the end, with the conversation.

| file | limit | threads | peak, MB | afterwards, MB | prompt of 1,024 tokens, ms | next token after 32, ms | after 1,024, ms |
| --- | --- | --- | --- | --- | --- | --- | --- |
| compact-135m (v1.1.0) | smallest | 4 | 9.1 | 5.5 | 289 (285 to 309) | 30.21 (30.09 to 31.22) | 34.30 (33.90 to 86.76) |
| compact-135m-fast (v1.1.0) | none | 8 | 26.9 | 11.8 | 101 (101 to 102) | 1.38 (1.34 to 1.40) | 1.78 (1.73 to 1.90) |
| exact-135m (v1.1.0) | smallest | 4 | 11.5 | 7.5 | 443 (428 to 460) | 41.17 (40.90 to 41.80) | 50.55 (50.23 to 57.24) |
| exact-135m-fast (v1.1.0) | none | 8 | 42.3 | 27.0 | 100 (98 to 101) | 1.57 (1.54 to 1.58) | 2.27 (2.23 to 2.49) |
| compact-360m (v1.1.0) | smallest | 4 | 11.6 | 6.4 | 768 (745 to 800) | 83.65 (83.09 to 90.11) | 93.08 (92.26 to 98.90) |
| compact-360m-fast (v1.1.0) | none | 8 | 42.6 | 18.7 | 234 (232 to 234) | 3.26 (3.24 to 3.35) | 3.84 (3.80 to 3.94) |
| exact-360m (v1.1.0) | smallest | 4 | 14.6 | 9.3 | 1002 (973 to 1088) | 103.87 (102.40 to 189.23) | 118.47 (117.57 to 125.86) |
| exact-360m-fast (v1.1.0) | none | 8 | 67.0 | 44.9 | 226 (225 to 233) | 3.38 (3.33 to 3.47) | 4.71 (4.68 to 4.81) |

Version 2.2 against 2.1 in turns, three rounds, the next token after 32 in ms ([small-v2.2.0.jsonl](../results/raw/small-v2.2.0.jsonl)):

| file | 1 thread | 4 threads | 8 threads |
| --- | --- | --- | --- |
| compact-135m-fast | 4.87 to 3.85 | 1.87 to 1.77 | 1.34 to 1.28 |
| compact-360m-fast | 12.78 to 10.00 | 4.28 to 3.93 | 3.25 to 2.91 |
| exact-135m-fast | 2.41 to 2.41 | 1.75 to 1.74 | 1.47 to 1.47 |

Fewer threads need less memory, and more memory for weights gives more speed. With the small compact 135M file:

| file | limit | threads | peak, MB | afterwards, MB | prompt of 1,024 tokens, ms | next token after 32, ms | after 1,024, ms |
| --- | --- | --- | --- | --- | --- | --- | --- |
| compact-135m (v1.1.0) | smallest | 1 | 6.8 | 5.0 | 600 (597 to 600) | 32.15 (32.01 to 32.92) | 35.90 (35.28 to 38.96) |
| compact-135m (v1.1.0) | smallest | 2 | 7.6 | 5.2 | 357 (352 to 361) | 30.30 (30.27 to 84.70) | 34.36 (34.10 to 34.41) |
| compact-135m (v1.1.0) | 20 MB | 4 | 16.9 | 11.7 | 193 (189 to 199) | 27.58 (27.46 to 27.75) | 30.76 (30.25 to 30.95) |
| compact-135m (v1.1.0) | 30 MB | 4 | 26.9 | 21.7 | 185 (184 to 187) | 23.37 (23.24 to 23.43) | 26.39 (26.16 to 28.14) |
| compact-135m (v1.1.0) | 50 MB | 4 | 46.9 | 41.7 | 173 (172 to 175) | 15.73 (15.65 to 16.33) | 18.87 (18.62 to 20.07) |

And without a limit, by the number of threads:

| file | limit | threads | peak, MB | afterwards, MB | prompt of 1,024 tokens, ms | next token after 32, ms | after 1,024, ms |
| --- | --- | --- | --- | --- | --- | --- | --- |
| compact-135m-fast (v1.1.0) | none | 1 | 21.1 | 10.8 | 340 (338 to 341) | 4.86 (4.78 to 4.86) | 5.63 (5.51 to 5.65) |
| compact-135m-fast (v1.1.0) | none | 2 | 22.1 | 11.0 | 177 (177 to 180) | 2.74 (2.73 to 2.75) | 3.29 (3.28 to 3.29) |
| compact-135m-fast (v1.1.0) | none | 4 | 23.7 | 11.3 | 132 (122 to 142) | 2.09 (2.07 to 2.13) | 2.61 (2.25 to 2.66) |
| compact-135m-fast (v1.1.0) | none | 6 | 25.3 | 11.5 | 107 (106 to 110) | 1.47 (1.45 to 1.49) | 1.88 (1.83 to 1.98) |
| compact-135m-fast (v1.1.0) | none | 8 | 26.9 | 11.8 | 99 (99 to 100) | 1.34 (1.31 to 1.35) | 1.70 (1.69 to 1.77) |
| compact-135m-fast (v1.1.0) | none | 10 | 28.4 | 12.0 | 99 (98 to 99) | 1.17 (1.16 to 1.17) | 1.53 (1.53 to 1.54) |

Without a limit the program takes eight threads on this computer and leaves two cores to other programs. With a limit it takes four,
because then the disk decides. The single tokens of these tables follow directly after the prompt. For about 0.2 s macOS then still
spreads the threads that have used the matrix unit over fast and slow cores, which makes a few threads slower than they are later.

### Several conversations

One pass over the weights with one token for each conversation (`bench/engine.py`), 128 tokens in each:

| file | limit | threads |  | ms |
| --- | --- | --- | --- | --- |
| compact-135m-fast | none | automatic | one token for each of 2 sessions | 1.55 (1.46 to 1.99) |
| compact-135m-fast | none | automatic | one token for each of 4 sessions | 2.04 (1.90 to 2.33) |
| compact-135m-fast | none | automatic | one token for each of 8 sessions | 3.00 (2.83 to 3.29) |
| compact-135m-fast | none | automatic | one token for each of 16 sessions | 4.84 (4.64 to 5.22) |
| compact-135m-fast | none | automatic | one token for each of 32 sessions | 7.00 (6.68 to 7.71) |
| exact-135m-fast | none | automatic | one token for each of 2 sessions | 2.15 (1.92 to 2.33) |
| exact-135m-fast | none | automatic | one token for each of 4 sessions | 2.15 (2.04 to 2.40) |
| exact-135m-fast | none | automatic | one token for each of 8 sessions | 3.35 (3.24 to 3.67) |
| exact-135m-fast | none | automatic | one token for each of 16 sessions | 5.30 (5.04 to 5.62) |
| exact-135m-fast | none | automatic | one token for each of 32 sessions | 9.44 (9.13 to 9.81) |

### Compared with llama.cpp

The same tokens in `llama-server` of llama.cpp (`bench/llama.py`), build 10434 from Ollama 0.32.14: a prompt of 1,024 tokens and
single tokens after it, with a new process for every run. The models are the public Q8_0 file and files that llama.cpp made from
it.

| file | limit | options | peak, MB | afterwards, MB | prompt of 1,024 tokens, ms | next token after 32, ms | after 1,024, ms |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Q8_0 | none | -ngl 0 -t 4 -c 2048 -np 1 | 284.4 | 248.9 | 1334 (1307 to 1337) | 2.48 (2.46 to 2.48) | 4.09 (4.05 to 4.23) |
| Q4_K_M | none | -ngl 0 -t 4 -c 2048 -np 1 | 197.4 | 161.5 | 1229 (1208 to 1283) | 2.25 (2.24 to 2.27) | 3.81 (3.81 to 3.83) |
| Q4_0 | none | -ngl 0 -t 4 -c 2048 -np 1 | 231.2 | 195.7 | 1113 (1110 to 1127) | 1.76 (1.75 to 1.77) | 3.31 (3.29 to 3.34) |
| Q4_0 small buffers | none | -ngl 0 -t 4 -c 2048 -np 1 --cache-ram 0 -ub 64 -b 64 -ctk q8_0 -ctv q8_0 --no-warmup | 194.2 | 158.4 | 964 (962 to 970) | 1.80 (1.79 to 1.86) | 3.75 (3.74 to 3.77) |
| Q8_0 GPU | none | -ngl 99 -c 2048 -np 1 | 135.3 | 135.3 | 151 (149 to 164) | 4.86 (4.68 to 6.21) | 3.64 (3.61 to 3.65) |
| Q8_0 8 threads | none | -ngl 0 -t 8 -c 2048 -np 1 | 284.6 | 265.6 | 981 (981 to 981) | 2.38 (2.32 to 2.40) | 4.71 (4.56 to 4.71) |
| Q4_0 8 threads | none | -ngl 0 -t 8 -c 2048 -np 1 | 232.0 | 212.9 | 871 (868 to 880) | 1.89 (1.75 to 1.94) | 4.23 (4.21 to 4.40) |
| Q4_K_M 8 threads | none | -ngl 0 -t 8 -c 2048 -np 1 | 197.5 | 178.1 | 1268 (1252 to 1274) | 2.31 (2.29 to 2.36) | 4.50 (4.46 to 4.53) |

* The pages of the mapped weight file are not in these numbers, the same as for ZeroDRAM without a limit. On the processor llama.cpp
  also makes its own copy of the weights in another order, which is.
* Eight threads instead of four make llama.cpp faster for the prompt with two of the three files, and slower for single tokens in a
  long conversation with all of them. ZeroDRAM takes eight, and its times with four are in the table above.
* Prompts depend on the build. An older one (b5046) that uses Apple's Accelerate library for them, measured with its own `llama-bench`
  and four threads: 469 ms for the prompt and 2.5 ms for a token with Q8_0 and 508 ms for the prompt and 1.9 ms for a token with Q4_0.
* llama.cpp runs far more models on far more computers. This says how the two do with one small model on one computer.

### Quality of the compact files

How far the predictions are from those of the original model (`bench/quality.py`). *Divergence* is the Kullback–Leibler divergence
per token, in nats. *Loss* is how much worse the real next token is predicted, in nats. *Same best token* counts how often both prefer
the same token. ± is the standard error over the texts.

| text | file | MB | divergence from the original | loss above the original | same best token |
| --- | --- | --- | --- | --- | --- |
| books | exact-135m | 94.6 | 0.0663 ± 0.0008 | +0.0575 ± 0.0019 | 83.1% |
| books | compact-135m | 66.8 | 0.0485 ± 0.0012 | +0.0408 ± 0.0023 | 87.2% |
| books | llama.cpp Q8_0 | 144.8 | 0.0000 ± 0.0000 | +0.0000 ± 0.0000 | 99.9% |
| books | llama.cpp Q6_K | 138.4 | 0.0039 ± 0.0001 | +0.0038 ± 0.0006 | 95.9% |
| books | llama.cpp Q5_K_M | 112.1 | 0.0312 ± 0.0004 | +0.0283 ± 0.0012 | 88.6% |
| books | llama.cpp Q4_K_M | 105.5 | 0.0541 ± 0.0009 | +0.0406 ± 0.0018 | 85.6% |
| books | llama.cpp IQ4_XS | 91.3 | 0.1527 ± 0.0019 | +0.1269 ± 0.0029 | 76.4% |
| books | llama.cpp Q4_0 | 91.7 | 0.2293 ± 0.0029 | +0.2033 ± 0.0046 | 72.3% |
| books | llama.cpp Q3_K_M | 93.5 | 0.1439 ± 0.0015 | +0.1245 ± 0.0027 | 77.0% |
| books | llama.cpp Q2_K | 88.2 | 0.2828 ± 0.0046 | +0.2473 ± 0.0054 | 68.4% |
| books | exact-360m | 230.7 | 0.0191 ± 0.0003 | +0.0152 ± 0.0011 | 93.8% |
| books | compact-360m | 190.9 | 0.0301 ± 0.0009 | +0.0287 ± 0.0016 | 90.1% |
| languages | exact-135m | 94.6 | 0.1033 ± 0.0028 | +0.0847 ± 0.0042 | 79.8% |
| languages | compact-135m | 66.8 | 0.0930 ± 0.0052 | +0.0686 ± 0.0049 | 82.5% |
| languages | llama.cpp Q8_0 | 144.8 | 0.0000 ± 0.0000 | +0.0000 ± 0.0000 | 99.9% |
| languages | llama.cpp Q6_K | 138.4 | 0.0079 ± 0.0003 | +0.0064 ± 0.0010 | 93.9% |
| languages | llama.cpp Q5_K_M | 112.1 | 0.0497 ± 0.0016 | +0.0419 ± 0.0030 | 86.1% |
| languages | llama.cpp Q4_K_M | 105.5 | 0.0746 ± 0.0021 | +0.0547 ± 0.0036 | 82.8% |
| languages | llama.cpp IQ4_XS | 91.3 | 0.2407 ± 0.0080 | +0.1972 ± 0.0081 | 71.1% |
| languages | llama.cpp Q4_0 | 91.7 | 0.3559 ± 0.0096 | +0.3107 ± 0.0088 | 65.1% |
| languages | llama.cpp Q3_K_M | 93.5 | 0.2307 ± 0.0075 | +0.1993 ± 0.0068 | 71.0% |
| languages | llama.cpp Q2_K | 88.2 | 0.4626 ± 0.0145 | +0.3723 ± 0.0126 | 60.5% |
| languages | exact-360m | 230.7 | 0.0269 ± 0.0009 | +0.0179 ± 0.0017 | 91.9% |
| languages | compact-360m | 190.9 | 0.0610 ± 0.0035 | +0.0459 ± 0.0030 | 86.2% |
| chats | exact-135m | 94.6 | 0.0555 ± 0.0018 | +0.0662 ± 0.0025 | 88.6% |
| chats | compact-135m | 66.8 | 0.0525 ± 0.0019 | +0.0568 ± 0.0026 | 89.5% |
| chats | llama.cpp Q8_0 | 144.8 | 0.0000 ± 0.0000 | +0.0000 ± 0.0000 | 100.0% |
| chats | llama.cpp Q6_K | 138.4 | 0.0039 ± 0.0001 | +0.0044 ± 0.0006 | 96.9% |
| chats | llama.cpp Q5_K_M | 112.1 | 0.0308 ± 0.0008 | +0.0309 ± 0.0017 | 91.6% |
| chats | llama.cpp Q4_K_M | 105.5 | 0.0508 ± 0.0014 | +0.0630 ± 0.0028 | 89.3% |
| chats | llama.cpp IQ4_XS | 91.3 | 0.1486 ± 0.0040 | +0.1530 ± 0.0053 | 82.5% |
| chats | llama.cpp Q4_0 | 91.7 | 0.2093 ± 0.0065 | +0.2249 ± 0.0072 | 79.3% |
| chats | llama.cpp Q3_K_M | 93.5 | 0.1354 ± 0.0034 | +0.1394 ± 0.0054 | 83.0% |
| chats | llama.cpp Q2_K | 88.2 | 0.2664 ± 0.0079 | +0.3105 ± 0.0102 | 76.7% |
| chats | exact-360m | 230.7 | 0.0083 ± 0.0004 | +0.0084 ± 0.0008 | 95.8% |
| chats | compact-360m | 190.9 | 0.0304 ± 0.0012 | +0.0361 ± 0.0020 | 92.4% |

The texts were not used for the calibration: 48 parts of four books (Austen, Melville, Carroll, Chesterton), the Universal Declaration of
Human Rights in 13 languages, and 64 chats that the original model wrote.

* The reference for 135M is its public 8-bit GGUF file with floating point activations. It is the closest to the original that we had
  here. llama.cpp gives the same predictions for this file: its row Q8_0 is a check of the whole measurement.
* The other GGUF types were made by llama.cpp from that file, with its usual settings and without an importance matrix, and
  evaluated by llama.cpp itself (`bench/gguf.py`). Its K types need rows of 256 numbers, which this small model does not have, so
  llama.cpp takes a larger type for most of its matrices. For larger models its files are smaller in proportion.
* The reference for 360M is the INT8 export with floating point activations, so the numbers for 360M say what our compressor adds
  to the errors of that export.
* The compact 135M file is closer to the original than the INT8 export on all three kinds of text and by all three measures. The
  differences in divergence are 0.018 ± 0.001 on books, 0.010 ± 0.004 on languages and 0.003 ± 0.001 on chats.
* All chats start with the same system text. A beginning that several texts share counts only once. Otherwise the way the numbers
  happen to round in its 24 tokens would move the average of all chats, by up to 0.006 for the loss.
* This says nothing about whether the answers are true. A model of this size is often wrong, in every format.

### Compared with earlier versions

The same Python process with either library: memory beyond the interpreter, a prompt of 1,024 tokens, and the median time for a
token with its selection. Version 0.9.7 mapped nothing and had no limit. Exact files choose the same tokens in both.

| version | file | size, MB | threads | peak, MB | afterwards, MB | prompt, ms | token, ms |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 0.9.7 | INT8 135M | 138.3 | 4 | 66.1 | 66.1 | 134 (127 to 141) | 3.70 (3.64 to 3.73) |
| 1.1.0 | exact-135m-fast | 111.7 | 4 | 35.5 | 23.7 | 134 (125 to 139) | 2.93 (2.77 to 3.00) |
| 1.1.0 | exact-135m-fast | 111.7 | automatic | 39.3 | 24.2 | 107 (106 to 109) | 2.25 (2.24 to 2.35) |
| 1.1.0 | compact-135m-fast | 83.1 | automatic | 25.1 | 10.0 | 104 (104 to 104) | 1.76 (1.75 to 1.77) |
| 0.9.7 | INT8 360M | 366.2 | 4 | 114.2 | 114.2 | 314 (314 to 317) | 7.69 (7.59 to 7.76) |
| 1.1.0 | exact-360m-fast | 275.1 | 4 | 58.6 | 40.5 | 327 (322 to 330) | 5.82 (5.79 to 5.86) |
| 1.1.0 | exact-360m-fast | 275.1 | automatic | 62.9 | 41.2 | 242 (241 to 244) | 4.68 (4.67 to 4.70) |
| 1.1.0 | compact-360m-fast | 234.9 | automatic | 40.8 | 16.9 | 240 (239 to 244) | 3.92 (3.89 to 4.01) |

### A model with 1.7 billion parameters

`bench/shape.py` makes a file with the shape of SmolLM2-1.7B out of weights that mean nothing (861 MB). It shows how memory and
time grow, not whether the model would work.

| file | limit | threads | peak, MB | afterwards, MB | prompt of 1,024 tokens, ms | next token after 32, ms | after 1,024, ms |
| --- | --- | --- | --- | --- | --- | --- | --- |
| shape-1.7b (v1.1.0) | smallest | 4 | 24.1 | 13.2 | 3296 (3290 to 3337) | 381.99 (380.15 to 387.76) | 407.16 (405.98 to 411.31) |
| shape-1.7b (v1.1.0) | 500 MB | 4 | 491.3 | 473.3 | 1392 (1391 to 1406) | 201.49 (200.33 to 202.33) | 222.03 (220.73 to 223.83) |

## Exactness

What was checked for this version, beyond the tests of the repository:

* Exact files against version 0.9.7, which computes bit for bit like ONNX Runtime: 3,840 comparisons with the 135M and 360M files, both
  storages, all three sets of kernels and 1 to 10 threads. Prompts of 1 to 1,100 tokens with one scale for the whole prompt and with one
  per token, single tokens, the conversations, the best tokens and all 49,152 scores. No bit was different.
* Ten or eleven combinations of kernels, threads, limits and storages for each of the 135M files and the exact 360M file: the same
  bits every time. The bits of the exact files are also those of version 0.9.9.
* All tests of the repository, also with the compiler's checks for wrong memory accesses, undefined behaviour and races between
  threads.
* All tests of the repository with a build that uses only the portable code paths, on macOS, and all of them on Linux with Clang
  and with GCC. Those of the program and the server ran on Linux with the checks of the compiler, too.

* **An error that came and went.** While the version for Windows was made, a test failed there now and then, and passed when it was repeated. The engine took each page of memory at its first use, in the middle of a calculation, through a handler for such faults. On
  processors of Intel on which Windows had switched on the matrix unit (AMX) a result then sometimes had other bits. Now the engine asks for its memory before it uses it. On the same two machines, in turn, 32 of 45 runs of the test were wrong before, and none of
  90 after the change. On processors of AMD none of 97 was wrong before, either. No version with this error was ever published.

`bench/bits.py` prints a digest of the results of a file for a prompt of 600 tokens and 40 more. It is the same for both storages,
for every option and on every computer:

| files | digest |
| --- | --- |
| 135M, exact | `3d0c4c95aa44df8885eb3723d47f61121bf27b9a7c12bb90bb9e8ed564596edc` |
| 135M, compact | `690f8442c750465fc0cb80d0d46bbe9240cfc612cf7fce23cfe0ef3512c4dd90` |
| 360M, exact | `92b1c0122397379e32a2972dd6058188f7dc917eedca26e13f061314a52df416` |
| 360M, compact | `8165599970fefdee1fdb79c52745a8c5906b18135cab37eb9018c1fddb881c25` |

## What is missing

* Other computers. The numbers for Windows and Linux are those of virtual machines that share their processor with others.
* The traffic of the memory and the energy of the disk. macOS gives no counters for them to normal programs.
* The compact 360M file from the original weights, and a real 1.7B model.
