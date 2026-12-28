#include "thin.hpp"
#include "model.hpp"
#include "sha.hpp"
#include "source.hpp"
#include <cstring>
#include <fcntl.h>
#include <sys/stat.h>
#include <unistd.h>
using namespace zd;

namespace {
constexpr const char *DAMAGED = "the file with the changes of a fine-tuned model is damaged", *UNREAD = "cannot read the file with the changes of a fine-tuned model";

struct Handle {
    int f;
    explicit Handle(const char* path) : f(open(path, O_RDONLY | O_CLOEXEC)) {}
    ~Handle() {
        if (f >= 0) close(f);
    }
};

bool head(int f, ThinFile& h) { return f >= 0 && pread(f, &h, sizeof h, 0) == ssize_t(sizeof h) && !std::memcmp(h.magic, "ZDTHIN01", 8); }
} // namespace

bool Thin::known(const char* path) {
    ThinFile h;
    return head(Handle(path).f, h);
}

std::string Thin::base(const char* path) {
    ThinFile h;
    need(head(Handle(path).f, h), UNREAD);
    const std::string all = path, name(h.base, strnlen(h.base, sizeof h.base));
    need(!name.empty() && name[0] != '.' && name.find_first_of("/\\") == std::string::npos, DAMAGED);
    const size_t slash = all.rfind('/');
    const std::string other = (slash == std::string::npos ? "" : all.substr(0, slash + 1)) + name;
    Source::Now part; // it may still be on its way
    need(!access(other.c_str(), F_OK) || Source::look(other, part), ("this model needs " + name + " in the same folder").c_str());
    return other;
}

Thin::Thin(const char* path, const zd_model& m) {
    const Handle f(path);
    struct stat s;
    need(head(f.f, h) && !fstat(f.f, &s), UNREAD);
    const int64_t layers = m.h.layers, front = ThinFile::HEAD + layers * ThinFile::PARTS * int64_t(sizeof(ThinPart));
    need(m.h.kind == 4 && m.compact && !m.guide && !std::memcmp(h.model, m.h.digest, 32) && h.layers == layers, "this file changes another model");
    need(h.bytes == s.st_size && h.bytes >= front && h.bytes < 1LL << 32, DAMAGED);
    room = Map(size_t(h.bytes));
    transfer(f.f, false, room.p, size_t(h.bytes), 0, UNREAD);
    std::memset(room.p + offsetof(ThinFile, digest), 0, sizeof h.digest);
    Sha sum;
    sum.add(room.p, size_t(h.bytes));
    sum.end(digest);
    need(!std::memcmp(digest, h.digest, 32), DAMAGED);
    const auto inside = [&](int64_t at, int64_t bytes) { return at >= front && at % 64 == 0 && at <= h.bytes && bytes <= h.bytes - at; };
    const auto finite = [&](const float16_t* v, int64_t n) {
        for (int64_t i = 0; i < n; i++) need(std::isfinite(float(v[i])), DAMAGED);
    };
    for (int64_t i = 0; i < layers * ThinFile::PARTS; i++) {
        const ThinPart& q = reinterpret_cast<const ThinPart*>(room.p + ThinFile::HEAD)[i];
        const Tree& t = m.hybrid[size_t(i / ThinFile::PARTS)].m[3 + i % ThinFile::PARTS].t;
        Part p;
        if (q.rank) {
            const int64_t in = int64_t(q.inputs) * q.rank, out = int64_t(q.outputs) * q.rank;
            need(q.inputs == t.k && q.outputs == t.panels * R && q.rank > 0 && q.rank % R == 0 && q.rank <= MOST, DAMAGED);
            need(inside(q.unit, 8 * q.rank) && inside(q.down, 2 * in) && inside(q.up, 2 * out), DAMAGED);
            const float* const unit = reinterpret_cast<const float*>(room.p + q.unit);
            p = {q.inputs, q.rank, q.outputs, unit, unit + q.rank, reinterpret_cast<const float16_t*>(room.p + q.down), reinterpret_cast<const float16_t*>(room.p + q.up)};
            for (int k = 0; k < 2 * q.rank; k++) need(std::isfinite(unit[k]), DAMAGED);
            finite(p.in, in);
            finite(p.out, out);
        }
        parts.push_back(p);
    }
    // Conversations of one of the models are of no use for the other one.
    Sha both;
    both.add(m.h.digest, 32);
    both.add(h.digest, 32);
    both.end(digest);
}
