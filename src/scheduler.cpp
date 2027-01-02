#include "scheduler.hpp"
#include "power.hpp"
#include "session.hpp"
#include "shelf.hpp"
#include <bitset>
#include <chrono>
#include <climits>
#include <cstdio>
#include <cstring>

namespace zd {
namespace {
constexpr int ROWS = 256;  // most tokens of a pass
constexpr int AHEAD = 16;  // most tokens of the draft model for one answer
constexpr int TREE = 23;   // most other guesses for one answer
constexpr int DEEP = 24;   // and most of them behind each other
constexpr double LEAST = .004; // chance of a guess that is worth a thought
constexpr double SURE = .97;   // highest chance that the table gives
constexpr int LONG = 1024; // tokens of a prompt that is alone in a pass
constexpr double SOON = .35; // a row whose token is needed with this chance is looked up together with others
constexpr double MORE = .2;  // time for another row of a pass in memory, against the first one, before it is measured
constexpr double EXPERTS = .35; // the same if some experts come from the disk
constexpr double OLD = 50;   // passes after which the time of a size counts less than half against newer ones of others
constexpr double FLOW = .97; // the tokens per second of the last passes: what one counts after the next one
constexpr int LEAN = 40;     // after so many passes with guesses comes one without them, so its time stays known
constexpr int TRIES = 8;     // so many passes show whether a network that guesses several tokens is worth its time
constexpr int REST = 48;     // if not, so many pass without it, and at most
constexpr int IDLE = 384;    // so many
constexpr int MOST = 1024;   // tokens to choose from
constexpr int TRAIL = 64;    // the scout starts with so many tokens of a prompt
constexpr int SPAN = 4096;   // and forgets a longer answer, a file with fewer positions sooner
constexpr double BOLD = .5;  // it is less sure of a token than the model, so it draws with this part of the temperature
constexpr double FREE = .8;  // the same for a network that guesses several tokens at once
constexpr int BEST = 16;     // both choose among so many tokens
constexpr int ASKED = 64;    // tokens of thoughts between two questions what the answer would be now
constexpr int HELD = 48;     // so many after such a question its answer counts
constexpr int AGREED = 3;    // so many times the same answer: the thoughts bring nothing new
constexpr double NEXT = .75; // chance that another guess of the scout is right after good ones, before it is asked

uint64_t mix(uint64_t seed, uint64_t n) {
    uint64_t z = seed + 0x9E3779B97F4A7C15ull * (n + 1);
    z = (z ^ z >> 30) * 0xBF58476D1CE4E5B9ull;
    z = (z ^ z >> 27) * 0x94D049BB133111EBull;
    return z ^ z >> 31;
}

// Draws the next token. id, score: the k best tokens, in order. Every token draws a time of its own, the shorter the larger its share
// is, and the first one wins. So a model that guesses chooses the same token as the one that checks, unless they really disagree about
// it; with one number for all it was enough that they put two tokens into another order. bold: a part of the temperature.
int64_t choose(const uint32_t* id, const float* score, int k, const Options& o, uint64_t position, double bold = 1) {
    if (o.temperature <= 0) return id[0];
    const double temperature = o.temperature * bold;
    double w[MOST], sum = 0, part = 0;
    int n = 0;
    for (int i = 0; i < k; i++) sum += w[i] = std::exp((double(score[i]) - double(score[0])) / temperature);
    const double least = o.min_p > 0 ? std::log(o.min_p) : -HUGE_VAL;
    while (n < k && (!n || (part < o.top_p * sum && double(score[n]) - double(score[0]) >= least)))
        part += w[n++]; // the fewest tokens with this share of the weight
    const uint64_t here = mix(o.seed, position);
    double best = -1;
    int first = 0;
    for (int i = 0; i < n; i++) {
        const double speed = w[i] / -std::log(double(mix(here, id[i]) >> 11) * 0x1p-53);
        if (speed > best) best = speed, first = i;
    }
    return id[first];
}

// The share of a token among the BEST ones.
double share(const uint32_t* id, const float* score, int64_t token) {
    double all = 0, own = 0;
    for (int k = 0; k < BEST; k++) {
        const double w = std::exp(double(score[k]) - double(score[0]));
        all += w;
        if (id[k] == token) own = w;
    }
    return std::clamp(own / all, .01, .97);
}

// The class of a pass: 1, 2, 3, 4, 5 to 6, 7 to 8, 9 to 12, .. rows.
int size(int rows) {
    if (rows < 4) return rows - 1;
    const int e = 31 - __builtin_clz(unsigned(rows - 1));
    return std::min(15, 2 * e + ((rows - 1) >> (e - 1) & 1));
}

// Most rows of a class.
int widest(int n) { return n < 2 ? n + 1 : (n & 1 ? 4 : 3) << (n / 2 - 1); }

double odds(double p) { return std::log(p / (1 - p)); }

// Chance that a copy is right after so many equal tokens, measured on chats.
double copied(int match) {
    return match < 3    ? .3
           : match < 4  ? .5
           : match < 6  ? .65
           : match < 8  ? .73
           : match < 12 ? .81
           : match < 20 ? .88
                        : .97;
}
} // namespace

double now() { return std::chrono::duration<double>(std::chrono::steady_clock::now().time_since_epoch()).count(); }

Answer::State Answer::read(std::string& out, int ms) {
    std::unique_lock<std::mutex> g(lock);
    if (ready.empty() && state == OPEN)
        more.wait_for(g, std::chrono::milliseconds(ms), [&] { return !ready.empty() || state != OPEN; });
    out += ready;
    ready.clear();
    return state;
}

void Echo::add(const std::vector<int64_t>& all, size_t n) {
    for (int k = 2; k < 4; k++)
        if (n > size_t(k)) {
            auto& t = last[k - 2];
            t[hash(all.data() + n - 1, k) & (t.size() - 1)] = uint32_t(n - 1);
        }
}

void Echo::push(const std::vector<int64_t>& all) {
    const size_t n = all.size();
    if (n <= last[0].size()) {
        add(all, n);
        return;
    }
    for (auto& t : last) t.assign(std::max<size_t>(256, 2 * t.size()), 0);
    for (size_t i = 1; i <= n; i++) add(all, i);
}

size_t Echo::find(const std::vector<int64_t>& all, const int64_t* end, int count) const {
    const auto& t = last[count - 2];
    if (t.empty()) return 0;
    const size_t at = t[hash(end, count) & (t.size() - 1)];
    return at >= size_t(count) && at < all.size() && std::equal(end - count, end, all.data() + at - count) ? at : 0;
}

// Does a text end with a line, or if that takes too long with a sentence?
static bool pauses(const std::string& x, bool sentence) {
    const size_t n = x.size();
    return n && (x[n - 1] == '\n' || (sentence && n > 1 && std::strchr(".!?", x[n - 1]) && !std::isdigit(uint8_t(x[n - 2]))));
}

int Answer::left() const { return trial ? std::max(0, tried + HELD - mused) : INT_MAX; }

double Scheduler::Seat::chance(int kind, double p) const { return 1 / (1 + std::exp(-odds(p) - ease[kind])); }

double Scheduler::Seat::expected(int kind, double p) const { return 1 / (1 + std::exp(ease[kind] - odds(p))); }

Scheduler::Scheduler(zd_model* model, Limits l, zd_model* small) : m(model), limits(l), draft(small) {
    int64_t v[13];
    zd_info(m, v);
    fits = int(v[6]);
    need(limits.sessions > 0 && limits.sessions <= ROWS / 2 && (!l.context || l.context >= 16) && limits.queue > 0,
         "invalid limits");
    if (draft && draft->guide) {
        need(draft->guide == m, "this scout belongs to another model");
        need(draft->h.positions >= 2 * ROWS, "this scout has too few positions");
        scout = std::exchange(draft, nullptr);
    }
    if (draft) {
        zd_info(draft, v);
        unit = v[9];
        need(draft->h.vocab == m->h.vocab && m->text.same(draft->text), "the draft model has other tokens");
        fits = int(std::min<int64_t>(fits, v[6]));
    }
    // Conversations of files of kinds 3 and 4 never go to a temporary file. So the memory decides how long one can be.
    if (m->shape && m->feed)
        for (const size_t all = m->store->spare(); fits > R && m->shape->room(fits) > all;) fits = (fits - 1) / R * R;
    limits.context = l.context ? std::min(l.context, fits) : fits;
    far = m->flare && !draft;
    if (l.shelf > 0) shelf = std::make_unique<Shelf>(*m, l.folder, l.shelf);
    thread = std::thread([this] { work(); });
}

Scheduler::~Scheduler() { end(); }

void Scheduler::end() {
    {
        std::lock_guard<std::mutex> g(lock);
        stop = true;
    }
    wake.notify_all();
    if (thread.joinable()) thread.join();
}

std::shared_ptr<Answer> Scheduler::ask(std::vector<int64_t> prompt, Options o, std::string owner) {
    if (prompt.empty()) throw std::invalid_argument("empty prompt");
    if (prompt.size() >= size_t(limits.context))
        throw TooLong("the prompt has " + std::to_string(prompt.size()) + " tokens, the context holds " +
                      std::to_string(limits.context));
    bool shown = false; // there are pictures
    for (int64_t t : prompt) {
        if (t >= m->h.vocab || t < (m->h.kind == 4 ? INT32_MIN : 0)) throw std::invalid_argument("invalid token");
        shown |= t < 0;
    }
    if (!(o.temperature >= 0 && o.temperature <= 100 && o.top_p >= 0 && o.top_p <= 1 && o.min_p >= 0 && o.min_p <= 1) || o.limit < 0)
        throw std::invalid_argument("invalid sampling options");
    o.top_k = o.top_k <= 0 ? MOST : std::min(o.top_k, MOST);
    o.top_k = int(std::min<int64_t>(o.top_k, m->h.vocab));
    std::erase_if(o.stop, [](const std::string& s) { return s.empty(); });
    auto a = std::make_shared<Answer>();
    if (shown && !o.look && !a->sights.look(prompt, m->gallery)) throw Unseen(UNSEEN);
    a->numbers.prompt = int(prompt.size());
    a->place = m->text.place(prompt);
    a->musing = m->text.musing(prompt);
    a->tokens = std::move(prompt);
    a->o = std::move(o);
    a->warm = a->o.temperature;
    a->heed(a->o.plain.past);
    if (!limits.alone) a->owner = owner;
    a->name = std::move(owner);
    a->start = now();
    {
        std::lock_guard<std::mutex> g(lock);
        need(!stop, "shutting down");
        if (queue.size() >= size_t(limits.queue)) fail("too many waiting requests");
        queue.push_back(a);
    }
    if (a->pressing()) Power::hurry(10); // also for the pass that is running
    wake.notify_all();
    return a;
}

int Scheduler::known(std::vector<int64_t> prompt, std::string owner, bool calm) {
    if (prompt.empty() || prompt.size() >= size_t(limits.context)) return 0;
    Options o;
    o.look = true;
    o.calm = calm;
    const auto a = ask(std::move(prompt), o, std::move(owner));
    for (std::string text; a->read(text, 1000) == Answer::OPEN;) {}
    return a->numbers.reused;
}

Scheduler::Totals Scheduler::totals() {
    std::lock_guard<std::mutex> g(lock);
    Totals t = sum;
    t.waiting = int(queue.size());
    return t;
}

void Scheduler::work() {
    for (;;) {
        {
            std::unique_lock<std::mutex> g(lock);
            sum.sessions = int(seat.size());
            sum.active = 0;
            sum.cache = sum.filed = 0;
            for (auto& s : seat) {
                sum.active += s->answer != nullptr;
                for (auto* x : {s->session, s->aid})
                    if (x) {
                        sum.cache += int64_t(x->bytes());
                        sum.filed += int64_t(x->filed());
                    }
            }
            wake.wait(g, [&] { return stop || !queue.empty() || sum.active; });
            if (stop) break;
        }
        try {
            admit();
            pass();
            if (const double t = now(); t > levelled + 1) {
                levelled = t;
                m->level();
            }
        } catch (const std::exception& e) {
            for (auto& s : seat)
                if (s->answer) finish(*s, Answer::FAILED, e.what());
        }
    }
    for (auto& s : seat)
        if (s->answer) finish(*s, Answer::CANCELLED);
    std::lock_guard<std::mutex> g(lock);
    for (auto& a : queue) {
        std::lock_guard<std::mutex> h(a->lock);
        a->state = Answer::CANCELLED;
        a->more.notify_all();
    }
    queue.clear();
}

void Scheduler::admit() {
    std::erase_if(seat, [](auto& s) { return s->brief && !s->answer; });
    std::vector<std::shared_ptr<Answer>> gone; // nobody waits for these any more
    {
        std::lock_guard<std::mutex> g(lock);
        std::erase_if(queue, [&](auto& a) {
            const bool over = __atomic_load_n(&a->quit, __ATOMIC_RELAXED);
            if (over) gone.push_back(a);
            return over;
        });
    }
    for (auto& a : gone) {
        std::lock_guard<std::mutex> g(a->lock);
        a->state = Answer::CANCELLED;
        a->more.notify_all();
    }
    for (int64_t turn = 0;;) {
        std::shared_ptr<Answer> a;
        {
            std::lock_guard<std::mutex> g(lock);
            if (turn >= int64_t(queue.size())) return;
            a = queue[size_t(turn)];
        }
        // The longest common beginning that need not be read again, and the seat that was idle for the longest time.
        Seat *best = nullptr, *old = nullptr;
        size_t same = 0;
        bool soon = false;
        for (auto& s : seat) {
            if (!s->answer && (!old || s->used < old->used)) old = s.get();
            if (s->owner != a->owner) continue;
            soon |= s->answer && !s->answer->o.limit && s->tokens.size() <= a->tokens.size() &&
                    std::equal(s->tokens.begin(), s->tokens.end(), a->tokens.begin());
            size_t n = size_t(std::mismatch(s->tokens.begin(),
                                                  s->tokens.begin() + int64_t(std::min(s->fed, a->tokens.size() - 1)),
                                                  a->tokens.begin())
                                        .first -
                                    s->tokens.begin());
            if (s->session) n = size_t(s->session->left(int(n)));
            if (n > same || (n == same && n && best->answer && !s->answer)) {
                same = n;
                best = s.get();
            }
        }
        if (a->o.look) {
            {
                std::lock_guard<std::mutex> g(lock);
                queue.erase(queue.begin() + turn);
            }
            a->numbers.reused = int(same);
            if (shelf) a->numbers.reused = std::max(a->numbers.reused, shelf->find(a->tokens, limits.alone ? nullptr : &a->name).tokens);
            std::lock_guard<std::mutex> g(a->lock);
            a->state = Answer::LENGTH;
            a->more.notify_all();
            continue;
        }
        // Another request reads exactly what this one begins with, and ends there. Nothing of that is computed twice.
        if (soon) {
            if (a->pressing()) Power::hurry(10);
            turn++;
            continue;
        }
        // All are busy.
        const bool brief = a->beside;
        bool room = brief || std::count_if(seat.begin(), seat.end(), [](auto& x) { return !x->brief; }) < limits.sessions;
        if (!room && !old) return;
        {
            std::lock_guard<std::mutex> g(lock);
            queue.erase(queue.begin() + turn);
        }
        a->numbers.wait = now() - a->start;
        if (a->pressing()) Power::hurry(10);
        Seat* s = nullptr;
        // A file has more of a long text.
        zd_session* copy = nullptr;
        if (Shelf::Found f; shelf && (f = shelf->find(a->tokens, limits.alone ? nullptr : &a->name, int(same))).tokens >= int(same) + f.least) {
            const auto fetch = [&] {
                copy = zd_session_open(m, limits.context);
                const auto r = copy ? shelf->fetch(*copy, f) : Shelf::GONE;
                if (r != Shelf::DONE) zd_session_close(std::exchange(copy, nullptr));
                return r;
            };
            if (fetch() == Shelf::NO_MEMORY) {
                std::erase_if(seat, [](auto& x) { return !x->answer; });
                best = old = nullptr;
                room = seat.size() < size_t(limits.sessions);
                same = 0;
                fetch();
            }
            if (copy) {
                same = size_t(f.tokens);
                best = nullptr;
            }
        }
        // What was kept for the conversation that this one goes on from may have been deleted with it.
        const size_t kept = best ? std::min(best->saved, same) : 0, left = shelf && kept ? size_t(shelf->find(a->tokens, limits.alone ? nullptr : &a->name).tokens) : 0;
        const size_t saved = copy ? same : std::min(kept, left);
        const bool owes = best && (best->owes || saved + size_t(Shelf::LEAST) <= kept); // a file ends some tokens before what was read, and two chats may have only a few in common
        // Go on in the same session if little of it would be lost. Otherwise copy the common beginning: both share its
        // memory.
        if (best && !best->answer && !brief && (best->fed - same <= 64 || (!room && old == best)))
            s = best;
        else {
            if (!copy && best && same >= R) copy = zd_fork(best->session);
            if (!copy) same = 0;
            zd_session* aid = copy && best && best->aided ? zd_fork(best->aid) : nullptr;
            const size_t aided = aid ? best->aided : 0;
            if (room) {
                seat.push_back(std::make_unique<Seat>());
                s = seat.back().get();
            } else {
                s = old;
                zd_session_close(s->session);
                zd_session_close(s->aid);
            }
            s->aid = aid;
            s->aided = aided;
            s->session = copy ? copy : zd_session_open(m, limits.context);
            s->whose.clear();
            s->brief = brief;
        }
        const bool ok = s->session && !zd_truncate(s->session, int(same));
        if (ok) s->session->mark = int(a->tokens.size());
        // Its records go into a file that is deleted with this conversation and with no other.
        if (const std::string whose = a->o.always ? "\n\n" : a->name + "\n"; s->whose != whose) {
            if (ok && s->session->past) s->session->past->apart();
            s->whose = whose;
        }
        s->owner = a->owner;
        s->saved = saved;
        s->owes = owes;
        s->fed = same;
        s->keep(same);
        s->tokens.clear();
        s->echo.clear();
        std::fill(std::begin(s->ease), std::end(s->ease), 0.);
        s->worth = s->tried = s->rest = s->pause = 0;
        for (int64_t t : a->tokens) s->push(t);
        a->tokens.clear();
        a->numbers.reused = int(same);
        a->fed.store(int(same), std::memory_order_relaxed);
        s->answer = a;
        s->trail.clear();
        s->idea.clear();
        s->told = 0; // its text would have a gap here
        s->waits = std::any_of(seat.begin(), seat.end(), [&](auto& o) { return o->answer && o->waits; });
        if (!ok) finish(*s, Answer::FAILED, zd_error());
        // Idle conversations are forgotten, the oldest first, when all together are too large. Those of files of kinds 3
        // and 4 are never in a temporary file and begin with tens of megabytes. They take the place of experts, so that
        // every token gets slower: an eighth of this memory is enough for them.
        for (;;) {
            int64_t n = 0, had = 0, idle = 0;
            size_t oldest = seat.size();
            for (size_t i = 0; i < seat.size(); i++) {
                const Seat& x = *seat[i];
                const int64_t now = m->shape && x.session ? zd_size(x.session) - zd_filed(x.session) : 0;
                n += bytes(x.tokens.size());
                had += now;
                if (x.answer) continue;
                idle += now;
                if (oldest == seat.size() || x.used < seat[oldest]->used) oldest = i;
            }
            const int64_t spare = m->shape && m->store ? int64_t(m->store->spare()) : 0;
            if ((n <= limits.cache && (!spare || idle <= (spare + had) / 8)) || oldest == seat.size()) break;
            seat.erase(seat.begin() + int64_t(oldest));
        }
    }
}

// If a pass had no room for its conversations, those that are idle go, and it can start again. If there are none, the
// answer that began last waits until the others have finished.
bool Scheduler::less() {
    if (std::strcmp(zd_error(), NO_ROOM)) return false;
    if (std::erase_if(seat, [](auto& s) { return !s->answer; })) return true;
    Seat* last = nullptr;
    int active = 0;
    for (auto& s : seat)
        if (!s->waits) {
            active++;
            if (!last || s->answer->start > last->answer->start) last = s.get();
        }
    if (active < 2) { // one that waits can hold the memory, too: what it has from a file or from another conversation
        const auto full = std::find_if(seat.begin(), seat.end(), [](auto& s) { return s->waits && s->fed; });
        if (full == seat.end()) return false;
        last = full->get();
    }
    // A trial that has no room while nobody goes on will never have any, and the thoughts beside it would wait for it for ever.
    if (last->brief && std::none_of(seat.begin(), seat.end(), [&](auto& s) { return s.get() != last && !s->waits && s->answer->left(); })) {
        finish(*last, Answer::FAILED, zd_error());
        return true;
    }
    if (zd_truncate(last->session, 0)) return false;
    last->fed = 0;
    return last->waits = true;
}

// A size without a measurement is judged by the nearest one that has one, and one with an old measurement by those that are newer, too.
// If weights come from the disk, more rows are expected to cost nothing, so they will be tried.
double Scheduler::cost(int rows) const {
    const int n = size(rows);
    const double more = m->store ? EXPERTS : m->feed ? 0 : MORE;
    int from = n;
    while (from >= 0 && pace[from] <= 0) from--;
    if (from < 0)
        for (from = n; from < 16 && pace[from] <= 0;) from++;
    if (from == 16) return 1 + more * (rows - 1);
    const auto usual = [&](int count) { return 1 + more * (count - 1); };
    if (from != n) return pace[from] * usual(rows) / usual(widest(from));
    double part = 0, all = 0;
    for (int i = std::max(0, n - 2); i < std::min(16, n + 3); i++) {
        if (pace[i] <= 0) continue;
        const double weight = std::exp(-double(passes - timed[i]) / OLD) * (i == n ? 5 : 1) + (i == n ? 1e-9 : 0);
        part += weight * std::log(pace[i] * usual(widest(n)) / usual(widest(i)));
        all += weight;
    }
    return std::exp(part / all);
}

// If a pass takes longer than before, those of other sizes would, too: the disk is slower, the chip is hot, the experts have just come.
// Passes with one row show only that. What a size costs against them changes little, so a part of the difference counts for it, and only a
// small one if the pass took longer: it may have waited for the disk. A measurement after a long time counts more. Old ones fade, so other
// sizes and the draft model get another try.
void Scheduler::learn(int rows, double t) {
    const int n = size(rows);
    if (pace[n] <= 0) pace[n] = m->store && passes ? std::min(t, cost(rows)) : t;
    passes++;
    const double off = std::clamp(std::log(t / pace[n]), -1., 1.);
    for (double& c : pace) c *= std::exp((n ? .2 : .3) * off - .001);
    pace[n] *= std::exp((n ? passes - timed[n] > 20 ? .3 : .1 : 0) * std::min(off, m->store ? .25 : 1.) + .001);
    timed[n] = passes;
    step *= .999;
}

// Guesses for the tokens after the last one. After the last token and after every guess come a copy of what followed the
// same three or two tokens before, and the tokens of the table. The most likely ones of the whole tree come first.
void Scheduler::foresee(Plan& p) const {
    const Seat& s = *p.s;
    const auto& all = s.tokens;
    const size_t n = all.size();

    // A guess that may join, and where a copy goes on after it: 0 if it is not a copy.
    struct Next {
        Guess g;
        size_t at;
        int match, depth;
    };
    std::vector<Next> next;
    std::vector<double> rank;
    const auto later = [](const Next& a, const Next& b) { return a.g.all < b.g.all; };
    int64_t text[DEEP];

    // What the scout says after so many guesses, if these are what it said, too.
    const auto said = [&](int depth) -> int64_t {
        if (size_t(depth) >= s.idea.size()) return -1;
        for (int i = 0; i < depth; i++)
            if (size_t(i) >= p.guess.size() || p.guess[size_t(i)].token != s.idea[size_t(i)].token) return -1;
        return s.idea[size_t(depth)].token;
    };

    const auto follow = [&](int after, double chance, size_t at, int match, int depth) {
        // The last tokens before the place.
        int64_t* const end = text + DEEP;
        int64_t* begin = end;
        for (int i = after; i >= 0 && begin > text; i = p.guess[size_t(i)].after) *--begin = p.guess[size_t(i)].token;
        for (size_t i = n; i && begin > text; i--) *--begin = all[i - 1];
        const int size = int(end - begin);
        for (int count = 3; count > 1 && (!at || at >= n); count--) {
            at = size < count ? 0 : s.echo.find(all, end, count);
            if (!at) continue;
            match = count;
            while (match < size && size_t(match) < at && all[at - size_t(match) - 1] == end[-match - 1]) match++;
        }
        const auto add = [&](int64_t token, int kind, double right, size_t go_on) {
            // The end needs no guess: the row before it shows it.
            if (chance * right < LEAST || token < 0 || m->text.special(token)) return;
            next.push_back({{token, kind, after, right, chance * right}, go_on, match + 1, depth + 1});
            std::push_heap(next.begin(), next.end(), later);
        };
        double copy = 0;
        if (at && at < n) copy = s.chance(0, copied(match));
        const int64_t idea = said(depth);
        if (idea >= 0) { // the copy and the scout judge each other
            const bool same = copy > 0 && all[at] == idea;
            double own = s.idea[size_t(depth)].chance;
            const double both = copy * (same ? own : 1 - own), none = (1 - copy) * (same ? 1 - own : own);
            if (copy > 0) copy = both / (both + none);
            if (!same) {
                own = copy > 0 ? 1 - copy : own;
                add(idea, depth ? 3 : 1, own, 0);
            }
            if (copy > 0) add(all[at], 0, copy, at + 1);
            copy = same ? copy : copy + own;
        } else if (copy > 0)
            add(all[at], 0, copy, at + 1);
        // The table may be on the disk. It is not asked if enough better guesses are waiting.
        const size_t open = size_t(p.most) - p.guess.size();
        double least = LEAST;
        if (next.size() >= open) {
            rank.clear();
            for (const Next& x : next) rank.push_back(x.g.all);
            std::nth_element(rank.begin(), rank.begin() + int64_t(open) - 1, rank.end(), std::greater<>());
            least = std::max(least, rank[open - 1]);
        }
        const double share = chance * (1 - copy);
        if (share * s.chance(2, SURE) <= least) return;
        Likely list[8];
        const int k = m->likely(end, std::min(3, size), list, 8, float(s.expected(2, least / share)));
        for (int i = 0; i < k; i++)
            if ((!copy || !at || at >= n || list[i].token != all[at]) && list[i].token != idea)
                add(list[i].token, 2, (1 - copy) * s.chance(2, std::min(double(list[i].chance), SURE)), 0);
    };

    follow(-1, 1, 0, 0, 0);
    while (!next.empty() && int(p.guess.size()) < p.most) {
        std::pop_heap(next.begin(), next.end(), later);
        const Next x = next.back();
        next.pop_back();
        if (p.line && x.g.after + 1 != int(p.guess.size())) continue;
        p.guess.push_back(x.g);
        const int last = int(p.guess.size());
        if (x.depth < p.deep && last < p.most) follow(last - 1, x.g.all, x.at, x.match, x.depth);
    }
}

// Chooses the guesses that are worth their time. A pass is good if it brings more tokens than the time for it usually does, so all of
// them together have the most tokens per second. No guess is more likely than the one that it follows, so the best set of any size
// consists of the most likely ones of all plans. Where the draft model writes, its tokens replace the other guesses.
void Scheduler::weigh(std::vector<Plan>& plan, int others) {
    std::vector<std::pair<double, size_t>> list;
    for (size_t i = 0; i < plan.size(); i++)
        for (auto& g : plan[i].guess) list.push_back({g.all, i});
    std::stable_sort(list.begin(), list.end(), [](auto& a, auto& b) { return a.first > b.first; });
    const auto t = [&](const Plan& p) { return p.s->chance(1, .7); };
    const double usual = flow();
    double most = -1e30;
    int write = 0;
    size_t use = 0;
    for (int length : {0, 1, 2, 3, 4, 6, 8, 12, AHEAD}) {
        double tokens = double(plan.size());
        int rows = others + int(plan.size()), depth = 0;
        for (auto& p : plan) {
            const int n = std::min(length, p.write);
            for (int i = 1; i <= n; i++) tokens += std::pow(t(p), i);
            rows += n;
            depth = std::max(depth, n);
        }
        if (length && !depth) break;
        for (size_t i = 0, more = 0;; i++) {
            const double time = cost(rows + int(more)) + depth * step + tokens * glance, gain = usual > 0 ? tokens - usual * time : tokens / time;
            if (gain > most + 1e-3) {
                most = gain;
                write = length;
                use = i;
                brings = tokens;
                takes = time;
            }
            if (i == list.size()) break;
            if (length && plan[list[i].second].write) continue;
            tokens += list[i].first;
            more++;
        }
    }
    lean = use || write ? lean + 1 : 0;
    if (lean > LEAN) lean = write = 0, use = 0;
    std::vector<size_t> count(plan.size());
    for (size_t i = 0; i < use; i++)
        if (!write || !plan[list[i].second].write) count[list[i].second]++;
    for (size_t i = 0; i < plan.size(); i++) {
        plan[i].guess.resize(count[i]);
        plan[i].write = std::min(write, plan[i].write);
    }
    if (!plan.empty()) wide = 2 * int(*std::max_element(count.begin(), count.end())) + 3;
}

// The draft model adds its guesses.
void Scheduler::write_ahead(std::vector<Plan>& plan) {
    std::vector<Plan*> on;
    for (auto& p : plan)
        if (p.write) on.push_back(&p);
    if (on.empty()) return;
    const size_t D = size_t(draft->h.dim);
    std::vector<float> h(on.size() * D), score;
    std::vector<uint32_t> id;
    std::vector<zd_lane> lane;
    // It reads all but the last token first, and a long prompt in several passes.
    std::erase_if(on, [&](Plan* p) {
        Seat& s = *p->s;
        if (!s.aid) need(s.aid = zd_session_open(draft, limits.context), zd_error());
        const size_t behind = s.tokens.size() - s.aided;
        if (behind <= 2) return false;
        const int n = int(std::min<size_t>(behind - 1, LONG));
        if (zd_append(s.aid, s.tokens.data() + s.aided, n, ZD_ROW, h.data(), &s.answer->quit)) {
            need(__atomic_load_n(&s.answer->quit, __ATOMIC_RELAXED), zd_error());
            return true;
        }
        s.aided += size_t(n);
        return s.aided + 1 < s.tokens.size();
    });
    const double start = now();
    int steps = 0;
    for (; !on.empty(); steps++) {
        lane.clear();
        int k = 1;
        for (size_t i = 0; i < on.size(); i++) {
            const Plan& p = *on[i];
            const Seat& s = *p.s;
            if (s.answer->o.temperature > 0) k = std::max(k, s.answer->o.top_k);
            if (steps)
                lane.push_back({s.aid, p.guess.back().token, &h[i * D]});
            else
                for (size_t j = s.aided; j < s.tokens.size(); j++)
                    lane.push_back({s.aid, s.tokens[j], j + 1 < s.tokens.size() ? nullptr : &h[i * D]});
        }
        need(!zd_run(lane.data(), int(lane.size())), zd_error());
        for (auto& l : lane)
            for (Plan* p : on)
                if (p->s->aid == l.session) p->s->aided++;
        id.resize(on.size() * size_t(k));
        score.resize(id.size());
        need(!zd_select(draft, h.data(), int(on.size()), k, 0, id.data(), score.data()), zd_error());
        size_t left = 0;
        for (size_t i = 0; i < on.size(); i++) {
            Plan& p = *on[i];
            const Options& o = p.s->answer->o;
            const int64_t t = choose(&id[i * size_t(k)], &score[i * size_t(k)], o.top_k, o, p.s->tokens.size() + p.guess.size());
            if (m->text.special(t)) continue;
            const double right = p.s->chance(1, .7), before = p.guess.empty() ? 1 : p.guess.back().all;
            p.guess.push_back({t, 1, int(p.guess.size()) - 1, right, before * right});
            if (int(p.guess.size()) < p.write) on[left++] = on[i];
        }
        on.resize(left);
    }
    if (steps) {
        const double t = (now() - start) / steps;
        step = step > 0 ? step + .2 * (t - step) : t;
    }
}

// The scout reads what the last pass has found out, and guesses the token after the last one. Then it goes on from its own state,
// as long as another guess is worth more than the time for it.
void Scheduler::look_ahead(const std::vector<Plan>& plan) {
    constexpr int K = BEST;
    const size_t D = size_t(m->h.dim), size = m->state();
    const int span = int(std::min<int64_t>(SPAN, scout->h.positions));
    std::vector<const Plan*> on;
    std::vector<zd_lane> lane;
    std::vector<float*> from;
    for (const Plan& p : plan) {
        Seat& s = *p.s;
        s.idea.clear();
        const size_t n = s.trail.size() / size;
        if (!p.most || !n || s.seen + n != s.fed || lane.size() + n > size_t(ROWS)) continue;
        if (!s.aid) need(s.aid = zd_session_open(scout, span), zd_error());
        size_t first = n; // it has learned from texts only, so it begins after a picture
        while (first && s.tokens[s.seen + first] >= 0) first--;
        if (first || s.tokens[s.seen] < 0 || s.told + int(n) + DEEP > span) s.told = 0;
        need(!zd_truncate(s.aid, s.told), zd_error());
        for (size_t i = first; i < n; i++) {
            lane.push_back({s.aid, s.tokens[s.seen + i + 1], nullptr});
            from.push_back(&s.trail[i * size]);
        }
        s.told += int(n - first);
        s.seen += n;
        if (first < n) on.push_back(&p);
    }
    std::vector<float> h(on.size() * D), score(on.size() * K);
    std::vector<uint32_t> id(score.size());
    const std::vector<const Plan*> all = on;
    for (int depth = 0; !on.empty(); depth++) {
        for (size_t i = 0, k = 0; i < lane.size(); i++)
            if (i + 1 == lane.size() || lane[i + 1].session != lane[i].session) lane[i].hidden = &h[k++ * D];
        const double start = now();
        need(!zd_run_states(lane.data(), nullptr, from.data(), int(lane.size())), zd_error());
        need(!zd_select(scout, h.data(), int(on.size()), K, 0, id.data(), score.data()), zd_error());
        if (lane.size() <= size_t(FEW)) {
            const double t = now() - start;
            step = step > 0 ? step + .1 * (t - step) : t;
        }
        size_t left = 0;
        std::vector<float*> state;
        for (size_t i = 0, row = 0; i < on.size(); i++) {
            const Plan& p = *on[i];
            Seat& s = *p.s;
            while (lane[row].session != s.aid || !lane[row].hidden) row++;
            const uint32_t* const token = &id[i * K];
            const float* const v = &score[i * K];
            const int64_t t = choose(token, v, std::min(K, s.answer->o.top_k), s.answer->o, s.tokens.size() + s.idea.size(), BOLD);
            if (m->text.special(t)) continue;
            s.idea.push_back({t, s.chance(depth ? 3 : 1, share(token, v, t))});
            // Another row, and another step of the scout, against the usual tokens per second.
            double tokens = 1, chance = 1;
            for (const auto& x : s.idea) tokens += chance *= x.chance;
            const int rows = int(s.idea.size()) + 1;
            const double time = cost(rows) + double(depth + 1) * step, more = cost(rows + 1) - cost(rows) + step, usual = flow();
            if (rows > std::min(p.most, p.deep) || chance * NEXT < (usual > 0 ? usual : tokens / time) * more) continue;
            on[left++] = &p;
            state.push_back(from[row]);
        }
        on.resize(left);
        lane.clear();
        for (const Plan* p : on) lane.push_back({p->s->aid, p->s->idea.back().token, nullptr});
        from = std::move(state);
    }
    for (const Plan* p : all) p->s->trail.clear();
}

// The same from a network that guesses several tokens in one go. The sessions know what it needs, see flare.hpp.
void Scheduler::look_far(const std::vector<Plan>& plan) {
    const FlareFile& f = m->flare->h;
    const size_t D = size_t(m->h.dim);
    std::vector<std::pair<Seat*, int>> on;
    size_t rows = 0, row = 0;
    for (const Plan& p : plan) {
        p.s->idea.clear();
        const int count = std::min({p.most, p.deep, m->flare->words()});
        // It thinks about one conversation after the other, and a guess needs a row as a word of another conversation does. But that one is right for sure.
        if (count < 1 || plan.size() > 1 || (p.s->rest && p.s->rest--)) continue;
        on.push_back({p.s, count});
        rows += size_t(count);
    }
    if (on.empty()) return;
    const double start = now();
    std::vector<float> h(rows * D), score(rows * BEST);
    std::vector<uint32_t> id(score.size());
    for (const auto& [s, count] : on) {
        need(!zd_ahead(s->session, s->tokens.back(), count, &h[row * D]), zd_error());
        row += size_t(count);
    }
    need(!zd_select(m, h.data(), int(rows), BEST, ZD_AHEAD, id.data(), score.data()), zd_error());
    const double each = (now() - start) / double(on.size());
    step = step > 0 ? step + .1 * (each - step) : each;
    row = 0;
    for (const auto& [s, count] : on) {
        int64_t last = s->tokens.back();
        for (int i = 0; i < count; i++) {
            uint32_t* const token = &id[(row + size_t(i)) * BEST];
            float* const v = &score[(row + size_t(i)) * BEST];
            if (m->flare->chained()) m->flare->follow(&h[(row + size_t(i)) * D], last, BEST, m->muse.cap, token, v);
            const int64_t t = choose(token, v, std::min(BEST, s->answer->o.top_k), s->answer->o, s->tokens.size() + size_t(i), FREE);
            if (m->text.special(t)) break;
            const double x = f.sure[i][0] + f.sure[i][1] * odds(share(token, v, t));
            s->idea.push_back({t, s->chance(i ? 3 : 1, 1 / (1 + std::exp(-x)))});
            last = t;
        }
        row += size_t(count);
    }
}

// Does the network bring more than its time costs? In some texts hardly any guess is sure enough, and a warm computer has less power for
// passes with more rows.
void Scheduler::judge(Seat& s) const {
    const double more = brings - (takes + step) / (cost(1) + glance);
    s.worth += (more - s.worth) / std::min(++s.tried, 2 * TRIES);
    if (s.tried < TRIES) return;
    if (s.worth < 0) {
        s.rest = s.pause = std::clamp(2 * s.pause, REST, IDLE);
        s.worth = s.tried = 0;
    } else if (s.tried > 4 * TRIES)
        s.pause = 0;
}

void Scheduler::alone(const char* error) {
    std::fprintf(stderr, "zerodram: the %s failed: %s\n", scout || far ? "scout" : "draft model", error);
    draft = scout = nullptr;
    far = false;
    for (auto& s : seat) {
        zd_session_close(s->aid);
        s->aid = nullptr;
        s->aided = 0;
        s->idea.clear();
        s->trail = {};
    }
}

void Scheduler::pass() {
    // Lanes of a seat: tokens of the conversation, then guesses.
    struct Share {
        Seat* s;
        int first, count, given;
        const Plan* plan;
        bool tree = false; // its guesses do not simply follow each other, so the session waits for zd_keep
        // If the next token is wanted: the rows from the last token on have their results in `states`, from `at` on.
        int rows = 0, at = 0;
        bool greedy = false;
        std::vector<int32_t> way{0}; // the last token, then the numbers of the guesses that were right, from 1 on
        std::vector<int> spot{};     // where the best tokens after a row are in `found`, -1: they were not looked up
        std::vector<const float*> after{}; // for the scout: the states after its guesses
    };

    Seat* turn = nullptr;
    bool busy = false;
    for (auto& s : seat)
        if (s->answer) {
            busy |= !s->waits && s->answer->left();
            if (s->waits && (!turn || s->answer->start < turn->answer->start)) turn = s.get();
        }
    if (turn && !busy) turn->waits = false;
    std::vector<Seat*> writers, readers;
    for (auto& s : seat)
        if (s->answer) {
            if (__atomic_load_n(&s->answer->quit, __ATOMIC_RELAXED)) {
                finish(*s, Answer::CANCELLED);
                continue;
            }
            if (s->waits || !s->answer->left()) continue;
            if (!s->due())
                finish(*s, Answer::LENGTH);
            else
                (s->tokens.size() - s->fed == 1 ? writers : readers).push_back(s.get());
        }
    if (writers.empty() && readers.empty()) return;
    const double began = now();
    const auto pressed = [&] { // an answer that has no seat yet may wait for what is read here
        if (std::any_of(seat.begin(), seat.end(), [](auto& s) { return s->answer && s->answer->pressing(); })) return true;
        std::lock_guard<std::mutex> g(lock);
        return std::any_of(queue.begin(), queue.end(), [](auto& a) { return a->pressing(); });
    };
    bool calm = !pressed();
    if (calm) {
        Power::ahead(true);
        calm = !pressed();
    }
    if (!calm) Power::ahead(false);
    const size_t D = size_t(m->h.dim);
    std::vector<int64_t> feed;
    std::vector<Share> piece;
    std::vector<Plan> plan;
    // Greedy answers need the exact best token, the others the quick scores of the best ones, and come first.
    std::vector<Share*> open;
    double spent = 0;
    const auto arrange = [&] {
        size_t all = 0;
        for (int greedy = 0; greedy < 2; greedy++)
            for (auto& p : piece) {
                p.greedy = p.s->answer->o.temperature <= 0;
                if (p.greedy != (greedy == 1) || p.s->fed + size_t(p.given) < p.s->tokens.size()) continue;
                p.rows = p.count - p.given + 1;
                p.at = int(all);
                all += size_t(p.rows);
                open.push_back(&p);
            }
        states.resize(std::max<size_t>(1, all) * D);
    };
    // A long prompt that is alone, or several that the neural engine reads one after the other.
    if (writers.empty() && readers[0]->due() > ROWS / 4 &&
        (readers.size() == 1 || std::all_of(readers.begin(), readers.end(), [](Seat* s) { return s->session->whole(int(s->due())); }))) {
        Seat& s = *readers[0];
        // The neural engine takes all of it at once. Else its passes have the same size, and all but the last one end where the
        // memory of a conversation has a new block.
        const auto part = [](int fed, int due) {
            const int parts = (due + fed % R + LONG - 1) / LONG;
            return parts < 2 ? due : std::min((fed + due / parts + R - 1) / R * R, fed / R * R + LONG) - fed;
        };
        const int due = int(s.due()), n = s.session->whole(due) ? due : part(int(s.fed), due);
        piece.push_back({&s, 0, n, n, nullptr});
        arrange();
        const auto from = s.tokens.begin() + ptrdiff_t(s.fed) + n;
        s.session->soon.assign(from, from + part(int(s.fed) + n, due - n));
        s.session->seen = &s.answer->fed;
        const int trail = scout && s.answer->o.limit && n == due ? std::min(n, TRAIL) : 0;
        s.trail.resize(size_t(trail) * m->state());
        s.seen = s.fed + size_t(n - trail);
        const int wrong = zd_append_states(s.session, s.tokens.data() + s.fed, n, ZD_ROW, states.data(), s.trail.data(), trail, &s.answer->quit);
        s.session->seen = nullptr;
        s.session->soon.clear();
        if (wrong) {
            if (less()) return;
            const bool quit = __atomic_load_n(&s.answer->quit, __ATOMIC_RELAXED);
            finish(s, quit ? Answer::CANCELLED : Answer::FAILED, zd_error());
            return;
        }
        s.answer->numbers.passes++;
        s.fed += size_t(n);
        s.answer->fed.store(int(s.fed), std::memory_order_relaxed);
    } else {
        size_t others = 0;
        for (Seat* s : readers) others += s->due();
        // More rows would need more memory.
        const int room = m->feed && !others && writers.size() < size_t(FEW) ? FEW : ROWS;
        for (Seat* s : writers) {
            // A guess needs a row and, if it is right, a place in the answer.
            const int deep = std::min({DEEP, s->answer->o.limit - s->answer->numbers.written - 1, s->answer->left() - 1}),
                      back = m->shape ? s->session->past->back() : TREE, // some conversations cannot take many rows back
                      most = !s->answer->o.guess || deep < 1
                                 ? 0
                                 : std::max(0, std::min({back, wide, room / int(writers.size()) - 1,
                                                         limits.context - int(s->tokens.size())}));
            plan.push_back({s, most, deep, 0, m->shape != nullptr, {}});
        }
        if (scout || far) try {
                scout ? look_ahead(plan) : look_far(plan);
            } catch (const std::exception& e) {
                alone(e.what());
            }
        for (auto& p : plan) {
            const Seat* const s = p.s;
            const int most = p.most, deep = p.deep;
            if (most) foresee(p);
            if (draft && (p.guess.empty() || p.guess[0].right < s->chance(1, .7) - .1))
                p.write = std::min({most, deep, AHEAD});
        }
        weigh(plan, int(std::min<size_t>(others, ROWS)));
        if (far && !others && plan.size() == 1 && !plan[0].s->idea.empty()) judge(*plan[0].s);
        // Go on without it.
        if (draft) try {
                write_ahead(plan);
            } catch (const std::exception& e) {
                alone(e.what());
                for (auto& p : plan)
                    if (p.write) p.guess.clear();
            }
        for (auto& p : plan) {
            piece.push_back({p.s, int(feed.size()), 1 + int(p.guess.size()), 1, &p});
            feed.push_back(p.s->tokens.back());
            for (auto& g : p.guess) feed.push_back(g.token);
        }
        int left = ROWS - int(feed.size());
        for (Seat* s : readers) {
            const int n = int(std::min<size_t>(size_t(left), s->due()));
            if (!n) break;
            piece.push_back({s, int(feed.size()), n, n, nullptr});
            feed.insert(feed.end(), s->tokens.begin() + int64_t(s->fed), s->tokens.begin() + int64_t(s->fed) + n);
            left -= n;
        }
        std::vector<zd_lane> lane(feed.size());
        std::vector<int32_t> parent(feed.size());
        arrange();
        for (auto& p : piece) {
            p.tree = p.plan && !p.plan->chain();
            for (int i = 0; i < p.count; i++) {
                const size_t j = size_t(p.first + i);
                const int row = i - (p.count - p.rows);
                lane[j] = {p.s->session, feed[j], row < 0 ? nullptr : &states[size_t(p.at + row) * D]};
                parent[j] = !i                       ? (p.tree ? -1 : -2)
                            : p.tree && i >= p.given ? p.first + p.given + p.plan->guess[size_t(i - p.given)].after
                                                     : int32_t(j) - 1;
            }
        }
        // The scout starts from the state after every token of an answer, and after the last ones of a prompt.
        const size_t size = m->state();
        std::vector<float*> state(scout ? feed.size() : 0);
        if (scout) {
            std::vector<size_t> wanted;
            for (auto& p : piece)
                for (int i = 0; i < p.count; i++)
                    if (p.s->answer->o.limit && p.s->fed + size_t(i + TRAIL) >= p.s->tokens.size()) wanted.push_back(size_t(p.first + i));
            branches.resize(wanted.size() * size);
            for (size_t i = 0; i < wanted.size(); i++) state[wanted[i]] = &branches[i * size];
        }
        const double start = now();
        if (zd_run_states(lane.data(), parent.data(), scout ? state.data() : nullptr, int(lane.size()))) {
            if (less()) return;
            const std::string e = zd_error();
            for (auto& p : piece) finish(*p.s, Answer::FAILED, e.c_str());
            return;
        }
        spent = now() - start;
        for (auto& p : piece) {
            p.s->answer->numbers.passes++;
            for (int i = 0; i < p.given && scout; i++)
                if (const float* const x = state[size_t(p.first + i)]) p.s->note(p.s->fed + size_t(i), x, size);
            for (int i = p.given; i < p.count && scout; i++) p.after.push_back(state[size_t(p.first + i)]);
            p.s->fed += size_t(p.given);
            if (p.s->answer) p.s->answer->fed.store(int(p.s->fed), std::memory_order_relaxed);
        }
    }
    // The next tokens. If the table of all tokens comes from the disk, one look at it serves all rows. In memory every row
    // takes time, so a look is for the rows that are needed, and for those that probably will be.
    int64_t guessed[2] = {}, right[2] = {}, written = 0; // [1]: guesses of the draft model or of the scout
    double looked = 0;
    std::vector<int> ask;
    while (!open.empty()) {
        ask.clear();
        int quick = 0, k = 1;
        for (Share* p : open) {
            const int last = p->way.back();
            p->spot.assign(size_t(p->rows), -1);
            const auto guess = [&](int row) -> const Guess& { return p->plan->guess[size_t(row) - 1]; };
            const double least = m->feed ? 0 : SOON * (last ? guess(last).all : 1);
            for (int i = last; i < p->rows; i++) {
                int from = i;
                while (from > last) from = guess(from).after + 1;
                if (from != last || (i > last && guess(i).all < least)) continue;
                p->spot[size_t(i)] = int(ask.size());
                ask.push_back(p->at + i);
            }
            if (p->greedy) continue;
            quick = int(ask.size());
            k = std::max(k, p->s->answer->o.top_k);
        }
        const float* x = states.data();
        if (ask.size() < states.size() / D) {
            asked.resize(ask.size() * D);
            for (size_t i = 0; i < ask.size(); i++) std::copy_n(&states[size_t(ask[i]) * D], D, &asked[i * D]);
            x = asked.data();
        }
        found.resize(ask.size() * size_t(k));
        scores.resize(found.size());
        const double start = now();
        const auto look = [&](int from, int to, int best, int exact) {
            const size_t at = size_t(from) * size_t(k);
            return from < to && zd_select(m, x + size_t(from) * D, to - from, best, exact, &found[at], &scores[at]);
        };
        if (look(0, quick, k, 0) || look(quick, int(ask.size()), 1, 1)) {
            const std::string e = zd_error();
            for (auto& p : piece)
                if (p.s->answer) finish(*p.s, Answer::FAILED, e.c_str());
            return;
        }
        looked += now() - start;
        size_t left = 0;
        for (Share* p : open) {
            Seat& s = *p->s;
            const int tried = p->count - p->given;
            // So every kind gets another try after a while.
            if (p->way.size() == 1)
                for (double& e : s.ease) e *= .99;
            // Guesses that were right.
            bool more = true;
            while (more && p->spot[size_t(p->way.back())] >= 0) {
                const int last = p->way.back();
                const int row = p->spot[size_t(last)];
                const size_t j = size_t(std::min(row, quick)) * size_t(k) + size_t(std::max(0, row - quick));
                const int64_t t = next(s, x + size_t(row) * D, &found[j], &scores[j]);
                int hit = 0;
                for (int g = last; g < tried; g++) {
                    const Guess& y = p->plan->guess[size_t(g)];
                    if (y.after != last - 1) continue;
                    if (y.token == t) hit = g + 1;
                    double& e = s.ease[y.kind];
                    e = std::clamp(e + .25 * ((y.token == t) - y.right), -4., 4.);
                }
                const size_t had = s.tokens.size();
                add(s, t);
                written++;
                more = hit && s.answer && s.tokens.size() == had + 1 && s.tokens.back() == t; // or its thoughts are over
                if (!more) break;
                p->way.push_back(hit);
                if (scout) s.note(s.fed, p->after[size_t(hit) - 1], m->state());
                s.fed++;
            }
            if (more) {
                open[left++] = p;
                continue;
            }
            const int used = int(p->way.size()) - 1;
            for (int g = 0; g < tried; g++) guessed[p->plan->guess[size_t(g)].kind & 1]++;
            for (int g = 1; g <= used; g++) right[p->plan->guess[size_t(p->way[size_t(g)]) - 1].kind & 1]++;
            if (p->tree ? zd_keep(s.session, p->way.data(), used + 1)
                        : tried > used && zd_truncate(s.session, int(s.fed))) {
                if (s.answer)
                    finish(s, Answer::FAILED, zd_error());
                else
                    restart(s);
            }
            s.keep(s.fed);
        }
        open.resize(left);
    }
    if (spent > 0) learn(int(feed.size()), m->feed ? spent + looked : spent);
    if (written) {
        flown = FLOW * flown + double(written);
        passed = FLOW * passed + (now() - began);
    }
    if (written && !m->feed) glance += (glance > 0 ? .2 : 1) * (looked / double(written) - glance);
    std::lock_guard<std::mutex> g(lock);
    sum.passes++;
    sum.written += written;
    sum.guessed += guessed[0] + guessed[1];
    sum.right += right[0] + right[1];
    sum.drafted += guessed[1];
    sum.drafted_right += right[1];
}

int64_t Scheduler::next(const Seat& s, const float* x, const uint32_t* id, const float* score) {
    const Answer& a = *s.answer;
    const int k = a.o.temperature <= 0 ? 1 : a.o.top_k;
    const Plain& plain = a.o.plain;
    const bool words = !plain.words.empty() && !a.musing && k > 1, steady = plain.steady > 0 && k > 1;
    if (!plain.pictures && !plain.letters && !words && !steady) return choose(id, score, k, a.o, s.tokens.size());
    const std::string_view said = std::string_view(a.text).substr(std::min(a.spoken, a.text.size()));
    uint32_t good[MOST];
    float best[MOST];
    std::string text;
    int n = 0;
    const Plain::Sort last = Plain::sort(a.text.empty() ? plain.past : a.text, true);
    const auto sift = [&](const uint32_t* v, const float* w, int count) {
        std::bitset<MOST> odd, strange, slip;
        if (steady) {
            Plain::Sort top = Plain::NONE;
            for (int i = 0; i < std::min(count, k); i++) {
                text.clear();
                m->text.decode(v[i], text);
                const Plain::Sort x = Plain::sort(text, false);
                if (!i) top = x;
                odd[size_t(i)] = double(w[i]) - double(w[0]) < std::log(plain.steady) && Plain::within(last, top, x);
            }
        }
        if ((plain.letters || words) && k > 1) {
            double all = 0, some = 0;
            const auto chance = [&](int i) { return std::exp(double(w[i]) - double(w[0])); };
            for (int i = 0; i < std::min(count, k); i++) {
                text.clear();
                m->text.decode(v[i], text);
                all += chance(i);
                if ((strange[size_t(i)] = plain.letters && plain.strange(text)))
                    some += chance(i);
                else
                    slip[size_t(i)] = words && plain.slips(said, text);
            }
            for (int i = 0; i < std::min(count, k); i++) {
                if (slip[size_t(i)] && chance(i) < .8 * all) odd[size_t(i)] = true; // a word of another language needs nearly all of them
                if (!strange[size_t(i)]) continue;
                text.clear();
                m->text.decode(v[i], text);
                if (some < plain.needs(a.text.empty() ? plain.past : a.text, text) * all) odd[size_t(i)] = true; // else it is sure of them
            }
        }
        for (int i = n = 0; i < count && n < k; i++) {
            if (odd[size_t(i)]) continue;
            text.clear();
            m->text.decode(v[i], text);
            if (plain.pictures && !plain.fits(a.text, text)) continue;
            good[n] = v[i];
            best[n++] = w[i];
        }
        return n > 0;
    };
    if (!sift(id, score, k)) { // rare
        const int most = int(std::min<int64_t>(MOST, m->h.vocab));
        std::vector<uint32_t> more(static_cast<size_t>(most));
        std::vector<float> value(more.size());
        need(!zd_select(m, x, 1, most, a.o.temperature <= 0, more.data(), value.data()), zd_error());
        if (!sift(more.data(), value.data(), most)) return id[0];
    }
    return choose(good, best, n, a.o, s.tokens.size());
}

namespace {
// Do the last tokens of a text go round in circles? A model that has got into that never leaves it. In a window of tokens, the smallest one with `least`
// of them and every other one about 1.4 times as wide, only every share-th group of twelve in a row is new then. The sentences that come back may change
// their order. count: so many tokens may belong to it. Is asked after every token, and looks only now and then.
bool circles(const std::vector<int64_t>& t, int count, int least, int share) {
    constexpr int GROUP = 12;
    std::vector<uint64_t> group;
    for (int k = 0; k < 9; k++) {
        const int wide = (k & 1 ? least * 181 / 128 : least) << (k / 2);
        if (wide > count) break;
        if (count % (wide / 8)) continue;
        group.clear();
        for (const int64_t *p = t.data() + t.size() - wide, *const end = p + wide - GROUP; p <= end; p++) {
            uint64_t h = 0;
            for (int i = 0; i < GROUP; i++) h = (h ^ (h >> 29) ^ uint64_t(p[i])) * 0x9E3779B97F4A7C15ull;
            group.push_back(h);
        }
        std::sort(group.begin(), group.end());
        if ((std::unique(group.begin(), group.end()) - group.begin()) * share <= wide) return true;
    }
    return false;
}
} // namespace

// The temperature depends on nothing but the text, so the same answer comes whatever was guessed before.
void Answer::heed(std::string_view s) {
    if (o.blocks.empty()) return;
    fence.add(s);
    o.temperature = warm;
    for (const auto& [kind, most] : o.blocks)
        if (fence.open() && fence.name == kind) o.temperature = std::min(o.temperature, most);
}

void Scheduler::add(Seat& s, int64_t t) {
    Answer& a = *s.answer;
    if (!a.numbers.written++) {
        a.numbers.first = now() - a.start;
        if (a.pressing()) Power::hurry(5);
    }
    const size_t before = a.text.size();
    const bool end = !m->text.next(t, a.place, a.text);
    if (end && !a.musing) {
        finish(s, Answer::STOP);
        return;
    }
    if (!end) {
        s.push(t);
        size_t longest = 0, cut = std::string::npos;
        for (auto& x : a.o.stop) longest = std::max(longest, x.size());
        for (auto& x : a.o.stop) cut = std::min(cut, a.text.find(x, before - std::min(before, longest - 1)));
        if (cut != std::string::npos) {
            a.text.resize(cut);
            finish(s, Answer::STOP);
            return;
        }
        const bool was = a.musing;
        a.musing = m->text.musing(a.musing, t, a.place);
        if (was && !a.musing) a.spoken = a.text.size();
        if (!a.musing) a.heed(std::string_view(a.text).substr(std::max(before, a.spoken)));
        (a.musing ? a.mused : a.told)++;
        if (a.musing) {
            if ((!a.o.thoughts || a.mused < a.o.thoughts) && (a.hurried() || circles(s.tokens, a.mused, 200, 3))) a.o.thoughts = a.mused;
            if (a.o.settle && a.mused >= a.tried + ASKED && (!a.o.thoughts || a.mused < a.o.thoughts) && pauses(a.text, a.mused - a.tried >= ASKED + 24)) attempt(s);
        } else if (circles(s.tokens, a.told, 400, 8)) {
            // A program may well have a table of zeros, so it needs much more of the same.
            size_t marks = 0;
            for (size_t i = a.spoken; (i = a.text.find("```", i)) != a.text.npos; i += 3) marks++;
            if (marks % 2 == 0 || circles(s.tokens, a.told, 4096, 16)) {
                a.numbers.round = true;
                finish(s, Answer::LENGTH);
                return;
            }
        }
    }
    // Its thoughts have taken long enough. Or it wants to stop inside of them, and the answer is still missing.
    if (const int most = a.o.thoughts; a.musing && (end || (most && a.mused >= most))) {
        // At the end of a line, soon also at the end of a sentence, and then anywhere.
        const std::string& x = a.text;
        const size_t n = x.size();
        const bool line = n && x[n - 1] == '\n', full = n > 1 && std::strchr(".!?", x[n - 1]) && !std::isdigit(uint8_t(x[n - 2]));
        const bool haste = a.hurried();
        const int late = a.mused - most;
        if (end || line || (full && late >= (haste ? 0 : most / 16 + 16)) || late >= (haste ? 32 : most / 8 + 32)) {
            const auto write = [&](const std::vector<int64_t>& v) {
                for (int64_t i : v) s.push(i);
                a.numbers.written += int(v.size());
            };
            if (!line && !m->text.hint().empty()) {
                std::vector<int64_t> gap;
                m->text.encode(end ? "\n" : "\n\n", false, gap);
                write(gap);
            }
            if (!end) write(m->text.hint());
            write(m->text.finish());
            for (int64_t i : m->text.finish()) m->text.next(i, a.place, a.text);
            a.musing = false;
            a.spoken = a.text.size();
        }
    }
    if (!a.musing && a.trial) std::exchange(a.trial, nullptr)->cancel();
    if (a.numbers.written >= a.o.limit || s.tokens.size() >= size_t(limits.context)) {
        finish(s, Answer::LENGTH);
        return;
    }
    publish(a, false);
}

// What would the answer be if the thoughts ended with this line? A copy of the conversation writes a short one. It costs little, because its tokens
// go through the weights together with those of the thoughts. Its result counts HELD tokens later, so the company of others never changes an answer.
void Scheduler::attempt(Seat& s) {
    Answer& a = *s.answer;
    const auto t = std::make_shared<Answer>();
    t->tokens = s.tokens;
    t->tokens.insert(t->tokens.end(), m->text.finish().begin(), m->text.finish().end());
    m->text.encode("Final answer:", false, t->tokens);
    a.tried = a.mused;
    if (t->tokens.size() + 32 >= size_t(limits.context)) return;
    t->numbers.prompt = int(t->tokens.size());
    t->place = m->text.place(t->tokens);
    t->o.temperature = 0;
    t->o.limit = 24;
    t->o.stop = {"\n"};
    t->o.keep = false;
    t->o.calm = true; // the answer itself says whether somebody waits
    t->owner = a.owner;
    t->name = a.name;
    t->start = now();
    t->of = s.answer;
    t->beside = true;
    a.trial = t;
    a.numbers.tries++;
    std::lock_guard<std::mutex> g(lock);
    queue.push_front(t);
}

void Scheduler::settle(Answer& a, Answer& trial, bool good) {
    a.trial = nullptr;
    std::string says; // without spaces and signs
    for (char c : trial.text)
        if (std::isalnum(uint8_t(c)) || c & 0x80 || c == '-' || c == '.' || c == ',' || c == '/') says += char(std::tolower(uint8_t(c)));
    while (!says.empty() && std::strchr(".,-/", says.back())) says.pop_back();
    if (!good || says.empty()) return;
    a.same = says == a.would ? a.same + 1 : 1;
    a.would = says;
    if (a.same < AGREED || (a.o.thoughts && a.o.thoughts <= a.tried + HELD + 1)) return;
    a.o.thoughts = a.tried + HELD + 1;
    a.numbers.settled = true;
}

void Scheduler::publish(Answer& a, bool all) {
    size_t end = a.text.size();
    // This may become a stop text.
    if (!all) {
        end = whole(a.text);
        size_t hold = 0;
        for (auto& x : a.o.stop)
            for (size_t n = std::min(x.size() - 1, end); n > hold; n--)
                if (!a.text.compare(end - n, n, x, 0, n)) {
                    hold = n;
                    break;
                }
        end -= hold;
    }
    if (end <= a.sent && !all) return;
    {
        std::lock_guard<std::mutex> g(a.lock);
        if (end > a.sent) {
            a.ready.append(a.text, a.sent, end - a.sent);
            a.sent = end;
        }
    }
    a.more.notify_all();
}

// Forgets the conversation of a seat.
void Scheduler::restart(Seat& s) {
    zd_session_close(s.session);
    s.session = zd_session_open(m, limits.context);
    s.tokens.clear();
    s.fed = s.saved = 0;
    s.owes = false;
    s.keep(0);
}

void Scheduler::finish(Seat& s, Answer::State state, const char* error) {
    std::shared_ptr<Answer> a = std::move(s.answer);
    s.answer = nullptr;
    s.waits = false;
    s.tokens.resize(std::min(s.fed, s.tokens.size()));
    s.keep(s.tokens.size());
    s.used = ++clock;
    a->numbers.total = now() - a->start;
    publish(*a, true);
    if (state == Answer::FAILED && !s.brief) restart(s);
    if (a->trial) a->trial->cancel();
    if (s.brief) {
        if (const auto of = a->of.lock(); of && of->trial == a) settle(*of, *a, state == Answer::STOP || state == Answer::LENGTH);
        return;
    }
    {
        std::lock_guard<std::mutex> g(lock);
        sum.answers++;
        sum.reused += a->numbers.reused;
    }
    {
        std::lock_guard<std::mutex> g(a->lock);
        a->error = error;
        a->state = state;
    }
    a->more.notify_all();
    // A long text goes to a file when it has been read, bit by bit perhaps.
    const int read = std::min(int(s.fed), a->numbers.prompt);
    if (!shelf || state == Answer::FAILED) return;
    if (a->o.always) { // The last token of what is only read is not computed
        if (read + 1 >= a->numbers.prompt && read <= 4 * Shelf::LEAST) shelf->keep(*s.session, s.tokens, read, 0, nullptr, a->start);
        return;
    }
    s.owes |= read - a->numbers.reused >= Shelf::LEAST;
    if (!a->o.keep || !s.owes || int(s.fed) < a->numbers.prompt || read - int(s.saved) < Shelf::LEAST) return;
    if (!shelf->keep(*s.session, s.tokens, read, int(s.saved), &a->name, a->start)) return;
    s.saved = size_t(read);
    s.owes = false;
}
} // namespace zd
