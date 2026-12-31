/* ZeroDRAM: language models in very little memory. C interface.

   A function that can fail returns a number other than 0, or NULL, and leaves a message in zd_error() for the calling
   thread. A call that fails or is cancelled never changes a session. All functions may be called from several threads.
   Calls that use the same session must not overlap. */
#pragma once
#include <stddef.h>
#include <stdint.h>
#ifdef __cplusplus
extern "C" {
#endif

#define ZD_VERSION "4.0.8"

typedef struct zd_model zd_model;
typedef struct zd_session zd_session;

const char* zd_error(void);

/* Models */

/* Flags of zd_open. With ZD_DISK the sessions keep the finished parts of their cache in an unnamed temporary file (in
   TMPDIR), encrypted with a key that exists only in memory. Models with experts and a memory limit do so only with what
   has no room inside of the limit. ZD_LOCAL is for files of which only a part is on this computer: the experts that are
   missing are not asked, the best ones of the others take their place. So nothing comes from the network, but the results
   are not those of the whole model. ZD_LEARN remembers in FILE.uses how much this computer uses every expert: next time those
   that are usual here are in memory first, and stay on the disk if it has a limit. The file has a number for every expert and
   nothing else. ZD_NEURAL: on a Mac with an Apple chip the neural engine helps with texts of about 2,000 tokens and more, in files
   of kind 4. They are read several times as fast. The results are not the same bits then, but closer to those of exact
   products. The others are for tests: use certain kernels, fail once in layer 1. */
enum { ZD_NEON = 1, ZD_SCALAR = 2, ZD_FAULT = 4, ZD_DISK = 8, ZD_LOCAL = 16, ZD_LEARN = 32, ZD_NEURAL = 64 };

/* threads: used by one call. 0: up to 8, but not all cores of the computer, and at most 4 if weights are read again.
   memory: 0 maps the file, so the system manages its pages, and all processes share them. Otherwise a limit in bytes
   for the weights and the working space of one conversation of up to 2048 tokens at a time. Weights that do not fit are
   read again in every pass. The caches of the sessions count only with ZD_DISK. A limit that is too small is raised to
   the smallest possible one, see zd_stats. No option changes a result but ZD_LOCAL. */
zd_model* zd_open(const char* file, int threads, int flags, int64_t memory);

/* The same on an NVIDIA GPU, for files of large models. gpu: its number, the first one is 0. gpu_memory: limit in bytes for
   what is there: the weights that every token needs, the working space, the conversations, and as many experts as fit. The
   others are copied when they are needed, from the file or from the part of `memory`. 0: all experts and room for eight long
   conversations, if so much is free. A limit that is too small is raised. With Qwen4 and DeepSeek V4 only the experts that are
   used most are there. The GPU computes those while the processor does the rest, and `memory` 0 means up to three quarters of
   the memory of the computer. States and tokens have the same bits as those of zd_open. */
zd_model* zd_open_gpu(const char* file, int threads, int flags, int64_t memory, int gpu, int64_t gpu_memory);

/* For models with experts: those whose share in the result for a token is smaller than `least` are left out. The file
   names such a share, too, and the larger one counts. Fewer experts are read and computed, so this gives up some quality
   for speed, most of all with little memory. Not while a call works. */
int zd_skip(zd_model*, float least);

/* For models with experts and a memory limit: a token takes the group of experts that is in memory already. Another one is
   read only if its score is higher by more than `margin`, for example 1, times the standard deviation of the scores. The
   better ones that a token went without are read when the disk has nothing else to do, so the group follows the subject.
   Passes with more than eight tokens, as for a prompt, always have the best experts, but not with DeepSeek V4: there those that
   count least for all tokens of a pass together are not read, up to a tenth of all shares for a margin of 1, and the best
   ones of the others take their place. The results depend on what is in memory at the moment: the same text can give others
   the next time. 0: always the best experts. This, zd_skip and zd_rough are the only options that change results. */
int zd_prefer(zd_model*, float margin);

/* Code takes other experts than chats. With ZD_LEARN the uses of each kind are remembered apart, in FILE.code.uses for code, and
   after a change of kind the experts that it uses most come into memory when nothing else is read, instead of those that it needs
   least. The results are the same, it is only faster. ZD_CHAT at first. Any time, also while a call works. */
enum { ZD_CHAT = 0, ZD_CODE = 1 };
int zd_mode(zd_model*, int kind);

/* For models whose experts are packed (storage 1), with a memory limit: an expert with a smaller share in the result for a token
   is read without the last bit of its weights, a third less, if it is not in memory. Not in passes with more than eight tokens.
   As with zd_prefer, the results depend on what is in memory. 0: always all bits. */
int zd_rough(zd_model*, float share);

/* How much power the engine draws, for the whole process and with the same results. ZD_FULL, as at the beginning: the fast cores
   of the computer. ZD_COOL: on a Mac with an Apple chip it keeps the chip at about 52 degrees Celsius. It asks its sensors all
   the time, and uses as many fast and slow cores as they allow. ZD_AUTO: full power until the chip has about 58 degrees, then
   just enough to keep it there; and as ZD_COOL while the system reports heat or saves energy. There are no pauses.
   Returns whether threads work in a lower class now. Another number than these three changes nothing. */
enum { ZD_FULL = 0, ZD_AUTO = 1, ZD_COOL = 2 };
int zd_power(int mode);

/* Sessions keep the model alive until the last one is closed. */
void zd_close(zd_model*);

/* layers, dim, hidden, kv heads, heads, vocab, positions, bytes of the file, kind (0 exact, 1 compact, 2 large), usual
   cache bytes of 32 tokens, dimensions of a head, experts of a layer (0: ordinary layers), experts that a token uses */
int zd_info(const zd_model*, int64_t out[13]);

/* The kernels in use. */
const char* zd_tier(const zd_model*);

/* JSON: origin and licence of the weights. */
const char* zd_note(const zd_model*);

/* bytes of the file, reserved scratch bytes, scratch sets, selections, scores that were evaluated in full; with a memory
   limit: weights in memory, working space for ZD_DISK, the smallest possible limit; experts that were used, and those that
   were read from the file for it; on a GPU: bytes there, experts that were copied to it */
int zd_stats(zd_model*, int64_t out[12]);

/* With a memory limit: bytes of weights that were read from the file since the model was opened. */
int64_t zd_moved(const zd_model*);
/* So many tokens the neural engine has helped with since then, see ZD_NEURAL. */
int64_t zd_helped(const zd_model*);
/* On a Mac: so many bytes of the weights of a model without experts stay in memory, whatever other programs read, until 20 seconds
   after the last pass. */
int64_t zd_gripped(const zd_model*);

/* Sessions: the history of one conversation */

zd_session* zd_session_open(zd_model*, int capacity);
void zd_session_close(zd_session*);
/* Another session with the same history. On macOS both share their memory until one of them writes. */
zd_session* zd_fork(const zd_session*);
int zd_length(const zd_session*);
/* Bytes of its cache, and how many of them are in the temporary file. */
int64_t zd_size(const zd_session*);
int64_t zd_filed(const zd_session*);
/* Forgets all tokens after the first n. Some models have layers that see only the last tokens, and a long conversation keeps the
   records of these layers only near its end and near the end of the last text of at least 32 tokens that zd_append has read. If it
   cannot go on after n tokens, this is an error, and nothing changes. 0 is always possible. */
int zd_truncate(zd_session*, int n);

/* Quantisation domain of the activations. The two give different results, and both are reproducible.
   ZD_ROW:    every token has its own scale. Results do not depend on how a text is split into calls.
   ZD_PROMPT: one scale for the whole prompt, as in the original ONNX graph. Only for an empty session of an exact file.
   */
enum { ZD_ROW = 0, ZD_PROMPT = 1 };

/* Appends n tokens. hidden receives the state after the last one, [dim]. Another thread may set *cancel to stop the
   call; cancel may be NULL. */
int zd_append(zd_session*, const int64_t* ids, int n, int domain, float* hidden, const int32_t* cancel);

/* One token of a session. hidden may be NULL if its state is not needed. */
typedef struct {
    zd_session* session;
    int64_t token;
    float* hidden;
} zd_lane;

/* Appends up to 256 tokens of any sessions in one pass over the weights. The tokens of a session follow each other. The
   states are those of calls with one token at a time, bit for bit. */
int zd_run(const zd_lane*, int n);

/* The same for alternatives. Lane i follows lane parent[i], an earlier one of the same session, and the first lane of a
   session, with parent -1, follows its history. The state of a lane is that of the tokens on the way to it, appended one
   at a time, bit for bit. The session does not change, but zd_keep can append one way through the lanes. A session whose
   first lane has the parent -2 gets its lanes appended as by zd_run. */
int zd_run_tree(const zd_lane*, const int32_t* parent, int n);

/* `bytes` of the memory limit are only for memory that nobody else needs. The engine keeps experts there and gives this part back at the first
   sign that another program needs memory. On a Mac these are pages of the weight file, which the system can take at any time, elsewhere the
   engine looks how much is free. What it holds for itself stays below the rest of the limit. Right after zd_open. It fails if this computer
   does not tell how much memory is free, or on a Mac if this file has no such pages. */
int zd_ease(zd_model*, int64_t bytes);

/* Models of kind 4 can see with a small file beside them, their eye. It stays on the disk, and what it needs while it works comes from
   the memory of the experts. Nobody else uses the model during zd_eye. */
int zd_eye(zd_model*, const char* file);

/* A small file beside a large model has a rough copy of its token table. With it zd_select finds the likely words for sampling (exact = 0,
   k <= 64) after a look at a seventh of the table. They have the same scores as without it. The file stays in memory, clean pages that the
   system does not count for this program. If it was made without states of zd_ahead, it is not asked for those. Nobody else uses the model
   during zd_sieve. */
int zd_sieve(zd_model*, const char* file);
/* The same for a model that came without such a file: this is where its own one is or will be. If there is none the model makes it by itself, from the
   states of the first 1024 words that somebody chooses. That takes some seconds in the background, and zd_select uses it from then on. Its memory comes from
   that of the experts. With a file of zd_flare half of the states are those of zd_ahead. Nobody else uses the model during zd_study. */
int zd_study(zd_model*, const char* file);
/* 1 if such a file is in use, by zd_sieve or zd_study. */
int zd_quick(zd_model*);
/* Makes such a file at once, from states of words that the model has written [count, dim], at least 256 of them. With a file of zd_flare about half of
   them should be those of zd_ahead: they are large in other places, and what is made here serves both. */
int zd_sift(zd_model*, const char* file, const float* states, int64_t count);

/* A small file beside a model of kind 2 that guesses several tokens at once, from what the model has thought of those before them. It
   stays in memory like that of zd_sieve. From then on the sessions keep what it needs, 4 MB each. Nobody else uses the model during
   zd_flare. */
int zd_flare(zd_model*, const char* file);

/* What it says about the `count` tokens after this one, which follows the history of the session but is not appended: hidden [count][dim],
   for zd_select. The session does not change, and the branches of zd_run_tree stay. The file has a limit for count, often 3. */
int zd_ahead(zd_session*, int64_t token, int count, float* hidden);

/* Some files also say how well a token follows another one. For such a file: the k best tokens of a place, with their scores from
   zd_select, get the scores and the order that they have after the token `last`, which is the one before it. hidden [dim]: its state. */
int zd_follow(zd_model*, const float* hidden, int64_t last, int k, uint32_t* token, float* score);

/* Shows a picture to a model with an eye: rgb [height][width][3]. Its parts take the places of tokens in a conversation, size[0] rows
   with size[1] of them each: as many as its details need, 256 or more if it is not small, and `most` of them at most. most = 0: 1024.
   size[2] is 1 if it has details, such as tiny letters, that are lost all the same. ids [most, or 1024]: their numbers, which are below zero, for zd_append, zd_run
   and the functions like them. They are made from what the picture shows: the same one has the same ids at any time and on any computer.
   A part of the numbers of a picture is no picture: all of them must follow each other. Without ids only the size is computed. The
   last pictures stay in memory, and others as long as a session needs them. Passes of other threads go in between.
   *cancel: as for zd_append. */
int zd_see(zd_model*, const uint8_t* rgb, int height, int width, int most, int* size, int64_t* ids, const int32_t* cancel);

/* The same for a picture that another eye has seen: vectors [rows * columns][dim] in place of those of the token table. */
int zd_picture(zd_model*, int rows, int columns, const float* vectors, int64_t* ids);
/* And what the model has got: the vectors of the picture whose first token has this number. With the number of a token of the table: its
   vector there, for models of kind 2. */
int zd_seen(zd_model*, int64_t id, float* vectors);

/* A small file beside a model of kind 4 that guesses the token after the next one: a scout. Its sessions start every token from the
   state [4 dim] that the model has after its last layer for the token before it. So a guess for the token that follows t[i + 1]
   is the best one for the result of the lane {session of the scout, t[i + 1], hidden} with the state after t[i]. memory: as for
   zd_open. The model stays open until its scout is closed. */
zd_model* zd_scout(const char* file, zd_model* model, int flags, int64_t memory);

/* zd_run_tree and zd_append with states. states[i]: where that of lane i goes, or NULL. After zd_flare: those after the layers that its
   file names, one after the other. For a scout: the state that the lane starts from. If the lane has a result, that after the scout's own layer replaces it: with the token that was guessed, the next lane can
   start from this one. zd_append_states keeps those of the last `count` tokens, one after the other. */
int zd_run_states(const zd_lane*, const int32_t* parent, float* const* states, int n);
int zd_append_states(zd_session*, const int64_t* tokens, int n, int domain, float* hidden, float* states, int count,
                     const int32_t* cancel);

/* Appends what the last call of zd_run_tree computed for count lanes of a session, without another pass. lane: their
   numbers, counted from the first lane of the session. The first one is 0, and each must be the parent of the next. Any
   other call for the session forgets the branches. */
int zd_keep(zd_session*, const int32_t* lane, int count);

/* The next token */

/* The k best tokens of every state, equal to a full evaluation of all scores followed by a sort, lower numbers first if
   scores are equal. exact ZD_QUICK: scores from the integer pass, for sampling. They are reproducible and about 1e-3 from
   the full evaluation. ZD_AHEAD: the same, for states of zd_ahead. */
enum { ZD_QUICK = 0, ZD_EXACT = 1, ZD_AHEAD = 2 };
int zd_select(zd_model*, const float* hidden, int rows, int k, int exact, uint32_t* ids, float* scores);

/* The full evaluation: the scores of all tokens for every state, [rows][vocabulary]. */
int zd_scores(zd_model*, const float* hidden, int rows, float* scores);

/* Up to `most` likely next tokens from the table in the file and the chance of each that it is right, the best one
   first. The model is not asked. Returns their number, or -1. */
int zd_guess(const zd_model*, const int64_t* tokens, int64_t n, int most, int64_t* token, float* chance);

/* Text. The tokenizer is a part of the weight file. These functions return the length of the result, or -1. If it
   exceeds the capacity, nothing is written. */

/* special: strings such as <|im_end|> in the text become the token of that name. Leave it 0 for text of others. */
int64_t zd_encode(const zd_model*, const char* text, int64_t bytes, int special, int64_t* ids, int64_t capacity);
/* Special tokens give no text. */
int64_t zd_decode(const zd_model*, const int64_t* ids, int64_t n, char* text, int64_t capacity);
/* The prompt for the next answer after n messages. roles: system, user or assistant. */
int64_t zd_chat(const zd_model*, const char* const* roles, const char* const* texts, int n, int64_t* ids,
                int64_t capacity);
/* The same for messages with pictures. A part without a role belongs to the message before it. pictures[i]: null, or the sizes[i] ids of a
   picture that stands after texts[i], which can be null. */
int64_t zd_chat_parts(const zd_model*, const char* const* roles, const char* const* texts, const int64_t* const* pictures, const int* sizes,
                      int n, int64_t* ids, int64_t capacity);

/* For tests and for the Python side: the numbers behind a model */

/* The keys (value 0) or values (1) of a layer, [kv heads][length][64]. */
int zd_export_kv(const zd_session*, int layer, int value, float* out);
/* Token and scale of every column of the token table. */
int zd_names(const zd_model*, uint32_t* token, float* scale);
/* The integers of a matrix, [panels][inputs/4][32 columns][4 inputs]. matrix: 0 to 3, and in layers of experts 4+2*e and
   5+2*e for expert e. layer -1: the token table, matrix 1 is that of the input if there are two. Files of kind 4 have 2 and 3 there,
   the last gate, and scouts 4 and 5, which make their input. */
int zd_unfold(zd_model*, int layer, int matrix, int16_t* out);
/* Used by the compressor, see src/round.cpp. */
void zd_round(float* w, int k, int n, const float* u, const float* a, const float* c, int threads, int16_t* q);
void zd_settle(float* w, int k, int n, const float* u, const float* c, float price, int least, int most, int joint, int threads, int16_t* q,
               uint8_t* kind);
/* Used by the converter, see src/pack.cpp. */
int64_t zd_pack(const int16_t* w, int k, int n, int flags, int top, const uint8_t* lengths, const uint8_t* classes,
                const uint8_t* side, int lead, int64_t base, uint8_t* out, void* dir, int64_t* counts);
/* The same for large models, see src/grid.cpp. */
int64_t zd_blocks(const int16_t* w, const uint8_t* kind, int k, int n, const uint8_t* side, int lead, int64_t from,
                  uint8_t* out, uint32_t* at);
/* The same for the blocks of src/joint.hpp. */
int64_t zd_joints(const int16_t* w, const uint8_t* kind, int k, int n, const uint8_t* side, int lead, int64_t from,
                  uint8_t* out, uint32_t* at);
/* Packs an expert of a large model (pack 1) or unpacks it (0), see src/tight.hpp. dim, hidden, sized: its shape, and whether its
   hidden units have factors. Returns the bytes of the result, which are at most `room`, or -1. */
int64_t zd_tight(int64_t dim, int64_t hidden, int sized, int pack, const void* in, int64_t bytes, void* out, int64_t room);
/* Rounds the weights of such an expert again, to numbers that are `step` times as far from each other, 1 to 16. price: what a bit
   less is worth, in squares of the new step, usually 0.5. See src/lighten.cpp. Returns the bytes of the result, or -1. */
int64_t zd_lighten(int64_t dim, int64_t hidden, int sized, float step, float price, const void* in, int64_t bytes, void* out, int64_t room);
/* CRC-32C. */
uint32_t zd_checksum(const void*, int64_t bytes);
/* For tests: as if the system had packed so many bytes of this process because it needs memory, and as if so much time had
   passed for the buffer that holds the experts of a model. */
void zd_press(int64_t bytes, int64_t milliseconds);
/* For tests: how the other programs are doing, instead of what the system says: the seven numbers of Neighbours in src/system.hpp, from
   room to calm without known. NULL: what the system says. */
void zd_others(const int64_t* numbers);
/* For tests: as if the process had used so many joules more, and as if the hottest place in the chip had this temperature.
   0: what its sensors say. Less: as if there were none. */
void zd_warm(double joules, float degrees);
/* For tests: conversations keep only so many positions more than the windows of layers need, and what they give back is overwritten. */
void zd_lose(int positions);
/* For tests: a strip of k weights as GGUF files of this type have it, k a multiple of 32 or 256. rows 0: the weights [k]. Up to 4: the products with
   so many rows of inputs [rows, k], as the engine calculates them, whose numbers are rounded first. Returns the size of the strip in bytes,
   0 if the type is not known. out may be NULL. */
int64_t zd_strip(uint32_t type, const uint8_t* strip, int64_t k, const float* x, int rows, float* out);

#ifdef __cplusplus
}
#endif
