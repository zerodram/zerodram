// Answers without emojis, and without letters that nobody expects. Those that the user has written may come back, so that a text can
// still be translated or corrected.
#pragma once
#include <algorithm>
#include <cstdint>
#include <cstring>
#include <string>
#include <string_view>
#include <vector>

namespace zd {
// Follows a text while it is being written: is it inside of a code block, and of which kind?
class Fence {
public:
    std::string name; // of the open block

    bool open() const { return marks > 0; }

    void add(std::string_view s) {
        for (char c : s) {
            if (c != '\n') {
                if (line.size() < 200) line += c; // the rest of a longer one changes nothing
                continue;
            }
            const size_t from = std::min(line.find_first_not_of(' '), line.size()), to = std::min(line.find_first_not_of('`', from), line.size());
            const int count = int(to - from);
            if (open() && count >= marks && line.find_first_not_of(" \r", to) == line.npos) {
                marks = 0;
                name.clear();
            } else if (!open() && count >= 3 && line.find('`', to) == line.npos) {
                marks = count;
                const size_t begin = std::min(line.find_first_not_of(' ', to), line.size());
                name = line.substr(begin, line.find_first_of(" \r", begin) - begin);
            }
            line.clear();
        }
    }

private:
    std::string line; // that has no end yet
    int marks = 0;    // so many began the block
};

class Plain {
public:
    bool pictures = false; // emojis are left out
    bool letters = false;  // letters of a script that is new in the conversation, too, if the model is not sure of them. Models that
                           // know many languages sometimes draw one of them in the middle of a sentence

    std::vector<std::string> words; // sorted: words of another language. Models that know many languages sometimes go on in one of them in the middle
                                    // of a sentence. In plain sentences they come only if the model is nearly certain. With a capital letter at the
                                    // beginning of a sentence, where a name may stand, only those that are here with it
    std::string past;               // what the answer goes on with, if it does

    double steady = 0; // inside of words and numbers another piece than the best one needs so much of its chance. What is rarer there is no other
                       // thought, but a mistake in spelling or a wrong year
    enum Sort { NONE, LETTER, DIGIT };

    // What this text ends with, or begins with. Letters are those of scripts with spaces between the words.
    static Sort sort(std::string_view s, bool end) {
        size_t i = 0;
        if (s.empty()) return NONE;
        if (end)
            for (i = s.size() - 1; i && s.size() - i < 4 && (uint8_t(s[i]) & 0xC0) == 0x80;) i--;
        const uint8_t c = uint8_t(s[i]);
        if (c < 0x80) return (c | 32) >= 'a' && (c | 32) <= 'z' ? LETTER : c >= '0' && c <= '9' ? DIGIT : NONE;
        if (i + length(char(c)) > s.size()) return c >= 0xC3 && c < 0xE0 ? LETTER : NONE; // only its beginning
        const uint32_t x = code(s.substr(i, length(char(c))));
        return x >= 0xC0 && x < 0x900 && x != 0xD7 && x != 0xF7 ? LETTER : NONE;
    }

    // Would `best` or `next` go on with a word or a number that has begun? A number may also begin here.
    static bool within(Sort last, Sort best, Sort next) { return best == DIGIT || (last != NONE && (best == last || next == last)); }

    // Would `next` be one of these words after `before`? Programs, names, quotations and titles may have them, and so does a text that is
    // in this language.
    bool slips(std::string_view before, std::string_view next) const {
        const bool space = next.starts_with(' ');
        const std::string_view near = before.empty() ? past : before;
        if (next.size() < 3 || (!space && !near.empty() && !std::strchr(" \n", near.back()))) return false;
        const std::string word(next.substr(space));
        const bool capital = word[0] >= 'A' && word[0] <= 'Z';
        if (!listed(word)) return false;
        const auto count = [](std::string_view text, std::string_view x) {
            size_t n = 0;
            for (size_t i = 0; (i = text.find(x, i)) != text.npos; i += x.size()) n++;
            return n;
        };
        if ((count(past, "```") + count(before, "```")) % 2) return false;
        // The end of the text, from the beginning of a line on.
        std::string end(before.substr(before.size() - std::min<size_t>(before.size(), 600)));
        if (end.size() == before.size()) end.insert(0, past.substr(past.size() - std::min<size_t>(past.size(), 600)));
        std::string_view line = std::string_view(end).substr(end.rfind('\n') + 1);
        while (!line.empty() && std::strchr(" *-#", line[0]) && !line.starts_with("**")) line.remove_prefix(1); // of a list or a heading
        if (count(line, "**") % 2 || count(line, "*") % 2 || count(line, "`") % 2 || count(line, "\"") % 2 || count(line, "(") > count(line, ")") ||
            count(line, "\u201C") > count(line, "\u201D") || count(line, "\u201E") > count(line, "\u201C") || count(line, "\u00AB") > count(line, "\u00BB"))
            return false;
        // A capital letter in the middle of a sentence belongs to a name.
        if (const size_t last = line.find_last_not_of(" *_"); capital && last != line.npos && !std::strchr(".!?:", line[last])) return false;
        int found = 0; // of these words among the last 20
        std::string one;
        for (size_t i = end.size(), n = 0; i-- && n < 20;) {
            const char c = end[i];
            const bool letter = (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') || c & 0x80;
            if (letter) one.push_back(c >= 'A' && c <= 'Z' ? char(c + 32) : c);
            if ((letter && i) || one.empty()) continue;
            std::reverse(one.begin(), one.end());
            found += listed(one);
            one.clear();
            n++;
        }
        return found < 3;
    }

    // A script that not everybody can read, 1 to 31, or 0: Latin and Greek letters, digits, signs. Chinese and Japanese are one.
    static int script(uint32_t c) {
        struct Range {
            uint32_t from, to;
            int kind;
        };
        static constexpr Range range[] = {
            {0x0400, 0x052F, 1}, {0x0530, 0x058F, 2}, {0x0590, 0x05FF, 3}, {0x0600, 0x077F, 4}, {0x0780, 0x08FF, 5}, {0x0900, 0x0DFF, 6}, {0x0E00, 0x0EFF, 7},
            {0x0F00, 0x109F, 8}, {0x10A0, 0x10FF, 9}, {0x1100, 0x11FF, 10}, {0x1200, 0x1CFF, 8}, {0x2E80, 0x3011, 11}, {0x3040, 0x312F, 11}, {0x3130, 0x318F, 10}, {0x31A0, 0x31FF, 11},
            {0x3400, 0x4DBF, 11}, {0x4E00, 0x9FFF, 11}, {0xA000, 0xA6FF, 8}, {0xA840, 0xABFF, 8}, {0xAC00, 0xD7FF, 10},
            {0xF900, 0xFAFF, 11}, {0xFB1D, 0xFB4F, 3}, {0xFB50, 0xFDFF, 4}, {0xFE70, 0xFEFC, 4}, {0xFF01, 0xFF0F, 11}, {0xFF1A, 0xFF1F, 11}, {0xFF61, 0xFF9F, 11}, {0xFFA0, 0xFFDC, 10}, {0x20000, 0x3FFFF, 11}};
        const auto i = std::upper_bound(std::begin(range), std::end(range), c, [](uint32_t v, const Range& r) { return v < r.from; });
        return i != std::begin(range) && c <= i[-1].to ? i[-1].kind : 0;
    }
    // Is this character a small picture? Signs that belong to texts are none: arrows, check marks, suits of cards, music.
    static bool picture(uint32_t c) {
        static constexpr uint16_t range[][2] = {
            {0x20E3, 0x20E3}, {0x2139, 0x2139}, {0x231A, 0x231B}, {0x2328, 0x2328}, {0x23CF, 0x23CF}, {0x23E9, 0x23F3}, {0x23F8, 0x23FA},
            {0x25FD, 0x25FE}, {0x2600, 0x2604}, {0x260E, 0x260E}, {0x2614, 0x2615}, {0x2618, 0x2618}, {0x261D, 0x261D}, {0x2620, 0x2620},
            {0x2622, 0x2623}, {0x2626, 0x2626}, {0x262A, 0x262A}, {0x262E, 0x262F}, {0x2638, 0x263A}, {0x2648, 0x2653}, {0x2668, 0x2668},
            {0x267B, 0x267B}, {0x267E, 0x267F}, {0x2692, 0x2697}, {0x2699, 0x2699}, {0x269B, 0x269C}, {0x26A0, 0x26A1}, {0x26A7, 0x26A7},
            {0x26AA, 0x26AB}, {0x26B0, 0x26B1}, {0x26BD, 0x26BE}, {0x26C4, 0x26C5}, {0x26C8, 0x26C8}, {0x26CE, 0x26CF}, {0x26D1, 0x26D1},
            {0x26D3, 0x26D4}, {0x26E9, 0x26EA}, {0x26F0, 0x26F5}, {0x26F7, 0x26FA}, {0x26FD, 0x26FD}, {0x2702, 0x2702}, {0x2705, 0x2705},
            {0x2708, 0x270D}, {0x270F, 0x270F}, {0x2712, 0x2712}, {0x271D, 0x271D}, {0x2721, 0x2721}, {0x2728, 0x2728}, {0x2733, 0x2734},
            {0x2744, 0x2744}, {0x2747, 0x2747}, {0x274C, 0x274C}, {0x274E, 0x274E}, {0x2753, 0x2755}, {0x2757, 0x2757}, {0x2763, 0x2764},
            {0x2795, 0x2797}, {0x27A1, 0x27A1}, {0x27B0, 0x27B0}, {0x27BF, 0x27BF}, {0x2934, 0x2935}, {0x2B05, 0x2B07}, {0x2B1B, 0x2B1C},
            {0x2B50, 0x2B50}, {0x2B55, 0x2B55}, {0xFE0F, 0xFE0F}};
        if (c > 0xFFFF) return (c >= 0x1F000 && c < 0x1FB00) || (c >= 0xE0020 && c < 0xE0080);
        const auto i = std::upper_bound(std::begin(range), std::end(range), c, [](uint32_t v, const auto& r) { return v < r[0]; });
        return i != std::begin(range) && c <= i[-1][1];
    }

    // The emojis and the scripts of this text may be used.
    void allow(std::string_view text) {
        each(text, [&](std::string_view s, bool whole) {
            if (!whole) return true;
            const uint32_t c = code(s);
            if (picture(c) && std::find(known.begin(), known.end(), s) == known.end()) known.emplace_back(s);
            scripts |= 1u << script(c);
            return true;
        });
    }

    // Does this text have a letter of a script that is new?
    bool strange(std::string_view text) const {
        return !each(text, [&](std::string_view s, bool whole) { return !stranger(s, whole); });
    }

    // So much of all chances the first such letter of `next` needs after `before`. Behind another letter of its script it only goes on with a name or a
    // sentence. At the beginning of a line, behind a bracket, a quotation mark, a colon or a dash something may have its name in its own language. In the
    // middle of a sentence a model that knows many languages has slipped, also when it is rather sure of the letter.
    double needs(std::string_view before, std::string_view next) const {
        constexpr double SOME = .5, NEARLY_ALL = .97;
        std::string near(before.substr(before.size() - std::min<size_t>(before.size(), 40)));
        int kind = 0;
        each(next, [&](std::string_view s, bool whole) {
            if ((kind = stranger(s, whole))) return false;
            near += s;
            return true;
        });
        bool first = true, space = false; // nothing but spaces so far, and is there one?
        for (size_t end = near.size(), at; end; end = at) {
            for (at = end - 1; at && (uint8_t(near[at]) & 0xC0) == 0x80;) at--;
            const std::string_view s = std::string_view(near).substr(at, end - at);
            const auto one_of = [&](std::string_view signs) { return signs.find(s) != signs.npos; };
            if (s == "\n") return SOME;
            if (one_of(" \t")) {
                space = true;
                continue;
            }
            if (length(s[0]) != s.size()) return NEARLY_ALL; // only a part of a character
            if (script(code(s)) == kind) return 0;
            if (sort(s, false) == DIGIT && !first) { // 1. at the beginning of a line
                const size_t line = near.find_last_of("\n", at) + 1, from = near.find_first_not_of(" *#", line);
                if ((line || before.size() <= 40) && near.find_first_not_of("0123456789", from) > at) return SOME;
            }
            if (sort(s, false) != NONE) return NEARLY_ALL;
            const bool elided = s == "'" && at && sort(std::string_view(near).substr(0, at), true) != NONE; // dell'
            if (first && (one_of(":=|>#-\u2013\u2014") || (!space && !elided && one_of("([{<\"'`*_/~\u2018\u201C\u201E\u00AB\u2039")))) return SOME;
            first = false;
        }
        return before.size() > 40 ? NEARLY_ALL : SOME;
    }

    // Can `next` follow after a text that ends with `before`? The last character of both can be incomplete.
    bool fits(std::string_view before, std::string_view next) const {
        size_t open = 0; // bytes of it at the end of the text
        while (open < std::min<size_t>(3, before.size()) && (uint8_t(before[before.size() - 1 - open]) & 0xC0) == 0x80) open++;
        if (open < before.size() && length(before[before.size() - 1 - open]) > open + 1)
            open++;
        else
            open = 0;
        if (!open && std::all_of(next.begin(), next.end(), [](char c) { return !(c & 0x80); })) return true;
        return each(std::string(before.substr(before.size() - open)) + std::string(next), [&](std::string_view s, bool whole) {
            // Nearly all characters that begin like this are emojis.
            if (whole ? !picture(code(s)) : !s.starts_with("\xF0\x9F")) return true;
            return std::any_of(known.begin(), known.end(), [&](const std::string& k) { return k.starts_with(s); });
        });
    }

private:
    bool listed(const std::string& word) const { return std::binary_search(words.begin(), words.end(), word); }

    static size_t length(char first) {
        const uint8_t c = uint8_t(first);
        return c < 0xC0 ? 1 : c < 0xE0 ? 2 : c < 0xF0 ? 3 : 4;
    }

    // The script of this character if it is new, else 0. One of which only the beginning is there counts if most others with this beginning do.
    int stranger(std::string_view s, bool whole) const {
        const uint8_t c = uint8_t(s[0]);
        const int k = whole ? script(code(s)) : c >= 0xE3 && c < 0xEA ? 11 : c >= 0xEB && c < 0xEE ? 10 : c >= 0xD0 && c < 0xD4 ? 1 : 0;
        return scripts >> k & 1 ? 0 : k;
    }

    static uint32_t code(std::string_view s) {
        uint32_t c = s.size() < 2 ? uint8_t(s[0]) : uint8_t(s[0]) & (0x7F >> s.size());
        for (size_t i = 1; i < s.size(); i++) c = c << 6 | (uint8_t(s[i]) & 0x3F);
        return c;
    }

    // f(bytes of a character, are these all?) for all of them, until it says no.
    template <class F> static bool each(std::string_view text, F&& f) {
        for (size_t i = 0, n; i < text.size(); i += n) {
            n = length(text[i]);
            const bool whole = i + n <= text.size();
            if (!f(text.substr(i, n), whole)) return false;
        }
        return true;
    }

    std::vector<std::string> known;
    uint32_t scripts = 1;
};
} // namespace zd
