# included by mkprof.py if DETAIL is set: f is the copy of hybrid.hpp
f.ch("        queries.assign(size_t(F4 * fours * ASKS) * size_t(UNIT), 0);\n", """        static double d1, d2, d3; static std::atomic<int64_t> du{0}, dw{0}, dz{0}, dn{0}, fails{0}; static int64_t times, rows; const double t1 = tick();
        queries.assign(size_t(F4 * fours * ASKS) * size_t(UNIT), 0);
""")
f.ch("        const auto keys = [&](int row) {", "        const double t2 = tick();\n        const auto keys = [&](int row) {")
f.ch("        z.pool.run(F4, [&](int j, int) {\n            thread_local std::vector<int> best;", """        const double t3 = tick();
        struct End { std::function<void()> f; ~End() { f(); } } const end{[&] { d1 += t2 - t1; d2 += t3 - t2; d3 += tick() - t3; rows += F4; if (++times % 80 == 0) { const double k = 1e3 / 80;
            fprintf(stderr, "DETAIL per call of %.0f rows: queries %.3f, search %.3f, take %.3f ms; threads: unit %.3f, float and best %.3f, waiting %.3f, without unit %.3f ms; %.2f rows again\\n", double(rows) / 80, k * d1, k * d2, k * d3, 1e-9 * k * double(du), 1e-9 * k * double(dw - du), 1e-9 * k * double(dz), 1e-9 * k * double(dn), double(fails) / 80);
            d1 = d2 = d3 = 0; rows = 0; du = dw = dz = dn = fails = 0; } }};
        z.pool.run(F4, [&](int j, int) {
            thread_local std::vector<int> best;""")
f.ch("                    m.isa->search(packed, size_t(UNIT), leaf->key[0][0], sizeof(Leaf), size_t(end - at), sum[0][0][0]);\n", """                    const uint64_t u1 = ticks();
                    m.isa->search(packed, size_t(UNIT), leaf->key[0][0], sizeof(Leaf), size_t(end - at), sum[0][0][0]);
                    du += int64_t(ticks() - u1);
""")
f.ch("                const int least = keys(from)", "                const uint64_t u3 = ticks(); struct Rest { uint64_t a; ~Rest() { dw += int64_t(ticks() - a); } } const rest{u3};\n                const int least = keys(from)")
f.ch("                        doze(next, i);\n", "                        const uint64_t w1 = ticks(); doze(next, i); dz += int64_t(ticks() - w1);\n")
f.ch("                    if (guess && !best(j).enough()) {\n", "                    if (guess && !best(j).enough()) {\n                        fails++;\n")
f.ch("            for (int e = high; e > low; e -= LINE)\n                for (int j = from; j < to; j++) slowly(j, e);\n", "            const uint64_t n1 = ticks(); struct Slow { uint64_t a; ~Slow() { dn += int64_t(ticks() - a); } } const without{n1};\n            for (int e = high; e > low; e -= LINE)\n                for (int j = from; j < to; j++) slowly(j, e);\n")
