// The forward pass, opening of weight files, sessions, and the C interface.
#include "cache.hpp"
#include "eye.hpp"
#include "guest.hpp"
#include "deep.hpp"
#include "dive.hpp"
#include "sieve.hpp"
#include "sift.hpp"
#include "sweep.hpp"
#include "dense.hpp"
#include "whole.hpp"
#include "sha.hpp"
#include <sys/file.h>
#include <sys/stat.h>
#if defined(__APPLE__)
#include <mach/mach.h>
#include <mach/mach_vm.h>
#include <sys/sysctl.h>
#endif
using namespace zd;
#define TEXT2(x) #x
#define TEXT(x) TEXT2(x)
#define DAMAGED "damaged weight file (check " TEXT(__LINE__) ")"

namespace {
thread_local std::string message;
template <class Fn> int guard(Fn&& f) noexcept {
    try {
        f();
        return 0;
    } catch (const std::exception& e) {
        report(e.what());
    } catch (...) {
        report("unknown failure");
    }
    return 1;
}
} // namespace

// Two cores stay free for other programs.
int zd::crew() {
    // Two more where they cannot be in the way of other programs, see power.hpp.
    return Power::works() ? std::clamp(int(std::thread::hardware_concurrency()), Power::front, Power::front + 2) : Power::front;
}

void zd::report(const char* s) noexcept {
    try {
        message = s;
    } catch (...) {}
}

Arena::Arena(const Header& h, int64_t positions) {
    // The attention of kinds 3 and 4 needs nothing from here.
    const bool deep = h.kind >= 3;
    const size_t wide = deep ? 0 : size_t(h.head ? h.head : HD), D = size_t(h.dim),
                 K = deep ? std::max(size_t(GROUPS * 4), size_t(h.hidden)) : std::max({D, size_t(h.hidden), size_t(h.heads) * wide}),
                 P = deep ? size_t(R) : size_t(positions + 63) / 32 * 32, Q = h.kind ? 1 : size_t(h.heads / h.kv);
    size_t n = 0;
    auto take = [&](size_t b) {
        const size_t at = n;
        n += (b + 127) / 64 * 64;
        return at;
    };
    const size_t o[] = {take(R * std::max(K, P)), take(R * (std::max(D, P) + 64)), take(CHUNKS * K), take(R * K),
                        take(R * K), take(h.kind ? 2 * P * (wide + (h.ways & FOREIGN ? 8 : 4)) : size_t((CHUNK + R) * HD * 4)), take(FEW * K),
                        take(std::max(2 * CHUNKS * R, 8 * R * R) * 4), take(FEW * K),
                        take(R * std::max(size_t(CHUNKS), D) * 4), take(Q * HD * R * 4), take(Q * R * P * 4),
                        take(Q * R * HD * 4), take(16 * (P + 32) * 4), take(K / 2),
                        take(h.kind ? 0 : Exact::most(int(h.kv))),
                        // See prepare(): up to four rows with all heads, and in compact files, with up to two rows, the sums.
                        take(4 * size_t(h.kv) * (P * (4 * size_t(h.heads / h.kv) + 4) + 256) +
                             size_t(2 * h.kv * PARTS * 2 * ((h.heads / h.kv + 7) & ~7)) * wide * 4),
                        take(h.experts ? CHUNKS * (h.ways & FOREIGN ? Fed::bytes(K) : K) : 0), take(h.experts ? CHUNKS * size_t(h.hidden) * 4 : 0),
                        take(h.experts ? CHUNKS * D * 4 : 0)};
    raw = Map(n);
    uint8_t* p = raw.p;
    auto b = [&](int i) { return reinterpret_cast<int8_t*>(p + o[i]); };
    auto w = [&](int i) { return reinterpret_cast<int32_t*>(p + o[i]); };
    auto f = [&](int i) { return reinterpret_cast<float*>(p + o[i]); };
    codes = p + o[0];
    packed = p + o[1];
    pick = p + o[2];
    panel = b(3);
    second = b(4);
    open = b(5);
    rest = b(6);
    acc = w(7);
    xs = w(8);
    row = f(9);
    q = f(10);
    score = f(11);
    y = f(12);
    tmp = f(13);
    list = reinterpret_cast<uint16_t*>(p + o[14]);
    old = p + o[15];
    share = p + o[16];
    many = p + o[17];
    units = f(18);
    sent = f(19);
}

Scratch::Scratch(const Header& header, int threads) : pool(threads), h(header) { reach(1); }

void Scratch::reach(int64_t to) {
    if (to <= positions) return;
    const int64_t all = std::max(to, std::min(h.positions, int64_t(std::bit_ceil(uint64_t(std::max<int64_t>(to, 2048))))));
    positions = 0;
    arena.clear(); // there are never both
    for (int i = 0; i < pool.size(); i++) arena.emplace_back(h, all);
    positions = all;
}

zd_model::zd_model() = default;
zd_model::~zd_model() {
    apprentice = nullptr; // it still uses this one
    shape = nullptr;      // the store has lent it memory
}
bool zd_model::adopt(std::shared_ptr<const zd::Sieve> made, bool lend) {
    if (guest) { // from now on the table of the results is needed only for exact choices
        guest->loan.asked = -1e9;
        look(false);
    }
    const int64_t more = made->bytes();
    if (lend && purse.limited() && !purse.lend(size_t(more))) return false;
    std::lock_guard<std::mutex> g(lock);
    beside += more - (sieve ? sieve->bytes() : 0);
    sieve = std::move(made);
    return true;
}

zd_model::Claim::~Claim() {
    if (f >= 0) ::close(f);
}

zd_session::zd_session(zd_model* model, int c) : m(model), limit(c), cap((c + R - 1) / R * R) {
    if (m->card) {
        std::lock_guard<std::mutex> g(m->pass);
        sure((*m->card)->open(cap, &cache));
        m->refs.fetch_add(1, std::memory_order_relaxed);
        return;
    }
    if (m->shape) {
        past = m->shape->make();
        m->refs.fetch_add(1, std::memory_order_relaxed);
        return;
    }
    kv = Map(m->spill ? open_size() : m->compact ? size_t(cap / R) * m->segment : size_t(region(int(m->h.layers))), !m->spill);
    if (!m->compact) start.resize(size_t(m->h.layers) * size_t(cap / R + 1));
    if (m->spill) {
        std::string path = Cache::passing() + "/zerodram-XXXXXX";
        file = mkstemp(path.data());
        need(file >= 0, NO_FILE);
        unlink(path.c_str());
        fcntl(file, F_SETFD, FD_CLOEXEC);
#if defined(__APPLE__)
        fcntl(file, F_NOCACHE, 1);
#endif
    }
    m->refs.fetch_add(1, std::memory_order_relaxed);
}

zd_session::~zd_session() {
    if (file >= 0) close(file);
    if (lent) {
        ram = Map();
        m->purse.give(lent);
    }
    if (cache >= 0) {
        std::lock_guard<std::mutex> g(m->pass);
        (*m->card)->close(cache);
    }
    past.reset();
    zd_close(m);
}

size_t zd_session::bytes() const {
    if (m->card) return size_t((*m->card)->bytes(n));
    if (past) return past->bytes() + past->filed();
    const int panels = (n + R - 1) / R;
    if (m->compact) return size_t(panels) * m->segment - (windowed() ? size_t(std::count(gone.begin(), gone.end(), true)) : 0) * (m->segment - m->lasting);
    size_t sum = 0;
    for (int l = 0; l < int(m->h.layers); l++) sum += spot(l, panels);
    return sum;
}

// So many positions more than a window needs stay, before the end of a conversation and before its mark. Tests choose another number.
static std::atomic<int> nearby{1024};
static std::atomic<bool> smear{false};

void zd_lose(int positions) {
    nearby = positions;
    smear = true;
}

size_t zd_model::kept(size_t tokens) const {
    const size_t panels = (tokens + R - 1) / R, all = 2 * (size_t(h.window) + size_t(nearby.load())) / R + 2 * zd_session::SPAN;
    return panels * lasting + (spill ? panels : std::min(panels, all)) * (segment - lasting);
}

void zd_session::trim(int end, int from) {
    if (!windowed()) return;
    const int more = nearby.load(std::memory_order_relaxed), last = low(end - more);
    if (last <= trimmed && !from) return;
    gone.resize(size_t(cap / R));
    const int spared = low(mark - more), until = (mark + R - 1) / R; // these stay
    for (int p = from ? std::max((from + R - 1) / R, trimmed) : 0; p < last; p++) {
        if (gone[size_t(p)] || (p >= spared && p < until)) continue;
        gone[size_t(p)] = true;
        if (smear.load(std::memory_order_relaxed)) std::memset(kv.p + size_t(p) * m->segment + m->lasting, 0xff, m->segment - m->lasting);
        const auto [at, size] = loose(p);
        Map::offer(at, size);
    }
    if (!from) trimmed = last;
}

int zd_session::left(int k) const {
    if (past) return past->left(k);
    for (int p = (k - 1) / R; !gone.empty() && k > 0 && p >= low(k); p--)
        if (gone[size_t(p)]) k = p * R;
    return std::max(k, 0);
}

int zd_session::since(int k) const {
    for (int p = (k - 1) / R; !gone.empty() && p >= 0; p--)
        if (gone[size_t(p)]) return ((p / SPAN + 1) * SPAN * R + m->h.window - 1 + R - 1) / R * R;
    return 0;
}

void zd_session::miss(int panel) {
    gone.assign(size_t(cap / R), false);
    std::fill_n(gone.begin(), panel, true);
}

const uint8_t* zd_session::read(int l, int panel, size_t from, size_t bytes, uint8_t* room) const {
    const uint8_t* p = record(l, panel) + from;
    if (panel >= sealed || panel < held) return p;
    m->spill->cipher.apply(stamp[size_t(panel)], (uint64_t(l) << 32) + from, p, room, bytes);
    return room;
}

void zd_session::fetch(int l, int panel, size_t from, size_t bytes, uint8_t* to) const {
    if (file < 0 || panel < held || panel >= stored / R) {
        std::memcpy(to, (file < 0 || panel < held ? record(l, panel) : open_record(l, kv)) + from, bytes);
        return;
    }
    transfer(file, false, to, bytes, region(l) + int64_t(spot(l, panel) + from), NO_FILE);
    m->spill->cipher.apply(stamp[size_t(panel)], (uint64_t(l) << 32) + from, to, to, bytes);
}

void zd_session::rewind(int k) {
    if (past) past->cut(k);
    if (trace) trace->cut(k);
    // The records after it will be written again.
    for (size_t p = size_t((k + R - 1) / R); p < gone.size(); p++)
        if (gone[p]) {
            gone[p] = false;
            if (!windowed()) continue;
            const auto [at, size] = loose(int(p));
            Map::reuse(at, size);
        }
    trimmed = 0;
    if (file < 0) return;
    // These records are not finished any more.
    if (k % R && k / R != stored / R && k / R >= held) {
        Map back(open_size());
        for (int l = 0; l < int(m->h.layers); l++)
            fetch(l, k / R, 0, spot(l, k / R + 1) - spot(l, k / R), open_record(l, back));
        std::swap(kv, back);
    }
    stored = k;
    // The experts get back what is not needed any more.
    held = std::min(held, (k + R - 1) / R);
    const size_t keep = pages(held);
    if (keep < lent) {
        Map::release(ram.p + keep, lent - keep);
        m->purse.give(lent - keep);
        lent = keep;
    }
}

void zd_session::widen(int positions) {
    if (file >= 0 || positions <= given * R) return;
    const int to = std::min(cap / R, (positions + R - 1) / R + 7);
    const size_t each = m->compact ? m->segment : m->most;
    for (int l = 0; l < (m->compact ? 1 : int(m->h.layers)); l++)
        if (!Map::ready(kv.p + region(l) + size_t(given) * each, size_t(to - given) * each)) throw std::bad_alloc();
    given = to;
}

int zd_session::claim(int panels) {
    if (file < 0 || !m->compact) return 0;
    panels = std::max(held, std::min(panels, int((lent + m->purse.spare()) / m->segment)));
    const size_t all = pages(panels);
    if (all <= lent) return panels;
    if (!ram.p) ram = Map(pages(cap / R), true); // the same unit as for `lent`
    if (!m->purse.lend(all - lent)) return held;
    Map::reuse(ram.p + lent, all - lent);
    lent = all;
    return panels;
}

void zd_session::hold(int positions) {
    const int panels = claim((positions + R - 1) / R);
    // Also those that had to go into the file when there was less room.
    for (int p = held; p < panels && p * R < stored; p++)
        for (int l = 0; l < int(m->h.layers); l++) fetch(l, p, 0, m->width(l), among(ram, l, p));
    held = std::max(held, panels);
}

void zd_session::begin(int tokens) {
    if (file < 0) return;
    stamp.resize(size_t(tokens / R));
    hold(tokens);
    for (int p = held; p < tokens / R; p++) stamp[size_t(p)] = m->spill->fresh();
}

void zd_session::accept(int panel, const uint8_t* records) {
    std::vector<uint8_t> room;
    widen((panel + 1) * R);
    for (int l = 0; l < int(m->h.layers); l++) {
        if (m->sight(l) && !gone.empty() && gone[size_t(panel)]) continue; // these records are not there
        const uint8_t* const p = records;
        const size_t bytes = m->width(l);
        records += bytes;
        if (file < 0 || panel < held) {
            std::memcpy(among(file < 0 ? kv : ram, l, panel), p, bytes);
            continue;
        }
        room.resize(bytes);
        m->spill->cipher.apply(stamp[size_t(panel)], uint64_t(l) << 32, p, room.data(), bytes);
        transfer(file, true, room.data(), bytes, region(l) + int64_t(spot(l, panel)), NO_FILE);
    }
}

size_t zd_session::filed() const {
    if (past) return past->filed();
    if (file < 0) return 0;
    if (m->compact) return size_t(std::max(0, stored / R - held)) * m->segment;
    size_t sum = 0;
    for (int l = 0; l < int(m->h.layers); l++) sum += spot(l, stored / R);
    return sum;
}

namespace {
// One caller per session, also for callers that bypass the Python locks.
struct Busy {
    std::vector<zd_session*> held;

    void take(zd_session* s, bool forget = true) {
        need(!s->busy.exchange(true, std::memory_order_acquire), "session in use");
        held.push_back(s);
        if (forget) s->forget();
    }

    ~Busy() {
        for (auto* s : held) s->busy.store(false, std::memory_order_release);
    }
};

void finite(const float* x, int64_t n) {
    for (int64_t i = 0; i < n; i++) need(std::isfinite(x[i]), "nonfinite result");
}
} // namespace

size_t zd_model::state() const { return size_t(flare ? flare->h.states : 4) * size_t(h.dim); }

const uint8_t* zd_model::panel(const Matrix& w, int p) const {
    Tree t = w.t;
    t.base = base;
    if (feed) { // the part of the table with this panel may not be in memory
        t.base = nullptr;
        if (!w.part.empty())
            t.base = feed->kept(
                std::find_if(w.part.begin(), w.part.end(), [&](const Part& x) { return p < x.last; })->piece);
        if (!t.base) {
            thread_local Map raw;
            const Piece one{w.start(p), w.start(p + 1)};
            if (raw.n < room(one)) raw = Map(room(one));
            t.base = load(feed->fd(), one, raw.p);
        }
    }
    if (w.part.empty()) { // it was not checked when the file was opened
        const Names* o = reinterpret_cast<const Names*>(t.base + w.start(p));
        uint32_t sum;
        std::memcpy(&sum, o->norm, 4);
        const uint8_t* from = reinterpret_cast<const uint8_t*>(o->scale);
        need(tree_check(t, p, w.start(p), w.start(p + 1)) &&
                 checksum(from, size_t(t.base + w.start(p + 1) - from)) == sum,
             "the weight file is damaged: a part of the token table is wrong");
    }
    return t.base;
}

float zd_model::column(const Matrix& w, int spot, int16_t* row, const uint8_t* from) const {
    const int p = spot / R;
    Tree t = w.t;
    t.base = from ? from : panel(w, p);
    tree_rows(t, p, spot % R, 1, row);
    return compact ? float(reinterpret_cast<const Names*>(t.base + w.start(p))->scale[spot % R]) * w.unit : 1.f;
}

// Likely tokens after the last ones, the best one first. The longest context that the table knows comes first, and the
// shorter ones share what its tokens leave.
int zd_model::likely(const int64_t* end, int count, Likely* out, int room, float lowest) const {
    if (!guesses.pages || count < 1) return 0;
    const uint64_t a = uint64_t(end[-1]), b = count > 1 ? uint64_t(end[-2]) << 20 | a : 0,
                   c = count > 2 ? uint64_t(end[-3]) << 40 | b : 0;
    const int bits = int(guesses.bits);
    alignas(GuessFile::PAGE) uint8_t copy[GuessFile::PAGE];
    const auto mix = [](uint64_t order, uint64_t z) {
        z |= order << 60;
        z = (z ^ z >> 30) * 0xBF58476D1CE4E5B9ull;
        z = (z ^ z >> 27) * 0x94D049BB133111EBull;
        return z ^ z >> 31;
    };
    const auto page = [&](uint64_t code) {
        const int64_t at = 1 + int64_t((code >> 32) * guesses.pages >> 32);
        if (hint) return hint + at * GuessFile::PAGE;
        transfer(feed->fd(), false, copy, GuessFile::PAGE, (h.guess + at) * GuessFile::PAGE,
                 "cannot read the weight file");
        return static_cast<const uint8_t*>(copy);
    };
    Likely all[3 * GuessFile::SLOTS];
    int n = 0;
    float left = 1;
    const auto add = [&](const uint8_t* p, uint64_t code) {
        const uint32_t *e = reinterpret_cast<const uint32_t*>(p) + code % GuessFile::SETS * GuessFile::SLOTS,
                       check = uint32_t(code >> 6) & ((1u << (29 - bits)) - 1);
        float sum = 0;
        for (int i = 0; i < GuessFile::SLOTS && e[i]; i++) {
            const int64_t token = e[i] & ((1u << bits) - 1);
            if (e[i] >> (bits + 3) != check || token >= h.vocab) continue;
            const float x = (float(e[i] >> bits & 7) + .5f) * .125f;
            sum += x;
            Likely* old = std::find_if(all, all + n, [&](const Likely& v) { return v.token == token; });
            if (old == all + n) all[n++] = {token, 0};
            old->chance += left * x;
        }
        left *= std::max(0.f, 1 - sum);
    };
    if (count > 1) {
        const uint64_t two = mix(2, b);
        const uint8_t* p = page(two);
        if (count > 2) add(p, mix(3, c));
        add(p, two);
    }
    const uint64_t one = mix(1, a);
    if (hint || left > lowest) add(page(one), one);
    std::sort(all, all + n, [](const Likely& x, const Likely& y) {
        return x.chance > y.chance || (x.chance == y.chance && x.token < y.token);
    });
    n = std::min(n, room);
    std::copy_n(all, n, out);
    return n;
}

void zd_model::enter(int i) {
    const Layer& y = l[size_t(i)];
    if (feed && !guest) std::memcpy(front.p, feed->take(y.m[0].part[0].piece) + y.front, vectors);
}

void zd_model::reach(int positions) {
    if (compact || !feed || positions <= turned) return;
    const int to = std::min(int(h.positions + 15) / 16 * 16, (positions + 127) / 128 * 128);
    const int64_t at = h.turn + int64_t(turned) * 256;
    transfer(feed->fd(), false, const_cast<uint8_t*>(base) + at, size_t(to - turned) * 256, at,
             "cannot read the weight file");
    turned = to;
}

// The angle of a position is the sum of two others. So the rest of the tables comes from what they have.
void zd_model::stretch(int64_t positions) {
    constexpr size_t P = Branched::PAIRS;
    const size_t have = size_t(h.positions) / 128, rows = 128 + size_t(positions) / 128;
    circle.resize(2 * rows * P);
    float *const c = circle.data(), *const s = c + rows * P;
    std::copy_n(at<float>(h.cos), (128 + have) * P, c);
    std::copy_n(at<float>(h.sin), (128 + have) * P, s);
    for (size_t to = 128 + have; to < rows; to++) {
        const size_t i = 128 + (to == 128 + have ? have / 2 : have), j = 128 + to - i;
        for (size_t k = 0; k < P; k++) {
            const double a = c[i * P + k], b = s[i * P + k], x = c[j * P + k], y = s[j * P + k];
            c[to * P + k] = float(a * x - b * y);
            s[to * P + k] = float(b * x + a * y);
        }
    }
    h.positions = positions;
}

void zd_model::arrange() {
    place.resize(widths.size());
    for (const bool all : {true, false}) {
        for (size_t i = 0; i < widths.size(); i++)
            if (!sight(int(i)) == all) place[i] = std::exchange(segment, segment + widths[i]);
        if (all) lasting = segment;
    }
    most = 0;
    for (const size_t n : widths) most = std::max(most, n);
    usual = most;
}

// memory: limit for weights and working space in bytes, 0 for none. Without a limit the file is mapped, so its pages
// belong to the system and all processes share them. Otherwise some weights stay in memory and the others are read in
// every pass.
void zd_model::open(const char* path, int64_t memory, bool graphics) {
    struct Handle {
        int n;

        ~Handle() {
            if (n >= 0) ::close(n);
        }
    } f{::open(path, O_RDONLY | O_CLOEXEC)};
    std::shared_ptr<Source> source; // of a file that has not arrived completely
    if (f.n < 0 && errno == ENOENT && (source = Source::of(path))) {
        need(source->now().ready(), "the download of this model has only begun");
        f.n = ::open((std::string(path) + ".part").c_str(), O_RDONLY | O_CLOEXEC);
        if (f.n < 0) f.n = ::open(path, O_RDONLY | O_CLOEXEC); // it has just been completed
    }
    struct stat s;
    need(f.n >= 0, "cannot open the weight file");
    if ((claim.f = ::open(path, O_RDONLY | O_CLOEXEC)) >= 0) flock(claim.f, LOCK_SH | LOCK_NB);
    alignas(64) uint8_t top[HEAD];
    need(!fstat(f.n, &s) && S_ISREG(s.st_mode) && s.st_size >= HEAD && pread(f.n, top, HEAD, 0) == HEAD,
         "cannot read the weight file");
    if (Guest::known(top)) {
        need(!guide && !graphics, "a GPU cannot run this model yet");
        visit(path, memory);
        return;
    }
    std::memcpy(&h, top, sizeof h);
    const bool deep4 = h.kind == 3, mixed = h.kind == 4, large = h.kind >= 2, late = h.kind == 2 && h.version == 12,
               dense = mixed && h.version == 13; // one state, no experts, see dense.hpp
    need(guide || !mixed || h.version != 11 || std::memcmp(h.magic, "ZDARBOR", 8), "this file only guesses for another model");
    need(!std::memcmp(h.magic, "ZDARBOR", 8) && h.kind >= 0 && h.kind <= 4 &&
             (mixed    ? (guide ? h.version == 11 : h.version == 9 || dense)
              : deep4 ? h.version == 8
              : large ? h.version == 6 || h.version == 7 || h.version == 10 || late
                      : h.version == 5) &&
             h.storage >= 0 && h.storage <= (large && !h.experts ? 0 : 1),
         "not a ZeroDRAM weight file of this version");
    compact = h.kind != 0;
    if (h.version != 10 && !late) h.ways = h.window = 0;
    if (late) std::memcpy(&muse, top + sizeof h, sizeof muse);
    need(h.ways < 2 * (late ? SIGMOIDS : JOINT) && (!(h.ways & (BOUNDED | FOURS | JOINT | SIGMOIDS)) || h.experts) && !(h.ways & (FOURS | JOINT) && h.storage) &&
             !(h.ways & CLOSED && h.experts) && muse.least >= 0 && muse.least < 1 && muse.cap >= 0 && muse.cap < 1e4f && muse.free >= 0 && muse.free <= 128 &&
             (!(h.ways & SIGMOIDS) || (muse.scale > 0 && muse.scale < 1e4f)),
         "unsupported geometry");
    // The part of the file that opening reads.
    const int64_t stop = large ? h.far : h.bytes;
    need(h.bytes == (source ? source->now().bytes : int64_t(s.st_size)) && h.small >= HEAD && h.small % 64 == 0 && stop >= HEAD && stop <= h.bytes &&
             stop % HEAD == 0 && h.small <= stop - SPARE,
         "the weight file is not complete");
    hd = large ? int(h.head) : HD;
    need(h.layers > 0 && h.layers <= 128 && h.dim > 0 && h.dim <= 8192 && h.dim % R == 0 && h.hidden > 0 &&
             h.hidden <= (h.kind == 2 || dense ? LONGEST : GROUPS * 4) && h.hidden % R == 0 && h.kv > 0 && h.kv <= h.heads && h.heads % h.kv == 0 &&
             h.heads <= 128 &&
             (deep4   ? hd == Past::WIDE && h.kv == 1
              : mixed ? hd >= HD && hd <= 512 && hd % HD == 0 && h.heads * hd <= GROUPS * 4
                      : h.heads <= (late ? 16 : 8) * h.kv && (hd == HD || hd == WIDE) && h.heads * hd <= GROUPS * 4) &&
             (large || h.heads * HD == h.dim) && h.vocab > 0 && h.vocab <= 1 << 20 && h.vocab % R == 0 &&
             h.positions > 0 && h.positions <= (large ? 1 << 17 : 1 << 20) && h.eps > 0 && h.scale >= 1e-8f &&
             h.scale <= 1e4f && h.zero >= 0 && h.zero <= 255,
         "unsupported geometry");
    need(large ? h.experts >= 0 && h.experts <= 1024 && h.experts % R == 0 && h.top >= 0 && h.top <= 32 &&
                     h.top <= h.experts && !h.top == !h.experts && h.share >= 0 && h.share * float(h.top) < .99f
               : !h.head && !h.experts && !h.top && !h.far && !h.first.tree && !h.seat && !h.expert && !h.share,
         "unsupported geometry");
    skip = h.share;
    if (deep4) {
        std::memcpy(&d, top + sizeof h, sizeof d);
        need(h.experts && h.experts <= 256 && d.parts == DeepLayerFile::PARTS && h.heads % d.parts == 0 &&
                 h.heads / d.parts * hd <= GROUPS * 4 && d.query > 0 && d.query <= h.dim && d.query % R == 0 &&
                 d.rank > 0 && d.rank % R == 0 && d.parts * d.rank <= GROUPS * 4 && d.choice > 0 &&
                 d.choice <= h.positions && d.limit > 0 && d.limit < 1e4f && d.scale > 0 && d.scale < 1e4f,
             "unsupported geometry");
    }
    const auto padded = [](int64_t n) { return (n + R - 1) / R * R; };
    // Hybrid models: numbers of the four branches, those of a recurrence and of an attention.
    constexpr int64_t UNIT = FlowShape::UNIT;
    int64_t four = 4 * h.dim, flows = 0, looks = 0, limit = 0;
    ScoutFile ahead{};
    if (guide) {
        std::memcpy(&ahead, top + sizeof h + sizeof hy, sizeof ahead);
        need(mixed && guide->h.kind == 4 && !guide->guide && guide->h.dim == h.dim && guide->h.hidden == h.hidden &&
                 guide->h.kv == h.kv && guide->h.heads == h.heads && guide->h.experts >= h.experts && guide->hd == hd,
             "the file with the guesses belongs to another model");
    }
    if (mixed) {
        std::memcpy(&hy, top + sizeof h, sizeof hy);
        need((dense ? !h.experts && !hy.rank && !hy.grams && !guide
                    : h.experts && four <= GROUPS * 4 && hy.rank > 0 && hy.rank <= GROUPS * 4 && hy.rank % R == 0) && hy.keys > 0 &&
                 hy.keys <= 128 && hy.twins > 0 && hy.twins <= 128 && hy.keys * hy.twins * UNIT <= GROUPS * 4 && hy.asks > 0 &&
                 hy.asks <= 64 && hy.reach > 0 && hy.grams >= 0 && hy.grams <= 64 && hy.grams % 2 == 0,
             "unsupported geometry");
        need(!guide || (h.layers == 1 && !hy.grams), "unsupported geometry");
        need(!hy.grams || (hy.place >= 0 && hy.place < h.layers && hy.size > 0 && hy.size % R == 0 &&
                          hy.grams * int64_t(hy.size) <= GROUPS * 4 && hy.count > 0 && hy.count <= 16 && hy.size % hy.count == 0 &&
                          hy.window > 0 && hy.window <= 16 && hy.step > 0 && hy.step <= hy.window &&
                          hy.size / hy.count * hy.step % 8 == 0 && hy.size / hy.count * hy.step <= 8192),
             "unsupported geometry");
        const int64_t V = hy.keys * hy.twins;
        flows = 2 * (hy.keys + V) * UNIT + 2 * padded(V);
        looks = 2 * (h.heads + h.kv) * hd + (hy.asks + 1) * UNIT;
    }
    const bool other = deep4 || mixed; // layers that are not those of kind 2
    if (other) flags &= ~ZD_DISK; // conversations always stay in memory
    shared = other || h.ways & SIGMOIDS;
    need(h.top + shared <= 32, "unsupported geometry");
    const bool gated = h.ways & GATED, closed = h.ways & CLOSED;
    const int64_t turns = (h.positions + 15) / 16 * 4096, G = h.kv, A = h.heads * hd, W = (h.heads + 2 * G) * hd + (gated ? A : 0),
                  K = other ? std::max<int64_t>(GROUPS * 4, h.hidden) : std::max({h.dim, h.hidden, A}), E = h.experts,
                  each1 = E + shared; // experts of a layer
    const int64_t last = h.guess ? int64_t(h.guess) * GuessFile::PAGE : stop;
    need(h.guess >= 0 && last >= h.small + SPARE && last <= stop - (h.guess ? 2 * GuessFile::PAGE : 0), DAMAGED);
    need(compact || (h.turn >= h.small && h.turn % 64 == 0 && h.turn <= last && turns <= last - h.turn), DAMAGED);
    const Piece rest{h.small, compact ? last : h.turn};
    vectors = size_t(other ? 0 : compact ? (4 * h.dim + 2 * A + (E ? 0 : h.hidden) + (large && !(h.ways & RAW) ? 2 * G * hd : 0) + (h.ways & SINKS ? h.heads : 0) + (closed ? 2 * h.dim : 0)) * 2 : h.dim * 8);
    // Pages that a pass touches at most, for conversations of up to 2048 tokens: scratch of the threads and rows of a
    // prompt.
    const int64_t longest = std::min<int64_t>((h.positions + R - 1) / R * R, 2048),
                  row = deep4   ? 4 * (6 * h.dim + d.query + 9 * Past::WIDE + 2 * h.heads + A + h.heads * Past::INDEX +
                                       d.parts * d.rank) + K
                        : mixed ? 4 * ((dense ? 0 : 2 * four) + 2 * h.dim + 8 + std::max({flows, looks, dense ? 2 * h.hidden : 0}) +
                                       std::max({hy.keys * hy.twins * UNIT, A, int64_t(hy.grams * hy.size)})) + K
                                : 4 * (h.dim + std::max({W, h.hidden, closed ? h.dim : 0})) + K,
                  own = other ? 0
                        : compact ? longest * (4 * hd + 16)
                                : longest * (128 * h.heads / G + 64) + CHUNK * HD * 4 + h.heads / G * R * HD * 8;
    batch = SEGMENT / 8;
    // Experts: a thread has the rows of one, and a few rows need the results of all.
    chunk = size_t(K + 4 * h.hidden + 4 * h.dim);
    line = size_t(row + h.dim + 4 * ((h.ways & SIGMOIDS ? 2 : 1) * E + 2 * (h.top + shared)));
    const auto crowd = [&](int64_t t, int64_t rows) {
        return E ? t * std::min<int64_t>(rows, CHUNKS) * int64_t(chunk) + rows * (int64_t(line) - row) +
                       FEW * (h.top + shared) * (7 * h.hidden + 4 * h.dim)
                 : 0;
    };
    const auto space = [&](int64_t t) {
        return t * (R * (2 * K + std::max<int64_t>(4 * h.dim, 1024)) + own + 20 * PAGE) + batch * row + FEW * 3 * K +
               crowd(t, batch);
    };
    // If all weights must be read again, the disk decides the speed, and every thread costs memory. Of the experts most
    // stay in memory.
    if (!threads) {
        threads = crew();
        if (memory && memory < (E ? 8 * space(threads) : space(threads) + h.bytes)) threads = std::min(threads, 4);
    }
    least = space(threads);
    if (source) {
        need(!graphics || other, "a GPU needs the complete file, and the download has only begun");
        need(E, "the download of this model has only begun");
        if (!memory) memory = h.bytes + h.bytes / 4 + 2 * least; // room for everything, but not as a mapping
    }
    // Packed experts cannot be used where they lie in the file, and those that go to a GPU leave the memory.
    if (((h.storage && large) || (graphics && other)) && !memory) {
        memory = std::min(2 * h.bytes, installed() / 4 * 3) + 2 * least;
    }
    const bool whole = !memory || (memory >= 2 * (h.bytes + least) && !large);
    if (whole) batch = SEGMENT;
    if (whole) {
        void* p = mmap(nullptr, size_t(h.bytes), PROT_READ, MAP_SHARED, f.n, 0);
        need(p != MAP_FAILED, "cannot map the weight file");
        file.p = static_cast<uint8_t*>(p);
        file.n = size_t(h.bytes);
        base = file.p;
    } else {
#if defined(__APPLE__)
        fcntl(f.n, F_NOCACHE, 1);
#endif
        file = Map(room({h.small, stop}));
        base = load(f.n, rest, file.p);
        front = Map(vectors);
#if defined(__APPLE__)
        if (E && !source) { // the buffer for experts consists of pages of the file, see Store
            void* p = mmap(nullptr, size_t(h.bytes), PROT_READ, MAP_SHARED, f.n, 0);
            need(p != MAP_FAILED, "cannot map the weight file");
            distant.p = static_cast<uint8_t*>(p);
            distant.n = size_t(h.bytes);
        }
#endif
    }
    // Every offset, count and group number is checked here once, so the kernels never leave the file.
    auto inside = [&](int64_t o, int64_t n, int64_t align) {
        need(n >= 0 && o >= h.small && o % align == 0 && n <= rest.to && o <= rest.to - n, DAMAGED);
    };
    auto numbers = [&](const auto* v, int64_t n) {
        for (int64_t i = 0; i < n; i++) need(std::fabs(float(v[i])) < (sizeof *v == 2 ? 65505.f : 1e12f), DAMAGED);
    };
    auto floats = [&](int64_t o, int64_t n) {
        inside(o, n * 4, 64);
        numbers(at<float>(o), n);
    };
    if (h.storage && !large) {
        inside(h.codes, SHAPES * 256 + 16, 64);
        codes.reset(new Codes);
        need(tree_codes(at<uint8_t>(h.codes), at<uint8_t>(h.codes) + SHAPES * 256, compact, *codes), DAMAGED);
    }
    auto matrix = [&](const MatrixFile& m, int64_t k, int64_t n, int offset, size_t lead, int64_t from = HEAD,
                      int64_t to = 0) {
        if (!to) to = h.small;
        Matrix w;
        w.t.base = base;
        w.t.codes = codes.get();
        w.t.k = int(k);
        w.t.panels = int(n / R);
        w.t.top = offset;
        w.t.compact = compact;
        w.t.narrow = k <= 1024;
        w.lead = int(lead);
        w.unit = m.unit;
        w.base = m.base;
        inside(m.tree, n / R * int64_t(large ? 4 : codes ? 8 : sizeof(Panel)), 8);
        if (large)
            w.t.grid = at<uint32_t>(m.tree);
        else if (codes)
            w.t.at = at<int64_t>(m.tree);
        else
            w.t.dir = at<Panel>(m.tree);
        for (int i = 0; i < w.t.panels; i++) {
            const int64_t o = w.start(i);
            need(o >= from && o < to && o % 16 == 0, DAMAGED);
        }
        need(std::fabs(w.unit) < 1e12f && std::fabs(w.base) < 1e12f, DAMAGED);
        return w;
    };
    table = matrix(h.table, h.dim, h.vocab, compact ? 0 : h.zero - 128, Names::bytes(compact, h.vocab));
    floats(h.norm, mixed && !dense ? four : h.dim);
    if (deep4)
        inside(d.layer, h.layers * int64_t(sizeof(DeepLayerFile)), 64);
    else if (mixed)
        inside(hy.layer, h.layers * int64_t(sizeof(HybridLayerFile)), 64);
    else
        inside(h.layer, h.layers * int64_t(sizeof(LayerFile)), 64);
    if (compact) {
        const int64_t angles = (128 + (h.positions + 127) / 128) * (other ? Branched::PAIRS : hd / 2);
        floats(h.cos, angles);
        floats(h.sin, angles);
        if (deep4) {
            floats(d.cos, angles);
            floats(d.sin, angles);
        }
        floats(h.input, h.dim);
        need(table.unit > 0 && table.base > 0, DAMAGED);
        const bool wide = h.vocab > 65536;
        inside(h.place, h.vocab * (wide ? 4 : 2), 64);
        where = {base + h.place, wide};
        // The files of Qwen4 say 65536, the longest that was tried when they were made. The model itself was made for these.
        if (mixed && h.positions == 1 << 16) stretch(1 << 20);
    }
    const ExpertFile* expert = nullptr;
    int64_t largest = 0, packed = 0, area = 0;
    if (E) {
        inside(h.expert, h.layers * each1 * int64_t(sizeof(ExpertFile)), 64);
        expert = at<ExpertFile>(h.expert);
        for (int64_t i = 0; i < h.layers * each1; i++) {
            const ExpertFile& y = expert[i];
            need(y.at() >= h.far && (h.version > 6 || !y.often()) && y.bytes <= h.bytes - y.at() && !y.units() == !h.storage, DAMAGED);
            need(y.room() <= 6 * h.dim * h.hidden + 64 * PAGE || !h.storage, DAMAGED);
            largest = std::max(largest, y.room());
            if (h.storage) packed = std::max<int64_t>(packed, y.bytes);
            area += (y.room() + SPARE + PAGE - 1) / PAGE * PAGE;
        }
    }
    if (h.first.tree) {
        first = matrix(h.first, h.dim, h.vocab, 0, sizeof(Names), h.far, h.bytes);
        const bool wide = h.vocab > 65536;
        inside(h.seat, h.vocab * (wide ? 4 : 2), 64);
        seat = {base + h.seat, wide};
        for (int64_t i = 0; i < h.vocab; i++) need(seat[i] < uint32_t(h.vocab), DAMAGED);
        for (int i = 1; i < first.t.panels; i++) need(first.start(i) > first.start(i - 1), DAMAGED);
        first.end = E ? expert->at() : h.bytes;
        need(first.unit > 0 && first.end > first.start(first.t.panels - 1) && first.end <= h.bytes, DAMAGED);
    }
    if (h.text) {
        inside(h.text, sizeof(NamedFile), 8);
        const int64_t n = at<NamedFile>(h.text)->mark < 0 ? at<NamedFile>(h.text)->bytes : at<TextFile>(h.text)->bytes;
        inside(h.text, n, 8);
        text.open(at<uint8_t>(h.text), n, h.vocab);
        if (h.kind == 4)
            for (int i = 0; i < 3; i++) {
                std::vector<int64_t> t;
                text.encode(std::array{"<|vision_start|>", "<|image_pad|>", "<|vision_end|>"}[size_t(i)], true, t);
                if (t.size() == 1) sign[i] = t[0];
            }
    }
    if (h.note) {
        inside(h.note, 4, 8);
        const uint32_t n = *at<uint32_t>(h.note);
        inside(h.note, int64_t(n) + 4, 8);
        note.assign(at<char>(h.note) + 4, n);
    }
    const size_t lead = compact ? sizeof(Side) : 0;
    most = Exact::most(int(G));
    usual = Exact::head(int(G)) + size_t(2 * G) * (16 + 16 * 16 * 17);
    for (int64_t i = 0; deep4 && i < h.layers; i++) {
        const DeepLayerFile& y = at<DeepLayerFile>(d.layer)[i];
        need(!y.ratio || y.ratio == 4 || y.ratio == 128, DAMAGED);
        const bool two = y.ratio == 4;
        const int64_t D = h.dim, Q = d.query, V = Past::WIDE, I = Past::INDEX, both = two ? 2 : 1;
        DeepLayer o{};
        o.ratio = y.ratio;
        o.m[0] = matrix(y.m[0], D, padded(Q + V + (y.ratio ? 2 * both * V : 0) + (two ? h.heads + 4 * I : 0)), 0, lead);
        o.m[1] = matrix(y.m[1], Q, A + (two ? h.heads * I : 0), 0, lead);
        for (int g = 0; g < d.parts; g++) o.m[2 + g] = matrix(y.m[2 + g], A / d.parts, d.rank, 0, lead);
        o.m[2 + d.parts] = matrix(y.m[2 + d.parts], d.parts * d.rank, D, 0, lead);
        o.m[3 + d.parts] = matrix(y.m[3 + d.parts], D, E, 0, lead);
        int64_t spot = y.half;
        const auto half = [&](int64_t n) {
            const int64_t p = std::exchange(spot, spot + 2 * n);
            inside(p, 2 * n, 2);
            numbers(at<float16_t>(p), n);
            return at<float16_t>(p);
        };
        const auto full = [&](int64_t n) {
            const int64_t p = std::exchange(spot, spot + 4 * n);
            inside(p, 4 * n, 4);
            numbers(at<float>(p), n);
            return at<float>(p);
        };
        for (auto& v : o.mix) v = half(Deep::BRANCHES * D * Deep::MIX);
        for (auto* v : {&o.n1, &o.z1, &o.n2, &o.z2}) *v = half(D);
        for (auto* v : {&o.qn, &o.zq}) *v = half(Q);
        for (auto* v : {&o.ao, &o.zo}) *v = half(A);
        o.kn = half(V);
        if (y.ratio) {
            o.cn = half(V);
            o.place = half(y.ratio * both * V);
        }
        if (two) {
            o.icn = half(I);
            o.iplace = half(y.ratio * both * I);
        }
        spot = y.whole;
        for (auto& v : o.base) v = full(Deep::MIX);
        o.sink = full(h.heads);
        if (y.hash) {
            inside(y.hash, h.vocab * h.top, 1);
            o.hash = at<uint8_t>(y.hash);
            for (int64_t j = 0; j < h.vocab * h.top; j++) need(o.hash[j] < E, DAMAGED);
        } else
            o.bias = full(E);
        deep.push_back(o);
    }
    if (mixed) {
        int64_t spot;
        const auto half = [&](int64_t n) {
            const int64_t p = std::exchange(spot, spot + 2 * n);
            inside(p, 2 * n, 2);
            numbers(at<float16_t>(p), n);
            return at<float16_t>(p);
        };
        const int64_t D = h.dim, V = hy.keys * hy.twins * UNIT;
        for (int64_t i = 0; i < h.layers; i++) {
            const HybridLayerFile& part = at<HybridLayerFile>(hy.layer)[i];
            HybridLayer o{};
            o.looks = hy.looks[i / 64] >> i % 64 & 1;
            const bool grams = hy.grams && i == hy.place;
            const int64_t size[HybridLayerFile::COUNT][2] = {
                {hy.grams * hy.size, grams ? four + D : 0},
                {four, dense ? 0 : padded(hy.rank + 4)},
                {hy.rank, dense ? 0 : four},
                {D, o.looks ? looks : flows},
                {o.looks ? A : V, D},
                {dense ? D : four, dense ? 2 * h.hidden : padded(hy.rank + 4)}, // dense: to the hidden units and back
                {dense ? h.hidden : hy.rank, dense ? D : four},
                {D, dense ? 0 : padded(E + 1)}};
            for (int j = 0; j < HybridLayerFile::COUNT; j++)
                if (size[j][1]) o.m[j] = matrix(part.m[j], size[j][0], size[j][1], 0, lead);
            spot = part.front;
            for (int j = 0; j < 2; j++) {
                Gate& g = o.gate[j];
                if (dense) {
                    for (auto* v : {&g.n, &g.z}) *v = half(D);
                    continue;
                }
                for (auto* v : {&g.n, &g.z, &g.w}) *v = half(four);
                g.s = half(D);
            }
            for (auto* v : {&o.ao, &o.zo}) *v = half(size[4][0]);
            if (dense) o.zd = half(h.hidden);
            if (o.looks) {
                for (auto* v : {&o.nq, &o.nk}) *v = half(G * hd);
                for (auto* v : {&o.iq, &o.ik}) *v = half(UNIT);
            } else {
                o.conv = half(4 * (2 * hy.keys * UNIT + V));
                o.rate = half(V / UNIT);
                for (int64_t j = 0; j < V / UNIT; j++) need(float(o.rate[j]) <= 0, DAMAGED);
            }
            if (grams) {
                o.pg = half(four);
                o.pc = half(4 * four);
            }
            hybrid.push_back(o);
        }
        if (!dense) {
            tail.m[0] = matrix(hy.last[0], four, hy.rank, 0, lead);
            tail.m[1] = matrix(hy.last[1], hy.rank, four, 0, lead);
            spot = hy.front;
            for (auto* v : {&tail.g.n, &tail.g.z}) *v = half(four);
        }
        if (guide) {
            spot = ahead.front;
            for (int i = 0; i < 2; i++) {
                scout.m[i] = matrix(ahead.m[i], D, D, 0, lead);
                scout.n[i] = half(i ? D : four);
                scout.z[i] = half(D);
            }
            inside(ahead.words, h.vocab * 4, 4);
            scout.words = at<uint32_t>(ahead.words);
            for (int64_t i = 0; i < h.vocab; i++) need(scout.words[i] < guide->h.vocab, DAMAGED);
        }
        if (hy.grams) {
            floats(hy.book, int64_t(hy.count) << hy.window);
            inside(hy.prime, hy.grams * 16, 8);
            int64_t rows = 0;
            for (int j = 0; j < hy.grams; j++) {
                const int64_t *p = at<int64_t>(hy.prime) + 2 * j;
                need(p[0] > 0 && p[0] < int64_t(1) << 40 && p[1] >= 0 && p[1] < int64_t(1) << 40, DAMAGED);
                rows = std::max(rows, p[0] + p[1]);
            }
            const int64_t fit = (Hybrid::SHEET - 4) / (hy.size / hy.count * hy.step / 8),
                          bytes = (rows + fit - 1) / fit * Hybrid::SHEET;
            need(hy.gram >= h.far && hy.gram % Hybrid::SHEET == 0 && bytes <= h.bytes && hy.gram <= h.bytes - bytes, DAMAGED);
        }
    }
    for (int64_t i = 0; !other && i < h.layers; i++) {
        const LayerFile& y = at<LayerFile>(h.layer)[i];
        need(y.front >= HEAD && y.front % 64 == 0 && y.front <= h.small - int64_t(vectors), DAMAGED);
        const uint8_t* p = whole ? base + y.front : front.p;
        const float* n = compact ? nullptr : reinterpret_cast<const float*>(p);
        const float16_t* v = compact ? reinterpret_cast<const float16_t*>(p) : nullptr;
        const int64_t D = h.dim;
        const auto half = [&](int64_t offset) { return v ? v + offset : nullptr; };
        Layer o{{},
                {matrix(y.m[0], D, W, 0, lead), matrix(y.m[1], A, D, 0, lead),
                 matrix(y.m[2], D, E ? E : 2 * h.hidden, 0, lead), E ? Matrix{} : matrix(y.m[3], h.hidden, D, 0, lead)},
                y.front,
                n,
                n ? n + D : nullptr,
                half(0),
                half(D),
                half(2 * D),
                half(3 * D),
                half(4 * D),
                half(4 * D + A),
                E ? nullptr : half(4 * D + 2 * A),
                y.q,
                y.k,
                y.v,
                y.so,
                y.g,
                y.u,
                y.d};
        int64_t back = int64_t(vectors / 2);
        if (closed) {
            o.c2 = half(back -= D);
            o.c1 = half(back -= D);
        }
        if (h.ways & SINKS) o.sink = half(back -= h.heads);
        if (large && !(h.ways & RAW)) {
            o.nk = half(back -= G * hd);
            o.nq = half(back -= G * hd);
        }
        if (compact) {
            inside(y.cache, G * hd / 2 + (h.ways & SIGMOIDS ? 4 * E : 0), 16);
            const uint8_t* b = at<uint8_t>(y.cache);
            if (h.ways & SIGMOIDS) {
                o.bias = at<float>(y.cache + G * hd / 2);
                numbers(o.bias, E);
            }
            auto stream = [&] {
                Stream c;
                for (int g = 0; g < 16; g++, b++) {
                    need(*b >= 2 && *b <= 8, DAMAGED);
                    c.bits[g] = *b;
                    c.at[g] = uint16_t(c.bytes);
                    c.bytes += 16 * *b;
                    c.limit[g] = 1.f / float(((1 << (*b - 1)) - 1) << (8 - *b));
                    c.fine[g] = 1.f / float(1 << (8 - *b));
                    c.up[g] = (8 - *b) * 0x01010101;
                }
                return c;
            };
            size_t used = 0;
            for (int g = 0; g < G; g++) {
                Slot c{};
                c.at = used;
                for (int j = 0; j < hd / HD; j++) c.keys += (c.k[j] = stream()).bytes;
                for (int j = 0; j < hd / HD; j++) c.values += (c.v[j] = stream()).bytes;
                used += c.bytes();
                o.slot.push_back(c);
            }
            widths.push_back(used);
        }
        l.push_back(std::move(o));
    }
    if (compact) arrange();
    if (deep4) shape.reset(new PastShape(*this));
    if (mixed) shape.reset(new FlowShape(*this, threads));
    if (shape) segment = lasting = shape->bytes;
    // Pieces in the order of a pass: the layers, then the token table, which comes first in the file. The matrices
    // follow each other.
    std::vector<Matrix*> all{&table};
    for (auto& y : l)
        for (auto& w : y.m)
            if (w.t.panels) all.push_back(&w);
    for (auto& y : deep)
        for (auto& w : y.m) all.push_back(&w);
    for (auto& y : hybrid)
        for (auto& w : y.m)
            if (w.t.panels) all.push_back(&w);
    for (auto& w : tail.m)
        if (w.t.panels) all.push_back(&w);
    for (auto& w : scout.m)
        if (w.t.panels) all.push_back(&w);
    const size_t each = E ? 3 : 4; // matrices of a layer, not of kinds 3 and 4
    const auto router = [&](size_t i) {
        for (auto& y : deep)
            if (all[i] == y.m + DeepLayerFile::COUNT - 1) return true;
        for (auto& y : hybrid)
            if (all[i] == y.m + HybridLayerFile::COUNT - 1) return true;
        return !shape && E && i && i % each == 0;
    };
    const auto begin = [&](size_t i) {
        return !i                      ? HEAD
               : i == all.size()       ? h.small
               : i % each == 1 && !shape ? l[i / each].front
                                       : all[i]->start(0);
    };
    for (size_t i = 0; i < all.size(); i++) all[i]->end = begin(i + 1);
    std::vector<Piece> piece;
    size_t widest = 0;
    for (size_t i = 1; i <= all.size(); i++) {
        Matrix& w = *all[i % all.size()];
        const int64_t from = begin(i % all.size());
        need(shape || i % each != 1 || i == all.size() || w.start(0) >= from + int64_t(vectors), DAMAGED);
        for (int p = 0, n = w.t.panels; p < n;) {
            Piece c{p ? w.start(p) : from, w.end};
            int e = p + 1;
            while (e < n && (whole || room({c.from, w.start(e + 1)}) <= WIDTH)) e++;
            c.to = w.start(e);
            need(c.from >= from && c.from <= c.to && c.to <= w.end, DAMAGED);
            w.part.push_back({p, e, int(piece.size())});
            piece.push_back(c);
            widest = std::max(widest, room(c));
            p = e;
        }
    }
    std::vector<bool> keep(piece.size());
    size_t kept = 0, buffer = 0, windows = 0, rows = 0;
    int64_t unused = 0; // of the limit
    int slots = 3;
    if (!whole && E) {
        buffer = Store::least(size_t(largest), threads, size_t(packed));
        // The buffer lends memory to conversations. Those of kinds 3 and 4 have no other place, so there is always enough
        // for one with several thousand tokens. Longer ones and more of them take the memory of experts, and they wait for
        // each other if there is no more: see Scheduler::less.
        if (shape) buffer += shape->room(int(std::min<int64_t>((h.positions + R - 1) / R * R, 8192)));
        least += int64_t(buffer);
    }
    if (!whole) {
        // The routers stay in memory: they know early which experts must be read.
        for (size_t i = 0; E && i < all.size(); i++)
            if (router(i))
                for (const Part& c : all[i]->part) {
                    keep[size_t(c.piece)] = true;
                    kept += room(piece[size_t(c.piece)]);
                }
        if (E && (!shape || mixed)) ways = Map(size_t(h.layers * h.dim * (mixed ? 16 : 4)));
        for (size_t i = 0; i < hybrid.size() && ways.n; i++) // gates that are half open
            for (size_t c = size_t(4 * h.dim), k = 0; k < c; k++)
                reinterpret_cast<float*>(ways.p)[i * c + k] = .5f * float(hybrid[i].gate[1].w[k]);
        if (E) foresight.shape(int(h.layers), int(h.experts));
        least += int64_t(kept + ways.n + foresight.bytes() + circle.size() * sizeof(float));
        const size_t routers = kept;
        double sum = 0, seen = 0;
        for (size_t i = 0; i < piece.size(); i++)
            if (!keep[i]) sum += double(room(piece[i]));
        least += int64_t(room(rest) + vectors + widest * size_t(slots)) + (compact ? 0 : longest * 256);
        if (flags & ZD_DISK) {
            windows = size_t(talks * 2 * (longest / R * int64_t(usual) + 2 * PAGE));
            least += int64_t(windows) + talks * 2 * (compact ? int64_t(segment)
                                                             : h.layers * ((int64_t(usual) + PAGE - 1) / PAGE * PAGE));
        }
        if (memory < 0) return;
        limit = std::max(memory, least);
        // A megabyte of the table of guesses saves more time than one of the weights.
        if (h.guess && memory - least >= stop - last) {
            memory -= stop - last;
            hints = Map(size_t(stop - last));
            hint = hints.p;
        }
        // So do the vectors of the last tokens, if the table with all of them is on the disk.
        if (first.t.panels && first.part.empty()) {
            recent.shape(h.dim, std::clamp<int64_t>((memory - least) / 512 / (2 * h.dim), 0, 2048));
            memory -= int64_t(recent.bytes());
        }
        // More rows per pass and more reading ahead, if at least as much is left for weights. For experts this matters
        // more, because the rows of a prompt need nearly all of them.
        while (batch < (shape ? SEGMENT : E ? 4 * SEGMENT : SEGMENT / 4)) {
            const int64_t more = batch * row + int64_t(widest) + crowd(threads, 2 * batch) - crowd(threads, batch);
            if (memory - least <= (E ? 4 : 2) * more) break;
            memory -= more;
            batch *= 2;
            slots = 4;
        }
        const double share = graphics && !other ? 0 : std::max(0., double(memory - least) / sum);
        // Evenly spread, so reading overlaps with computing.
        for (size_t i = 0; i < piece.size(); i++) {
            const size_t n = room(piece[i]);
            if (keep[i]) continue;
            seen += double(n);
            if (double(kept - routers + n) <= share * seen) {
                keep[i] = true;
                kept += n;
            }
        }
        // Neighbours that stay become one piece. So a product is one job for the threads, not one for every piece, and
        // less memory is lost between them.
        std::vector<Piece> joined;
        std::vector<bool> stays;
        kept = 0;
        for (size_t i = 1; i <= all.size(); i++) {
            std::vector<Part> part;
            for (const Part& c : all[i % all.size()]->part) {
                const Piece& p = piece[size_t(c.piece)];
                const bool stay = keep[size_t(c.piece)];
                if (!part.empty() && stay && stays.back()) {
                    kept -= room(joined.back());
                    joined.back().to = p.to;
                    part.back().last = c.last;
                } else {
                    part.push_back({c.first, c.last, int(joined.size())});
                    joined.push_back(p);
                    stays.push_back(stay);
                }
                if (stay) kept += room(joined.back());
            }
            all[i % all.size()]->part = std::move(part);
        }
        piece = std::move(joined);
        keep = std::move(stays);
        if (kept) held = Map(kept);
        // What is left is for the experts, and what the conversations will need, as long as they do not need it.
        if (E) {
            buffer += size_t(std::max<int64_t>(0, memory - least + int64_t(routers) - int64_t(kept))) + windows;
            const size_t talk = flags & ZD_DISK ? size_t(talks * (longest / R)) * segment : 0;
            const size_t enough = size_t(area) + Store::least(size_t(largest), threads, size_t(packed)) + windows + talk;
            if (!shape && buffer > enough) {
                unused = int64_t(buffer - enough);
                buffer = enough;
            }
            // The rows of a long pass have their own part of the limit, which is free most of the time.
            rows = loan(*this, batch);
            buffer += rows;
        } else
            unused = memory - least - int64_t(kept);
    }
    Seal seal(large);
    std::memset(top + offsetof(Header, digest), 0, sizeof h.digest);
    seal.add(top, HEAD);
    int64_t at = HEAD;
    Map one(whole ? 0 : std::max(widest, WIDTH));
    kept = 0;
    // The pieces that stay, in the order of the file.
    for (size_t i = 0; i < all.size(); i++)
        for (const Part& c : all[i]->part) {
            Matrix& w = *all[i];
            Piece& p = piece[size_t(c.piece)];
            const bool stays = keep[size_t(c.piece)];
            need(p.from == at, DAMAGED);
            at = p.to;
            if (!whole) {
                w.t.base = load(f.n, p, stays ? held.p + kept : one.p);
                if (stays) {
                    p.base = w.t.base;
                    kept += room(p);
                }
            }
            seal.add(w.t.base + p.from, size_t(p.to - p.from));
            if (!shape && i % each == 1 && !c.first) {
                const uint8_t* v = w.t.base + p.from;
                if (compact)
                    numbers(reinterpret_cast<const float16_t*>(v), int64_t(vectors / 2));
                else
                    numbers(reinterpret_cast<const float*>(v), int64_t(vectors / 4));
                if (ways.n) std::memcpy(ways.p + i / each * size_t(h.dim) * 4, v + h.dim * 4, size_t(h.dim) * 4);
            }
            for (int j = c.first; j < c.last; j++) {
                need(w.start(j) >= p.from && tree_check(w.t, j, p.from, p.to), DAMAGED);
                if (i && compact) numbers(w.side<Side>(j)->scale, 2 * R);
                if (i) continue;
                const Names& o = *w.side<Names>(j);
                numbers(o.norm, compact ? 2 * R : R);
                if (compact)
                    for (int k = 0; k < R; k++) {
                        const uint32_t v = o.number(k, where.wide);
                        need(float(o.scale[k]) > 0 && v < h.vocab && where[v] == uint32_t(j * R + k), DAMAGED);
                    }
            }
        }
    seal.add(base + h.small, size_t(rest.to - h.small));
    // The sines of exact files and the table of likely next tokens.
    for (int64_t o = rest.to, n; o < stop; o += n) {
        n = std::min<int64_t>(stop - o, WIDTH);
        const uint8_t* p = whole ? base + o : one.p;
        if (!whole) transfer(f.n, false, one.p, size_t(n), o, "cannot read the weight file");
        seal.add(p, size_t(n));
        if (!compact && o < h.turn + turns)
            numbers(reinterpret_cast<const float*>(p), std::min(n, h.turn + turns - o) / 4);
        const int64_t from = std::max(o, last);
        if (hints.n && from < o + n) std::memcpy(hints.p + (from - last), p + (from - o), size_t(o + n - from));
    }
    uint8_t digest[32];
    seal.end(digest);
    need(at == h.small && !std::memcmp(digest, h.digest, 32),
         "the weight file is damaged: its checksum does not match");
    if (h.guess) {
        GuessFile g;
        if (whole) hint = base + last;
        if (!hint) transfer(f.n, false, one.p, GuessFile::PAGE, last, "cannot read the weight file");
        std::memcpy(&g, hint ? hint : one.p, sizeof g);
        need(
            g.pages > 0 && int64_t(g.pages) + 1 <= (stop - last) / GuessFile::PAGE && (g.bits == 16 || g.bits == 20),
            DAMAGED);
        guesses = g;
    }
    if (source && flags & ZD_LOCAL) {
        for (int64_t e = 0; e < h.layers * each1; e++) gone.push_back(!source->has(int(e)));
        for (int64_t i = 0; i < h.layers; i++) {
            const uint8_t* const g = without(i);
            need(std::count(g, g + E, 0) >= h.top && !std::count(g + E, g + each1, 1),
                 "too little of this model is on the computer to use it without the network");
        }
    }
    if (E) {
        const Tight::Form form{int(h.dim), int(h.hidden), deep4};
        CopyFile lighter; // the habits are those with the original
        std::memcpy(&lighter, top + COPY, sizeof lighter);
        const int copy = whole ? -1 : dup(f.n);
        need(whole || copy >= 0, "cannot read the weight file");
        store.reset(new Store(copy, whole ? base : distant.p, expert, int(h.layers * each1), int(each1), whole ? 0 : buffer,
                              Store::least(size_t(largest), threads, size_t(packed)), windows, rows,
                              [this](int e, const uint8_t* p, size_t n) { return sound(e, p, int64_t(n)); }, std::move(source),
                              h.storage ? &form : nullptr,
                              flags & ZD_LEARN ? std::make_unique<Habits>(path, lighter.good() ? lighter.bytes : h.bytes, size_t(h.layers * each1)) : nullptr));
    }
    if (whole && !E) { // every token needs all of it, but not the table with the tokens of the input, if it has one of its own, and not the guesses
        const int64_t end = h.guess ? last : h.bytes, a = first.t.panels ? first.start(0) : end, b = first.t.panels ? int64_t(first.end) : end;
        grip.reset(new Grip({{base, size_t(a)}, {base + b, size_t(end - b)}}));
    }
    // The feed closes it.
    if (!whole) {
        resident = room(rest) + vectors + held.n + hints.n + recent.bytes();
        feed.reset(new Feed(f.n, piece, slots));
        f.n = -1;
        purse.fill(unused, store.get(), limit);
    }
}

void zd_model::level() {
    static constexpr int64_t STEP = 4 << 20;
    if (way && !way->idle()) return; // it lends and gives back by itself
    const int64_t under = purse.under();
    if (under < 0) {
        const size_t more = size_t((-under / STEP + 1) * STEP);
        if (purse.spare() > 8 * more && purse.lend(more)) extra += more; // else conversations need it
    } else if (extra && under > 8 * STEP)
        purse.give(std::exchange(extra, 0));
}

// Is this expert with so many bytes what the converter has written, and do its kernels stay inside of it? The checksums of a
// packed one have been compared already.
bool zd_model::sound(int e, const uint8_t* p, int64_t bytes) const {
    const int D = int(h.dim), M = int(h.hidden), P = (2 * M + D) / R;
    const bool sized = h.kind == 3;
    const int64_t top = int64_t(sizeof(ExpertHead)) + (sized ? 4 : 2) * M + 4 * P;
    if (bytes < top || (!h.storage && checksum(p, size_t(bytes)) != at<ExpertFile>(h.expert)[e].check)) return false;
    const Expert x(p, D, M, sized, h.ways);
    const uint32_t* start = x.t[0].grid;
    for (int i = 0; i < P; i++) {
        const int64_t from = i ? int64_t(start[i]) * 16 : top + 128,
                      to = i + 1 < P ? int64_t(start[i + 1]) * 16 - 128 : bytes;
        if (int64_t(start[i]) * 16 < from || to > bytes) return false;
        const int part = i >= 2 * M / R;
        if (!tree_check(x.t[part], part ? i - 2 * M / R : i, from, to)) return false;
        const float16_t* v = reinterpret_cast<const Side*>(p + int64_t(start[i]) * 16)[-1].scale;
        for (int j = 0; j < 2 * R; j++)
            if (!std::isfinite(float(v[j]))) return false;
    }
    for (int i = 0; i < M; i++)
        if (!std::isfinite(float(x.mean[i])) || (x.size && !std::isfinite(float(x.size[i])))) return false;
    for (int i = 0; i < 2; i++)
        if (!std::isfinite(x.h->unit[i]) || !std::isfinite(x.h->base[i])) return false;
    return true;
}

extern "C" {
const char* zd_error(void) { return message.c_str(); }
}

zd_model* open_model(const char* path, int threads, int flags, int64_t memory, int talks, int gpu, int64_t gpu_memory, zd_model* guide) {
    zd_model* out = nullptr;
    guard([&] {
        need(path && threads >= 0 && threads <= 64 && !(flags & ~127) && memory >= 0 && gpu_memory >= 0,
             "invalid arguments");
        need(gpu < 0 || !(flags & ZD_DISK), "conversations cannot be on the disk and on a GPU");
        std::unique_ptr<zd_model> m(new zd_model);
        m->threads = threads;
        m->flags = flags;
        m->talks = talks;
        m->guide = guide;
        m->fault = flags & ZD_FAULT;
        m->isa = flags & ZD_SCALAR ? scalar_isa() : flags & ZD_NEON || !sme_isa() ? neon_isa() : sme_isa();
        if (!guide && Thin::known(path)) { // another model that is nearly the same, and what changes it
            struct stat s;
            need(!stat(path, &s), "cannot open the weight file");
            m->open(Thin::base(path).c_str(), memory ? std::max<int64_t>(1, memory - s.st_size) : 0, gpu >= 0);
            m->thin = std::make_shared<const Thin>(path, *m);
            m->least += s.st_size;
        } else
            m->open(path, memory, gpu >= 0);
        if (gpu >= 0 && m->h.kind > 2) {
            m->aide = helper(*m, gpu, gpu_memory);
            m->store->share(*m->aide);
        } else if (gpu >= 0) {
            need(m->h.kind == 2, "only files of large models can use a GPU");
            need(m->h.version < 10, "a GPU cannot run this model yet");
            m->card.reset(new Card(*m, gpu, gpu_memory));
            m->batch = (*m->card)->rows();
        }
        if (m->flags & ZD_DISK) {
            need(Cipher::usable(), "conversations on the disk need a CPU with AES instructions");
            m->spill.reset(new Spill(*m));
        }
        if (guide) {
            if (!m->feed) madvise(const_cast<uint8_t*>(m->base), size_t(m->h.bytes), MADV_WILLNEED); // it will need all of them
            guide->beside += m->h.bytes;
            guide->refs.fetch_add(1, std::memory_order_relaxed);
        }
        out = m.release();
    });
    return out;
}

int64_t least_memory(const char* path, int threads, int flags, int talks) {
    int64_t out = -1;
    guard([&] {
        zd_model m;
        m.threads = threads;
        m.flags = flags;
        m.talks = talks;
        m.isa = neon_isa();
        struct stat s{};
        const bool thin = Thin::known(path);
        need(!thin || !stat(path, &s), "cannot open the weight file");
        m.open(thin ? Thin::base(path).c_str() : path, -1);
        out = m.least + s.st_size;
    });
    return out;
}

extern "C" {
zd_model* zd_open(const char* path, int threads, int flags, int64_t memory) {
    return open_model(path, threads, flags, memory, 1);
}

zd_model* zd_open_gpu(const char* path, int threads, int flags, int64_t memory, int gpu, int64_t gpu_memory) {
    return open_model(path, threads, flags, memory, gpu < 0 ? 1 : 8, gpu, gpu_memory); // eight conversations at once
}

zd_model* zd_scout(const char* path, zd_model* guide, int flags, int64_t memory) {
    if (guard([&] { need(guide && !guide->card && !guide->aide, "a model on a GPU has no scout"); })) return nullptr;
    return open_model(path, guide->threads, flags, memory, guide->talks, -1, 0, guide);
}

void zd_close(zd_model* m) {
    if (!m || m->refs.fetch_sub(1, std::memory_order_acq_rel) != 1) return;
    zd_model* const guide = m->guide;
    if (guide) guide->beside -= m->h.bytes;
    delete m;
    zd_close(guide);
}

int zd_skip(zd_model* m, float least) {
    return guard([&] {
        need(m && m->h.experts, "only models with experts can leave some out");
        need(least >= 0 && least * float(m->h.top) < .99f, "the share is too large");
        m->skip = std::max(least, m->h.share);
        if (m->card) (*m->card)->skip(m->skip);
    });
}

int zd_ease(zd_model* m, int64_t bytes) {
    return guard([&] {
        need(m && bytes >= 0, "invalid arguments");
        need(m->purse.ease(size_t(bytes)), "the experts of this model are not pages of a file, or the system does not tell how much memory is free");
    });
}

int zd_prefer(zd_model* m, float margin) {
    return guard([&] {
        need(m && m->h.experts, "only models with experts can prefer some");
        need(!m->card, "the experts on a GPU are always the best ones");
        need(margin >= 0 && margin <= 100, "the margin is too large");
        m->prefer = margin;
    });
}

int zd_rough(zd_model* m, float share) {
    return guard([&] {
        need(m && m->h.experts && m->h.storage, "only models with packed experts can read them without their last bits");
        need(!m->card, "a GPU needs all bits");
        need(share >= 0 && share <= 1, "the share is too large");
        m->rough = share;
    });
}

int zd_guess(const zd_model* m, const int64_t* tokens, int64_t n, int most, int64_t* token, float* chance) {
    int count = -1;
    guard([&] {
        need(m && n >= 0 && most >= 0, "invalid arguments");
        for (int64_t i = std::max<int64_t>(0, n - 3); i < n; i++)
            need(tokens[i] >= 0 && tokens[i] < m->h.vocab, "invalid token");
        std::vector<Likely> all(size_t(std::min(most, 3 * GuessFile::SLOTS)));
        const int k = m->likely(tokens + n, int(std::min<int64_t>(n, 3)), all.data(), int(all.size()));
        for (int i = 0; i < k; i++) {
            token[i] = all[size_t(i)].token;
            chance[i] = all[size_t(i)].chance;
        }
        count = k;
    });
    return count;
}

int64_t zd_size(const zd_session* s) { return int64_t(s->bytes()); }

int64_t zd_filed(const zd_session* s) { return int64_t(s->filed()); }

int zd_info(const zd_model* m, int64_t* o) {
    const auto& h = m->h;
    const int64_t v[] = {
        h.layers,
        h.dim,
        h.hidden,
        h.kv,
        h.heads,
        h.vocab,
        h.positions,
        h.bytes,
        h.kind,
        int64_t(m->compact ? m->segment
                           : size_t(h.layers) * (Exact::head(int(h.kv)) + size_t(2 * h.kv) * (16 + 16 * 16 * 15))),
        m->hd,
        h.experts,
        h.top};
    std::copy(std::begin(v), std::end(v), o);
    return 0;
}

const char* zd_tier(const zd_model* m) { return m->card ? (*m->card)->name() : m->aide ? m->aide->name() : m->isa->name; }

zd_session* zd_session_open(zd_model* m, int cap) {
    zd_session* s = nullptr;
    guard([&] {
        need(m && cap > 0 && cap <= m->h.positions, "invalid capacity");
        s = new zd_session(m, cap);
    });
    return s;
}

void zd_session_close(zd_session* s) { delete s; }

int zd_length(const zd_session* s) { return s->n; }

int zd_truncate(zd_session* s, int n) {
    return guard([&] {
        Busy b;
        b.take(s);
        need(n >= 0 && n <= s->n, "invalid length");
        need(s->past || s->left(n) == n, "this conversation has given back what it needs to go on from there");
        s->rewind(n);
        s->n = n;
        s->mark = std::min(s->mark, n);
    });
}

// The pass of a file of kind 3 or 4.
static std::unique_ptr<Branched> branched(zd_model& m, Scratch& z) {
    if (m.h.kind == 4 && m.h.version == 13) return std::make_unique<Dense>(m, z);
    if (m.h.kind == 4) return std::make_unique<Hybrid>(m, z);
    return std::make_unique<Deep>(m, z);
}

bool zd_session::whole(int tokens) {
    if (!(m->flags & ZD_NEURAL)) return false;
    Lease z(m);
    return (past ? branched(*m, *z)->most(tokens, past->done) : Decoder(*m, *z).most(*this, n, tokens)) > 0;
}

int zd_eye(zd_model* m, const char* file) {
    return guard([&] {
        need(m && file && !m->guide, "invalid arguments");
        need(m->h.kind == 4 && m->compact, "this model cannot see");
        auto eye = std::make_shared<const zd::Eye>(file, *m);
        std::lock_guard<std::mutex> g(m->lock);
        m->eye = std::move(eye);
        std::copy_n(m->eye->h.token, 3, m->sign);
    });
}

int zd_sieve(zd_model* m, const char* file) {
    return guard([&] {
        need(m && file && !m->guide && !m->card, "invalid arguments");
        Lease z(m);
        m->adopt(std::make_shared<const zd::Sieve>(file, *m, z->pool), false);
    });
}

int zd_study(zd_model* m, const char* file) {
    return guard([&] {
        need(m && file && *file && !m->guide && !m->card && m->compact, "invalid arguments");
        Lease z(m);
        if (!access(file, F_OK)) {
            std::shared_ptr<const zd::Sieve> made;
            try {
                made = std::make_shared<const zd::Sieve>(file, *m, z->pool);
            } catch (const std::exception&) {
                // It is damaged, and another one will take its place.
            }
            if (made && m->flare && !made->ahead()) made = nullptr; // it comes from a time without this network
            if (made) return need(m->adopt(std::move(made), true), "no memory for the rough copy of the token table");
        }
        m->apprentice = std::make_unique<zd::Apprentice>(*m, file);
    });
}

int zd_quick(zd_model* m) { return m && m->quick(); }

int zd_flare(zd_model* m, const char* file) {
    return guard([&] {
        need(m && file && !m->guide && !m->card, "invalid arguments");
        std::shared_ptr<const zd::Flare> flare;
        {
            Lease z(m);
            flare = std::make_shared<const zd::Flare>(file, *m, z->pool);
        }
        m->beside += flare->h.bytes;
        {
            std::lock_guard<std::mutex> g(m->lock);
            if (m->flare) m->beside -= m->flare->h.bytes;
            m->flare = std::move(flare);
        }
        if (m->apprentice) m->apprentice = std::make_unique<zd::Apprentice>(*m, std::string(m->apprentice->file)); // it needs other states now
    });
}

int zd_ahead(zd_session* s, int64_t token, int count, float* hidden) {
    return guard([&] {
        need(s && hidden && count > 0 && token >= 0 && token < s->m->h.vocab, "invalid arguments");
        need(s->m->flare != nullptr, "this model does not guess several words at once");
        Busy b;
        b.take(s, false);
        if (!s->trace) s->trace = std::make_unique<zd::Flare::Past>();
        std::vector<float> word(size_t(s->m->h.dim));
        Lease z(s->m);
        Decoder::token(*s->m, token, word.data());
        s->m->flare->guess(z->pool, *s->trace, s->n, word.data(), count, hidden);
        finite(hidden, count * s->m->h.dim);
    });
}

int zd_follow(zd_model* m, const float* hidden, int64_t last, int k, uint32_t* token, float* score) {
    return guard([&] {
        need(m && hidden && token && score && last >= 0 && last < m->h.vocab && k > 0, "invalid arguments");
        need(m->flare && m->flare->chained(), "this model has no pairs of tokens");
        for (int i = 0; i < k; i++) need(token[i] < uint64_t(m->h.vocab), "invalid token");
        m->flare->follow(hidden, last, k, m->muse.cap, token, score);
    });
}

int zd_see(zd_model* m, const uint8_t* rgb, int height, int width, int most, int* size, int64_t* ids, const int32_t* cancel) {
    return guard([&] {
        need(m && rgb && size, "invalid arguments");
        std::shared_ptr<const zd::Eye> eye;
        {
            std::lock_guard<std::mutex> g(m->lock);
            eye = m->eye;
        }
        need(eye != nullptr, "this model has no eye");
        const auto wanted = eye->size(*m, rgb, height, width, most);
        std::copy_n(wanted.begin(), 3, size);
        if (!ids) return;
        const auto p = eye->see(*m, rgb, height, width, {wanted[0], wanted[1]}, cancel);
        for (int i = 0; i < p->size(); i++) ids[i] = p->id(i);
    });
}

int zd_picture(zd_model* m, int rows, int columns, const float* vectors, int64_t* ids) {
    return guard([&] {
        need(m && vectors && ids && !m->guide && m->h.kind == 4 && rows > 0 && columns > 0 && rows <= 4096 / columns, "invalid arguments");
        const size_t n = size_t(rows * columns) * size_t(m->h.dim);
        for (size_t i = 0; i < n; i++) need(std::fabs(vectors[i]) < 65520, "a vector has numbers that do not fit into half precision");
        auto p = std::make_shared<zd::Picture>();
        p->rows = rows;
        p->columns = columns;
        p->mark(vectors, n * 4);
        for (int i = 0; i < p->size(); i++) ids[i] = p->id(i);
        if (m->gallery.find(p->id(0))) return;
        Lease z(m);
        const auto block = std::make_shared<Block>(n * 2, m->feed ? m->store.get() : nullptr);
        float16_t* const o = reinterpret_cast<float16_t*>(block->data.p);
        for (size_t i = 0; i < n; i += 4) save(o + i, vld1q_f32(vectors + i));
        p->vector = {block, o};
        m->gallery.add(std::move(p));
    });
}

int zd_seen(zd_model* m, int64_t id, float* vectors) {
    return guard([&] {
        need(m && vectors, "invalid arguments");
        if (id >= 0) {
            need(m->h.kind == 2 && m->compact && !m->card && id < m->h.vocab, "invalid token");
            Lease z(m);
            return Decoder::token(*m, id, vectors);
        }
        const auto p = id >= INT32_MIN ? m->gallery.find(int32_t(id)) : nullptr;
        need(p != nullptr, UNSEEN);
        const size_t n = size_t(p->size()) * size_t(m->h.dim);
        for (size_t i = 0; i < n; i += 4) vst1q_f32(vectors + i, load(p->vector.get() + i));
    });
}

int zd_append(zd_session* s, const int64_t* ids, int n, int domain, float* hidden, const int32_t* cancel) {
    return zd_append_states(s, ids, n, domain, hidden, nullptr, 0, cancel);
}

int zd_append_states(zd_session* s, const int64_t* ids, int n, int domain, float* hidden, float* states, int count, const int32_t* cancel) {
    return guard([&] {
        need(s && ids && hidden && n > 0 && (domain == ZD_ROW || domain == ZD_PROMPT), "invalid arguments");
        need(count >= 0 && count <= n && (!count || (states && (s->m->h.kind == 4 || s->m->flare))) && !s->m->guide, "there are no such states");
        Busy b;
        b.take(s);
        need(n <= s->limit - s->n, "the session is full");
        for (int i = 0; i < n; i++) need(ids[i] >= (s->m->h.kind == 4 ? INT32_MIN : 0) && ids[i] < s->m->h.vocab, "invalid token");
        need(domain == ZD_ROW || (!s->m->compact && !s->m->feed),
             "the prompt domain needs an exact weight file and no memory limit");
        need(domain == ZD_ROW || !s->n || n == 1, "the prompt domain needs the whole prompt in one call");
        try {
            Lease z(s->m);
            if (s->past)
                try {
                    branched(*s->m, *z)->append(*s, ids, n, hidden, cancel, states, count);
                } catch (const Bridge::Failure&) { // the processor computes all of it
                    const auto pass = branched(*s->m, *z);
                    pass->unaided = true;
                    pass->append(*s, ids, n, hidden, cancel, states, count);
                }
            else {
                Decoder d(*s->m, *z);
                if (domain == ZD_PROMPT && n > 1)
                    d.prompt(*s, ids, n, hidden, cancel);
                else
                    try {
                        d.append(*s, ids, n, hidden, cancel, states, count);
                    } catch (const Bridge::Failure&) {
                        s->rewind(s->n);
                        Decoder again(*s->m, *z);
                        again.unaided = true;
                        again.append(*s, ids, n, hidden, cancel, states, count);
                    }
            }
        }
        // A part of the prompt may be in the file already.
        catch (...) {
            try {
                s->rewind(s->n);
            } catch (...) {
                s->stored = -1;
            }
            throw;
        }
        finite(hidden, s->m->h.dim);
        s->n += n;
        if (n >= R) s->mark = std::max(s->mark, s->n); // fewer: a part of an answer
        s->trim(s->n);
    });
}

int zd_run(const zd_lane* v, int n) { return zd_run_tree(v, nullptr, n); }

int zd_run_tree(const zd_lane* v, const int32_t* parent, int n) { return zd_run_states(v, parent, nullptr, n); }

int zd_run_states(const zd_lane* v, const int32_t* parent, float* const* states, int n) {
    return guard([&] {
        need(v && n > 0 && n <= ROWS, "invalid lanes");
        Busy b;
        for (int i = 0; i < n; i++) {
            need(v[i].session && v[i].session->m == v[0].session->m, "invalid lane");
            need(v[i].token >= (v[0].session->m->h.kind == 4 ? INT32_MIN : 0) && v[i].token < v[0].session->m->words(), "invalid token");
            need(v[0].session->m->guide ? states && states[i] : !states || !states[i] || v[0].session->m->h.kind == 4 || v[0].session->m->flare,
                 "there are no such states");
            if (!i || v[i - 1].session != v[i].session) {
                b.take(v[i].session);
                int e = i;
                while (e < n && v[e].session == v[i].session) e++;
                need(e - i <= v[i].session->limit - v[i].session->n, "the session is full");
                need(!parent || parent[i] == -2 || !v[i].session->past, "this model cannot try several ways at once");
                for (int k = i; k < e && parent; k++)
                    need(k == i               ? parent[k] == -1 || parent[k] == -2
                         : parent[i] == -2 ? parent[k] == k - 1
                                              : parent[k] >= i && parent[k] < k,
                         "invalid branches");
            }
        }
        zd_model* m = v[0].session->m;
        try {
            Lease z(m);
            if (m->shape)
                branched(*m, *z)->lanes(v, n, states);
            else
                Decoder(*m, *z).lanes(v, parent, n, states);
            for (int i = 0; i < n; i++)
                if (v[i].hidden) finite(v[i].hidden, m->h.dim);
        } catch (...) {
            for (int i = 0; i < n; i++) v[i].session->forget();
            throw;
        }
        for (int i = 0; i < n; i++)
            if (v[i].session->parent.empty()) v[i].session->n++;
        for (int i = 0; i < n; i++)
            if (i + 1 == n || v[i + 1].session != v[i].session) v[i].session->trim(v[i].session->n);
    });
}

int zd_keep(zd_session* s, const int32_t* lane, int count) {
    return guard([&] {
        need(s && lane && count > 0, "invalid arguments");
        Busy b;
        b.take(s, false);
        for (int i = 0; i < count; i++)
            need(lane[i] >= 0 && lane[i] < int(s->parent.size()) &&
                     s->parent[size_t(lane[i])] == (i ? lane[i - 1] : -1),
                 "the session has no such branch");
        if (s->m->card) {
            std::lock_guard<std::mutex> g(s->m->pass);
            sure((*s->m->card)->keep(s->cache, s->n, lane, count));
        } else {
            Lease z(s->m);
            Decoder d(*s->m, *z);
            d.keep(*s, lane, count);
        }
        s->n += count;
        s->forget();
        s->trim(s->n);
    });
}

zd_session* zd_fork(const zd_session* s) {
    zd_session* c = nullptr;
    guard([&] {
        Busy b;
        b.take(const_cast<zd_session*>(s));
        std::unique_ptr<zd_session> o(new zd_session(s->m, s->limit));
        o->start = s->start;
        o->gone = s->gone;
        o->mark = s->mark;
        if (s->trace) o->trace = std::make_unique<zd::Flare::Past>(*s->trace);
        if (s->past) { // the records are shared
            o->past->follow(*s->past);
            o->n = s->n;
            c = o.release();
            return;
        }
        if (s->m->card) {
            std::lock_guard<std::mutex> g(s->m->pass);
            sure((*s->m->card)->copy(s->cache, o->cache, s->n));
            o->n = s->n;
            c = o.release();
            return;
        }
        if (s->file >= 0) {
            zd_model& m = *s->m;
            const int L = int(m.h.layers), full = s->stored / R, both = std::min(full, s->held);
            o->stamp = s->stamp;
            o->stamp.resize(std::max(o->stamp.size(), size_t(full)));
            {
                std::lock_guard<std::mutex> g(m.pass);
                const int fit = o->claim((s->stored + R - 1) / R);
                for (int p = 0; p < fit; p++)
                    for (int l = 0; l < L; l++) s->fetch(l, p, 0, m.width(l), o->among(o->ram, l, p));
                o->held = fit;
                for (int p = fit; p < both; p++) o->stamp[size_t(p)] = m.spill->fresh();
            }
            std::vector<uint8_t> part(std::max(size_t(1) << 20, m.most));
            const auto write = [&](int l, size_t at, size_t n) {
                transfer(o->file, true, part.data(), n, o->region(l) + int64_t(at), NO_FILE);
            };
            for (int l = 0; l < L; l++) {
                // Records that are in memory here, but the copy has no room for them.
                for (int p = o->held; p < both; p++) {
                    m.spill->cipher.apply(o->stamp[size_t(p)], uint64_t(l) << 32, s->among(s->ram, l, p), part.data(),
                                          m.width(l));
                    write(l, o->spot(l, p), m.width(l));
                }
                for (size_t at = s->spot(l, std::max(o->held, both)), all = s->spot(l, full), k; at < all; at += k) {
                    k = std::min(part.size(), all - at);
                    transfer(s->file, false, part.data(), k, s->region(l) + int64_t(at), NO_FILE);
                    write(l, at, k);
                }
                if (s->stored % R && full >= o->held) {
                    const uint8_t* r = full < s->held ? s->among(s->ram, l, full) : s->open_record(l, s->kv);
                    std::memcpy(o->open_record(l, o->kv), r, s->size(l, r));
                }
            }
            o->stored = s->stored;
            o->n = s->n;
            c = o.release();
            return;
        }
#if defined(__APPLE__)
        // Pages are shared until either side writes.
        mach_vm_address_t a = reinterpret_cast<mach_vm_address_t>(o->kv.p);
        vm_prot_t cur, max;
        need(mach_vm_remap(mach_task_self(), &a, o->kv.n, 0, VM_FLAGS_FIXED | VM_FLAGS_OVERWRITE, mach_task_self(),
                           reinterpret_cast<mach_vm_address_t>(s->kv.p), TRUE, &cur, &max,
                           VM_INHERIT_DEFAULT) == KERN_SUCCESS,
             "cannot share the cache");
#else
        const int panels = (s->n + R - 1) / R;
        o->widen(s->n);
        if (s->m->compact)
            for (int p = 0; p < panels; p++)
                std::memcpy(o->kv.p + size_t(p) * s->m->segment, s->kv.p + size_t(p) * s->m->segment,
                            !s->gone.empty() && s->gone[size_t(p)] ? s->m->lasting : s->m->segment);
        else
            for (int l = 0; l < int(s->m->h.layers); l++)
                std::memcpy(o->kv.p + o->region(l), s->kv.p + s->region(l), s->spot(l, panels));
#endif
        o->n = s->n;
        c = o.release();
    });
    return c;
}

int zd_export_kv(const zd_session* s, int l, int value, float* o) {
    return guard([&] {
        const zd_model& m = *s->m;
        need(l >= 0 && l < m.h.layers, "invalid layer");
        const int G = int(m.h.kv);
        if (m.card) {
            std::lock_guard<std::mutex> pass(s->m->pass);
            std::vector<int8_t> b(size_t(s->n) * size_t(m.hd));
            std::vector<float> scale(static_cast<size_t>(s->n));
            for (int g = 0; g < G; g++) {
                sure((*m.card)->read(s->cache, l, g, value, s->n, b.data(), scale.data()));
                for (size_t i = 0; i < b.size(); i++) *o++ = scale[i / size_t(m.hd)] * float(b[i]);
            }
            return;
        }
        std::vector<uint8_t> raw(m.most);
        const Layer& f = m.l[size_t(l)];
        need(!m.sight(l) || std::find(s->gone.begin(), s->gone.end(), true) == s->gone.end(), "this conversation has given back some of these records");
        for (int g = 0; g < G; g++)
            for (int p = 0; p * R < s->n; p++) {
                const int k = std::min(R, s->n - p * R);
                if (m.compact) { // in the units of the file
                    const Slot& c = f.slot[size_t(g)];
                    s->fetch(l, p, c.at, c.bytes(), raw.data());
                    int8_t b[R * WIDE];
                    const uint8_t* from = raw.data() + Slot::scales + (value ? c.keys : 0);
                    for (int i = 0; i < m.hd / HD; i++) {
                        const Stream& y = value ? c.v[i] : c.k[i];
                        cache_read(y, from, b + i * R * HD, {8 * 4 * R, 4 * R, 16});
                        from += y.bytes;
                    }
                    const Scale* const own = m.guest && !value ? &m.guest->scale[size_t(l * G + g)] : nullptr;
                    for (int t = 0; t < k; t++, o += m.hd) {
                        const float x = float(reinterpret_cast<const float16_t*>(raw.data())[value * R + t]);
                        for (int d = 0; d < m.hd; d++) {
                            const int8_t y = b[d / 4 * 128 + t / 4 * 16 + (value ? d % 4 * 4 + t % 4 : t % 4 * 4 + d % 4)];
                            o[d] = x * (own ? own->number(d, y, reinterpret_cast<const int8_t*>(from) + t * Scale::MORE) : float(y));
                        }
                    }
                    continue;
                }
                alignas(16) uint8_t part[Exact::PART];
                float sc[R], x[R * HD];
                s->fetch(l, p, 0, Exact::head(G), raw.data());
                const uint32_t* at = reinterpret_cast<const uint32_t*>(raw.data() + R * 4) + 2 * g + (value != 0);
                s->fetch(l, p, size_t(at[0]) * 16, size_t(at[1] - at[0]) * 16, part);
                for (int t = 0; t < R; t++) sc[t] = reinterpret_cast<const float*>(raw.data())[t] * (value ? f.v : f.k);
                if (value)
                    exact_values(part, sc, x);
                else
                    exact_keys(part, sc, m.at<float>(m.h.turn) + size_t(p) * 2048, x);
                for (int t = 0; t < k; t++, o += HD)
                    for (int d = 0; d < HD; d++) o[d] = value ? x[t * HD + d] : x[t / 16 * 1024 + d * 16 + t % 16];
            }
    });
}

int zd_names(const zd_model* m, uint32_t* token, float* scale) {
    return guard([&] {
        need(!m->feed, "needs a model without a memory limit");
        for (int i = 0; i < int(m->h.vocab); i++) {
            const Names& o = *m->table.side<Names>(i / R);
            token[i] = m->compact ? o.number(i % R, m->where.wide) : uint32_t(i);
            scale[i] = m->compact ? float(o.scale[i % R]) * m->table.unit : m->h.scale;
        }
    });
}

zd::Bridge* zd_model::bridge() {
    if (guest) return nullptr; // it knows only our own blocks
    if (!std::exchange(asked, true) && flags & ZD_NEURAL && (way = Bridge::make()) && store) store->debtor = [b = way.get()] { return b->leaves(); };
    return way.get();
}

int zd_unfold(zd_model* m, int l, int i, int16_t* o) {
    return guard([&] {
        need(m && !m->guest, "no model of our own");
        const int kind = int(m->h.kind), E = int(m->h.experts) + m->shared,
                  first = kind == 4 ? HybridLayerFile::COUNT : kind == 3 ? DeepLayerFile::COUNT : 4; // then the experts
        need(l >= -1 && l < m->h.layers && i >= 0 &&
                 (l < 0 ? i < (m->guide ? 6 : kind == 4 ? 4 : 2) && (i != 1 || m->first.t.panels) : i < first + 2 * E),
             "invalid matrix");
        const auto some = [&](const Tree& t, int from, int to) {
            const size_t n = size_t(t.k) * R;
            std::vector<int8_t> a(n), b(n);
            std::vector<uint16_t> list(size_t(t.k / 4));
            alignas(16) int32_t sum[R];
            for (int p = from; p < to; p++) {
                const int two = tree_unfold(t, p, a.data(), sum, list.data(), b.data());
                int16_t* const q = o + size_t(p) * n;
                for (size_t j = 0; j < n; j++) q[j] = a[j];
                for (size_t j = 0; j < size_t(two) * 128; j++) {
                    int16_t& v = q[size_t(list[j / 128]) * 128 + j % 128];
                    v = int16_t(v + 128 * b[j]);
                }
            }
        };
        std::lock_guard<std::mutex> g(m->pass);
        if (l >= 0 && i >= first) {
            const int e = l * E + (i - first) / 2;
            m->store->clear(0);
            m->store->plan(&e, nullptr, 1);
            const Tree t = Expert(m->store->take(e), int(m->h.dim), int(m->h.hidden), kind == 3, m->h.ways).t[i & 1];
            some(t, 0, t.panels);
            m->store->drop(e);
            m->store->rest();
            return;
        }
        const Matrix& x = l < 0        ? (!i ? m->table : i == 1 ? m->first : i < 4 ? m->tail.m[i & 1] : m->scout.m[i & 1])
                          : kind == 4 ? m->hybrid[size_t(l)].m[i]
                          : kind == 3 ? m->deep[size_t(l)].m[i]
                                      : m->l[size_t(l)].m[i];
        Tree t = x.t;
        if (m->feed && !x.part.empty()) {
            m->feed->start(x.part[0].piece);
            for (const Part& p : x.part) {
                t.base = m->feed->take(p.piece);
                some(t, p.first, p.last);
                m->feed->drop(p.piece);
            }
            m->feed->start(0);
            return;
        }
        Map raw;
        if (m->feed) { // this one stays in the file
            const Piece all{x.start(0), x.start(t.panels)};
            raw = Map(room(all));
            t.base = load(m->feed->fd(), all, raw.p);
        }
        some(t, 0, t.panels);
    });
}

int64_t zd_encode(const zd_model* m, const char* text, int64_t n, int special, int64_t* ids, int64_t cap) {
    int64_t c = -1;
    guard([&] {
        need(m && n >= 0 && (text || !n), "invalid text");
        need(m->text.ready(), "the weight file has no tokenizer");
        std::vector<int64_t> v;
        m->text.encode({text, size_t(n)}, special, v);
        c = int64_t(v.size());
        if (c <= cap) std::copy(v.begin(), v.end(), ids);
    });
    return c;
}

int64_t zd_decode(const zd_model* m, const int64_t* ids, int64_t n, char* text, int64_t cap) {
    int64_t c = -1;
    guard([&] {
        need(m && n >= 0, "invalid tokens");
        need(m->text.ready(), "the weight file has no tokenizer");
        std::string s;
        for (int64_t i = 0; i < n; i++) m->text.decode(ids[i], s);
        c = int64_t(s.size());
        if (c <= cap) std::copy(s.begin(), s.end(), text);
    });
    return c;
}

int64_t zd_chat(const zd_model* m, const char* const* roles, const char* const* texts, int n, int64_t* ids,
                int64_t cap) {
    return zd_chat_parts(m, roles, texts, nullptr, nullptr, n, ids, cap);
}

int64_t zd_chat_parts(const zd_model* m, const char* const* roles, const char* const* texts, const int64_t* const* pictures, const int* sizes,
                      int n, int64_t* ids, int64_t cap) {
    int64_t c = -1;
    guard([&] {
        need(m && n > 0, "no messages");
        need(m->text.ready(), "the weight file has no tokenizer");
        std::vector<Message> talk;
        for (int i = 0; i < n; i++) {
            if (roles[i]) talk.push_back({roles[i], ""});
            need(!talk.empty(), "the first part needs a role");
            Message& o = talk.back();
            if (texts[i]) o.text += texts[i];
            if (!pictures || !pictures[i]) continue;
            Message::Part p{o.text.size(), {pictures[i], pictures[i] + sizes[i]}};
            if (m->sign[0] >= 0) p.token.insert(p.token.begin(), m->sign[0]);
            if (m->sign[2] >= 0) p.token.push_back(m->sign[2]);
            o.shown.push_back(std::move(p));
        }
        const std::vector<int64_t> v = m->text.prompt(talk, false);
        c = int64_t(v.size());
        if (c <= cap) std::copy(v.begin(), v.end(), ids);
    });
    return c;
}

const char* zd_note(const zd_model* m) { return m->note.c_str(); }

int64_t zd_moved(const zd_model* m) { return (m->store ? m->store->moved.load() : 0) + (m->feed ? m->feed->moved() : 0); }

int64_t zd_helped(const zd_model* m) { return m->helped; }

int64_t zd_gripped(const zd_model* m) { return m->grip ? int64_t(m->grip->held()) : 0; }

int zd_stats(zd_model* m, int64_t* o) {
    std::fill_n(o, 12, 0);
    if (m->store) {
        o[8] = m->store->uses;
        o[9] = m->store->reads;
    }
    if (m->card) {
        std::lock_guard<std::mutex> g(m->pass);
        int64_t v[4];
        (*m->card)->stats(v);
        o[8] = v[2];
        o[10] = v[0];
        o[11] = v[3];
    }
    if (m->aide) {
        int64_t v[2];
        m->aide->stats(v);
        o[10] = v[0];
        o[11] = m->store->lifted();
    }
    std::lock_guard<std::mutex> g(m->lock);
    o[0] = m->h.bytes;
    for (auto& s : m->idle) {
        o[1] += int64_t(s->work.n);
        for (auto& a : s->arena) o[1] += int64_t(a.raw.n);
    }
    o[2] = m->sets;
    o[3] = m->selections;
    o[4] = m->exact;
    o[5] = m->feed ? int64_t(m->resident + m->feed->bytes() + (m->store ? m->store->bytes() : 0)) : 0;
    if (m->guest && !m->guest->loan.taken) o[5] -= int64_t(m->guest->loan.bytes);
    o[6] = m->spill ? int64_t(m->spill->bytes()) : 0;
    o[7] = m->feed ? m->least : 0;
    return 0;
}
}
