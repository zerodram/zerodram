// A newer version of this program, and how it takes the place of this one. Nobody is asked by itself: somebody calls look(), or the page
// does, if it may.
//
// The newest version is the one to which the address of the newest files leads. All files come from that version, so that two never mix,
// and have to fit to its checksums. The new program lies beside this one until it has shown that it runs. Then the two are exchanged. If
// that does not work, everything is as it was before.
#pragma once
#include <atomic>
#include <cstdint>
#include <functional>
#include <mutex>
#include <string>
#include <thread>

namespace zd {
class Update {
public:
    enum State { NOTHING, LOADING, READY, PLACED };

    struct Now {
        State state = NOTHING;
        std::string newest; // the version that there is. Empty: nobody has looked yet
        bool newer = false; // than this one
        std::string page;   // tells what is new in it
        // Why this program cannot be exchanged from here. Empty: it can.
        //   "built"   it does not come from a package of the project
        //   "moved"   macOS runs it from a hidden place, since nobody has moved the app out of the folder of the downloads
        //   "locked"  only somebody else may write there
        //   "open"    the app is open, and this is another program of it
        std::string obstacle;
        std::string error; // why the last download has failed
        int64_t done = 0, bytes = 0;
    };

    explicit Update(bool tied); // tied: the app has started this program
    ~Update();                  // ends a download

    // Takes seconds. go: false ends it. Throws if there is no answer.
    void look(const std::function<bool()>& go = [] { return true; });
    void load(); // begins to download the version that look() has found
    void stop();
    void place(); // after READY. This program goes on, and the next start is one of the new version. Throws
    Now now() const;
    void tidy(); // takes away what an earlier exchange has left. Before all others

    const std::string from; // address of the newest files. Empty: nobody wants to know
    std::string program;    // the file that somebody starts in the terminal. Empty: see "built"

private:
    void fetch(const std::string& base, const std::string& version);
    std::string hindered() const;

    const bool tied;
    std::string target, work; // what is exchanged, an app or the folder of a package. work: a folder beside it, or in it
    mutable std::mutex lock;
    Now is;
    std::string base; // address of the files of the newest version
    std::atomic<bool> going{true};
    std::atomic<int64_t> done{0}, bytes{0};
    std::thread worker;
};
} // namespace zd
