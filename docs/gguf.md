# GGUF files

Most open models can be downloaded as GGUF files, the format of llama.cpp that Ollama, LM Studio and others use as well. ZeroDRAM opens some of them **as they are**:

```bash
zerodram chat gpt-oss-20b-MXFP4.gguf
zerodram run gpt-oss-20b-MXFP4.gguf --memory 6000 "Why is the sky blue?"
zerodram serve gpt-oss-20b-MXFP4.gguf --open
```

Nothing is converted, copied or written beside the file, and it is ready in less than a second. In the app and on the chat page: *Models* → *Open a GGUF file*, or drop the file on
the window of the app. The file stays where it is. The folder for models gets a link to it, and when you remove the model there, only the link goes.

## Which files

* **Kinds of models:** gpt-oss, Qwen3 with experts (30B-A3B, Coder), and Qwen3 without. In the terms of the format: `general.architecture` is `gpt-oss`, `qwen3moe` or `qwen3`.
* **Kinds of weights:** MXFP4, Q4_0, Q4_1, Q5_0, Q5_1, Q8_0, Q2_K, Q3_K, Q4_K, Q5_K, Q6_K, IQ4_NL and IQ4_XS, in any mixture, as the usual files `Q4_K_M` or `UD-Q3_K_XL` have them. IQ1, IQ2 and IQ3 are missing so far.
  Everything but the experts may have 16 or 32 bits as well (F16, BF16, F32), as in the files of gpt-oss that are called `F16`. These parts get 8 bits when the file is opened, and lie in memory then. In our test a file of 13.8 GB of this kind gave the same answer as the one below, at the same speed.
* **Several parts:** name the first one, `…-00001-of-00003.gguf`. The others have to lie beside it.
* **Models that Ollama has downloaded** are such files, too, only with other names. In a terminal, while Ollama is running:

  ```bash
  zerodram chat "$(ollama show gpt-oss:20b --modelfile | sed -n 's/^FROM //p')"
  ```

For all other files the program says what is missing. Qwen4 is not among them yet: take [our file](https://huggingface.co/zerodram/Qwen4-35B-A3B-ZeroDRAM).

## Why

Such a file normally has to fit into memory as a whole. Here the same rules hold for its experts as for those of our own files ([how](large.md#experts-on-demand)): what every word needs stays in memory, the experts come from the SSD when a word asks for
them, and `--memory` says how much there may be of it all. The answer does not depend on that, not by one bit.

`gpt-oss-20b-MXFP4.gguf`, 12.1 GB, on a MacBook Air with an M4 and 16 GB:

| | tokens per second | first word, s | memory taken, GB |
| --- | --- | --- | --- |
| the program chooses the limit | 35 | 0.3 | 10.0 |
| `--memory 8000` | 30 | 0.7 | 7.9 |
| `--memory 6000` | 16 | 1.4 | 6.0 |
| `--memory 4000` | 5.0 | 2.2 | 4.1 |
| llama.cpp, the same file | 34 | 0.5 | 12.1 |

**A file that is larger than the memory:** `Qwen3-30B-A3B-Instruct-2507-Q4_K_M.gguf`, 18.6 GB, on the same computer:

| | tokens per second | first word, s | memory taken, GB |
| --- | --- | --- | --- |
| the program chooses the limit | 26 | 1.9 | 10.4 |
| `--memory 8000` | 21 | 2.4 | 8.0 |
| `--memory 4000` | 6.3 | 3.1 | 4.0 |
| llama.cpp, the same file, its best of five settings | 13 | 5.2 | 10.9 |

Six questions, 150 tokens for each answer, the median ([how it was measured](results.md#compared-with-other-programs)). In answers of more than about 500 tokens the program becomes slower on this computer, because it keeps the chip below 60 °C.

**Our own files are smaller and faster**, so use them if there is one for your model: gpt-oss 20B has 11.5 instead of 12.1 GB with the same experts, and Qwen3 30B 10.7 instead of 18.6 GB as `Q4_K_M`. Their token tables and the
attention have fewer bits, and long texts are read on the neural engine, which knows only our blocks.

**Models without experts** need all of their weights for every word. ZeroDRAM opens them, but if such a model fits into memory, llama.cpp or MLX will be faster on the graphics unit of a Mac.

## How it works

**The weights stay in their blocks.** A row of a matrix is a strip of blocks of 32 or 256 weights, each with its scales. For a word alone the processor decodes a block into registers, multiplies it at once with the numbers that go in, and forgets it. There is never an unpacked
copy. If there are many words, as in a prompt, the matrix unit of the processor is quicker. It needs whole numbers with the same scale in a whole row: so the program first divides every input by its largest size in this pass, multiplies the weights with that, and gives nearly all of them 8 bits and the few large ones 15.

**On processors of Intel and AMD** the blocks have products of their own, with AVX2, VNNI or AVX-512, whichever the processor has. The quickest instruction there wants one of the two numbers without a sign. So the weights are raised until none is negative, and what that was too much is taken away at the end. The results are those
of an Apple chip, bit for bit. [How fast that is](results.md#windows-and-linux).

**An expert lies in three places** of such a file, its gates, ups and downs, each between those of the other experts. The program maps these pieces so that they follow each other. To the part that decides what stays in memory it is one expert like any other.

**What is not in the file as we need it** is made when it is opened: the vocabulary and its rules, the angles of the positions, and the vectors. That is a few megabytes.

**The table of the results leaves the memory, too.** For every word a model compares its state with the rows of all words that it knows: 201,088 for gpt-oss, 615 MB in this file, as much as 46 experts. For our own
models a small file says [which words have a chance](selection.md#likely-words-without-the-whole-table). Here the program makes this file itself, from the first 1,024 words that the model writes. From then on it reads a few pages of the
table for a word, and the experts get the memory. With a limit of 6 GB four answers then came with 20.5, 12.3, 9.8 and 16.1 tokens per second instead of 14.8, 9.8, 8.2 and 12.5, word for word the same. If somebody asks
for the one best word (temperature 0), all rows are needed: first a product with rounded numbers, for which it is known how wrong it can be at most, and then the exact one for the few words that can still be the best. That takes 6 milliseconds,
and all exact products would take 34.

**How exact is it?** We compared the program with a slow one that calculates everything in single precision with the weights of the same file, for 192 words of a conversation with gpt-oss 20B:

| | divergence | typical word (median) | same best word |
| --- | --- | --- | --- |
| this program | 0.009 | 0.001 | 97.4% |
| before the two changes below | 0.038 | 0.012 | 91.7% |

* *Inputs with two digits.* The numbers that go into a product get 14 bits and a scale for every 32 of them. With 8 bits the rounding of the inputs was larger than that of the weights.
* *Keys with a scale for every number.* The keys of a conversation take a byte for every number. Some numbers are ten times as large as others, and with one scale the small ones lose the bits that decide where a head looks. So every number gets its own unit, (K³/Q)^¼, where K is its usual size and Q that of the number in the queries that it is
  multiplied with. Both follow from the weights alone, so nothing has to be learned and nothing is stored. The two pairs of numbers that are largest get a second digit. This costs 4 bytes for a key of 64, and the errors of the scores fall to a sixth.

The tests build small files with random weights of every kind, and compare the program with a calculation in double precision, number by number.

**A file can come from anywhere,** so nothing in it is believed: sizes, places and counts are checked before they are used, and what is wrong inside of the blocks can only spoil an answer. The tests damage files in thousands of ways, with a build that notices every wrong access to memory.
