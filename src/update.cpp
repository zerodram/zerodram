// See update.hpp.
#include "update.hpp"
#include "child.hpp"
#include "pull.hpp"
#include "sha.hpp"
#include "zerodram.h"
#include <algorithm>
#include <cerrno>
#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <ctime>
#include <dirent.h>
#include <fcntl.h>
#include <stdexcept>
#include <sys/stat.h>
#include <unistd.h>
#include <vector>
#if defined(__APPLE__)
#include <libproc.h>
#endif

namespace zd {
namespace {
constexpr char USUAL[] = "https://github.com/zerodram/zerodram/releases/latest/download", SUMS[] = "SHA256SUMS";
#if defined(__APPLE__)
constexpr char PACKAGE[] = "ZeroDRAM-mac.zip", TOP[] = "ZeroDRAM.app", PROGRAM[] = "/Contents/Helpers/zerodram";
#elif defined(_WIN32)
constexpr char PACKAGE[] = "ZeroDRAM-windows.zip", TOP[] = "ZeroDRAM", PROGRAM[] = "/terminal/zerodram.exe";
#elif defined(__aarch64__)
constexpr char PACKAGE[] = "ZeroDRAM-linux-aarch64.tar.gz", TOP[] = "ZeroDRAM", PROGRAM[] = "/zerodram";
#else
constexpr char PACKAGE[] = "ZeroDRAM-linux-x86_64.tar.gz", TOP[] = "ZeroDRAM", PROGRAM[] = "/zerodram";
#endif
#if defined(_WIN32)
constexpr char NOWHERE[] = "NUL";
#else
constexpr char NOWHERE[] = "/dev/null";
#endif
using Go = std::function<bool()>;

bool there(const std::string& path) {
    struct stat s;
    return !lstat(path.c_str(), &s);
}

std::string above(const std::string& path) { return path.substr(0, path.rfind('/')); }

// 4.0.2 as numbers. Empty: that is no version.
std::vector<long> numbers(const std::string& s) {
    std::vector<long> o;
    for (const char* p = s.c_str(); *p >= '0' && *p <= '9' && o.size() < 4; p++) {
        char* end;
        o.push_back(std::strtol(p, &end, 10));
        if (!*end) return o;
        if (*(p = end) != '.') break;
    }
    return {};
}

bool earlier(const std::string& a, const std::string& b) {
    auto x = numbers(a), y = numbers(b);
    x.resize(4);
    y.resize(4);
    return x < y;
}

// Everything in a folder, and never what a link leads to.
void clear(const std::string& path) {
    struct stat s;
    if (lstat(path.c_str(), &s)) return;
    if (!S_ISDIR(s.st_mode)) {
        unlink(path.c_str());
        return;
    }
    std::vector<std::string> all;
    if (DIR* const d = opendir(path.c_str())) {
        while (const dirent* e = readdir(d))
            if (std::strcmp(e->d_name, ".") && std::strcmp(e->d_name, "..")) all.push_back(e->d_name);
        closedir(d);
    }
    for (auto& name : all) clear(path + "/" + name);
    rmdir(path.c_str());
}

// What a program writes. Throws if it does not end well, or not in time.
std::string answer(const std::vector<std::string>& words, double seconds, const Go& go) {
    using Clock = std::chrono::steady_clock;
    const auto start = Clock::now();
    Child c(words);
    std::string o;
    char s[4096];
    for (ssize_t k; (k = c.read(s, sizeof s, .1)) != 0;) {
        if (!go()) throw std::runtime_error("stopped");
        if (k > 0) o.append(s, size_t(k));
        if (o.size() > 1 << 20 || std::chrono::duration<double>(Clock::now() - start).count() > seconds)
            throw std::runtime_error("the program " + words[0] + " does not end");
    }
    if (!c.wait(5)) return o;
    std::string why = c.words.substr(0, c.words.find('\n'));
    if (!why.compare(0, 6, "curl: ")) why.erase(0, 6);
    throw std::runtime_error(why.empty() ? "the program " + words[0] + " has failed" : why);
}

bool safe(const std::string& url) { return !url.compare(0, 6, "https:"); }

std::string curl(const std::string& url, const std::vector<std::string>& more, const Go& go) {
    std::vector<std::string> v{"curl", "-q", "--silent", "--show-error", "--connect-timeout", "15", "--max-time", "40",
                               "--proto", safe(url) ? "=https" : "=http", "--user-agent", "zerodram/" ZD_VERSION, "--url", url};
    v.insert(v.end(), more.begin(), more.end());
    return answer(v, 50, go);
}

std::string follow(const std::string& url, std::vector<std::string> more, const Go& go) {
    more.insert(more.end(), {"--fail", "--location", "--max-redirs", "8"});
    return curl(url, more, go);
}

// The files in a folder, with their folders in it.
void files(const std::string& folder, const std::string& in, std::vector<std::string>& to) {
    DIR* const d = opendir((folder + in).c_str());
    if (!d) return;
    std::vector<std::string> all;
    while (const dirent* e = readdir(d))
        if (std::strcmp(e->d_name, ".") && std::strcmp(e->d_name, "..")) all.push_back(in + "/" + e->d_name);
    closedir(d);
    for (auto& f : all) {
        struct stat s;
        if (lstat((folder + f).c_str(), &s)) continue;
        S_ISDIR(s.st_mode) ? files(folder, f, to) : to.push_back(f);
    }
}

std::runtime_error cannot(const std::string& path) {
    const int e = errno;
    return std::runtime_error(path + " cannot be exchanged: " + std::strerror(e)
#if defined(__APPLE__)
                              + (e == EPERM ? ". Allow it in the system settings: Privacy & Security, App Management" : "")
#endif
    );
}

// A virus scanner may be reading a new file at this moment, and Windows moves it only afterwards.
bool move(const std::string& a, const std::string& b) {
#if defined(_WIN32)
    for (int i = 0; i < 50; i++) {
        if (!rename(a.c_str(), b.c_str())) return true;
        if (errno == ENOENT) return false;
        std::this_thread::sleep_for(std::chrono::milliseconds(100));
    }
#endif
    return !rename(a.c_str(), b.c_str());
}

#if defined(__APPLE__)
// The name that an app has for the system, from its signature.
std::string identity(const std::string& app, const Go& go) {
    Child c({"/usr/bin/codesign", "--display", "--verbose", app});
    char s[256];
    while (c.read(s, sizeof s, .1) != 0)
        if (!go()) throw std::runtime_error("stopped");
    c.wait(20);
    const size_t at = c.words.find("Identifier=");
    if (at == c.words.npos) throw std::runtime_error("the app has no signature");
    return c.words.substr(at, c.words.find('\n', at) - at);
}

bool runs(const std::string& folder) { // is a program from there open?
    std::vector<pid_t> all(size_t(std::max(0, proc_listallpids(nullptr, 0))) + 64);
    all.resize(size_t(std::max(0, proc_listallpids(all.data(), int(all.size() * sizeof(pid_t))))));
    char path[PROC_PIDPATHINFO_MAXSIZE];
    return std::any_of(all.begin(), all.end(), [&](pid_t p) { return proc_pidpath(p, path, sizeof path) > 0 && !std::strncmp(path, folder.c_str(), folder.size()); });
}
#endif
} // namespace

Update::Update(bool t) : from([] {
    const char* const own = std::getenv("ZERODRAM_FROM");
    return std::string(own ? own : USUAL);
}()), tied(t) {
    const std::string own = own_folder();
    const auto have = [&](const std::string& in, std::initializer_list<const char*> all) {
        return std::all_of(all.begin(), all.end(), [&](const char* f) { return there(in + "/" + f); });
    };
#if defined(__APPLE__)
    constexpr std::string_view IN = "/Contents/Helpers";
    if (own.ends_with(".app/Contents/Helpers") && have(own, {"zerodram", "../Info.plist", "../MacOS/ZeroDRAM"})) {
        target = own.substr(0, own.size() - IN.size());
        work = above(target) + "/.zerodram-update";
    }
#else
    // Somebody may keep other files in the folder of a package, so only those of the package are exchanged.
#if defined(_WIN32)
    for (const std::string& in : {own, above(own)}) // ZeroDRAM.exe, or the one for the terminal, a folder below. To Windows both names are the same
        if (target.empty() && have(in, {"ZeroDRAM.exe", "terminal/zerodram.exe", "LICENSE", "NOTICE"}) && !there(in + "/build.sh")) target = in;
#else
    if (have(own, {"zerodram", "zerodram-reader", "LICENSE", "NOTICE", "README.it.md"}) && !there(own + "/build.sh")) target = own;
#endif
    if (!target.empty()) work = target + "/.zerodram-update";
#endif
    if (!target.empty()) program = target + PROGRAM;
}

Update::~Update() {
    going = false;
    if (worker.joinable()) worker.join();
    if (is.state == READY) clear(work); // nobody wanted it
}

std::string Update::hindered() const {
    if (target.empty()) return "built";
#if defined(__APPLE__)
    if (target.find("/AppTranslocation/") != target.npos) return "moved";
    if (!tied && runs(target + "/Contents/MacOS/")) return "open";
#endif
    if (there(work)) return "";
    if (mkdir(work.c_str(), 0700)) return "locked";
    rmdir(work.c_str());
    return "";
}

void Update::look(const Go& go) {
    if (from.empty()) throw std::runtime_error("ZERODRAM_FROM is empty: nobody is asked for newer versions");
    std::string at = from + "/" + SUMS;
    for (int i = 0; i < 5; i++) { // the first address may only lead to another one, if the project has moved
        const std::string to = curl(at, {"--output", NOWHERE, "--write-out", "%{redirect_url}"}, go);
        if (to.empty() || (safe(from) && !safe(to))) break;
        const size_t v = to.rfind("/v"), end = v == to.npos ? v : to.find('/', v + 2);
        const std::string version = end == to.npos ? "" : to.substr(v + 2, end - v - 2);
        if (!numbers(version).empty() && to.substr(end + 1) == SUMS) {
            const char* const volatile own = ZD_VERSION; // as it is in the file, where the tests change it
            const bool newer = earlier(own, version);
            const std::string obstacle = newer ? hindered() : "";
            std::lock_guard<std::mutex> g(lock);
            if (is.state == LOADING || is.state == PLACED) return; // that goes on
            if (is.newest != version) is.state = NOTHING, is.error.clear();
            is.newest = version;
            is.newer = newer;
            is.obstacle = obstacle;
            base = to.substr(0, end + 1);
            const size_t d = base.rfind("/download/v");
            is.page = d == base.npos ? "" : base.substr(0, d) + "/tag/v" + version;
            return;
        }
        at = to;
    }
    throw std::runtime_error("there is no answer about the newest version");
}

void Update::load() {
    std::lock_guard<std::mutex> g(lock);
    if (is.state != NOTHING) return;
    if (!is.newer) throw std::runtime_error("there is no newer version");
    if (!is.obstacle.empty()) throw std::runtime_error("this program cannot be exchanged from here");
    going = false;
    if (worker.joinable()) worker.join(); // it has ended, or see tidy()
    is.state = LOADING;
    is.error.clear();
    going = true;
    done = bytes = 0;
    worker = std::thread([this, at = base, version = is.newest] {
        std::string why;
        bool good = false;
        try {
            fetch(at, version);
            good = true;
        } catch (const std::exception& e) { why = e.what(); }
        if (!good) clear(work);
        std::lock_guard<std::mutex> h(lock);
        is.state = good ? READY : NOTHING;
        if (going) is.error = why;
    });
}

void Update::stop() { going = false; }

void Update::fetch(const std::string& at, const std::string& version) {
    const Go go = [this] { return bool(going); };
    // The checksum, and the size.
    const std::string sums = "\n" + follow(at + SUMS, {}, go), url = at + PACKAGE;
    const size_t line = sums.find(std::string("  ") + PACKAGE + "\n");
    const std::string want = line == sums.npos || line < 65 || sums[line - 65] != '\n' ? "" : sums.substr(line - 64, 64);
    if (want.find_first_not_of("0123456789abcdef") != want.npos || want.empty()) throw std::runtime_error("this version has no file for this computer");
    std::string head = follow(url, {"--include", "--suppress-connect-headers", "--range", "0-0"}, go);
    for (char& c : head) c = char(std::tolower(static_cast<unsigned char>(c)));
    long long size = 0;
    if (const size_t r = head.rfind("\r\ncontent-range:"); r != head.npos) std::sscanf(head.c_str() + r + 16, " bytes 0-0/%lld", &size);
    if (size <= 0 || size > 1LL << 31) throw std::runtime_error("the server does not tell the size of the file");
    bytes = size;

    clear(work);
    if (mkdir(work.c_str(), 0700)) throw std::runtime_error("cannot write to " + above(work));
    const std::string file = work + "/" + PACKAGE, room = work + "/new", fresh = room + "/" + TOP;
    {
        struct Out {
            int n;

            ~Out() { close(n); }
        } out{open(file.c_str(), O_CREAT | O_EXCL | O_WRONLY | O_CLOEXEC, 0600)};
        if (out.n < 0) throw std::runtime_error("cannot write to " + work);
        Sha sha;
        int64_t n = 0;
        std::string why;
        const Pull pull{url, size};
        const auto take = [&](const char* p, int64_t k) {
            sha.add(reinterpret_cast<const uint8_t*>(p), size_t(k));
            for (ssize_t w; k > 0; p += w, k -= w)
                if ((w = write(out.n, p, size_t(k))) <= 0) throw std::runtime_error("the disk is full");
            done = n;
        };
        if (!pull(n, size, go, take, [] { return 4; }, why)) throw std::runtime_error(why.empty() ? "stopped" : why);
        done = size;
        uint8_t raw[32];
        char hex[65];
        sha.end(raw);
        for (int i = 0; i < 32; i++) std::snprintf(hex + 2 * i, 3, "%02x", raw[i]);
        if (want != hex) throw std::runtime_error("the file has not arrived as it is on the server, so it was thrown away");
    }

    // Unpacked, and tried.
    if (mkdir(room.c_str(), 0700)) throw std::runtime_error("cannot write to " + work);
#if defined(__APPLE__)
    answer({"/usr/bin/ditto", "-x", "-k", file, room}, 120, go);
    answer({"/usr/bin/codesign", "--verify", "--deep", "--strict", fresh}, 120, go);
    if (identity(fresh, go) != identity(target, go)) throw std::runtime_error("the new file is another app");
#else
    answer({"tar", "-xf", file, "-C", room}, 120, go);
#endif
    unlink(file.c_str());
    std::string says = answer({fresh + PROGRAM, "version"}, 120, go);
    while (!says.empty() && (says.back() == '\n' || says.back() == '\r')) says.pop_back();
    if (says != "zerodram " + version) throw std::runtime_error("the new version does not run on this computer");
    std::vector<std::string> all;
    files(fresh, "", all);
    for (auto& f : all) // so that a power cut later finds whole files
        if (const int n = open((fresh + f).c_str(), O_RDONLY | O_CLOEXEC); n >= 0) {
            fsync(n);
            close(n);
        }
}

void Update::place() {
    std::lock_guard<std::mutex> g(lock);
    if (is.state == PLACED) return;
    if (is.state != READY) throw std::runtime_error("there is no new version to exchange");
    const std::string fresh = work + "/new/" + TOP, old = work + "/old";
#if defined(__APPLE__)
    if (!move(target, old)) throw cannot(target);
    if (!move(fresh, target)) {
        const auto why = cannot(target);
        move(old, target);
        throw why;
    }
#else
    std::vector<std::string> all;
    std::vector<std::pair<std::string, std::string>> moved; // to where they are now, and back
    files(fresh, "", all);
    const auto folders = [](const std::string& in, const std::string& of) { // those on the way to a file
        for (size_t i = of.find('/', 1); i != of.npos; i = of.find('/', i + 1)) mkdir((in + of.substr(0, i)).c_str(), 0755);
    };
    mkdir(old.c_str(), 0700);
    for (auto& f : all) {
        folders(target, f);
        folders(old, f);
        const std::string here = target + f;
        for (const auto& [a, b] : {std::pair(here, old + f), std::pair(fresh + f, here)}) {
            if (a == here && !there(here)) continue;
            if (move(a, b)) {
                moved.emplace_back(b, a);
                continue;
            }
            const auto why = cannot(here);
            for (size_t i = moved.size(); i--;) move(moved[i].first, moved[i].second);
            throw why;
        }
    }
#endif
    is.state = PLACED;
}

Update::Now Update::now() const {
    std::lock_guard<std::mutex> g(lock);
    Now o = is;
    o.done = done;
    o.bytes = bytes;
    return o;
}

void Update::tidy() {
    struct stat s;
    if (work.empty() || lstat(work.c_str(), &s)) return;
    if (!there(work + "/old") && std::time(nullptr) - int64_t(s.st_mtime) < 3600) return; // another program of ours is at it
    clear(work);
#if defined(_WIN32)
    if (!there(work) || worker.joinable()) return;
    going = true;
    worker = std::thread([this] { // the old program is still ending, and its file stays until then
        for (int i = 0; i < 100 && going && there(work); i++) {
            std::this_thread::sleep_for(std::chrono::milliseconds(100));
            clear(work);
        }
    });
#endif
}
} // namespace zd
