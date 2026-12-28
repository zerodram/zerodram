#include <libproc.h>
#include <sys/resource.h>
#include <unistd.h>
double joules(void) { struct rusage_info_v6 r; return proc_pid_rusage(getpid(), RUSAGE_INFO_V6, (rusage_info_t*)&r) ? 0 : (double)r.ri_energy_nj * 1e-9; }
