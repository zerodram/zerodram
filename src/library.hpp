// The models that can be downloaded, and the downloads.
#pragma once
#include "slim.hpp"
#include "source.hpp"
#include <array>
#include <cstdint>
#include <map>
#include <memory>
#include <mutex>
#include <string>
#include <vector>

namespace zd {
struct Offer {
    std::string id, file, url, sha; // sha: SHA-256 of the file
    std::string about;              // a sentence in English
    int64_t bytes = 0;
    int64_t experts = 0; // 0: it needs its whole file
    std::string of;      // the id of the model that this one changes, see thin.hpp. It needs that one, too
    std::string card;    // the whole entry of the catalogue, as JSON without the braces
    // Small files that come with the model and leave with it. Two make it faster, see zd_scout and zd_sieve, and one lets it see, see
    // zd_eye. A model that changes another one uses those of that one.
    static constexpr const char* OTHERS[] = {"scout", "sieve", "eyes"};
    std::shared_ptr<const Offer> scout{}, sieve{}, eyes{};
    std::array<const Offer*, 3> others() const { return {scout.get(), sieve.get(), eyes.get()}; } // null: there is none
};

class Library {
public:
    enum State { NONE, PART, HERE, CHECKING, LOADING, FAILED }; // NONE: not on this computer. PART: some of it is

    struct Now {
        State state = NONE;
        int64_t bytes = 0, done = 0; // of the file. If another model is missing that it changes: of both
        double speed = 0; // bytes per second
        bool dry = false; // the network is away. It tries again and again
        std::string error;
        // Can it be used? Even a part of a large model can: what is missing comes when it is needed. start: this happens as
        // soon as so many bytes are there, 0: this is not known yet. limit: no more of them stay on the disk, 0: all.
        bool ready = false;
        int64_t start = 0, limit = 0;
        // A lighter copy: of so many bytes, or it will have about so many. done is then a part of the original.
        int64_t light = 0;
        Slim::Wish wish;
        float harm = 0; // see Slim::Now
    };

    explicit Library(std::string folder);
    ~Library(); // stops the downloads. What has arrived stays, and the next time goes on from there

    // Begins a download, or goes on with it, with those of its small files, and with the one of the model that it changes. disk: at most so many bytes of the file stay on the disk. 0: all of them, or as
    // many as there is room for. With a limit, a complete file loses the experts that are used least; nobody may have it
    // open. Throws std::invalid_argument if there is no such model.
    void get(const std::string& id, int64_t disk = 0);
    // Makes a lighter copy, or goes on with it. It takes the place of the file, or of what has arrived of it, and nobody may
    // have that part open. Throws std::invalid_argument if there is no such model.
    void light(const std::string& id, const Slim::Wish&);
    void stop(const std::string& id);
    // Deletes a weight file, or the part of it that has arrived. Of a link only the link goes. file: without the folder
    void remove(const std::string& file);
    // Takes a GGUF file into the folder that lies elsewhere on this computer, as a link: nothing is copied. Returns its name in the folder.
    // Throws std::invalid_argument if the engine cannot open it.
    std::string add(const std::string& path);
    Now now(const Offer&);
    // The work on a lighter copy. False: there is none now
    bool lighter(const Offer&, Slim::Now&);
    std::string describe(); // JSON
    const Offer* find(const std::string& id) const; // by id or file, or null

    const std::string folder;
    std::vector<Offer> offers;

    // Where models are if nobody says something else: the same folder for the program and for the app.
    static std::string usual_folder();
    static std::string size(int64_t bytes); // "10.7 GB"

private:
    Now own(const Offer&); // only of its own file
    void begin(const Offer&, int64_t disk);
    void end(const std::string& file);

    std::mutex lock;
    std::map<std::string, std::shared_ptr<Source>> jobs; // by file, those that were asked for
    std::map<std::string, std::unique_ptr<Slim>> slims;   // the same for lighter copies
    std::map<std::string, std::string> errors;           // of downloads that could not begin
};
} // namespace zd
