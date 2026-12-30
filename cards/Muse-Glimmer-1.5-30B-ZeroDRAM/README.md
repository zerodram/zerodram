---
license: apache-2.0
base_model: meta-models/Muse-Glimmer-1.5-30B
base_model_relation: quantized
pipeline_tag: text-generation
library_name: zerodram
tags: [zerodram, low-memory, reasoning, chat]
---

# Muse Glimmer 1.5 30B for ZeroDRAM

The open model that Meta has published in December 2026, with **28 billion weights in a file of 8.7 GB instead of 59.6**, for a normal computer without a graphics card.

**Every word needs all of its weights.** So this model is slower than those with experts, and it should lie in memory as a whole: take it on a computer with 16 GB. With 8 GB [Qwen3 30B](https://huggingface.co/zerodram/Qwen3-30B-A3B-Instruct-2507-ZeroDRAM) and [MiniCPM5 15B](https://huggingface.co/zerodram/MiniCPM5-15B-A2.5B-ZeroDRAM) are far quicker.

**It needs [ZeroDRAM](https://github.com/zerodram/zerodram) 4.1 or newer**, which downloads both files by itself:

| file | size | |
| --- | --- | --- |
| `muse-glimmer-30b.zdram` | 8.7 GB | the model, with 2.6 bits per weight |
| `muse-glimmer-30b.scout` | 1.5 GB | guesses the next words, so that several of them are checked in one pass. It is made from the network that Meta has published for that |

The small file makes it quicker and never changes an answer. This model reads text only: the part of the original that sees pictures is not in the file.

## Use it

**Mac:** [download the app](https://github.com/zerodram/zerodram/releases/latest/download/ZeroDRAM-mac.zip), open it and choose *Muse Glimmer 1.5 30B*. **Windows 10 and 11:** [download the program](https://github.com/zerodram/zerodram/releases/latest/download/ZeroDRAM-windows.zip), unzip it and open `ZeroDRAM.exe`. **Linux:** the program for [x86-64](https://github.com/zerodram/zerodram/releases/latest/download/ZeroDRAM-linux-x86_64.tar.gz) or [arm64](https://github.com/zerodram/zerodram/releases/latest/download/ZeroDRAM-linux-aarch64.tar.gz). On all of them a page opens where you choose the model, and it is downloaded for you.

**In a terminal**, with one of these programs or [built from the source](https://github.com/zerodram/zerodram#start):

```bash
zerodram get muse-glimmer-30b
zerodram chat muse-glimmer-30b
```

`serve muse-glimmer-30b` instead of `chat` gives other programs an interface like that of OpenAI.

## Memory and speed

On a MacBook Air (M4, 16 GB, no fan), ZeroDRAM 4.1, the median of six answers: {{}} tokens per second, the first one after {{}} seconds, and the program takes {{}} GB. With a limit below the size of the file every token waits for the SSD: with 8 GB {{}} tokens per second.

## How close to the original

*Divergence*: how far the predicted probabilities are from those of the original (0: equal). Texts that the file was not made with:

| | divergence |
| --- | --- |
| code | 0.040 |
| work with tools | 0.053 |
| answers of the model itself | 0.22 |
| Italian | 0.32 |
| facts about the world | 0.42 |
| pages of the web | 0.43 |
| **all** | **0.21** |

The most likely word is the same 84 times out of 100. So the file stays close to the original in programs and in work with tools, and is further away in general knowledge.

**Programs that work.** The model writes small programs, which are run and checked. At once, without thoughts, with temperature 0.6: {{28 of 30 in Python, 5 of 5 in JavaScript, 5 of 5 in SQL}}. {{40 calculations}}

## What this is

These are **not the original weights**. The weights of [meta-models/Muse-Glimmer-1.5-30B](https://huggingface.co/meta-models/Muse-Glimmer-1.5-30B) were rounded and fitted anew by the [compressor of ZeroDRAM](https://github.com/zerodram/zerodram/tree/main/large), so answers can differ from those of the original. The file works only with ZeroDRAM, not with llama.cpp, Transformers or other programs. It can look back on 131,072 tokens, the original on a million. It is not made or checked by Meta.

The small file that guesses comes from [meta-models/Muse-Glimmer-1.5-30B-assistant](https://huggingface.co/meta-models/Muse-Glimmer-1.5-30B-assistant). Most texts for the fitting are answers of the original model that others have published: [DaoCloud/Muse-Glimmer-OPB-100K](https://huggingface.co/datasets/DaoCloud/Muse-Glimmer-OPB-100K) and [Satgoy152/Muse-Glimmer-SWE-Gym-2k](https://huggingface.co/datasets/Satgoy152/Muse-Glimmer-SWE-Gym-2k). All of them are under Apache-2.0.

Licence: Apache-2.0, like the original, see `LICENSE`. The original comes with a `USAGE_POLICY.md`, which is here too. Changes: all weights are rounded and fitted anew, the part for pictures is left out, and the files have another form.

SHA-256 of the files:

```
0c1b19b69ddab222aff3b7a71c48a7c8e68c2de0be4ff47f21be28fce1af09a6  muse-glimmer-30b.zdram
a6ef699129a52167fd66667892dfe99aa023cd9bbc83a6c1a92b8925a1d33cd0  muse-glimmer-30b.scout
```
