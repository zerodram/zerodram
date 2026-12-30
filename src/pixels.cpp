#include "pixels.hpp"
#include "cache.hpp"
#include "child.hpp"
#include "json.hpp"
#include <cerrno>
#include <cstdlib>
#include <fcntl.h>
#include <stdexcept>
#include <unistd.h>

namespace zd {
namespace {
constexpr int64_t MOST = 2'000'000; // pixels that a reader makes. The eye sees half of them, and does the rest itself
constexpr const char* NONE = "this is no picture that can be read";
} // namespace

Paper::Paper() {
    std::string path = Cache::passing() + "/zerodram-XXXXXX";
    n = mkstemp(path.data());
    if (n < 0) throw std::runtime_error("cannot make a temporary file");
    unlink(path.c_str());
    fcntl(n, F_SETFD, FD_CLOEXEC);
}

Paper::~Paper() { close(n); }

void Paper::add(std::string_view s) {
    while (!s.empty()) {
        const ssize_t k = write(n, s.data(), s.size());
        if (k < 0 && errno != EINTR) throw std::runtime_error("there is no room for a temporary file");
        s.remove_prefix(size_t(std::max<ssize_t>(k, 0)));
    }
}

// False: it has another format.
static bool ppm(std::string_view s, Pixels& o) {
    if (s.substr(0, 2) != "P6") return false;
    int64_t v[3] = {}; // width, height, the largest number
    size_t at = 2;
    for (int64_t& x : v) {
        for (bool note = false; at < s.size() && (note || s[at] == '#' || s[at] == ' ' || (s[at] >= '\t' && s[at] <= '\r')); at++)
            note = s[at] == '#' || (note && s[at] != '\n');
        const size_t from = at;
        while (at < s.size() && s[at] >= '0' && s[at] <= '9' && at - from < 6) x = 10 * x + s[at++] - '0';
        if (at == from) return false;
    }
    at++; // one space
    const int64_t bytes = 3 * v[0] * v[1];
    if (v[2] != 255) return false;
    if (v[0] < 1 || v[1] < 1 || v[0] > 1 << 16 || v[1] > 1 << 16 || at > s.size() || int64_t(s.size() - at) < bytes) throw std::invalid_argument(NONE);
    o.width = int(v[0]);
    o.height = int(v[1]);
    o.rgb.assign(s.begin() + int64_t(at), s.begin() + int64_t(at) + bytes);
    return true;
}

std::string made(const std::string& reader, const std::vector<std::string>& how, const Paper& file, size_t most, const std::function<bool()>& stop) {
    std::vector<std::string> words{reader};
    words.insert(words.end(), how.begin(), how.end());
    lseek(file.n, 0, SEEK_SET);
    Child child(words, file.n);
    std::string all, part(1 << 16, '\0');
    for (ssize_t k; (k = child.read(part.data(), part.size(), .2)) != 0;) {
        if (stop && stop()) throw std::runtime_error("stopped");
        if (k > 0) all.append(part, 0, size_t(k));
        if (all.size() > most) break;
    }
    if (all.empty() || all[0] != '{') return all;
    std::string why = NONE;
    try {
        const Json j = Json::parse(all);
        if (const Json* e = j.get("error"); e && e->type == Json::TEXT) why = e->text;
    } catch (const std::exception&) {}
    throw std::invalid_argument(why);
}

Pixels pixels(std::string_view file, const std::string& reader, const std::function<bool()>& stop) {
    Pixels o;
    if (ppm(file, o)) return o;
    if (file.empty()) throw std::invalid_argument(NONE);
    if (reader.empty()) throw std::invalid_argument("without the program zerodram-reader a picture must have the format PPM");
    Paper paper;
    paper.add(file);
    if (ppm(made(reader, {"--pixels", std::to_string(MOST)}, paper, size_t(4 * MOST), stop), o)) return o;
    throw std::invalid_argument(NONE);
}

std::string reader_program() {
#if defined(_WIN32)
    std::string path = own_folder() + "/zerodram-reader.exe";
    if (access(path.c_str(), X_OK)) path = own_folder() + "/terminal/zerodram-reader.exe"; // ZeroDRAM.exe is one folder above
#else
    const std::string path = own_folder() + "/zerodram-reader";
#endif
    return access(path.c_str(), X_OK) ? "" : path;
}
} // namespace zd
