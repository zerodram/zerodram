// The folder for what this program can make again: long texts that have been read, see shelf.hpp, which experts are used, see habits.hpp, and rough copies
// of token tables, see sift.hpp.
#pragma once
#include <cstdint>
#include <cstdlib>
#include <ctime>
#include <dirent.h>
#include <string>
#include <sys/stat.h>
#include <sys/time.h>
#include <unistd.h>

namespace zd {
struct Cache {
    // ZERODRAM_CACHE, or the usual one of the system. Empty: there is none.
    static std::string folder() {
#if defined(_WIN32)
        const std::string own = known_folder("ZERODRAM_CACHE", "");
        return own.empty() ? known_folder("LOCALAPPDATA", "/ZeroDRAM/readings") : own;
#else
        if (const char* own = std::getenv("ZERODRAM_CACHE"); own && *own) return own;
        const char* const home = std::getenv("HOME");
        if (!home || !*home) return "";
#if defined(__APPLE__)
        return std::string(home) + "/Library/Caches/ZeroDRAM/readings";
#else
        const char* const cache = std::getenv("XDG_CACHE_HOME");
        return (cache && *cache ? std::string(cache) : std::string(home) + "/.cache") + "/zerodram/readings";
#endif
#endif
    }

    // Where a file for the time that the program runs can lie.
    static std::string passing() {
#if defined(_WIN32)
        const std::string own = known_folder("TMPDIR", "");
        return own.empty() ? known_folder("TEMP", "") : own;
#else
        const char* const own = std::getenv("TMPDIR");
        return own && *own ? own : "/tmp";
#endif
    }

    // False: nobody can write there.
    static bool make(const std::string& path) {
        for (size_t at = 1; at != std::string::npos;) {
            at = path.find('/', at + 1);
            mkdir(path.substr(0, at).c_str(), 0700); // it may be there already
        }
        return !access(path.c_str(), W_OK);
    }

    // The path of a small file about a model that lies anywhere. name: of the model, wherever it lies. Empty: there is none.
    static std::string about(const std::string& name) {
        const std::string own = folder(), all = own + "/experts";
        return own.empty() || !make(all) ? "" : all + "/" + name;
    }

    // The start of such a name for the model with this digest.
    static std::string name(const uint8_t* digest) {
        std::string o;
        for (int i = 0; i < 32; i++) o += "0123456789abcdef"[digest[i / 2] >> (i % 2 ? 0 : 4) & 15];
        return o;
    }

    // Somebody uses this file. Others with the same ending, which nobody has used for three months, go away.
    static void used(const std::string& file) {
        const std::string all = file.substr(0, file.rfind('/') + 1), ending = file.substr(std::min(file.size(), all.size() + 32));
        utimes(file.c_str(), nullptr);
        DIR* const d = all.empty() || ending.empty() ? nullptr : opendir(all.c_str());
        while (const dirent* const e = d ? readdir(d) : nullptr) {
            const std::string other = e->d_name;
            struct stat s;
            if (other.size() == 32 + ending.size() && !other.compare(32, std::string::npos, ending) && !stat((all + other).c_str(), &s) &&
                s.st_mtime < std::time(nullptr) - 90 * 24 * 3600)
                unlink((all + other).c_str());
        }
        if (d) closedir(d);
    }
};
} // namespace zd
