// See posix.hpp.
#include "inside.hpp"
#include <algorithm>
#include <atomic>
#include <csignal>
#include <cstring>
#include <iostream>
#include <mutex>
#include <psapi.h>
#include <random>
#include <shellapi.h>
#include <winioctl.h>
#include "dirent.h"
#include "dlfcn.h"
#include "sys/file.h"
#include "sys/mman.h"
#include "sys/socket.h"
#include "sys/statvfs.h"
#include "sys/utsname.h"
#undef accept
#undef bind
#undef listen
#undef poll
#undef recv
#undef send
#undef setsockopt
#undef shutdown
#undef socket

namespace zd::windows {
std::wstring wide(std::string_view s) {
    std::wstring o(s.empty() ? 0 : size_t(MultiByteToWideChar(CP_UTF8, 0, s.data(), int(s.size()), nullptr, 0)), L'\0');
    if (!o.empty()) MultiByteToWideChar(CP_UTF8, 0, s.data(), int(s.size()), o.data(), int(o.size()));
    return o;
}

std::string narrow(std::wstring_view s) {
    std::string o(s.empty() ? 0 : size_t(WideCharToMultiByte(CP_UTF8, 0, s.data(), int(s.size()), nullptr, 0, nullptr, nullptr)), '\0');
    if (!o.empty()) WideCharToMultiByte(CP_UTF8, 0, s.data(), int(s.size()), o.data(), int(o.size()), nullptr, nullptr);
    return o;
}

// The whole path. One that is long has to say so.
static std::wstring whole(const std::string& path) {
    std::wstring o = wide(path), all(32768, L'\0');
    std::replace(o.begin(), o.end(), L'/', L'\\');
    if (!o.compare(0, 4, L"\\\\?\\")) return o;
    const DWORD n = GetFullPathNameW(o.c_str(), DWORD(all.size()), all.data(), nullptr);
    if (!n || n >= all.size()) return o;
    all.resize(n);
    if (n < 240) return all;
    return !all.compare(0, 2, L"\\\\") ? L"\\\\?\\UNC" + all.substr(1) : L"\\\\?\\" + all;
}

std::wstring place(const std::string& path) {
    if (path.size() >= 240) return whole(path);
    std::wstring o = wide(path);
    std::replace(o.begin(), o.end(), L'/', L'\\');
    return o;
}

int bad(DWORD error) {
    switch (error) {
    case ERROR_FILE_NOT_FOUND:
    case ERROR_PATH_NOT_FOUND:
    case ERROR_INVALID_NAME:
    case ERROR_INVALID_DRIVE:
    case ERROR_NOT_READY: errno = ENOENT; break;
    case ERROR_ACCESS_DENIED:
    case ERROR_SHARING_VIOLATION:
    case ERROR_PRIVILEGE_NOT_HELD:
    case ERROR_USER_MAPPED_FILE: errno = EACCES; break;
    case ERROR_FILE_EXISTS:
    case ERROR_ALREADY_EXISTS: errno = EEXIST; break;
    case ERROR_DISK_FULL:
    case ERROR_HANDLE_DISK_FULL: errno = ENOSPC; break;
    case ERROR_WRITE_PROTECT: errno = EROFS; break;
    case ERROR_NOT_ENOUGH_MEMORY:
    case ERROR_OUTOFMEMORY:
    case ERROR_COMMITMENT_LIMIT: errno = ENOMEM; break;
    case ERROR_LOCK_VIOLATION:
    case ERROR_IO_PENDING: errno = EAGAIN; break;
    case ERROR_INVALID_HANDLE: errno = EBADF; break;
    default: errno = EIO;
    }
    return -1;
}
} // namespace zd::windows

using namespace zd::windows;

namespace {
constexpr DWORD EVERYBODY = FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE;
constexpr DWORD REMOVE = 0x10000;   // the right DELETE, whose name sys/socket.h takes away
constexpr int64_t VIEW = 65536;      // the part of a file that is mapped begins at a multiple of this
constexpr int MANY = 8192;           // files and connections
constexpr DWORD MARK = PAGE_READONLY; // memory that we have reserved can be told from that of others: nobody else asks for this without using it

// Open files, connections and pipes. 0 to 2 are those that the program was started with.
struct Slot {
    enum Kind { FREE, DISK, LINE, PIPE } kind = FREE;
    HANDLE h = nullptr;
    std::atomic<int64_t> at{0}; // where read() and write() go on
    bool locked = false, sparse = false;
};
Slot slot[MANY];
std::mutex guard;

int keep(Slot::Kind kind, HANDLE h) {
    std::lock_guard<std::mutex> g(guard);
    for (int i = 3; i < MANY; i++)
        if (Slot& s = slot[i]; s.kind == Slot::FREE) {
            s.kind = kind;
            s.h = h;
            s.at = 0;
            s.locked = s.sparse = false;
            return i;
        }
    kind == Slot::LINE ? void(closesocket(SOCKET(h))) : void(CloseHandle(h));
    errno = EMFILE;
    return -1;
}

Slot* find(int f, Slot::Kind kind) {
    if (f >= 3 && f < MANY && slot[f].kind == kind) return &slot[f];
    errno = EBADF;
    return nullptr;
}

HANDLE event() { // every thread waits for its own reads
    struct Event {
        HANDLE h = CreateEventW(nullptr, TRUE, FALSE, nullptr);
        ~Event() { CloseHandle(h); }
    };
    static thread_local Event e;
    return e.h;
}

// Somebody uses memory of ours that nobody has asked for, see Map::ready(). The tests end here, so that this cannot stay. A user's program gets the page and
// goes on, but this is slow.
LONG CALLBACK touched(EXCEPTION_POINTERS* e) {
    const EXCEPTION_RECORD& r = *e->ExceptionRecord;
    if (r.ExceptionCode != EXCEPTION_ACCESS_VIOLATION || r.NumberParameters < 2 || r.ExceptionInformation[0] > 1) return EXCEPTION_CONTINUE_SEARCH;
    void* const p = reinterpret_cast<void*>(r.ExceptionInformation[1]);
    static std::mutex one;
    std::lock_guard<std::mutex> g(one);
    MEMORY_BASIC_INFORMATION m;
    if (!VirtualQuery(p, &m, sizeof m) || m.Type != MEM_PRIVATE || m.AllocationProtect != MARK) return EXCEPTION_CONTINUE_SEARCH;
    if (m.State == MEM_COMMIT) return EXCEPTION_CONTINUE_EXECUTION; // another thread has been here in the meantime
    if (GetEnvironmentVariableW(L"ZERODRAM_STRICT", nullptr, 0)) {
        const uintptr_t code = uintptr_t(r.ExceptionAddress), base = uintptr_t(GetModuleHandleW(L"libzerodram.dll"));
        std::fprintf(stderr, "zerodram: the code at %llx %s memory that nobody has asked for: byte %llu of a mapping\n",
                     (unsigned long long)(base && base < code ? code - base : code), r.ExceptionInformation[0] ? "writes" : "reads",
                     (unsigned long long)(uintptr_t(p) - uintptr_t(m.AllocationBase)));
        std::fflush(stderr);
        TerminateProcess(GetCurrentProcess(), 3);
    }
    return VirtualAlloc(p, 1, MEM_COMMIT, PAGE_READWRITE) ? EXCEPTION_CONTINUE_EXECUTION : EXCEPTION_CONTINUE_SEARCH;
}

struct Start {
    void* const handler = AddVectoredExceptionHandler(1, touched);

    Start() {
        WSADATA d;
        WSAStartup(MAKEWORD(2, 2), &d);
    }

    ~Start() { RemoveVectoredExceptionHandler(handler); }
} start;

ssize_t move(HANDLE h, bool write, void* p, size_t n, int64_t at) {
    size_t all = 0;
    while (all < n) {
        const DWORD part = DWORD(std::min<size_t>(n - all, 64 << 20));
        OVERLAPPED o{};
        o.Offset = DWORD(uint64_t(at) + all);
        o.OffsetHigh = DWORD((uint64_t(at) + all) >> 32);
        o.hEvent = event();
        DWORD k = 0;
        char* const to = static_cast<char*>(p) + all;
        bool good = write ? WriteFile(h, to, part, nullptr, &o) : ReadFile(h, to, part, nullptr, &o);
        if (good || GetLastError() == ERROR_IO_PENDING) good = GetOverlappedResult(h, &o, &k, TRUE);
        if (!good && GetLastError() != ERROR_HANDLE_EOF) return all ? ssize_t(all) : bad();
        if (!k) break;
        all += k;
    }
    return ssize_t(all);
}

bool control(HANDLE h, DWORD code, const void* in, DWORD n) {
    OVERLAPPED o{};
    o.hEvent = event();
    DWORD k = 0;
    return DeviceIoControl(h, code, const_cast<void*>(in), n, nullptr, 0, &k, &o) || (GetLastError() == ERROR_IO_PENDING && GetOverlappedResult(h, &o, &k, TRUE));
}

// For its attributes, or to change its name.
HANDLE visit(const std::string& path, DWORD want, DWORD more = 0) {
    return CreateFileW(place(path).c_str(), want, EVERYBODY, nullptr, OPEN_EXISTING, FILE_FLAG_BACKUP_SEMANTICS | more, nullptr);
}

std::string final_path(HANDLE h) {
    std::wstring o(32768, L'\0');
    const DWORD n = GetFinalPathNameByHandleW(h, o.data(), DWORD(o.size()), FILE_NAME_NORMALIZED | VOLUME_NAME_DOS);
    if (!n || n >= o.size()) return "";
    o.resize(n);
    if (!o.compare(0, 8, L"\\\\?\\UNC\\"))
        o = L"\\" + o.substr(7);
    else if (!o.compare(0, 4, L"\\\\?\\"))
        o = o.substr(4);
    return zd::slashes(narrow(o));
}

int tell(HANDLE h, struct zd_stat* to) {
    BY_HANDLE_FILE_INFORMATION i;
    if (!GetFileInformationByHandle(h, &i)) return bad();
    *to = {};
    const bool folder = i.dwFileAttributes & FILE_ATTRIBUTE_DIRECTORY;
    to->st_dev = i.dwVolumeSerialNumber;
    to->st_ino = uint64_t(i.nFileIndexHigh) << 32 | i.nFileIndexLow;
    to->st_mode = folder ? S_IFDIR | 0755 : S_IFREG | (i.dwFileAttributes & FILE_ATTRIBUTE_READONLY ? 0444 : 0644);
    to->st_nlink = i.nNumberOfLinks;
    to->st_size = folder ? 0 : int64_t(uint64_t(i.nFileSizeHigh) << 32 | i.nFileSizeLow);
    FILE_COMPRESSION_INFO real;
    to->st_blocks = ((GetFileInformationByHandleEx(h, FileCompressionInfo, &real, sizeof real) ? int64_t(real.CompressedFileSize.QuadPart) : to->st_size) + 511) / 512;
    const int64_t t = int64_t(uint64_t(i.ftLastWriteTime.dwHighDateTime) << 32 | i.ftLastWriteTime.dwLowDateTime) - 116444736000000000; // from 1601 to 1970
    to->st_mtim.tv_sec = time_t(t / 10000000);
    to->st_mtim.tv_nsec = long(t % 10000000 * 100);
    return 0;
}

int fail_line() { // of a connection
    const int e = WSAGetLastError();
    errno = e == WSAEWOULDBLOCK ? EAGAIN : e == WSAEINTR ? EINTR : e == WSAEADDRINUSE ? EADDRINUSE : ECONNRESET;
    return -1;
}

int keep_line(SOCKET s) {
    if (s == INVALID_SOCKET) return fail_line();
    unsigned long yes = 1;
    ioctlsocket(s, long(FIONBIO), &yes);
    SetHandleInformation(HANDLE(s), HANDLE_FLAG_INHERIT, 0);
    return keep(Slot::LINE, HANDLE(s));
}

SOCKET line(int f) {
    const Slot* const s = find(f, Slot::LINE);
    return s ? SOCKET(s->h) : INVALID_SOCKET;
}
} // namespace

HANDLE zd::windows::handle(int f) { return f >= 3 && f < MANY && slot[f].kind != Slot::FREE ? slot[f].h : INVALID_HANDLE_VALUE; }

// Files.
extern "C" int open(const char* path, int how, ...) {
    const int way = how & (O_RDONLY | O_WRONLY | O_RDWR);
    const DWORD want = way == O_RDONLY ? GENERIC_READ : way == O_WRONLY ? GENERIC_WRITE : GENERIC_READ | GENERIC_WRITE,
                made = how & O_CREAT ? (how & O_EXCL    ? CREATE_NEW
                                        : how & O_TRUNC ? CREATE_ALWAYS
                                                        : OPEN_ALWAYS)
                                     : (how & O_TRUNC ? TRUNCATE_EXISTING : OPEN_EXISTING);
    const HANDLE h = CreateFileW(place(path).c_str(), want, EVERYBODY, nullptr, made, FILE_ATTRIBUTE_NORMAL | FILE_FLAG_OVERLAPPED, nullptr);
    return h == INVALID_HANDLE_VALUE ? bad() : keep(Slot::DISK, h);
}

extern "C" int close(int f) {
    HANDLE h = nullptr;
    bool connection = false;
    {
        std::lock_guard<std::mutex> g(guard);
        if (f < 3 || f >= MANY || slot[f].kind == Slot::FREE) {
            errno = EBADF;
            return -1;
        }
        connection = slot[f].kind == Slot::LINE;
        h = slot[f].h;
        slot[f].kind = Slot::FREE;
    }
    return (connection ? !closesocket(SOCKET(h)) : CloseHandle(h) != 0) ? 0 : bad();
}

extern "C" int read(int f, void* to, unsigned n) {
    if (f < 3 || (f < MANY && slot[f].kind == Slot::PIPE)) {
        DWORD k = 0;
        if (ReadFile(f ? handle(f) : GetStdHandle(STD_INPUT_HANDLE), to, n, &k, nullptr)) return int(k);
        return GetLastError() == ERROR_BROKEN_PIPE ? 0 : bad();
    }
    Slot* const s = find(f, Slot::DISK);
    const ssize_t k = s ? move(s->h, false, to, n, s->at) : -1;
    if (k > 0) s->at += k;
    return int(k);
}

extern "C" int write(int f, const void* from, unsigned n) {
    if (f < 3 || (f < MANY && slot[f].kind == Slot::PIPE)) {
        DWORD k = 0;
        return WriteFile(f < 3 ? GetStdHandle(f == 2 ? STD_ERROR_HANDLE : STD_OUTPUT_HANDLE) : handle(f), from, n, &k, nullptr) ? int(k) : bad();
    }
    Slot* const s = find(f, Slot::DISK);
    const ssize_t k = s ? move(s->h, true, const_cast<void*>(from), n, s->at) : -1;
    if (k > 0) s->at += k;
    return int(k);
}

ssize_t zd_pread(int f, void* to, size_t n, int64_t at) {
    const Slot* const s = find(f, Slot::DISK);
    return s ? move(s->h, false, to, n, at) : -1;
}

ssize_t zd_pwrite(int f, const void* from, size_t n, int64_t at) {
    const Slot* const s = find(f, Slot::DISK);
    return s ? move(s->h, true, const_cast<void*>(from), n, at) : -1;
}

int64_t zd_lseek(int f, int64_t to, int from) {
    Slot* const s = find(f, Slot::DISK);
    LARGE_INTEGER end;
    if (!s) return -1;
    if (from == SEEK_END && !GetFileSizeEx(s->h, &end)) return bad();
    return s->at = to + (from == SEEK_END ? int64_t(end.QuadPart) : from == SEEK_CUR ? s->at.load() : 0);
}

int zd_dup(int f) {
    const Slot* const s = find(f, Slot::DISK);
    HANDLE h;
    if (!s) return -1;
    if (!DuplicateHandle(GetCurrentProcess(), s->h, GetCurrentProcess(), &h, 0, FALSE, DUPLICATE_SAME_ACCESS)) return bad();
    return keep(Slot::DISK, h);
}

int zd_ftruncate(int f, int64_t size) {
    Slot* const s = find(f, Slot::DISK);
    LARGE_INTEGER now;
    if (!s) return -1;
    // Parts of a file that nobody has written need no room, and no time.
    if (!s->sparse && GetFileSizeEx(s->h, &now) && size > int64_t(now.QuadPart) + VIEW) s->sparse = control(s->h, FSCTL_SET_SPARSE, nullptr, 0);
    FILE_END_OF_FILE_INFO end;
    end.EndOfFile.QuadPart = size;
    return SetFileInformationByHandle(s->h, FileEndOfFileInfo, &end, sizeof end) ? 0 : bad();
}

int zd_fallocate(int f, int, int64_t at, int64_t n) {
    Slot* const s = find(f, Slot::DISK);
    if (!s) return -1;
    if (!s->sparse && !(s->sparse = control(s->h, FSCTL_SET_SPARSE, nullptr, 0))) return bad();
    FILE_ZERO_DATA_INFORMATION hole;
    hole.FileOffset.QuadPart = at;
    hole.BeyondFinalZero.QuadPart = at + n;
    return control(s->h, FSCTL_SET_ZERO_DATA, &hole, sizeof hole) ? 0 : bad();
}

int zd_fsync(int f) {
    const Slot* const s = find(f, Slot::DISK);
    return s && (FlushFileBuffers(s->h) || bad() == 0) ? 0 : -1;
}

int flock(int f, int how) {
    Slot* const s = find(f, Slot::DISK);
    if (!s) return -1;
    OVERLAPPED o{}; // a place that no file has. What is locked nobody else can read
    o.Offset = 0xfffffff0;
    o.OffsetHigh = 0x7fffffff;
    if (s->locked) UnlockFileEx(s->h, 0, 1, 0, &o);
    s->locked = false;
    if (how & LOCK_UN) return 0;
    o.hEvent = event();
    DWORD k = 0;
    s->locked = LockFileEx(s->h, LOCKFILE_FAIL_IMMEDIATELY | (how & LOCK_EX ? DWORD(LOCKFILE_EXCLUSIVE_LOCK) : 0), 0, 1, 0, &o) ||
                (GetLastError() == ERROR_IO_PENDING && GetOverlappedResult(s->h, &o, &k, TRUE));
    return s->locked ? 0 : bad();
}

int zd_fstat(int f, struct zd_stat* to) {
    const Slot* const s = find(f, Slot::DISK);
    return s ? tell(s->h, to) : -1;
}

int zd_stat(const char* path, struct zd_stat* to) {
    const HANDLE h = visit(path, FILE_READ_ATTRIBUTES);
    if (h == INVALID_HANDLE_VALUE) return bad();
    const int result = tell(h, to);
    CloseHandle(h);
    return result;
}

int zd_lstat(const char* path, struct zd_stat* to) {
    WIN32_FIND_DATAW d;
    const HANDLE h = FindFirstFileW(place(path).c_str(), &d); // tells what kind of link it is
    if (h == INVALID_HANDLE_VALUE) return zd_stat(path, to);
    FindClose(h);
    if (!(d.dwFileAttributes & FILE_ATTRIBUTE_REPARSE_POINT) || d.dwReserved0 != IO_REPARSE_TAG_SYMLINK) return zd_stat(path, to);
    *to = {};
    to->st_mode = S_IFLNK | 0777;
    to->st_nlink = 1;
    return 0;
}

int zd_access(const char* path, int how) {
    struct zd_stat s;
    if (zd_stat(path, &s)) return -1;
    if (!(how & W_OK) || S_ISDIR(s.st_mode) || s.st_mode & 0200) return 0;
    errno = EACCES;
    return -1;
}

int zd_mkdir(const char* path, int) {
    if (CreateDirectoryW(place(path).c_str(), nullptr)) return 0;
    const DWORD e = GetLastError();
    struct zd_stat s;
    if (!zd_stat(path, &s)) { // a disk, too
        errno = EEXIST;
        return -1;
    }
    return bad(e);
}

int zd_rmdir(const char* path) { return RemoveDirectoryW(place(path).c_str()) ? 0 : bad(); }

int zd_mkstemp(char* name) {
    char* const end = name + std::strlen(name) - 6;
    std::random_device r;
    for (int i = 0; i < 100; i++) {
        for (char* p = end; *p; p++) *p = "abcdefghijklmnopqrstuvwxyz0123456789"[r() % 36];
        const HANDLE h = CreateFileW(place(name).c_str(), GENERIC_READ | GENERIC_WRITE, EVERYBODY, nullptr, CREATE_NEW,
                                     FILE_ATTRIBUTE_TEMPORARY | FILE_FLAG_OVERLAPPED, nullptr);
        if (h != INVALID_HANDLE_VALUE) return keep(Slot::DISK, h);
        if (GetLastError() != ERROR_FILE_EXISTS) break;
    }
    return bad();
}

// The name goes away at once, and the file as soon as nobody has it open.
int zd_unlink(const char* path) {
    const HANDLE h = visit(path, REMOVE, FILE_FLAG_OPEN_REPARSE_POINT);
    if (h != INVALID_HANDLE_VALUE) {
        DWORD how = 1 | 2 | 16; // delete, as POSIX does it, also a file that nobody may change: FILE_DISPOSITION_INFO_EX
        const bool good = SetFileInformationByHandle(h, FILE_INFO_BY_HANDLE_CLASS(21), &how, sizeof how);
        CloseHandle(h);
        if (good) return 0;
    }
    return DeleteFileW(place(path).c_str()) ? 0 : bad();
}

int zd_rename(const char* from, const char* to) {
    const HANDLE h = visit(from, REMOVE | SYNCHRONIZE, FILE_FLAG_OPEN_REPARSE_POINT);
    if (h == INVALID_HANDLE_VALUE) return bad();
    struct Name { // FILE_RENAME_INFO with the newer meaning of its first field
        DWORD how;
        HANDLE folder;
        DWORD bytes;
        WCHAR name[1];
    };
    const std::wstring name = whole(to);
    std::string room(offsetof(Name, name) + (name.size() + 1) * sizeof(WCHAR), '\0');
    Name* const n = reinterpret_cast<Name*>(room.data());
    n->how = 1 | 2; // in place of another file, even if somebody has that one open
    n->bytes = DWORD(name.size() * sizeof(WCHAR));
    std::memcpy(n->name, name.data(), n->bytes);
    const bool good = SetFileInformationByHandle(h, FILE_INFO_BY_HANDLE_CLASS(22), n, DWORD(room.size()));
    CloseHandle(h);
    return good || MoveFileExW(place(from).c_str(), place(to).c_str(), MOVEFILE_REPLACE_EXISTING) ? 0 : bad();
}

int zd_symlink(const char* to, const char* path) {
    const std::wstring a = place(path), b = place(to);
    return CreateSymbolicLinkW(a.c_str(), b.c_str(), 2) || CreateHardLinkW(a.c_str(), b.c_str(), nullptr) ? 0 : bad(); // 2: also for those who are no administrators
}

char* zd_realpath(const char* path, char* to) {
    const HANDLE h = visit(path, FILE_READ_ATTRIBUTES);
    if (h == INVALID_HANDLE_VALUE) return bad(), nullptr;
    const std::string o = final_path(h);
    CloseHandle(h);
    if (o.empty()) return bad(), nullptr;
    if (!to) to = static_cast<char*>(std::malloc(o.size() + 1));
    return to ? std::strcpy(to, o.c_str()) : nullptr;
}

int zd_utimes(const char* path, const timeval*) {
    const HANDLE h = visit(path, FILE_WRITE_ATTRIBUTES);
    if (h == INVALID_HANDLE_VALUE) return bad();
    FILETIME now;
    GetSystemTimeAsFileTime(&now);
    const bool good = SetFileTime(h, nullptr, &now, &now);
    CloseHandle(h);
    return good ? 0 : bad();
}

int statvfs(const char* path, struct statvfs* to) {
    ULARGE_INTEGER n;
    if (!GetDiskFreeSpaceExW(place(path).c_str(), &n, nullptr, nullptr)) return bad();
    *to = {1, n.QuadPart};
    return 0;
}

int fstatvfs(int f, struct statvfs* to) {
    const Slot* const s = find(f, Slot::DISK);
    const std::string path = s ? final_path(s->h) : "";
    return path.empty() ? -1 : statvfs(path.substr(0, path.rfind('/') + 1).c_str(), to);
}

struct DIR {
    HANDLE h;
    WIN32_FIND_DATAW next;
    bool more;
    dirent now;
};

DIR* opendir(const char* path) {
    DIR* const d = new DIR;
    d->h = FindFirstFileW(place(std::string(path) + "/*").c_str(), &d->next);
    d->more = d->h != INVALID_HANDLE_VALUE;
    if (d->more) return d;
    bad();
    delete d;
    return nullptr;
}

dirent* readdir(DIR* d) {
    if (!d->more) return nullptr;
    const std::string name = narrow(d->next.cFileName);
    std::snprintf(d->now.d_name, sizeof d->now.d_name, "%s", name.c_str());
    d->more = FindNextFileW(d->h, &d->next);
    return &d->now;
}

int closedir(DIR* d) {
    FindClose(d->h);
    delete d;
    return 0;
}

// Memory. With MAP_NORESERVE a mapping is only a range of addresses until mprotect() asks for its pages.
void* mmap(void* at, size_t n, int allowed, int kind, int f, int64_t from) {
    if (kind & MAP_ANON) {
        const bool later = kind & MAP_NORESERVE, part = at && kind & MAP_FIXED;
        void* p = part ? at : VirtualAlloc(nullptr, n, MEM_RESERVE, later ? MARK : PAGE_READWRITE);
        if (p && part && !VirtualFree(p, n, MEM_DECOMMIT)) p = nullptr;
        if (p && !later && !VirtualAlloc(p, n, MEM_COMMIT, PAGE_READWRITE)) {
            bad();
            if (!part) VirtualFree(p, 0, MEM_RELEASE);
            return MAP_FAILED;
        }
        if (!p) bad();
        return p ? p : MAP_FAILED;
    }
    const Slot* const s = find(f, Slot::DISK);
    if (!s || kind & MAP_FIXED) return MAP_FAILED;
    const bool change = allowed & PROT_WRITE;
    const HANDLE m = CreateFileMappingW(s->h, nullptr, change ? PAGE_READWRITE : PAGE_READONLY, 0, 0, nullptr);
    if (!m) return bad(), MAP_FAILED;
    const uint64_t first = uint64_t(from / VIEW * VIEW);
    char* const p = static_cast<char*>(MapViewOfFile(m, change ? FILE_MAP_READ | FILE_MAP_WRITE : FILE_MAP_READ, DWORD(first >> 32), DWORD(first),
                                                     size_t(uint64_t(from) - first) + n));
    if (!p) bad();
    CloseHandle(m); // the view needs only the file
    return p ? p + (uint64_t(from) - first) : MAP_FAILED;
}

int munmap(void* p, size_t) {
    MEMORY_BASIC_INFORMATION m;
    if (!VirtualQuery(p, &m, sizeof m)) return bad();
    return (m.Type == MEM_PRIVATE ? VirtualFree(m.AllocationBase, 0, MEM_RELEASE) : UnmapViewOfFile(m.AllocationBase)) ? 0 : bad();
}

int mprotect(void* p, size_t n, int) { return VirtualAlloc(p, n, MEM_COMMIT, PAGE_READWRITE) ? 0 : bad(); }

int madvise(void* p, size_t n, int how) {
    MEMORY_BASIC_INFORMATION m;
    if (!n) return 0; // Windows would take this for all of the mapping
    if (how == MADV_WILLNEED) {
        WIN32_MEMORY_RANGE_ENTRY part{p, n};
        PrefetchVirtualMemory(GetCurrentProcess(), 1, &part, 0);
    } else if (how == MADV_DONTNEED && VirtualQuery(p, &m, sizeof m)) {
        if (m.Type != MEM_PRIVATE)
            VirtualUnlock(p, n); // pages that are not locked leave the process then
        else if (!VirtualFree(p, n, MEM_DECOMMIT))
            return bad();
    }
    return 0;
}

int msync(void* p, size_t n, int how) {
    if (how & MS_SYNC && !FlushViewOfFile(p, n)) return bad();
    if (how & MS_INVALIDATE) VirtualUnlock(p, n);
    return 0;
}

long zd_sysconf(int what) {
    SYSTEM_INFO s;
    GetSystemInfo(&s);
    if (what == _SC_PAGESIZE) return long(s.dwPageSize);
    MEMORYSTATUSEX m;
    m.dwLength = sizeof m;
    return GlobalMemoryStatusEx(&m) ? long(m.ullTotalPhys / s.dwPageSize) : -1;
}

// Connections.
int zd_socket(int family, int kind, int protocol) { return keep_line(WSASocketW(family, kind, protocol, nullptr, 0, WSA_FLAG_OVERLAPPED | WSA_FLAG_NO_HANDLE_INHERIT)); }
int zd_accept(int door, sockaddr* who, int* size) { return keep_line(accept(line(door), who, size)); }
int zd_bind(int s, const sockaddr* at, size_t size) { return bind(line(s), at, int(size)) ? fail_line() : 0; }
int zd_listen(int s, int waiting) { return listen(line(s), waiting) ? fail_line() : 0; }

ssize_t zd_recv(int s, void* to, size_t n, int how) {
    const int k = recv(line(s), static_cast<char*>(to), int(std::min<size_t>(n, 1 << 30)), how);
    return k < 0 ? fail_line() : k;
}

ssize_t zd_send(int s, const void* from, size_t n, int how) {
    const int k = send(line(s), static_cast<const char*>(from), int(std::min<size_t>(n, 1 << 30)), how);
    return k < 0 ? fail_line() : k;
}

int zd_setsockopt(int s, int level, int name, const void* value, size_t size) {
    if (level == SOL_SOCKET && name == SO_REUSEADDR) name = int(SO_EXCLUSIVEADDRUSE); // the other one would let any program take our place
    return setsockopt(line(s), level, name, static_cast<const char*>(value), int(size)) ? fail_line() : 0;
}

int zd_shutdown(int s, int how) { return shutdown(line(s), how) ? fail_line() : 0; }

int zd_poll(zd_pollfd* p, int count, int milliseconds) {
    WSAPOLLFD all[64];
    if (count > 64) return -1;
    for (int i = 0; i < count; i++) all[i] = {line(p[i].fd), p[i].events, 0};
    const int k = WSAPoll(all, ULONG(count), milliseconds);
    for (int i = 0; i < count; i++) p[i].revents = all[i].revents;
    return k < 0 ? fail_line() : k;
}

int zd_pipe(int (&ends)[2]) {
    HANDLE from, to;
    if (!CreatePipe(&from, &to, nullptr, 1 << 16)) return bad();
    ends[0] = keep(Slot::PIPE, from);
    ends[1] = keep(Slot::PIPE, to);
    return ends[0] < 0 || ends[1] < 0 ? -1 : 0;
}

// Libraries.
void* dlopen(const char* path, int) { return LoadLibraryExW(place(path).c_str(), nullptr, LOAD_LIBRARY_SEARCH_DEFAULT_DIRS | LOAD_LIBRARY_SEARCH_DLL_LOAD_DIR); }
void* dlsym(void* library, const char* name) { return reinterpret_cast<void*>(GetProcAddress(HMODULE(library), name)); }
const char* dlerror() { return "a library is missing, or cannot be loaded"; }

int dladdr(const void* of, Dl_info* to) {
    static thread_local std::string name;
    HMODULE m;
    std::wstring path(32768, L'\0');
    if (!GetModuleHandleExW(GET_MODULE_HANDLE_EX_FLAG_FROM_ADDRESS | GET_MODULE_HANDLE_EX_FLAG_UNCHANGED_REFCOUNT, static_cast<LPCWSTR>(of), &m)) return 0;
    path.resize(GetModuleFileNameW(m, path.data(), DWORD(path.size())));
    name = zd::slashes(narrow(path));
    to->dli_fname = name.c_str();
    return 1;
}

int uname(utsname* to) {
    RTL_OSVERSIONINFOW v{};
    v.dwOSVersionInfoSize = sizeof v;
    using Ask = LONG(WINAPI*)(RTL_OSVERSIONINFOW*);
    if (const auto ask = reinterpret_cast<Ask>(reinterpret_cast<void*>(GetProcAddress(GetModuleHandleW(L"ntdll.dll"), "RtlGetVersion")))) ask(&v);
    std::snprintf(to->release, sizeof to->release, "%lu.%lu.%lu", v.dwMajorVersion, v.dwMinorVersion, v.dwBuildNumber);
    return 0;
}

// The window.
static std::atomic<void (*)(int)> asked{nullptr}, told{nullptr};

static BOOL WINAPI hear(DWORD what) {
    const bool key = what == CTRL_C_EVENT || what == CTRL_BREAK_EVENT;
    void (*const f)(int) = key ? asked.load() : told.load();
    if (!f) return FALSE;
    f(key ? SIGINT : SIGTERM);
    if (!key) Sleep(10000); // the program ends by itself now. After this function the system would end it
    return TRUE;
}

int zd_sigaction(int number, const struct zd_sigaction* how, struct zd_sigaction*) {
    (number == SIGINT ? asked : told) = how->sa_handler;
    static const bool once = SetConsoleCtrlHandler(hear, TRUE);
    return once ? 0 : -1;
}

int zd_isatty(int f) {
    DWORD mode;
    return f < 3 && GetConsoleMode(GetStdHandle(f == 0 ? STD_INPUT_HANDLE : f == 1 ? STD_OUTPUT_HANDLE : STD_ERROR_HANDLE), &mode);
}

namespace zd {
std::string slashes(std::string path) {
    std::replace(path.begin(), path.end(), '\\', '/');
    return path;
}

bool absolute(const std::string& path) {
    const char c = path.empty() ? '\0' : char(path[0] | 32);
    return (path.size() > 2 && c >= 'a' && c <= 'z' && path[1] == ':' && path[2] == '/') || !path.compare(0, 2, "//");
}

std::string known_folder(const char* variable, const char* more) {
    std::wstring o(32768, L'\0');
    o.resize(GetEnvironmentVariableW(wide(variable).c_str(), o.data(), DWORD(o.size())));
    std::string path = slashes(narrow(o));
    while (path.size() > 3 && path.back() == '/') path.pop_back();
    return path.empty() ? "" : path + more;
}

bool ask_line(std::string& line) {
    const HANDLE in = GetStdHandle(STD_INPUT_HANDLE);
    DWORD mode;
    if (!GetConsoleMode(in, &mode)) {
        if (!std::getline(std::cin, line)) return false;
        if (!line.empty() && line.back() == '\r') line.pop_back();
        return true;
    }
    std::wstring all;
    do {
        wchar_t part[1024];
        DWORD k = 0;
        if (!ReadConsoleW(in, part, 1024, &k, nullptr) || !k) return false;
        all.append(part, k);
    } while (all.back() != L'\n');
    while (!all.empty() && (all.back() == L'\n' || all.back() == L'\r')) all.pop_back();
    line = narrow(all);
    return all.empty() || all[0] != 26; // Ctrl-Z
}

void browse(const std::string& page) {
    if (windowed()) return show(page);
    const auto open = [](const std::wstring& what, const std::wstring& with) {
        return INT_PTR(ShellExecuteW(nullptr, L"open", what.c_str(), with.empty() ? nullptr : with.c_str(), nullptr, SW_SHOWNORMAL)) > 32;
    };
    // Every Windows has this browser, and it can show a page in a window of its own, like a program.
    if (!own_window() || !open(L"msedge.exe", L"--app=" + wide(page))) open(wide(page), L"");
}

bool own_window() {
    DWORD id[2];
    return GetConsoleProcessList(id, 2) == 1;
}

bool port_in_use(int port) {
    sockaddr_in to{};
    to.sin_family = AF_INET;
    to.sin_port = htons(uint16_t(port));
    to.sin_addr.s_addr = htonl(INADDR_LOOPBACK);
    const auto works = [&](auto way) { // is there nobody at first: Windows needs two seconds to find out that a call has no answer
        const SOCKET s = socket(AF_INET, SOCK_STREAM, 0);
        const BOOL alone = TRUE;
        setsockopt(s, SOL_SOCKET, SO_EXCLUSIVEADDRUSE, reinterpret_cast<const char*>(&alone), sizeof alone);
        const bool yes = !way(s, reinterpret_cast<const sockaddr*>(&to), int(sizeof to));
        closesocket(s);
        return yes;
    };
    return !works(::bind) && works(::connect);
}

void prepare_window() {
    if (own_window()) SetConsoleTitleW(L"ZeroDRAM");
    SetConsoleOutputCP(CP_UTF8);
    for (const DWORD which : {STD_OUTPUT_HANDLE, STD_ERROR_HANDLE}) {
        DWORD mode;
        if (const HANDLE h = GetStdHandle(which); GetConsoleMode(h, &mode)) SetConsoleMode(h, mode | ENABLE_VIRTUAL_TERMINAL_PROCESSING);
    }
    for (const int f : {0, 1, 2}) _setmode(f, _O_BINARY); // lines end as everywhere else
}
} // namespace zd
