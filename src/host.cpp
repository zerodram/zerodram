// See host.hpp.
#include "host.hpp"
#include "cache.hpp"
#include "cipher.hpp"
#include "experts.hpp"
#include "flare.hpp"
#include "guest.hpp"
#include "json.hpp"
#include "source.hpp"
#include "thin.hpp"
#include <algorithm>
#include <cstdio>
#include <dirent.h>
#include <fcntl.h>
#include <fstream>
#include <mutex>
#include <sys/file.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <unistd.h>

namespace zd {
namespace {
constexpr int64_t OWN = 3000000; // code, stacks, heap

// 0: there is none, or it cannot be used yet.
int64_t file_size(const std::string& path) {
    struct stat s;
    if (Guest::named(path)) return Guest::size(path);
    if (!stat(path.c_str(), &s)) return S_ISREG(s.st_mode) ? int64_t(s.st_size) : 0;
    Source::Now now; // it is still on its way
    return Source::look(path, now) && now.ready() ? now.bytes : 0;
}

// The name of a file that belongs to the one of a model.
std::string with(const std::string& model, const char* ending) {
    const size_t n = model.size();
    return (n > 6 && !model.compare(n - 6, 6, ".zdram") ? model.substr(0, n - 6) : model) + ending;
}

int64_t whole_file(const std::string& path) {
    struct stat s;
    return !stat(path.c_str(), &s) && S_ISREG(s.st_mode) ? int64_t(s.st_size) : 0;
}

// Do all weights go to a GPU? Only those of large models do, the newer ones leave it a part of their experts.
bool travels(const std::string& path) {
    Header h{};
    std::ifstream f(path, std::ios::binary);
    return f.read(reinterpret_cast<char*>(&h), sizeof h) && h.kind == 2;
}

#ifdef __APPLE__
// The pages of a file leave the memory, unless a program has it open. What was written just now goes to the disk first.
void forget(const std::string& path) {
    struct stat s;
    if (stat(path.c_str(), &s) || !S_ISREG(s.st_mode) || !s.st_size || s.st_flags & SF_DATALESS) return; // the last ones lie in the cloud
    const int f = open(path.c_str(), O_RDONLY | O_CLOEXEC);
    if (f >= 0 && !flock(f, LOCK_EX | LOCK_NB))
        if (void* const p = mmap(nullptr, size_t(s.st_size), PROT_READ, MAP_SHARED, f, 0); p != MAP_FAILED) {
            msync(p, size_t(s.st_size), MS_SYNC | MS_INVALIDATE);
            munmap(p, size_t(s.st_size));
        }
    if (f >= 0) close(f);
}

std::mutex watch;
std::string visitor; // the GGUF file that was open last
#endif

// Does every token need all of its weights?
bool dense(const std::string& path) {
    if (Guest::named(path)) return Guest::dense(path);
    Header h{};
    std::ifstream f(path, std::ios::binary);
    return f.read(reinterpret_cast<char*>(&h), sizeof h) && (h.kind < 2 || (h.kind == 2 && !h.experts));
}
} // namespace

std::string base_of(const std::string& model) { return Thin::known(model.c_str()) ? Thin::base(model.c_str()) : model; }

const char* const POWER_NAME[3] = {"full", "auto", "cool"};

int power_named(const std::string& name) {
    const int i = int(std::find(POWER_NAME, POWER_NAME + 3, name) - POWER_NAME);
    need(i < 3, "power must be full, auto or cool");
    return i;
}

const char* const KIND_NAME[5] = {"exact", "compact", "large", "deep", "hybrid"};

#ifdef __APPLE__
void leave(const std::string& folder, const std::vector<std::string>& except) {
    {
        std::lock_guard<std::mutex> g(watch);
        if (!visitor.empty() && std::find(except.begin(), except.end(), visitor) == except.end())
            for (const std::string& f : Guest::files(std::exchange(visitor, ""))) forget(f);
    }
    DIR* const d = opendir(folder.empty() ? "." : folder.c_str());
    if (!d) return;
    while (const dirent* e = readdir(d)) { // this reads nothing of the files
        const std::string file = (folder.empty() ? "" : folder == "/" ? folder : folder + "/") + e->d_name;
        const size_t dot = file.rfind('.');
        const std::string_view ending = dot == std::string::npos ? "" : std::string_view(file).substr(dot);
        if (ending != ".zdram" && ending != ".scout" && ending != ".sieve" && ending != ".eyes") continue;
        if (std::find(except.begin(), except.end(), file.substr(0, dot) + ".zdram") == except.end()) forget(file);
    }
    closedir(d);
}
#else
void leave(const std::string&, const std::vector<std::string>&) {} // there the engine has copies of its own
#endif

Host::Host(const Settings& s, int talks) : settings(s) {
    Settings& a = settings;
    zd_power(a.power);
    const std::string base = base_of(a.model); // with nearly all weights, and the small files that belong to them
    const size_t end = base.rfind('/');
    leave(end == std::string::npos ? "" : end ? base.substr(0, end) : "/", {base, a.model, a.draft}); // the last model
    // These stay in memory: a scout, which can also be a network without layers of its own in the model, and a sieve.
    const auto other = [&](bool wanted, const char* ending) { return wanted && a.gpu < 0 ? with(base, ending) : ""; };
    const std::string scout = other(a.scout && a.draft.empty(), ".scout"), sieve = other(a.sieve, ".sieve");
    int64_t own = scout.empty() ? 0 : whole_file(scout);
    int64_t rough = sieve.empty() ? 0 : whole_file(sieve);
    // Without experts, a limit below the size of the file means that every token waits for the disk. So these models have to be larger to get one.
    const int64_t half = installed() / 2, most = dense(base) ? installed() / 10 * 7 : half;
    if (!a.memory && half && file_size(base) + own + rough > most && (a.gpu < 0 || !travels(base)) && !(Guest::named(base) && Guest::dense(base))) {
        a.memory = half;
        a.ram |= !Cipher::usable();
        chosen = true;
        // It takes more as long as nobody else needs that. On a Mac another quarter if nearly all of its experts are in memory then, and else an
        // eighth: with that a pass of Qwen4-35B-A3B reads half as many. Elsewhere all that is free, see Store::settle().
#ifdef __APPLE__
        if (a.gpu < 0) easy = file_size(base) <= installed() / 10 * 7 ? installed() / 4 : installed() / 8;
#else
        if (a.gpu < 0 && neighbours().known) easy = installed() / 8 * 3;
#endif
    }
    const int flags = (a.memory && !a.ram && a.gpu < 0 ? ZD_DISK : 0) | (a.local ? ZD_LOCAL : 0) | (a.learn ? ZD_LEARN : 0) |
                      (a.neural ? ZD_NEURAL : 0);
    int64_t large = a.memory ? std::max<int64_t>(1, a.memory - OWN) : 0, small = 0;
    // What is left goes to the draft model first, which reads its weights for every token of a guess.
    if (large && !a.draft.empty()) {
        const int64_t x = least_memory(a.model.c_str(), a.threads, flags, talks);
        need(x >= 0, zd_error());
        const int64_t y = least_memory(a.draft.c_str(), a.threads, flags, talks);
        need(y >= 0, zd_error());
        small = y + std::max<int64_t>(0, std::min<int64_t>(large - x - y, file_size(a.draft)));
        large = std::max<int64_t>(1, large - small);
    }
    // Every guess is another row, with experts of its own. If many of them come from the disk that takes longer than the guesses save. The
    // scouts that belong to a model help even then.
    const bool far = own && Flare::known(scout.c_str());
    if (far && large && large - own - rough < file_size(base) / 10 * 8) own = 0;
    if (large) large = std::max<int64_t>(1, large + easy - own - rough);
    const auto load = [&](const std::string& path, int64_t limit, int gpu) {
        Handle h(open_model(path.c_str(), a.threads, flags, limit, talks, gpu, a.gpu_memory), zd_close);
        need(h != nullptr, zd_error());
        return h;
    };
    const double start = now();
    model = load(a.model, large, a.gpu);
    if (easy && zd_ease(model.get(), easy)) { // its file has not arrived yet, or is packed
        model.reset();
        model = load(a.model, large -= std::exchange(easy, 0), a.gpu);
    }
    opening = now() - start;
    if (a.skip > 0) need(!zd_skip(model.get(), float(a.skip)), zd_error());
    if (a.prefer > 0) need(!zd_prefer(model.get(), float(a.prefer)), zd_error());
    if (a.rough > 0) need(!zd_rough(model.get(), float(a.rough)), zd_error());
    if (!a.draft.empty()) draft = load(a.draft, small, -1); // a small model computes on the CPU
    const auto useless = [](const std::string& path) { std::fprintf(stderr, "zerodram: %s is of no use: %s\n", path.c_str(), zd_error()); };
    if (own && far) {
        if (zd_flare(model.get(), scout.c_str())) useless(scout), own = 0;
    } else if (own) {
        draft.reset(zd_scout(scout.c_str(), model.get(), 0, 0));
        if (!draft) useless(scout), own = 0;
    }
    if (rough && zd_sieve(model.get(), sieve.c_str())) useless(sieve), rough = 0;
    // A model without such a file makes its own, if a look at all of its words takes milliseconds.
    if (a.sieve && !model->sieve && a.gpu < 0 && model->compact && model->h.vocab * model->h.dim > 100 << 20)
        if (const std::string mine = Cache::about(Cache::name(model->h.digest) + ".sieve"); !mine.empty()) {
            if (zd_study(model.get(), mine.c_str())) useless(mine);
            if (model->sieve) Cache::used(mine);
        }
    if (const std::string eyes = with(base, ".eyes"); a.eyes && model->h.kind == 4 && whole_file(eyes) && zd_eye(model.get(), eyes.c_str())) useless(eyes);
    least = OWN + model->least + rough + own + (draft && !draft->guide ? draft->least : 0);
    if (a.memory && model->feed) a.memory = std::max(a.memory, least);
    name = a.model.substr(a.model.rfind('/') + 1);
    if (const size_t e = name.rfind(".zdram"); e != std::string::npos && e) name.resize(e);
    if (model->guest) name = Guest::stem(name);
#ifdef __APPLE__
    std::lock_guard<std::mutex> g(watch);
    if (model->guest) visitor = a.model;
#endif
}

void Host::work() {
    need(model->text.ready(), "the weight file has no tokenizer");
    scheduler = std::make_unique<Scheduler>(model.get(), settings.limits, draft.get());
}

void Host::close() {
    scheduler.reset();
    draft.reset();
    model.reset();
}

double weights(const zd_model& m) {
    const Header& h = m.h;
    if (m.shape) {
        // Not the numbers of a table of n-grams.
        double n = double(h.dim) * (double(h.vocab) * 2 + 3 * double(h.hidden) * double(h.layers * (h.experts + 1)));
        const auto add = [&](const Matrix& w) { n += double(w.t.k) * double(w.t.panels) * R; };
        for (const DeepLayer& l : m.deep) {
            for (const Matrix& w : l.m) add(w);
            n += double(h.dim) * 2 * 4 * 24;
        }
        for (const HybridLayer& l : m.hybrid)
            for (const Matrix& w : l.m) add(w);
        for (const Matrix& w : m.tail.m) add(w);
        return n;
    }
    const double heads = double((h.heads + h.kv) * (h.kind == 2 ? h.head : int64_t(HD))), E = double(h.experts);
    return double(h.dim) * double(h.vocab) * (h.first.tree ? 2 : 1) +
           double(h.layers) * double(h.dim) * (2 * heads + 3 * double(h.hidden) * (E > 0 ? E : 1) + E);
}

Lexicon lexicon(const zd_model& m) {
    const HybridFile& f = m.hy;
    if (m.hybrid.empty() || !f.grams) return {};
    const int64_t *last = m.at<int64_t>(f.prime) + 2 * (f.grams - 1), rows = last[0] + last[1], sheet = 4096,
                  each = (sheet - 4) / (f.size / f.count * f.step / 8);
    return {double(rows) * f.size, double((rows + each - 1) / each * sheet)};
}

int64_t footprint(const zd_model* m) { return footprint() + (m->store ? int64_t(m->store->outside()) : 0) + m->beside; }

int64_t footprint_peak(const zd_model* m) {
#ifdef __linux__
    if (!m->feed) return -1; // it counts what is in memory of the weight file, too
#endif
    return std::max(footprint_peak(), m->store ? m->store->mostly() : 0) + m->beside;
}

static std::string number(const char* key, int64_t x) { return std::string("\"") + key + "\":" + std::to_string(x); }

std::string memory_and_work(Host& h) {
    int64_t v[12], d[12] = {};
    zd_model* m = h.model.get();
    zd_stats(m, v);
    if (h.draft) zd_stats(h.draft.get(), d);
    const auto t = h.scheduler->totals();
    const auto n = number;
    return "\"memory\":{" + n("process", footprint(m)) + "," + n("process_peak", footprint_peak(m)) + "," +
           n("besides", m->store ? int64_t(m->store->beyond()) : 0) + "," +
           n("returned", m->store ? int64_t(m->store->returned()) : 0) + "," +
           n("weights_file", v[0] + d[0]) + "," + n("weights_held", v[5] + d[5]) + "," + n("conversations", t.cache) +
           "," + n("conversations_on_disk", t.filed) + "," + n("scratch_reserved", v[1] + d[1]) + "," + n("gpu", v[10]) +
           "},\"sessions\":{" + n("open", t.sessions) + "," + n("active", t.active) + "," + n("waiting", t.waiting) +
           "},\"work\":{" + n("answers", t.answers) + "," + n("tokens", t.written) + "," + n("passes", t.passes) + "," +
           n("guessed", t.guessed) + "," + n("right", t.right) + "," + n("drafted", t.drafted) + "," +
           n("drafted_right", t.drafted_right) + "," + n("reused", t.reused) + "," + n("experts", v[8]) + "," +
           n("experts_read", v[9]) + "," + n("bytes_read", zd_moved(m) + (h.draft ? zd_moved(h.draft.get()) : 0)) + "," +
           n("millijoules", int64_t(Power::joules() * 1e3)) + "}";
}

std::string describe(const zd_model& m, const std::string& file) {
    const Header& h = m.h;
    const auto n = number;
    char share[32];
    std::snprintf(share, sizeof share, "%.4g", double(h.share));
    return "{\"file\":" + quote(file) + ",\"kind\":\"" + KIND_NAME[h.kind] + "\",\"storage\":\"" +
           (h.storage ? "coded" : "plain") + "\"," + n("bytes", h.bytes) + "," + n("weights", int64_t(weights(m))) + "," +
           n("layers", h.layers) + "," + n("dim", h.dim) + "," + n("experts", h.experts + m.shared) + "," + n("top", h.top + m.shared) +
           ",\"share\":" + share + "," + n("vocab", h.vocab) + "," + n("positions", h.positions) +
           ",\"tokenizer\":" + (m.text.ready() ? "true" : "false") + "," + n("guesses", m.guesses.entries) +
           ",\"thoughts\":\"" + (m.text.choice() ? "choice" : m.text.thinks() ? "own" : "none") +
           "\",\"note\":" + (m.note.empty() ? "null" : m.note) + "}";
}

std::vector<Found> weight_files(const std::string& folder) {
    std::vector<Found> v;
    if (DIR* d = opendir(folder.empty() ? "." : folder.c_str())) {
        while (const dirent* e = readdir(d)) {
            std::string f = e->d_name;
            if (f.size() > 5 && !f.compare(f.size() - 5, 5, ".part")) f.resize(f.size() - 5);
            const std::string path = (folder.empty() ? "" : folder + "/") + f;
            const bool guest = Guest::named(f);
            // One entry for all files of a model. A projector belongs to a model that sees, and is none.
            if (f[0] == '.' || (guest ? Guest::files(f)[0] != f || f.find("mmproj") != f.npos : f.size() < 7 || f.compare(f.size() - 6, 6, ".zdram"))) continue;
            try {
                if (!guest) base_of(path); // it is there
            } catch (const std::exception&) { continue; }
            struct stat s;
            if (const int64_t n = file_size(path)) v.push_back({f, n, !lstat(path.c_str(), &s) && S_ISLNK(s.st_mode)});
        }
        closedir(d);
    }
    std::sort(v.begin(), v.end(), [](const Found& a, const Found& b) { return a.file < b.file; });
    return v;
}
} // namespace zd
