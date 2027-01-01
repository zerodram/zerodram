// How much power the engine draws.
//
// Somebody waits for the answer, so the threads of the engine ask the system for the fast cores. On a Mac with an Apple chip
// these draw about 15 watts together, and a notebook without a fan is hot after a minute or two. The slow cores of such a chip
// need less than half of the energy for the same work, and so do the fast ones with a lower clock. The system lets nobody choose
// a clock, but it chooses a low one if none of the threads says that somebody waits: with all of them in the class of long tasks
// the engine writes two thirds of the words with less than half of the power. One thread in a higher class is enough to raise the
// clock of all fast cores, and they share the work with it, so the power doubles and little is gained. So there are three steps,
// and all threads take them together: full power, the low clock, and the slow cores alone. The results are the same, and the step
// can change at any time.
//
// There are more threads than those that ask for the fast cores: two for the cores that nobody else needs at the moment. They are in
// the class of long tasks at most, so every other program comes first there. With them a pass for two tokens takes 7% less time and
// 6% less energy.
//
// The same step draws 3 watts or 9, by what the system thinks of the computer at that time. So the engine looks ten times a
// second at the energy that it has used, and goes to another step until the power is the right one. Between two steps it changes
// back and forth. It never pauses.
//
// The right one is what keeps the chip at a temperature, a lower one for ZD_COOL than for ZD_AUTO. Once a second the engine
// asks the sensors of the chip. While it is cooler than that, more power is allowed, all of it at the beginning of ZD_AUTO. So a
// short answer comes at full speed, a long one gets slower little by little, and in a cool room, or in a case with a fan, everything is
// faster. If the sensors tell nothing there is an account of the heat: what this process draws goes in, what a case gives
// away goes out, and as long as there is room more power is allowed.
//
// ZD_AUTO also asks who waits. Nobody does for a text that is read ahead: that stays a little cooler, and never gets more than the low
// clock. For the first words of an answer somebody does, so for some seconds all of the power is allowed, up to a higher temperature.
// In that time the chip gets warm, but not the computer. While the neural engine works, the hottest place is there, and the cores cannot
// change that: the same text takes the same energy at every step, and with a lower one only more time. So everything is allowed then.
#pragma once
#include <algorithm>
#include <atomic>

namespace zd {
class Power {
public:
    static constexpr int READER = -1; // a thread that reads from the disk or does something small

    static void set(int mode); // ZD_FULL, ZD_AUTO or ZD_COOL, for the whole process
    static int mode() { return wish.load(std::memory_order_relaxed); }
    static bool works(); // on this computer. Elsewhere nothing changes
    // So many threads of a pool ask for the fast cores. Those with the next numbers never do.
    static const int front;
    // Are there threads in a lower class now?
    static bool low() { return step.load(std::memory_order_relaxed) < TOP; }

    // A thread of the engine begins to work: the number of one that works on a pass, from 1 on.
    static void follow(int id = READER) {
        static thread_local int now = -1;
        if (const int to = place(id); to != now) enter(now = to);
    }

    // The thread of a caller works, too, during a pass. It has the number 0.
    class Guest {
    public:
        Guest();
        ~Guest();
        Guest(const Guest&) = delete;
        Guest& operator=(const Guest&) = delete;

    private:
        friend class Power;
        void follow();
        [[maybe_unused]] int own = 0, now = 0; // its class before, and now. 0: it stays as it is
    };

    // In the middle of a pass: is it time for another step?
    static void look() {
        if (mode()) steer();
    }

    // Somebody waits for the first words from now on, for so many seconds.
    static void hurry(int seconds);
    // Does nobody wait for the next pass? Who says so looks again afterwards: somebody may have come, and called hurry() just before.
    static void ahead(bool yes) { later.exchange(yes, std::memory_order_acq_rel); }

    // While there is one, the neural engine works for a pass.
    struct Neural {
        Neural() { neural.fetch_add(1, std::memory_order_relaxed); }
        ~Neural() { neural.fetch_sub(1, std::memory_order_relaxed); }
        Neural(const Neural&) = delete;
    };

    // Is this thread on one of the slow cores now?
    static bool slow();

    // The energy that this process has used, in joules. 0: unknown.
    static double joules();
    // For tests: as if the process had used more, and the chip had this temperature. 0: what the sensors say. Less: as if
    // there were none.
    static void warm(double joules, float degrees);

private:
    // Classes of a thread. The steps have the same numbers.
    enum Place { SLOW, LOW, FAST };
    static constexpr int TOP = FAST;

    static int place(int id) {
        const int now = step.load(std::memory_order_relaxed);
        return id == READER ? std::max(now, int(LOW)) : id < front ? now : std::min(now, int(LOW));
    }

    static std::atomic<int> wish, step, neural;
    static std::atomic<bool> later;
    static thread_local Guest* guest;
    static void steer();
    static void enter(int place);
};
} // namespace zd
