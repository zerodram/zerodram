#include "shelf.hpp"
#include "history.hpp"
#include "sha.hpp"
#include <atomic>
#include <cstdio>
#include <cstring>
#include <dirent.h>
#include <fcntl.h>
#include <functional>
#include <sys/stat.h>
#include <sys/statvfs.h>
#include <sys/time.h>
#include <unistd.h>

namespace zd {
namespace {
constexpr size_t PART = 1 << 20; // a state is read and written in pieces of this size
constexpr const char *END = ".read", *SEEN = ".seen"; // how the names of the files end
constexpr int64_t ALL_SEEN = 64 << 20;               // bytes for all texts that were recognised

struct Head {
    char magic[8];
    uint8_t model[32], who[32];
    int32_t kind, tokens, places, pieces;
    int32_t place[2];
    int64_t bytes;   // of the file
    uint8_t sum[32]; // of this with zeros here, and of what follows: the tokens, and the checksums of the pieces
};

// The last digit changes with every version that computes other states.
constexpr char MAGIC[9] = "ZDREAD01";

struct File {
    int f;
    explicit File(int file) : f(file) {}
    ~File() {
        if (f >= 0) close(f);
    }
    File(const File&) = delete;
    File& operator=(const File&) = delete;
};

std::string digest(const std::function<void(Sha&)>& of) {
    Sha s;
    of(s);
    uint8_t out[32];
    s.end(out);
    return std::string(reinterpret_cast<const char*>(out), 32);
}

std::string known_as(const std::string& who) {
    return digest([&](Sha& s) { s.add(reinterpret_cast<const uint8_t*>(who.data()), who.size()); });
}

std::string seal(Head h, const std::vector<int32_t>& token, const std::vector<uint32_t>& sum) {
    std::memset(h.sum, 0, sizeof h.sum);
    return digest([&](Sha& s) {
        s.add(reinterpret_cast<const uint8_t*>(&h), sizeof h);
        s.add(reinterpret_cast<const uint8_t*>(token.data()), token.size() * 4);
        s.add(reinterpret_cast<const uint8_t*>(sum.data()), sum.size() * 4);
    });
}

size_t start(const Head& h) { return whole_pages(sizeof h + (size_t(h.tokens) + size_t(h.pieces)) * 4); }

bool open_head(int f, Head& h) {
    struct stat s;
    return pread(f, &h, sizeof h, 0) == ssize_t(sizeof h) && !std::memcmp(h.magic, MAGIC, 8) && !fstat(f, &s) && s.st_size == h.bytes && h.tokens > 0 &&
           h.tokens < 1 << 24 && h.pieces > 0 && h.pieces < 1 << 24 && h.places >= 0 && h.places <= 2;
}

struct Entry {
    std::string path;
    int64_t bytes;
    double used;
};

std::vector<Entry> entries(const std::string& folder, const char* end = END) {
    std::vector<Entry> v;
    if (DIR* const d = opendir(folder.c_str())) {
        while (const dirent* e = readdir(d)) {
            const std::string name = e->d_name;
            struct stat s;
            if (name.size() <= std::strlen(end) || name.compare(name.size() - std::strlen(end), std::string::npos, end)) continue;
            const std::string path = folder + "/" + name;
            if (stat(path.c_str(), &s) || !S_ISREG(s.st_mode)) continue;
#if defined(__APPLE__)
            v.push_back({path, int64_t(s.st_size), double(s.st_mtimespec.tv_sec) + double(s.st_mtimespec.tv_nsec) * 1e-9});
#else
            v.push_back({path, int64_t(s.st_size), double(s.st_mtim.tv_sec) + double(s.st_mtim.tv_nsec) * 1e-9});
#endif
        }
        closedir(d);
    }
    std::sort(v.begin(), v.end(), [](const Entry& a, const Entry& b) { return a.used < b.used; });
    return v;
}

bool make_folder(const std::string& path) {
    for (size_t at = 1; at != std::string::npos;) {
        at = path.find('/', at + 1);
        mkdir(path.substr(0, at).c_str(), 0700); // it may be there already
    }
    return !access(path.c_str(), W_OK);
}

// A file with a text that was recognised.
struct Seen {
    char magic[8];
    uint8_t who[32], sum[32]; // of the text
};
constexpr char MAGIC_SEEN[9] = "ZDSEEN01";

std::string hex(const std::string& digest) {
    char o[33];
    for (size_t i = 0; i < 16; i++) std::snprintf(o + 2 * i, 3, "%02x", uint8_t(digest[i]));
    return o;
}

int64_t room(const std::string& folder) {
    struct statvfs s;
    return statvfs(folder.c_str(), &s) ? 0 : int64_t(s.f_bavail) * int64_t(s.f_frsize);
}
} // namespace

std::string Shelf::usual() {
    if (const char* own = std::getenv("ZERODRAM_CACHE"); own && *own) return own;
    const char* const home = std::getenv("HOME");
    if (!home || !*home) return "";
#if defined(__APPLE__)
    return std::string(home) + "/Library/Caches/ZeroDRAM/readings";
#else
    const char* const cache = std::getenv("XDG_CACHE_HOME");
    return (cache && *cache ? std::string(cache) : std::string(home) + "/.cache") + "/zerodram/readings";
#endif
}

size_t Shelf::state() const { return m.shape ? m.shape->state_bytes() : 0; }
size_t Shelf::record() const { return m.shape ? m.shape->bytes : m.segment; }

Shelf::Shelf(zd_model& model, std::string where, int64_t bytes) : m(model), folder(std::move(where)), limit(bytes) {
    if (m.card || !m.compact || folder.empty() || !make_folder(folder)) limit = 0;
    if (!limit) return;
    for (const Entry& e : entries(folder)) {
        const File file(open(e.path.c_str(), O_RDONLY | O_CLOEXEC));
        Head h;
        if (file.f < 0 || !open_head(file.f, h)) {
            unlink(e.path.c_str()); // of another version
            continue;
        }
        if (std::memcmp(h.model, m.h.digest, 32)) continue;
        Text t{e.path, std::vector<int32_t>(size_t(h.tokens)), {h.place, h.place + h.places}, std::string(reinterpret_cast<const char*>(h.who), 32)};
        const ssize_t n = ssize_t(t.token.size() * 4);
        if (pread(file.f, t.token.data(), size_t(n), sizeof h) == n) text.push_back(std::move(t));
    }
}

void Shelf::drop(size_t i) {
    unlink(text[i].path.c_str());
    text.erase(text.begin() + ptrdiff_t(i));
}

Shelf::Found Shelf::find(const std::vector<int64_t>& token, const std::string* who) {
    Found best;
    const std::string from = who ? known_as(*who) : "";
    for (size_t i = 0; i < text.size(); i++) {
        const Text& t = text[i];
        if (who && t.who != from) continue;
        // The last token of a question is always computed.
        const size_t most = std::min(t.token.size(), token.size() - 1);
        const int same = int(std::mismatch(t.token.begin(), t.token.begin() + ptrdiff_t(most), token.begin()).first - t.token.begin());
        int n = 0;
        if (t.place.empty())
            n = same / R * R;
        else
            for (const int p : t.place)
                if (p <= same) n = std::max(n, p);
        if (n > best.tokens) best = {n, i};
    }
    return best;
}

Shelf::Result Shelf::fetch(zd_session& s, const Found& found) {
    const Text t = text[found.text];
    try {
        const File file(open(t.path.c_str(), O_RDONLY | O_CLOEXEC));
        need(file.f >= 0, "gone");
#if defined(__APPLE__)
        fcntl(file.f, F_NOCACHE, 1);
#endif
        Head h;
        need(open_head(file.f, h) && !std::memcmp(h.model, m.h.digest, 32) && size_t(h.tokens) == t.token.size(), "damaged");
        std::vector<uint32_t> sum(size_t(h.pieces));
        transfer(file.f, false, reinterpret_cast<uint8_t*>(sum.data()), sum.size() * 4, int64_t(sizeof h + t.token.size() * 4), "damaged");
        need(!std::memcmp(seal(h, t.token, sum).data(), h.sum, 32), "damaged");
        const size_t one = state(), each = record(), parts = (one + PART - 1) / PART, from = start(h),
                     number = size_t(std::find(t.place.begin(), t.place.end(), found.tokens) - t.place.begin()),
                     records = size_t(found.tokens + R - 1) / R, before = t.place.size() * parts;
        need(before + records <= sum.size() && size_t(h.bytes) == from + t.place.size() * one + (sum.size() - before) * each, "damaged");
        Lease z(&m);
        if (s.past)
            s.past->begin(found.tokens, t.token.data(), m.feed ? m.store.get() : nullptr);
        else
            s.begin(found.tokens);
        std::atomic<bool> bad{false};
        z->pool.run(int((s.past ? parts : 0) + records), [&](int i, int) {
            try {
                std::vector<uint8_t> own;
                uint8_t* p;
                size_t n, at, piece;
                if (const size_t k = size_t(i); s.past && k < parts) {
                    p = s.past->state_at(found.tokens) + k * PART;
                    n = std::min(PART, one - k * PART);
                    at = from + number * one + k * PART;
                    piece = number * parts + k;
                } else {
                    const size_t b = k - (s.past ? parts : 0);
                    if (!s.past) own.resize(each);
                    p = s.past ? s.past->records(int(b)) : own.data();
                    n = each;
                    at = from + t.place.size() * one + b * each;
                    piece = before + b;
                }
                transfer(file.f, false, p, n, int64_t(at), "damaged");
                need(crc32c(p, n) == sum[piece], "damaged");
                if (!s.past) s.accept(i, p);
            } catch (const std::exception&) { bad = true; }
        });
        need(!bad, "damaged");
        if (s.past)
            s.past->begun();
        else
            s.stored = found.tokens;
        s.n = found.tokens;
        utimes(t.path.c_str(), nullptr); // it was used now
        return DONE;
    } catch (const std::exception& e) {
        if (!std::strcmp(e.what(), NO_ROOM)) return NO_MEMORY;
        drop(found.text);
        return GONE;
    }
}

void Shelf::keep(zd_session& s, const std::vector<int64_t>& token, int count, const std::string& who) {
    if (!limit) return;
    std::string path;
    try {
        std::vector<int> place = s.past ? s.past->places(count) : std::vector<int>{count / R * R};
        if (place.size() > 2) place.erase(place.begin(), place.end() - 2);
        const int all = place.empty() ? 0 : place.back();
        if (all < LEAST) return;
        for (const Text& t : text)
            if (int(t.token.size()) >= all && std::equal(token.begin(), token.begin() + all, t.token.begin()) &&
                (t.place.empty() || std::find(t.place.begin(), t.place.end(), all) != t.place.end()))
                return;
        if (!s.past) place.clear();
        const size_t one = state(), each = record(), parts = (one + PART - 1) / PART, records = size_t(all + R - 1) / R;
        Head h{};
        std::memcpy(h.magic, MAGIC, 8);
        std::memcpy(h.model, m.h.digest, 32);
        const std::string from = known_as(who);
        std::memcpy(h.who, from.data(), 32);
        h.kind = int32_t(m.h.kind);
        h.tokens = all;
        h.places = int32_t(place.size());
        std::copy(place.begin(), place.end(), h.place);
        h.pieces = int32_t(place.size() * parts + records);
        h.bytes = int64_t(start(h) + place.size() * one + records * each);
        // Room for it: a tenth of what is free on the disk, and never more than the limit.
        std::vector<Entry> there = entries(folder);
        int64_t used = 0;
        for (const Entry& e : there) used += e.bytes;
        const int64_t most = std::min(limit, used + room(folder) / 10);
        if (h.bytes > most / 2) return;
        for (size_t i = 0; i < there.size() && used + h.bytes > most; i++) {
            used -= there[i].bytes;
            unlink(there[i].path.c_str());
            std::erase_if(text, [&](const Text& t) { return t.path == there[i].path; });
        }
        Text t{"", std::vector<int32_t>(token.begin(), token.begin() + all), place, from};
        const std::string name = digest([&](Sha& x) {
            x.add(m.h.digest, 32);
            x.add(reinterpret_cast<const uint8_t*>(t.token.data()), t.token.size() * 4);
        });
        t.path = folder + "/" + hex(name) + END;
        path = t.path + ".new";
        const File file(open(path.c_str(), O_RDWR | O_CREAT | O_TRUNC | O_CLOEXEC, 0600));
        need(file.f >= 0, "no file");
#if defined(__APPLE__)
        fcntl(file.f, F_NOCACHE, 1);
#endif
        std::vector<uint32_t> sum(size_t(h.pieces));
        std::atomic<bool> bad{false};
        {
            Lease z(&m);
            z->pool.run(h.pieces, [&](int i, int) {
                try {
                    std::vector<uint8_t> own;
                    const uint8_t* p;
                    size_t n, at;
                    if (const size_t k = size_t(i), before = place.size() * parts; k < before) {
                        p = s.past->state_at(place[k / parts]) + k % parts * PART;
                        n = std::min(PART, one - k % parts * PART);
                        at = k / parts * one + k % parts * PART;
                    } else {
                        const size_t b = k - before;
                        if (s.past)
                            p = s.past->records(int(b));
                        else {
                            own.resize(each);
                            for (int l = 0; l < int(m.h.layers); l++) s.fetch(l, int(b), 0, m.width(l), own.data() + m.place[size_t(l)]);
                            p = own.data();
                        }
                        n = each;
                        at = place.size() * one + b * each;
                    }
                    sum[size_t(i)] = crc32c(p, n);
                    transfer(file.f, true, const_cast<uint8_t*>(p), n, int64_t(start(h) + at), "no room");
                } catch (const std::exception&) { bad = true; }
            });
        }
        need(!bad, "no room");
        std::memcpy(h.sum, seal(h, t.token, sum).data(), 32);
        transfer(file.f, true, reinterpret_cast<uint8_t*>(t.token.data()), t.token.size() * 4, sizeof h, "no room");
        transfer(file.f, true, reinterpret_cast<uint8_t*>(sum.data()), sum.size() * 4, int64_t(sizeof h + t.token.size() * 4), "no room");
        transfer(file.f, true, reinterpret_cast<uint8_t*>(&h), sizeof h, 0, "no room");
        need(!std::rename(path.c_str(), t.path.c_str()), "no file");
        std::erase_if(text, [&](const Text& o) { return o.path == t.path; });
        text.push_back(std::move(t));
    } catch (const std::exception&) { // the text will be read again
        if (!path.empty()) unlink(path.c_str());
    }
}

void Shelf::forget(const std::string& folder, const std::string* who) {
    const std::string from = who ? known_as(*who) : "";
    for (const Entry& e : entries(folder)) {
        if (who) {
            const File file(open(e.path.c_str(), O_RDONLY | O_CLOEXEC));
            Head h;
            if (file.f < 0 || !open_head(file.f, h) || std::memcmp(h.who, from.data(), 32)) continue;
        }
        unlink(e.path.c_str());
    }
    for (const Entry& e : entries(folder, SEEN)) {
        const File file(open(e.path.c_str(), O_RDONLY | O_CLOEXEC));
        Seen h;
        if (!who || file.f < 0 || pread(file.f, &h, sizeof h, 0) != ssize_t(sizeof h) || !std::memcmp(h.who, from.data(), 32)) unlink(e.path.c_str());
    }
}

int64_t Shelf::size(const std::string& folder) {
    int64_t n = 0;
    for (const char* const end : {END, SEEN})
        for (const Entry& e : entries(folder, end)) n += e.bytes;
    return n;
}

std::string Shelf::recognised(const std::string& folder, const std::string& key) {
    const std::string path = folder + "/" + hex(known_as(key)) + SEEN;
    const File file(open(path.c_str(), O_RDONLY | O_CLOEXEC));
    struct stat s;
    Seen h;
    if (file.f < 0 || fstat(file.f, &s) || s.st_size <= off_t(sizeof h) || s.st_size > ALL_SEEN) return "";
    std::string text(size_t(s.st_size) - sizeof h, '\0');
    try {
        transfer(file.f, false, reinterpret_cast<uint8_t*>(&h), sizeof h, 0, "damaged");
        transfer(file.f, false, reinterpret_cast<uint8_t*>(text.data()), text.size(), sizeof h, "damaged");
    } catch (const std::exception&) { return ""; }
    if (std::memcmp(h.magic, MAGIC_SEEN, 8) || std::memcmp(h.sum, known_as(text).data(), 32)) return "";
    utimes(path.c_str(), nullptr); // it was used now
    return text;
}

void Shelf::recognised(const std::string& folder, const std::string& key, const std::string& who, const std::string& text) {
    if (folder.empty() || int64_t(text.size()) > ALL_SEEN / 4 || !make_folder(folder)) return;
    std::vector<Entry> there = entries(folder, SEEN);
    int64_t used = int64_t(text.size());
    for (const Entry& e : there) used += e.bytes;
    for (size_t i = 0; i < there.size() && used > ALL_SEEN; i++) {
        used -= there[i].bytes;
        unlink(there[i].path.c_str());
    }
    Seen h;
    std::memcpy(h.magic, MAGIC_SEEN, 8);
    std::memcpy(h.who, known_as(who).data(), 32);
    std::memcpy(h.sum, known_as(text).data(), 32);
    const std::string path = folder + "/" + hex(known_as(key)) + SEEN, part = path + ".new";
    try {
        const File file(open(part.c_str(), O_WRONLY | O_CREAT | O_TRUNC | O_CLOEXEC, 0600));
        need(file.f >= 0, "no file");
        transfer(file.f, true, reinterpret_cast<uint8_t*>(&h), sizeof h, 0, "no room");
        transfer(file.f, true, reinterpret_cast<uint8_t*>(const_cast<char*>(text.data())), text.size(), sizeof h, "no room");
        need(!std::rename(part.c_str(), path.c_str()), "no file");
    } catch (const std::exception&) { unlink(part.c_str()); }
}
} // namespace zd
