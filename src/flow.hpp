// What a conversation keeps with a hybrid model, files of kind 4.
//
// Most layers have a recurrence. Every value head of it has a matrix of 128 x 128 numbers that all tokens change, in half
// precision. This state is the one before a position that is a multiple of 32. What the tokens since then add to it is
// kept token by token and is only added up when 32 of them are complete. So the result for a token does not depend on
// how a text is divided into passes, and the last tokens can be taken back.
//
// The other layers have an attention with keys and values as bytes, and one more key for every group of 4 tokens, with
// which the tokens of long texts find the groups that they read. These records of 32 tokens never change after they are
// full. Copies of a conversation share them, and the states. The keys of the groups lie apart from them, those of a layer one after
// the other, so that a search goes through the memory in order. Of a long conversation they stay there, while the oldest records go to
// a file, see attic.hpp. So do the scales of the bytes: without them a part of a record is exactly one page.
//
// An older state cannot be computed from a newer one. So the last states before the ends of two prompts are kept, too.
#pragma once
#include "attic.hpp"
#include "quads.hpp"
#include <algorithm>

namespace zd {
// Bytes where the numbers of a layer lie: in the file of a reading for 32 tokens, in a state, and among what the last tokens add.
struct FlowPlace {
    bool looks;                 // an attention
    int look;                   // the how manieth one
    size_t key, value, index;   // file: [heads][32 rows], rows of the index
    size_t state, last;         // state: [value heads][128][128], the inputs of the last 3 tokens
    size_t near, add, sum, raw; // [key heads][32][128], [value heads][32][128], [value heads][32] floats, [8] inputs
};

struct FlowShape : HistoryShape {
    // KEEP: tokens before a token that a convolution reads, GRAMS: the same for the n-grams. RING, LONG: so many are
    // kept, a power of two. GROUP: tokens of an entry of the index
    static constexpr int UNIT = 128, KEEP = 3, GRAMS = 9, RING = 8, LONG = 16, GROUP = 4;
    // Tokens and leaves of a block of the index, see Leaf.
    static constexpr int SPAN = Attic::SPAN, LEAVES = SPAN / GROUP / Leaf::KEYS;
    static_assert(Leaf::DIMS == UNIT);
    std::vector<FlowPlace> layer;
    std::unique_ptr<Attic> attic;          // if there is an attention
    int some = 1, few = R;                 // parts that a layer has of a record, and tokens of a part
    size_t sheet = 0, scales = 0;          // bytes of a block of the index, and where the scales begin in it
    int keys, values, wide, kv, head, dim; // heads of a recurrence, inputs of its convolution; those of an attention;
                                           // numbers of the four branches
    size_t state = 0, open = 0;            // bytes
    bool grams, flows = false;             // a layer has n-grams, a recurrence
    size_t words = 0, recent = 0;          // where state and open have the inputs of their convolution

    FlowShape(const zd_model& m, int threads)
        : keys(m.hy.keys), values(m.hy.keys * m.hy.twins), wide((2 * keys + values) * UNIT), kv(int(m.h.kv)), head(m.hd),
          dim(4 * int(m.h.dim)) {
        const auto take = [](size_t& at, size_t n) { return std::exchange(at, at + (n + 63) / 64 * 64); };
        constexpr size_t half = sizeof(float16_t);
        int looks = 0;
        for (const HybridLayer& l : m.hybrid) {
            FlowPlace p{};
            p.looks = l.looks;
            p.look = looks;
            looks += l.looks;
            if (l.looks) {
                p.key = take(bytes, size_t(kv) * rows_size(R, head));
                p.value = take(bytes, size_t(kv) * rows_size(R, head));
                p.index = take(bytes, rows_size(R / GROUP, UNIT));
                p.raw = take(open, size_t(RING * UNIT) * half);
            } else {
                p.state = take(state, size_t(values * UNIT * UNIT) * half);
                p.last = take(state, size_t(KEEP * wide) * half);
                p.near = take(open, size_t(keys * R * UNIT) * half);
                p.add = take(open, size_t(values * R * UNIT) * half);
                p.sum = take(open, size_t(values * R) * 4);
                p.raw = take(open, size_t(RING * wide) * half);
            }
            layer.push_back(p);
        }
        grams = m.hy.grams > 0;
        for (const FlowPlace& p : layer) flows |= !p.looks;
        if (grams) {
            words = take(state, size_t(GRAMS * dim) * half);
            recent = take(open, size_t(LONG * dim) * half);
        }
        if (looks) {
            const auto part = [&] { return 2 * size_t(kv * head * few); };
            while (part() > size_t(PAGE) && few > GROUP) few /= 2;
            some = R / few;
            attic = std::make_unique<Attic>(whole_pages(part()), some, looks, m.hy.reach + 1, threads);
            scales = sizeof(Leaf) * size_t(LEAVES * looks);
            sheet = whole_pages(scales + size_t(2 * kv * looks) * SPAN * 4);
        }
        bytes = whole_pages(std::max<size_t>(bytes, 1));
        state = whole_pages(std::max<size_t>(state, 1));
        open = whole_pages(std::max<size_t>(open, 1));
    }

    std::unique_ptr<History> make() const override;

    // The index, the state, one that is being made, and those of two prompts. Records can be in a file, but not the last ones.
    size_t room(int tokens) const override {
        return (attic ? attic->room(size_t(tokens / R + 1)) : 0) + size_t(tokens / SPAN + 1) * sheet + 4 * state + open;
    }
    size_t state_bytes() const override { return state; }
    void files(const std::string& folder) override {
        if (attic) attic->folder = folder;
    }
};

struct Flow : History {
    using Shape = FlowShape;

    struct State {
        int at = 0; // it is the one before this position
        Shared data;

        uint8_t* p() const { return data->data.p; }
    };

    const Shape* shape;
    std::vector<std::shared_ptr<Record>> block; // 32 tokens in the layers with an attention: [layers][some][keys, values][heads][few]
    std::vector<Shared> sheet;                  // 1024 tokens in them: [layers][LEAVES] of the index, [layers][keys, values][heads][1024] scales
    std::vector<Attic::Kept> kept;              // the first pieces of 1024 tokens that are in a file, records and index
    std::shared_ptr<Spool> file;                // where the next ones go
    int gone = 0;                               // so many of them have no record in memory
    std::vector<State> mark;   // of the ends of prompts, in order
    State state;               // at <= done <= at + 32
    Shared open;               // what the tokens from state.at on add, and the last inputs of the convolutions
    bool stale = true;         // these inputs must come from the state
    int reach = 0;             // the longest text that has written its last inputs there, up to the last cut
    enum { WHOLE, OPEN, ALL } lost = WHOLE; // what a pass that has failed has overwritten

    explicit Flow(const Shape* s) : shape(s) {}

    size_t bytes() const override {
        return (shape->attic ? here() * shape->attic->body : 0) + sheet.size() * shape->sheet + (mark.size() + bool(state.data)) * shape->state + (open ? shape->open : 0);
    }
    size_t filed() const override { return shape->attic ? (block.size() - here()) * shape->attic->body : 0; }
    void apart() override { file = nullptr; }
    size_t here() const { // records in memory
        size_t n = 0;
        for (size_t b = size_t(gone) * Attic::EACH; b < block.size(); b++) n += bool(block[b]->here);
        return n;
    }

    void follow(const History& other) override { *this = static_cast<const Flow&>(other); }

    static Shared own(const Shared& from, size_t bytes, Store* store) {
        Shared to = std::make_shared<Block>(bytes, store);
        std::memcpy(to->data.p, from->data.p, bytes);
        return to;
    }

    std::shared_ptr<Record> fresh(Store* store) const {
        auto r = std::make_shared<Record>();
        r->here = std::make_unique<Block>(shape->attic->body, store);
        return r;
    }

    // Room for the records and the index of the tokens before n.
    void grow(int n, Store* store) override {
        if (!shape->attic) return;
        while (int(block.size()) * R < n) block.push_back(fresh(store));
        while (int(sheet.size()) * Shape::SPAN < n) sheet.push_back(std::make_shared<Block>(shape->sheet, store));
    }

    // Before a pass that ends with n tokens: room for them.
    void ready(int n, Store* store) {
        // The pass writes into the last block of both, if it is not full.
        if (done % R && shape->attic && (block[size_t(done / R)].use_count() > 1 || block[size_t(done / R)]->file)) {
            auto to = fresh(store);
            const Record& from = *block[size_t(done / R)];
            from.here ? void(std::memcpy(to->here->data.p, from.here->data.p, shape->attic->body)) : shape->attic->copy(from, to->here->data.p);
            block[size_t(done / R)] = std::move(to);
            gone = std::min(gone, done / Shape::SPAN);
        }
        if (done % Shape::SPAN && shape->attic && sheet[size_t(done / Shape::SPAN)].use_count() > 1)
            sheet[size_t(done / Shape::SPAN)] = own(sheet[size_t(done / Shape::SPAN)], shape->sheet, store);
        grow(n, store);
        if (!state.data) {
            state = {0, std::make_shared<Block>(shape->state, store)}; // zeros
            stale = true;
        }
        if (!open)
            open = std::make_shared<Block>(shape->open, store);
        else if (open.use_count() > 1)
            open = own(open, shape->open, store);
        if (!stale) return;
        for (const FlowPlace& p : shape->layer)
            for (int i = 0; i < Shape::KEEP && !p.looks; i++)
                std::memcpy(raw(p, state.at - Shape::KEEP + i), last(p, state.p(), i), size_t(shape->wide) * 2);
        for (int i = 0; i < Shape::GRAMS && shape->grams; i++)
            std::memcpy(gram(state.at - Shape::GRAMS + i), words(state.p(), i), size_t(shape->dim) * 2);
        stale = false;
    }

    // The last inputs of the convolutions are still those before the token n. A scout has no layer that needs the state.
    bool near_end(int n) const {
        return lost == WHOLE && (n >= state.at || !shape->flows) && n >= std::max(reach, done) - (Shape::RING - Shape::KEEP);
    }

    int left(int n) const override {
        if (lost == WHOLE && n >= done) return done;
        if (near_end(n)) return n;
        if (lost != ALL && n >= state.at) return state.at;
        const auto m = std::find_if(mark.rbegin(), mark.rend(), [&](const State& i) { return i.at <= n; });
        return m == mark.rend() ? 0 : m->at;
    }

    void cut(int n) override {
        token.resize(size_t(n));
        sights.cut(n);
        reach = std::max(reach, done);
        if (n >= done && lost == WHOLE) return;
        if (near_end(n))
            done = n;
        else {
            if (lost == ALL || n < state.at) {
                while (!mark.empty() && mark.back().at > n) mark.pop_back();
                state = mark.empty() ? State{} : mark.back();
            }
            reach = done = state.at;
            stale = true;
        }
        lost = WHOLE;
        if (!shape->attic) return;
        block.resize(size_t((done + R - 1) / R));
        sheet.resize(size_t((done + Shape::SPAN - 1) / Shape::SPAN));
        kept.resize(std::min(kept.size(), size_t(done / Shape::SPAN)));
        gone = std::min(gone, done / Shape::SPAN);
    }

    // After a pass: the oldest records are only in the file if there are too many. The last 1024 tokens stay.
    void thin(Store* store, Pool& pool) override {
        if (!store || !shape->attic) return;
        Attic& attic = *shape->attic;
        size_t now = here();
        if (now * attic.body <= attic.hold(*store, attic.any()) || !attic.open(*store)) return;
        const size_t most = attic.hold(*store, true) / attic.body;
        int next = gone;
        for (; now > most && (next + 2) * Shape::SPAN <= done; next++)
            for (size_t b = size_t(next) * Attic::EACH; b < size_t(next + 1) * Attic::EACH; b++) now -= bool(block[b]->here);
        if (store_away(next, pool)) {
            for (size_t b = size_t(gone) * Attic::EACH; b < size_t(next) * Attic::EACH; b++)
                if (block[b]->here) attic.move(*block[b]);
            gone = next;
        }
        attic.rest();
    }

    // The first pieces of 1024 tokens go to the file, too. False: there is no room.
    bool store_away(int pieces, Pool& pool) {
        std::vector<Attic::Piece> next;
        for (size_t i = kept.size(); i < size_t(pieces); i++) next.push_back({&block[i * Attic::EACH], sheet[i]->data.p, shape->sheet});
        if (next.empty()) return true;
        // After many cuts much in this file may be what nobody needs any more.
        if (file && file->end > 2 * int64_t(size_t(done / R) * shape->attic->body) + (int64_t(1) << 30)) file = nullptr;
        const auto o = shape->attic->put(next, file, pool);
        kept.insert(kept.end(), o.begin(), o.end());
        return !o.empty();
    }

    // For each piece one Place for the index, then one for every record, with the checksums of its parts.
    struct Place {
        int64_t at;
        int32_t file;
        uint32_t sum;
    };

    Elsewhere elsewhere(int n, Store* store, Pool& pool) override {
        Elsewhere o;
        const size_t pieces = size_t(std::min(n, done) / Shape::SPAN);
        if (!store || !shape->attic || !pieces || !shape->attic->open(*store)) return o;
        const bool there = store_away(int(pieces), pool);
        shape->attic->rest();
        if (!there) return o;
        const auto put = [&](const void* p, size_t size) { o.place.insert(o.place.end(), static_cast<const uint8_t*>(p), static_cast<const uint8_t*>(p) + size); };
        const auto place = [&](const std::shared_ptr<Spool>& f, int64_t at, uint32_t sum) {
            size_t i = size_t(std::find(o.file.begin(), o.file.end(), f) - o.file.begin());
            if (i == o.file.size()) o.file.push_back(f);
            const Place p{at, int32_t(i), sum};
            put(&p, sizeof p);
        };
        for (size_t i = 0; i < pieces; i++) {
            place(kept[i].file, kept[i].at, kept[i].sum);
            for (size_t b = i * Attic::EACH; b < (i + 1) * Attic::EACH; b++) {
                place(block[b]->file, block[b]->at, 0);
                put(block[b]->sum.data(), block[b]->sum.size() * 4);
            }
        }
        // Somebody may have removed a file. Then nothing is elsewhere, and all records come into the file of the text: places without
        // tokens would leave a gap there, and nobody could read it.
        if (!std::all_of(o.file.begin(), o.file.end(), [](const auto& f) { return f->named(); })) return {};
        o.tokens = int(pieces) * Shape::SPAN;
        return o;
    }

    void begin(const Elsewhere& from, Store* store, Pool& pool) override {
        if (!from.tokens) return;
        need(shape->attic && store && shape->attic->open(*store), NO_ROOM);
        Attic& attic = *shape->attic;
        const size_t all = size_t(std::min(from.tokens, done) / R), pieces = (all + Attic::EACH - 1) / Attic::EACH, whole = all / Attic::EACH;
        // As many of the last records as may stay come to memory.
        size_t most = attic.hold(*store, attic.any()) / attic.body;
        if (all > most) most = attic.hold(*store, true) / attic.body;
        gone = all > most ? int(std::min(whole, (all - most + Attic::EACH - 1) / Attic::EACH)) : 0;
        size_t at = 0;
        const auto take = [&](void* to, size_t size) {
            need(at + size <= from.place.size(), "damaged");
            std::memcpy(to, from.place.data() + std::exchange(at, at + size), size);
        };
        const auto place = [&] {
            Place p;
            take(&p, sizeof p);
            need(p.file >= 0 && size_t(p.file) < from.file.size() && p.at >= 0 && p.at % PAGE == 0, "damaged");
            return p;
        };
        std::vector<Attic::Load> load;
        for (size_t i = 0; i < pieces; i++) {
            const Place p = place();
            sheet.push_back(std::make_shared<Block>(shape->sheet, store));
            load.push_back({from.file[size_t(p.file)].get(), p.at, shape->sheet, sheet[i]->data.p, p.sum});
            if (i < whole) kept.push_back({from.file[size_t(p.file)], p.at, p.sum});
            for (size_t b = 0; b < Attic::EACH; b++) {
                const Place q = place();
                std::vector<uint32_t> sum(size_t(attic.layers * attic.some));
                take(sum.data(), sum.size() * 4);
                if (block.size() == all) continue;
                auto r = int(i) < gone ? std::make_shared<Record>() : fresh(store);
                r->file = from.file[size_t(q.file)];
                r->at = q.at;
                r->sum = std::move(sum);
                r->here ? attic.whole(*r, r->here->data.p, load) : attic.move(*r);
                block.push_back(std::move(r));
            }
        }
        need(attic.bring(load, pool), "damaged");
        attic.rest();
    }

    // The state after the next token must be the last one that the pass makes.
    int back() const override {
        return int(token.size()) > done ? 0 : std::min(Shape::RING - Shape::KEEP, R - (done + 1) % R);
    }

    std::vector<int> places(int n) const override {
        std::vector<int> v;
        for (const State& s : mark)
            if (s.at && s.at <= std::min(n, done)) v.push_back(s.at);
        if (lost != ALL && state.data && state.at > (v.empty() ? 0 : v.back()) && state.at <= std::min(n, done)) v.push_back(state.at);
        return v;
    }
    uint8_t* state_at(int place) override {
        for (const State& s : mark)
            if (s.at == place) return s.p();
        return state.p();
    }
    void save(int number, uint8_t* to) override {
        if (!shape->attic) return;
        const Record& r = *block[size_t(number)];
        std::vector<uint8_t> own;
        const uint8_t* from = r.here ? r.here->data.p : nullptr;
        if (!from) {
            own.resize(shape->attic->body);
            shape->attic->copy(r, own.data());
            from = own.data();
        }
        for (const FlowPlace& p : shape->layer) {
            if (!p.looks) continue;
            image(p, number, const_cast<uint8_t*>(from), to, [](uint8_t* memory, uint8_t* there, size_t n) { std::memcpy(there, memory, n); });
            const Bytes x = rows_at(to + p.index, R / Shape::GROUP, Shape::UNIT);
            for (int i = 0, g = number * R / Shape::GROUP; i < R / Shape::GROUP; i++, g++) x.scale[i] = leaf(p, g / Leaf::KEYS).get(g % Leaf::KEYS, x.row(i));
        }
    }
    void load(int number, const uint8_t* from) override {
        if (!shape->attic) return;
        uint8_t *const to = block[size_t(number)]->here->data.p, *const text = const_cast<uint8_t*>(from);
        for (const FlowPlace& p : shape->layer) {
            if (!p.looks) continue;
            image(p, number, to, text, [](uint8_t* own, uint8_t* there, size_t n) { std::memcpy(own, there, n); });
            const Bytes x = rows_at(text + p.index, R / Shape::GROUP, Shape::UNIT);
            for (int i = 0, g = number * R / Shape::GROUP; i < R / Shape::GROUP; i++, g++) leaf(p, g / Leaf::KEYS).put(g % Leaf::KEYS, x.row(i), x.scale[i]);
        }
    }
    // The keys and values of a record in memory, and as they are in the file of a text.
    template <class Fn> void image(const FlowPlace& p, int number, uint8_t* own, uint8_t* there, Fn&& copy) const {
        const size_t rows = size_t(shape->few) * size_t(shape->head);
        for (int which = 0; which < 2; which++)
            for (int g = 0; g < shape->kv; g++) {
                const Bytes x = rows_at(there + (which ? p.value : p.key) + size_t(g) * rows_size(R, shape->head), R, shape->head);
                for (int h = 0; h < shape->some; h++)
                    copy(reinterpret_cast<uint8_t*>(row(own + size_t(p.look * shape->some + h) * shape->attic->part, which, g, 0)),
                         reinterpret_cast<uint8_t*>(x.x) + size_t(h) * rows, rows);
                copy(reinterpret_cast<uint8_t*>(scale(p, which, g, number * R)), reinterpret_cast<uint8_t*>(x.scale), size_t(R) * 4);
            }
    }

    void begin(int place, const int32_t* text, Store* store) override {
        token.assign(text, text + place);
        sights = {};
        block.clear();
        sheet.clear();
        kept.clear();
        file = nullptr;
        gone = 0;
        state = {place, std::make_shared<Block>(shape->state, store)};
        mark = {state};
        open = nullptr;
        reach = done = place;
        stale = true;
        lost = WHOLE;
    }

    // The last two stay.
    void add(const State& s) {
        if (!mark.empty() && mark.back().at >= s.at) return;
        shrink();
        mark.push_back(s);
    }

    // Makes place for another one.
    void shrink() {
        if (mark.size() > 1) mark.erase(mark.begin());
    }

    // The part of a layer in memory that has the i-th `few` tokens, and the keys (0) or values (1) of a head for a token in it.
    uint8_t* part(const FlowPlace& p, int i) const {
        return block[size_t(i / shape->some)]->here->data.p + size_t(p.look * shape->some + i % shape->some) * shape->attic->part;
    }
    int8_t* row(const uint8_t* part, int which, int g, int pos) const {
        return reinterpret_cast<int8_t*>(const_cast<uint8_t*>(part)) + size_t((which * shape->kv + g) * shape->few + pos % shape->few) * size_t(shape->head);
    }
    // Their scale, with those of the next tokens after it.
    float* scale(const FlowPlace& p, int which, int g, int pos) const {
        return reinterpret_cast<float*>(sheet[size_t(pos / Shape::SPAN)]->data.p + shape->scales) +
               ((p.look * 2 + which) * shape->kv + g) * Shape::SPAN + pos % Shape::SPAN;
    }
    // The keys of the groups from 32 * i on.
    Leaf& leaf(const FlowPlace& p, int i) const {
        return reinterpret_cast<Leaf*>(sheet[size_t(i / Shape::LEAVES)]->data.p)[p.look * Shape::LEAVES + i % Shape::LEAVES];
    }

    // The matrix of a value head in a state, and the inputs of the convolution for the i-th of the three tokens before it.
    static float16_t* matrix(const FlowPlace& p, uint8_t* s, int h) {
        return reinterpret_cast<float16_t*>(s + p.state) + size_t(h) * Shape::UNIT * Shape::UNIT;
    }
    float16_t* last(const FlowPlace& p, uint8_t* s, int i) const {
        return reinterpret_cast<float16_t*>(s + p.last) + i * shape->wide;
    }
    float16_t* words(uint8_t* s, int i) const { return reinterpret_cast<float16_t*>(s + shape->words) + i * shape->dim; }

    // What the tokens since then add: keys of a key head, new values of a value head [32][128], and the logarithms of
    // how much of the state is left after each of them.
    float16_t* near(const FlowPlace& p, int j) const { return at<float16_t>(p.near) + size_t(j) * R * Shape::UNIT; }
    float16_t* news(const FlowPlace& p, int h) const { return at<float16_t>(p.add) + size_t(h) * R * Shape::UNIT; }
    float* sums(const FlowPlace& p, int h) const { return at<float>(p.sum) + size_t(h) * R; }
    // The inputs of a convolution, or the numbers for the index, for one of the last tokens.
    float16_t* raw(const FlowPlace& p, int t) const {
        return at<float16_t>(p.raw) + (t & (Shape::RING - 1)) * (p.looks ? Shape::UNIT : shape->wide);
    }
    float16_t* gram(int t) const { return at<float16_t>(shape->recent) + (t & (Shape::LONG - 1)) * shape->dim; }

private:
    template <class T> T* at(size_t offset) const { return reinterpret_cast<T*>(open->data.p + offset); }
};

inline std::unique_ptr<History> FlowShape::make() const { return std::make_unique<Flow>(this); }
} // namespace zd
