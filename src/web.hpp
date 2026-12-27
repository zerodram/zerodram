// A page of the internet, for a question of somebody who has allowed that. The program curl gets it, as in pull.hpp.
#pragma once
#include <functional>
#include <string>

struct sockaddr;

namespace zd {
struct Page {
    int status = 0;      // what the server said last
    std::string link;    // where the page was found in the end
    std::string type;    // of its content, as the server names it
    std::string content; // as it came
};

// Can everybody reach this address? Those of the own computer, the own network and its router are not for a model: a page
// could have a link to them, or a redirection.
bool everybodys(const sockaddr* address);

// Only encrypted connections. No cookies, and nothing that tells who asks. most: bytes; what comes after them is left out.
// Throws std::invalid_argument for a link that is refused, and std::runtime_error if there is no answer.
Page page(std::string link, const std::string& language, size_t most, double seconds, const std::function<bool()>& go);
} // namespace zd
