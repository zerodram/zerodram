// See web.hpp.
#include "web.hpp"
#include "child.hpp"
#include <algorithm>
#include <chrono>
#include <cstdint>
#include <cstring>
#include <memory>
#include <netdb.h>
#include <netinet/in.h>
#include <arpa/inet.h>
#include <stdexcept>
#include <sys/socket.h>
#include <vector>

namespace zd {
namespace {
bool ours(uint32_t a) { // the first bits of the networks that do not belong to the internet
    struct Net { uint32_t from; int bits; };
    static constexpr Net NET[] = {{0x00000000, 8}, {0x0a000000, 8}, {0x64400000, 10}, {0x7f000000, 8}, {0xa9fe0000, 16}, {0xac100000, 12},
                                  {0xc0000000, 24}, {0xc0000200, 24}, {0xc0a80000, 16}, {0xc6336400, 24}, {0xcb007100, 24}, {0xe0000000, 3}};
    return std::any_of(std::begin(NET), std::end(NET), [&](Net n) { return (a ^ n.from) >> (32 - n.bits) == 0; });
}

std::string lower(std::string s) {
    for (char& c : s) c = c >= 'A' && c <= 'Z' ? char(c + 32) : c;
    return s;
}

struct Link {
    std::string host, rest; // without its fragment
    std::string whole() const { return "https://" + host + rest; }
};

Link cut(const std::string& s) {
    const std::string head = lower(s.substr(0, 8));
    const size_t from = head == "https://" ? 8 : !head.compare(0, 7, "http://") ? 7 : 0; // almost all of them have both
    if (!from || s.size() > 4000) throw std::invalid_argument("this is not a link to a page");
    if (std::any_of(s.begin(), s.end(), [](char c) { return c <= ' ' || c == 127 || c == '\\' || static_cast<unsigned char>(c) > 127; }))
        throw std::invalid_argument("this link has characters that it cannot have");
    const size_t end = std::min(s.find_first_of("/?#", from), s.size());
    Link l{lower(s.substr(from, end - from)), s.substr(end, s.find('#') - end)};
    if (l.rest.empty() || l.rest[0] != '/') l.rest = "/" + l.rest;
    if (const size_t c = l.host.find(':'); c != l.host.npos && (l.host.substr(c) == ":443" || l.host.substr(c) == ":80")) l.host.resize(c);
    if (l.host.empty() || l.host.size() > 253 || l.host.find('.') == l.host.npos || l.host.find_first_not_of("abcdefghijklmnopqrstuvwxyz0123456789-._") != l.host.npos)
        throw std::invalid_argument("this link leads to no website");
    // A number can be written in many ways, and curl could take one for another address than we do.
    const std::string last = l.host.substr(l.host.rfind('.') + 1);
    if (last.find_first_not_of("0123456789") == last.npos || !last.compare(0, 2, "0x")) {
        in_addr a;
        char name[INET_ADDRSTRLEN];
        if (inet_pton(AF_INET, l.host.c_str(), &a) != 1 || !inet_ntop(AF_INET, &a, name, sizeof name) || l.host != name)
            throw std::invalid_argument("this link leads to no website");
    }
    return l;
}

// Where a redirection leads to.
std::string next(const Link& from, const std::string& to) {
    if (to.find("://") != to.npos && to.find("://") < to.find_first_of("/?#")) return to;
    if (!to.compare(0, 2, "//")) return "https:" + to;
    if (to[0] == '/') return "https://" + from.host + to;
    const std::string path = from.rest.substr(0, from.rest.find('?'));
    return "https://" + from.host + (to[0] == '?' ? path : path.substr(0, path.rfind('/') + 1)) + to;
}

// An address of this website, which curl then has to use. So nobody can name another one in between.
std::string address(const std::string& host) {
    addrinfo want{}, *all = nullptr;
    want.ai_socktype = SOCK_STREAM;
    want.ai_flags = AI_ADDRCONFIG;
    if (const int e = getaddrinfo(host.c_str(), "443", &want, &all)) throw std::runtime_error(host + ": " + gai_strerror(e));
    const std::unique_ptr<addrinfo, void (*)(addrinfo*)> hold(all, freeaddrinfo);
    std::string list;
    for (const addrinfo* a = all; a; a = a->ai_next) {
        if (!everybodys(a->ai_addr)) throw std::invalid_argument("this link leads into the own network");
        char name[256];
        if (getnameinfo(a->ai_addr, a->ai_addrlen, name, sizeof name, nullptr, 0, NI_NUMERICHOST)) continue;
        list += (list.empty() ? "" : ",") + (std::strchr(name, ':') ? "[" + std::string(name) + "]" : std::string(name));
    }
    if (list.empty()) throw std::runtime_error(host + " has no address");
    return list;
}

std::string line(const std::string& head, const char* name) { // of the head of an answer
    const std::string all = lower(head), key = std::string("\r\n") + name + ":";
    const size_t i = all.rfind(key);
    if (i == all.npos) return "";
    size_t a = i + key.size(), b = head.find("\r\n", a);
    if (b == head.npos) b = head.size();
    while (a < b && (head[a] == ' ' || head[a] == '\t')) a++;
    while (b > a && (head[b - 1] == ' ' || head[b - 1] == '\t')) b--;
    return head.substr(a, b - a);
}
} // namespace

bool everybodys(const sockaddr* address) {
    if (address->sa_family == AF_INET) {
        sockaddr_in a;
        std::memcpy(&a, address, sizeof a);
        return !ours(ntohl(a.sin_addr.s_addr));
    }
    if (address->sa_family != AF_INET6) return false;
    sockaddr_in6 a;
    std::memcpy(&a, address, sizeof a);
    const uint8_t* const b = a.sin6_addr.s6_addr;
    const auto four = [&] { return uint32_t(b[12]) << 24 | uint32_t(b[13]) << 16 | uint32_t(b[14]) << 8 | b[15]; };
    static constexpr uint8_t MAPPED[12] = {0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0xff, 0xff}, BEHIND[12] = {0, 0x64, 0xff, 0x9b};
    if (!std::memcmp(b, MAPPED, 12) || !std::memcmp(b, BEHIND, 12)) return !ours(four()); // an old address in a new one
    const bool other = b[0] == 0x20 && ((b[1] == 1 && b[2] == 0 && b[3] == 0) || (b[1] == 1 && b[2] == 0x0d && b[3] == 0xb8) || b[1] == 2); // these can stand for any
    return (b[0] & 0xe0) == 0x20 && !other;
}

Page page(std::string link, const std::string& language, size_t most, double seconds, const std::function<bool()>& go) {
    using Clock = std::chrono::steady_clock;
    const auto start = Clock::now();
    const auto left = [&] { return seconds - std::chrono::duration<double>(Clock::now() - start).count(); };
    std::vector<char> block(64 << 10);
    for (int hops = 0; hops < 8; hops++) {
        const Link l = cut(link);
        const std::string where = address(l.host);
        if (left() < .1) throw std::runtime_error("no answer in time");
        char time[32];
        std::snprintf(time, sizeof time, "%.1f", left());
        Child curl({"curl", "-q", "--silent", "--show-error", "--include", "--suppress-connect-headers", "--compressed", "--connect-timeout", time, "--max-time", time,
                    "--proto", "=https", "--resolve", l.host + ":443:" + where, "--user-agent", "LocalAssistant/1.0", "--header",
                    "Accept: text/html,application/xhtml+xml,application/json;q=.9,text/plain;q=.9,application/pdf;q=.8,*/*;q=.1", "--header",
                    "Accept-Language: " + language, "--output", "-", "--url", l.whole()});
        Page p;
        std::string head;
        bool body = false, ended = false;
        while (p.content.size() < most) {
            if (!go()) return {};
            const ssize_t k = curl.read(block.data(), block.size(), .1);
            if (k < 0 && left() > -1) continue;
            if (k <= 0) {
                ended = !k;
                break;
            }
            if (body) {
                p.content.append(block.data(), size_t(k));
                continue;
            }
            head.append(block.data(), size_t(k));
            for (size_t stop; !body && (stop = head.find("\r\n\r\n")) != head.npos;) {
                p.status = head.size() > 12 && !head.compare(0, 5, "HTTP/") ? std::atoi(head.c_str() + head.find(' ')) : 0;
                body = p.status >= 200;
                if (body) p.content = head.substr(stop + 4);
                head.erase(body ? stop : 0, body ? head.npos : stop + 4); // or it is only a message that there will be an answer
            }
            if (!body && head.size() > 1 << 18) throw std::runtime_error("this is not a website");
        }
        const int result = ended ? curl.wait() : (curl.stop(), 0);
        if (!body) {
            std::string why = curl.words.substr(0, curl.words.find('\n'));
            if (!why.compare(0, 6, "curl: ")) why.erase(0, 6);
            throw std::runtime_error(l.host + ": " + (why.empty() || !result ? "no answer" : why));
        }
        if (const std::string to = line(head, "location"); p.status >= 300 && p.status < 400 && !to.empty()) {
            link = next(l, to);
            continue;
        }
        p.link = l.whole();
        p.type = line(head, "content-type");
        if (p.content.size() > most) p.content.resize(most);
        return p;
    }
    throw std::runtime_error("the link leads in a circle");
}
} // namespace zd
