#include "shelf.hpp"
#include "attic.hpp"
#include "cache.hpp"
#include "sha.hpp"
#include <atomic>
#include <chrono>
#include <cstdio>
#include <cstring>
#include <dirent.h>
#include <fcntl.h>
#include <functional>
#include <map>
#include <mutex>
#include <sys/file.h>
#include <sys/stat.h>
#include <sys/statvfs.h>
#include <sys/time.h>
#include <unistd.h>

namespace zd {
namespace {
constexpr size_t PART = 1 << 20; // a state is read and written in pieces of this size
constexpr size_t TURN = 256;     // records that are read together
constexpr const char *END = ".read", *SEEN = ".seen", *NEW = ".new"; // how the names of the files end
constexpr int64_t ALL_SEEN = 64 << 20;               // bytes for all texts that were recognised

struct Head {
    char magic[8];
    uint8_t model[32], who[32];
    int32_t kind, tokens, places, pieces;
    int32_t place[2];
    int64_t bytes;   // of the file
    uint8_t sum[32]; // of this with zeros here, and of what follows: the tokens, and the checksums of the pieces
};

// The last digit changes with every version that computes other states. 02: records are in other files, see Elsewhere. Then these
// follow the head, and the places in them come between the states and the other records.
constexpr char MAGIC[9] = "ZDREAD01", MORE[9] = "ZDREAD02";
struct More {
    int32_t files, tokens;
    int64_t bytes;
};
struct Name {
    char name[40]; // without folder and end
    uint8_t key[sizeof(Cipher::key)];
};
constexpr int FILES = 1 << 12; // more than there can be

std::mutex gate;                    // held while a text gets its name, and while texts go
std::map<std::string, double> gone; // whose texts were deleted, and when. "": all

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

const std::string& nobody() { // whose the texts are that belong to no conversation
    static const std::string all = known_as(std::string("\0all", 4));
    return all;
}

struct Front {
    Head h{};
    More more{};
    std::vector<Name> name;

    size_t extra() const { return more.files ? sizeof more + name.size() * sizeof(Name) : 0; }
    size_t tokens() const { return sizeof h + extra(); } // where they are
    size_t sums() const { return tokens() + size_t(h.tokens) * 4; }
    size_t start() const { return whole_pages(sums() + size_t(h.pieces) * 4); }
    size_t parts() const { return (size_t(more.bytes) + PART - 1) / PART; } // pieces of the places

    std::string seal(const std::vector<int32_t>& token, const std::vector<uint32_t>& sum) const {
        Head own = h;
        std::memset(own.sum, 0, sizeof own.sum);
        return digest([&](Sha& s) {
            s.add(reinterpret_cast<const uint8_t*>(&own), sizeof own);
            if (more.files) {
                s.add(reinterpret_cast<const uint8_t*>(&more), sizeof more);
                s.add(reinterpret_cast<const uint8_t*>(name.data()), name.size() * sizeof(Name));
            }
            s.add(reinterpret_cast<const uint8_t*>(token.data()), token.size() * 4);
            s.add(reinterpret_cast<const uint8_t*>(sum.data()), sum.size() * 4);
        });
    }

    bool open(int f) {
        struct stat s;
        if (pread(f, &h, sizeof h, 0) != ssize_t(sizeof h) || fstat(f, &s) || s.st_size != h.bytes || h.tokens <= 0 || h.tokens >= 1 << 24 || h.pieces <= 0 ||
            h.pieces >= 1 << 24 || h.places < 0 || h.places > 2)
            return false;
        if (!std::memcmp(h.magic, MAGIC, 8)) return true;
        if (std::memcmp(h.magic, MORE, 8) || pread(f, &more, sizeof more, sizeof h) != ssize_t(sizeof more) || more.files < 1 || more.files > FILES ||
            more.tokens <= 0 || more.tokens > h.tokens || more.bytes <= 0 || more.bytes > h.bytes)
            return false;
        name.resize(size_t(more.files));
        const ssize_t n = ssize_t(name.size() * sizeof(Name));
        return pread(f, name.data(), size_t(n), sizeof h + sizeof more) == n &&
               std::all_of(name.begin(), name.end(), [](const Name& i) { return !i.name[sizeof i.name - 1] && !std::strchr(i.name, '/'); });
    }
};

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

bool make_folder(const std::string& path) { return Cache::make(path); }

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

// The texts of all models, the oldest first, and how many bytes they take together with the files that they need.
struct Texts {
    struct One {
        Entry entry;
        std::string who;
        std::vector<std::string> needs;
    };
    std::vector<One> text;
    std::map<std::string, int64_t> file; // of these, the sizes

    explicit Texts(const std::string& folder) {
        for (Entry& e : entries(folder)) {
            const File f(open(e.path.c_str(), O_RDONLY | O_CLOEXEC));
            Front o;
            One t{std::move(e), "", {}};
            if (f.f >= 0 && o.open(f.f)) {
                t.who.assign(reinterpret_cast<const char*>(o.h.who), sizeof o.h.who);
                for (const Name& i : o.name) t.needs.push_back(folder + "/" + i.name + PAST);
            }
            text.push_back(std::move(t));
        }
        for (const Entry& e : entries(folder, PAST)) file[e.path] = e.bytes;
    }
    bool needed(const std::string& path) const {
        return std::any_of(text.begin(), text.end(), [&](const One& t) { return std::find(t.needs.begin(), t.needs.end(), path) != t.needs.end(); });
    }
    int64_t bytes() const {
        int64_t n = 0;
        for (const One& t : text) n += t.entry.bytes;
        for (const auto& [path, size] : file) n += needed(path) * size;
        return n;
    }
    // Removes one, and what only this one needs.
    void drop(size_t i) {
        const One t = std::move(text[i]);
        text.erase(text.begin() + ptrdiff_t(i));
        unlink(t.entry.path.c_str());
        for (const std::string& path : t.needs)
            if (!needed(path)) {
                unlink(path.c_str()); // a conversation that has it open can still read it
                file.erase(path);
            }
    }
};

// Removes files that no text needs and no conversation has open: a program that did not come to its end has left them.
void sweep(const std::string& folder) {
    const Texts all(folder);
    for (const auto& [path, size] : all.file) {
        if (all.needed(path)) continue;
        const File f(open(path.c_str(), O_RDONLY | O_CLOEXEC));
        if (f.f >= 0 && !flock(f.f, LOCK_EX | LOCK_NB)) unlink(path.c_str());
    }
    timeval now;
    gettimeofday(&now, nullptr);
    for (const Entry& e : entries(folder, NEW))
        if (e.used < double(now.tv_sec) - 3600) unlink(e.path.c_str());
}

int64_t room(const std::string& folder) {
    struct statvfs s;
    return statvfs(folder.c_str(), &s) ? 0 : int64_t(s.f_bavail) * int64_t(s.f_frsize);
}
} // namespace

std::string Shelf::usual() { return Cache::folder(); }

size_t Shelf::state() const { return m.shape ? m.shape->state_bytes() : 0; }
size_t Shelf::record() const { return m.shape ? m.shape->bytes : m.segment; }

Shelf::Shelf(zd_model& model, std::string where, int64_t bytes) : m(model), folder(std::move(where)), limit(bytes) {
    if (m.card || !m.compact || m.skip > m.h.share || folder.empty() || !make_folder(folder)) limit = 0; // with --skip the states are others
    if (!limit) return;
    for (const Entry& e : entries(folder)) {
        const File file(open(e.path.c_str(), O_RDONLY | O_CLOEXEC));
        Front o;
        if (file.f < 0 || !o.open(file.f)) {
            unlink(e.path.c_str()); // of another version
            continue;
        }
        const Head& h = o.h;
        if (std::memcmp(h.model, m.self(), 32) || (!o.name.empty() && !m.feed)) continue; // without a limit of the memory nothing can be in other files
        Text t{e.path, std::vector<int32_t>(size_t(h.tokens)), {h.place, h.place + h.places}, std::string(reinterpret_cast<const char*>(h.who), 32)};
        const ssize_t n = ssize_t(t.token.size() * 4);
        if (pread(file.f, t.token.data(), size_t(n), off_t(o.tokens())) == n) text.push_back(std::move(t));
    }
    sweep(folder);
    if (m.shape) m.shape->files(folder);
}

void Shelf::drop(const std::string& path) {
    Texts all(folder);
    for (size_t i = 0; i < all.text.size(); i++)
        if (all.text[i].entry.path == path) {
            all.drop(i);
            break;
        }
    std::erase_if(text, [&](const Text& t) { return t.path == path; });
}

Shelf::Found Shelf::find(const std::vector<int64_t>& token, const std::string* who, int same) {
    std::erase_if(text, [](const Text& t) { struct stat s; return stat(t.path.c_str(), &s) != 0; }); // it was deleted
    Found best;
    const std::string from = who ? known_as(*who) : "";
    for (size_t i = 0; i < text.size(); i++) {
        const Text& t = text[i];
        if (who && t.who != from && t.who != nobody()) continue;
        // The last token of a question is always computed.
        const size_t most = std::min(t.token.size(), token.size() - 1);
        const int n = until(t, int(std::mismatch(t.token.begin(), t.token.begin() + ptrdiff_t(most), token.begin()).first - t.token.begin()));
        if (const int least = t.who == nobody() ? BRIEF : LEAST; n > best.tokens && n >= same + least) best = {n, i, least};
    }
    return best;
}

int Shelf::until(const Text& t, int same) const {
    int n = 0;
    if (t.place.empty() || (!m.shape && same / R * R >= t.place[0])) return same / R * R;
    for (const int p : t.place)
        if (m.shape && p <= same) n = std::max(n, p);
    return n;
}

// Bytes of the first records of a file. The first `less` have only the layers that see all tokens, see zd_session::since().
size_t Shelf::upto(size_t records, size_t less) const { return records * record() - std::min(records, less) * (m.segment - m.lasting); }

Shelf::Result Shelf::fetch(zd_session& s, const Found& found) {
    const Text t = text[found.text];
    try {
        const File file(open(t.path.c_str(), O_RDONLY | O_CLOEXEC));
        need(file.f >= 0, "gone");
#if defined(__APPLE__)
        fcntl(file.f, F_NOCACHE, 1);
#endif
        Front o;
        need(o.open(file.f) && !std::memcmp(o.h.model, m.self(), 32) && size_t(o.h.tokens) == t.token.size(), "damaged");
        std::vector<uint32_t> sum(size_t(o.h.pieces));
        transfer(file.f, false, reinterpret_cast<uint8_t*>(sum.data()), sum.size() * 4, int64_t(o.sums()), "damaged");
        need(!std::memcmp(o.seal(t.token, sum).data(), o.h.sum, 32), "damaged");
        const size_t one = state(), each = record(), parts = (one + PART - 1) / PART, from = o.start(),
                     number = size_t(std::find(t.place.begin(), t.place.end(), found.tokens) - t.place.begin()),
                     records = size_t(found.tokens + R - 1) / R, places = from + t.place.size() * one, first = size_t(o.more.tokens) / R,
                     start = places + size_t(o.more.bytes), others = t.place.size() * parts + o.parts(),
                     less = s.past || t.place.empty() ? 0 : size_t(s.low(t.place[0]));
        need(others + records <= sum.size() + first && size_t(o.h.bytes) == start + upto(sum.size() - others, less), "damaged");
        Lease z(&m);
        Store* const lender = s.past && m.feed ? m.store.get() : nullptr;
        if (s.past)
            s.past->begin(found.tokens, t.token.data(), lender);
        else {
            s.begin(found.tokens);
            if (less) s.miss(int(less));
        }
        std::atomic<bool> bad{false};
        const auto piece = [&](uint8_t* p, size_t n, size_t at, size_t number) {
            transfer(file.f, false, p, n, int64_t(at), "damaged");
            need(crc32c(p, n) == sum[number], "damaged");
        };
        if (s.past)
            z->pool.run(int(parts), [&](int i, int) {
                const size_t k = size_t(i);
                try {
                    piece(s.past->state_at(found.tokens) + k * PART, std::min(PART, one - k * PART), from + number * one + k * PART, number * parts + k);
                } catch (const std::exception&) { bad = true; }
            });
        need(!bad, "damaged");
        if (o.more.files) {
            Elsewhere other{o.more.tokens, {}, std::vector<uint8_t>(size_t(o.more.bytes))};
            for (size_t k = 0; k < o.parts(); k++)
                piece(other.place.data() + k * PART, std::min(PART, other.place.size() - k * PART), places + k * PART, t.place.size() * parts + k);
            for (const Name& i : o.name) {
                Cipher key;
                std::memcpy(key.key, i.key, sizeof key.key);
                other.file.push_back(std::make_shared<Spool>(folder + "/" + i.name + PAST, key));
            }
            s.past->begin(other, lender, z->pool);
        }
        // A conversation may have to put the first records away before there is room for the next ones.
        for (size_t b = first, e; b < records && !bad; b = e) {
            e = s.past ? std::min(records, b + TURN) : records;
            if (s.past) s.past->grow(int(std::min(e * R, size_t(found.tokens))), lender);
            z->pool.run(int(e - b), [&](int i, int) {
                const size_t k = b + size_t(i);
                try {
                    std::vector<uint8_t> own(k < less ? m.lasting : each);
                    piece(own.data(), own.size(), start + upto(k - first, less), others + k - first);
                    s.past ? s.past->load(int(k), own.data()) : s.accept(int(k), own.data());
                } catch (const std::exception&) { bad = true; }
            });
            if (s.past && !bad) s.past->thin(lender, z->pool);
        }
        need(!bad, "damaged");
        if (s.past)
            s.past->begun();
        else
            s.stored = found.tokens;
        s.n = found.tokens;
        if (m.flare) m.flare->greet(s.trace, t.token);
        utimes(t.path.c_str(), nullptr); // it was used now
        return DONE;
    } catch (const std::exception& e) {
        if (!std::strcmp(e.what(), NO_ROOM)) return NO_MEMORY;
        drop(t.path);
        return GONE;
    }
}

bool Shelf::keep(zd_session& s, const std::vector<int64_t>& token, int count, int before, const std::string* who, double start) {
    if (!limit) return true;
    std::string path;
    try {
        std::vector<int> place = s.past ? s.past->places(count) : std::vector<int>{count / R * R};
        const int since = s.past ? 0 : s.since(place[0]);
        if (const size_t few = who ? 2 : 1; place.size() > few) place.erase(place.begin(), place.end() - ptrdiff_t(few));
        const int all = place.empty() ? 0 : place.back();
        if (all < (who ? LEAST : BRIEF) || since > all) return true;
        if (who) { // an answer is stopped when its chat is deleted: then nothing has to be written
            std::lock_guard<std::mutex> g(gate);
            if (std::max(gone[known_as(*who)], gone[""]) > start) return true;
        }
        for (const Text& t : text)
            if ((who || t.who == nobody()) && int(t.token.size()) >= all && std::equal(token.begin(), token.begin() + all, t.token.begin()) && until(t, all) == all && !access(t.path.c_str(), F_OK)) return true;
        if (!s.past) place.clear();
        if (since) place = {since, all};
        const size_t one = state(), each = record(), parts = (one + PART - 1) / PART, records = size_t(all + R - 1) / R, less = since ? size_t(s.low(since)) : 0;
        // Room for it: a fifth of what is free on the disk, and never more than the limit. A text that takes most of this is one that nobody
        // wants to wait for twice.
        const int64_t most = std::min(limit, Texts(folder).bytes() + room(folder) / 5);
        if (int64_t(place.size() * one + upto(records, less)) > most) return true;
        Text t{"", std::vector<int32_t>(token.begin(), token.begin() + all), place, who ? known_as(*who) : nobody()};
        Front o;
        Elsewhere other;
        std::vector<uint32_t> sum;
        size_t first;
        {
            Lease z(&m);
            if (s.past && who) other = s.past->elsewhere(all, m.feed ? m.store.get() : nullptr, z->pool);
            // What has no file of its own is written each time, so not for a few more tokens.
            const int own = all - other.tokens;
            if (own > 2 * Attic::SPAN && all - before < own / 4) return false;
            first = size_t(other.tokens) / R;
            Head& h = o.h;
            std::memcpy(h.magic, other.tokens ? MORE : MAGIC, 8);
            std::memcpy(h.model, m.self(), 32);
            std::memcpy(h.who, t.who.data(), 32);
            h.kind = int32_t(m.h.kind);
            h.tokens = all;
            h.places = int32_t(place.size());
            std::copy(place.begin(), place.end(), h.place);
            if (other.tokens) {
                need(other.file.size() <= size_t(FILES), "too many files");
                o.more = {int32_t(other.file.size()), other.tokens, int64_t(other.place.size())};
                for (const auto& f : other.file) {
                    Name i{};
                    const std::string name = f->path.substr(folder.size() + 1, f->path.size() - folder.size() - 1 - std::strlen(PAST));
                    need(name.size() < sizeof i.name, "no file");
                    std::memcpy(i.name, name.data(), name.size());
                    std::memcpy(i.key, f->cipher.key, sizeof i.key);
                    o.name.push_back(i);
                    fsync(f->f);
                }
            }
            const size_t states = place.size() * parts, others = states + o.parts();
            h.pieces = int32_t(others + records - first);
            h.bytes = int64_t(o.start() + place.size() * one + other.place.size() + upto(records - first, less));
            const std::string name = digest([&](Sha& x) {
                x.add(m.self(), 32);
                x.add(reinterpret_cast<const uint8_t*>(t.token.data()), t.token.size() * 4);
            });
            t.path = folder + "/" + hex(name) + END;
            path = t.path + NEW;
            const File file(open(path.c_str(), O_RDWR | O_CREAT | O_TRUNC | O_CLOEXEC, 0600));
            need(file.f >= 0, "no file");
#if defined(__APPLE__)
            fcntl(file.f, F_NOCACHE, 1);
#endif
            sum.resize(size_t(h.pieces));
            std::atomic<bool> bad{false};
            z->pool.run(h.pieces, [&](int i, int) {
                try {
                    std::vector<uint8_t> record;
                    const uint8_t* p;
                    size_t n, at;
                    if (const size_t k = size_t(i); k < states) {
                        p = s.past->state_at(place[k / parts]) + k % parts * PART;
                        n = std::min(PART, one - k % parts * PART);
                        at = k / parts * one + k % parts * PART;
                    } else if (k < others) {
                        p = other.place.data() + (k - states) * PART;
                        n = std::min(PART, other.place.size() - (k - states) * PART);
                        at = place.size() * one + (k - states) * PART;
                    } else {
                        const size_t b = first + k - others;
                        n = b < less ? m.lasting : each;
                        record.resize(n);
                        if (s.past) s.past->save(int(b), record.data());
                        uint8_t* to = record.data();
                        for (int l = 0; l < int(m.h.layers) && !s.past; l++) {
                            if (b < less && m.sight(l)) continue;
                            s.fetch(l, int(b), 0, m.width(l), to);
                            to += m.width(l);
                        }
                        p = record.data();
                        at = place.size() * one + other.place.size() + upto(b - first, less);
                    }
                    sum[size_t(i)] = crc32c(p, n);
                    transfer(file.f, true, const_cast<uint8_t*>(p), n, int64_t(o.start() + at), "no room");
                } catch (const std::exception&) { bad = true; }
            });
            need(!bad, "no room");
            std::memcpy(h.sum, o.seal(t.token, sum).data(), 32);
            transfer(file.f, true, reinterpret_cast<uint8_t*>(t.token.data()), t.token.size() * 4, int64_t(o.tokens()), "no room");
            transfer(file.f, true, reinterpret_cast<uint8_t*>(sum.data()), sum.size() * 4, int64_t(o.sums()), "no room");
            if (other.tokens) {
                transfer(file.f, true, reinterpret_cast<uint8_t*>(&o.more), sizeof o.more, sizeof h, "no room");
                transfer(file.f, true, reinterpret_cast<uint8_t*>(o.name.data()), o.name.size() * sizeof(Name), sizeof h + sizeof o.more, "no room");
            }
            transfer(file.f, true, reinterpret_cast<uint8_t*>(&h), sizeof h, 0, "no room");
        }
        {
            std::lock_guard<std::mutex> g(gate);
            if (who && std::max(gone[t.who], gone[""]) > start) { // while the answer was written
                for (const auto& f : other.file) // what only this text needs. A conversation that has it open can still read it
                    if (!f->kept) unlink(f->path.c_str());
                fail("deleted");
            }
            need(who || gone[""] <= start, "deleted"); // while the instructions were read
            need(!rename(path.c_str(), t.path.c_str()), "no file");
        }
        for (const auto& f : other.file) f->kept = true;
        std::erase_if(text, [&](const Text& i) { return i.path == t.path; });
        text.push_back(t);

        // Earlier versions of this conversation are good for going back. A few are enough: each a good part longer than the last one.
        std::vector<Text> line;
        for (const Text& i : text)
            if (i.who == t.who && i.token.size() <= t.token.size() && std::equal(i.token.begin(), i.token.end(), t.token.begin())) line.push_back(i);
        std::sort(line.begin(), line.end(), [](const Text& a, const Text& b) { return a.token.size() < b.token.size(); });
        if (const size_t n = line.size(); n > 2 && 2 * line[n - 1].token.size() <= 3 * line[n - 3].token.size()) drop(line[n - 2].path);
        // The oldest texts go when all are too many.
        if (Texts now(folder); !who)
            for (size_t i = 0, n = size_t(std::count_if(now.text.begin(), now.text.end(), [](const auto& x) { return x.who == nobody(); })); n > size_t(MANY); n--) {
                while (now.text[i].who != nobody()) i++;
                std::erase_if(text, [&](const Text& x) { return x.path == now.text[i].entry.path; });
                now.drop(i);
            }
        for (Texts now(folder); now.text.size() > 1 && now.bytes() > most;) {
            std::erase_if(text, [&](const Text& i) { return i.path == now.text[0].entry.path; });
            now.drop(0);
        }
        sweep(folder);
    } catch (const std::exception&) { // the text will be read again
        if (!path.empty()) unlink(path.c_str());
    }
    return true;
}

void Shelf::forget(const std::string& folder, const std::string* who) {
    const std::string from = who ? known_as(*who) : "";
    std::lock_guard<std::mutex> g(gate);
    gone[from] = std::chrono::duration<double>(std::chrono::steady_clock::now().time_since_epoch()).count();
    Texts all(folder);
    for (size_t i = all.text.size(); i--;)
        if (!who || all.text[i].who == from) all.drop(i);
    sweep(folder);
    for (const Entry& e : entries(folder, SEEN)) {
        const File file(open(e.path.c_str(), O_RDONLY | O_CLOEXEC));
        Seen h;
        if (!who || file.f < 0 || pread(file.f, &h, sizeof h, 0) != ssize_t(sizeof h) || !std::memcmp(h.who, from.data(), 32)) unlink(e.path.c_str());
    }
}

int64_t Shelf::size(const std::string& folder) {
    int64_t n = Texts(folder).bytes();
    for (const Entry& e : entries(folder, SEEN)) n += e.bytes;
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
        need(!rename(part.c_str(), path.c_str()), "no file");
    } catch (const std::exception&) { unlink(part.c_str()); }
}
} // namespace zd
