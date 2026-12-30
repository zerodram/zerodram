// The functions of POSIX that this program uses, for Windows. build.sh puts this file before all others.
//
// Numbers of files, connections and pipes come from a table of our own, not from the C library: its functions cannot read at a place of
// a file while another thread does, and a file that is open could not be deleted or renamed. All names are UTF-8, with slashes.
#pragma once
#include <cerrno>
#include <csignal>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <ctime>
#include <fcntl.h>
#include <io.h>
#include <process.h>
#include <string>
#include <sys/stat.h>
#include <sys/time.h>
#include <sys/types.h>
#include <unistd.h>

// open(), close(), read() and write() have the names and types of the C library, and posix.cpp replaces them. The others would not fit.
#undef O_CLOEXEC
#define O_CLOEXEC 0 // no program that is started gets our files
#define O_NONBLOCK 0x100000
#define F_SETFD 2
#define F_SETFL 4
#define FD_CLOEXEC 1
inline int zd_fcntl(int, int, ...) { return 0; }
#define fcntl zd_fcntl

struct zd_stat {
    uint64_t st_dev, st_ino;
    uint32_t st_mode, st_nlink;
    int64_t st_size, st_blocks; // blocks of 512 bytes that the file has on the disk
    timespec st_mtim;
};
int zd_stat(const char* path, struct zd_stat* to);
int zd_lstat(const char* path, struct zd_stat* to);
int zd_fstat(int file, struct zd_stat* to);
#undef stat
#undef fstat
#undef lstat
#undef st_mtime
#define stat zd_stat
#define fstat zd_fstat
#define lstat zd_lstat
#define st_mtime st_mtim.tv_sec
#ifndef S_IFLNK
#define S_IFLNK 0xa000
#endif
#undef S_ISLNK
#define S_ISLNK(m) (((m) & 0xf000) == S_IFLNK)

int zd_access(const char* path, int how);
int zd_dup(int file);
int zd_ftruncate(int file, int64_t size);
int zd_isatty(int file);
int64_t zd_lseek(int file, int64_t to, int from);
int zd_mkdir(const char* path, int mode);
int zd_mkstemp(char* name);
int zd_rename(const char* from, const char* to);
int zd_rmdir(const char* path);
int zd_unlink(const char* path);
#undef access
#undef dup
#undef ftruncate
#undef isatty
#undef lseek
#undef mkdir
#undef mkstemp
#undef rename
#undef rmdir
#undef unlink
#define access zd_access
#define dup zd_dup
#define ftruncate zd_ftruncate
#define isatty zd_isatty
#define lseek zd_lseek
#define mkdir zd_mkdir
#define mkstemp zd_mkstemp
#define rename zd_rename
#define rmdir zd_rmdir
#define unlink zd_unlink

ssize_t zd_pread(int file, void* to, size_t n, int64_t at);
ssize_t zd_pwrite(int file, const void* from, size_t n, int64_t at);
int zd_fsync(int file);
int zd_pipe(int (&ends)[2]);
int zd_symlink(const char* to, const char* path); // or another name of the same file, if this computer lets only administrators make links
char* zd_realpath(const char* path, char* to);
int zd_utimes(const char* path, const timeval* when); // when: always null, for now
#define pread zd_pread
#define pwrite zd_pwrite
#define fsync zd_fsync
#define pipe zd_pipe
#define symlink zd_symlink
#define realpath zd_realpath
#define utimes zd_utimes

#define POSIX_FADV_WILLNEED 3
#define POSIX_FADV_DONTNEED 4
inline int zd_fadvise(int, int64_t, int64_t, int) { return 0; }
#define posix_fadvise zd_fadvise
#define FALLOC_FL_KEEP_SIZE 1
#define FALLOC_FL_PUNCH_HOLE 2
int zd_fallocate(int file, int how, int64_t at, int64_t n);
#define fallocate zd_fallocate

#define _SC_PAGESIZE 1
#define _SC_PHYS_PAGES 2
long zd_sysconf(int what);
#define sysconf zd_sysconf

#define SIGPIPE 13
struct zd_sigaction {
    void (*sa_handler)(int);
};
int zd_sigaction(int number, const struct zd_sigaction* how, struct zd_sigaction* before);
inline void zd_signal(int, void (*)(int)) {} // only for SIGPIPE, which does not exist here
#define sigaction zd_sigaction
#define signal zd_signal

namespace zd {
std::string slashes(std::string path); // the usual slashes in place of those of Windows
bool absolute(const std::string& path);
std::string known_folder(const char* variable, const char* more); // slashes, and nothing at the end. Empty: there is no such variable
bool ask_line(std::string& line); // of the standard input, also from a window
void browse(const std::string& page);
bool own_window();     // was the program started with a double click?
void prepare_window(); // it shows colours, and letters of all languages
bool port_in_use(int port);  // does a program of this computer listen there?

// window.cpp
bool windowed();                               // is this ZeroDRAM.exe, the program without a window of text?
bool alone(int port, const std::string& page); // is it the only one? If not, the window of the other one comes to the front
void show(const std::string& page);            // the chat, in a window of its own
void when_closed(void (*f)());                 // f runs when that window has been closed
void hand_over(const std::string& program);    // closes the window, and then this program starts
void alert(const std::string& why);            // tells why the program ends
bool visit(const std::string& link);           // another site, in the browser that somebody has chosen. False: that is no link
} // namespace zd
