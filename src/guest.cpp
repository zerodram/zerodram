// See guest.hpp.
#include "guest.hpp"
#include "cache.hpp"
#include "experts.hpp"
#include "json.hpp"
#include "sha.hpp"
#include <atomic>
#include <chrono>
#include <cmath>
#include <cstdio>
#include <exception>
#include <limits>
#include <string_view>
#include <sys/stat.h>
#include <thread>
#include <unordered_map>

namespace zd {
namespace {
constexpr uint32_t FLOATS = 0; // the number of ordinary ones in such a file
constexpr const char *SHORT = "this GGUF file is damaged or not complete", *ODD = "this GGUF file has weights of an unexpected shape";

[[noreturn]] void refuse(const std::string& s) { fail(s.c_str()); }

// f(first, end) on several threads.
template <class Fn> void spread(int64_t n, int64_t step, Fn&& f) {
    const int64_t parts = (n + step - 1) / step;
    const int count = int(std::min<int64_t>(parts, std::clamp(int(std::thread::hardware_concurrency()), 1, 8)));
    std::atomic<int64_t> next{0};
    std::exception_ptr error;
    std::mutex lock;
    const auto work = [&] {
        try {
            for (int64_t i; (i = next.fetch_add(1)) < parts;) f(i * step, std::min(n, (i + 1) * step));
        } catch (...) {
            std::lock_guard<std::mutex> g(lock);
            error = std::current_exception();
        }
    };
    std::vector<std::thread> thread;
    for (int i = 1; i < count; i++) thread.emplace_back(work);
    work();
    for (auto& t : thread) t.join();
    if (error) std::rethrow_exception(error);
}

struct Reader {
    const uint8_t *p, *end;

    const uint8_t* take(uint64_t n) {
        need(n <= uint64_t(end - p), SHORT);
        return std::exchange(p, p + n);
    }

    template <class T> T one() {
        T v;
        std::memcpy(&v, take(sizeof v), sizeof v);
        return v;
    }

    std::string_view text() {
        const uint64_t n = one<uint64_t>();
        return {reinterpret_cast<const char*>(take(n)), size_t(n)};
    }
};

// The description at the start of the files of a model.
class Gguf {
public:
    enum Type : uint32_t { U8, I8, U16, I16, U32, I32, F32, BOOL, STRING, ARRAY, U64, I64, F64, NONE };

    struct Value {
        uint32_t type = NONE, item = NONE; // item, count: of an array
        uint64_t count = 0;
        const uint8_t *at = nullptr, *end = nullptr;
    };

    struct Tensor {
        uint32_t type = 0;
        int dims = 0, file = 0;
        int64_t size[4] = {1, 1, 1, 1}; // numbers of a strip, strips, ..
        const Blocks* kind = nullptr;   // null: not known here
        const uint8_t* at = nullptr;
        int64_t from = 0; // in its file
        size_t strip = 0;

        int64_t rows() const { return size[1] * size[2] * size[3]; }
        size_t bytes() const { return size_t(rows()) * strip; }
    };

    // Returns where the weights begin.
    int64_t add(const uint8_t* p, int64_t bytes, int file) {
        static constexpr int WIDE[] = {1, 1, 2, 2, 4, 4, 4, 1, 0, 0, 8, 8, 8};
        Reader r{p, p + bytes};
        r.take(4);
        const uint32_t version = r.one<uint32_t>();
        need(version == 2 || version == 3, "this GGUF file has another version, only 2 and 3 are known");
        const uint64_t tensors = r.one<uint64_t>(), values = r.one<uint64_t>();
        need(tensors < 1 << 20 && values < 1 << 20, SHORT);
        int64_t align = 32;
        for (uint64_t i = 0; i < values; i++) {
            const std::string_view key = r.text();
            Value v;
            v.type = r.one<uint32_t>();
            v.at = r.p;
            const auto pass = [&](uint32_t type, uint64_t count) {
                need(type < NONE && type != ARRAY, SHORT);
                if (type != STRING) {
                    need(count <= uint64_t(r.end - r.p), SHORT);
                    r.take(count * uint64_t(WIDE[type]));
                } else
                    for (uint64_t j = 0; j < count; j++) r.text();
            };
            if (v.type == ARRAY) {
                v.item = r.one<uint32_t>();
                v.count = r.one<uint64_t>();
                v.at = r.p;
                pass(v.item, v.count);
            } else
                pass(v.type, 1);
            v.end = r.p;
            if (key == "general.alignment") {
                const double x = number(v);
                need(x >= 8 && x <= 1 << 16, SHORT);
                align = int64_t(x);
            }
            if (!file || key.substr(0, 6) == "split.") value.insert_or_assign(std::string(key), v);
        }
        need(align % 8 == 0, SHORT);
        std::vector<Tensor*> mine;
        for (uint64_t i = 0; i < tensors; i++) {
            const std::string name(r.text());
            Tensor t;
            t.dims = int(std::min<uint32_t>(r.one<uint32_t>(), 5));
            need(t.dims >= 1 && t.dims <= 4, SHORT);
            int64_t all = 1;
            for (int d = 0; d < t.dims; d++) {
                const uint64_t n = r.one<uint64_t>();
                need(n > 0 && n < uint64_t(1) << 40 && all <= (int64_t(1) << 44) / int64_t(n), SHORT);
                t.size[d] = int64_t(n);
                all *= t.size[d];
            }
            t.type = r.one<uint32_t>();
            const uint64_t from = r.one<uint64_t>();
            need(from < uint64_t(1) << 50 && from % uint64_t(align) == 0, SHORT);
            t.from = int64_t(from);
            t.file = file;
            t.kind = blocks(t.type);
            const auto [it, fresh] = tensor.emplace(name, t);
            need(fresh, SHORT);
            mine.push_back(&it->second);
        }
        const int64_t data = (r.p - p + align - 1) / align * align;
        for (Tensor* t : mine) {
            t->from += data;
            need(t->from <= bytes, SHORT);
            t->at = p + t->from;
            if (!t->kind) continue;
            need(t->size[0] % t->kind->count == 0, ODD);
            t->strip = t->kind->strip(size_t(t->size[0]));
            need(int64_t(t->bytes()) <= bytes - t->from, SHORT);
        }
        return data;
    }

    const Value* find(const std::string& key) const {
        const auto i = value.find(key);
        return i == value.end() ? nullptr : &i->second;
    }

    static double number(const Value& v) {
        const auto as = [&](auto x) {
            std::memcpy(&x, v.at, sizeof x);
            return double(x);
        };
        switch (v.type) {
        case U8: case BOOL: return as(uint8_t());
        case I8: return as(int8_t());
        case U16: return as(uint16_t());
        case I16: return as(int16_t());
        case U32: return as(uint32_t());
        case I32: return as(int32_t());
        case U64: return as(uint64_t());
        case I64: return as(int64_t());
        case F32: return as(float());
        case F64: return as(double());
        default: fail(SHORT);
        }
    }

    // A number of the model. usual: if the file does not say it. NaN: it must.
    double real(const std::string& key, double usual = NAN) const {
        const Value* v = find(key);
        if (!v && std::isnan(usual)) refuse("this GGUF file does not say " + key);
        const double x = v ? number(*v) : usual;
        need(std::isfinite(x), SHORT);
        return x;
    }

    int64_t whole(const std::string& key, double usual = NAN) const {
        const double x = real(key, usual);
        need(x >= 0 && x < 1e15 && x == std::floor(x), SHORT);
        return int64_t(x);
    }

    std::string_view word(const std::string& key) const {
        const Value* v = find(key);
        if (!v || v->type != STRING) return {};
        return Reader{v->at, v->end}.text();
    }

    std::vector<std::string_view> words(const std::string& key) const {
        std::vector<std::string_view> o;
        const Value* v = find(key);
        if (!v || v->type != ARRAY || v->item != STRING) return o;
        o.reserve(size_t(v->count));
        Reader r{v->at, v->end};
        for (uint64_t i = 0; i < v->count; i++) o.push_back(r.text());
        return o;
    }

    const Tensor* part(const std::string& name) const {
        const auto i = tensor.find(name);
        return i == tensor.end() ? nullptr : &i->second;
    }

    // One that must be there, with this shape.
    const Tensor& need_part(const std::string& name, int64_t a, int64_t b = 1, int64_t c = 1) const {
        const Tensor* t = part(name);
        if (!t) refuse("this GGUF file has no weights with the name " + name);
        if (!t->kind) refuse("this GGUF file has weights of a kind that is not known here yet: number " + std::to_string(t->type) + ", for " + name);
        if (t->size[0] != a || t->size[1] != b || t->size[2] != c || t->size[3] != 1) refuse(ODD + std::string(": ") + name);
        return *t;
    }

private:
    std::unordered_map<std::string, Value> value;
    std::unordered_map<std::string, Tensor> tensor;
};

// The vocabulary. The bytes of a token are written as characters: the printable ones stand for themselves, the others are those from 256 on.
int byte_of(uint32_t c) {
    static const auto all = [] {
        std::array<int16_t, 324> t;
        t.fill(-1);
        for (int b = 0, next = 256; b < 256; b++) t[size_t((b > 32 && b < 127) || (b > 160 && b < 173) || b > 173 ? b : next++)] = int16_t(b);
        return t;
    }();
    return c < all.size() ? all[c] : -1;
}

// False: other characters.
bool plain(std::string_view s, std::string& to) {
    to.clear();
    for (size_t i = 0; i < s.size(); i++) {
        uint32_t c = uint8_t(s[i]);
        if (c >= 128) {
            if (c < 0xC2 || c >= 0xE0 || i + 1 == s.size() || (uint8_t(s[i + 1]) & 0xC0) != 0x80) return false;
            c = (c & 31) << 6 | (uint8_t(s[++i]) & 63);
        }
        const int b = byte_of(c);
        if (b < 0) return false;
        to.push_back(char(b));
    }
    return !to.empty();
}

using Words = std::unordered_map<std::string_view, uint32_t>;
constexpr uint32_t NOTHING = 0xFFFFFFFF;

uint32_t place(const Words& w, std::string_view s) {
    const auto i = w.find(s);
    return i == w.end() ? NOTHING : i->second;
}

// Every pair of tokens whose bytes are a token can become it, that with the smallest number first. Is this what comes out when a word begins as bytes?
bool made(const Words& number, std::string_view word) {
    std::vector<uint32_t> at(word.size() + 1); // where the parts begin
    for (size_t i = 0; i <= word.size(); i++) at[i] = uint32_t(i);
    while (at.size() > 2) {
        uint32_t best = NOTHING;
        size_t where = 0;
        for (size_t i = 0; i + 2 < at.size(); i++)
            if (const uint32_t n = place(number, word.substr(at[i], at[i + 2] - at[i])); n < best) best = n, where = i;
        if (best == NOTHING) return false;
        at.erase(at.begin() + ptrdiff_t(where) + 1);
    }
    return true;
}

template <class T> void put(std::vector<uint8_t>& to, const T* p, size_t n) {
    const uint8_t* b = reinterpret_cast<const uint8_t*>(p);
    to.insert(to.end(), b, b + n * sizeof(T));
}

void put(std::vector<uint8_t>& to, std::string_view s, bool spoken = false) {
    need(s.size() < 1 << 15, SHORT);
    const uint16_t n = uint16_t(s.size() | size_t(spoken) << 15);
    put(to, &n, 1);
    put(to, s.data(), s.size());
}

// The texts around the messages of a chat, see NamedFile, and the default system message at the end.
std::vector<std::string> frames(const Gguf& f, bool harmony, const std::vector<std::string>& names) {
    const std::string chat(f.word("tokenizer.chat_template"));
    if (harmony) {
        const auto first = [](const char* much) {
            return "<|start|>system<|message|>You are ChatGPT, a large language model trained by OpenAI.\nKnowledge cutoff: 2024-06\n\nReasoning: " +
                   std::string(much) + "\n\n# Valid channels: analysis, commentary, final. Channel must be included for every message.<|end|>";
        };
        const std::string answer = "<|start|>assistant<|channel|>final<|message|>";
        return {first("low"), "<|start|>developer<|message|># Instructions\n\n", "\n\n<|end|>", "<|start|>user<|message|>", "<|end|>", answer, "<|end|>",
                answer, "<|start|>assistant<|channel|>analysis<|message|>", first("medium"), ""};
    }
    const auto has = [&](std::string_view s) { return chat.find(s) != std::string::npos; };
    const auto named = [&](std::string_view s) { return std::find(names.begin(), names.end(), s) != names.end(); };
    need(named("<|im_start|>") && named("<|im_end|>") && (chat.empty() || has("<|im_start|>")), "the chat of this GGUF file has a form that is not known here yet");
    const std::string end = "<|im_end|>\n", answer = "<|im_start|>assistant\n", deep = answer + "<think>\n";
    std::vector<std::string> o = {"", "<|im_start|>system\n", end, "<|im_start|>user\n", end, answer, end, answer, "", ""};
    if (has("<think>") && named("<think>") && named("</think>")) {
        if (has("enable_thinking")) { // it leaves the choice
            o[7] = answer + "<think>\n\n</think>\n\n";
            o[8] = deep;
        } else if (has("assistant\\n<think>") || has("assistant\n<think>"))
            o[7] = deep; // it always thinks
    }
    return o;
}

// The section that Text::open reads, see NamedFile. vocab: tokens that have weights.
std::vector<uint8_t> vocabulary(const Gguf& f, int64_t vocab) {
    const std::string_view model = f.word("tokenizer.ggml.model"), cut = f.word("tokenizer.ggml.pre");
    const bool open = cut == "gpt-4o" || cut == "gpt-oss";
    if (model != "gpt2" || !(open || cut == "qwen2" || cut == "qwen3")) refuse("the words of this GGUF file are of a kind that is not known here yet: " + std::string(model) + ", " + std::string(cut));
    const std::vector<std::string_view> token = f.words("tokenizer.ggml.tokens");
    const Gguf::Value* types = f.find("tokenizer.ggml.token_type");
    const int64_t count = int64_t(token.size());
    need(count > 0 && count <= vocab && types && types->type == Gguf::ARRAY && types->item == Gguf::I32 && types->count == uint64_t(count), SHORT);
    const auto type = [&](int64_t i) {
        int32_t v;
        std::memcpy(&v, types->at + 4 * i, 4);
        return v;
    };
    // Ordinary tokens, then those with a name. At the end there can be numbers that nobody uses.
    enum { NORMAL = 1, CONTROL = 3, UNUSED = 5 };
    int64_t first = 0, last = count;
    while (first < count && type(first) == NORMAL) first++;
    while (last > first && type(last - 1) == UNUSED) last--;
    need(first < last, SHORT);
    std::vector<std::string> word(static_cast<size_t>(first));
    for (size_t i = 0; i < word.size(); i++) {
        need(plain(token[i], word[i]), SHORT);
        need(word[i].size() <= 1 << 10, SHORT); // the longest ones of these vocabularies have 128 letters
    }
    int64_t singles = 0;
    while (singles < first && word[size_t(singles)].size() == 1) singles++;
    need(singles > 0 && singles <= 256, SHORT);
    const int64_t merges = first - singles;
    std::vector<uint32_t> pair(size_t(merges) * 2, NOTHING), others; // others: more pairs that make a token, with its number
    std::vector<uint32_t> whole;                                     // tokens that no pairs make
    if (open) {
        Words number;
        number.reserve(word.size());
        for (size_t i = 0; i < word.size(); i++) number.emplace(word[i], uint32_t(i));
        need(number.size() == word.size(), SHORT);
        std::vector<std::vector<uint32_t>> more(size_t(merges + 1023) / 1024);
        spread(merges, 1024, [&](int64_t from, int64_t to) {
            std::vector<std::pair<uint32_t, uint32_t>> all;
            for (int64_t i = from; i < to; i++) {
                const std::string_view w = word[size_t(singles + i)];
                all.clear();
                for (size_t n = 1; n < w.size(); n++) {
                    const uint32_t a = place(number, w.substr(0, n)), b = a == NOTHING ? a : place(number, w.substr(n));
                    if (b != NOTHING) all.emplace_back(a, b);
                }
                if (all.empty()) continue;
                size_t best = all.size();
                if (made(number, w))
                    for (size_t j = best = 0; j < all.size(); j++)
                        if (std::max(all[j].first, all[j].second) < std::max(all[best].first, all[best].second)) best = j;
                for (size_t j = 0; j < all.size(); j++)
                    if (j == best) {
                        pair[size_t(2 * i)] = all[j].first;
                        pair[size_t(2 * i + 1)] = all[j].second;
                    } else
                        for (const uint32_t v : {all[j].first, all[j].second, uint32_t(singles + i)}) more[size_t(from / 1024)].push_back(v);
            }
        });
        for (const auto& v : more) others.insert(others.end(), v.begin(), v.end());
    } else {
        Words number;
        number.reserve(size_t(first));
        for (int64_t i = 0; i < first; i++) number.emplace(token[size_t(i)], uint32_t(i));
        const std::vector<std::string_view> rule = f.words("tokenizer.ggml.merges");
        need(int64_t(rule.size()) == merges, "the words of this GGUF file are not numbered as expected");
        for (int64_t i = 0; i < merges; i++) {
            const std::string_view s = rule[size_t(i)], w = token[size_t(singles + i)];
            const size_t gap = s.find(' ', 1);
            need(gap != s.npos && w.size() + 1 == s.size() && w.substr(0, gap) == s.substr(0, gap) && w.substr(gap) == s.substr(gap + 1),
                 "the words of this GGUF file are not numbered as expected");
            pair[size_t(2 * i)] = place(number, s.substr(0, gap));
            pair[size_t(2 * i + 1)] = place(number, s.substr(gap + 1));
            need(std::max(pair[size_t(2 * i)], pair[size_t(2 * i + 1)]) < uint32_t(singles + i), SHORT);
        }
    }
    for (int64_t i = 0; i < merges; i++)
        if (pair[size_t(2 * i)] == NOTHING) {
            pair[size_t(2 * i + 1)] = uint32_t(whole.size());
            whole.push_back(uint32_t(singles + i));
        }
    std::vector<std::string> names;
    for (int64_t i = first; i < last; i++) {
        std::string n(token[size_t(i)]);
        if (n.empty() || n.size() >= 1 << 15) n = "<|unknown_" + std::to_string(i) + "|>";
        names.push_back(std::move(n));
    }
    std::vector<uint8_t> o(sizeof(NamedFile));
    for (int64_t i = 0; i < singles; i++) o.push_back(uint8_t(word[size_t(i)][0]));
    o.resize((o.size() + 3) / 4 * 4);
    put(o, pair.data(), pair.size());
    if (open) {
        const uint32_t n = uint32_t(others.size() / 3);
        put(o, &n, 1);
        put(o, others.data(), others.size());
    }
    for (size_t i = 0; i < names.size(); i++) put(o, names[i], type(first + int64_t(i)) != CONTROL);
    for (const std::string& s : frames(f, open, names)) put(o, s);
    for (const uint32_t t : whole) put(o, word[t]);
    need(o.size() < size_t(1) << 30, SHORT);
    const NamedFile head{open ? -3 : -2, int32_t(singles), int32_t(merges), int32_t(first), int32_t(last - first), 0, 0, open ? Text::OPENAI : Text::QWEN, int32_t(o.size())};
    std::memcpy(o.data(), &head, sizeof head);
    return o;
}

// How fast the pairs of numbers of a head turn. Models that were made longer (YaRN) keep those that turn often in the length that they have learned.
std::vector<double> speeds(const Gguf& f, const std::string& own, int d, bool exact, float& sharp) {
    const double theta = f.real(own + "rope.freq_base", 10000), pi = 3.14159265358979323846;
    need(theta > 1 && theta < 1e12, SHORT);
    std::vector<double> v(size_t(d / 2));
    for (int i = 0; i < d / 2; i++) v[size_t(i)] = std::pow(theta, -2. * i / d);
    const std::string_view way = f.word(own + "rope.scaling.type");
    if (way.empty() || way == "none") return v;
    if (way != "yarn") refuse("this GGUF file turns its positions in a way that is not known here yet: " + std::string(way));
    const double factor = f.real(own + "rope.scaling.factor"), length = f.real(own + "rope.scaling.original_context_length"),
                 fast = f.real(own + "rope.scaling.yarn_beta_fast", 32), slow = f.real(own + "rope.scaling.yarn_beta_slow", 1);
    need(factor >= 1 && factor <= 1024 && length >= 1 && fast > 0 && slow > 0, SHORT);
    const auto turns = [&](double x) { return d * std::log(length / (x * 2 * pi)) / (2 * std::log(theta)); };
    double low = turns(fast), high = turns(slow);
    if (!exact) low = std::floor(low), high = std::ceil(high);
    low = std::max(low, 0.);
    high = std::min(high, d - 1.);
    for (int i = 0; i < d / 2; i++) {
        const double part = std::clamp((i - low) / std::max(high - low, .001), 0., 1.);
        v[size_t(i)] *= 1 - part + part / factor;
    }
    const double size = .1 * std::log(factor) + 1;
    sharp = float(size * size);
    return v;
}

// Rows of 8 bits, as Q8_0 has them, from ordinary numbers.
std::vector<uint8_t> eight(const Gguf::Tensor& t) {
    const size_t k = size_t(t.size[0]), strip = k / 32 * 34;
    need(k % 32 == 0, ODD);
    std::vector<uint8_t> o(size_t(t.rows()) * strip);
    spread(t.rows(), 64, [&](int64_t from, int64_t to) {
        std::vector<float> w(k);
        for (int64_t r = from; r < to; r++) {
            t.kind->read(t.at + size_t(r) * t.strip, k, w.data());
            uint8_t* b = o.data() + size_t(r) * strip;
            for (size_t i = 0; i < k; i += 32, b += 34) {
                float most = 0, sum = 0; // only the sum shows that something is not a number
                for (size_t j = i; j < i + 32; j++) most = std::max(most, std::fabs(w[j])), sum += std::fabs(w[j]);
                need(sum < 1e12f, "this GGUF file has weights that are no numbers");
                const float16_t unit = float16_t(most / 127);
                std::memcpy(b, &unit, 2);
                const float by = float(unit) > 0 ? 1 / float(unit) : 0;
                for (size_t j = 0; j < 32; j++) b[2 + j] = uint8_t(int8_t(std::clamp(std::nearbyintf(w[i + j] * by), -127.f, 127.f)));
            }
        }
    });
    return o;
}

// The files of a model. The others of a model in several files have the same name with another number.
// The number of a file among those of its model, and how many there are. 1 of 1: the name says nothing about others.
constexpr size_t ENDING = 20; // -00001-of-00003.gguf

std::pair<int, int> numbered(const std::string& path) {
    int part = 0, all = 0, n = 0;
    const bool good = path.size() > ENDING && std::sscanf(path.c_str() + path.size() - ENDING, "-%5d-of-%5d.gguf%n", &part, &all, &n) == 2 && n == int(ENDING) &&
                      part >= 1 && part <= all && all <= 1000;
    return good ? std::pair(part, all) : std::pair(1, 1);
}
} // namespace

std::vector<std::string> Guest::files(const std::string& path) {
    const int count = numbered(path).second;
    std::vector<std::string> o;
    if (count < 2) return {path};
    for (int i = 1; i <= count; i++) {
        char end[48];
        std::snprintf(end, sizeof end, "-%05d-of-%05d.gguf", i, count);
        o.push_back(path.substr(0, path.size() - ENDING) + end);
    }
    return o;
}

std::string Guest::stem(const std::string& path) {
    return path.substr(0, path.size() - (numbered(path).second > 1 ? ENDING : named(path) ? 5 : 0));
}

int64_t Guest::size(const std::string& path) {
    int64_t n = 0;
    for (const std::string& f : files(path)) {
        struct stat s;
        if (stat(f.c_str(), &s) || !S_ISREG(s.st_mode)) return 0;
        n += s.st_size;
    }
    return n;
}

bool Guest::dense(const std::string& path) {
    const Volume v(files(path)[0]);
    Gguf f;
    f.add(v.map.p, v.bytes, 0);
    return !f.whole(std::string(f.word("general.architecture")) + ".expert_count", 0);
}

Guest::Volume::Volume(const std::string& path) {
    struct stat s;
    fd = ::open(path.c_str(), O_RDONLY | O_CLOEXEC);
    if (fd < 0 || fstat(fd, &s) || !S_ISREG(s.st_mode)) refuse("a file of this model is missing or cannot be read: " + path.substr(path.rfind('/') + 1));
    need(s.st_size >= HEAD, SHORT);
    bytes = s.st_size;
    void* p = mmap(nullptr, size_t(bytes), PROT_READ, MAP_SHARED, fd, 0);
    need(p != MAP_FAILED, "cannot map the weight file");
    map.p = static_cast<uint8_t*>(p);
    map.n = size_t(bytes);
    need(known(map.p), SHORT);
}

Guest::Volume::~Volume() {
    if (fd >= 0) ::close(fd);
}

void Strips::times(int p, const uint8_t* fed, int rows, float* out, size_t stride, bool add) const {
    const size_t wide = Fed::bytes(size_t(k)), first = size_t(p) * size_t(R);
    float y[Blocks::ROWS];
    for (int r = 0; r < rows; r += Blocks::ROWS) {
        const int some = std::min(Blocks::ROWS, rows - r);
        Fed in[Blocks::ROWS];
        for (int i = 0; i < some; i++) in[i] = Fed(fed + size_t(r + i) * wide, size_t(k));
        for (size_t j = 0; j < size_t(R); j++) {
            kind[(first + j) / 16]->dot(row[first + j], size_t(k), in, some, y);
            for (int i = 0; i < some; i++) {
                float& o = out[size_t(r + i) * stride + j];
                const float v = y[i] + bias[first + j];
                o = add ? o + v : v;
            }
        }
    }
}

void Scale::set(const double* k, const double* q, int hd) {
    // Everything for a pair at once: it turns, so both of its numbers are of the same size.
    double K[WIDE], unit[WIDE], most = 0, top = 0;
    const auto pair = [](const double* x, int d) { return std::sqrt((x[d] + x[d ^ 16]) / 2); };
    for (int d = 0; d < hd; d++) most = std::max(most, K[d] = pair(k, d));
    double asked = 0;
    for (int d = 0; d < hd; d++) asked = std::max(asked, pair(q, d));
    // Numbers that are always zero get some unit, too.
    if (!(most > 0 && std::isfinite(most))) std::fill_n(K, hd, most = 1);
    if (!(asked > 0 && std::isfinite(asked))) asked = 1;
    int order[WIDE], pairs = 0;
    for (int d = 0; d < hd; d++) {
        K[d] = std::max(K[d], most * 1e-4);
        unit[d] = std::sqrt(std::sqrt(K[d] * K[d] * K[d] / std::max(asked * 1e-4, pair(q, d))));
        if (!(unit[d] > 0 && std::isfinite(unit[d]))) unit[d] = K[d];
        if (!(d & 16)) order[pairs++] = d;
    }
    std::partial_sort(order, order + MORE / 2, order + pairs, [&](int a, int b) { return K[a] != K[b] ? K[a] > K[b] : a < b; });
    bool large[WIDE] = {};
    for (int i = 0; i < MORE / 2; i++)
        for (int half = 0; half < 2; half++) large[wide[2 * i + half] = order[i] + 16 * half] = true;
    for (int d = 0; d < hd; d++)
        if (!large[d]) top = std::max(top, K[d] / unit[d]);
    std::fill_n(times, WIDE + 16, 0.f);
    for (int d = 0; d < hd; d++) {
        // With this the unit of a key is about one.
        const double u = large[d] ? K[d] / double(MARGIN) * 4 / 127 : unit[d] * top * 4 / 127;
        by[d] = float(1 / u);
        limit[d] = float(1 / u / double(large[d] ? LARGEST : 127));
        times[d] = float(large[d] ? 128 * u : u);
    }
    for (int i = 0; i < MORE; i++) times[hd + i] = times[wide[i]] / 128;
}

void Crowd::unfold(const Blocks* const* kind, const uint8_t* const* strip, size_t k, const Sizes& size, const Isa& isa, Arena& a) {
    thread_local std::vector<int8_t> high; // zeros between calls
    thread_local std::vector<uint32_t> mark;
    if (high.size() < k * size_t(R)) high.resize(k * size_t(R));
    mark.assign(k / 4, 0);
    int8_t* const low = reinterpret_cast<int8_t*>(a.codes);
    for (size_t c = 0; c < size_t(R); c++) a.unit[c] = kind[c / 16]->whole(strip[c], k, size, low + c * k, high.data() + c * k, mark.data(), &a.sum[c]);
    isa.pack(a.codes, R, k, reinterpret_cast<uint8_t*>(a.panel));
    a.two = 0;
    for (size_t g = 0; g < k / 4; g++) {
        if (!mark[g]) continue;
        for (size_t c = 0; c < size_t(R); c++) {
            int8_t* const from = high.data() + c * k + 4 * g;
            std::memcpy(a.second + size_t(a.two) * 128 + 4 * c, from, 4);
            std::memset(from, 0, 4);
        }
        a.list[a.two++] = uint16_t(g);
    }
}

void Crowd::results(const Arena& a, int rows, const int32_t* shift, const float* scale, const float* bias, float* out, size_t stride, bool add) {
    const int32_t* n = a.acc;
    for (int r = 0; r < rows; r++, n += R, out += stride)
        for (int c = 0; c < R; c += 4) {
            const F v = vcvtq_f32_s32(vmlaq_n_s32(vld1q_s32(n + c), vld1q_s32(a.sum + c), shift[r])), u = vmulq_n_f32(vld1q_f32(a.unit + c), scale[r]);
            F y = bias ? vfmaq_f32(vld1q_f32(bias + c), v, u) : vmulq_f32(v, u);
            if (add) y = vaddq_f32(y, vld1q_f32(out + c));
            vst1q_f32(out + c, y);
        }
}

void Guest::route(int layer, const float* x, int dim, int experts, float* score) const {
    constexpr int ONCE = 8;
    const Level& y = level[size_t(layer)];
    const size_t D = size_t(dim);
    for (int e = 0; e < experts; e += ONCE) {
        F s[ONCE];
        std::fill_n(s, ONCE, vdupq_n_f32(0));
        const float* w = y.router + size_t(e) * D;
        for (size_t d = 0; d < D; d += 4) {
            const F v = vld1q_f32(x + d);
            for (size_t i = 0; i < ONCE; i++) s[i] = vfmaq_f32(s[i], v, vld1q_f32(w + i * D + d));
        }
        for (int i = 0; i < ONCE; i++) score[e + i] = vaddvq_f32(s[i]) + (y.lean ? y.lean[e + i] : 0);
    }
}

namespace {
float product(const float* a, const float* b, size_t n) {
    F s[4];
    std::fill_n(s, 4, vdupq_n_f32(0));
    for (size_t i = 0; i < n; i += 16)
        for (size_t j = 0; j < 4; j++) s[j] = vfmaq_f32(s[j], vld1q_f32(a + i + 4 * j), vld1q_f32(b + i + 4 * j));
    return vaddvq_f32(vaddq_f32(vaddq_f32(s[0], s[1]), vaddq_f32(s[2], s[3])));
}
} // namespace

void Guest::scores(Pool& pool, int dim, int64_t vocab, const float* x, int rows, float* out) const {
    const size_t D = size_t(dim), V = size_t(vocab);
    pool.run(int((V + R - 1) / R), [&](int task, int) {
        std::vector<float> w(D);
        for (size_t t = size_t(task) * size_t(R), end = std::min(V, t + size_t(R)); t < end; t++) {
            const bool there = int64_t(t) < last.count;
            if (there) last.read(int64_t(t), D, w.data());
            for (size_t r = 0; r < size_t(rows); r++)
                out[r * V + t] = there ? product(w.data(), x + r * D, D) : -std::numeric_limits<float>::infinity();
        }
    });
}

namespace {
struct Word {
    float score;
    uint32_t id;

    bool operator<(const Word& o) const { return score != o.score ? score > o.score : id < o.id; }
};
} // namespace

// The pages of single words. After some thousand different ones all leave the memory. (To ask the disk for them in advance does not help: it brings some
// 50,000 of them a second, no matter who asks.)
void Guest::touch(const std::vector<uint32_t>* likely, int rows) {
    const uintptr_t start = reinterpret_cast<uintptr_t>(last.at) / PAGE, end = (reinterpret_cast<uintptr_t>(last.at) + size_t(last.count) * last.strip + PAGE - 1) / PAGE;
    size_t& pages = loan.pages;
    const auto mark = [&] {
        for (int r = 0; r < rows; r++)
            for (uint32_t id : likely[r]) {
                const uintptr_t from = reinterpret_cast<uintptr_t>(last.at) + size_t(id) * last.strip;
                for (uintptr_t p = from / PAGE; p <= (from + last.strip - 1) / PAGE; p++) pages += !std::exchange(loan.seen[p - start], uint8_t(1));
            }
    };
    loan.seen.resize(end - start);
    mark();
    if (pages * size_t(PAGE) <= loan.some) return;
    msync(reinterpret_cast<void*>(start * PAGE), (end - start) * PAGE, MS_INVALIDATE);
    std::fill(loan.seen.begin(), loan.seen.end(), uint8_t(0));
    pages = 0;
    mark();
}

void Guest::select(Pool& pool, int dim, const float* x, int rows, int count, const std::vector<uint32_t>* likely, uint32_t* ids, float* scores) {
    constexpr size_t ONCE = 8;
    if (loan.bytes && !loan.taken) touch(likely, rows);
    struct Task {
        int row;
        size_t from;
    };
    std::vector<std::vector<Word>> all(static_cast<size_t>(rows));
    std::vector<Task> task;
    for (int r = 0; r < rows; r++) {
        all[size_t(r)].resize(likely[r].size());
        for (size_t i = 0; i < likely[r].size(); i += ONCE) task.push_back({r, i});
    }
    pool.run(int(task.size()), [&](int t, int) {
        thread_local std::vector<float> w;
        w.resize(size_t(dim));
        const auto [r, from] = task[size_t(t)];
        for (size_t i = from; i < std::min(likely[r].size(), from + ONCE); i++) {
            const uint32_t id = likely[r][i];
            last.read(id, size_t(dim), w.data());
            all[size_t(r)][i] = {product(w.data(), x + r * dim, size_t(dim)), id};
        }
    }, true);
    for (int r = 0; r < rows; r++) {
        std::vector<Word>& v = all[size_t(r)];
        need(v.size() >= size_t(count), "nonfinite result");
        std::partial_sort(v.begin(), v.begin() + count, v.end());
        for (int i = 0; i < count; i++) {
            ids[r * count + i] = v[size_t(i)].id;
            scores[r * count + i] = v[size_t(i)].score;
        }
    }
}

// The products of digits are so close to the exact ones that they find the words, and these get their exact scores. strict: this must be sure. The difference
// of the two products is at most the length of a row of the table times the length of what the digits leave of the state, and what is lost by rounding
// 32-bit numbers in both of them, which `LOST` times the lengths of both covers several times. So if the last word of those that are found is worse than
// the last one that is wanted by twice as much, no other word can be better. Else, and as long as nobody knows the length of the longest row, all words get
// their exact scores.
void Guest::select(Pool& pool, int dim, const float* x, int rows, int count, bool strict, uint32_t* ids, float* scores) {
    constexpr int SOME = 16, ONCE = 64; // rows and words at a time
    const size_t D = size_t(dim), wide = Fed::bytes(D);
    const float LOST = float(D / 2 + 256) * 0x1p-24f;
    const int V = int(last.count);
    need(count <= V, "invalid selection");
    if (strict && !longest) {
        std::vector<float> most(size_t(pool.size()));
        pool.run((V + ONCE - 1) / ONCE, [&](int task, int id) {
            thread_local std::vector<float> w;
            w.resize(D);
            for (int j = task * ONCE; j < std::min(V, (task + 1) * ONCE); j++) {
                last.read(j, D, w.data());
                most[size_t(id)] = std::max(most[size_t(id)], product(w.data(), w.data(), D));
            }
        });
        longest = std::sqrt(*std::max_element(most.begin(), most.end())) * 1.001f;
    }
    const size_t want = size_t(std::min(V, 2 * count + 16)), T = size_t(pool.size());
    std::vector<uint8_t> room(SOME * wide + 64);
    uint8_t* const fed = room.data() + (64 - reinterpret_cast<uintptr_t>(room.data()) % 64) % 64;
    struct Best {
        std::vector<Word> v;
        float bar;
    };
    std::vector<Best> best(T * SOME);
    const auto cut = [&](std::vector<Word>& v, size_t n) {
        if (v.size() <= n) return;
        std::nth_element(v.begin(), v.begin() + ptrdiff_t(n) - 1, v.end());
        v.resize(n);
    };
    for (int at = 0; at < rows; at += SOME) {
        const int c = std::min(SOME, rows - at);
        for (Best& b : best) {
            b.v.clear();
            b.bar = -std::numeric_limits<float>::infinity();
        }
        Fed in[SOME];
        float wrong[SOME]; // so much at most
        for (int r = 0; r < c; r++) {
            feed(x + size_t(at + r) * D, D, fed + size_t(r) * wide);
            in[r] = Fed(fed + size_t(r) * wide, D);
            wrong[r] = longest * (in[r].left(x + size_t(at + r) * D, D) + LOST * std::sqrt(product(x + size_t(at + r) * D, x + size_t(at + r) * D, D)));
        }
        pool.run((V + ONCE - 1) / ONCE, [&](int task, int id) {
            float y[SOME * ONCE];
            const int first = task * ONCE, n = std::min(ONCE, V - first);
            strips(*last.kind, last.at + size_t(first) * last.strip, last.strip, dim, n, in, c, nullptr, y, ONCE);
            for (int r = 0; r < c; r++) {
                Best& b = best[size_t(id) * SOME + size_t(r)];
                for (int j = 0; j < n; j++) {
                    const float v = y[r * ONCE + j];
                    if (!(v >= b.bar)) continue;
                    b.v.push_back({v, uint32_t(first + j)});
                    if (b.v.size() < 2 * want) continue;
                    cut(b.v, want);
                    b.bar = b.v.back().score;
                    for (const Word& o : b.v) b.bar = std::min(b.bar, o.score);
                }
            }
        });
        for (int r = 0; r < c; r++) {
            std::vector<Word>& all = best[size_t(r)].v;
            for (size_t t = 1; t < T; t++) {
                const std::vector<Word>& v = best[t * SOME + size_t(r)].v;
                all.insert(all.end(), v.begin(), v.end());
            }
            cut(all, want);
            need(all.size() >= size_t(count), "nonfinite result");
            if (strict && all.size() < size_t(V)) {
                std::nth_element(all.begin(), all.begin() + count - 1, all.end());
                float least = all[0].score;
                for (const Word& o : all) least = std::min(least, o.score);
                if (!(least < all[size_t(count) - 1].score - 2 * wrong[r])) { // too many are as good
                    all.resize(size_t(V));
                    for (size_t i = 0; i < all.size(); i++) all[i].id = uint32_t(i);
                }
            }
            pool.run(int((all.size() + ONCE - 1) / ONCE), [&](int task, int) {
                thread_local std::vector<float> w;
                w.resize(D);
                for (size_t i = size_t(task) * ONCE; i < std::min(all.size(), size_t(task + 1) * ONCE); i++) {
                    last.read(all[i].id, D, w.data());
                    all[i].score = product(w.data(), x + size_t(at + r) * D, D);
                }
            });
            std::partial_sort(all.begin(), all.begin() + count, all.end());
            for (int i = 0; i < count; i++) {
                ids[size_t(at + r) * size_t(count) + size_t(i)] = all[size_t(i)].id;
                scores[size_t(at + r) * size_t(count) + size_t(i)] = all[size_t(i)].score;
            }
        }
    }
}
} // namespace zd

using namespace zd;

// The model from the description of such a file. memory: as for open().
void zd_model::visit(const char* path, int64_t memory) {
    guest.reset(new Guest);
    Guest& o = *guest;
    Gguf f;
    int64_t start = 0;
    const std::vector<std::string> all = Guest::files(path);
    h.bytes = 0;
    for (size_t i = 0; i < all.size(); i++) {
        Guest::Volume v(all[i]);
        const int64_t data = f.add(v.map.p, v.bytes, int(i));
        h.bytes += v.bytes;
        if (!i) {
            start = data;
            if (std::max<int64_t>(1, f.whole("split.count", 1)) != int64_t(all.size()) || f.whole("split.no", 0))
                refuse("this model has several files: their names must end with -00001-of-0000N.gguf, as when they were made, and all of them must be there");
        }
        o.volume.push_back(std::move(v));
    }

    // The shape.
    const std::string kind(f.word("general.architecture")), own = kind + ".";
    const bool oss = kind == "gpt-oss", mixed = oss || kind == "qwen3moe";
    if (!mixed && kind != "qwen3") refuse("this kind of model cannot be opened from a GGUF file yet: " + kind);
    std::memcpy(h.magic, "ZDARBOR", 8);
    h.version = 10;
    h.kind = 2;
    compact = true;
    h.layers = f.whole(own + "block_count");
    const int64_t L = h.layers, D = h.dim = f.whole(own + "embedding_length"), H = h.heads = f.whole(own + "attention.head_count"),
                  G = h.kv = f.whole(own + "attention.head_count_kv", double(H));
    need(L > 0 && L <= 128 && D > 0 && D <= 8192 && D % R == 0 && H > 0 && H <= 128 && G > 0 && G <= H && H % G == 0 && H <= 8 * G, "unsupported geometry");
    h.head = f.whole(own + "attention.key_length", double(D / H));
    const int64_t wide = f.whole(own + "feed_forward_length", 0), M = h.hidden = mixed ? f.whole(own + "expert_feed_forward_length", double(wide)) : wide,
                  E = h.experts = mixed ? f.whole(own + "expert_count") : 0, K = h.top = mixed ? f.whole(own + "expert_used_count") : 0;
    hd = int(h.head);
    const int64_t A = H * hd, W = (H + 2 * G) * hd;
    need((hd == HD || hd == WIDE) && f.whole(own + "attention.value_length", hd) == hd && A <= GROUPS * 4 && M > 0 && M % R == 0 && M <= GROUPS * 4 && E <= 1024 &&
             E % R == 0 && !E == !mixed && K <= std::min<int64_t>(E, 32) && !K == !E && !f.whole(own + "expert_shared_count", 0) &&
             !f.whole(own + "leading_dense_block_count", 0),
         "unsupported geometry");
    h.eps = float(f.real(own + "attention.layer_norm_rms_epsilon"));
    need(h.eps > 0 && h.eps < 1, SHORT);
    h.scale = 1;
    h.ways = uint16_t(FOREIGN | (oss ? RAW | BOUNDED | SINKS : 0));
    const int64_t window = f.whole(own + "attention.sliding_window", 0);
    need(oss ? window > 0 && window < 1 << 16 : !window, "unsupported geometry");
    h.window = uint16_t(window);
    h.positions = std::min<int64_t>(f.whole(own + "context_length"), 1 << 17) / 128 * 128;
    need(h.positions > 0, "unsupported geometry");

    // The tables of the words.
    const auto tokens = [&](const char* name) {
        const Gguf::Tensor* t = f.part(name);
        if (!t) refuse("this GGUF file has no weights with the name " + std::string(name));
        const Gguf::Tensor& u = f.need_part(name, D, t->size[1]);
        need(u.size[1] > 0 && u.size[1] <= 1 << 20, "unsupported geometry");
        return Guest::Table{u.kind, u.at, u.strip, u.size[1]};
    };
    o.words = tokens("token_embd.weight");
    const bool two = f.part("output.weight");
    o.last = two ? tokens("output.weight") : o.words;
    need(o.last.count == o.words.count, ODD);
    const bool ready = o.last.kind->dot;
    if (!ready) {
        o.made.push_back(eight(*f.part(two ? "output.weight" : "token_embd.weight")));
        o.last.at = o.made.back().data();
        o.last.kind = blocks(8);
        o.last.strip = o.last.kind->strip(size_t(D));
    }
    h.vocab = (o.words.count + R - 1) / R * R;
    h.first.tree = two; // for those who count the weights
    o.section = vocabulary(f, h.vocab);
    text.open(o.section.data(), int64_t(o.section.size()), h.vocab);
    note = "{\"source\":" + quote(f.word("general.name").empty() ? std::string_view(kind) : f.word("general.name")) + ",\"format\":\"GGUF\"}";

    // Vectors. They are few, so all of them are in memory.
    const auto vector = [&](const std::string& name, int64_t n) {
        const Gguf::Tensor& t = f.need_part(name, n);
        need(!t.kind->dot, ODD);
        std::vector<float> v(static_cast<size_t>(n));
        t.kind->read(t.at, size_t(n), v.data());
        for (const float x : v) need(std::fabs(x) < 1e12f, "this GGUF file has weights that are no numbers");
        return v;
    };
    const auto kept = [&](std::vector<float> v) {
        o.numbers.push_back(std::move(v));
        return o.numbers.back().data();
    };
    const size_t half = size_t(hd / 2), angles = size_t(128 + (h.positions + 127) / 128) * half,
                 room = size_t(8 * D) + 8 * angles + size_t(L * E) * sizeof(ExpertFile) + size_t(L) * size_t(8 * D + 4 * G * hd + 2 * H) +
                        size_t(2 * std::max({D, A, M}) + 2 * A) + size_t(16 + 8 * L) * 64;
    o.small = Map(room);
    base = o.small.p;
    size_t used = 64;
    const auto take = [&]<class T>(T*& p, size_t n) { // returns its place
        const size_t at = used;
        used += (n * sizeof(T) + 63) / 64 * 64;
        need(used <= o.small.n, "unsupported geometry");
        p = reinterpret_cast<T*>(o.small.p + at);
        return int64_t(at);
    };
    float* v;
    h.norm = take(v, size_t(D));
    std::copy_n(vector("output_norm.weight", D).data(), D, v);
    h.input = take(v, size_t(D));
    std::fill_n(v, D, 1.f);
    const std::vector<double> speed = speeds(f, own, hd, oss, sharp);
    float *c, *s;
    h.cos = take(c, angles);
    h.sin = take(s, angles);
    for (size_t i = 0; i < angles; i++) {
        const size_t p = i / half, pos = p < 128 ? p : (p - 128) * 128;
        c[i] = float(std::cos(double(pos) * speed[i % half]));
        s[i] = float(std::sin(double(pos) * speed[i % half]));
    }
    float16_t *zeros, *ones;
    take(zeros, size_t(std::max({D, A, M})));
    take(ones, size_t(A));
    std::fill_n(ones, A, float16_t(1));

    // The matrices outside of the experts, and which pages of the files they need.
    std::vector<std::pair<const uint8_t*, size_t>> solid;
    const auto rows = [&](const std::string& name, int64_t k, int64_t n) {
        const Gguf::Tensor& t = f.need_part(name, k, n);
        need(k % 32 == 0 && n % 16 == 0, ODD);
        if (t.kind->dot) {
            solid.emplace_back(t.at, t.bytes());
            return Guest::Table{t.kind, t.at, t.strip, n};
        }
        o.made.push_back(eight(t));
        return Guest::Table{blocks(8), o.made.back().data(), blocks(8)->strip(size_t(k)), n};
    };
    const auto add = [&](Strips& to, const std::string& name, int64_t n, auto&& order) { // order(i): the strip that becomes the next output
        const Guest::Table t = rows(name + ".weight", to.k, n);
        const std::vector<float> lean = f.part(name + ".bias") ? vector(name + ".bias", n) : std::vector<float>(size_t(n));
        for (int64_t i = 0; i < n; i++) {
            const int64_t from = order(i);
            to.row.push_back(t.at + size_t(from) * t.strip);
            to.bias.push_back(lean[size_t(from)]);
            if (to.row.size() % 16 == 1) to.kind.push_back(t.kind);
        }
    };
    const auto matrix = [&](int64_t k, auto&& fill) {
        o.matrix.emplace_back();
        Strips& to = o.matrix.back();
        to.k = int(k);
        fill(to);
        Matrix w;
        w.t.k = int(k);
        w.t.panels = int(to.row.size() / size_t(R));
        w.t.compact = true;
        w.strips = &to;
        return w;
    };
    const auto same = [](int64_t i) { return i; };
    // The two numbers of a pair are 16 apart here, and half a head there.
    const auto paired = [&](int64_t i) {
        const int64_t t = i % hd;
        return i - t + t / 32 * 16 + t % 16 + (t / 16 % 2) * hd / 2;
    };
    const auto put = [&](const std::vector<float>& from, auto&& order, int64_t copies) {
        float16_t* to;
        take(to, from.size() * size_t(copies));
        for (size_t i = 0; i < from.size() * size_t(copies); i++) to[i] = float16_t(from[size_t(order(int64_t(i % from.size())))]);
        return static_cast<const float16_t*>(to);
    };
    if (E) ways = Map(size_t(L * D * 4));
    ExpertFile* expert = nullptr;
    if (E) h.expert = take(expert, size_t(L * E));
    int64_t area = 0, largest = 0;
    for (int64_t i = 0; i < L; i++) {
        const std::string name = "blk." + std::to_string(i) + ".";
        const auto block = [&](const char* part) { return name + part; };
        Layer y{};
        y.q = y.k = y.v = y.so = y.g = y.u = y.d = 1;
        y.h1 = put(vector(block("attn_norm.weight"), D), same, 1);
        y.z1 = y.zo = zeros;
        y.ao = ones;
        const std::vector<float> second = vector(block(f.part(block("ffn_norm.weight")) ? "ffn_norm.weight" : "post_attention_norm.weight"), D);
        if (E) {
            float16_t* const to = reinterpret_cast<float16_t*>(ways.p) + size_t(i * D * 2);
            for (size_t j = 0; j < size_t(D); j++) to[j] = float16_t(second[j]);
            y.h2 = to;
            y.z2 = to + D;
        } else {
            y.h2 = put(second, same, 1);
            y.z2 = zeros;
        }
        if (oss)
            y.sink = put(vector(block("attn_sinks.weight"), H), same, 1);
        else {
            y.nq = put(vector(block("attn_q_norm.weight"), hd), paired, G);
            y.nk = put(vector(block("attn_k_norm.weight"), hd), paired, G);
        }
        y.m[0] = matrix(D, [&](Strips& to) {
            add(to, block("attn_q"), A, paired);
            add(to, block("attn_k"), G * hd, paired);
            add(to, block("attn_v"), G * hd, same);
        });
        y.m[1] = matrix(A, [&](Strips& to) { add(to, block("attn_output"), D, same); });
        if (!E) {
            Strips part[2];
            for (int j = 0; j < 2; j++) {
                part[j].k = int(D);
                add(part[j], block(j ? "ffn_up" : "ffn_gate"), M, same);
            }
            y.m[2] = matrix(D, [&](Strips& to) { // 16 gates, then the 16 numbers that they multiply
                for (size_t j = 0; j < size_t(2 * M); j += 16) {
                    const Strips& p = part[j / 16 % 2];
                    const size_t from = j / 32 * 16;
                    to.kind.push_back(p.kind[from / 16]);
                    to.row.insert(to.row.end(), &p.row[from], &p.row[from] + 16);
                    to.bias.insert(to.bias.end(), &p.bias[from], &p.bias[from] + 16);
                }
            });
            y.m[3] = matrix(M, [&](Strips& to) { add(to, block("ffn_down"), D, same); });
        } else {
            Guest::Level g;
            const Gguf::Tensor& t = f.need_part(block("ffn_gate_inp.weight"), D, E);
            if (t.type == FLOATS && reinterpret_cast<uintptr_t>(t.at) % 4 == 0) {
                g.router = reinterpret_cast<const float*>(t.at);
                solid.emplace_back(t.at, t.bytes());
            } else {
                std::vector<float> w(size_t(D * E));
                for (size_t e = 0; e < size_t(E); e++) t.kind->read(t.at + e * t.strip, size_t(D), &w[e * size_t(D)]);
                g.router = kept(std::move(w));
            }
            for (int64_t j = 0; j < D * E; j++) need(std::fabs(g.router[j]) < 1e12f, "this GGUF file has weights that are no numbers");
            if (f.part(block("ffn_gate_inp.bias"))) g.lean = kept(vector(block("ffn_gate_inp.bias"), E));
            const Gguf::Tensor* its[3];
            for (int j = 0; j < 3; j++) {
                const std::string which = block(std::array{"ffn_gate_exps", "ffn_up_exps", "ffn_down_exps"}[size_t(j)]);
                const int64_t n = j == 2 ? D : M;
                its[j] = &f.need_part(which + ".weight", j == 2 ? M : D, n, E);
                if (!its[j]->kind->dot) refuse("the experts of this GGUF file have 16 or 32 bits for every weight. Take a smaller file of the same model");
                g.kind[j] = its[j]->kind;
                g.strip[j] = its[j]->strip;
                if (const Gguf::Tensor* b = f.part(which + ".bias")) {
                    f.need_part(which + ".bias", n, E);
                    need(!b->kind->dot, ODD);
                    std::vector<float> w(size_t(n * E));
                    for (size_t e = 0; e < size_t(E); e++) b->kind->read(b->at + e * b->strip, size_t(n), &w[e * size_t(n)]);
                    for (const float x : w) need(std::fabs(x) < 1e12f, "this GGUF file has weights that are no numbers");
                    g.bias[j] = kept(std::move(w));
                }
            }
            for (int64_t e = 0; e < E; e++) {
                std::array<uint32_t, 3> at{};
                int64_t size = 0;
                for (size_t j = 0; j < 3; j++) { // whole pages
                    const Gguf::Tensor& u = *its[j];
                    const int64_t bytes = u.size[1] * int64_t(u.strip), from = u.from + e * bytes, begin = from / PAGE * PAGE,
                                  end = (from + bytes + PAGE - 1) / PAGE * PAGE;
                    at[j] = uint32_t(size + from - begin);
                    o.slices.part.push_back({u.file, uint32_t(end - begin), begin});
                    size += end - begin;
                    need(size < int64_t(1) << 31, "unsupported geometry");
                }
                o.part.push_back(at);
                expert[i * E + e] = {area, uint32_t(size - SPARE), 0};
                area += size;
                largest = std::max(largest, size);
            }
            o.level.push_back(g);
        }
        for (int g = 0; g < G; g++) {
            Slot q{};
            q.at = size_t(g) * (Slot::scales + size_t((2 * hd + Scale::MORE) * R));
            q.keys = Scale::MORE * R;
            for (int j = 0; j < hd / HD; j++)
                for (Stream* t : {&q.k[j], &q.v[j]}) { // 8 bits for every number of the cache
                    for (int b = 0; b < 16; b++) {
                        t->bits[b] = 8;
                        t->at[b] = uint16_t(t->bytes);
                        t->bytes += 16 * 8;
                        t->limit[b] = 1.f / 127;
                        t->fine[b] = 1;
                        t->up[b] = 0;
                    }
                    (t == &q.k[j] ? q.keys : q.values) += t->bytes;
                }
            y.slot.push_back(q);
        }
        widths.push_back(0);
        for (const Slot& q : y.slot) widths.back() += q.bytes();
        l.push_back(std::move(y));
    }
    arrange();
    // The sizes of the queries and keys, and with them the units of the keys.
    o.scale.resize(size_t(L * G));
    spread(L, 1, [&](int64_t i, int64_t) {
        std::vector<float> w(static_cast<size_t>(D)), n1(static_cast<size_t>(D));
        std::vector<double> own(static_cast<size_t>(hd)), q(static_cast<size_t>(hd));
        const Layer& y = l[size_t(i)];
        const Strips& from = *y.m[0].strips;
        for (size_t j = 0; j < size_t(D); j++) n1[j] = float(y.h1[j]);
        // Of a head: the mean squares of its numbers, after the norm that some models have there.
        const auto sizes = [&](int64_t row, const float16_t* norm) {
            double all = 0;
            for (int64_t e = 0; e < hd; e++) {
                from.kind[size_t(row + e) / 16]->read(from.row[size_t(row + e)], size_t(D), w.data());
                F a = vdupq_n_f32(0), b = a;
                for (size_t j = 0; j < size_t(D); j += 8) {
                    const F u = vmulq_f32(vld1q_f32(&w[j]), vld1q_f32(&n1[j])), v = vmulq_f32(vld1q_f32(&w[j + 4]), vld1q_f32(&n1[j + 4]));
                    a = vfmaq_f32(a, u, u);
                    b = vfmaq_f32(b, v, v);
                }
                const double bias = double(from.bias[size_t(row + e)]);
                all += own[size_t(e)] = double(vaddvq_f32(vaddq_f32(a, b))) + bias * bias;
            }
            for (int64_t e = 0; e < hd && norm; e++) own[size_t(e)] *= double(norm[e]) * double(norm[e]) * double(hd) / std::max(all, 1e-30);
        };
        for (int64_t g = 0; g < G; g++) {
            std::fill(q.begin(), q.end(), 0.);
            for (int64_t j = g * (H / G); j < (g + 1) * (H / G); j++) {
                sizes(j * hd, y.nq ? y.nq + g * hd : nullptr);
                for (size_t e = 0; e < size_t(hd); e++) q[e] += own[e] / double(H / G);
            }
            sizes(A + g * hd, y.nk ? y.nk + g * hd : nullptr);
            o.scale[size_t(i * G + g)].set(own.data(), q.data(), int(hd));
        }
    });
    if (ready) solid.emplace_back(o.last.at, size_t(o.last.count) * o.last.strip);

    // Another file has another mark: the description, and samples of the weights.
    Sha sha;
    sha.add(reinterpret_cast<const uint8_t*>(&Guest::LAYOUT), sizeof Guest::LAYOUT);
    sha.add(o.volume[0].map.p, size_t(start));
    for (const Guest::Volume& u : o.volume) {
        sha.add(reinterpret_cast<const uint8_t*>(&u.bytes), sizeof u.bytes);
        for (int64_t i = 0; i < 64; i++) sha.add(u.map.p + (u.bytes - HEAD) / 63 * i, size_t(HEAD));
    }
    sha.end(h.digest);

    // The memory, as for our own files.
    const int64_t K1 = std::max({D, M, A}), fed = int64_t(Fed::bytes(size_t(K1))), longest = std::min<int64_t>(h.positions, 2048),
                  row = 4 * (D + std::max(W, M)) + fed, kv = longest * (4 * hd + 24);
    batch = SEGMENT / 8;
    chunk = size_t(fed + 4 * M + 4 * D);
    line = size_t(row + D + 4 * (E + 2 * K));
    const auto crowd = [&](int64_t t, int64_t n) {
        return E ? t * std::min<int64_t>(n, CHUNKS) * int64_t(chunk) + n * (int64_t(line) - row) + FEW * K * (7 * M + 4 * D) : 0;
    };
    const auto space = [&](int64_t t) { return t * (R * (2 * K1 + std::max<int64_t>(4 * D, 1024)) + kv + 20 * PAGE) + batch * row + FEW * 3 * K1 + crowd(t, batch); };
    if (!threads) {
        threads = crew();
        if (memory > 0 && E && memory < 8 * space(threads)) threads = std::min(threads, 4);
    }
    size_t fixed = o.small.n + ways.n + o.section.size();
    const auto rounded = [](size_t n) { return (n + 2 * size_t(PAGE) - 1) / size_t(PAGE) * size_t(PAGE); };
    for (const auto& p : solid) fixed += rounded(p.second);
    for (const auto& p : o.numbers) fixed += p.size() * sizeof(float);
    for (const auto& p : o.made) fixed += p.size();
    if (!E) { // all weights are needed for every word
        if (memory >= 0) for (const auto& [p, n] : solid) {
            const uintptr_t from = reinterpret_cast<uintptr_t>(p) / PAGE * PAGE;
            madvise(reinterpret_cast<void*>(from), reinterpret_cast<uintptr_t>(p) + n - from, MADV_WILLNEED);
        }
        if (memory >= 0) grip.reset(new Grip(solid));
        batch = SEGMENT;
        least = space(threads) + int64_t(fixed);
        return;
    }
#if defined(_WIN32) // there the pieces of a file cannot be mapped one after the other, so every expert is a copy
    if (!memory) memory = h.bytes + h.bytes / 4 + space(threads);
#else
    o.region = Map(size_t(area));
#endif
    // The last piece can end after the file. If the pages of the system are smaller than ours, whoever touches one that has nothing of the file is
    // ended: such pages stay what they are, empty memory.
    const auto page = int64_t(sysconf(_SC_PAGESIZE));
    for (size_t i = 0, at = 0; o.region.p && i < o.slices.part.size(); i++) {
        const Slices::One& p = o.slices.part[i];
        const Guest::Volume& u = o.volume[size_t(p.file)];
        const auto n = size_t(std::min<int64_t>(p.bytes, (u.bytes - p.from + page - 1) / page * page));
        need(mmap(o.region.p + at, n, PROT_READ, MAP_SHARED | MAP_FIXED, u.fd, off_t(p.from)) != MAP_FAILED, "cannot map the weight file");
        at += p.bytes;
    }
    for (const Guest::Volume& u : o.volume) o.slices.file.push_back(u.fd);
    const auto fine = [](int, const uint8_t*, size_t) { return true; }; // such a file has no checksums
    // What this computer knows about the experts lies in our own folder, and not beside a file that belongs to other programs as well.
    std::string known;
    if (flags & ZD_LEARN && memory >= 0) known = Cache::about(Cache::name(h.digest));
    auto habits = known.empty() ? nullptr : std::make_unique<Habits>(known, h.bytes, size_t(L * E));
    if (!memory) {
        batch = SEGMENT;
        store.reset(new Store(-1, o.region.p, expert, int(L * E), int(E), 0, 0, 0, 0, fine, nullptr, nullptr, std::move(habits)));
        return;
    }
    foresight.shape(int(L), int(E));
    size_t buffer = Store::least(size_t(largest), threads, 0), windows = 0;
    least = space(threads) + int64_t(buffer + fixed + foresight.bytes());
    if (flags & ZD_DISK) {
        windows = size_t(talks * 2 * (longest / R * int64_t(usual) + 2 * PAGE));
        least += int64_t(windows) + talks * 2 * int64_t(segment);
    }
    if (memory < 0) return;
    const int64_t limit = std::max(memory, least);
    while (batch < 4 * SEGMENT) {
        const int64_t more = batch * row + crowd(threads, 2 * batch) - crowd(threads, batch);
        if (memory - least <= 4 * more) break;
        memory -= more;
        batch *= 2;
    }
    // At first the table of the results has its memory as a loan from the experts.
    if (const size_t n = rounded(size_t(o.last.count) * o.last.strip); ready && n >= 16 * size_t(PAGE)) {
        o.loan.some = std::min(Guest::Loan::MUCH, n / 8 / size_t(PAGE) * size_t(PAGE));
        buffer += o.loan.bytes = n - o.loan.some;
    }
    buffer += size_t(std::max<int64_t>(0, memory - least)) + windows;
    const size_t talk = flags & ZD_DISK ? size_t(talks * (longest / R)) * segment : 0,
                 enough = size_t(area) + Store::least(size_t(largest), threads, 0) + windows + talk;
    int64_t unused = 0;
    if (buffer > enough) {
        unused = int64_t(buffer - enough);
        buffer = enough;
    }
    const size_t lines = loan(*this, batch);
    buffer += lines;
#ifdef __APPLE__
    const uint8_t* const mapped = o.region.p;
#else
    const uint8_t* const mapped = nullptr;
#endif
    store.reset(new Store(-1, mapped, expert, int(L * E), int(E), buffer, Store::least(size_t(largest), threads, 0), windows, lines, fine, nullptr, nullptr,
                          std::move(habits), &o.slices));
    store->ground(solid);
    resident = fixed;
    const int copy = dup(o.volume[0].fd);
    need(copy >= 0, "cannot read the weight file");
    feed.reset(new Feed(copy, {}, 3));
    purse.fill(unused, store.get(), limit);
    if (o.loan.bytes && !(o.loan.taken = purse.lend(o.loan.bytes))) store->ground(o.last.at, false);
}

// Somebody looks at the scores of all words, or only at those of some. Called under the lease of a pass, so the experts can lend their memory.
void zd_model::look(bool all) {
    Guest::Loan& o = guest->loan;
    if (!o.bytes) return;
    const double now = std::chrono::duration<double>(std::chrono::steady_clock::now().time_since_epoch()).count();
    if (all) {
        o.asked = now;
        if (o.taken || !purse.lend(o.bytes)) return; // without it the table comes from the disk, as far as the system does not have it
        store->ground(guest->last.at, o.taken = true);
    } else if (o.taken && now - o.asked > Guest::Loan::LONG) {
        store->ground(guest->last.at, o.taken = false);
        purse.give(o.bytes);
        std::fill(o.seen.begin(), o.seen.end(), uint8_t(0));
        o.pages = 0;
    }
}
