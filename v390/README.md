# v390: a lighter gpt-oss-20b, and thin add-ons for Qwen4

Everything ran on the free machine of Colab (Tesla T4 with 15 GB, 12.7 GB of memory, 2 processor cores), and for some steps on a MacBook Air. Folders: `/content/m` the original, `/content/w` the work.

| script | what it does |
| --- | --- |
| `oss.py` | gpt-oss-20b in PyTorch, layer by layer, exact |
| `gen.py`, `questions.txt`, `more.py` | conversations that the model writes itself, many at a time |
| `grad.py` | how the chances of the next word change with the results and the inputs of every expert (gradients of the answers) |
| `light.py`, `gpu.cu` | rounds experts, with errors weighed by that, blocks with 1 to 9 bits |
| `run.py`, `show.py`, `sums.py`, `ways.py` | which expert gets how many bits, and which one stays as it is |
| `fix.py`, `mend.py`, `patch.py` | a factor for the results of every lighter expert, and a new mean |
| `dense.py` | the matrices of the attention |
| `make.py` | the file for the engine |
| `check.py`, `exam.py` | divergence in texts of the test, 700 questions of MMLU |
| `again.py`, `wide.py` | a second pass, more texts |
| `swift/` | the difference between Swift Qwen4 and Qwen4 as products of thin matrices (`far.py`, `both.py`), and the file (`thin.py` in `large/`) |
| `qwen/table.py` | the table of Qwen4 for the last two and three tokens, with 1.5 to 3 bits |

## What came out (December 28)

**The file**: 8,456,175,616 bytes, 343 of 768 experts as published, 425 with 2.04 bits on average, attention with 4.9. Divergence .0524 on 10,005 tokens of 23 conversations (half of them below .005), same best token .928, 700 questions of
MMLU 67.7% instead of 70.3%. A pass with all experts in memory, full power, 1/2/3/4 tokens: 15.7, 21.3, 28.7, 33.6 ms. The exact file: 18.1 to 19.1, 24.1 to 26.6, 32.9, 35.3 to 38.6.

**A second pass** over the experts, each time with the errors that the others have left: .015 to .017 bits at the same harm. Not worth its hours.

**Texts that were seen, and others**: the experts of layer 12 do a harm of 26 in the texts that they were rounded with, and of 197 in others. With seven times as many texts (600,294 tokens) and the inputs of all of them it is 13% less by token and
22% less by conversation, at the same size. So the number of texts is what the next file should have more of.

**Which experts are chosen** explains only a small part of what is lost: with the choice of the original most of it stays.

**Shrinking**: rounded experts give results that are too short, by 12% in the last layer. A factor for each of them brings .0551 to .0524. New inputs for the routers on top make it worse (.0532).

**Swift Qwen4** differs from Qwen4 in seven matrices of the attention in every layer. 32 directions for the inputs and 32 for the results leave .0132 of a divergence that is .0247 without the add-on, with rank 64 it is .0120.
These numbers come from two answers only (376 tokens). The first version of the card said twelve texts, which was wrong: the script had cut the others off. `both.py` does it with 12 texts to learn from and 12 others to test.

**The table of Qwen4** (160 million rows with 128 numbers). Share of the energy that is lost: 1.5 bits (the file of today, 3.84 GB) .146, 2 bits (5.12 GB) .074, 2.5 bits (6.40 GB) .037, 3 bits (7.68 GB) .020. The numbers are Gaussian and the
rows nearly equally long, so nothing better than that is to be expected from another code. What it does to the answers is not measured yet: the machine was taken away in layer 4 of 40.

**A free machine** lasted four and a half hours. Whatever must stay goes elsewhere before that.
