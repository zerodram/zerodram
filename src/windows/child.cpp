// See ../child.hpp. A program gets a job of its own, which ends together with all that the program has started.
#include "inside.hpp"
#include "../child.hpp"
#include <algorithm>
#include <chrono>
#include <csignal>
#include <stdexcept>

using namespace zd::windows;

namespace zd {
namespace {
constexpr UINT STOPPED = 0xe5a50001, KILLED = 0xe5a50002; // how a program has ended that we have ended

struct Running {
    HANDLE process, job;
};

Running* of(pid_t id) { return reinterpret_cast<Running*>(id); }

// So that the C library of the program takes it apart as it was.
std::wstring quoted(const std::wstring& s) {
    if (!s.empty() && s.find_first_of(L" \t\n\v\"") == s.npos) return s;
    std::wstring o = L"\"";
    size_t strokes = 0;
    for (const wchar_t c : s) {
        if (c == L'\\') {
            strokes++;
            continue;
        }
        o.append(c == L'"' ? 2 * strokes + 1 : strokes, L'\\');
        o += c;
        strokes = 0;
    }
    return o.append(2 * strokes, L'\\') + L'"';
}

// A name alone is looked for where the system is and in PATH, and not in the present folder: anybody may have put something there.
std::wstring find(const std::string& name) {
    if (name.find_first_of("/\\") != name.npos) return place(name);
    std::wstring path(MAX_PATH, L'\0'), list(32768, L'\0');
    path.resize(GetSystemDirectoryW(path.data(), UINT(path.size())));
    path += L"\\" + wide(name) + L".exe";
    if (GetFileAttributesW(path.c_str()) != INVALID_FILE_ATTRIBUTES) return path;
    list.resize(GetEnvironmentVariableW(L"PATH", list.data(), DWORD(list.size())));
    path.assign(32768, L'\0');
    path.resize(SearchPathW(list.c_str(), wide(name).c_str(), L".exe", DWORD(path.size()), path.data(), nullptr));
    return path;
}

// Null: there is no such program. files: what it reads, what it writes, its errors, and maybe one more.
Running* start(const std::vector<std::string>& words, std::vector<HANDLE> files) {
    const std::wstring program = find(words[0]);
    std::wstring line;
    for (const std::string& w : words) line += (line.empty() ? L"" : L" ") + quoted(wide(w));
    const HANDLE nothing = CreateFileW(L"NUL", GENERIC_READ, FILE_SHARE_READ | FILE_SHARE_WRITE, nullptr, OPEN_EXISTING, 0, nullptr);
    if (files[0] == INVALID_HANDLE_VALUE) files[0] = nothing;
    for (const HANDLE h : files) SetHandleInformation(h, HANDLE_FLAG_INHERIT, HANDLE_FLAG_INHERIT); // it gets these and no others
    SIZE_T size = 0;
    InitializeProcThreadAttributeList(nullptr, 1, 0, &size);
    std::string room(size, '\0');
    const auto list = reinterpret_cast<LPPROC_THREAD_ATTRIBUTE_LIST>(room.data());
    STARTUPINFOEXW how{};
    how.StartupInfo.cb = sizeof how;
    how.StartupInfo.dwFlags = STARTF_USESTDHANDLES;
    how.StartupInfo.hStdInput = files[0];
    how.StartupInfo.hStdOutput = files[1];
    how.StartupInfo.hStdError = files[2];
    how.lpAttributeList = list;
    PROCESS_INFORMATION p{};
    bool good = InitializeProcThreadAttributeList(list, 1, 0, &size);
    if (good) {
        good = UpdateProcThreadAttribute(list, 0, PROC_THREAD_ATTRIBUTE_HANDLE_LIST, files.data(), files.size() * sizeof(HANDLE), nullptr, nullptr) &&
               CreateProcessW(program.c_str(), line.data(), nullptr, nullptr, TRUE, CREATE_SUSPENDED | CREATE_NO_WINDOW | EXTENDED_STARTUPINFO_PRESENT,
                              nullptr, nullptr, &how.StartupInfo, &p);
        DeleteProcThreadAttributeList(list);
    }
    for (const HANDLE h : files) SetHandleInformation(h, HANDLE_FLAG_INHERIT, 0);
    CloseHandle(nothing);
    if (!good) return nullptr;
    const HANDLE job = CreateJobObjectW(nullptr, nullptr);
    JOBOBJECT_EXTENDED_LIMIT_INFORMATION limit{};
    limit.BasicLimitInformation.LimitFlags = JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE; // also if this program ends without a word
    SetInformationJobObject(job, JobObjectExtendedLimitInformation, &limit, sizeof limit);
    AssignProcessToJobObject(job, p.hProcess);
    ResumeThread(p.hThread);
    CloseHandle(p.hThread);
    return new Running{p.hProcess, job};
}
} // namespace

Child::Child(const std::vector<std::string>& v, int input, int more) {
    int a[2], b[2];
    if (pipe(a)) throw std::runtime_error("no pipe");
    if (pipe(b)) {
        close(a[0]);
        close(a[1]);
        throw std::runtime_error("no pipe");
    }
    out = a[0];
    error = b[0];
    std::vector<std::string> all = v;
    std::vector<HANDLE> files{input < 0 ? INVALID_HANDLE_VALUE : handle(input), handle(a[1]), handle(b[1])};
    if (more >= 0) { // files have no numbers for other programs here, so it gets the handle, and that is its last word
        files.push_back(handle(more));
        all.push_back(std::to_string(reinterpret_cast<uintptr_t>(files.back())));
    }
    Running* const r = start(all, files);
    close(a[1]);
    close(b[1]);
    if (!r) {
        close(out);
        close(error);
        throw std::runtime_error("the program " + v[0] + " is not installed");
    }
    id = reinterpret_cast<pid_t>(r);
}

Child::~Child() {
    stop();
    close(out);
    wait(3);
    close(error);
}

ssize_t Child::read(char* to, size_t most, double seconds) {
    using Clock = std::chrono::steady_clock;
    const auto start = Clock::now();
    for (DWORD pause = 1;; pause = std::min<DWORD>(pause + 1, 10)) {
        DWORD there = 0, k = 0;
        const bool open = PeekNamedPipe(handle(out), nullptr, 0, nullptr, &there, nullptr);
        listen();
        if (!open) return 0;
        if (there) return ReadFile(handle(out), to, DWORD(std::min<size_t>(most, there)), &k, nullptr) ? ssize_t(k) : 0;
        if (std::chrono::duration<double>(Clock::now() - start).count() >= seconds) return -1;
        Sleep(pause);
    }
}

bool Child::listen() {
    char s[1024];
    DWORD there = 0, k = 0;
    bool any = false;
    for (; PeekNamedPipe(handle(error), nullptr, 0, nullptr, &there, nullptr) && there &&
           ReadFile(handle(error), s, DWORD(std::min<size_t>(there, sizeof s)), &k, nullptr) && k; any = true)
        words.append(s, k);
    std::erase(words, '\r');
    if (words.size() > 4096) words.erase(0, words.size() - 4096);
    return any;
}

void Child::stop() {
    if (id != -1) TerminateJobObject(of(id)->job, STOPPED);
}

int Child::wait(double seconds) {
    using Clock = std::chrono::steady_clock;
    // It can only end if somebody takes what it writes.
    for (const auto start = Clock::now(); id != -1; listen()) {
        Running* const r = of(id);
        if (std::chrono::duration<double>(Clock::now() - start).count() > seconds) TerminateJobObject(r->job, KILLED);
        if (WaitForSingleObject(r->process, listen() ? 0 : 5) != WAIT_OBJECT_0) continue;
        DWORD code = 0;
        GetExitCodeProcess(r->process, &code); // below zero, too, if it has crashed
        result = code == STOPPED ? -SIGTERM : code == KILLED ? -9 : int(code);
        CloseHandle(r->process);
        CloseHandle(r->job);
        delete r;
        id = -1;
    }
    return result;
}

void launch(const std::vector<std::string>& words) {
    if (words.size() == 2 && words[0] == "xdg-open") browse(words[1]); // nothing else is started this way
}

std::string own_folder() {
    std::wstring o(32768, L'\0');
    o.resize(GetModuleFileNameW(nullptr, o.data(), DWORD(o.size())));
    const std::string path = slashes(narrow(o));
    return path.substr(0, path.rfind('/'));
}
} // namespace zd
