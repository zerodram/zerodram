"""What the system says about memory, the disk and the programs that run: the same for macOS, Linux and Windows. All sizes are in bytes."""
import ctypes as C
import os
import re
import subprocess
import sys

MAC, WINDOWS = sys.platform == 'darwin', sys.platform == 'win32'


def output(*args):
    return subprocess.run(args, capture_output=True, text=True).stdout.strip()


def lines(path):
    """{name: number} of a file of Linux with lines such as 'Name: 12 kB'."""
    with open(path) as f:
        return {k: int(n) * (1024 if unit else 1) for k, n, unit in re.findall(r'^([\w()]+):\s+(\d+)( kB)?', f.read(), re.M)}


if WINDOWS:
    N, D, Q = C.c_size_t, C.c_uint32, C.c_uint64
    kernel, native = C.WinDLL('kernel32', use_last_error=True), C.WinDLL('ntdll')
    kernel.OpenProcess.restype = kernel.CreateToolhelp32Snapshot.restype = kernel.GetCurrentProcess.restype = C.c_void_p
    kernel.OpenProcess.argtypes, kernel.CloseHandle.argtypes = (D, C.c_int, D), (C.c_void_p,)

    class Memory(C.Structure):  # MEMORYSTATUSEX
        _fields_ = [('size', D), ('load', D)] + [(k, Q) for k in ('total', 'available', 'page_total', 'page_available', 'v_total', 'v_available', 'more')]

    class System(C.Structure):  # PERFORMANCE_INFORMATION, in pages
        _fields_ = [('size', D)] + [(k, N) for k in ('committed', 'limit', 'peak', 'total', 'available', 'cache', 'kernel', 'paged', 'nonpaged', 'page')] + [('n', D * 3)]

    class Swap(C.Structure):  # SYSTEM_PAGEFILE_INFORMATION, in pages
        _fields_ = [('next', D), ('total', D), ('used', D), ('peak', D), ('length', C.c_uint16 * 2), ('name', C.c_void_p)]

    class Counted(C.Structure):  # PROCESS_MEMORY_COUNTERS
        _fields_ = [('size', D), ('faults', D)] + [(k, N) for k in ('peak_set', 'set', 'a', 'b', 'c', 'd', 'private', 'peak_private')]

    class Entry(C.Structure):  # PROCESSENTRY32
        _fields_ = [('size', D), ('usage', D), ('pid', D), ('heap', N), ('module', D), ('threads', D), ('parent', D), ('priority', C.c_int32), ('flags', D), ('name', C.c_char * 260)]


def memory():
    """What the computer has of each kind. stored: what programs have in the compressor and in the swap file, before it was packed. taken: what programs,
    the system and the copies of files take. Copies that Windows would give away at once count as free there, as nobody can ask how large they are."""
    if MAC:
        v = {k.strip('" '): int(n) for k, n in re.findall(r'^(.+?):\s+(\d+)\.$', output('vm_stat'), re.M)}
        names = dict(free='Pages free', ready='Pages speculative', wired='Pages wired down', anonymous='Anonymous pages', files='File-backed pages',
                     stored='Pages stored in compressor', packed='Pages occupied by compressor')
        v = {k: os.sysconf('SC_PAGE_SIZE') * v[n] for k, n in names.items()}
        v['swap'] = round(float(re.search(r'used = ([\d.]+)M', output('sysctl', '-n', 'vm.swapusage'))[1]) * 1048576)
        return dict(v, taken=v['wired'] + v['anonymous'] + v['stored'] + v['files'])
    if WINDOWS:
        m, s, p = Memory(size=C.sizeof(Memory)), System(size=C.sizeof(System)), C.create_string_buffer(4096)
        kernel.GlobalMemoryStatusEx(C.byref(m))
        kernel.K32GetPerformanceInfo(C.byref(s), s.size)
        swap = 0 if native.NtQuerySystemInformation(18, p, len(p), None) else Swap.from_buffer(p).used * s.page
        return dict(free=m.available, committed=s.committed * s.page, wired=s.kernel * s.page, stored=swap, swap=swap, taken=m.total - m.available + swap)
    v = lines('/proc/meminfo')
    swap = v['SwapTotal'] - v['SwapFree']
    out = dict(free=v['MemFree'], wired=v['Slab'] + v['KernelStack'] + v['PageTables'] + v['Shmem'], anonymous=v['AnonPages'], files=v['Buffers'] + v['Cached'] - v['Shmem'],
               stored=swap, swap=swap)
    return dict(out, taken=v['MemTotal'] - v['MemFree'] + swap)


def parents():
    """{process: the one that has started it}"""
    if not WINDOWS:
        return dict(map(int, x.split()) for x in output('ps', '-axo', 'pid=,ppid=').splitlines())
    out, e, h = {}, Entry(size=C.sizeof(Entry)), C.c_void_p(kernel.CreateToolhelp32Snapshot(2, 0))
    go = kernel.Process32First(h, C.byref(e))
    while go:
        out[e.pid] = e.parent
        go = kernel.Process32Next(h, C.byref(e))
    kernel.CloseHandle(h)
    return out


def counted(pid):
    """What the system has counted for a process until now: memory without its files, at most or, on Linux, now, and bytes from the disk and to it.
    Windows does not count what a process reads by touching a mapped file."""
    if MAC:
        b = C.create_string_buffer(1024)
        if C.CDLL(None).proc_pid_rusage(pid, 6, b):
            return dict(process=0, read=0, written=0)
        v = (C.c_uint64 * 42).from_buffer(b, 16)  # rusage_info_v6 after its first 16 bytes
        return dict(process=v[28], read=v[16], written=v[17])
    if WINDOWS:
        h, m, io = kernel.OpenProcess(0x1000, 0, pid), Counted(size=C.sizeof(Counted)), (C.c_uint64 * 6)()
        if h:
            kernel.K32GetProcessMemoryInfo(C.c_void_p(h), C.byref(m), m.size)
            kernel.GetProcessIoCounters(C.c_void_p(h), io)
            kernel.CloseHandle(h)
        return dict(process=m.peak_private, read=io[3], written=io[4])
    try:
        s, io = lines(f'/proc/{pid}/status'), lines(f'/proc/{pid}/io')
        return dict(process=s.get('RssAnon', 0) + s.get('RssShmem', 0) + s.get('VmSwap', 0), read=io['read_bytes'], written=io['write_bytes'])
    except (OSError, KeyError):  # it has ended, or belongs to somebody else
        return dict(process=0, read=0, written=0)


def forget(path):
    """See common.py, which has it for a Mac."""
    if WINDOWS:  # there is nothing for a single file. All copies that nobody uses go, if an administrator asks for it
        token, right = C.c_void_p(), (D * 4)(1, 13, 0, 2)  # SeProfileSingleProcessPrivilege
        security = C.WinDLL('advapi32')
        security.OpenProcessToken(C.c_void_p(kernel.GetCurrentProcess()), 0x28, C.byref(token))
        security.AdjustTokenPrivileges(token, 0, right, 0, None, None)
        kernel.CloseHandle(token)
        for what in 3, 4:  # what has to be written before, and then all that is ready to be used for something else
            if native.NtSetSystemInformation(80, C.byref(C.c_int(what)), 4):
                return print('Windows keeps its copies of files: only an administrator can change that', file=sys.stderr)
    else:
        with open(path, 'rb') as f:
            os.posix_fadvise(f.fileno(), 0, 0, os.POSIX_FADV_DONTNEED)


def processor():
    if MAC:
        return output('sysctl', '-n', 'machdep.cpu.brand_string')
    if WINDOWS:
        import winreg
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r'HARDWARE\DESCRIPTION\System\CentralProcessor\0') as k:
            return winreg.QueryValueEx(k, 'ProcessorNameString')[0].strip()
    with open('/proc/cpuinfo') as f:
        name = re.search(r'^model name\s*:\s*(.*)', f.read(), re.M)
    return name[1] if name else (re.search(r'Model name:\s*(.*)', output('lscpu')) or ['', 'unknown'])[1]


def installed():
    """The memory of the computer."""
    if WINDOWS:
        m = Memory(size=C.sizeof(Memory))
        kernel.GlobalMemoryStatusEx(C.byref(m))
        return m.total
    return os.sysconf('SC_PAGE_SIZE') * os.sysconf('SC_PHYS_PAGES')


def disk(path, piece=1 << 21, total=1 << 30):
    """Bytes per second from random places of a file, one after the other and past the copies of the system, in pieces as large as experts."""
    import mmap
    import random
    import time
    n = max(1, os.path.getsize(path) - piece) >> 14
    places, room = [random.randrange(n) << 14 for _ in range(total // piece)], mmap.mmap(-1, piece)
    if WINDOWS:
        kernel.CreateFileW.restype, kernel.CreateFileW.argtypes = C.c_void_p, (C.c_wchar_p, D, D, C.c_void_p, D, D, C.c_void_p)
        kernel.SetFilePointerEx.argtypes = C.c_void_p, C.c_int64, C.c_void_p, D
        kernel.ReadFile.argtypes = C.c_void_p, C.c_void_p, D, C.c_void_p, C.c_void_p
        h, at_, got = kernel.CreateFileW(path, 0x80000000, 7, None, 3, 0x20000000, None), C.addressof(C.c_char.from_buffer(room)), D()  # FILE_FLAG_NO_BUFFERING
        start = time.perf_counter()
        for at in places:
            if not kernel.SetFilePointerEx(h, at, None, 0) or not kernel.ReadFile(h, at_, piece, C.byref(got), None):
                raise C.WinError(C.get_last_error())
        spent = time.perf_counter() - start
        kernel.CloseHandle(h)
        return round(total / spent)
    f = os.open(path, os.O_RDONLY | getattr(os, 'O_DIRECT', 0))
    if MAC:
        import fcntl
        fcntl.fcntl(f, fcntl.F_NOCACHE, 1)
    start = time.perf_counter()
    for at in places:
        os.preadv(f, [room], at)
    spent = time.perf_counter() - start
    os.close(f)
    return round(total / spent)
