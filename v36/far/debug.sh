# A copy of the engine that says which way a text goes
rsync -a --delete --exclude .git --exclude results $S/big/neural/ $S/t/far/tree/; cd $S/t/far/tree; /usr/bin/python3 - <<'PY'
p='src/branched.hpp'; t=open(p).read()
a='            sweeps = rows > m.batch;\n'; assert t.count(a)==1
t=t.replace(a,a+'            if (end - from > 2000 || sweeps) std::fprintf(stderr, "  at %d of %d: %d rows, %s\\n", from, end, c, sweeps ? "neural" : "processor");\n')
a='            } catch (const Bridge::Full&) {\n'; assert t.count(a)==1
t=t.replace(a,a+'                std::fprintf(stderr, "  FULL\\n");\n')
open(p,'w').write(t)
p='src/decoder.hpp'; t=open(p).read()
a='            sweeps = many;\n'; assert t.count(a)==1
t=t.replace(a,a+'            if (count - at > 2000 || many) std::fprintf(stderr, "  at %d of %d: %d rows, %s\\n", s.n + at, s.n + count, many ? many : m.batch, many ? "neural" : "processor");\n')
a='            } catch (const Bridge::Full&) {\n'; assert t.count(a)==1
t=t.replace(a,a+'                std::fprintf(stderr, "  FULL\\n");\n')
open(p,'w').write(t)
p='src/engine.cpp'; t=open(p).read()
a='} catch (const Bridge::Failure&) { // the processor computes all of it\n'; assert t.count(a)==1
t=t.replace(a,'} catch (const Bridge::Failure& e) { // the processor computes all of it\n                    std::fprintf(stderr, "  FAILED at %d of %d: %s\\n", s->past->done, s->n + n, e.what());\n')
a='                    } catch (const Bridge::Failure&) {\n'; assert t.count(a)==1
t=t.replace(a,'                    } catch (const Bridge::Failure& e) {\n                        std::fprintf(stderr, "  FAILED: %s\\n", e.what());\n')
open(p,'w').write(t)
PY
NVCC=none ./build.sh $S/t/far/build 2>&1 | grep -E "error" -A6 | head -20
