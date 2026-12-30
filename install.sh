#!/bin/sh
# Installs the newest ZeroDRAM, or renews it: the app on a Mac, the program on Linux. Without a password, and without a trace elsewhere.
#
#   curl -fsSL https://raw.githubusercontent.com/zerodram/zerodram/main/install.sh | sh
#
# It loads one file of https://github.com/zerodram/zerodram/releases/latest, compares it with the checksums there, and puts it
#   on a Mac  into the applications (your own ones, if you may not change those of all users), and opens it
#   on Linux  into ~/.local/share/zerodram/program, with a link to it in ~/.local/bin
# Models and chats stay as they are. To remove it, delete the app, or this folder and the link.
# ZERODRAM_APPS: another folder for the app. ZERODRAM_FROM: another address for the files.
set -eu

stop() {
    echo "$*" >&2
    exit 1
}

sum() { if command -v sha256sum >/dev/null; then sha256sum "$1"; else shasum -a 256 "$1"; fi | cut -c1-64; }

# fetch FILE: from the release into $new, checked
fetch() {
    from=${ZERODRAM_FROM:-https://github.com/zerodram/zerodram/releases/latest/download}
    echo "Loading $1"
    curl -fL --progress-bar -o "$new/$1" "$from/$1" || stop "The download has failed. Is there a connection to the internet?"
    curl -fsSL -o "$new/SHA256SUMS" "$from/SHA256SUMS" || stop "The checksums cannot be loaded."
    want=$(awk -v name="$1" '$2 == name { print $1 }' "$new/SHA256SUMS")
    [ -n "$want" ] && [ "$(sum "$new/$1")" = "$want" ] || stop "The file is not the one of the release. Nothing has changed. Please try it again."
}

# place NEW TARGET: puts it there instead of what was there before
place() {
    if [ -e "$2" ]; then
        mv "$2" "$new/old" || stop "The version that is there cannot be replaced. On a Mac your terminal needs the permission for it: System Settings > Privacy & Security > App Management."
    fi
    mv "$1" "$2" && return
    if [ -e "$new/old" ]; then mv "$new/old" "$2"; fi
    stop "It cannot be put into its place: $2"
}

# room FOLDER: makes it, and an empty one in it for what is on its way
room() {
    command -v curl >/dev/null || stop "This needs curl."
    mkdir -p "$1"
    new=$(mktemp -d "$1/.zerodram.XXXXXX")
    trap 'rm -rf "$new"' EXIT
    trap 'exit 1' HUP INT TERM
}

mac() {
    [ "$(sw_vers -productVersion | cut -d. -f1)" -ge 12 ] || stop "ZeroDRAM needs macOS 12 or newer."
    to=${ZERODRAM_APPS:-/Applications}
    [ -w "$to" ] || [ -n "${ZERODRAM_APPS:-}" ] || to=$HOME/Applications
    app=$to/ZeroDRAM.app
    if pgrep -f "$app/Contents/MacOS/ZeroDRAM" >/dev/null; then stop "ZeroDRAM is open. Please close it, then start this again."; fi
    room "$to"
    fetch ZeroDRAM-mac.zip
    ditto -x -k "$new/ZeroDRAM-mac.zip" "$new/app"
    codesign --verify --deep --strict "$new/app/ZeroDRAM.app" || stop "The app is damaged. Nothing has changed."
    place "$new/app/ZeroDRAM.app" "$app"
    echo "$("$app/Contents/Helpers/zerodram" version) is in $to"
    if [ -t 1 ]; then open "$app"; fi
}

linux() {
    case $(uname -m) in
        x86_64 | amd64) kind=x86_64 ;;
        aarch64 | arm64) kind=aarch64 ;;
        *) stop "There is no finished program for $(uname -m). With a compiler: https://github.com/zerodram/zerodram#start" ;;
    esac
    to=${XDG_DATA_HOME:-$HOME/.local/share}/zerodram
    room "$to"
    fetch "ZeroDRAM-linux-$kind.tar.gz"
    tar xzf "$new/ZeroDRAM-linux-$kind.tar.gz" -C "$new"
    name=$("$new/ZeroDRAM/zerodram" version) || stop "The finished program does not run here, perhaps this Linux is too old for it. With a compiler: https://github.com/zerodram/zerodram#start"
    place "$new/ZeroDRAM" "$to/program"
    mkdir -p "$HOME/.local/bin"
    ln -sf "$to/program/zerodram" "$HOME/.local/bin/zerodram"
    case :$PATH: in *":$HOME/.local/bin:"*) run=zerodram ;; *) run=$HOME/.local/bin/zerodram ;; esac
    echo "$name is ready. This opens the chat in your browser:"
    echo "  $run serve --open"
}

# Nothing happens before the last line is here.
case $(uname -s) in
    Darwin) mac ;;
    Linux) linux ;;
    *) stop "On Windows, in PowerShell: irm https://raw.githubusercontent.com/zerodram/zerodram/main/install.ps1 | iex" ;;
esac
