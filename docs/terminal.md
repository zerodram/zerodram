# In the terminal, and from other programs

The program is one file. The app for the Mac has it inside, as `ZeroDRAM.app/Contents/Helpers/zerodram`, and the [downloads](https://github.com/zerodram/zerodram/releases/latest) for Windows and Linux are a folder with it, on Windows as `terminal\zerodram.exe`. After
`./build.sh` it is `python/zerodram/zerodram`. On a Mac and on Linux `curl -fsSL https://raw.githubusercontent.com/zerodram/zerodram/main/install.sh | sh`
[installs it, or renews it](../install.sh): on Linux as `~/.local/bin/zerodram`. On Windows [install.ps1](../install.ps1) does, and `zerodram` is a command in every new terminal then:
`irm https://raw.githubusercontent.com/zerodram/zerodram/main/install.ps1 | iex` in PowerShell.

```bash
zerodram get                                              # the list of models
zerodram get qwen4-35b                                    # downloads one, or goes on with it
zerodram chat qwen4-35b --memory 4000                     # a chat with a limit of 4 GB for the whole program
zerodram run gpt-oss-20b-fast "Why is the sky blue?"      # one answer
cat report.txt | zerodram run qwen4-35b --max-tokens 300  # the question can come from another program
zerodram serve --open                                     # the page, for all models of the folder
```

A download that was interrupted goes on where it stopped, and every file is checked. The models lie in one folder, the same as that of the app:

| | |
| --- | --- |
| Mac | `~/Library/Application Support/ZeroDRAM/models` |
| Windows | `%LOCALAPPDATA%\ZeroDRAM\models` |
| Linux | `~/.local/share/zerodram/models`, or below `$XDG_DATA_HOME` |
| another one | the environment variable `ZERODRAM_FOLDER` |

On Windows `ZeroDRAM.exe`, one folder above, opens the chat in a window of its own.

## All options

```
zerodram chat  MODEL [options]          talk in the terminal
zerodram run   MODEL [options] [TEXT]   answer once: TEXT, or what comes from standard input
zerodram serve [MODEL] [options]        chat in the browser, and an OpenAI-style server, for this computer only.
                                        The page can download models and open those of the folder. MODEL: may be a
                                        folder. Without it: the one for downloads
zerodram get   [NAME [FOLDER]]          downloads a model, or goes on with it. Without NAME: the list of models.
                                        A large one can be used before all of it is there
zerodram light MODEL COPY --size MB [--for KINDS]
                                        a lighter copy of a model with experts: those that some kinds of texts hardly
                                        need get coarser weights
zerodram bench MODEL [options]          speed and memory
zerodram info  MODEL                    what the file holds
zerodram update [--check]               the newest version takes the place of this program. --check: only tells if there is one
zerodram version

MODEL             a weight file, or the name of a model that was downloaded with get. GGUF files can be opened as they
                  are, without a copy: gpt-oss, Qwen3 and Qwen3 with experts. Of several files the first one

--memory MB       limit for the whole program, with the same results: weights that do not fit are read from
                  the file again and again, conversations stay in a temporary file, encrypted with a key
                  that exists only in memory. Models with experts use it only when the limit has no more room.
                  Without a limit the system keeps the weight file in its cache, or half of the memory of the
                  computer is used if the file is larger than that. On a Mac a bit more then, while it is free
--ram-only        with --memory: conversations stay in memory, on top of the limit
--gpu             large models: an NVIDIA GPU computes, with the same results. --gpu=1: the second one. With Qwen4 and
                  DeepSeek V4 it has the experts that are used most, and the processor computes the others
--gpu-memory MB   limit for what is on the GPU
--skip X          models with experts: those whose share in a result is less than X, up to 0.12, are left out.
                  Fewer weights are read, so answers are faster with little memory, but not as good. The file
                  names a share as well, and the larger one counts
--prefer X        models with experts and --memory: a token takes the group of experts that is in memory, and others
                  only if they are better by X, from 0 to 3. With 1 answers are 1.4 to 1.7 times as fast if there
                  is little memory, and change a bit, not always in the same way. All other options except --skip
                  and --local leave them as they are
--local           models of which only a part was downloaded, see --disk: nothing comes from the network. The experts that
                  are missing are not asked, the best ones of the others take their place. The answers are not those
                  of the whole model
--draft MODEL     a smaller model with the same tokens writes ahead, and MODEL checks many tokens in one pass:
                  the same answers with fewer reads of its weights. For chat, run and serve
--disk MB         get, for models with experts: at most so much of the file stays on the disk. The experts that are
                  used least are missing, and come from the network when they are needed. This happens without
                  this option, too, if the disk has not enough room for all of a file but for three quarters of it
--light MB        get, for models with experts: this computer makes a lighter copy with about so many MB while the file
                  comes from the network, and keeps nothing else. It is a whole model that needs no network. Its answers
                  are not the same as those of the file: how close they are depends on the size and on --for
--for KINDS       with --light and for light: what the copy is for, for example it,en,code. The other kinds of texts lose
                  more. it Italian, en English, eu other languages of western Europe, ru Slavic ones, zh Chinese,
                  Japanese and Korean, ar other ones, code, math
--power X         on a Mac with an Apple chip: full (as without this option), auto (full in the first seconds of an answer,
                  then as much as keeps the chip at 58 degrees Celsius) or cool (52 degrees all the time). There are
                  no pauses, and the answers are the same
--no-scout        a file MODEL.scout beside MODEL.zdram guesses the next tokens, and MODEL checks them: the same answers in
                  less time. This leaves it out
--no-sieve        a file MODEL.sieve beside MODEL.zdram finds the likely words quickly. This leaves it out
--no-eyes         a file MODEL.eyes beside MODEL.zdram lets it see pictures. This leaves it out
--image FILE      run and chat: a picture that the question is about, for models with this file. It can come more than once. On a Mac all
                  usual formats, on other computers those that ImageMagick knows, and PPM
--no-neural       on a Mac with an Apple chip: the processor alone reads long texts. That takes several times as long, but the
                  answers have the same bits as on every other computer
--threads N       threads that work on a pass (4 to 10, by the cores and the memory)
--context N       longest conversation in tokens (what the model allows)
--system TEXT     instruction for the model
--think           models that leave the choice: the answer begins with thoughts
--brief           with shorter thoughts, for all models that think
--thoughts N      after so many tokens of thoughts the answer begins (0: no limit)
--no-emoji        only the emojis that you write yourself
--temperature X   0: always the best token (0.2)      --top-p X (0.9)   --top-k N (40)   --min-p X (0)
--seed N          same seed, same answer              --max-tokens N    --stop TEXT
--raw             run: continue the text instead of answering
--port N (8080)   --host ADDRESS (127.0.0.1)          --sessions N (8)  --cache MB (1024)
                  serve: conversations at once, memory for all of them. ZERODRAM_KEY: key that clients must send
--readings MB     serve: long texts that have been read stay on the disk, up to so many MB in all, so nobody waits for the same
                  one again (0, with --tied 12000)
--open            serve: opens the page in the browser
--tied            serve: ends when its standard input ends, for programs that start it
--json            run, bench, info: for programs

ZERODRAM_FROM: another address for newer versions of this program. Empty: nobody is asked for them
```

## Newer versions

`zerodram update` loads the newest version and puts it in the place of the old one. With `--check` it only tells if there is one. The page does the same with a click on *Update*, and starts the program again.

The address of the newest files on GitHub leads to those of a certain version, so its number is known before anything is loaded. If it is higher than ours, everything comes from that version: the checksums, and the package for this system, which has to
fit to them. It is unpacked beside the program. On a Mac its signature has to be whole and that of the same app, and everywhere the new program has to start and to tell its version. Only then the two are exchanged. An app is exchanged as a whole. In a folder
it is only the files of the package, so others stay there. If anything fails, the old version stays as it was. Its files go away at the next start.

The checksums protect against damaged files, and the connection to GitHub is encrypted. They do not protect against somebody who can change the files of this project on GitHub, since the checksums lie beside them. That a package was made from this source by
GitHub's computers can be checked with `gh attestation verify FILE --repo zerodram/zerodram`.

A program that you have compiled yourself, or one in a folder where only the administrator may write, is not exchanged, and the page has a link to the files in place of the button. `ZERODRAM_FROM` is another address for the files. If it is empty,
nobody is ever asked.

## For programs

`zerodram serve MODEL` answers `/v1/chat/completions`, `/v1/completions` and `/v1/models` like the API of OpenAI, with streaming. It listens on this computer only, unless you give `--host` and set a key in `ZERODRAM_KEY`.
[All fields](server.md#the-interface-for-programs).

```bash
curl http://localhost:8080/v1/chat/completions -H 'Content-Type: application/json' \
  -d '{"messages": [{"role": "user", "content": "Why is the sky blue?"}]}'
```

## Python

`PYTHONPATH=python` is enough after `./build.sh`, or `pip install .`

```python
import zerodram as zd

with zd.Model('compact-135m-fast.zdram', memory=20e6, flags=zd.DISK) as model, model.session(1024) as chat:
    state = chat.append(model.chat([dict(role='user', content='Name three rivers.')]))
    for _ in range(60):
        token = model.select(state)[0][0, 0]
        text = model.decode([token])
        if not text:  # a special token ends the answer
            break
        print(text, end='', flush=True)
        state = chat.append([token])
```

The interface for C is [include/zerodram.h](../include/zerodram.h).

## From the source

There is nothing to install but a compiler for C++20. `./build.sh` takes about a minute, and puts the program into `python/zerodram`, or into another folder: `./build.sh FOLDER`.

* **Mac:** `xcode-select --install` once. `./app.sh FOLDER` makes the app as well.
* **Linux:** GCC 11 or newer, or Clang, for example `sudo apt install g++`. If `nvcc` is there, the part for NVIDIA cards is built, too.
* **Windows:** install [MSYS2](https://www.msys2.org), open its window *CLANG64*, and

  ```bash
  pacman -S git mingw-w64-clang-x86_64-{clang,lld,cppwinrt}
  git clone https://github.com/zerodram/zerodram && cd zerodram && ./build.sh made
  ./made/zerodram.exe serve --open
  ```

  The program that comes out needs no MSYS2. It runs on Windows 10 and 11 with 64 bits, on computers with an ARM processor by emulation. `made/window/ZeroDRAM.exe` is
  the one that opens the chat in a window of its own.

A processor from the last ten years is needed: on x86-64 one with AVX2.
