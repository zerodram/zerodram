// A small writer for programs in the language of Core ML.
#pragma once
#include <map>
#include <string>
#include <vector>
#include <cstdint>
struct Net {
    using Shape = std::vector<int>;
    enum Type { BOOL = 1, STRING = 2, HALF = 10, INT = 23 };
    std::map<std::string, Shape> shape;
    std::string about, args, ops, results;
    int consts = 0;
    static std::string varint(uint64_t n) { std::string o; for (; n > 127; n >>= 7) o += char(n | 128); return o + char(n); }
    static std::string number(int f, uint64_t n) { return varint(uint64_t(f) << 3) + varint(n); }
    static std::string part(int f, const std::string& b) { return varint(uint64_t(f) << 3 | 2) + varint(b.size()) + b; }
    static std::string item(int f, const std::string& k, const std::string& v) { return part(f, part(1, k) + part(2, v)); }
    static std::string tensor(Type t, const Shape& s) { std::string o = number(1, t) + number(2, s.size()); for (int n : s) o += part(3, part(1, number(1, uint64_t(n)))); return part(1, o); }
    static std::string value(Type t, const Shape& s, int field, const std::string& v) { return part(2, tensor(t, s)) + part(3, part(1, part(field, part(1, v)))); }
    static std::string feature(const std::string& name, const Shape& s) { std::string d; for (int n : s) d += varint(uint64_t(n)); return part(1, name) + part(3, part(5, part(1, d) + number(2, 65552))); }
    std::string in(const std::string& name, const Shape& s) { shape[name] = s; about += part(1, feature(name, s)); args += part(1, part(1, name) + part(2, tensor(HALF, s))); return name; }
    std::string constant(const std::string& v, Type t, const Shape& s) {
        const std::string n = "c" + std::to_string(consts++);
        ops += part(3, part(1, "const") + part(3, part(1, n) + part(2, tensor(t, s))) + item(5, "name", value(STRING, {}, 4, n)) + item(5, "val", v)); return n; }
    std::string flag(bool b) { return constant(value(BOOL, {}, 3, varint(b)), BOOL, {}); }
    std::string whole(int i) { return constant(value(INT, {}, 2, varint(uint64_t(int64_t(i)))), INT, {}); }
    std::string wholes(const std::vector<int>& v) { std::string d; for (int i : v) d += varint(uint64_t(int64_t(i))); return constant(value(INT, {int(v.size())}, 2, d), INT, {int(v.size())}); }
    std::string word(const std::string& s) { return constant(value(STRING, {}, 4, s), STRING, {}); }
    std::string half(float f) { __fp16 h = __fp16(f); return constant(part(2, tensor(HALF, {})) + part(3, part(1, part(7, part(1, std::string(reinterpret_cast<char*>(&h), 2))))), HALF, {}); }
    using Args = std::vector<std::pair<std::string, std::vector<std::string>>>;
    void op(const std::string& type, const Args& a, const std::vector<std::pair<std::string, Shape>>& out) {
        std::string o = part(1, type);
        for (auto& [k, v] : a) { std::string b; for (auto& n : v) b += part(1, part(1, n)); o += item(2, k, b); }
        for (auto& [n, s] : out) { shape[n] = s; o += part(3, part(1, n) + part(2, tensor(HALF, s))); }
        ops += part(3, o + item(5, "name", value(STRING, {}, 4, out[0].first)));
    }
    std::string one(const std::string& type, const Args& a, const std::string& name, const Shape& s) { op(type, a, {{name, s}}); return name; }
    void out(const std::string& name) { about += part(10, feature(name, shape[name])); results += part(2, name); }
    std::string text() const { return number(1, 9) + part(2, about) + part(502, number(1, 1) + item(2, "main", args + part(2, "CoreML8") + item(3, "CoreML8", results + ops))); }
};
