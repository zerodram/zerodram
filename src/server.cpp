// HTTP server with the chat page, the part of the OpenAI interface that a chat needs, and the settings of the engine:
//   GET  /engine          the open model, its settings, memory and work so far
//   POST /engine          other settings: model (a file of the folder), memory (bytes, 0: as the program likes), skip,
//                         local, threads, context, power (full, auto or cool, see zd_power). Those that are missing stay.
//                         Only for servers that other computers cannot reach
//   GET  /engine/models   the weight files of the folder
//   GET  /engine/experts  a byte for every expert, see Store::map
//   POST /engine/hasten   {"id": id}: the answer with this id ends its thoughts now and begins with the text. What nobody waited for goes on faster
//   GET  /library         the models that can be downloaded, and how far the downloads are
//   POST /read            the text of the document or picture in the body, whose name is in the header X-Name (encoded as in
//                         an address). The answer has a line of JSON for every page as soon as it is read, see reader.mm
//   POST /read/words      {"language": "it", "words": [..]}: {"unknown": [[word, other, ..], ..]} has those that the spelling checker of the
//                         system does not know, each with up to five others that it proposes. An error 400 if it has no such dictionary
//   POST /see             shows the picture in the body to the model, before somebody asks about it. The answer has its name: in a message
//                         {"type": "image_url", "image_url": {"url": name}} stands for it, as long as the model remembers it. After that
//                         a question with this name ends with the error unknown_picture, and somebody must show it again. Formats:
//                         PPM, and with the reader many others. The header X-Most has the most tokens that it may take, 64 to 1024.
//                         "fine" in the answer: it has details that are too small for the model
//   POST /library         {"get": id}: begins a download or goes on with it. With "disk": at most so many bytes stay on the
//                         disk, also of a complete file. {"stop": id}. {"remove": file}: deletes it
// One thread per connection; the scheduler does the work.
#include "server.hpp"
#include "child.hpp"
#include "experts.hpp"
#include "json.hpp"
#include "pixels.hpp"
#include "sha.hpp"
#include "shelf.hpp"
#include "web.hpp"
#include <algorithm>
#include <arpa/inet.h>
#include <csignal>
#include <fcntl.h>
#include <functional>
#include <iterator>
#include <list>
#include <map>
#include <mutex>
#include <netdb.h>
#include <netinet/tcp.h>
#include <poll.h>
#include <random>
#include <sys/socket.h>
#include <sys/stat.h>
#include <sys/utsname.h>
#include <unistd.h>
#include <utility>

namespace zd {
namespace {
constexpr size_t HEAD_LIMIT = 16384, BODY_LIMIT = 24 << 20, SIGHT_LIMIT = 64 << 20, FILE_LIMIT = 256 << 20; // bytes
constexpr double REQUEST = 30, IDLE = 60, TAIL = 2;        // seconds for a whole request, between two, and for what is left of a refused one
constexpr char PAGE_TEXT[] = // GCC does not count the letters of a longer text than 262,144 itself
#include "page.inc"
    ;
constexpr std::string_view PAGE_HTML{PAGE_TEXT, sizeof PAGE_TEXT - 1};

struct Refusal {
    int code;
    std::string text;
};

constexpr const char* BLIND = "this model cannot see pictures";
constexpr int SIGHT = 1024; // most tokens of a picture
constexpr size_t REREAD = 4000; // so many tokens must be known for "reread": false

struct Request {
    std::string method, path, body;
    std::vector<std::pair<std::string, std::string>> head;
    std::shared_ptr<Paper> file; // instead of the body, for documents

    std::string_view get(std::string_view k) const {
        for (auto& h : head)
            if (h.first == k) return h.second;
        return {};
    }
};

std::string lower(std::string s) {
    for (char& c : s)
        if (c >= 'A' && c <= 'Z') c = char(c + 32);
    return s;
}

std::string_view trim(std::string_view s) {
    while (!s.empty() && (s.front() == ' ' || s.front() == '\t')) s.remove_prefix(1);
    while (!s.empty() && (s.back() == ' ' || s.back() == '\t' || s.back() == '\r')) s.remove_suffix(1);
    return s;
}

const char* phrase(int c) {
    switch (c) {
    case 200: return "OK";
    case 400: return "Bad Request";
    case 401: return "Unauthorized";
    case 403: return "Forbidden";
    case 404: return "Not Found";
    case 405: return "Method Not Allowed";
    case 408: return "Request Timeout";
    case 409: return "Conflict";
    case 411: return "Length Required";
    case 413: return "Content Too Large";
    case 415: return "Unsupported Media Type";
    case 431: return "Request Header Fields Too Large";
    case 501: return "Not Implemented";
    case 503: return "Service Unavailable";
    default: return "Internal Server Error";
    }
}

// One connection.
class Line {
public:
    Line(int s, const std::atomic<bool>& q) : fd(s), quit(q) {}

    ~Line() { close(fd); }

    Line(const Line&) = delete;
    Line& operator=(const Line&) = delete;

    // Reads a request. False: the other side is gone, or said nothing for too long. check: looks at the head before the body
    // is read, and throws if there is no use for it.
    template <class F> bool request(Request& r, const F& check) {
        const bool fresh = rest.empty();
        double end = now() + (fresh ? IDLE : REQUEST);
        size_t cut;
        while ((cut = rest.find("\r\n\r\n")) == std::string::npos) {
            if (rest.size() > HEAD_LIMIT) throw Refusal{431, "the header is too long"};
            const bool empty = rest.empty();
            if (!more(end)) {
                if (rest.empty()) return false;
                throw Refusal{408, "the request did not arrive in time"};
            }
            if (empty) end = now() + REQUEST;
        }
        if (cut > HEAD_LIMIT) throw Refusal{431, "the header is too long"};
        const std::string head = rest.substr(0, cut);
        rest.erase(0, cut + 4);
        size_t at = head.find("\r\n");
        const std::string first = head.substr(0, at);
        const size_t a = first.find(' '), b = first.rfind(' ');
        if (a == std::string::npos || a == b || first.compare(b + 1, 7, "HTTP/1."))
            throw Refusal{400, "not an HTTP/1 request"};
        r = {first.substr(0, a), first.substr(a + 1, b - a - 1), {}, {}, nullptr};
        r.path = r.path.substr(0, r.path.find('?'));
        while (at != std::string::npos) {
            const size_t from = at + 2;
            at = head.find("\r\n", from);
            const std::string l = head.substr(from, at == std::string::npos ? at : at - from);
            const size_t c = l.find(':');
            if (c == std::string::npos || !c || l[0] == ' ' || l[0] == '\t' || l[c - 1] == ' ')
                throw Refusal{400, "malformed header"};
            std::string k = lower(l.substr(0, c));
            if ((k == "content-length" || k == "host") && !r.get(k).empty()) throw Refusal{400, "repeated header"};
            r.head.emplace_back(std::move(k), trim(std::string_view(l).substr(c + 1)));
        }
        if (!r.get("transfer-encoding").empty()) throw Refusal{411, "send the length of the body"};
        const std::string n(r.get("content-length"));
        size_t length = 0;
        if (!n.empty()) {
            if (n.size() > 9 || n.find_first_not_of("0123456789") != std::string::npos)
                throw Refusal{413, "invalid length"};
            length = size_t(std::stoul(n));
        } else if (r.method == "POST")
            throw Refusal{411, "send the length of the body"};
        const bool document = r.method == "POST" && (r.path == "/read" || r.path == "/read/page");
        if (length > (document ? FILE_LIMIT : r.method == "POST" && r.path == "/see" ? SIGHT_LIMIT : BODY_LIMIT)) throw Refusal{413, "the body is too long"};
        check(r);
        if (length && rest.size() < length && lower(std::string(r.get("expect"))) == "100-continue" &&
            !send("HTTP/1.1 100 Continue\r\n\r\n"))
            return false;
        if (document) {
            r.file = std::make_shared<Paper>();
            for (size_t left = length;;) {
                const size_t k = std::min(left, rest.size());
                r.file->add(std::string_view(rest).substr(0, k));
                rest.erase(0, k);
                if (!(left -= k)) return true;
                if (!more(now() + REQUEST)) throw Refusal{408, "the request did not arrive in time"};
            }
        }
        while (rest.size() < length)
            if (!more(end)) throw Refusal{408, "the request did not arrive in time"};
        r.body = rest.substr(0, length);
        rest.erase(0, length);
        return true;
    }

    bool send(std::string_view s) {
        const double end = now() + REQUEST;
        while (!s.empty()) {
#if defined(MSG_NOSIGNAL)
            const ssize_t n = ::send(fd, s.data(), s.size(), MSG_NOSIGNAL | MSG_DONTWAIT);
#else
            const ssize_t n = ::send(fd, s.data(), s.size(), MSG_DONTWAIT);
#endif
            if (n > 0) {
                s.remove_prefix(size_t(n));
                continue;
            }
            if (n < 0 && errno != EAGAIN && errno != EWOULDBLOCK && errno != EINTR) return false;
            if (!ready(POLLOUT, end)) return false;
        }
        return true;
    }

    bool reply(int code, std::string_view type, std::string_view body, bool keep, const std::string& more = {}) {
        return send("HTTP/1.1 " + std::to_string(code) + ' ' + phrase(code) + "\r\nContent-Type: " + std::string(type) +
                    "\r\nContent-Length: " + std::to_string(body.size()) +
                    "\r\nX-Content-Type-Options: nosniff\r\nCache-Control: no-store\r\n" + more +
                    (code == 401 ? "WWW-Authenticate: Bearer\r\n" : "") + (keep ? "" : "Connection: close\r\n") +
                    "\r\n" + std::string(body));
    }

    // The last answer, perhaps to a request that has not arrived as a whole. If the connection were closed while something is still
    // coming, the system would break it off, and the other side might lose the answer. So the rest comes and is thrown away.
    void refuse(int code, std::string_view body) {
        if (!reply(code, "application/json", body, false) || shutdown(fd, SHUT_WR)) return;
        for (const double end = now() + TAIL; more(end);) rest.clear();
    }

    // The other side has hung up.
    bool gone() {
        if (quit) return true;
        char c;
        const ssize_t n = recv(fd, &c, 1, MSG_PEEK | MSG_DONTWAIT);
        return n == 0 || (n < 0 && errno != EAGAIN && errno != EWOULDBLOCK && errno != EINTR);
    }

private:
    // Waits for data or room, and looks at quit now and then.
    bool ready(short what, double end) {
        for (;;) {
            const double left = end - now();
            if (left <= 0 || quit) return false;
            pollfd p{fd, what, 0};
            const int n = poll(&p, 1, int(std::min(left, .2) * 1000) + 1);
            if (n > 0) return true;
            if (n < 0 && errno != EINTR) return false;
        }
    }

    bool more(double end) {
        for (;;) {
            if (!ready(POLLIN, end)) return false;
            char b[16384];
            const ssize_t n = recv(fd, b, sizeof b, MSG_DONTWAIT);
            if (n > 0) {
                rest.append(b, size_t(n));
                return true;
            }
            if (!n || (errno != EAGAIN && errno != EWOULDBLOCK && errno != EINTR)) return false;
        }
    }

    int fd;
    const std::atomic<bool>& quit;
    std::string rest;
};

std::string problem(std::string_view text, int code, std::string_view name = {}) {
    return "{\"error\":{\"message\":" + quote(text) + ",\"type\":\"" +
           (code < 500 ? "invalid_request_error" : "server_error") +
           "\",\"code\":" + (name.empty() ? std::to_string(code) : quote(name)) + "}}";
}

// Compares two strings. The time does not tell where they differ.
bool equal(std::string_view a, std::string_view b) {
    unsigned d = a.size() != b.size();
    for (size_t i = 0; i < a.size(); i++) d |= unsigned(uint8_t(a[i]) ^ uint8_t(b.empty() ? 0 : b[i % b.size()]));
    return !d;
}

double number(const Json& j, const char* k, double otherwise, double low, double high) {
    const Json* v = j.get(k);
    if (!v) return otherwise;
    if (v->type != Json::NUMBER || !(v->number >= low && v->number <= high))
        throw Refusal{400, std::string(k) + " must be a number from " + std::to_string(int64_t(low)) + " to " +
                               std::to_string(int64_t(high))};
    return v->number;
}

std::string identity() {
    static thread_local std::random_device d;
    char b[33];
    for (int i = 0; i < 4; i++) std::snprintf(b + 8 * i, 9, "%08x", unsigned(d()));
    return b;
}

std::string base64(const uint8_t* p, size_t n) {
    constexpr char digit[] = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
    std::string o;
    for (size_t i = 0; i < n; i += 3) {
        const uint32_t x = uint32_t(p[i] << 16 | (i + 1 < n ? p[i + 1] : 0) << 8 | (i + 2 < n ? p[i + 2] : 0));
        for (size_t k = 0; k < 4; k++) o += i + k <= n ? digit[x >> (18 - 6 * k) & 63] : '=';
    }
    return o;
}

std::string from_base64(std::string_view s) {
    std::string o;
    uint32_t v = 0;
    int bits = 0;
    for (const char c : s) {
        const int k = c >= 'A' && c <= 'Z' ? c - 'A' : c >= 'a' && c <= 'z' ? c - 'a' + 26 : c >= '0' && c <= '9' ? c - '0' + 52 : c == '+' || c == '-' ? 62 : c == '/' || c == '_' ? 63 : -1;
        if (k < 0) {
            if (c == '=' || c == '\n' || c == '\r') continue;
            throw Refusal{400, "the picture is not in base64"};
        }
        v = v << 6 | uint32_t(k);
        if ((bits += 6) >= 8) o += char(v >> (bits -= 8) & 255);
    }
    return o;
}

// The page may run its own script and nothing else, and it cannot reach other computers. So nothing that a model writes
// can do harm.
const std::string& policy() {
    static const std::string text = [] {
        const auto digest = [](std::string_view tag) {
            const std::string open = "<" + std::string(tag) + ">", shut = "</" + std::string(tag) + ">";
            const size_t a = PAGE_HTML.find(open) + open.size(), b = PAGE_HTML.find(shut, a);
            Sha sha;
            uint8_t d[32];
            sha.add(reinterpret_cast<const uint8_t*>(PAGE_HTML.data()) + a, b - a);
            sha.end(d);
            return "'sha256-" + base64(d, 32) + "'";
        };
        return "Content-Security-Policy: default-src 'none'; connect-src 'self'; img-src data: blob:; style-src " +
               digest("style") + "; script-src " + digest("script") +
               "; frame-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'\r\nReferrer-Policy: no-referrer\r\n"
               "Cross-Origin-Opener-Policy: same-origin\r\nCross-Origin-Resource-Policy: same-origin\r\n";
    }();
    return text;
}

// Programs in Python run in the page as well, with Pyodide: CPython made for pages (MPL-2.0, https://github.com/pyodide/pyodide). Its
// files come from where its makers put them, the first time that a program needs them, and only as they are there: these are their
// sizes and checksums. ZERODRAM_PYTHON can name another place, for tests.
struct Snake {
    const char *name, *type;
    int64_t bytes;
    const char* sum;
};
constexpr char SNAKES_FROM[] = "https://cdn.jsdelivr.net/npm/pyodide@314.0.8/", SNAKES_HOME[] = ".python-314.0.8";
constexpr Snake SNAKES[] = {
    {"pyodide.mjs", "text/javascript", 17758, "1bb8cc14f9405aaa7cd4e00c12edd0a8539de9cc026618d6ee5a9663f367dc70"},
    {"pyodide.asm.mjs", "text/javascript", 1250259, "22514b8be6980e28a02c8b1d6387ce8dfe666fc4edf8d547cff5dce29ff4d972"},
    {"pyodide.asm.wasm", "application/wasm", 9597892, "e14d49ceca9b4a0e274ea918f3a898de2d3880b6e5573a6cfe1a2267ecc70329"},
    {"python_stdlib.zip", "application/zip", 2545550, "2bd3394a145bfbbe5bbc9d9d6ab9136abbb986c6fef6c142b3a2962227aa5c28"},
    {"pyodide-lock.json", "application/json", 119077, "5dc2fc119108bc148c7457dc86e7675b5c87e1cafd420b9c34c1eaef7b36c010"},
};

// What a model has written as a page runs in a frame with this one. It belongs to nobody: it cannot see the chat page or its data,
// and it reaches neither this server nor the network. Only /view/web lets pictures, letters, styles and programs of other sites in,
// once somebody has said so. The frame gets a text, or pieces of one that is still being written.
constexpr std::string_view VIEW_HTML = R"(<!doctype html><meta charset="utf-8"><script>{
  const own = parent, seen = new WeakSet(), shown = [];
  let follows = true, stands = [];
  for (const name of ['localStorage', 'sessionStorage']) {
    try {
      window[name].length;
    } catch { // a page that belongs to nobody has none, and many a program would end there
      const all = new Map(), text = k => all.has(String(k)) ? all.get(String(k)) : null;
      Object.defineProperty(window, name, {configurable: true, value: {getItem: text, setItem: (k, v) => void all.set(String(k), String(v)), removeItem: k => void all.delete(String(k)), clear: () => all.clear(), key: i => [...all.keys()][i] ?? null, get length() { return all.size; }}});
    }
  }
  let turns = 0, since = 0; // every loop of a page calls turn_(), see guarded() in the page: one that never ends would stop the whole app
  const clock = performance.now.bind(performance), pause = new MessageChannel();
  pause.port1.onmessage = () => since = 0;
  window.turn_ = () => {
    if (++turns & 255) return;
    const now = clock();
    if (!since) (since = now, pause.port2.postMessage(0)); // it comes back as soon as the page has a rest
    else if (now - since > turn_.most) {
      [since, turn_.most] = [0, 500];
      throw new Error('A loop in it never ends');
    }
  };
  turn_.most = 8000; // milliseconds
  turn_.rest = () => since = 0; // a trial shows many pictures one after the other, and each of them has this time, also on a slow computer
  let told = null;
  window.alert = text => { // such a frame has no dialogs, so what they would say is written on the page for a while
    told?.remove();
    const box = told = document.createElement('div');
    box.setAttribute('role', 'alert');
    box.style.cssText = 'position:fixed;z-index:2147483647;left:50%;bottom:24px;transform:translateX(-50%);max-width:min(88vw,420px);padding:13px 20px;border-radius:12px;background:#24221e;color:#fff;font:15px/1.4 system-ui,sans-serif;text-align:center;white-space:pre-wrap;cursor:pointer;box-shadow:0 10px 30px -8px #0008';
    box.textContent = text;
    box.onclick = () => box.remove();
    setTimeout(() => box.remove(), 6000);
    (document.body || document.documentElement).append(box);
  };
  window.confirm = () => true;
  const press = e => { // links lead to places on the page and nowhere else
    const a = e.target.closest?.('a[href], area[href]'), to = a?.getAttribute('href');
    if (!a) return;
    e.preventDefault();
    if (to[0] === '#') (document.getElementById(decodeURIComponent(to.slice(1))) || document.documentElement).scrollIntoView({behavior: 'smooth'});
  };
  const miss = e => { // a picture that is not there
    const x = e.target;
    if (x.localName !== 'img' || !stands.length || x.src.startsWith('data:')) return;
    x.removeAttribute('srcset');
    x.src = stands[(x.alt || x.src).length % stands.length];
  };
  const grown = () => { // what a program of the page would show later is to be seen at once
    for (const x of document.body?.querySelectorAll('*') || []) {
      if (seen.has(x)) continue;
      seen.add(x);
      if (getComputedStyle(x).opacity === '0') (shown.push([x, x.style.opacity]), x.style.opacity = 1);
    }
    if (follows) scrollTo({top: 1e9, behavior: 'smooth'});
  };
  const hear = e => {
    const m = e.data;
    if (e.source !== own) return;
    if (m.first || typeof m === 'string') document.open(); // this forgets who listens
    if (typeof m === 'string') {
      document.write(m);
      return document.close();
    }
    if (m.first) {
      stands = m.stands;
      addEventListener('message', hear);
      addEventListener('click', press, true);
      addEventListener('error', miss, true);
      for (const x of ['wheel', 'pointerdown', 'keydown']) addEventListener(x, () => follows = false, {passive: true});
    }
    document.write(m.text);
    if (!m.last) return grown();
    document.close();
    for (const [x, old] of shown) x.style.opacity = old;
    if (m.back && follows) scrollTo({top: 0, behavior: 'smooth'});
  };
  addEventListener('message', hear);
}</script>)";
std::string viewing(const std::string& from) {
    return "Content-Security-Policy: sandbox allow-scripts; default-src 'none'; script-src 'unsafe-inline' 'unsafe-eval'" + from +
           "; style-src 'unsafe-inline'" + from + "; img-src data: blob:" + from + "; font-src data:" + from + "; media-src data: blob:" +
           from + "; worker-src blob:; base-uri 'none'; form-action 'none'; frame-ancestors 'self'\r\n" +
           "Referrer-Policy: no-referrer\r\nCross-Origin-Resource-Policy: same-origin\r\n";
}
const std::string VIEW_POLICY = viewing(""), WEB_POLICY = viewing(" https:");

// The model of the server. It can be exchanged while the server runs.
class House {
public:
    House(std::unique_ptr<Host> h, const Settings& s, const Site& w, Library& l, Update& u, bool f)
        : site(w), library(l), update(u), fixed(f), host(std::move(h)), settings(host ? host->settings : s) {
        if (host) settings.memory = host->chosen ? 0 : s.memory;
        zd_power(settings.power);
    }

    // Waits while the model is exchanged. Empty: none is open. An exchange waits until nobody holds it any more.
    std::shared_ptr<Host> get() {
        std::unique_lock<std::mutex> g(lock);
        ready.wait(g, [&] { return !busy; });
        if (!host) return nullptr;
        users++;
        return {host.get(), [this](Host*) {
                    std::lock_guard<std::mutex> h(lock);
                    if (!--users) ready.notify_all();
                }};
    }

    bool opening() {
        std::lock_guard<std::mutex> g(lock);
        return busy;
    }

    // The answers that are being written, by the ids that nobody else can guess. Without an answer: this one is over.
    void known(const std::string& id, std::shared_ptr<Answer> a) {
        std::lock_guard<std::mutex> g(lock);
        if (a)
            answers[id] = std::move(a);
        else
            answers.erase(id);
    }

    bool hasten(const std::string& id) {
        std::lock_guard<std::mutex> g(lock);
        const auto it = answers.find(id);
        if (it != answers.end()) it->second->hasten();
        return it != answers.end();
    }

    Settings wanted() {
        std::lock_guard<std::mutex> g(lock);
        return settings;
    }

    // Goes on with the same model.
    void power(int mode) {
        std::lock_guard<std::mutex> g(lock);
        settings.power = mode;
        zd_power(mode);
    }

    // Ends the answers that are being written and opens the model with other settings. If that is not possible, the old
    // one comes back. Without a model: only closes the old one. between: while none is open.
    void change(const Settings& next, const std::function<void()>& between = {}) {
        std::unique_ptr<Host> old;
        {
            std::lock_guard<std::mutex> g(lock);
            if (busy) throw Refusal{409, "another change is on its way"};
            busy = true;
            old = std::move(host);
        }
        std::string error;
        const auto open = [&](const Settings& s) {
            try {
                auto h = std::make_unique<Host>(s, s.limits.sessions);
                h->work();
                return h;
            } catch (const std::exception& e) {
                if (error.empty()) error = e.what();
                return std::unique_ptr<Host>();
            }
        };
        if (old) {
            old->scheduler->end();
            {
                std::unique_lock<std::mutex> g(lock);
                ready.wait(g, [&] { return !users; });
            }
            old->close();
        }
        if (between) between();
        if (next.model.empty()) leave(library.folder);
        std::unique_ptr<Host> h = next.model.empty() ? nullptr : open(next);
        const bool good = h || next.model.empty();
        if (!good && old) h = open(settings);
        {
            std::lock_guard<std::mutex> g(lock);
            host = std::move(h);
            if (good) settings = next;
            busy = false;
        }
        ready.notify_all();
        if (!good) throw Refusal{400, error};
    }

    const Site& site;
    Library& library;
    Update& update;
    const std::string reader = reader_program(); // reads documents
    std::mutex sight; // one picture after the other
    // Three documents at the same time, and a large one counts twice. Who came first is first.
    struct {
        std::mutex lock;
        std::condition_variable news;
        std::list<int> line;
        int busy = 0;

        bool enter(int size, const std::function<bool()>& gone) {
            std::unique_lock<std::mutex> g(lock);
            const auto me = line.insert(line.end(), size);
            bool here = true;
            while (here && (line.begin() != me || busy + size > 3)) {
                news.wait_for(g, std::chrono::milliseconds(200));
                here = !gone();
            }
            line.erase(me);
            if (here) busy += size;
            news.notify_all();
            return here;
        }
        void leave(int size) {
            std::lock_guard<std::mutex> g(lock);
            busy -= size;
            news.notify_all();
        }
    } desk;
    struct {
        std::mutex lock;
        std::map<std::string, int, std::less<>> wishes; // name of the reading, see Desk::first -> a pipe to the reader
    } now;
    const bool fixed; // other computers can reach the server, so its settings stay as they are

private:
    std::mutex lock;
    std::condition_variable ready;
    bool busy = false;
    int users = 0; // of host
    std::unique_ptr<Host> host;
    Settings settings; // as asked for
    std::map<std::string, std::shared_ptr<Answer>> answers;
};

// Answers the requests of one connection.
class Desk {
public:
    Desk(House& h, Line& l) : house(h), site(h.site), line(l) {}

    void run() {
        for (Request r;;) {
            bool keep = true;
            try {
                if (!line.request(r, [&](const Request& head) {
                        guard(head);
                        if ((head.path != "/" && head.path != "/view" && head.path != "/view/web") || head.method != "GET") login(head);
                    }))
                    return;
                keep = lower(std::string(r.get("connection"))) != "close";
                if (!handle(r, keep)) return;
                if (!keep) return;
            } catch (const Refusal& e) {
                line.refuse(e.code, problem(e.text, e.code));
                return;
            } catch (const Unseen& e) {
                if (!line.reply(409, "application/json", problem(e.what(), 409, "unknown_picture"), keep) || !keep) return;
            } catch (const std::invalid_argument& e) {
                const char* name = dynamic_cast<const TooLong*>(&e) ? "context_length_exceeded" : "";
                if (!line.reply(400, "application/json", problem(e.what(), 400, name), keep) || !keep) return;
            } catch (const std::exception& e) {
                line.refuse(503, problem(e.what(), 503));
                return;
            }
        }
    }

private:
    // Pages of other sites must not reach a server on this computer.
    void guard(const Request& r) {
        std::string host = lower(std::string(r.get("host")));
        const std::string full = host;
        const size_t c = host.rfind(':');
        if (c != std::string::npos && host.find(']', c) == std::string::npos) host.resize(c);
        const bool local = host == "localhost" || host == "127.0.0.1" || host == "[::1]" || host == lower(site.host);
        if (!local && site.key.empty()) throw Refusal{403, "unknown host name"};
        const std::string origin = lower(std::string(r.get("origin")));
        if (!origin.empty() && origin != "http://" + full && origin != "https://" + full)
            throw Refusal{403, "requests from other sites are not allowed"};
    }

    void login(const Request& r) {
        if (site.key.empty()) return;
        const std::string_view a = r.get("authorization");
        if (a.size() < 7 || lower(std::string(a.substr(0, 7))) != "bearer " || !equal(trim(a.substr(7)), site.key))
            throw Refusal{401, "wrong or missing key"};
    }

    // A file of Python for programs, see SNAKES. The first time it comes from the network, and the page waits for it.
    bool snake(const std::string& name, bool keep) {
        const Snake* const s = std::find_if(std::begin(SNAKES), std::end(SNAKES), [&](const Snake& x) { return name == x.name; });
        if (s == std::end(SNAKES)) throw Refusal{404, "there is no such file"};
        static std::mutex one;
        static bool sound[std::size(SNAKES)] = {}; // its checksum has been seen
        const std::lock_guard<std::mutex> g(one);
        const std::string folder = house.library.folder + "/" + SNAKES_HOME, path = folder + "/" + s->name;
        const auto sum = [](const std::string& b) {
            Sha sha;
            sha.add(reinterpret_cast<const uint8_t*>(b.data()), b.size());
            uint8_t raw[32];
            char hex[65];
            sha.end(raw);
            for (int i = 0; i < 32; i++) std::snprintf(hex + 2 * i, 3, "%02x", raw[i]);
            return std::string(hex);
        };
        std::string body;
        if (const int f = ::open(path.c_str(), O_RDONLY | O_CLOEXEC); f >= 0) {
            body.resize(size_t(s->bytes) + 1);
            size_t n = 0;
            for (ssize_t k; n < body.size() && (k = ::read(f, &body[n], body.size() - n)) > 0;) n += size_t(k);
            ::close(f);
            body.resize(n);
        }
        bool& good = sound[s - std::begin(SNAKES)];
        if (body.size() != size_t(s->bytes) || (!good && sum(body) != s->sum)) {
            const char* const other = std::getenv("ZERODRAM_PYTHON");
            const std::string url = (other && *other ? std::string(other) : std::string(SNAKES_FROM)) + s->name;
            std::string why;
            for (int tries = 0; tries < 3; tries++) { // whole, since that place does not send parts of every file
                body.clear();
                Child curl({"curl", "-q", "--fail", "--location", "--max-redirs", "8", "--silent", "--show-error", "--connect-timeout", "20",
                            "--max-time", "600", "--speed-limit", "1", "--speed-time", "30", "--proto", url.compare(0, 6, "https:") ? "=http" : "=https",
                            "--user-agent", "zerodram/" ZD_VERSION, "--output", "-", "--url", url});
                char block[1 << 16];
                for (ssize_t k; body.size() <= size_t(s->bytes) && (k = curl.read(block, sizeof block, 60));)
                    if (k > 0) body.append(block, size_t(k));
                const int result = curl.wait(10);
                why = curl.words.substr(0, curl.words.find('\n'));
                if (body.size() == size_t(s->bytes) || result == 22) break; // all of it, or a refusal
            }
            if (body.size() != size_t(s->bytes) && why.empty()) why = "the file there is another one";
            if (body.size() != size_t(s->bytes)) throw Refusal{503, "Python could not be downloaded: " + (why.rfind("curl: ", 0) ? why : why.substr(6))};
            if (sum(body) != s->sum) throw Refusal{503, "Python has not arrived as it is on the server, so it was thrown away"};
            mkdir(folder.c_str(), 0700);
            const std::string part = path + ".part";
            unlink(part.c_str());
            if (const int f = ::open(part.c_str(), O_CREAT | O_EXCL | O_WRONLY | O_CLOEXEC, 0600); f >= 0) {
                size_t n = 0;
                for (ssize_t k; n < body.size() && (k = ::write(f, body.data() + n, body.size() - n)) > 0;) n += size_t(k);
                const bool whole = !::close(f) && n == body.size();
                if (!whole || (unlink(path.c_str()), rename(part.c_str(), path.c_str()))) unlink(part.c_str()); // it is given anyway
            }
        }
        good = true;
        return line.reply(200, s->type, body, keep);
    }

    static Json body(const Request& r) {
        if (lower(std::string(r.get("content-type"))).compare(0, 16, "application/json"))
            throw Refusal{415, "the body must be application/json"};
        Json j = Json::parse(r.body);
        if (j.type != Json::MAP) throw Refusal{400, "expected a JSON object"};
        return j;
    }

    bool handle(const Request& r, bool keep) {
        const bool get = r.method == "GET", post = r.method == "POST";
        const std::string& at = r.path;
        const auto json = [&](const std::string& s) { return line.reply(200, "application/json", s, keep); };
        if (at == "/" && get) return line.reply(200, "text/html; charset=utf-8", PAGE_HTML, keep, policy());
        const bool view = at == "/view" || at == "/view/web";
        if (view && get) return line.reply(200, "text/html; charset=utf-8", VIEW_HTML, keep, at == "/view" ? VIEW_POLICY : WEB_POLICY);
        const bool chat = at == "/v1/chat/completions", text = at == "/v1/completions";
        if (get && !at.compare(0, 8, "/python/")) return snake(at.substr(8), keep);
        if (at == "/engine" && post) change(body(r));
        if (at == "/engine" && (get || post)) return json(engine());
        if (at == "/engine/models" && get) return json(models());
        if (at == "/engine/readings" && post) return forget(body(r)), json(engine());
        if (at == "/engine/hasten" && post) {
            const Json j = body(r), *id = j.get("id");
            if (!id || id->type != Json::TEXT) throw Refusal{400, "id must be text"};
            if (!house.hasten(id->text)) throw Refusal{404, "no such answer is being written"};
            Power::hurry(10);
            return json("{}");
        }
        if (at == "/library" && (get || post)) {
            const std::string added = post ? fetch(body(r)) : "";
            std::string all = house.library.describe();
            if (!added.empty()) all.insert(1, "\"added\":" + quote(added) + ",");
            return json(all);
        }
        if (at == "/read" && post) return read(r);
        if (at == "/read/first" && post) return first(body(r)), json("{}");
        if (at == "/read/page" && post) return sheet(r, keep);
        if (at == "/read/words" && post) return json(unknown(body(r)));
        if (at == "/web" && post) return web(body(r), keep);
        if (at == "/update" && (get || post)) {
            if (post) renew(body(r));
            const bool done = json(renewal());
            if (post && house.site.renewed && house.update.now().state == Update::PLACED) house.site.renewed();
            return done;
        }
#if defined(_WIN32)
        if (at == "/visit" && post && windowed()) { // the window of the chat has no place for other sites
            const Json j = body(r), *link = j.get("link");
            if (!link || link->type != Json::TEXT || !visit(link->text)) throw Refusal{400, "that is no link"};
            return json("{}");
        }
#endif
        const bool tokens = at == "/engine/tokens", see = at == "/see";
        if (at == "/" || view || at == "/engine" || at == "/engine/models" || at == "/engine/readings" || at == "/engine/hasten" || at == "/library" || at == "/read" || at == "/read/first" || at == "/read/page" || at == "/read/words" || at == "/web" || at == "/update" ||
            (at == "/health" || at == "/v1/models" || at == "/engine/experts" ? !get : (chat || text || tokens || see || at == "/engine/mode") && !post))
            throw Refusal{405, get ? "use POST" : "use GET"};
        if (!chat && !text && !tokens && !see && at != "/health" && at != "/v1/models" && at != "/engine/experts" && at != "/engine/mode")
            throw Refusal{404, "unknown address"};
        const Json j = post && !see ? body(r) : Json();
        const std::shared_ptr<Host> h = house.get();
        if (at == "/v1/models")
            return json("{\"object\":\"list\",\"data\":[" +
                        (h ? "{\"id\":" + quote(h->name) + ",\"object\":\"model\",\"owned_by\":\"local\"}" : "") + "]}");
        if (!h) throw Refusal{503, "no model is open"};
        if (at == "/health") return json("{\"status\":\"ok\"," + memory_and_work(*h) + "}");
        if (at == "/engine/experts") {
            const zd_model& m = *h->model;
            std::string o(size_t(m.h.layers * (m.h.experts + m.shared)), '\0');
            if (h->model->store) h->model->store->map(reinterpret_cast<uint8_t*>(o.data()));
            return line.reply(200, "application/octet-stream", o, keep);
        }
        if (at == "/engine/mode") { // a conversation about code begins, or another one: its experts can come while somebody writes
            const int k = kind(j);
            if (k < 0) throw Refusal{400, "mode must be chat or code"};
            if (zd_mode(h->model.get(), k)) throw Refusal{400, zd_error()};
            return json("{}");
        }
        if (tokens) return json(count(*h, j));
        if (see) {
            const auto [p, fine] = show(*h, r.body, std::atoi(std::string(r.get("x-most")).c_str()));
            return json("{\"name\":" + quote("zerodram:" + p->name()) + ",\"rows\":" + std::to_string(p->rows) + ",\"columns\":" +
                        std::to_string(p->columns) + ",\"tokens\":" + std::to_string(h->model->framed(*p).size()) + (fine ? ",\"fine\":true}" : ",\"fine\":false}"));
        }
        return answer(*h, j, chat, keep);
    }

    // Long texts that stay on the disk, see shelf.hpp: those of a conversation go, or all.
    void forget(const Json& j) {
        if (house.fixed) throw Refusal{403, "other computers can reach this server, so its settings are fixed"};
        const Json *user = j.get("user"), *all = j.get("all");
        if (user && user->type == Json::TEXT)
            Shelf::forget(house.wanted().limits.folder, &user->text);
        else if (all && all->yes)
            Shelf::forget(house.wanted().limits.folder, nullptr);
        else
            throw Refusal{400, "whose texts?"};
    }

    // Shows a picture to the model. file: as it came. most: tokens, 0 for as many as it needs. Returns whether it has details that are lost, too
    std::pair<std::shared_ptr<const Picture>, bool> show(Host& host, std::string_view file, int most) {
        zd_model* const m = host.model.get();
        if (!m->eye) throw Refusal{400, BLIND};
        const Pixels x = pixels(file, house.reader, [&] { return line.gone(); });
        std::lock_guard<std::mutex> g(house.sight);
        int size[3];
        std::vector<int64_t> id(SIGHT);
        Power::hurry(3);
        if (zd_see(m, x.rgb.data(), x.height, x.width, std::clamp(most, 0, SIGHT), size, id.data(), nullptr)) throw std::runtime_error(zd_error());
        const auto p = m->gallery.find(int32_t(id[0]));
        if (!p) throw Unseen(UNSEEN);
        return {p, size[2] != 0};
    }

    // What a message has for a picture. link: a name from /see, or the picture itself. detail: low, high or auto, for the latter.
    std::vector<int64_t> picture(Host& host, std::string_view link, std::string_view detail) {
        constexpr std::string_view OWN = "zerodram:";
        if (!host.model->eye) throw Refusal{400, BLIND};
        if (link.substr(0, OWN.size()) == OWN) {
            Picture p;
            if (!p.named(link.substr(OWN.size()))) throw Refusal{400, "there is no picture with this name"};
            return host.model->framed(p);
        }
        const size_t comma = std::min(link.size(), link.find(','));
        if (link.substr(0, 5) != "data:" || link.substr(0, comma).find(";base64") == link.npos)
            throw Refusal{400, "a picture must be in the message itself: data:image/png;base64,.."};
        return host.model->framed(*show(host, from_base64(link.substr(comma + 1)), detail == "low" ? 256 : detail == "high" ? SIGHT : 0).first);
    }

    // The messages of a request. Their content is a text, or a list of texts and pictures.
    std::vector<Message> conversation(Host& host, const Json& j) {
        const Json* v = j.get("messages");
        if (!v || v->type != Json::LIST || v->list.empty()) throw Refusal{400, "messages must be a list"};
        std::vector<Message> talk;
        for (auto& x : v->list) {
            const Json *r = x.get("role"), *c = x.get("content");
            Message& o = talk.emplace_back();
            o.role = r ? r->text == "developer" ? "system" : r->text : "";
            if (c && c->type == Json::TEXT)
                o.text = c->text;
            else if (c && c->type != Json::LIST)
                throw Refusal{400, "content must be text"};
            else if (c)
                for (auto& p : c->list) {
                    const Json *t = p.get("type"), *s = p.get("text"), *link = p.get("image_url"), *detail = nullptr;
                    if (link && link->type == Json::MAP) {
                        detail = link->get("detail");
                        link = link->get("url");
                    }
                    if (t && t->text == "text" && s && s->type == Json::TEXT)
                        o.text += s->text;
                    else if (t && t->text == "image_url" && link && link->type == Json::TEXT)
                        o.shown.push_back({o.text.size(), picture(host, link->text, detail ? detail->text : "")});
                    else
                        throw Refusal{400, "only texts and pictures are supported"};
                }
        }
        return talk;
    }

    // "mode": "code" for a conversation about code and "chat" for the others, see zd_mode. -1: it is not said.
    static int kind(const Json& j) {
        const Json* v = j.get("mode");
        if (!v) return -1;
        if (v->type != Json::TEXT || (v->text != "code" && v->text != "chat")) throw Refusal{400, "mode must be chat or code"};
        return v->text == "code" ? ZD_CODE : ZD_CHAT;
    }

    static bool thinks(const Json& j) {
        const Json* effort = j.get("reasoning_effort");
        return effort && effort->type == Json::TEXT && effort->text != "none";
    }
    static bool brief(const Json& j) {
        const Json* effort = j.get("reasoning_effort");
        return effort && (effort->text == "low" || effort->text == "minimal");
    }

    // The first tokens of a prompt can say whether the model shall think. If that changes in the middle of a long chat, all of it would
    // have to be read again. With "reread": false it keeps the first tokens that it was read with.
    static std::vector<int64_t> settled(Host& host, const Json& j, std::vector<int64_t> prompt, bool calm) { // calm: nobody waits for it
        const Json *reread = j.get("reread"), *user = j.get("user");
        if (!reread || reread->type != Json::BOOL || reread->yes || prompt.size() < REREAD) return prompt;
        std::vector<int64_t> other = host.model->text.begun(prompt, thinks(j));
        const std::string who = user && user->type == Json::TEXT ? user->text : "";
        if (other.empty() || host.scheduler->known(other, who, calm) < host.scheduler->known(prompt, who, calm) + int(REREAD)) return prompt;
        return other;
    }

    // How many tokens some texts have, and a conversation as the model gets it before it answers.
    std::string count(Host& host, const Json& j) {
        const Text& t = host.model->text;
        std::string o = "{";
        if (j.get("messages")) {
            const Json *known = j.get("known"), *more = j.get("continue_final_message"), *user = j.get("user");
            std::vector<int64_t> prompt = settled(host, j, t.prompt(conversation(host, j), thinks(j), more && more->yes, brief(j)), true);
            o += "\"prompt_tokens\":" + std::to_string(prompt.size()) + ",";
            if (known && known->yes)
                o += "\"known\":" + std::to_string(host.scheduler->known(std::move(prompt), user && user->type == Json::TEXT ? user->text : "")) + ",";
        }
        o += "\"tokens\":[";
        if (const Json* v = j.get("texts")) {
            if (v->type != Json::LIST) throw Refusal{400, "texts must be a list"};
            std::vector<int64_t> ids;
            for (auto& x : v->list) {
                if (x.type != Json::TEXT) throw Refusal{400, "texts must be a list of texts"};
                ids.clear();
                t.encode(x.text, false, ids);
                o += (o.back() == '[' ? "" : ",") + std::to_string(ids.size());
            }
        }
        return o + "]}";
    }

    std::string engine() {
        const auto n = [](const char* k, int64_t x) { return std::string("\"") + k + "\":" + std::to_string(x); };
        const auto yes = [](bool x) { return x ? "true" : "false"; };
        const bool opening = house.opening();
        const std::shared_ptr<Host> h = opening ? nullptr : house.get();
        const Settings s = h ? h->settings : house.wanted();
        char trade[64];
        std::snprintf(trade, sizeof trade, ",\"skip\":%.4g,\"prefer\":%.4g", h ? double(h->model->skip) : s.skip, s.prefer);
        const std::string& file = s.model;
        Source::Now part;
        const bool some = !file.empty() && access(file.c_str(), F_OK) && Source::look(file, part) && !part.whole;
#if defined(_WIN32)
        const bool window = windowed();
#else
        const bool window = false; // the app for the Mac opens links by itself
#endif
        return "{\"version\":\"" ZD_VERSION "\",\"opening\":" + std::string(yes(opening)) + ",\"window\":" + yes(window) + ",\"fixed\":" +
               yes(house.fixed) + ",\"reader\":" + yes(!house.reader.empty()) + ",\"computer\":{" + n("memory", installed()) + "},\"settings\":{" +
               n("memory", s.memory) + "," + n("least", h ? h->least : 0) + ",\"automatic\":" +
               yes(h ? h->chosen : !s.memory) + trade + ",\"local\":" + yes(s.local) + "," + n("threads", h ? h->model->threads : s.threads) +
               ",\"power\":" + quote(Power::works() ? POWER_NAME[Power::mode()] : "") + ",\"cool\":" + yes(Power::low()) +
               "," + n("context", h ? h->scheduler->context() : s.limits.context) + "," +
               n("longest", h ? h->scheduler->longest() : 0) + "," + n("sessions", s.limits.sessions) +
               "," + n("readings", std::max<int64_t>(0, s.limits.shelf)) + ",\"alone\":" + yes(s.limits.alone) +
               ",\"gpu\":" + yes(h ? bool(h->model->card) : s.gpu >= 0) + ",\"draft\":" + yes(!s.draft.empty()) + ",\"scout\":" +
               yes(h && ((h->draft && h->draft->guide) || h->model->flare)) + ",\"sieve\":" + yes(h && h->model->quick()) + ",\"eyes\":" + yes(h && h->model->eye) + ",\"kernels\":" +
               quote(h ? h->model->isa->name : "") + "}," + n("readings", s.limits.shelf > 0 ? Shelf::size(s.limits.folder) : 0) + "," + (some ? n("here", part.done) + "," : "") + "\"model\":" +
               (h ? describe(*h->model, file.substr(file.rfind('/') + 1)) + "," + memory_and_work(*h) : "null") + "}";
    }

    std::string models() {
        std::string o;
        for (auto& f : weight_files(house.library.folder))
            o += (o.empty() ? "" : ",") + ("{\"file\":" + quote(f.file)) + ",\"bytes\":" + std::to_string(f.bytes) + (f.link ? ",\"link\":true}" : "}");
        return "{\"models\":[" + o + "]}";
    }

    // Is there a newer version of this program? See update.hpp.
    std::string renewal() {
        const Update::Now n = house.update.now();
        const auto yes = [](bool x) { return x ? "true" : "false"; };
        return "{\"version\":\"" ZD_VERSION "\",\"newest\":" + quote(n.newest) + ",\"newer\":" + yes(n.newer) + ",\"state\":" +
               quote(n.state == Update::LOADING ? "loading" : n.state == Update::READY ? "ready" : n.state == Update::PLACED ? "placed" : "") +
               ",\"done\":" + std::to_string(n.done) + ",\"bytes\":" + std::to_string(n.bytes) + ",\"page\":" + quote(n.page) + ",\"obstacle\":" +
               quote(n.obstacle) + ",\"error\":" + quote(n.error) + ",\"asks\":" + yes(!house.fixed && !house.update.from.empty()) + ",\"again\":" +
               yes(bool(house.site.renewed)) + "}";
    }

    void renew(const Json& j) {
        if (house.fixed) throw Refusal{403, "other computers can reach this server, so its settings are fixed"};
        const Json* const p = j.get("do");
        const std::string what = p && p->type == Json::TEXT ? p->text : "";
        try {
            if (what == "look") house.update.look([&] { return !line.gone(); });
            else if (what == "load") house.update.load();
            else if (what == "stop") house.update.stop();
            else if (what == "place") house.update.place();
            else throw Refusal{400, "do: look, load, stop or place"};
        } catch (const std::exception& e) { throw Refusal{409, e.what()}; }
    }

    void change(const Json& j) {
        if (house.fixed) throw Refusal{403, "other computers can reach this server, so its settings are fixed"};
        if (const Json* p = j.get("power")) {
            int mode = 0;
            try {
                mode = power_named(p->type == Json::TEXT ? p->text : "");
            } catch (const std::exception& e) { throw Refusal{400, e.what()}; }
            house.power(mode);
            if (j.keys.size() == 1) return; // the model stays open
        }
        Settings s = house.wanted();
        if (const Json* f = j.get("model")) {
            const auto all = weight_files(house.library.folder);
            if (f->type != Json::TEXT ||
                std::none_of(all.begin(), all.end(), [&](const Found& x) { return x.file == f->text; }))
                throw Refusal{404, "there is no such weight file"};
            const std::string path = house.library.folder + "/" + f->text;
            if (path != s.model) s.skip = s.prefer = 0, s.local = false; // they belong to the model
            s.model = path;
        }
        s.memory = int64_t(number(j, "memory", double(s.memory), 0, 1e13));
        if (s.memory && s.memory < 1000000) throw Refusal{400, "memory must be a number of bytes"};
        s.skip = number(j, "skip", s.skip, 0, .12);
        s.prefer = number(j, "prefer", s.prefer, 0, 3);
        if (const Json* v = j.get("local")) s.local = v->type == Json::BOOL && v->yes;
        s.threads = int(number(j, "threads", s.threads, 0, 64));
        s.limits.context = int(number(j, "context", s.limits.context, 0, 1 << 20));
        if (s.model.empty()) throw Refusal{400, "which model?"};
        house.change(s);
    }

    // The text of a document, a line for every page.
    bool read(const Request& r) {
        if (house.reader.empty()) throw Refusal{501, "this program was built without a reader for documents"};
        const std::string_view from = r.get("x-name");
        std::string name; // tells the kind of the file
        for (size_t i = 0; i < from.size() && name.size() < 1024; i++) {
            unsigned c;
            if (from[i] == '%' && i + 2 < from.size() && std::sscanf(std::string(from.substr(i + 1, 2)).c_str(), "%2x", &c) == 1) {
                name += char(c);
                i += 2;
            } else
                name += from[i];
        }
        if (name.empty() || name.find('\0') != name.npos || !r.file) throw Refusal{400, "the file has no name"};
        const int size = 1 + (lseek(r.file->n, 0, SEEK_END) > (32 << 20));
        if (!house.desk.enter(size, [&] { return line.gone(); })) return false;
        const std::unique_ptr<const int, std::function<void(const int*)>> turn(&size, [&](const int* s) { house.desk.leave(*s); });
        if (!line.send("HTTP/1.1 200 OK\r\nContent-Type: application/x-ndjson\r\nCache-Control: no-store\r\n"
                       "X-Content-Type-Options: nosniff\r\nConnection: close\r\n\r\n"))
            return false;
        // Has it been recognised before? A new system may do it better.
        const std::string folder = house.wanted().limits.shelf > 0 && r.get("x-keep") != "no" ? house.wanted().limits.folder : "";
        std::string key;
        if (!folder.empty()) {
            Sha sha;
            std::vector<uint8_t> some(4 << 20);
            lseek(r.file->n, 0, SEEK_SET);
            for (ssize_t k; (k = ::read(r.file->n, some.data(), some.size())) > 0;) sha.add(some.data(), size_t(k));
            uint8_t sum[32];
            sha.end(sum);
            utsname system{};
            uname(&system);
            key = std::string(reinterpret_cast<const char*>(sum), 32) + system.release + "/1"; // of the way to recognise it
            if (const std::string known = Shelf::recognised(folder, key); !known.empty()) return line.send(known), false;
        }
        lseek(r.file->n, 0, SEEK_SET);
        int pipe_[2];
        if (pipe(pipe_)) throw std::runtime_error("no pipe");
        for (int f : pipe_) fcntl(f, F_SETFD, FD_CLOEXEC);
        fcntl(pipe_[1], F_SETFL, O_NONBLOCK);
        const std::string id(r.get("x-read"));
        {
            std::lock_guard<std::mutex> g(house.now.lock);
            if (!id.empty()) house.now.wishes[id] = pipe_[1];
        }
        const std::unique_ptr<int, std::function<void(int*)>> listening(pipe_, [&](int* f) {
            std::lock_guard<std::mutex> g(house.now.lock); // nobody writes to it now
            if (const auto i = house.now.wishes.find(id); i != house.now.wishes.end() && i->second == f[1]) house.now.wishes.erase(i);
            for (int k = 0; k < 2; k++) close(f[k]);
        });
        const auto start = std::chrono::steady_clock::now();
        Child reader({house.reader, "./" + name.substr(name.rfind('/') + 1)}, r.file->n, pipe_[0]);
        std::string part(65536, '\0'), all;
        bool any = false, broken = false;
        for (ssize_t k; (k = reader.read(part.data(), part.size(), .2)) != 0;) {
            if (line.gone() || (k > 0 && !line.send(std::string_view(part).substr(0, size_t(k))))) return false;
            if (k > 0) {
                any = true;
                broken = part[size_t(k) - 1] != '\n';
                if (!key.empty()) all.append(part, 0, size_t(k));
            }
        }
        if (const int e = reader.wait(); e < 0 || !any || broken) // it has crashed
            line.send((broken ? "\n" : "") + std::string("{\"error\":\"this file cannot be read\"}\n"));
        else if (!e && all.find("\"seen\":true") != all.npos && std::chrono::steady_clock::now() - start > std::chrono::seconds(1)) {
            std::string sure; // without what was only a quick look
            for (size_t a = 0, b; a < all.size(); a = b + 1) {
                b = all.find('\n', a);
                if (const std::string_view one = std::string_view(all).substr(a, b + 1 - a); one.find("\"rough\":true") == one.npos) sure += one;
            }
            Shelf::recognised(folder, key, std::string(r.get("x-user")), sure);
        }
        return false;
    }

    // A page of a PDF as a picture.
    bool sheet(const Request& r, bool keep) {
        if (house.reader.empty()) throw Refusal{501, "this program was built without a reader for documents"};
        const int number = std::atoi(std::string(r.get("x-page")).c_str());
        if (number < 1 || !r.file) throw Refusal{400, "which page?"};
        const std::string o = made(house.reader, {"--page", std::to_string(number)}, *r.file, SIGHT_LIMIT, [&] { return line.gone(); });
        if (o.compare(0, 2, "\xff\xd8")) throw Refusal{400, "this page cannot be shown"};
        return line.reply(200, "image/jpeg", o, keep);
    }

    // Of some words those that no dictionary of the system has.
    std::string unknown(const Json& j) {
        if (house.reader.empty()) throw Refusal{501, "this program was built without a reader for documents"};
        const Json *language = j.get("language"), *words = j.get("words");
        if (!language || language->type != Json::TEXT || language->text.empty() || language->text.size() > 3 || language->text.find_first_not_of("abcdefghijklmnopqrstuvwxyz") != std::string::npos)
            throw Refusal{400, "which language?"};
        if (!words || words->type != Json::LIST || words->list.size() > 20000) throw Refusal{400, "which words?"};
        Paper paper;
        std::string some = "\n";
        for (const Json& w : words->list) {
            if (w.type != Json::TEXT || w.text.empty() || w.text.size() > 200 || w.text.find_first_of("\r\n\t") != std::string::npos) throw Refusal{400, "these are no words"};
            some += w.text + "\n";
        }
        paper.add(some);
        const std::string all = made(house.reader, {"--words", language->text}, paper, 8 << 20, [&] { return line.gone(); });
        std::string o;
        for (size_t a = 0, b; a < all.size(); a = b + 1) { // a word in every line, and after tabs what is proposed in its place
            b = std::min(all.find('\n', a), all.size());
            std::string one;
            for (size_t c = a, d; c < b; c = d + 1) {
                d = std::min(all.find('\t', c), b);
                if (d > c) one += (one.empty() ? "" : ",") + quote(std::string_view(all).substr(c, d - c));
            }
            if (!one.empty()) o += (o.empty() ? "[" : ",[") + one + "]";
        }
        return "{\"unknown\":[" + o + "]}";
    }

    // Some pages of the document that is being read are needed before the others.
    void first(const Json& j) {
        const Json *name = j.get("read"), *pages = j.get("pages");
        if (!name || name->type != Json::TEXT || !pages || pages->type != Json::LIST || pages->list.size() > 1000) throw Refusal{400, "which pages?"};
        std::string wish;
        for (const Json& p : pages->list) {
            if (p.type != Json::NUMBER || !(p.number >= 1 && p.number < 1e6)) throw Refusal{400, "a page is a number"};
            wish += std::to_string(int(p.number)) + " ";
        }
        wish += "\n";
        std::lock_guard<std::mutex> g(house.now.lock);
        const auto to = house.now.wishes.find(name->text);
        if (to != house.now.wishes.end() && ::write(to->second, wish.data(), wish.size()) < 0) {} // it has ended
    }

    // A page of the internet, as it came, for somebody at this computer. The browser would not let our page have it.
    bool web(const Json& j, bool keep) {
        if (house.fixed) throw Refusal{403, "other computers can reach this server, so it does not go to others for them"};
        const Json *link = j.get("link"), *language = j.get("language");
        if (!link || link->type != Json::TEXT) throw Refusal{400, "which link?"};
        std::string speaks = language && language->type == Json::TEXT ? language->text : "en";
        if (speaks.empty() || speaks.size() > 40 || speaks.find_first_not_of("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-,;=. ") != speaks.npos)
            throw Refusal{400, "there is no such language"};
        Page p;
        try {
            p = page(link->text, speaks, 12 << 20, number(j, "seconds", 10, 1, 60), [&] { return !line.gone(); });
        } catch (const std::runtime_error& e) { throw Refusal{502, e.what()}; }
        if (!p.status) return false;
        const auto safe = [](std::string s) {
            std::replace_if(s.begin(), s.end(), [](char c) { return c < ' ' || c > '~'; }, ' ');
            return s.substr(0, 4000);
        };
        return line.reply(200, "application/octet-stream", p.content, keep,
                          "X-Status: " + std::to_string(p.status) + "\r\nX-Type: " + safe(p.type) + "\r\nX-Link: " + safe(p.link) + "\r\n");
    }

    // Does a model need this file? It can be a change of another one.
    bool uses(const std::string& model, const std::string& file) const {
        const std::string path = house.library.folder + "/" + file;
        if (model == path || !Thin::known(model.c_str())) return model == path;
        try {
            return Thin::base(model.c_str()) == path;
        } catch (const std::exception&) { return false; }
    }

    // Downloads, copies and what else happens to the files of the folder. Returns the name of one that has just come from elsewhere.
    std::string fetch(const Json& j) {
        if (house.fixed) throw Refusal{403, "other computers can reach this server, so its models are fixed"};
        const auto text = [&](const char* k) {
            const Json* v = j.get(k);
            if (v && v->type != Json::TEXT) throw Refusal{400, std::string(k) + " must be text"};
            return v ? v->text : std::string();
        };
        if (const std::string id = text("get"); !id.empty()) {
            const int64_t disk = int64_t(number(j, "disk", 0, 0, 1e13));
            const Offer* const o = house.library.find(id);
            Settings s = house.wanted();
            if (!o || !disk || disk >= o->bytes || !uses(s.model, o->file) || access(s.model.c_str(), F_OK))
                house.library.get(id, disk);
            else
                house.change(s, [&] { house.library.get(id, disk); }); // it is open, and will be another file
            return {};
        }
        if (const std::string path = text("add"); !path.empty()) return house.library.add(path);
        if (const std::string id = text("light"); !id.empty()) {
            Slim::Wish w;
            w.bytes = int64_t(number(j, "bytes", 0, 1, 1e13));
            if (!w.bytes) throw Refusal{400, "how many bytes?"};
            if (const Json* k = j.get("kinds"))
                for (const Json& x : k->list) {
                    const int n = x.type == Json::TEXT ? Kinds::find(x.text) : -1;
                    if (n < 0) throw Refusal{400, "there is no such kind of texts"};
                    w.kind[n] = 1;
                }
            // A complete file can stay open until the copy takes its place. What has arrived of a download leaves the disk
            // while the copy grows.
            const Offer* const o = house.library.find(id);
            Settings s = house.wanted();
            if (o && uses(s.model, o->file) && access(s.model.c_str(), F_OK)) {
                s.model.clear();
                s.skip = s.prefer = 0;
                house.change(s);
            }
            house.library.light(id, w);
            return {};
        }
        if (const std::string id = text("stop"); !id.empty()) return house.library.stop(id), "";
        const std::string file = text("remove");
        if (file.empty()) throw Refusal{400, "get, add, light, stop or remove?"};
        if (Settings s = house.wanted(); uses(s.model, file)) { // it is open
            s.model.clear();
            s.skip = s.prefer = 0;
            house.change(s);
        }
        house.library.remove(file);
        return {};
    }

    bool answer(Host& host, const Json& j, bool chat, bool keep) {
        zd_model* const m = host.model.get();
        Scheduler& scheduler = *host.scheduler;
        Options o = site.defaults;
        o.temperature = number(j, "temperature", o.temperature, 0, 2);
        o.top_p = number(j, "top_p", o.top_p, 0, 1);
        o.top_k = int(number(j, "top_k", o.top_k, 0, 1024));
        o.min_p = number(j, "min_p", o.min_p, 0, 1);
        const int most = scheduler.context();
        o.limit = int(number(j, "max_tokens", number(j, "max_completion_tokens", most, 0, 1e9), 0, 1e9));
        const Json* seed = j.get("seed");
        o.seed = seed ? uint64_t(int64_t(number(j, "seed", 0, -9e15, 9e15)))
                      : std::random_device{}() | uint64_t(std::random_device{}()) << 32;
        if (const Json* s = j.get("stop")) {
            if (s->type == Json::TEXT)
                o.stop = {s->text};
            else if (s->type == Json::LIST && s->list.size() <= 4)
                for (auto& x : s->list) {
                    if (x.type != Json::TEXT) throw Refusal{400, "stop must be text"};
                    o.stop.push_back(x.text);
                }
            else
                throw Refusal{400, "stop must be text or up to 4 texts"};
            for (auto& x : o.stop)
                if (x.size() > 256) throw Refusal{400, "a stop text is too long"};
        }
        if (number(j, "n", 1, 1, 1e9) != 1) throw Refusal{400, "only n = 1 is supported"};
        for (const char* k : {"tools", "functions", "logprobs", "response_format", "audio"})
            if (const Json* v = j.get(k);
                v && !(v->type == Json::BOOL && !v->yes) && !(v->type == Json::LIST && v->list.empty()))
                throw Refusal{400, std::string(k) + " is not supported"};
        const Json *so = j.get("stream_options"), *user = j.get("user"), *emoji = j.get("emoji"), *foreign = j.get("foreign"), *store = j.get("store");
        const auto yes = [](const Json* v) { return v && v->yes; };
        o.thoughts = int(number(j, "thinking_budget", o.thoughts, 0, 1e9));
        o.settle = yes(j.get("settle"));
        o.calm = yes(j.get("calm"));
        o.keep = !store || store->type != Json::BOOL || store->yes;
        o.always = !o.limit && store && store->type == Json::TEXT && store->text == "always";
        if (emoji && emoji->type == Json::BOOL) o.plain.pictures = !emoji->yes;
        o.plain.letters = foreign && foreign->type == Json::BOOL && !foreign->yes;
        o.plain.steady = number(j, "steady", 0, 0, 1);
        if (const Json* v = j.get("block_temperature")) {
            if (v->type != Json::MAP || v->keys.size() > 16) throw Refusal{400, "block_temperature must be a map of up to 16 names and numbers"};
            for (const std::string& name : v->keys) o.blocks.emplace_back(name, std::max(.01, number(*v, name.c_str(), 2, 0, 2))); // above 0, see Share::greedy
        }
        if (const Json* v = j.get("avoid"); v && v->type != Json::NONE) {
            if (v->type != Json::LIST || v->list.size() > 5000) throw Refusal{400, "avoid must be a list of up to 5000 words"};
            for (const Json& x : v->list) {
                if (x.type != Json::TEXT || x.text.empty() || x.text.size() > 64) throw Refusal{400, "avoid must be a list of words"};
                o.plain.words.push_back(x.text);
            }
            std::sort(o.plain.words.begin(), o.plain.words.end());
        }
        const bool stream = yes(j.get("stream")), usage = so && yes(so->get("include_usage")),
                   progress = so && yes(so->get("include_progress")), think = thinks(j);
        bool more = chat && yes(j.get("continue_final_message")); // the last message has no end yet
        std::vector<int64_t> prompt;
        if (chat) {
            const std::vector<Message> talk = conversation(host, j);
            more = more && (talk.back().role == "assistant" || !o.limit);
            if (more) o.plain.past = talk.back().text;
            for (const Message& x : talk)
                if (x.role != "assistant") o.plain.allow(x.text);
            prompt = settled(host, j, m->text.prompt(talk, think, more, brief(j)), o.calm || !o.limit);
        } else {
            const Json* p = j.get("prompt");
            if (!p || p->type != Json::TEXT || p->text.empty()) throw Refusal{400, "prompt must be text"};
            m->text.encode(p->text, false, prompt);
        }
        const int total = int(prompt.size());
        int64_t before[12], after[12];
        zd_stats(m, before);
        const int64_t moved = zd_moved(m);
        if (const int k = kind(j); k >= 0) zd_mode(m, k); // see /engine/mode
        const auto a = scheduler.ask(std::move(prompt), o, user && user->type == Json::TEXT ? user->text : "");

        const std::string id = (chat ? "chatcmpl-" : "cmpl-") + identity();

        struct Running {
            House& house;
            const std::string& id;
            Answer& x;

            ~Running() {
                x.cancel();
                house.known(id, nullptr);
            }
        } running{house, id, *a};

        house.known(id, a);
        const std::string kind = chat ? "chat.completion" : "text_completion",
                          top = "{\"id\":\"" + id + "\",\"object\":\"" + kind + (stream && chat ? ".chunk" : "") +
                                "\",\"created\":" + std::to_string(time(nullptr)) + ",\"model\":" + quote(host.name);
        const auto choice = [&](const std::string& body, const char* why) {
            return top + ",\"choices\":[{\"index\":0," + body +
                   ",\"logprobs\":null,\"finish_reason\":" + (why ? "\"" + std::string(why) + "\"" : "null") + "}]";
        };
        const auto count = [&] {
            const auto& n = a->numbers;
            zd_stats(m, after);
            char own[320];
            std::snprintf(own, sizeof own,
                          ",\"zerodram\":{\"first_ms\":%.1f,\"total_ms\":%.1f,\"passes\":%d,\"experts\":%lld,"
                          "\"experts_read\":%lld,\"bytes_read\":%lld,\"tries\":%d%s%s}",
                          n.first * 1e3, n.total * 1e3, n.passes, (long long)(after[8] - before[8]),
                          (long long)(after[9] - before[9]), (long long)(zd_moved(m) - moved), n.tries, n.settled ? ",\"settled\":true" : "", n.round ? ",\"round\":true" : "");
            return "\"usage\":{\"prompt_tokens\":" + std::to_string(n.prompt) +
                   ",\"completion_tokens\":" + std::to_string(n.written) +
                   ",\"total_tokens\":" + std::to_string(n.prompt + n.written) +
                   ",\"prompt_tokens_details\":{\"cached_tokens\":" + std::to_string(n.reused) + "}}" + own;
        };
        Thoughts divide(chat && m->text.thinks() && !more, m->text.inside(think));
        std::string text, fresh, thoughts;
        Answer::State state;
        bool open = false;
        const auto begin = [&] {
            open = true;
            return line.send(
                       "HTTP/1.1 200 OK\r\nContent-Type: text/event-stream\r\nCache-Control: "
                       "no-store\r\nX-Content-Type-Options: nosniff\r\nConnection: close\r\n\r\n") &&
                   (!chat ||
                    line.send("data: " + choice("\"delta\":{\"role\":\"assistant\",\"content\":\"\"}", nullptr) +
                              "}\n\n"));
        };
        const auto piece = [&](const char* key, const std::string& s, const char* why) {
            return line.send("data: " +
                             choice(chat ? "\"delta\":{" + (s.empty() ? "" : std::string("\"") + key + "\":" + quote(s)) + "}"
                                         : "\"text\":" + quote(s),
                                    why) +
                             "}\n\n");
        };
        int shown = -1;
        do {
            state = a->read(fresh, 200);
            if (line.gone()) return false;
            divide.add(fresh, state != Answer::OPEN, thoughts, text);
            fresh.clear();
            if (!stream || state == Answer::FAILED || (state == Answer::CANCELLED && !open)) continue;
            const int done = a->done();
            const bool news = progress && state == Answer::OPEN && done != shown && done < total;
            if (!open && (state != Answer::OPEN || news || !text.empty() || !thoughts.empty()) && !begin()) return false;
            if (news) {
                shown = done;
                if (!line.send("data: " + top + ",\"choices\":[],\"progress\":{\"done\":" + std::to_string(done) +
                               ",\"total\":" + std::to_string(total) + "}}\n\n"))
                    return false;
            }
            if (!thoughts.empty() && !piece("reasoning_content", thoughts, nullptr)) return false;
            if (!text.empty() && !piece("content", text, nullptr)) return false;
            thoughts.clear();
            text.clear();
        } while (state == Answer::OPEN);
        if (state == Answer::FAILED || state == Answer::CANCELLED) {
            const std::string e = problem(state == Answer::FAILED ? a->error : "the model was closed", 503);
            if (open)
                line.send("data: " + e + "\n\n");
            else
                line.reply(503, "application/json", e, false);
            return false;
        }
        const char* why = state == Answer::LENGTH ? "length" : "stop";
        if (stream) {
            piece("content", "", why);
            if (usage) line.send("data: " + top + ",\"choices\":[]," + count() + "}\n\n");
            line.send("data: [DONE]\n\n");
            return false;
        }
        return line.reply(200, "application/json",
                          choice(chat ? "\"message\":{\"role\":\"assistant\",\"content\":" + quote(text) +
                                            (thoughts.empty() ? "" : ",\"reasoning_content\":" + quote(thoughts)) + "}"
                                      : "\"text\":" + quote(text),
                                 why) +
                              "," + count() + "}",
                          keep);
    }

    House& house;
    const Site& site;
    Line& line;
};
} // namespace

void serve(std::unique_ptr<Host> host, const Settings& settings, const Site& site, Library& library, Update& update,
           const std::atomic<bool>& stop) {
    signal(SIGPIPE, SIG_IGN);
    addrinfo hint{}, *list = nullptr;
    hint.ai_socktype = SOCK_STREAM;
    hint.ai_flags = AI_PASSIVE | AI_NUMERICSERV;
    std::string at = site.host;
    if (at.size() > 2 && at[0] == '[') at = at.substr(1, at.size() - 2);
    need(!getaddrinfo(at.c_str(), std::to_string(site.port).c_str(), &hint, &list) && list, "unknown address");

    struct Free {
        addrinfo* p;

        ~Free() { freeaddrinfo(p); }
    } f{list};

    bool loop = true;
    for (auto* a = list; a; a = a->ai_next)
        loop &= a->ai_family == AF_INET
                    ? ntohl(reinterpret_cast<sockaddr_in*>(a->ai_addr)->sin_addr.s_addr) >> 24 == 127
                    : a->ai_family == AF_INET6 &&
                          IN6_IS_ADDR_LOOPBACK(&reinterpret_cast<sockaddr_in6*>(a->ai_addr)->sin6_addr);
    need(loop || !site.key.empty(), "an address that other computers can reach needs a key: set ZERODRAM_KEY");

    struct Door {
        int n;

        ~Door() {
            if (n >= 0) close(n);
        }
    } door{socket(list->ai_family, SOCK_STREAM, 0)};

    const int on = 1;
    need(door.n >= 0, "no socket");
    fcntl(door.n, F_SETFD, FD_CLOEXEC); // not for the programs that are started here
    setsockopt(door.n, SOL_SOCKET, SO_REUSEADDR, &on, sizeof on);
    need(!bind(door.n, list->ai_addr, list->ai_addrlen) && !listen(door.n, 64), "the address is in use or not allowed");
    if (!site.page.empty()) {
#if defined(__APPLE__)
        launch({"open", site.page});
#else
        launch({"xdg-open", site.page});
#endif
    }
    House house(std::move(host), settings, site, library, update, !loop);
#if defined(__APPLE__)
    if (!house.reader.empty()) launch({house.reader, "--ready"}); // so that nobody waits for its preparation, see reader.mm
#endif
    std::mutex lock;
    std::condition_variable empty;
    int open = 0;
    while (!stop) {
        pollfd p{door.n, POLLIN, 0};
        if (poll(&p, 1, 200) <= 0) continue;
#if defined(__linux__)
        const int c = accept4(door.n, nullptr, nullptr, SOCK_CLOEXEC);
#else
        const int c = accept(door.n, nullptr, nullptr);
#endif
        if (c < 0) continue;
        fcntl(c, F_SETFD, FD_CLOEXEC);
        setsockopt(c, IPPROTO_TCP, TCP_NODELAY, &on, sizeof on);
#if defined(SO_NOSIGPIPE)
        setsockopt(c, SOL_SOCKET, SO_NOSIGPIPE, &on, sizeof on);
#endif
        {
            std::lock_guard<std::mutex> g(lock);
            if (open >= site.connections) {
                Line l(c, stop);
                l.reply(503, "application/json", problem("too many connections", 503), false);
                continue;
            }
            open++;
        }
        try {
            std::thread([&, c] {
                {
                    Line l(c, stop);
                    try {
                        Desk(house, l).run();
                    } catch (...) {}
                }
                std::lock_guard<std::mutex> g(lock);
                open--;
                empty.notify_all();
            }).detach();
        } catch (...) {
            close(c);
            std::lock_guard<std::mutex> g(lock);
            open--;
        }
    }
    // Every connection looks at stop. Nobody new comes in: another program may want the address already.
    close(std::exchange(door.n, -1));
    std::unique_lock<std::mutex> g(lock);
    empty.wait(g, [&] { return !open; });
}
} // namespace zd
