---
license: apache-2.0
base_model: openbmb/MiniCPM5-15B-A2.5B
base_model_relation: quantized
pipeline_tag: text-generation
library_name: zerodram
language: [en, zh]
tags: [zerodram, low-memory, moe, ssd-offload, reasoning, chat]
---

# MiniCPM5 15B for ZeroDRAM

A chat model with **15 billion weights in a file of 7.2 GB instead of 30**, for a normal computer without a graphics card, also one with 8 GB of memory. A token needs only 2.5 billion of the weights. It thinks first or answers at once.

**It needs [ZeroDRAM](https://github.com/zerodram/zerodram) 4.1 or newer**, which downloads the three files by itself:

| file | size | |
| --- | --- | --- |
| `minicpm5-15b.zdram` | 7.2 GB | the model, with 3.8 bits per weight |
| `minicpm5-15b.scout` | 254 MB | guesses the next words, so that several of them are checked in one pass. It is made from the DSpark network of OpenBMB |
| `minicpm5-15b.sieve` | 52 MB | finds the few likely ones among the 130,560 words, so that only those are calculated exactly |

The two small files make it quicker and never change an answer.

## Use it

**Mac:** [download the app](https://github.com/zerodram/zerodram/releases/latest/download/ZeroDRAM-mac.zip), open it and choose *MiniCPM5 15B*. **Windows 10 and 11:** [download the program](https://github.com/zerodram/zerodram/releases/latest/download/ZeroDRAM-windows.zip), unzip it and open `ZeroDRAM.exe`. **Linux:** the program for [x86-64](https://github.com/zerodram/zerodram/releases/latest/download/ZeroDRAM-linux-x86_64.tar.gz) or [arm64](https://github.com/zerodram/zerodram/releases/latest/download/ZeroDRAM-linux-aarch64.tar.gz). On all of them a page opens where you choose the model, and it is downloaded for you.

**In a terminal**, with one of these programs or [built from the source](https://github.com/zerodram/zerodram#start):

```bash
zerodram get minicpm5-15b
zerodram chat minicpm5-15b --memory 4000
```

`serve minicpm5-15b` instead of `chat` gives other programs an interface like that of OpenAI. `--memory` is the limit for the whole program in MB. It changes the speed and never the answer.

## Memory and speed

On a MacBook Air (M4, 16 GB, no fan), ZeroDRAM 4.1, tokens per second, the median of eight answers of up to 150 tokens:

| limit | tokens per second | first token after |
| --- | --- | --- |
| none, the program takes 7.4 GB | 66 | 0.2 s |
| 4 GB | 24 | 1.1 s |
| 2 GB | 8.0 | 1.5 s |
| 1 GB | 3.5 | 1.6 s |

## How close to the original

*Divergence*: how far the predicted probabilities are from those of the original (0: equal). Texts that the file was not made with, and only words that the model writes itself:

| | divergence |
| --- | --- |
| mathematics | 0.007 |
| code | 0.010 |
| work with tools | 0.035 |
| talk | 0.057 |
| Italian | 0.068 |
| pages of the web | 0.085 |
| **all** | **0.041** |

The most likely word is the same 94 times out of 100.

**Programs that work.** The model writes small programs, which are run and checked. At once, without thoughts, with temperature 0.6, three rounds of 40 tasks: 88 of 90 in Python, 13 of 15 in JavaScript, 15 of 15 in SQL, so 116 of 120. In the first round 38 of 40, and the same tasks with a GGUF file of 4 bits and more (Q4_K_M, 9.1 GB) in llama.cpp: 39 of 40. Of 40 calculations it got all right.

It is best in English and Chinese, the languages it was made for. In Italian it makes more mistakes than Qwen4 35B.

## What this is

These are **not the original weights**. The weights of [openbmb/MiniCPM5-15B-A2.5B](https://huggingface.co/openbmb/MiniCPM5-15B-A2.5B) were rounded and fitted anew by the [compressor of ZeroDRAM](https://github.com/zerodram/zerodram/tree/main/large), so answers can differ from those of the original. The file works only with ZeroDRAM, not with llama.cpp, Transformers or other programs. It can look back on 131,072 tokens, the original on 524,288. It is not made or checked by OpenBMB.

The small file that guesses comes from [openbmb/MiniCPM5-15B-A2.5B-DSpark](https://huggingface.co/openbmb/MiniCPM5-15B-A2.5B-DSpark). A part of the texts for the fitting comes from the UltraData sets of OpenBMB. Both are under Apache-2.0.

Licence: Apache-2.0, like the original, see `LICENSE`. Changes: all weights are rounded and fitted anew, and the files have another form.

SHA-256 of the files:

```
ed37e44eae90a24aa9ebdb9b92f59bd841e84bf068bb1d65bad30a77ef5cd620  minicpm5-15b.zdram
af2b2a44e525b08d1823c78e65072f7739d8629e75450b544cbb3ed035ddb964  minicpm5-15b.scout
3a5e2a06f93a8c73e8929272b01f37084e243892dcad64ac45d9f94b059f937a  minicpm5-15b.sieve
```
