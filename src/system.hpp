// What the system says about memory.
#pragma once
#include <cstdint>

namespace zd {
// Memory of this process in bytes, and the most until now. On Linux the second one also counts pages of files. -1: unknown.
int64_t footprint();
int64_t footprint_peak();
// How much the system has taken away from this process because it needs memory: pages that it has packed or moved to the
// disk. On a Mac the sum of all times, elsewhere what is there now.
int64_t displaced();
// The memory of the computer. On Linux less, if this process belongs to a group, such as a container, that may only have less. 0: unknown.
int64_t installed();
// Is there nearly no memory left that a program could get? On a Mac: does the system want some back?
bool exhausted();
// Free memory on a Mac, without the last eighth of what the computer has: nobody misses it. Elsewhere 0.
int64_t unused();

// How the other programs of this computer are doing. Linux and Windows tell only the first one, and there it counts old pages of files, too.
struct Neighbours {
    int64_t room = 0; // free memory without what should stay free, so other programs get some at once. When nearly nothing is left, the
                      // system packs the pages of programs, although there are still old ones of files. Below zero: so much is missing
    int64_t files = 0; // pages of files that the system could take, those of this process, too
    int64_t back = 0; // bytes of theirs that the system had packed and that they needed again or gave up, since the computer was started
    int64_t packed = 0; // and bytes that it has packed, those of this process, too
    bool known = false; // this system tells it
    int64_t least = 0; // a sixteenth of what the computer has: less than that for the files of all programs would make it slow
    int64_t programs = 0; // memory of theirs that is not packed, without files
    int64_t calm = 0; // bytes that this process may hold more before the system warns all programs, below zero: too many. It does so when
                      // what is packed takes more memory than all that it could still take
};
Neighbours neighbours();
// For tests: neighbours() says this, null: the truth again. pretended(): does it?
void pretend(const Neighbours*);
bool pretended();
// What this thread reads from the disk can wait for what others read.
void patient(bool);
} // namespace zd
