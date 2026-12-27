// What a model sees. A picture takes the places of some tokens of a conversation. Each of them has a vector in place of the one from the
// token table, and three positions: when it is seen, its row and its column. The text goes on after the longer side.
#pragma once
#include "port.hpp"
#include <algorithm>
#include <array>
#include <cstdint>
#include <list>
#include <map>
#include <memory>
#include <mutex>
#include <string>
#include <string_view>
#include <vector>

namespace zd {
struct Picture {
    int rows = 0, columns = 0; // of its tokens
    uint64_t seed = 0;         // made from what it shows
    std::shared_ptr<const float16_t> vector; // [rows * columns][dim]

    int size() const { return rows * columns; }

    // The numbers of its tokens in a conversation are below zero. Its name tells them to everybody, also without the vectors.
    int32_t id(int i) const {
        uint64_t y = (seed + uint64_t(i)) * 0x9e3779b97f4a7c15u;
        y = (y ^ y >> 31) * 0xbf58476d1ce4e5b9u;
        return int32_t(-1 - int64_t(y >> 33));
    }
    std::string name() const; // such as 12x16-0123456789abcdef
    // The size and the seed of the one with this name. False: it is no name.
    bool named(std::string_view);
    // Makes the seed.
    void mark(const void* p, size_t bytes);
};

// What somebody has shown to a model. The last pictures stay here, and all others as long as a conversation needs them.
class Gallery {
public:
    static constexpr int LIMIT = 16384; // tokens

    void add(std::shared_ptr<const Picture> p) {
        std::lock_guard<std::mutex> g(lock);
        const int32_t id = p->id(0);
        std::erase_if(last, [&](auto& o) { return o->id(0) == id; });
        std::erase_if(all, [](auto& o) { return o.second.expired(); });
        all[id] = p;
        last.push_back(std::move(p));
        int n = 0;
        for (auto& o : last) n += o->size();
        for (; n > LIMIT && last.size() > 1; last.pop_front()) n -= last.front()->size();
    }

    std::shared_ptr<const Picture> find(int32_t id) { // of its first token
        std::lock_guard<std::mutex> g(lock);
        const auto i = all.find(id);
        auto p = i == all.end() ? nullptr : i->second.lock();
        for (auto o = last.begin(); o != last.end(); o++)
            if (*o == p) {
                last.splice(last.end(), last, o);
                break;
            }
        return p;
    }

private:
    std::mutex lock;
    std::map<int32_t, std::weak_ptr<const Picture>> all;
    std::list<std::shared_ptr<const Picture>> last; // the one that was used last is at the end
};

// The pictures of a conversation.
struct Spot {
    int first, start; // the place of its first token, and the position there
    std::shared_ptr<const Picture> picture;
};

struct Sights {
    std::vector<Spot> spot; // in order
    int seen = 0;           // so many tokens have been looked at

    // The last one that begins at this place or before it.
    const Spot* before(int at) const {
        size_t i = spot.size();
        while (i && spot[i - 1].first > at) i--;
        return i ? &spot[i - 1] : nullptr;
    }

    // Time, row and column of a token.
    std::array<int, 3> where(int at) const {
        const Spot* const s = before(at);
        if (!s) return {at, at, at};
        const int k = at - s->first, c = s->picture->columns;
        if (k < s->picture->size()) return {s->start, s->start + k / c, s->start + k % c};
        const int p = s->start + std::max(s->picture->rows, c) + k - s->picture->size();
        return {p, p, p};
    }

    // The vector of a token, null if it does not belong to a picture.
    const float16_t* vector(int at, size_t dim) const {
        const Spot* const s = before(at);
        return s && at < s->first + s->picture->size() ? s->picture->vector.get() + size_t(at - s->first) * dim : nullptr;
    }

    // Finds the pictures among the tokens that are new. False: there is one that nobody has shown, or it is not whole.
    template <class T> bool look(const std::vector<T>& token, Gallery& g) {
        for (; seen < int(token.size()); seen++) {
            const T id = token[size_t(seen)];
            if (spot.empty() || seen >= spot.back().first + spot.back().picture->size()) {
                if (id >= 0) continue;
                auto p = g.find(int32_t(id));
                if (!p) return false;
                spot.push_back({seen, where(seen)[0], std::move(p)});
            }
            if (id != spot.back().picture->id(seen - spot.back().first)) return false;
        }
        return true;
    }

    // Only so many tokens are left.
    void cut(int n) {
        while (!spot.empty() && spot.back().first >= n) spot.pop_back();
        seen = std::min(seen, n);
    }
};
} // namespace zd
