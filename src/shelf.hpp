// Long texts that a model has read. What it knows after them stays in files, so nobody waits for the same document twice: not in
// another conversation, and not after the program has been started again.
//
// A file has the tokens of a text, the records of all of them, and the states at one or two places where a conversation can go on
// from there. Long conversations have files of their own for the records, see attic.hpp. Then the file of the text has the names and
// the keys of these, so what has been written once stays where it is, and the conversation can go on from it. A file belongs to one
// weight file. The texts that were not used for the longest time go when there are too many, and all that came from a conversation
// go when it is deleted.
#pragma once
#include "session.hpp"
#include <string>
#include <vector>

namespace zd {
class Shelf {
public:
    static constexpr int LEAST = 2048; // shorter texts are read again
    static constexpr int BRIEF = 96;   // but not those that many requests begin with, such as instructions. They belong to nobody
    static constexpr int MANY = 48;    // so many of these stay, the last ones that were used

    // bytes: for all files in the folder, those of other models too.
    Shelf(zd_model&, std::string folder, int64_t bytes);

    struct Found {
        int tokens = 0; // so many of the first ones need not be read
        size_t text = 0;
        int least = LEAST; // it is worth it if so many more than those in memory need not be read
    };

    // who: only texts from there and those that belong to nobody, or null.
    Found find(const std::vector<int64_t>& token, const std::string* who, int same = 0);
    // A new conversation continues from there. Otherwise it cannot be used: the file is gone or damaged, or there is no memory.
    enum Result { DONE, GONE, NO_MEMORY };
    Result fetch(zd_session&, const Found&);
    // Keeps what a conversation knows after its first `count` tokens, or a few less. before: so many were kept the last time. who: the
    // name of the conversation, null: it belongs to none, and may be short. False: these are not enough more for so much writing.
    bool keep(zd_session&, const std::vector<int64_t>& token, int count, int before, const std::string* who, double start = 0); // start: of the answer, see now()

    // For all models: removes the texts that came from there, or all of them, and tells how many bytes there are.
    static void forget(const std::string& folder, const std::string* who);
    static int64_t size(const std::string& folder);
    static std::string usual(); // the folder

    // What was recognised in a document stays there, too, for the next time. key: the document. Nothing: "".
    static std::string recognised(const std::string& folder, const std::string& key);
    static void recognised(const std::string& folder, const std::string& key, const std::string& who, const std::string& text);

private:
    struct Text {
        std::string path;
        std::vector<int32_t> token;
        std::vector<int> place; // of the states. None: everywhere. Without states: from the first one on
        std::string who;        // see head()
    };

    void drop(const std::string& path);
    int until(const Text&, int same) const; // the longest beginning of its first `same` tokens after which a conversation can go on
    size_t state() const;  // bytes of one
    size_t record() const; // bytes for 32 tokens
    size_t upto(size_t records, size_t less) const;

    zd_model& m;
    std::string folder;
    int64_t limit;
    std::vector<Text> text; // of this model
};
} // namespace zd
