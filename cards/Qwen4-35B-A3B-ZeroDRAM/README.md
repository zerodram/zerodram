---
license: apache-2.0
base_model: Qwen/Qwen4-35B-A3B
base_model_relation: quantized
pipeline_tag: text-generation
library_name: zerodram
language: [en, zh, it, fr, de, es]
tags: [zerodram, low-memory, moe, ssd-offload, reasoning, chat]
---

# Qwen4 35B A3B for ZeroDRAM

A model with **35 billion weights on a normal computer, in 4 GB of memory, or in 2**, without a graphics card, on macOS, Windows and Linux. One file of 17.8 GB instead of 114, for [ZeroDRAM](https://github.com/zerodram/zerodram).

A token needs only 8 of the 256 experts in each of the 40 layers, and a few rows of a table for the last two or three words. The rest stays on the SSD until it is needed. Three of four layers have a memory of fixed size instead of an attention, so long texts hardly make it slower.

## Use it

**Mac:** [download the app](https://github.com/zerodram/zerodram/releases/latest/download/ZeroDRAM-mac.zip), open it and choose *Qwen4 35B*. **Windows 10 and 11:** [download the program](https://github.com/zerodram/zerodram/releases/latest/download/ZeroDRAM-windows.zip), unzip it and open `ZeroDRAM.exe`. **Linux:** the program for [x86-64](https://github.com/zerodram/zerodram/releases/latest/download/ZeroDRAM-linux-x86_64.tar.gz) or [arm64](https://github.com/zerodram/zerodram/releases/latest/download/ZeroDRAM-linux-aarch64.tar.gz). On all of them a page opens where you choose the model, and it is downloaded for you.

**In a terminal**, with one of these programs or [built from the source](https://github.com/zerodram/zerodram#start):

```bash
zerodram get qwen4-35b
zerodram chat qwen4-35b --memory 8000
```

`serve qwen4-35b` instead of `chat` gives other programs an interface like that of OpenAI. `--memory` is the limit for the whole program in MB. It changes the speed and never the answer.

It answers at once unless you ask for thoughts, with `--think`, or with the button in the chat page. Three small files from the [releases of ZeroDRAM](https://github.com/zerodram/zerodram/releases) go beside this one, and the program fetches them by itself: `qwen4-35b.eyes` (287 MB) lets the model see pictures, `qwen4-35b.scout` (240 MB) guesses the next words, and `qwen4-35b.sieve` (98 MB) finds the likely words without the whole table of words. The last two only make it quicker.

## Memory and speed

On a MacBook Air (M4, 16 GB, no fan), ZeroDRAM 4.0, the median of six to eight answers:

| limit | tokens per second | first token after |
| --- | --- | --- |
| none, the program takes 10.9 GB while nobody else needs them | 56 | 0.4 s |
| 8 GB | 42 | 0.9 s |
| 6 GB | 32 | 1.3 s |
| 4 GB | 17 | 1.6 to 2.1 s |
| 3 GB | 12 | 1.7 s |
| 2 GB | 5.5 | 1.7 s |
| 1 GB | 1.5 | 2.3 s |

On the same computer llama.cpp writes 22 tokens per second and takes 12.7 GB, with the GGUF file `UD-IQ2_XXS` ([how it was measured](https://github.com/zerodram/zerodram/blob/main/docs/results.md#compared-with-other-programs)). Long answers are slower on this computer, because ZeroDRAM keeps the chip below 60 °C.

`--prefer 1` takes experts that are in memory already if they fit nearly as well. It is the only one of these options that changes the answers a bit, and it is off unless you ask for it.

The memory limit changes the speed and never the answer. The file has to lie on a fast SSD inside of the computer.

## How close to the original

*Divergence*: how far the predicted probabilities are from those of the original (0: equal), on texts the file was not made with. *Exam*: right answers to 489 questions of MMLU, without thoughts.

| | size | divergence | loss | exam |
| --- | --- | --- | --- | --- |
| original | 114 GB | 0 | 2.063 | 77.7% |
| **this file** | **17.8 GB** | **0.213** | **2.083** | **76.9%** |

The divergence is larger than that of our other models, mostly in encyclopedic texts and in languages other than English (0.33 to 0.40), while the loss and the exam stay close to the original. If you want the closest copy, take [Qwen3 30B](https://huggingface.co/zerodram/Qwen3-30B-A3B-Instruct-2507-ZeroDRAM) (0.054).

*Programs and calculations*: Qwen4 wrote 120 small programs in Python, JavaScript and SQL, at once and without thoughts, and we ran them. With this file 112 are right, and 38 of 40 calculations. The larger GGUF file `UD-IQ2_XXS` (23.9 GB) in llama.cpp answers a little better: 118 and 40. All measurements: [docs/results.md](https://github.com/zerodram/zerodram/blob/main/docs/results.md#qwen4-35b).

## What this is

These are **not the original weights**. The weights of [Qwen/Qwen4-35B-A3B](https://huggingface.co/Qwen/Qwen4-35B-A3B) were rounded and fitted anew by the [compressor of ZeroDRAM](https://github.com/zerodram/zerodram/tree/main/large), so answers differ from those of the original. The file works only with ZeroDRAM (version 3.0 or newer), not with llama.cpp, Transformers or other programs. It is not made or checked by Alibaba or the Qwen team.

Licence: Apache-2.0, like the original, see `LICENSE`. Changes: weights rounded and fitted anew; the parts for pictures and for guessing several tokens are not in this file, but in small ones of their own.

SHA-256 of the file:

```
e8234bdca288b2ac2db40c14cab9610dcaf598c1df24474017a9c82a4b3bf266  qwen4-35b.zdram
```
