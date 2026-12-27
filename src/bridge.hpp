// The way from the passes to the neural engine: memory for inputs, weights and results that both share, and a thread that waits for
// the engine while the others prepare the next product. Products are cut into pieces that suit it.
//
// Only ARM processors have such a neighbour. On the others this and the files that use it are empty.
#pragma once
#include "experts.hpp"
#include "model.hpp"
#include "neural.hpp"
#include "power.hpp"
#include "system.hpp"
#include <chrono>
#include <cmath>
#include <condition_variable>
#include <cstdlib>
#include <cstring>
#include <deque>
#include <dlfcn.h>
#include <limits>
#include <map>
#include <mutex>
#include <pthread.h>
#include <thread>
#include <tuple>

namespace zd {
#ifdef __aarch64__
class Bridge {
public:
    using Sheet = Neural::Sheet;
    static constexpr int BLOCK = 1024, INNER = 2048;          // most rows and inputs of a product, see sweep.hpp
    enum Role { ROWS, FIRST, RESULTS, UNITS, SECOND, SUMS }; // of the sheets for experts, see fleet.hpp

    // Whoever catches it can do the same without the neural engine, which nobody asks again.
    struct Failure : std::runtime_error {
        using std::runtime_error::runtime_error;
    };
    // There is no memory for so many rows. Nothing has begun yet, and fewer may do.
    struct Full : Failure {
        using Failure::Failure;
    };

    // How many of `left` rows go through the layers together, or 0: all of them, or a part that leaves enough for the next one.
    // The memory is for `fixed` bytes, for `each` of these rows, and for what the conversation keeps of all that are left.
    static int part(size_t have, size_t fixed, size_t each, size_t keeps, int left, int least) {
        fixed += size_t(left) * keeps + BUSY;
        int64_t fit = have > fixed ? int64_t((have - fixed) / each) : 0;
        if (fit >= left) return left;
        if (left >= 2 * least) fit = std::min<int64_t>(fit, left - least);
        fit = fit / BLOCK * BLOCK;
        return fit < least ? 0 : int(fit);
    }

    // Null if there is none.
    static std::shared_ptr<Bridge> make() {
        const char* const path = std::getenv("ZERODRAM_NEURAL");
#ifdef __APPLE__
        setenv("CFLOG_FORCE_DISABLE_STDERR", "YES", 0); // else Core ML writes hundreds of lines to the terminal of Python
        void* const p = dlopen(path ? path : beside("libzerodram_neural.dylib").c_str(), RTLD_NOW | RTLD_LOCAL);
#else
        void* const p = path ? dlopen(path, RTLD_NOW | RTLD_LOCAL) : nullptr;
#endif
        const auto f = p ? reinterpret_cast<decltype(zd_neural)*>(dlsym(p, "zd_neural")) : nullptr;
        Neural* const n = f ? f() : nullptr;
        return n ? std::make_shared<Bridge>(n) : nullptr;
    }

    explicit Bridge(Neural* n) : engine(n), thread([this] { serve(); }) {}

    ~Bridge() {
        {
            std::lock_guard<std::mutex> g(lock);
            over = true;
        }
        change.notify_all();
        thread.join();
    }

    // The sheets of a text have room for so many rows of it at once: a short one leaves more memory to the experts.
    static constexpr int FULL = 4096;
    static int roomy(int rows) { return rows <= BLOCK ? BLOCK : rows <= 2 * BLOCK ? 2 * BLOCK : FULL; }

    // A text that uses the engine, one at a time. It needs bytes(room) in place of experts, for sheets with this room and for the
    // rest. They stay here for a moment after it, because its next part may follow, and because the system needs a second to take
    // the memory of the sheets back. So a short text uses the ones of a long one that are still here.
    class Text {
    public:
        template <class Fn> Text(Bridge& b, Purse* from, int rows, Fn&& need, const int32_t* cancel) : way(b), alone(b.text) {
            std::unique_lock<std::mutex> g(way.lock);
            way.change.wait(g, [&] { return way.stage < GOES; });
            const int before = way.owed > OWN ? way.room : 0;
            way.room = std::max(before, roomy(rows));
            size_t bytes = need(way.room) + BUSY;
            if (before && way.room > before) bytes += way.owed; // they have other sizes
            if (from && bytes > way.owed) {
                if (!from->lend(bytes - way.owed)) throw Full("there is no memory for a long text");
                way.lender = from;
                way.owed = bytes;
            }
            way.stage = WORKS;
            way.cancel = cancel;
            way.engine->wake();
        }
        ~Text() {
            way.settle();
            way.x.clear();
            way.cancel = nullptr;
            std::lock_guard<std::mutex> g(way.lock);
            way.stage = RESTS;
            way.since = std::chrono::steady_clock::now();
            way.change.notify_all();
        }
        Text(const Text&) = delete;

    private:
        Bridge& way;
        const std::lock_guard<std::mutex> alone;
        const Power::Neural neural;
    };
    bool idle() {
        std::lock_guard<std::mutex> g(lock);
        return stage == FREE;
    }
    // Bytes that are still here from the last one. If they are on their way back, it waits for that.
    size_t kept() {
        std::unique_lock<std::mutex> g(lock);
        change.wait(g, [&] { return stage < GOES; });
        return owed;
    }
    // For somebody who needs these bytes: waits until the system has them back. False: there are none.
    bool leaves() {
        std::unique_lock<std::mutex> g(lock);
        if (stage < RESTS || owed <= OWN) return false;
        stage = std::max(stage, GOES);
        change.notify_all();
        change.wait(g, [&] { return stage < GOES; });
        return true;
    }

    // The same memory for the same question.
    const Sheet& sheet(int role, int index, int high, int wide) {
        std::lock_guard<std::mutex> g(memory);
        Sheet& s = sheets[{role, index, high, wide}];
        if (const char* const e = s.p ? nullptr : engine->sheet(high, wide, s)) stop(e);
        return s;
    }
    // Forgets the sheets of a role from this one on.
    void forget(int role, int index) {
        std::lock_guard<std::mutex> g(memory);
        for (auto i = sheets.lower_bound({role, index, 0, 0}); i != sheets.end() && std::get<0>(i->first) == role; i = sheets.erase(i)) engine->forget(i->second);
    }

    static float16_t* row(const Sheet& s, int r) { return static_cast<float16_t*>(s.p) + size_t(r) * s.stride; }

    // Starts a job, and waits for the one with this number.
    int64_t start(std::function<const char*(Neural&)> f) {
        std::lock_guard<std::mutex> g(lock);
        queue.push_back(std::move(f));
        change.notify_all();
        return ++asked;
    }
    void finish(int64_t number) {
        std::unique_lock<std::mutex> g(lock);
        change.wait(g, [&] { return done >= number; });
        if (wrong) throw Failure(wrong);
    }
    [[noreturn]] void stop(const char* why) {
        {
            std::lock_guard<std::mutex> g(lock);
            broken(why);
        }
        throw Failure(why);
    }
    bool ready(int64_t number) {
        std::lock_guard<std::mutex> g(lock);
        return done >= number;
    }
    // Waits for all jobs.
    void settle() {
        std::unique_lock<std::mutex> g(lock);
        change.wait(g, [&] { return done == asked; });
    }
    // After a failure the processor computes alone, for some minutes.
    bool good() {
        std::lock_guard<std::mutex> g(lock);
        if (wrong && done == asked && std::chrono::steady_clock::now() > again) wrong = nullptr;
        return !wrong;
    }

    // Work of the processor for a block of rows. It returns the number of the engine's job that the next step waits for.
    struct Step {
        bool serial; // the blocks must come one after the other
        std::function<int64_t(int)> run;
        std::function<bool(int)> free = nullptr; // could it begin now, or would it wait for the disk?
    };

    // All blocks take all steps, and `slots` of them are on their way at the same time. The oldest one that need not wait goes on.
    // fill: does some other work instead of waiting. False: there is none now.
    void chain(int blocks, int slots, const std::vector<Step>& step, const std::function<bool()>& fill = nullptr) {
        struct Way {
            size_t at = 0;
            int64_t job = 0;
        };
        std::vector<Way> way(static_cast<size_t>(blocks));
        std::vector<int> next(step.size(), 0); // which block a serial step takes now
        for (int first = 0; first < blocks;) {
            need(!(cancel && __atomic_load_n(cancel, __ATOMIC_RELAXED)), "cancelled");
            int now = -1, late = -1;
            int64_t soon = std::numeric_limits<int64_t>::max();
            for (int b = first; b < std::min(blocks, first + slots) && now < 0; b++) {
                const Way& w = way[size_t(b)];
                if (w.at == step.size() || (step[w.at].serial && next[w.at] != b)) continue;
                if (!ready(w.job))
                    soon = std::min(soon, w.job);
                else if (const auto& free = step[w.at].free; free && !free(b))
                    late = late < 0 ? b : late;
                else
                    now = b;
            }
            if (now < 0 && fill && fill()) continue;
            if (now < 0 && soon != std::numeric_limits<int64_t>::max()) {
                finish(soon);
                continue;
            }
            if (now < 0) now = late;
            Way& w = way[size_t(now)];
            next[w.at]++;
            w.job = step[w.at].run(now);
            w.at++;
            while (first < blocks && way[size_t(first)].at == step.size()) first++;
        }
        if (!good()) throw Failure("the neural engine failed");
    }
    const int32_t* cancel = nullptr;

    // Half precision ends at 65504, and some rows have larger numbers. So every one is multiplied with a power of two that makes
    // its largest number 4 to 8, and what comes out is divided by it.
    static float size(const float* v, int count) {
        float32x4_t m = vdupq_n_f32(0);
        for (int d = 0; d < count; d += 4) m = vmaxnmq_f32(m, vabsq_f32(vld1q_f32(v + d)));
        int e = 3;
        if (const float most = vmaxnmvq_f32(m); most > 0) std::frexp(most, &e);
        return std::ldexp(1.f, e - 3);
    }
    static void half(const float* v, int count, float by, float16_t* o) {
        const auto two = [&](const float* p) { return vcombine_f16(vcvt_f16_f32(vmulq_n_f32(vld1q_f32(p), by)), vcvt_f16_f32(vmulq_n_f32(vld1q_f32(p + 4), by))); };
        for (int d = 0; d < count; d += 16) past(o + d, two(v + d), two(v + d + 8));
    }

    // Writes to the memory without taking the place into the cache first. The neural engine reads it from there anyway, and
    // the memory has less to do: that is what limits both.
    static void past(float16_t* o, float16x8_t a, float16x8_t b) {
        struct Place {
            float16_t v[16];
        };
        __asm__("stnp %q1, %q2, %0" : "=Q"(*reinterpret_cast<Place*>(o)) : "w"(a), "w"(b));
    }
    static void copy(float16_t* o, const float16_t* v, int count) {
        for (int d = 0; d < count; d += 16) past(o + d, vld1q_f16(v + d), vld1q_f16(v + d + 8));
    }
    // A row that is needed soon.
    static void soon(const void* p, size_t bytes, bool change = false) {
        for (size_t i = 0; i < bytes; i += 128) {
            const char* const at = static_cast<const char*>(p) + i;
            change ? __builtin_prefetch(at, 1) : __builtin_prefetch(at);
        }
    }

    static constexpr float DIGITS = 4096; // weights are divided by it

    // A power of two for a column whose weights have this sum of squares. Times it the sum is 16 to 64. So no result is too large
    // for half precision, with inputs up to 8, and none is so small that it loses digits.
    static float level(float squares) {
        int e;
        std::frexp(squares, &e);
        return squares > 0 ? std::ldexp(1.f, (6 - e) >> 1) : 1.f;
    }
    // The same for the columns of the unfolded panel of a, whose weights are divided by DIGITS.
    static void levels(const Arena& a, int k, float16_t* by) {
        for (int c = 0; c < R; c += 4) {
            int32x4_t one = vdupq_n_s32(0), both = one, two = one;
            for (int g = 0; g < k / 4; g++) {
                const int8x16_t v = vld1q_s8(a.panel + 128 * g + 4 * c);
                one = vdotq_s32(one, v, v);
            }
            for (int i = 0; i < a.two; i++) {
                const int8x16_t v = vld1q_s8(a.panel + 128 * a.list[i] + 4 * c), u = vld1q_s8(a.second + size_t(i) * 128 + 4 * c);
                both = vdotq_s32(both, v, u);
                two = vdotq_s32(two, u, u);
            }
            float32x4_t s = vfmaq_n_f32(vfmaq_n_f32(vcvtq_f32_s32(one), vcvtq_f32_s32(both), 256), vcvtq_f32_s32(two), 16384);
            float o[4];
            vst1q_f32(o, vmulq_n_f32(s, 1 / (DIGITS * DIGITS)));
            for (int j = 0; j < 4; j++) by[c + j] = float16_t(level(o[j]));
        }
    }

    // v / 4096 * f, rounded to half precision after each step.
    static float16x8_t scaled(int16x8_t v, float16x8_t f) {
#ifdef __ARM_FEATURE_FP16_VECTOR_ARITHMETIC
        return vmulq_f16(vcvtq_n_f16_s16(v, 12), f);
#else // a product of two such numbers is exact in single precision, so the bits are the same
        const auto half = [](int16x4_t v, float16x4_t f) {
            return vcvt_f16_f32(vmulq_f32(vcvt_f32_f16(vcvt_f16_f32(vcvtq_n_f32_s32(vmovl_s16(v), 12))), vcvt_f32_f16(f)));
        };
        return vcombine_f16(half(vget_low_s16(v), vget_low_f16(f)), half(vget_high_s16(v), vget_high_f16(f)));
#endif
    }

    // The unfolded panel of a, its columns times `by`. to(input, o): where the 32 numbers go, two times 16.
    template <class To> static void spread(const Arena& a, int k, const float16_t* by, To&& to) {
        float16x8_t f[4];
        for (int i = 0; i < 4; i++) f[i] = vld1q_f16(by + 8 * i);
        const auto group = [&](int g, const int8_t* more) {
            float16_t* o[4][2];
            for (int j = 0; j < 4; j++) to(4 * g + j, o[j]);
            for (int h = 0; h < 2; h++) {
                const int8x16x4_t v = vld4q_s8(a.panel + 128 * g + 64 * h), u = more ? vld4q_s8(more + 64 * h) : v;
                for (int j = 0; j < 4; j++) {
                    int16x8_t lo = vmovl_s8(vget_low_s8(v.val[j])), hi = vmovl_high_s8(v.val[j]);
                    if (more) {
                        lo = vaddq_s16(lo, vshll_n_s8(vget_low_s8(u.val[j]), 7));
                        hi = vaddq_s16(hi, vshll_n_s8(vget_high_s8(u.val[j]), 7));
                    }
                    past(o[j][h], scaled(lo, f[2 * h]), scaled(hi, f[2 * h + 1]));
                }
            }
        };
        for (int g = 0; g < k / 4; g++) group(g, nullptr);
        for (int i = 0; i < a.two; i++) group(a.list[i], a.second + size_t(i) * 128); // in any order
    }

    int room = FULL;             // see Text
    std::vector<const Sheet*> x; // the inputs of the experts, in blocks of BLOCK rows
    std::vector<float> grow; // what the rows were divided by
    std::unique_ptr<Neural> engine;

private:
    void broken(const char* why) {
        if (wrong) return;
        wrong = why;
        again = std::chrono::steady_clock::now() + std::chrono::seconds(std::strcmp(why, Neural::LATE) ? 300 : 6);
    }

    // Forgets all sheets, and gives the memory back piece by piece, as the system gets it.
    void leave(std::unique_lock<std::mutex>& g) {
        stage = LEAVES;
        g.unlock();
        {
            std::lock_guard<std::mutex> h(memory);
            for (auto& i : sheets) engine->forget(i.second);
            sheets.clear();
            engine->rest();
        }
        const size_t stays = std::min(owed, OWN);
        const int64_t all = int64_t(owed - stays);
        int64_t back = 0, least = std::numeric_limits<int64_t>::max();
        for (int quiet = 0; lender && !over && back < all;) { // until it gets nothing more for a while
            const int64_t own = footprint();
            quiet = own < least ? 0 : quiet + 1;
            least = std::min(least, own);
            const int64_t now = std::min(all, back + std::max<int64_t>(0, lender->under())), next = quiet > 100 ? all : now < all ? now >> 20 << 20 : all;
            if (next > back) lender->give(size_t(next - std::exchange(back, next)));
            if (back < all) std::this_thread::sleep_for(std::chrono::milliseconds(10));
        }
        g.lock();
        owed = stays;
        stage = FREE;
        change.notify_all();
    }

    void serve() {
#ifdef __APPLE__
        pthread_set_qos_class_self_np(QOS_CLASS_USER_INTERACTIVE, 0); // it only gives orders, and the engine waits for them
#endif
        std::unique_lock<std::mutex> g(lock);
        for (;;) {
            const auto news = [&, now = stage] { return over || !queue.empty() || stage != now; };
            bool late = stage == GOES;
            if (stage == RESTS)
                late = !change.wait_until(g, since + std::chrono::milliseconds(50), news);
            else if (!late)
                change.wait(g, news);
            if (late) leave(g);
            if (over) return;
            if (queue.empty()) continue;
            const auto f = std::move(queue.front());
            queue.pop_front();
            g.unlock();
            const char* const e = f(*engine);
            g.lock();
            if (e) broken(e);
            done++;
            change.notify_all();
        }
    }

    std::map<std::tuple<int, int, int, int>, Sheet> sheets;
    std::mutex lock, memory;
    std::condition_variable change;
    std::deque<std::function<const char*(Neural&)>> queue;
    int64_t asked = 0, done = 0;
    const char* wrong = nullptr;
    std::chrono::steady_clock::time_point again, since; // when it may work after a failure, when the last text was done
    enum Stage { FREE, WORKS, RESTS, GOES, LEAVES } stage = FREE;
    std::mutex text;
    static constexpr size_t OWN = 40 << 20;  // the system's libraries need this from the first text on,
    static constexpr size_t BUSY = 64 << 20; // and this as long as there is one, in place of it
    Purse* lender = nullptr;
    size_t owed = 0;
    std::atomic<bool> over{false};
    std::thread thread;
};
#else
class Bridge {
public:
    struct Failure : std::runtime_error {
        using std::runtime_error::runtime_error;
    };
    struct Full : Failure {
        using Failure::Failure;
    };
    bool idle() { return true; }
    static constexpr int BLOCK = 1024;
    static std::shared_ptr<Bridge> make() { return nullptr; }
    bool leaves() { return false; }
};
#endif
} // namespace zd
