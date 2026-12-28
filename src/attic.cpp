#include "attic.hpp"
#include <cmath>
#include <cstdio>
#include <fcntl.h>
#include <random>
#include <sys/file.h>
#include <sys/stat.h>
#include <sys/statvfs.h>
#include <unistd.h>

namespace zd {
namespace {
constexpr const char* NO_FILE = "cannot use the temporary file of the conversation";
constexpr int64_t RESERVE = int64_t(2) << 30; // of the disk
constexpr int64_t GOOD = 160'000'000;
} // namespace

Spool::Spool(const std::string& folder) {
    if (!folder.empty()) {
        std::random_device r;
        char name[40];
        std::snprintf(name, sizeof name, "/%08x%08x%08x%08x", unsigned(r()), unsigned(r()), unsigned(r()), unsigned(r()));
        path = folder + name + PAST;
        f = ::open(path.c_str(), O_RDWR | O_CREAT | O_EXCL | O_CLOEXEC, 0600);
        if (f < 0) path.clear();
    }
    if (f < 0) {
        const char* const d = std::getenv("TMPDIR");
        std::string own = std::string(d && *d ? d : "/tmp") + "/zerodram-XXXXXX";
        f = mkstemp(own.data());
        need(f >= 0, NO_FILE);
        unlink(own.c_str());
        fcntl(f, F_SETFD, FD_CLOEXEC);
    }
    begin();
}

Spool::Spool(std::string name, const Cipher& c) : cipher(c), path(std::move(name)), kept(true) {
    f = ::open(path.c_str(), O_RDONLY | O_CLOEXEC);
    need(f >= 0, NO_FILE);
    end = lseek(f, 0, SEEK_END);
    begin();
}

void Spool::begin() {
    flock(f, LOCK_SH | LOCK_NB); // nobody deletes it now
#if defined(__APPLE__)
    fcntl(f, F_NOCACHE, 1);
#endif
}

Spool::~Spool() {
    if (f >= 0) close(f);
    if (!path.empty() && !kept) unlink(path.c_str());
}

bool Spool::named() const {
    struct stat s;
    return !path.empty() && !fstat(f, &s) && s.st_nlink > 0;
}

Record::~Record() {
    if (attic) attic->leave(*this);
}

size_t Attic::hold(const Store& s, bool filed) const {
    if (!works) return SIZE_MAX;
    const size_t share = (s.spare() + bytes()) / 8;
    // With a file the last tokens stay. Without it all do, at least as long as they need no more than what the file would.
    return filed ? std::max(2 * EACH * body, std::min(8 * EACH * body, share)) : std::max(floor() - desks() + 3 * EACH * body, std::min(MOST, share));
}

bool Attic::open(Store& s) {
    if (desk) return true;
    try {
        auto b = std::make_unique<Block>(desks(), &s);
        std::lock_guard<std::mutex> g(lock);
        desk = std::move(b);
    } catch (const std::exception&) { return false; }
    return true;
}

size_t Attic::bytes() const {
    std::lock_guard<std::mutex> g(lock);
    return held();
}

size_t Attic::extra(const Store& s, size_t many) const {
    const size_t want = (many * size_t(some) + GROW - 1) / GROW, has = slabs();
    return want > has ? std::min((want - has) * GROW * part, s.spare() / 2) : 0;
}

void Attic::ready(Store& s, size_t many) {
    if (!any()) return;
    need(open(s), NO_ROOM);
    // The memory that is best for so much in the file: with less the disk has more to do, with more there is less for the experts.
    // Measured with 131 and 524 thousand tokens.
    const double best = std::sqrt(double(away.load()) * double(body) * double(GOOD));
    const size_t each = GROW * part, most = std::min(size_t(best), (s.spare() + bytes()) / 5) / each;
    size_t now = slabs();
    size_t want = std::max(least / GROW, std::min(now + std::min((std::exchange(lacks, 0) + GROW - 1) / GROW, std::max<size_t>(now, 8)), most));
    if (many) want = std::max(want, now + extra(s, many) / each);
    for (; now > want; now--) drop();
    for (; now < want; now++) {
        std::unique_ptr<Block> b;
        try {
            b = std::make_unique<Block>(each, &s);
        } catch (const std::exception&) {
            if (now * GROW < least) throw;
            break;
        }
        std::lock_guard<std::mutex> g(lock);
        slab.push_back(std::move(b));
        for (size_t i = 0; i < GROW; i++) empty.push_back(int(slot.size() + GROW - 1 - i));
        slot.resize(slot.size() + GROW);
    }
    rest(); // the last conversation that needs it may have been closed since then
}

void Attic::rest() {
    std::vector<std::unique_ptr<Block>> memory; // it goes back without the lock
    std::lock_guard<std::mutex> g(lock);
    memory = all();
}

void Attic::drop() {
    std::unique_ptr<Block> b; // its memory goes back without the lock
    std::lock_guard<std::mutex> g(lock);
    if (slab.empty()) return;
    const size_t n = slot.size() - GROW;
    for (size_t i = n; i < slot.size(); i++)
        if (slot[i].r) clear(int(i));
    std::erase_if(empty, [&](int i) { return size_t(i) >= n; });
    slot.resize(n);
    b = std::move(slab.back());
    slab.pop_back();
}

void Attic::out(int s) {
    Slot& o = slot[size_t(s)];
    (o.before < 0 ? newest : slot[size_t(o.before)].after) = o.after;
    (o.after < 0 ? oldest : slot[size_t(o.after)].before) = o.before;
}

void Attic::first(int s) {
    Slot& o = slot[size_t(s)];
    o.before = -1;
    o.after = newest;
    (newest < 0 ? oldest : slot[size_t(newest)].before) = s;
    newest = s;
}

void Attic::clear(int s) {
    out(s);
    Slot& o = slot[size_t(s)];
    o.r->slot[size_t(o.part)] = -1;
    o.r = nullptr;
}

void Attic::leave(Record& r) {
    std::vector<std::unique_ptr<Block>> memory; // it goes back without the lock
    std::lock_guard<std::mutex> g(lock);
    for (const int s : std::vector<int>(r.slot))
        if (s >= 0) {
            clear(s);
            empty.push_back(s);
        }
    away.fetch_sub(1);
    memory = all();
}

std::vector<std::unique_ptr<Block>> Attic::all() {
    std::vector<std::unique_ptr<Block>> o;
    if (any()) return o;
    o.swap(slab);
    o.push_back(std::move(desk));
    slot.clear();
    empty.clear();
    newest = oldest = -1;
    lacks = 0;
    return o;
}

std::vector<Attic::Kept> Attic::put(const std::vector<Piece>& piece, std::shared_ptr<Spool>& file, Pool& pool) {
    if (!file) file = std::make_shared<Spool>(folder);
    std::vector<Kept> o;
    int64_t to = file->end;
    std::vector<int64_t> at;
    for (const Piece& p : piece) {
        at.push_back(to);
        to += int64_t(layers) * int64_t(unit) + int64_t(p.bytes);
    }
    struct statvfs disk;
    if (fstatvfs(file->f, &disk) || int64_t(disk.f_bavail) * int64_t(disk.f_frsize) < to - file->end + RESERVE) return o;
    file->end = to;
    for (size_t i = 0; i < piece.size(); i++) o.push_back({file, at[i] + int64_t(layers) * int64_t(unit), 0});
    const size_t turns = size_t(layers) + 1, own = size_t(some) * part; // of a record in a layer
    std::vector<uint32_t> sum(piece.size() * EACH * parts());
    std::atomic<bool> bad{false};
    pool.run(int(piece.size() * turns), [&](int i, int id) {
        const size_t n = size_t(i) / turns, l = size_t(i) % turns;
        const int64_t start = at[n] + int64_t(l * unit);
        uint8_t* const p = desk->data.p + size_t(id) * unit;
        size_t bytes = unit;
        if (l == size_t(layers)) {
            bytes = piece[n].bytes;
            o[n].sum = crc32c(piece[n].rest, bytes);
            file->cipher.apply(0, uint64_t(start), piece[n].rest, p, bytes);
        } else
            for (size_t k = 0; k < EACH; k++) {
                const Record& r = *piece[n].record[k];
                if (r.file) continue;
                const uint8_t* const from = r.here->data.p + l * own;
                for (size_t h = 0; h < size_t(some); h++) sum[(n * EACH + k) * parts() + l * size_t(some) + h] = crc32c(from + h * part, part);
                file->cipher.apply(0, uint64_t(start) + k * own, from, p + k * own, own);
            }
        try {
            transfer(file->f, true, p, bytes, start, NO_FILE);
        } catch (const std::exception&) { bad = true; }
    });
    if (bad) return {};
    for (size_t i = 0; i < piece.size() * EACH; i++) {
        Record& r = *piece[i / EACH].record[i % EACH];
        if (r.file) continue;
        r.at = at[i / EACH] + int64_t(i % EACH * own);
        r.sum.assign(sum.begin() + ptrdiff_t(i * parts()), sum.begin() + ptrdiff_t((i + 1) * parts()));
        r.file = file;
    }
    return o;
}

void Attic::move(Record& r) {
    r.here = nullptr;
    r.slot.assign(parts(), -1);
    r.attic = this;
    away.fetch_add(1);
}

bool Attic::bring(std::vector<Load>& all, Pool& pool) {
    std::sort(all.begin(), all.end(), [](const Load& a, const Load& b) { return a.file != b.file ? a.file < b.file : a.at < b.at; });
    read.clear();
    const auto end = [&](size_t i) { return all[i].at + int64_t(all[i].bytes); };
    for (size_t i = 0, e; i < all.size(); i = e) { // what lies between two others comes with them
        for (e = i + 1; e < all.size() && all[e].file == all[i].file && all[e].at <= end(e - 1) + int64_t(part) && end(e) - all[i].at <= int64_t(unit);) e++;
        read.emplace_back(i, e);
    }
    std::atomic<bool> bad{false};
    pool.run(int(read.size()), [&](int k, int id) {
        const auto [a, e] = read[size_t(k)];
        const Spool& file = *all[a].file;
        const int64_t from = all[a].at;
        const size_t bytes = size_t(end(e - 1) - from);
        uint8_t* const p = e - a > 1 ? desk->data.p + size_t(id) * unit : all[a].to;
        try {
            transfer(file.f, false, p, bytes, from, NO_FILE);
        } catch (const std::exception&) {
            bad = true;
            return;
        }
        for (size_t i = a; i < e; i++) {
            const Load& l = all[i];
            file.cipher.apply(0, uint64_t(l.at), p + (l.at - from), l.to, l.bytes);
            if (crc32c(l.to, l.bytes) == l.sum) continue;
            bad = true;
            if (!file.path.empty()) unlink(file.path.c_str()); // no text can go on from there
        }
        done.fetch_add(int64_t(bytes), std::memory_order_relaxed);
    });
    return !bad;
}

void Attic::whole(const Record& r, uint8_t* to, std::vector<Load>& all) const {
    for (size_t p = 0; p < parts(); p++) all.push_back({r.file.get(), from(r, p), part, to + p * part, r.sum[p]});
}

bool Attic::fetch(const std::vector<Want>& want, Pool& pool) {
    load.clear();
    {
        std::lock_guard<std::mutex> g(lock);
        if (want.size() > slot.size()) return false;
        for (const Want& w : want)
            if (const int s = w.r->slot[size_t(w.part)]; s >= 0 && s != newest) {
                out(s);
                first(s);
            }
        for (const Want& w : want) {
            int& s = w.r->slot[size_t(w.part)];
            if (s >= 0) continue;
            int to = oldest; // it is not one of these: there are more places than parts
            if (empty.empty()) {
                clear(to);
                lacks++;
            } else {
                to = empty.back();
                empty.pop_back();
            }
            s = to;
            slot[size_t(to)].r = w.r;
            slot[size_t(to)].part = w.part;
            first(to);
            load.push_back({w.r->file.get(), from(*w.r, size_t(w.part)), part, place(to), w.r->sum[size_t(w.part)], to});
        }
    }
    if (load.empty() || bring(load, pool)) return true;
    std::lock_guard<std::mutex> g(lock);
    for (const Load& i : load) {
        clear(i.slot);
        empty.push_back(i.slot);
    }
    throw std::runtime_error(NO_FILE);
}

void Attic::copy(const Record& r, uint8_t* to) const {
    for (size_t p = 0; p < parts(); p++, to += part) {
        transfer(r.file->f, false, to, part, from(r, p), NO_FILE);
        r.file->cipher.apply(0, uint64_t(from(r, p)), to, to, part);
        need(crc32c(to, part) == r.sum[p], NO_FILE);
    }
}
} // namespace zd
