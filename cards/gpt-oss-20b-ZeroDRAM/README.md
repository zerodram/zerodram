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

The open model of OpenAI with **21 billion weights in 8 GB of memory**, on a normal computer without a graphics card. One file of 11.5 GB instead of 13.8, for [ZeroDRAM](https://github.com/zerodram/zerodram). A second one of 10.5 GB is quicker.

> **`gpt-oss-20b-fast.zdram` is a new file since December 29, 2026.** The first one, with 8,456,175,616 bytes, wrote wrong programs: of 16 small tasks it had 4 right. If you have it, please load the new one, with 10,544,218,112 bytes.
> [What went wrong, and what is different now](https://github.com/zerodram/zerodram/blob/main/docs/large.md#a-lighter-file-and-why-its-first-version-could-not-program).

It is strong in reasoning, mathematics and code. There are two files:

| file | size | experts | programs that work | tokens per second |
| --- | --- | --- | --- | --- |
| `gpt-oss-20b.zdram` | 11.5 GB | all 768 kept bit by bit | 120 of 120 | 48 |
| `gpt-oss-20b-fast.zdram` | 10.5 GB | 681 kept bit by bit, 87 that are rarely asked with 1.6 bits per weight | 118 of 120 | 54 |

Speed on a MacBook Air (M4, 16 GB, no fan) with ZeroDRAM 4.0, the median of all answers, the memory chosen by the program. On the same computer llama.cpp writes 34 tokens per second and takes 12.1 GB instead of 9.5 ([how it was measured](https://github.com/zerodram/zerodram/blob/main/docs/results.md#compared-with-other-programs)). **The fast file needs ZeroDRAM 3.8.1 or newer.** Nearly all of it fits into the memory of a computer with 16 GB, so little has to be read from the SSD while it answers.

You have `gpt-oss-20b-MXFP4.gguf` already? ZeroDRAM [opens it as it is](https://github.com/zerodram/zerodram/blob/main/docs/gguf.md).

A token needs only 4 of the 32 experts in each of the 24 layers. If they do not fit into the memory, ZeroDRAM reads them from the SSD when they are needed, foresees the next ones, and keeps those in memory that are used most.

## Use it

**Mac:** [download the app](https://github.com/zerodram/zerodram/releases/latest/download/ZeroDRAM-mac.zip), open it and choose *gpt-oss 20B* or *gpt-oss 20B fast*. **Windows 10 and 11:** [download the program](https://github.com/zerodram/zerodram/releases/latest/download/ZeroDRAM-windows.zip), unzip it and open `zerodram.exe`. **Linux:** the program for [x86-64](https://github.com/zerodram/zerodram/releases/latest/download/ZeroDRAM-linux-x86_64.tar.gz) or [arm64](https://github.com/zerodram/zerodram/releases/latest/download/ZeroDRAM-linux-aarch64.tar.gz). On all of them a page opens where you choose the model, and it is downloaded for you.

**In a terminal**, with one of these programs or [built from the source](https://github.com/zerodram/zerodram#start):

```bash
zerodram get gpt-oss-20b
zerodram chat gpt-oss-20b --memory 8000
```

`serve gpt-oss-20b` instead of `chat` gives other programs an interface like that of OpenAI. `--memory` is the limit for the whole program in MB. It changes the speed and never the answer.

It answers at once unless you ask for thoughts, with `--think`, or with the button in the chat page.

## Memory and speed

On a MacBook Air (M4, 16 GB, no fan), ZeroDRAM 4.0, tokens per second, the median of six to eight answers:

| limit | the fast file | the exact file | first token after |
| --- | --- | --- | --- |
| none, the program takes 9.5 to 9.9 GB while nobody else needs them | 54 | 48 | 0.3 s |
| 8 GB | 45 | 35 | 0.6 to 0.8 s |
| 6 GB | 20 | 14 | 1.2 to 1.5 s |
| 4 GB | 7 | 6 | 1.8 s |

An expert has 13 MB, so this model is quick with 8 GB and slow with less. With little memory [Qwen3 30B](https://huggingface.co/zerodram/Qwen3-30B-A3B-Instruct-2507-ZeroDRAM) and [Qwen4 35B](https://huggingface.co/zerodram/Qwen4-35B-A3B-ZeroDRAM) are quicker. The limit changes the speed and never the answer. The file has to lie on a fast SSD inside of the computer.

## How close to the original

*Divergence*: how far the predicted probabilities are from those of the original (0: equal). 16 conversations that the file was not made with:

| | divergence | same most likely token | loss of the original | loss of this file |
| --- | --- | --- | --- | --- |
| the answers | 0.007 | 97.2% | 1.306 | 1.306 |
| what stands before them: marks, system message, question | 0.055 | 88.3% | 5.180 | 5.219 |

The difference comes from the inputs of every matrix, which ZeroDRAM rounds to 8 bits, and from the weights outside of the experts, which have 6 to 9 bits. This file was not tested with an exam.

**The fast file** was compared with the first one. Both wrote programs that were run and checked (30 tasks in Python, 5 in JavaScript, 5 in SQL, three times each), and did 40 calculations. They answered at once, without thoughts, with temperature 0.6:

| | Python | JavaScript | SQL | calculations |
| --- | --- | --- | --- | --- |
| `gpt-oss-20b.zdram` | 90 of 90 | 15 of 15 | 15 of 15 | 36 of 40 |
| **`gpt-oss-20b-fast.zdram`** | **88 of 90** | **15 of 15** | **15 of 15** | **38 of 40** |

Two calculations more or less are chance. How far the fast file is from the first one, in answers of the first one that were not used to choose the experts:

| | tokens | divergence | same most likely token |
| --- | --- | --- | --- |
| code | 776 | 0.008 | 98.2% |
| mathematics | 578 | 0.007 | 97.8% |
| data | 229 | 0.007 | 96.5% |
| Italian | 659 | 0.012 | 96.7% |
| other languages | 400 | 0.012 | 94.5% |
| talk | 604 | 0.020 | 94.2% |
| science | 604 | 0.021 | 93.9% |
| **all** | 3,850 | **0.013** | **96.1%** |

These are small tests. If an answer has to be as good as this model can make it, take the first file. All measurements: [docs/results.md](https://github.com/zerodram/zerodram/blob/main/docs/results.md#a-lighter-file).

## What this is

This is **not the original file**. The experts of [openai/gpt-oss-20b](https://huggingface.co/openai/gpt-oss-20b) are kept bit by bit in the first file and partly rounded in the fast one, all other weights were rounded by the [converter of ZeroDRAM](https://github.com/zerodram/zerodram/tree/main/large), so answers can differ from those of the original. The file works only with ZeroDRAM (version 3.3 or newer), not with llama.cpp, Transformers or other programs. It is not made or checked by OpenAI.

Licence: Apache-2.0, like the original, see `LICENSE`. The original comes with a `USAGE_POLICY`, which is here too. Changes: all weights outside of the experts are rounded, in the fast file 87 of the experts too, and the files have another form.

SHA-256 of the files:

```
279fb295a8c236d4e4f545186336125f49af3c12d46bcf0fbc1ba3cb4010b02b  gpt-oss-20b.zdram
41b6b30096abacf5d74b13581b3a752f45fe2371422bf9339142a8ba28408275  gpt-oss-20b-fast.zdram
```
