// Which experts of a large model this computer uses. After a few hundred tokens this tells much better than the model itself
// which ones will be needed: they are in memory before somebody asks, and they stay on a disk that has no room for all of them.
// A small file next to the model keeps a number for every expert, and nothing else. Code uses other experts than chats, so it has
// a file of its own, see choose().
#pragma once
#include <cmath>
#include <mutex>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <fcntl.h>
#include <string>
#include <unistd.h>
#include <vector>

namespace zd {
class Habits {
public:
    static constexpr float USUAL = 300; // what the model says counts like so many tokens
    enum { CHAT, CODE, KINDS };

    static std::string place(const std::string& model, int kind = CHAT) { return model + (kind == CODE ? ".code.uses" : ".uses"); }

    // model: path of the weight file, which has so many bytes. together: only to read what this computer does with the model,
    // code and chats alike.
    Habits(const std::string& model, int64_t bytes, size_t experts, bool together = false) : size(bytes) {
        for (int k = 0; k < KINDS; k++) {
            own_[k].path = place(model, k);
            own_[k].uses.assign(experts, 0);
            load(own_[k], own_[k].before);
        }
        if (!together) return;
        Known &a = own_[CHAT].before, &b = own_[CODE].before;
        if (a.uses.empty()) a.uses.assign(experts, 0);
        for (size_t i = 0; i < b.uses.size(); i++) a.uses[i] += b.uses[i];
        a.tokens += b.tokens;
        for (Own& o : own_) o.path.clear(); // nothing is saved
    }

    // What is used from now on counts for code or for chats, and share(), own() and known() tell of that. Any time: passes may
    // count meanwhile.
    void choose(int k) {
        std::lock_guard<std::mutex> g(lock);
        kind = k == CODE ? CODE : CHAT;
    }
    int chosen() const {
        std::lock_guard<std::mutex> g(lock);
        return kind;
    }

    // A pass has taken these experts, for so many rows each (nullptr: one).
    void add(const int* expert, const int* rows, int count) {
        std::lock_guard<std::mutex> g(lock);
        std::vector<float>& u = own_[kind].uses;
        for (int i = 0; i < count; i++) u[size_t(expert[i])] += rows ? float(rows[i]) : 1.f;
    }
    void pass(int n) {
        std::lock_guard<std::mutex> g(lock);
        own_[kind].tokens += n;
    }

    // So many tokens are known, from earlier times and from this one.
    float known() const {
        std::lock_guard<std::mutex> g(lock);
        return float(tokens(own_[kind]));
    }
    // The part of all tokens that take an expert. general: what the model says about it.
    float share(int e, float general) const {
        std::lock_guard<std::mutex> g(lock);
        const Own& o = own_[kind];
        return float((used(o, e) + USUAL * general) / (tokens(o) + USUAL));
    }

    // The part of the tokens known that has taken an expert.
    float own(int e) const {
        std::lock_guard<std::mutex> g(lock);
        const Own& o = own_[kind];
        return tokens(o) > 0 ? float(used(o, e) / tokens(o)) : 0;
    }

    // Adds what has been used since then. Another program may have done the same. A folder that cannot be written has none.
    void save() {
        std::lock_guard<std::mutex> g(lock);
        for (Own& o : own_) save(o);
    }

private:
    static constexpr double HALF = 30000; // tokens: after so many an old use counts half

    struct Head {
        char magic[8];
        int64_t bytes, experts;
        double tokens;
    };

    struct Known {
        double tokens = 0;
        std::vector<float> uses;
    };

    struct Own { // of chats or of code
        std::string path;
        double tokens = 0;       // of this time
        std::vector<float> uses; // and how many of them have taken every expert
        Known before;
    };

    static double tokens(const Own& o) { return o.before.tokens + o.tokens; }
    static double used(const Own& o, int e) { return (o.before.uses.empty() ? 0. : o.before.uses[size_t(e)]) + o.uses[size_t(e)]; }

    void save(Own& o) {
        if (o.tokens < 1 || o.path.empty()) return;
        load(o, o.before);
        o.before.uses.resize(o.uses.size());
        const float left = float(std::exp2(-o.tokens / HALF));
        for (size_t i = 0; i < o.uses.size(); i++) o.before.uses[i] = o.before.uses[i] * left + o.uses[i];
        o.before.tokens = o.before.tokens * left + o.tokens;
        o.tokens = 0;
        o.uses.assign(o.uses.size(), 0);
        const std::string other = o.path + ".new";
        const int f = open(other.c_str(), O_WRONLY | O_CREAT | O_TRUNC | O_CLOEXEC, 0600);
        if (f < 0) return;
        const Head h = head(o);
        const size_t n = o.uses.size() * sizeof(float);
        const bool good = write(f, &h, sizeof h) == ssize_t(sizeof h) && write(f, o.before.uses.data(), n) == ssize_t(n);
        if (close(f) || !good || rename(other.c_str(), o.path.c_str())) unlink(other.c_str());
    }

    Head head(const Own& o) const {
        Head h{{'Z', 'D', 'U', 'S', 'E', 'S', '0', '1'}, size, int64_t(o.uses.size()), o.before.tokens};
        return h;
    }

    void load(const Own& o, Known& k) const {
        k = {};
        const int f = open(o.path.c_str(), O_RDONLY | O_CLOEXEC);
        if (f < 0) return;
        Head h{}, mine = head(o);
        std::vector<float> x(o.uses.size());
        const size_t n = x.size() * sizeof(float);
        bool good = read(f, &h, sizeof h) == ssize_t(sizeof h) && !std::memcmp(&h, &mine, offsetof(Head, tokens)) &&
                    h.tokens > 0 && h.tokens < 1e9 && read(f, x.data(), n) == ssize_t(n);
        for (float v : x) good = good && v >= 0 && v < 1e9f;
        close(f);
        if (good) k = {h.tokens, std::move(x)};
    }

    const int64_t size;
    Own own_[KINDS];
    int kind = CHAT;
    mutable std::mutex lock;
};
} // namespace zd
