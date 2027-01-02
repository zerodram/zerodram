// Several answers at once. One thread owns all sessions, and every pass over the weights carries the next token of each
// conversation, guesses for the tokens after it, and pieces of new prompts. The company never changes an answer: the
// engine gives the same bits for every split, and the random number of a token depends only on the seed and on its
// position. This also holds for guesses. The large model checks them all in the pass that also computes the next token.
// They come from what followed the same words earlier in the conversation, from the table of likely next tokens in the
// weight file, or from a draft model, which chooses with the random numbers that the large model will use, so it is
// right more often. A draft model can be a scout (see ScoutFile): it starts from what the large model has thought already,
// and one token costs it a twentieth of a pass. Others guess several tokens at once, see flare.hpp.
#pragma once
#include "model.hpp"
#include "plain.hpp"
#include <condition_variable>
#include <deque>
#include <optional>
#include <stdexcept>

namespace zd {
class Shelf;

struct TooLong : std::invalid_argument {
    using std::invalid_argument::invalid_argument;
};

// The model has never seen a picture of this prompt, or does not remember it.
struct Unseen : std::invalid_argument {
    using std::invalid_argument::invalid_argument;
};

struct Options {
    double temperature = .2, top_p = .9; // temperature 0: always the best token
    int top_k = 40;
    double min_p = 0; // a token needs so much of the best one's chance, both as the model gives them, without the temperature
    int limit = 1024; // most tokens of the answer. 0: only read the prompt, for the next one that begins like it
    uint64_t seed = 0;
    std::vector<std::string> stop;
    bool guess = true; // false: one pass per token
    int thoughts = 0;  // most tokens of the thoughts, 0: no limit. Then the answer begins at the end of the line
    bool settle = false; // and they end as soon as the answer does not change any more, see Scheduler::attempt
    std::vector<std::pair<std::string, double>> blocks; // inside of a code block with this name the temperature is at most so high
    Plain plain;       // what the answer shall not have
    bool keep = true;           // a long text may stay in a file, see shelf.hpp
    bool always = false;        // a short one, too: many requests begin with it, and it belongs to no conversation
    bool look = false;          // nothing is read: only how much of the prompt is known already
    bool calm = false;          // nobody waits for this answer, see Power::ahead
};

class Answer {
public:
    enum State { OPEN, STOP, LENGTH, CANCELLED, FAILED };

    // Adds new text to `text`, and waits for some if there is none. OPEN: more may come.
    State read(std::string& text, int milliseconds);

    void cancel() { __atomic_store_n(&quit, 1, __ATOMIC_RELAXED); }

    // Somebody does not want to wait for more of its thoughts: they end with this line or sentence.
    void hasten() { haste.store(true, std::memory_order_relaxed); }

    // So many tokens of the prompt have been read.
    int done() const { return fed.load(std::memory_order_relaxed); }

    struct Numbers {
        int prompt = 0, reused = 0, written = 0, passes = 0;
        double wait = 0, first = 0, total = 0; // seconds: in the queue, to the first token, all
        bool round = false; // the answer went round in circles and was ended for that
        int tries = 0;        // so many short answers were written beside its thoughts
        bool settled = false; // and the thoughts ended because these were the same
    };

    // Valid at the end.
    Numbers numbers;
    std::string error;

private:
    friend class Scheduler;
    bool pressing() const { return (o.limit && !o.calm) || haste.load(std::memory_order_relaxed); } // somebody waits for it
    bool hurried() const { return !o.calm && haste.load(std::memory_order_relaxed); } // its thoughts shall end
    std::vector<int64_t> tokens;
    Sights sights; // its pictures stay as long as it needs them
    Options o;
    std::string owner, name, text, ready; // name: of its conversation
    size_t sent = 0;
    int place = 0; // see Text::next
    bool musing = false; // it is inside of its thoughts
    int mused = 0;       // and these have so many tokens
    int told = 0;        // tokens of what comes after them
    size_t spoken = 0;   // where the answer begins in the text
    Fence fence;         // the code block that it is in
    double warm = 0;     // the temperature outside of them
    // Beside long thoughts a short answer is written now and then: what would it be if they ended here?
    std::shared_ptr<Answer> trial; // the one that is being written
    std::weak_ptr<Answer> of;      // this one is a trial for that one
    bool beside = false;           // it is a trial
    int tried = 0, same = 0;       // after so many tokens of the thoughts the last one began, and so many in a row said the same
    std::string would;             // what that was

    int left() const; // so many tokens may come before its trial is over
    void heed(std::string_view s); // this was written, and now the temperature may be another one
    int32_t quit = 0;
    std::atomic<bool> haste{false};
    std::atomic<int> fed{0};
    State state = OPEN;
    double start = 0;
    std::mutex lock;
    std::condition_variable more;
};

// Where the last two or three tokens of a conversation occurred before.
class Echo {
public:
    void push(const std::vector<int64_t>& all); // after a token was added
    // Position after the previous occurrence of the `count` tokens that end here, 0 for none.
    size_t find(const std::vector<int64_t>& all, const int64_t* end, int count) const;

    void clear() {
        for (auto& t : last) t.clear();
    }

private:
    static size_t hash(const int64_t* end, int count) {
        uint64_t k = 0;
        for (int i = count; i; i--) k = k * 0x9E3779B97F4A7C15ull + uint64_t(end[-i]) + 1;
        return size_t(k ^ k >> 29);
    }

    void add(const std::vector<int64_t>& all, size_t n); // the contexts before token n-1
    // For contexts of two and of three tokens. A newer one replaces an older one with the same hash.
    std::vector<uint32_t> last[2];
};

class Scheduler {
public:
    struct Limits {
        int sessions = 8;
        int context = 0; // tokens of a conversation, 0: all positions of the model
        int queue = 64;
        int64_t cache = int64_t(1) << 30; // bytes of all conversations before idle ones are forgotten
        bool alone = false; // one person asks all questions, so a conversation can go on from any other
        // Long texts that have been read stay in files of this folder, up to so many bytes, see shelf.hpp. 0 or less: they do not
        std::string folder;
        int64_t shelf = -1;
    };

    struct Totals {
        int64_t answers = 0, written = 0, passes = 0, guessed = 0, right = 0, reused = 0;
        int64_t drafted = 0, drafted_right = 0; // the guesses of the draft model or of the scout
        int sessions = 0, active = 0, waiting = 0;
        int64_t cache = 0, filed = 0; // bytes of the conversations, and of what is in temporary files
    };

    // draft: a smaller model with the same tokens that writes ahead, or a scout of this one.
    Scheduler(zd_model*, Limits, zd_model* draft = nullptr);

    ~Scheduler();

    // Conversations with the same owner may continue from each other's cache. Different owners cannot notice each
    // other's prompts, unless there is only one person.
    std::shared_ptr<Answer> ask(std::vector<int64_t> prompt, Options, std::string owner = {});
    // So many tokens of this prompt need not be read, because a conversation or a file knows them.
    int known(std::vector<int64_t> prompt, std::string owner = {}, bool calm = true);
    Totals totals();
    // Cancels all answers. No others are possible afterwards.
    void end();

    int context() const { return limits.context; }
    int longest() const { return fits; } // the same without a wish: what the model and the memory allow

    zd_model* helper() const { return draft; }

private:
    // One conversation.
    struct Seat {
        zd_session* session = nullptr;
        std::string owner, whose;       // whose: of which conversation its last text was
        std::vector<int64_t> tokens;
        size_t fed = 0;                 // so many tokens are in the cache
        size_t saved = 0;               // so many are in a file, see shelf.hpp
        bool owes = false;              // there is a long text among the others
        uint64_t used = 0;              // when it was used
        std::shared_ptr<Answer> answer; // the one that is being written, if any
        bool waits = false;             // until the others have finished, as there is no room beside them
        bool brief = false;             // only for a trial, and gone with it
        zd_session* aid = nullptr;      // the session of the draft model or of the scout
        size_t aided = 0;               // and the tokens of the draft model
        // For the scout: the states after the tokens from number `seen` on, which it has not read yet. The guesses for the next
        // tokens of who knows the thoughts of the model, each with the chance that it is right if those before it are.
        struct Idea {
            int64_t token;
            double chance;
        };
        std::vector<float> trail;
        size_t seen = 0;
        int told = 0; // tokens of its session, without guesses
        std::vector<Idea> idea;
        // Guesses are copies from the conversation (kind 0), tokens of the draft model or of the scout (1) or of the table (2). ease:
        // how much more often than expected those of a kind were right lately, as an addition to the log odds.
        Echo echo;
        double ease[4] = {}; // [3]: those of the scout that come from its own state, and all after the first one of a network

        // Whether the network that guesses several tokens at once is worth its time here: what a pass with it brings, in tokens, against as
        // many passes without it as fit into the same time. If it is not, it rests for so many passes, longer every time.
        double worth = 0;
        int tried = 0, rest = 0, pause = 0;

        void push(int64_t token) {
            tokens.push_back(token);
            echo.push(tokens);
        }

        // Tokens that must be read. The last one is only needed for an answer.
        size_t due() const { return tokens.size() - fed - !answer->o.limit; }

        double chance(int kind, double expected) const;
        double expected(int kind, double chance) const; // the other way round

        // The state after token i.
        void note(size_t i, const float* state, size_t size) {
            if (seen + trail.size() / size != i) {
                trail.clear();
                seen = i;
            }
            trail.insert(trail.end(), state, state + size);
        }

        // The draft model forgets all tokens after the first n.
        void keep(size_t n) {
            if (aided > n) {
                aided = n;
                if (zd_truncate(aid, int(n))) aided = 0;
            }
        }

        ~Seat() {
            zd_session_close(session);
            zd_session_close(aid);
        }
    };

    struct Guess {
        int64_t token;
        int kind;
        int after;         // the guess that it follows, -1: the last token of the conversation
        double right, all; // chance that it is right there, and that all on the way to it are, too
    };

    // The guesses for one answer in a pass. They form a tree: only one of those with the same `after` can be right.
    struct Plan {
        Seat* s;
        int most;  // so many are allowed
        int deep;  // so many behind each other
        int write; // so many come from the draft model
        bool line; // every guess must follow the one before
        std::vector<Guess> guess;

        // Each follows the one before, so the session can take them as they are.
        bool chain() const {
            for (size_t i = 0; i < guess.size(); i++)
                if (guess[i].after != int(i) - 1) return false;
            return true;
        }
    };

    void work();
    void admit();
    void pass();
    void add(Seat&, int64_t token);
    // The next token. x: the state that it comes from, id, score: the best ones.
    int64_t next(const Seat&, const float* x, const uint32_t* id, const float* score);
    void finish(Seat&, Answer::State, const char* error = "");
    void attempt(Seat&);
    void settle(Answer&, Answer& trial, bool good);
    void restart(Seat&);
    void publish(Answer&, bool all);
    void foresee(Plan&) const;
    void weigh(std::vector<Plan>&, int others);
    void write_ahead(std::vector<Plan>&);
    void look_ahead(const std::vector<Plan>&);
    void look_far(const std::vector<Plan>&);
    void judge(Seat&) const;
    void alone(const char* error); // goes on without a draft model or a scout
    double cost(int rows) const;
    double flow() const { return passed > 0 ? flown / passed : 0; } // tokens per second, 0: not known yet
    void learn(int rows, double seconds);

    int64_t bytes(size_t tokens) const { return int64_t(m->kept(tokens)) + int64_t((tokens + R - 1) / R) * unit; }

    zd_model* m;
    Limits limits;
    int64_t unit = 0; // of the draft model, for 32 tokens
    int fits = 0; // tokens of the longest conversation
    std::vector<std::unique_ptr<Seat>> seat;
    bool less();
    uint64_t clock = 0;
    zd_model *draft, *scout = nullptr;
    bool far = false; // the model has a network that guesses several tokens at once
    // Seconds of a pass with 1, 2, 3, 4, up to 6, 8, 12, 16, .. 256 rows, of a pass of the draft model, and for the choice
    // of a token. The last one is in `pace` if the table of all tokens comes from the disk.
    double pace[16] = {}, step = 0, glance = 0;
    int64_t passes = 0, timed[16] = {}; // all, and at which one a time was measured last
    double flown = 0, passed = 0;       // tokens of the last passes, and seconds for them. Older ones count less
    int lean = 0;                       // passes with guesses since the last one without
    double brings = 0, takes = 0;       // the tokens that the last choice of guesses promised, and its time without that of who made them
    int wide = 7; // look for so many guesses for an answer, more than were worth a try lately
    double levelled = 0; // when the memory was compared with the limit
    // Results of a pass, and the best tokens after its rows. Kept, so the heap stays small.
    std::vector<float> states, asked, scores, branches;
    std::vector<uint32_t> found;
    std::mutex lock;
    std::condition_variable wake;
    std::deque<std::shared_ptr<Answer>> queue;
    Totals sum;
    std::unique_ptr<Shelf> shelf;
    bool stop = false;
    std::thread thread;
};

double now(); // seconds
} // namespace zd
