// The program ZeroDRAM.exe: the same as zerodram.exe, but without a window of text. The chat has a window of its own, which the browser of
// Windows draws, and when that one has been closed, the program ends. This file is compiled for every processor of 64 bits.
#include "inside.hpp"
#include <algorithm>
#include <atomic>
#include <memory>
#include <objbase.h>
#include <shellapi.h>
#include <thread>
#include <vector>

namespace zd {
using windows::wide;

static bool italian() { return PRIMARYLANGID(GetUserDefaultUILanguage()) == LANG_ITALIAN; }

static void say(const wchar_t* en, const wchar_t* it, UINT icon) {
    MessageBoxW(nullptr, italian() ? it : en, L"ZeroDRAM", MB_OK | MB_SETFOREGROUND | icon);
}

void alert(const std::string& why) { MessageBoxW(nullptr, wide(why).c_str(), L"ZeroDRAM", MB_OK | MB_SETFOREGROUND | MB_ICONERROR); }

// Everything else needs these instructions, and would end without a word. So this comes before all other things that happen before main().
__attribute__((constructor(101))) static void instructions() {
    __builtin_cpu_init();
    if (__builtin_cpu_supports("avx2") && __builtin_cpu_supports("fma") && __builtin_cpu_supports("bmi2")) return;
    static const char EN[] = "ZeroDRAM needs a processor with the instructions AVX2 (Intel Core from 2013, AMD from 2015). This one does not have them.\n",
                      IT[] = "ZeroDRAM ha bisogno di un processore con le istruzioni AVX2 (Intel Core dal 2013, AMD dal 2015). Questo non le ha.\n";
    DWORD other[2], done;
    if (GetConsoleProcessList(other, 2) > 1) WriteFile(GetStdHandle(STD_ERROR_HANDLE), EN, sizeof EN - 1, &done, nullptr);
    else MessageBoxA(nullptr, italian() ? IT : EN, "ZeroDRAM", MB_OK | MB_SETFOREGROUND | MB_ICONERROR);
    ExitProcess(2);
}

bool visit(const std::string& link) {
    const auto begins = [&](const char* with) { return !link.rfind(with, 0); };
    const bool plain = std::all_of(link.begin(), link.end(), [](char c) { return c > ' ' && c < 127 && c != '"' && c != '<' && c != '>' && c != '\\'; });
    if (!plain || link.size() > 8000 || !(begins("https://") || begins("http://") || begins("mailto:"))) return false;
    std::thread([link] {
        CoInitializeEx(nullptr, COINIT_APARTMENTTHREADED | COINIT_DISABLE_OLE1DDE);
        INPUT nothing{}; // a mouse that has not moved: only the program of the last input may bring a window to the front
        nothing.type = INPUT_MOUSE;
        SendInput(1, &nothing, sizeof nothing);
        AllowSetForegroundWindow(ASFW_ANY);
        ShellExecuteW(nullptr, L"open", wide(link).c_str(), nullptr, nullptr, SW_SHOWNORMAL);
    }).detach();
    return true;
}

bool windowed() {
    const char* const p = reinterpret_cast<const char*>(GetModuleHandleW(nullptr));
    return reinterpret_cast<const IMAGE_NT_HEADERS*>(p + reinterpret_cast<const IMAGE_DOS_HEADER*>(p)->e_lfanew)->OptionalHeader.Subsystem == IMAGE_SUBSYSTEM_WINDOWS_GUI;
}

// The windows of the chat: those of the process, or, if that one has only told another one about the page, those with the name.
struct Windows {
    DWORD process = 0;
    std::vector<HWND> all;

    void look() {
        std::erase_if(all, [](HWND w) { return !IsWindow(w); });
        EnumWindows([](HWND w, LPARAM me) -> BOOL { return reinterpret_cast<Windows*>(me)->add(w), TRUE; }, reinterpret_cast<LPARAM>(this));
    }

private:
    void add(HWND w) {
        constexpr std::wstring_view NAME = L"ZeroDRAM"; // a chat has its title before it
        wchar_t kind[32], title[512];
        if (!IsWindowVisible(w) || !GetClassNameW(w, kind, 32) || std::wstring_view(kind) != L"Chrome_WidgetWin_1" || std::find(all.begin(), all.end(), w) != all.end()) return;
        DWORD of = 0;
        GetWindowThreadProcessId(w, &of);
        if (process ? of == process : std::wstring_view(title, size_t(GetWindowTextW(w, title, 512))).ends_with(NAME)) all.push_back(w);
    }
};

// Starts a browser that can show a page in a window of its own, like a program. Its folder is ours, so the chats stay when somebody cleans the browser.
static HANDLE start(const std::string& page) {
    const std::string home = known_folder("LOCALAPPDATA", "/ZeroDRAM/window");
    if (home.empty()) return nullptr;
    std::wstring folder = wide(home);
    std::replace(folder.begin(), folder.end(), L'/', L'\\');
    const std::wstring with = L"--app=" + wide(page) + L" --user-data-dir=\"" + folder +
                              L"\" --no-first-run --no-default-browser-check --disable-search-engine-choice-screen --edge-skip-compat-layer-relaunch"
                              L" --disable-background-mode --disable-component-update --disable-sync --disable-extensions --disable-features=Translate";
    for (const wchar_t* const browser : {L"msedge.exe", L"chrome.exe"}) {
        SHELLEXECUTEINFOW s{};
        s.cbSize = sizeof s;
        s.fMask = SEE_MASK_NOCLOSEPROCESS | SEE_MASK_NOASYNC | SEE_MASK_FLAG_NO_UI;
        s.lpVerb = L"open";
        s.lpFile = browser;
        s.lpParameters = with.c_str();
        s.nShow = SW_SHOWNORMAL;
        if (ShellExecuteExW(&s) && s.hProcess) return s.hProcess;
    }
    return nullptr;
}

// The icon in the middle of the screen, until the chat has its window: a browser can need some seconds the first time.
struct Icon {
    HWND window;

    Icon() {
        const int size = MulDiv(128, int(GetDpiForSystem()), 96);
        window = CreateWindowExW(WS_EX_LAYERED | WS_EX_TRANSPARENT | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE, L"STATIC", L"ZeroDRAM", WS_POPUP, 0, 0, size, size, nullptr, nullptr, nullptr, nullptr);
        BITMAPINFO of{};
        of.bmiHeader.biSize = sizeof of.bmiHeader;
        of.bmiHeader.biWidth = size;
        of.bmiHeader.biHeight = -size;
        of.bmiHeader.biPlanes = 1;
        of.bmiHeader.biBitCount = 32;
        void* pixels;
        const HDC paper = CreateCompatibleDC(nullptr);
        const HBITMAP picture = CreateDIBSection(paper, &of, DIB_RGB_COLORS, &pixels, nullptr, 0);
        const HGDIOBJ before = SelectObject(paper, picture);
        const auto icon = static_cast<HICON>(LoadImageW(GetModuleHandleW(nullptr), MAKEINTRESOURCEW(1), IMAGE_ICON, size, size, LR_DEFAULTCOLOR));
        DrawIconEx(paper, 0, 0, icon, size, size, 0, nullptr, DI_NORMAL);
        POINT at{(GetSystemMetrics(SM_CXSCREEN) - size) / 2, (GetSystemMetrics(SM_CYSCREEN) - size) / 2}, corner{};
        SIZE all{size, size};
        BLENDFUNCTION how{AC_SRC_OVER, 0, 255, AC_SRC_ALPHA};
        if (icon && UpdateLayeredWindow(window, nullptr, &at, &all, paper, &corner, 0, &how, ULW_ALPHA)) ShowWindow(window, SW_SHOWNOACTIVATE);
        SelectObject(paper, before);
        DeleteObject(picture);
        DeleteDC(paper);
        DestroyIcon(icon);
    }
    Icon(const Icon&) = delete;
    ~Icon() { hide(); }

    void hide() {
        if (window) DestroyWindow(window);
        window = nullptr;
    }
    static void wait(DWORD ms) { // and lets the system talk to the window meanwhile
        for (const ULONGLONG until = GetTickCount64() + ms; MsgWaitForMultipleObjects(0, nullptr, FALSE, ms, QS_ALLINPUT) == WAIT_OBJECT_0;) {
            for (MSG m; PeekMessageW(&m, nullptr, 0, 0, PM_REMOVE);) DispatchMessageW(&m);
            const ULONGLONG now = GetTickCount64();
            if (now >= until) return;
            ms = DWORD(until - now);
        }
    }
};

static void (*closed)() = nullptr;
static std::wstring next; // the program that comes after this one
static std::atomic<bool> leaves{false};

void when_closed(void (*f)()) { closed = f; }

void hand_over(const std::string& program) {
    next = windows::place(program);
    leaves = true; // see show()
    EnumWindows([](HWND w, LPARAM) -> BOOL { // or the chat is in a browser, and a message tells so
        DWORD of = 0;
        wchar_t kind[16];
        GetWindowThreadProcessId(w, &of);
        if (of == GetCurrentProcessId() && GetClassNameW(w, kind, 16) && std::wstring_view(kind) == L"#32770") PostMessageW(w, WM_CLOSE, 0, 0);
        return TRUE;
    }, 0);
}

static void finish() {
    if (!next.empty()) { // it waits until this one has ended, see alone()
        STARTUPINFOW how{};
        how.cb = sizeof how;
        PROCESS_INFORMATION p{};
        if (CreateProcessW(next.c_str(), nullptr, nullptr, nullptr, FALSE, 0, nullptr, nullptr, &how, &p)) CloseHandle(p.hThread), CloseHandle(p.hProcess);
    }
    closed();
    Sleep(5000); // usually the program has ended long before. Without a window nobody could end it, so it must not take longer
    TerminateProcess(GetCurrentProcess(), 0);
}

void show(const std::string& page) {
    std::thread([page] {
        CoInitializeEx(nullptr, COINIT_APARTMENTTHREADED | COINIT_DISABLE_OLE1DDE); // some browsers are started that way
        Icon icon;
        if (const HANDLE browser = start(page)) {
            Windows w;
            w.process = GetProcessId(browser);
            bool seen = false;
            for (int i = 0, gone = 0; seen || i < 300; i++, Icon::wait(200)) {
                if (w.process && WaitForSingleObject(browser, 0) == WAIT_OBJECT_0) w.process = 0;
                w.look();
                if (!w.all.empty()) seen = true, icon.hide();
                if (leaves)
                    for (const HWND one : w.all) PostMessageW(one, WM_CLOSE, 0, 0);
                gone = w.all.empty() ? gone + 1 : 0;
                if (seen && gone > 4) return finish();
            }
        } else
            ShellExecuteW(nullptr, L"open", wide(page).c_str(), nullptr, nullptr, SW_SHOWNORMAL);
        icon.hide();
        const std::wstring at = wide(page);
        say((L"ZeroDRAM is running, and the chat is in your browser: " + at + L"\n\nClose this window to end the program.").c_str(),
            (L"ZeroDRAM è in funzione e la chat è nel browser: " + at + L"\n\nChiudi questa finestra per terminare il programma.").c_str(), MB_ICONINFORMATION);
        finish();
    }).detach();
}

bool alone(int port, const std::string& page) {
    const HANDLE one = CreateMutexW(nullptr, FALSE, L"Local\\ZeroDRAM.window"); // whoever has it is the program. The system takes it back at the end
    Windows w;
    std::unique_ptr<Icon> icon;
    DWORD got;
    for (int i = 0; (got = WaitForSingleObject(one, 200)) == WAIT_TIMEOUT; i++, Icon::wait(0)) { // the other one runs, is just starting, or ending
        w.look();
        if (!w.all.empty()) {
            if (IsIconic(w.all[0])) ShowWindow(w.all[0], SW_RESTORE);
            SetForegroundWindow(w.all[0]);
            Icon::wait(500);
            if (IsWindow(w.all[0])) return false;
            continue; // somebody was just closing it
        }
        if (i > (port_in_use(port) ? 50 : 300)) break; // its page is somewhere else, or it hangs
        if (i == 1) icon = std::make_unique<Icon>();
    }
    for (int i = 0; port_in_use(port); i++, Icon::wait(200))
        if (got != WAIT_ABANDONED || i == 50) break; // abandoned: the other one has ended this moment, and its port goes last
    if (!port_in_use(port)) return true;
    if (const HANDLE browser = start(page)) CloseHandle(browser);
    else ShellExecuteW(nullptr, L"open", wide(page).c_str(), nullptr, nullptr, SW_SHOWNORMAL);
    return false;
}
} // namespace zd
