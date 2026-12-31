// zerodram-reader for Windows: the text of a document or a picture, with what Windows 10 and 11 bring along: the drawing of PDF pages, the
// decoders for pictures, the recognition of text, and the library that opens archives for their program tar. See ../reader.mm for what goes in
// and out. Two things differ. Every page of a PDF is recognised, because Windows draws PDF files but does not tell their text. And what stands
// there as file 3 is here a handle, whose number is the second argument.
#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#include <windows.h>
#include <unknwn.h>
#include <objidl.h>
#include <spellcheck.h>
#include <winrt/Windows.Data.Pdf.h>
#include <winrt/Windows.Foundation.Collections.h>
#include <winrt/Windows.Foundation.h>
#include <winrt/Windows.Globalization.h>
#include <winrt/Windows.Graphics.Imaging.h>
#include <winrt/Windows.Media.Ocr.h>
#include <winrt/Windows.Storage.Streams.h>
#include <algorithm>
#include <atomic>
#include <cmath>
#include <cstdint>
#include <cstdlib>
#include <cstring>
#include <deque>
#include <mutex>
#include <numeric>
#include <string>
#include <string_view>
#include <thread>
#include <vector>

namespace {
using winrt::Windows::Data::Pdf::PdfDocument;
using winrt::Windows::Media::Ocr::OcrEngine;
using winrt::Windows::Storage::Streams::Buffer;
using winrt::Windows::Storage::Streams::InMemoryRandomAccessStream;
using namespace winrt::Windows::Graphics::Imaging;

constexpr uint32_t PAGES = 2000;
constexpr double SIDE = 2000;       // longest side in pixels of a page that is recognised
constexpr size_t CREW = 3;          // pages at the same time
constexpr size_t LARGE = 64 << 20;  // a file of more bytes is not opened by several threads
constexpr const char* DUMB = "Windows has no text recognition for your languages. Its settings can add it: Time and language, Language, Optional features";

std::mutex voice;

void put(std::string_view s) {
    const std::lock_guard<std::mutex> g(voice);
    while (!s.empty()) {
        DWORD k = 0;
        if (!WriteFile(GetStdHandle(STD_OUTPUT_HANDLE), s.data(), DWORD(std::min<size_t>(s.size(), 1 << 20)), &k, nullptr)) ExitProcess(1); // nobody listens
        s.remove_prefix(k);
    }
}

int refuse(const std::string& why) {
    put("{\"error\":\"" + why + "\"}\n");
    return 1;
}

std::string quoted(std::wstring_view s) {
    std::string o = "\"";
    for (const char c : winrt::to_string(s)) {
        if (c == '\n' || c == '\t') {
            o += c == '\n' ? "\\n" : "\\t";
            continue;
        }
        if (c == '"' || c == '\\') o += '\\';
        o += c >= 0 && c < ' ' ? ' ' : c;
    }
    return o + '"';
}

void say(size_t page, size_t pages, std::wstring_view text) {
    put("{\"page\":" + std::to_string(page) + ",\"pages\":" + std::to_string(pages) + ",\"seen\":true,\"text\":" + quoted(text) + "}\n");
}

Buffer room(const void* p, size_t n) {
    const Buffer b{uint32_t(n)};
    memcpy(b.data(), p, n);
    b.Length(uint32_t(n));
    return b;
}

InMemoryRandomAccessStream stream(const uint8_t* p, size_t n) {
    const InMemoryRandomAccessStream s;
    s.WriteAsync(room(p, n)).get();
    s.Seek(0);
    return s;
}

struct Image {
    uint32_t wide = 0, high = 0;
    std::vector<uint8_t> v; // blue, green, red, and one byte for nothing
};

// Upright, on white, with the colours of a screen.
Image opened(const IBitmapFrame& f, double by) {
    BitmapTransform t;
    t.ScaledWidth(std::max(1u, uint32_t(f.PixelWidth() * by)));
    t.ScaledHeight(std::max(1u, uint32_t(f.PixelHeight() * by)));
    t.InterpolationMode(BitmapInterpolationMode::Fant);
    const winrt::com_array<uint8_t> a = f.GetPixelDataAsync(BitmapPixelFormat::Bgra8, BitmapAlphaMode::Straight, t, ExifOrientationMode::RespectExifOrientation,
                                                            ColorManagementMode::ColorManageToSRgb).get().DetachPixelData();
    Image o{t.ScaledWidth(), t.ScaledHeight(), {}};
    if (f.PixelWidth() != f.PixelHeight() && f.OrientedPixelWidth() == f.PixelHeight()) std::swap(o.wide, o.high); // the camera lay on its side
    o.v.resize(a.size());
    for (uint32_t i = 0; i < a.size(); i += 4)
        for (uint32_t c = 0; c < 3; c++) o.v[i + c] = uint8_t((a[i + c] * a[i + 3] + 255 * (255 - a[i + 3]) + 127) / 255);
    if (o.v.size() != size_t(4) * o.wide * o.high) throw winrt::hresult_error(E_FAIL);
    return o;
}

// So that its longest side is at most this.
Image opened(const IBitmapFrame& f, int side) {
    return opened(f, std::min(1., double(std::min<uint32_t>(uint32_t(side), OcrEngine::MaxImageDimension())) / std::max({1u, f.PixelWidth(), f.PixelHeight()})));
}

// For the languages of the user, or for any that is there. Every thread needs its own.
OcrEngine expert() {
    OcrEngine e = OcrEngine::TryCreateFromUserProfileLanguages();
    if (!e)
        for (const auto& l : OcrEngine::AvailableRecognizerLanguages())
            if ((e = OcrEngine::TryCreateFromLanguage(l))) break;
    return e;
}

// What is written in a picture, line by line, with an empty line where there is a gap.
std::wstring look(const OcrEngine& e, const Image& i) {
    std::wstring o;
    if (std::min(i.wide, i.high) < 40) return o; // an icon. The recognition refuses it
    const auto found = e.RecognizeAsync(SoftwareBitmap::CreateCopyFromBuffer(room(i.v.data(), i.v.size()), BitmapPixelFormat::Bgra8, int(i.wide), int(i.high))).get();
    const auto apart = [](std::wstring_view a, std::wstring_view b) { return a.back() < 0x2e80 || b.front() < 0x2e80; }; // Chinese and Japanese need no spaces
    double middle = 0, high = 0;
    for (const auto& line : found.Lines()) {
        std::wstring s;
        double top = 1e9, end = 0;
        for (const auto& word : line.Words()) {
            const auto b = word.BoundingRect();
            const winrt::hstring t = word.Text();
            if (t.empty()) continue;
            if (!s.empty() && apart(s, t)) s += L' ';
            s += t;
            top = std::min<double>(top, b.Y);
            end = std::max<double>(end, b.Y + b.Height);
        }
        if (s.empty()) continue;
        const double here = (top + end) / 2, tall = std::max(high, end - top), down = here - middle;
        if (!o.empty()) o += std::abs(down) < .5 * tall ? L"\t" : down > 2.2 * tall || down < 0 ? L"\n\n" : L"\n"; // a tab: the same line of the page, such as the cells of a table
        o += s;
        middle = here;
        high = end - top;
    }
    return o;
}

// A page of a PDF, as a file in this format.
InMemoryRandomAccessStream drawn(const PdfDocument& d, uint32_t i, double by(double wide, double high), winrt::guid format) {
    const auto page = d.GetPage(i);
    const auto size = page.Size();
    const double wide = std::max(1.f, size.Width), high = std::max(1.f, size.Height), scale = by(wide, high);
    const winrt::Windows::Data::Pdf::PdfPageRenderOptions how;
    how.DestinationWidth(uint32_t(std::ceil(wide * scale)));
    how.DestinationHeight(uint32_t(std::ceil(high * scale)));
    how.BitmapEncoderId(format);
    const InMemoryRandomAccessStream to;
    page.RenderToStreamAsync(to, how).get();
    to.Seek(0);
    return to;
}

PdfDocument document(const uint8_t* p, size_t n) { return PdfDocument::LoadFromStreamAsync(stream(p, n)).get(); }

int problem(const winrt::hresult_error& e) {
    return refuse(e.code() == HRESULT_FROM_WIN32(ERROR_WRONG_PASSWORD) ? "this PDF asks for a password" : "this PDF is damaged");
}

// wishes: the numbers of pages that somebody waits for come from there, in lines.
int pdf(const uint8_t* p, size_t n, HANDLE wishes) {
    PdfDocument d{nullptr};
    try {
        d = document(p, n);
    } catch (const winrt::hresult_error& e) {
        return problem(e);
    }
    const uint32_t pages = std::min(d.PageCount(), PAGES);
    if (!pages) return refuse("this PDF has no pages");
    if (!expert()) return refuse(DUMB);
    std::mutex lock;
    std::deque<uint32_t> left(pages);
    std::iota(left.begin(), left.end(), 0u);
    const auto work = [&](const PdfDocument& own) {
        const OcrEngine e = expert();
        for (;;) {
            uint32_t i;
            {
                const std::lock_guard<std::mutex> g(lock);
                if (left.empty()) return;
                i = left.front();
                left.pop_front();
            }
            std::wstring s;
            try {
                const auto side = [](double wide, double high) { return SIDE / std::max(wide, high); };
                s = look(e, opened(BitmapDecoder::CreateAsync(drawn(own, i, side, BitmapEncoder::BmpEncoderId())).get(), int(SIDE)));
            } catch (const winrt::hresult_error&) {} // this one cannot be drawn
            say(i + 1, pages, s);
        }
    };
    if (wishes) std::thread([&] {
        std::string line;
        char part[4096];
        for (DWORD k; ReadFile(wishes, part, sizeof part, &k, nullptr);) {
            line.append(part, k);
            for (size_t end; (end = line.find('\n')) != line.npos; line.erase(0, end + 1)) {
                std::vector<uint32_t> wanted;
                char* rest;
                for (const char* s = line.c_str(); s < line.c_str() + end; s = rest) {
                    const unsigned long page = strtoul(s, &rest, 10);
                    if (rest == s) break;
                    wanted.push_back(uint32_t(page) - 1);
                }
                const std::lock_guard<std::mutex> g(lock);
                std::stable_partition(left.begin(), left.end(), [&](uint32_t i) { return std::find(wanted.begin(), wanted.end(), i) != wanted.end(); });
            }
        }
    }).detach(); // it waits there until this program ends
    std::vector<std::thread> crew;
    while (n < LARGE && crew.size() + 1 < std::min<size_t>(CREW, pages)) crew.emplace_back([&] {
        try {
            winrt::init_apartment();
            work(document(p, n));
        } catch (const winrt::hresult_error&) {} // the others do it
    });
    work(d);
    for (std::thread& t : crew) t.join();
    return 0;
}

// One page as a picture (JPEG), for a model that sees.
int sheet(const uint8_t* p, size_t n, double number) try {
    const PdfDocument d = document(p, n);
    if (number > d.PageCount()) return refuse("this PDF has no such page");
    const auto by = [](double wide, double high) { return std::sqrt(1.6e6 / (wide * high)); };
    const InMemoryRandomAccessStream s = drawn(d, uint32_t(number) - 1, by, BitmapEncoder::JpegEncoderId());
    const Buffer b{uint32_t(s.Size())};
    const auto got = s.ReadAsync(b, b.Capacity(), winrt::Windows::Storage::Streams::InputStreamOptions::None).get();
    put({reinterpret_cast<const char*>(got.data()), got.Length()});
    return 0;
} catch (const winrt::hresult_error& e) {
    return problem(e);
}

int pixels(const uint8_t* p, size_t n, double most) try {
    const BitmapDecoder d = BitmapDecoder::CreateAsync(stream(p, n)).get();
    const Image i = opened(d, std::min(1., std::sqrt(most / (double(d.PixelWidth()) * d.PixelHeight()))));
    std::string o = "P6\n" + std::to_string(i.wide) + " " + std::to_string(i.high) + "\n255\n";
    for (size_t k = 0; k < i.v.size(); k += 4)
        for (const size_t c : {2, 1, 0}) o += char(i.v[k + c]);
    put(o);
    return 0;
} catch (const winrt::hresult_error&) {
    return refuse("this picture cannot be read");
}

int picture(const uint8_t* p, size_t n) try {
    const BitmapDecoder d = BitmapDecoder::CreateAsync(stream(p, n)).get();
    const uint32_t pages = d.DecoderInformation().CodecId() == BitmapDecoder::TiffDecoderId() ? std::min(d.FrameCount(), PAGES) : 1; // in other files these are smaller versions, or a film
    const OcrEngine e = expert();
    if (!e) return refuse(DUMB);
    for (uint32_t i = 0; i < pages; i++) say(i + 1, pages, look(e, opened(d.GetFrameAsync(i).get(), 4000)));
    return 0;
} catch (const winrt::hresult_error&) {
    return refuse("this picture cannot be read");
}

// Pictures one behind the other, and before them a line with their sizes.
int album(const uint8_t* p, size_t n) {
    std::vector<std::pair<size_t, size_t>> part; // where it begins, bytes
    const char *const all = reinterpret_cast<const char*>(p), *const end = static_cast<const char*>(memchr(all, '\n', std::min<size_t>(n, 65536)));
    size_t at = end ? size_t(end + 1 - all) : 0;
    const std::string sizes(all, at);
    for (const char* s = sizes.c_str(); *s && *s != '\n';) {
        char* next;
        const size_t size = strtoul(s, &next, 10);
        if (next == s || size > n - at) return refuse("this file cannot be read");
        part.emplace_back(at, size);
        at += size;
        s = next;
    }
    if (part.empty() || at != n) return refuse("this file cannot be read");
    if (!expert()) return refuse(DUMB);
    std::atomic<size_t> next{0};
    std::vector<std::thread> crew;
    while (crew.size() < CREW) crew.emplace_back([&] {
        winrt::init_apartment();
        const OcrEngine e = expert();
        for (size_t i; (i = next++) < part.size();) {
            std::wstring s;
            try {
                if (part[i].second) s = look(e, opened(BitmapDecoder::CreateAsync(stream(p + part[i].first, part[i].second)).get(), 2600));
            } catch (const winrt::hresult_error&) {}
            say(i + 1, part.size(), s);
        }
    });
    for (std::thread& t : crew) t.join();
    return 0;
}

std::string base64(std::string_view s) {
    static constexpr char OF[] = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
    std::string o;
    o.reserve((s.size() + 2) / 3 * 4);
    for (size_t i = 0; i < s.size(); i += 3) {
        uint32_t v = 0;
        for (size_t k = 0; k < 3; k++) v = v << 8 | (i + k < s.size() ? uint8_t(s[i + k]) : 0);
        for (size_t k = 0; k < 4; k++) o += i + k <= s.size() ? OF[v >> (18 - 6 * k) & 63] : '=';
    }
    return o;
}

// The files in an archive, one line for each. The page opens the common kinds itself, see ../page.inc.
int unpack(const uint8_t* p, size_t n, std::string name) {
    constexpr int64_t MOST = 100 << 20, ALL = 400 << 20; // bytes of one file, and of all of them. Of larger ones only the name is said
    constexpr int RAW = 0x90000;
    const HMODULE lib = LoadLibraryExW(L"archiveint.dll", nullptr, LOAD_LIBRARY_SEARCH_SYSTEM32); // libarchive, in Windows since 2018
    struct Archive;
    struct Entry;
    const auto call = [&](auto* type, const char* of) { return reinterpret_cast<decltype(type)>(reinterpret_cast<void*>(lib ? GetProcAddress(lib, of) : nullptr)); };
    const auto make = call(static_cast<Archive* (*)()>(nullptr), "archive_read_new");
    const auto open = call(static_cast<int (*)(Archive*, const void*, size_t)>(nullptr), "archive_read_open_memory");
    const auto step = call(static_cast<int (*)(Archive*, Entry**)>(nullptr), "archive_read_next_header");
    const auto data = call(static_cast<intptr_t (*)(Archive*, void*, size_t)>(nullptr), "archive_read_data");
    const auto format = call(static_cast<int (*)(Archive*)>(nullptr), "archive_format");
    const auto path = call(static_cast<const wchar_t* (*)(Entry*)>(nullptr), "archive_entry_pathname_w");
    const auto kind = call(static_cast<unsigned short (*)(Entry*)>(nullptr), "archive_entry_filetype");
    if (!make || !open || !step || !data || !format || !path || !kind) return refuse("this version of Windows cannot open such archives");
    Archive* const a = make();
    for (const char* const can : {"filter_gzip", "filter_bzip2", "filter_xz", "filter_lzma", "filter_zstd", "filter_lz4", "format_zip", "format_7zip", "format_rar", "format_rar5",
                                  "format_tar", "format_cab", "format_raw"}) // the last one: a single file that is only compressed
        if (const auto f = call(static_cast<int (*)(Archive*)>(nullptr), ("archive_read_support_" + std::string(can)).c_str())) f(a);
    if (open(a, p, n)) return refuse("this archive cannot be opened");
    int64_t all = 0;
    int count = 0;
    std::string block(1 << 16, '\0');
    for (Entry* e; count < 20000;) {
        if (const int r = step(a, &e); r == 1 || r < -20) break; // the end, or damaged
        if ((kind(e) & 0170000) != 0100000) continue;
        const wchar_t* const w = path(e);
        const std::string called = format(a) == RAW ? name.substr(0, name.rfind('.')) : w ? winrt::to_string(w) : "";
        std::string content;
        bool whole = true;
        for (intptr_t k; whole && (k = data(a, block.data(), block.size())) != 0;) {
            whole = k > 0 && int64_t(content.size()) + k <= MOST && all + int64_t(content.size()) + k <= ALL;
            if (whole) content.append(block, 0, size_t(k));
        }
        if (called.empty()) continue;
        count++;
        all += whole ? int64_t(content.size()) : 0;
        put("{\"name\":" + quoted(winrt::to_hstring(called)) + ",\"size\":" + std::to_string(content.size()) + (whole ? ",\"bytes\":\"" + base64(content) + "\"" : "") + "}\n");
    }
    return count ? 0 : refuse("this archive cannot be opened");
}

// A file may come from anywhere. A program with little trust cannot change anything that belongs to the user.
void humble() {
    HANDLE token;
    if (!OpenProcessToken(GetCurrentProcess(), TOKEN_ADJUST_DEFAULT | TOKEN_QUERY, &token)) return;
    SID_IDENTIFIER_AUTHORITY label = SECURITY_MANDATORY_LABEL_AUTHORITY;
    PSID low = nullptr;
    if (AllocateAndInitializeSid(&label, 1, SECURITY_MANDATORY_LOW_RID, 0, 0, 0, 0, 0, 0, 0, &low)) {
        TOKEN_MANDATORY_LABEL to{{low, SE_GROUP_INTEGRITY}};
        SetTokenInformation(token, TokenIntegrityLevel, &to, DWORD(sizeof to + GetLengthSid(low)));
        FreeSid(low);
    }
    CloseHandle(token);
}

// Of these words, one in a line, those that the spelling checker of Windows does not know, and what it proposes. It has the languages that the user has added.
int unknown(const uint8_t* p, size_t n, const std::string& language) {
    winrt::com_ptr<ISpellCheckerFactory> all;
    winrt::com_ptr<IEnumString> list;
    winrt::com_ptr<ISpellChecker> one;
    if (SUCCEEDED(CoCreateInstance(__uuidof(SpellCheckerFactory), nullptr, CLSCTX_INPROC_SERVER, __uuidof(ISpellCheckerFactory), all.put_void())) && SUCCEEDED(all->get_SupportedLanguages(list.put())))
        for (LPOLESTR name; !one && list->Next(1, &name, nullptr) == S_OK; CoTaskMemFree(name)) // it-IT, de-DE, ...
            if (winrt::to_string(name).substr(0, language.size() + 1) == language + "-") all->CreateSpellChecker(name, one.put());
    if (!one) return refuse("there is no dictionary of this language");
    std::string bad;
    const std::string_view text(reinterpret_cast<const char*>(p), n);
    for (size_t a = 0, b; a < text.size(); a = b + 1) {
        b = std::min(text.find('\n', a), text.size());
        const std::string word(text.substr(a, b - a));
        winrt::com_ptr<IEnumSpellingError> errors;
        winrt::com_ptr<ISpellingError> error;
        if (word.empty() || FAILED(one->Check(winrt::to_hstring(word).c_str(), errors.put())) || errors->Next(error.put()) != S_OK) continue;
        bad += word;
        winrt::com_ptr<IEnumString> others;
        if (SUCCEEDED(one->Suggest(winrt::to_hstring(word).c_str(), others.put()))) {
            LPOLESTR other;
            for (int i = 0; i < 5 && others->Next(1, &other, nullptr) == S_OK; i++) {
                bad += "\t" + winrt::to_string(other);
                CoTaskMemFree(other);
            }
        }
        bad += "\n";
    }
    put(bad);
    return 0;
}

int answer(int n, char** v) {
    const std::string what = n > 1 ? v[1] : "";
    const bool page = n == 3 && what == "--page", dots = n == 3 && what == "--pixels";
    if (what.empty() || ((page || dots) && atof(v[2]) < 1)) {
        fputs("zerodram-reader NAME < FILE\n", stderr);
        return 2;
    }
    if (what == "--ready") return 0; // there is nothing to prepare
    const HANDLE file = GetStdHandle(STD_INPUT_HANDLE);
    LARGE_INTEGER size{};
    if (!GetFileSizeEx(file, &size) || size.QuadPart <= 0) return refuse("the file is empty");
    const HANDLE map = CreateFileMappingW(file, nullptr, PAGE_READONLY, 0, 0, nullptr);
    const uint8_t* const p = map ? static_cast<const uint8_t*>(MapViewOfFile(map, FILE_MAP_READ, 0, 0, 0)) : nullptr;
    const size_t bytes = size_t(size.QuadPart);
    if (!p || bytes > 1u << 30) return refuse("the file cannot be read");
    humble();
    winrt::init_apartment();
    if (n == 3 && what == "--words") return unknown(p, bytes, v[2]);
    if (dots) return pixels(p, bytes, atof(v[2]));
    if (page) return sheet(p, bytes, std::floor(atof(v[2])));
    const auto begins = [&](std::string_view with) { return bytes >= with.size() && !memcmp(p, with.data(), with.size()); };
    const std::string name = what.substr(what.rfind('/') + 1);
    std::string ending = name.substr(std::min(name.size(), name.rfind('.')));
    for (char& c : ending) c |= c >= 'A' && c <= 'Z' ? 32 : 0;
    if (begins("%PDF") || ending == ".pdf") return pdf(p, bytes, n > 2 ? HANDLE(uintptr_t(strtoull(v[2], nullptr, 10))) : nullptr);
    for (const std::string_view x : {"Rar!\x1a\x07", "7z\xbc\xaf\x27\x1c", "\xfd" "7zXZ", "BZh", "\x28\xb5\x2f\xfd", "\x04\x22\x4d\x18", "MSCF", "PK\x03\x04", "\x1f\x8b"})
        if (begins(x)) return unpack(p, bytes, name);
    return ending == ".pictures" ? album(p, bytes) : picture(p, bytes);
}
} // namespace

int main(int n, char** v) {
    SetErrorMode(SEM_FAILCRITICALERRORS | SEM_NOGPFAULTERRORBOX); // no window if a damaged file is too much for it
    int r = 1;
    try {
        r = answer(n, v);
    } catch (const winrt::hresult_error& e) {
        fprintf(stderr, "%s\n", winrt::to_string(e.message()).c_str());
        refuse("this file cannot be read");
    } catch (const std::exception& e) {
        fprintf(stderr, "%s\n", e.what());
        refuse("this file cannot be read");
    }
    ExitProcess(UINT(r)); // also if a thread still waits for wishes
}
