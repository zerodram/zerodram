"""resieve.py SIEVE MODEL OUT: the same file for the quick choice of words, for another file of the model with the same output table (large/sieve.py: the digest of the model at 200, its own at 232, 4096 bytes in the head)"""
import hashlib, sys
a, model, out = sys.argv[1:4]; b = bytearray(open(a, 'rb').read()); HEAD = 4096
assert hashlib.sha256(bytes(b[:232]) + bytes(32) + bytes(b[264:HEAD])).digest() == b[232:264], 'the head is another one'
with open(model, 'rb') as f: f.seek(216); b[200:232] = f.read(32)
b[232:264] = hashlib.sha256(bytes(b[:232]) + bytes(32) + bytes(b[264:HEAD])).digest(); open(out, 'xb').write(b); print(out, len(b), hashlib.sha256(b).hexdigest())
