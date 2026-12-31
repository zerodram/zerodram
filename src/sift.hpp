// Makes the rough copy of a token table that sieve.hpp uses, for models that come without one.
//
// Such a copy is good if it is exact where the states of the model are large. So it needs some of them, and the best ones are those of the words that the
// model has written for the person who uses it. Apprentice collects them while the model answers, and after a thousand makes the file in the background, on
// the slow cores. From then on a word is chosen without a look at the whole table, now and whenever this model is opened again.
//
// large/sieve.py does the same with numpy, for models that are published together with this file.
#pragma once
#include <atomic>
#include <cstdint>
#include <functional>
#include <memory>
#include <string>
#include <thread>
#include <vector>

struct zd_model;

namespace zd {
class Sieve;

// A token table. read: writes a row [dim], for any thread. Words from `there` on do not exist.
struct Rows {
    int dim;
    int64_t words, there;
    std::function<void(int64_t, float*)> read;
    const uint8_t* model; // the digest of the model
};

// The whole file, see SieveFile, or nothing if `stop` was set. states: [count][dim], at least 256 of them. ahead: some are those of a network, see
// SieveFile. The result does not depend on the threads.
std::vector<uint8_t> sift(const Rows&, const float* states, int count, bool ahead, int threads, const std::atomic<bool>& stop);

class Apprentice {
public:
    static constexpr int STATES = 1024;

    // file: where the copy goes. The model must stay until this is destroyed. If a network guesses several words for it, half of the states are those
    // of the network. Their large numbers are in other places, so a copy that was made without them would miss most of its words.
    Apprentice(zd_model& model, std::string file);
    ~Apprentice();
    Apprentice(const Apprentice&) = delete;
    Apprentice& operator=(const Apprentice&) = delete;

    // States of words that the model writes [rows][dim]. ahead: of those that the network guesses. True: there is nothing more to do, and take() has what
    // was made, or null if that has failed. Called under the lease of a pass, as the experts lend the memory that the work needs.
    bool add(const float* x, int rows, bool ahead);
    std::shared_ptr<const Sieve> take();

    const std::string file;

private:
    void work();

    zd_model& m;
    const bool both;
    std::vector<uint16_t> seen; // half precision [count][dim]
    int count = 0, kind[2] = {}; // kind: how many are the model's own, and the network's
    size_t lent = 0; // by the experts
    std::shared_ptr<const Sieve> made; // before `over`
    std::atomic<bool> stop{false}, over{false};
    std::thread worker;
};
} // namespace zd
