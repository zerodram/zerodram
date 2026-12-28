// Pictures from files.
#pragma once
#include <cstdint>
#include <functional>
#include <string>
#include <string_view>
#include <vector>

namespace zd {
struct Pixels {
    int height = 0, width = 0;
    std::vector<uint8_t> rgb; // [height][width][3]
};

// A temporary file without a name.
struct Paper {
    int n = -1;

    Paper();
    ~Paper();
    Paper(const Paper&) = delete;
    Paper& operator=(const Paper&) = delete;

    void add(std::string_view);
};

// What the program zerodram-reader makes of a file, at most so many bytes. how: --page 3, for example. Throws std::invalid_argument
// with its reason if it refuses the file.
std::string made(const std::string& reader, const std::vector<std::string>& how, const Paper& file, size_t most, const std::function<bool()>& stop = {});
// The pixels of a picture whose file is in memory. The format PPM (P6 with 255 steps) is read here. The program zerodram-reader, if there is one,
// reads all others, and makes the large ones smaller. Throws std::invalid_argument if it is no picture.
Pixels pixels(std::string_view file, const std::string& reader, const std::function<bool()>& stop = {});
// The reader beside this program, "" if there is none.
std::string reader_program();
} // namespace zd
