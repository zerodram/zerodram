---
license: apache-2.0
base_model: ukisai/Swift-Qwen4-35B-A3B
base_model_relation: quantized
pipeline_tag: text-generation
library_name: zerodram
language: [en, zh, it, fr, de, es]
tags: [zerodram, low-memory, moe, ssd-offload, reasoning, chat]
---

# Swift Qwen4 35B A3B for ZeroDRAM: an add-on of 51 MB

[Swift Qwen4-35B-A3B](https://huggingface.co/ukisai/Swift-Qwen4-35B-A3B) is a fine-tuned version of [Qwen4-35B-A3B](https://huggingface.co/Qwen/Qwen4-35B-A3B) by UkisAI that is made to need fewer words for its thoughts. The two differ only in the matrices of the attention. So this is not another file of 17.8 GB, but **an add-on of 51 MB** for [our file of Qwen4 35B](https://huggingface.co/zerodram/Qwen4-35B-A3B-ZeroDRAM), for [ZeroDRAM](https://github.com/zerodram/zerodram).

## Use it

It needs **ZeroDRAM 3.8.1 or newer**, and `qwen4-35b.zdram` in the same folder:

```bash
zerodram get swift-qwen4-35b
zerodram chat swift-qwen4-35b --memory 8000 --think
```

Programs for macOS, Windows and Linux: [ZeroDRAM](https://github.com/zerodram/zerodram#start). There you can also choose the model on a page, without a terminal.

Memory is as for Qwen4 35B, since all the rest is shared.

## How close to the original

The difference between the fine-tuned model and Qwen4 is kept as the 32 directions that matter most in every matrix, not completely. *Divergence*: how far the predicted probabilities are from those of the fine-tuned model as it was published (0: equal), with all other weights in their original precision. **So far this is a small test: two answers of Qwen4, 376 tokens.** A larger one is being made, and its numbers will replace these:

| | divergence | same most likely token |
| --- | --- | --- |
| Qwen4 without the add-on | 0.0247 | 96.3% |
| **this add-on (51 MB)** | **0.0132** | **97.1%** |
| the larger one, folder `rank-64` (102 MB) | 0.0120 | 97.6% |

In this test the add-on brings back about half of the difference. A part of the rest is not a loss: the published weights are rounded to 16 bits, and that alone changes the last digits of every weight.

On top of this comes the rounding of our file of Qwen4, which is larger than the whole difference, see [its page](https://huggingface.co/zerodram/Qwen4-35B-A3B-ZeroDRAM#how-close-to-the-original). **We have not repeated the benchmarks** that the authors of Swift report for their model, so do not expect the same numbers here.

## What this is

These are **not the original weights**. They were calculated from the weights of [ukisai/Swift-Qwen4-35B-A3B](https://huggingface.co/ukisai/Swift-Qwen4-35B-A3B) and [Qwen/Qwen4-35B-A3B](https://huggingface.co/Qwen/Qwen4-35B-A3B) with the [tools of ZeroDRAM](https://github.com/zerodram/zerodram/tree/main/large). The file works only with ZeroDRAM. It is not made or checked by UkisAI, Alibaba or the Qwen team.

Licence: Apache-2.0, like both models. Changes: only the difference between them is here, reduced to 32 (or 64) directions for every matrix and rounded to 16 bits.

SHA-256 of the files:

```
c49166b71df54c9eb5f22f704a6e575c89673e4c9e90f274c36b3b1a8e8c9399  swift-qwen4-35b.zdram
6fa9f13ae51211f46f215dce6979b94b7f9231d82a8c9e5f6715c420213ae6f6  rank-64/swift-qwen4-35b.zdram
```
