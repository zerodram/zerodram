---
license: apache-2.0
base_model: openai/gpt-oss-20b
base_model_relation: quantized
pipeline_tag: text-generation
library_name: zerodram
language: [en, it, de, fr, es]
tags: [zerodram, low-memory, moe, ssd-offload, reasoning, chat]
---

# gpt-oss 20B for ZeroDRAM

The open model of OpenAI with **21 billion weights in 8 GB of memory**, on a normal computer without a graphics card. One file of 11.5 GB instead of 13.8, for [ZeroDRAM](https://github.com/zerodram/zerodram). A second one of 8.5 GB is quicker, but only good for talk.

> **Do not use `gpt-oss-20b-fast.zdram` for code.** We ran a test with code only after the upload (December 29, 2026): 16 small tasks in Python, and every program was run and checked. The first file got **16 right**, the fast one **4**, and 5 with short thoughts.
> The texts that it was made with had little code in them, so the experts that know about code became too coarse. We will replace it. Until then the app does not offer it.

It is strong in reasoning, mathematics and code. There are two files:

| file | size | words like the original's first choice | tokens per second, limit 8 GB |
| --- | --- | --- | --- |
| `gpt-oss-20b.zdram` | 11.5 GB | 97.2%: its experts are kept bit by bit | 17 to 36, median 31 (version 3.3) |
| `gpt-oss-20b-fast.zdram`, not for code | 8.5 GB | 92.8% in talk, 90% in code: 425 of the 768 experts and the attention have fewer bits | 56 to 74, median 64 (version 3.8.1) |

The fast one fits completely into the memory of a computer with 16 GB, so nothing has to be read from the SSD while it answers. **It needs ZeroDRAM 3.8.1 or newer.**

A token needs only 4 of the 32 experts in each of the 24 layers. If they do not fit into the memory, ZeroDRAM reads them from the SSD when they are needed, foresees the next ones, and keeps those in memory that are used most.

## Use it

**With the app for the Mac:** [download it](https://github.com/zerodram/zerodram/releases/latest/download/ZeroDRAM-mac.zip), open it, choose *gpt-oss 20B*. It downloads this file by itself.

**In a terminal, on a Mac or Linux:**

```bash
git clone https://github.com/zerodram/zerodram && cd ZeroDRAM && ./build.sh
python/zerodram/zerodram get gpt-oss-20b
python/zerodram/zerodram chat gpt-oss-20b --memory 8000
```

`serve gpt-oss-20b --open` instead of `chat` opens a chat page in the browser, with an OpenAI-style interface for other programs. `--memory` is the limit for the whole program in MB. It changes the speed and never the answer.

It answers at once unless you ask for thoughts, with `--think`, or with the button in the chat page.

## Memory and speed

On a MacBook Air (M4, 16 GB, no fan), a server that stays open answers eight questions, with 8 seconds between them. The first file, version 3.3:

| limit | tokens per second | first token after |
| --- | --- | --- |
| 8 GB | 17 to 36, median 31 | 0.8 s |
| 6 GB | 8 to 23, median 13 | 1.5 s |
| 4 GB | about 6 | 1.8 s |

An expert has 13 MB, so this model is quick with 8 GB and slow with less. With little memory [Qwen3 30B](https://huggingface.co/dgjy/Qwen3-30B-A3B-Instruct-2507-ZeroDRAM) and [Qwen4 35B](https://huggingface.co/dgjy/Qwen4-35B-A3B-ZeroDRAM) are quicker. The limit changes the speed and never the answer. The file has to lie on a fast SSD inside of the computer.

## How close to the original

*Divergence*: how far the predicted probabilities are from those of the original (0: equal). 16 conversations that the file was not made with:

| | divergence | same most likely token | loss of the original | loss of this file |
| --- | --- | --- | --- | --- |
| the answers | 0.007 | 97.2% | 1.306 | 1.306 |
| what stands before them: marks, system message, question | 0.055 | 88.3% | 5.180 | 5.219 |

The difference comes from the inputs of every matrix, which ZeroDRAM rounds to 8 bits, and from the weights outside of the experts, which have 6 to 9 bits. This file was not tested with an exam.

**The fast file**, with 23 other conversations and 700 questions of MMLU, answered at once with one letter:

| | divergence | same most likely token | exam |
| --- | --- | --- | --- |
| original | 0 | 100% | 70.3% |
| **`gpt-oss-20b-fast.zdram`** | **0.052** (median 0.005) | **92.8%** | **67.7%** |

The 23 conversations were not used for the rounding of the weights, but they helped to decide which experts stay exact. Neither they nor the exam show what is wrong with this file. Answers of the first file, given at once without thoughts, and how far the fast one is from it:

| | tokens | divergence | same most likely token |
| --- | --- | --- | --- |
| talk | 690 | 0.025 | 94.5% |
| the same in Italian | 690 | 0.036 | 94.3% |
| mathematics | 690 | 0.076 | 94.9% |
| **code** | 2,630 | **0.26** | **90.2%** |

So take the first file, above all for code and mathematics. All measurements: [docs/results.md](https://github.com/zerodram/zerodram/blob/main/docs/results.md#gpt-oss-20b).

## What this is

This is **not the original file**. The experts of [openai/gpt-oss-20b](https://huggingface.co/openai/gpt-oss-20b) are kept bit by bit in the first file and partly rounded in the fast one, all other weights were rounded by the [converter of ZeroDRAM](https://github.com/zerodram/zerodram/tree/main/large), so answers can differ from those of the original. The file works only with ZeroDRAM (version 3.3 or newer), not with llama.cpp, Transformers or other programs. It is not made or checked by OpenAI.

Licence: Apache-2.0, like the original, see `LICENSE`. The original comes with a `USAGE_POLICY`, which is here too. Changes: all weights outside of the experts are rounded, in the fast file 425 of the experts too, and the files have another form.

SHA-256 of the files:

```
279fb295a8c236d4e4f545186336125f49af3c12d46bcf0fbc1ba3cb4010b02b  gpt-oss-20b.zdram
3bea2a895de061b938abe273efd37f5056d42864300781fe1e3b669adae5ac76  gpt-oss-20b-fast.zdram
```
