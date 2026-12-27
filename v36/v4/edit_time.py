p='src/bridge.hpp'; t=open(p).read()
def ch(a,b):
    global t
    assert t.count(a)==1,(t.count(a),a); t=t.replace(a,b)
ch('    void chain(int blocks, int slots, const std::vector<Step>& step) {\n','''    static double clock() { timespec c; clock_gettime(CLOCK_MONOTONIC, &c); return double(c.tv_sec) + 1e-9 * double(c.tv_nsec); }
    struct Laps {
        std::map<std::string, std::vector<double>> all; double begin = clock(), busy = 0;
        ~Laps() { fprintf(stderr, "ENGINE busy %.2f of %.2f s\\n", busy, clock() - begin); for (auto& [k, v] : all) { double s = 0; for (double x : v) s += x; fprintf(stderr, "%-28s", k.c_str()); for (double x : v) fprintf(stderr, " %6.2f", x); fprintf(stderr, "\\n"); } }
    };
    static Laps& laps() { static Laps l; return l; }
    void chain(int blocks, int slots, const std::vector<Step>& step) {
        std::vector<double> took(step.size() + 3, 0.);
        const double began = clock();
''')
ch('                finish(soon);\n                continue;','                { const double c = clock(); finish(soon); took[step.size()] += clock() - c; }\n                continue;')
ch('            w.job = step[w.at].run(now);\n','            const double c0 = clock(); const bool disk = now == late;\n            w.job = step[w.at].run(now);\n            took[disk ? step.size() + 1 : size_t(w.at)] += clock() - c0;\n')
ch('        if (!good()) throw Failure("the neural engine failed");\n    }\n    const int32_t* cancel','''        if (!good()) throw Failure("the neural engine failed");
        took[step.size() + 2] = clock() - began;
        auto& sum = laps().all[std::to_string(step.size()) + " steps, wait, disk, all"];
        sum.resize(took.size());
        for (size_t i = 0; i < took.size(); i++) sum[i] += took[i];
    }
    const int32_t* cancel''')
ch('            const char* const e = f(*engine);\n','            const double c0 = clock();\n            const char* const e = f(*engine);\n            laps().busy += clock() - c0;\n')
t=t.replace('#pragma once\n','#pragma once\n#include <ctime>\n#include <cstdio>\n#include <string>\n',1)
open(p,'w').write(t)
