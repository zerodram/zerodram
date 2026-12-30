// See ../posix.hpp. Connections have numbers in the table of open files, and never let a thread wait.
#pragma once
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <winsock2.h>
#include <ws2tcpip.h>
#undef ABSOLUTE
#undef DELETE
#undef ERROR
#undef IN
#undef OUT
#undef RELATIVE
#undef TEXT
#undef far
#undef interface
#undef near
#undef small

struct zd_pollfd {
    int fd;
    short events, revents;
};
int zd_accept(int door, sockaddr* who, int* size);
int zd_bind(int s, const sockaddr* at, size_t size);
int zd_listen(int s, int waiting);
int zd_poll(zd_pollfd* p, int count, int milliseconds);
ssize_t zd_recv(int s, void* to, size_t n, int how);
ssize_t zd_send(int s, const void* from, size_t n, int how);
int zd_setsockopt(int s, int level, int name, const void* value, size_t size);
int zd_shutdown(int s, int how);
int zd_socket(int family, int kind, int protocol);
#define MSG_DONTWAIT 0
#define SHUT_WR SD_SEND
#define accept zd_accept
#define bind zd_bind
#define listen zd_listen
#define poll zd_poll
#define pollfd zd_pollfd
#define recv zd_recv
#define send zd_send
#define setsockopt zd_setsockopt
#define shutdown zd_shutdown
#define socket zd_socket
