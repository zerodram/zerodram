"""Models and sessions on top of the C library. Sessions are thread-safe; calls on one session run one at a time."""
import ctypes as C
import json
import os
import sys
import threading
from pathlib import Path
from typing import NamedTuple

import numpy as np

NEON, SCALAR, FAULT, DISK, LOCAL, LEARN = 1, 2, 4, 8, 16, 32  # flags of Model
CHAT, CODE = 0, 1  # see Model.mode


class Error(RuntimeError):
    pass


class Cancelled(Error):
    pass


class Picture(NamedTuple):
    """What a model has seen, see Model.see: rows * columns token numbers, which are below zero. fine: it has details that were lost."""
    rows: int
    columns: int
    ids: np.ndarray
    fine: bool = False


class Lane(C.Structure):
    _fields_ = [('session', C.c_void_p), ('token', C.c_int64), ('hidden', C.c_void_p)]


# The functions of include/zerodram.h without zd_: result, then arguments.
# p pointer, i int, l int64, f float, d double, s string, - nothing
FUNCTIONS = dict(
    error='s', open='psiil', open_gpu='psiilil', close='-p', skip='ipf', prefer='ipf', rough='ipf', mode='ipi', info='ipp', tier='sp', names='ippp',
    note='sp', stats='ipp', moved='lp', helped='lp', gripped='lp', session_open='ppi', session_close='-p', fork='pp', length='ip', size='lp',
    filed='lp', truncate='ipi', append='ippiipp', append_states='ippiippip', run='ipi', run_tree='ippi', run_states='ipppi',
    scout='pspil', keep='ippi', select='ippiiipp', scores='ippip', guess='ipplipp', export_kv='ipiip', encode='lpslipl', decode='lpplpl',
    chat='lpppipl', sieve='ips', study='ips', quick='ip', sift='ipspl', flare='ips', ahead='iplip', follow='ipplipp', ease='ipl', eye='ips',
    see='ippiiippp', picture='ipiipp', seen='iplp', chat_parts='lpppppipl', unfold='ipiip', pack='lpiiiipppilppp', blocks='lppiipilpp',
    joints='lppiipilpp', tight='llliiplpl', lighten='llliffplpl', checksum='upl', press='-ll', others='-p', power='ii', warm='-df',
    strip='luplpip', round='-piipppip', settle='-piippfiiiipp')
KINDS = {'p': C.c_void_p, 'i': C.c_int, 'u': C.c_uint32, 'l': C.c_int64, 'f': C.c_float, 'd': C.c_double, 's': C.c_char_p, '-': None}

_library = None


def library():
    global _library
    if _library is None:
        name = 'libzerodram.' + {'darwin': 'dylib', 'win32': 'dll'}.get(sys.platform, 'so')
        path = Path(os.environ.get('ZERODRAM_LIBRARY') or Path(__file__).with_name(name))
        if not path.exists():
            raise Error(f'{path} is missing: run ./build.sh first')
        loaded = C.CDLL(str(path))
        for name, (result, *arguments) in FUNCTIONS.items():
            f = getattr(loaded, 'zd_' + name)
            f.restype, f.argtypes = KINDS[result], [KINDS[a] for a in arguments]
        _library = loaded
    return _library


def file_name(path):
    """As the library wants it: with slashes."""
    return (Path(path).as_posix() if sys.platform == 'win32' else str(path)).encode()


def last_error():
    return library().zd_error().decode()


def check(status):
    if status:
        message = last_error()
        raise (Cancelled if message == 'cancelled' else Error)(message)


def power(mode=None):
    """How much power the engine draws in this process: 'full' as at the beginning, 'cool' or 'auto', see zd_power in
    zerodram.h. The results stay the same. Returns whether it works with less power now."""
    return bool(library().zd_power(-1 if mode is None else ('full', 'auto', 'cool').index(mode)))


class Cancel:
    """Set from any thread to stop a running append. The session keeps its previous length."""

    def __init__(self):
        self.flag = C.c_int32(0)

    def set(self):
        self.flag.value = 1


class Model:
    """Read-only weights, shared by all sessions.

    threads: used by one call, by default a good number for the computer. The result never depends on it.
    memory: 0, or a limit in bytes for weights and working space. The other weights are read from the file in every
    pass. flags=DISK: conversations stay in an encrypted temporary file, those of models with experts only when the
    limit has no more room. gpu: number of an NVIDIA GPU, for large models. Those of the kinds deep and hybrid keep only
    the experts there that are used most, and the processor does the rest. gpu_memory: 0, or a limit in bytes for what
    is there. skip: experts with a smaller share in a result are left out, which gives up some quality for speed. The
    file names a share as well, and the larger one counts. prefer: an expert that is not in memory must be better by so
    much, for example 1. rough: one with a smaller share is read without the last bits of its weights, if they are packed.
    With these two, results depend on what is in memory."""

    def __init__(self, path, threads=None, flags=0, memory=0, gpu=None, gpu_memory=0, skip=0, prefer=0, rough=0):
        self.path = Path(path)
        self.dll = library()
        self._opened(self.dll.zd_open_gpu(file_name(path), threads or 0, flags, int(memory), -1 if gpu is None else gpu,
                                          int(gpu_memory)))
        if (skip and self.dll.zd_skip(self.h, skip) or prefer and self.dll.zd_prefer(self.h, prefer)
                or rough and self.dll.zd_rough(self.h, rough)):
            message = last_error()
            self.close()
            raise Error(message)

    def mode(self, kind):
        """CHAT or CODE: they take other experts, which are remembered apart with LEARN. After a change those that the new kind
        uses most come into memory when nothing else is read. The results are the same."""
        if self.dll.zd_mode(self.h, kind):
            raise Error(last_error())

    def _opened(self, handle):
        self.h = handle
        if not self.h:
            raise Error(last_error())
        a = np.zeros(13, 'i8')
        self.dll.zd_info(self.h, a.ctypes.data)
        (self.layers, self.dim, self.hidden, self.kv_heads, self.heads, self.vocab, self.positions, self.bytes, kind,
         cache, self.head, self.experts, self.top) = a.tolist()
        self.kind = ('exact', 'compact', 'large', 'deep', 'hybrid')[kind]
        self.cache_bytes = cache / 32  # of one token of a conversation
        self.states = 4  # so many of size dim are what a scout needs of a token
        self.tier = self.dll.zd_tier(self.h).decode()

    def session(self, capacity=2048, domain='row'):
        return Session(self, capacity, domain)

    def scout(self, path, flags=0, memory=0):
        """The model in a small file that guesses for this one, the token after the next one, see `run`. It has fewer tokens
        than this model, and `select` returns their numbers in this model."""
        s = Model.__new__(Model)
        s.path, s.dll = Path(path), self.dll
        s._opened(self.dll.zd_scout(file_name(path), self.h, flags, int(memory)))
        return s

    def select(self, hidden, k=1, exact=True, ahead=False):
        """The k best tokens and scores of each row, identical to scoring the whole vocabulary.

        exact=False: quick scores for sampling. ahead: the states are those of `Session.ahead`, and not of the model itself."""
        x = np.ascontiguousarray(np.atleast_2d(hidden), 'f')
        if x.shape[1] != self.dim or not len(x):
            raise Error('invalid state')
        tokens, scores = np.empty((len(x), k), 'u4'), np.empty((len(x), k), 'f')
        check(self.dll.zd_select(self.h, x.ctypes.data, len(x), k, 1 if exact else 2 * bool(ahead), tokens.ctypes.data, scores.ctypes.data))
        return tokens, scores

    def scores(self, hidden):
        """The scores of all tokens for a state, or for some of them."""
        x = np.ascontiguousarray(hidden, 'f')
        if x.shape[-1:] != (self.dim,) or not x.size:
            raise Error('invalid state')
        out = np.empty((*x.shape[:-1], self.vocab), 'f')
        check(self.dll.zd_scores(self.h, x.ctypes.data, x.size // self.dim, out.ctypes.data))
        return out

    def _fill(self, f, kind, size):
        """The array that f(address, room) writes. f returns the size it needs."""
        while True:  # the first guess of the size is nearly always enough
            a = np.empty(size, kind)
            n = f(a.ctypes.data, size)
            if n < 0:
                raise Error(last_error())
            if n <= size:
                return a[:n]
            size = n

    def encode(self, text, special=False):
        """Token numbers of a text. special: strings such as <|im_end|> count as the token of that name."""
        b = text.encode('utf8', 'surrogatepass') if isinstance(text, str) else bytes(text)
        return self._fill(lambda p, n: self.dll.zd_encode(self.h, b, len(b), special, p, n), 'i8', len(b) + 1)

    def decode_bytes(self, ids):
        a = np.ascontiguousarray(ids, 'i8')
        text = self._fill(lambda p, n: self.dll.zd_decode(self.h, a.ctypes.data, len(a), p, n), 'u1', 16 * len(a) + 1)
        return text.tobytes()

    def decode(self, ids):
        return self.decode_bytes(ids).decode('utf8', 'replace')

    def chat(self, messages):
        """Prompt for the next answer. messages: dicts with role and content, which is a text, or a list of texts and pictures."""
        parts = []  # role of a new message, text, picture after it
        for m in messages:
            parts.append([m['role'].encode(), None, None])
            for x in [m['content']] if isinstance(m['content'], str) else m['content']:
                if isinstance(x, str):
                    parts.append([None, x.encode(), None])
                else:
                    parts.append([None, None, np.ascontiguousarray(x.ids, 'i8')])
        k = len(parts)
        roles, texts = ((C.c_char_p * k)(*[p[i] for p in parts]) for i in range(2))
        pictures = (C.c_void_p * k)(*[None if p[2] is None else p[2].ctypes.data for p in parts])
        sizes = (C.c_int * k)(*[0 if p[2] is None else len(p[2]) for p in parts])
        room = 256 + sum(len(p[1] or '') + 2 for p in parts) + sum(sizes)
        return self._fill(lambda p, n: self.dll.zd_chat_parts(self.h, roles, texts, pictures, sizes, k, p, n), 'i8', room)

    def ease(self, size):
        """On a Mac: so many bytes of the memory limit are only for memory that nobody else needs."""
        check(self.dll.zd_ease(self.h, int(size)))

    def flare(self, path):
        """A small file beside a model of kind 'large' that guesses several tokens at once, see `Session.ahead`."""
        check(self.dll.zd_flare(self.h, file_name(path)))
        with open(path, 'rb') as f:
            self.places, self.states = np.frombuffer(f.read(44)[36:], '<i4').tolist()  # places: the last word and those that it guesses

    def follow(self, hidden, last, tokens, scores):
        """The best tokens of a place, from `select`, in the order that they have after the token `last`. For files of `flare` with pairs."""
        x, tokens, scores = np.ascontiguousarray(hidden, 'f').reshape(self.dim), np.array(tokens, 'u4').ravel(), np.array(scores, 'f').ravel()
        check(self.dll.zd_follow(self.h, x.ctypes.data, int(last), len(tokens), tokens.ctypes.data, scores.ctypes.data))
        return tokens, scores

    def sieve(self, path):
        """Finds likely words for sampling faster, `select` with exact=False, with the rough copy of the token table in this file."""
        check(self.dll.zd_sieve(self.h, file_name(path)))

    def study(self, path):
        """The same for a model without such a file: it makes its own one at this path while it is used, unless it is there already."""
        check(self.dll.zd_study(self.h, file_name(path)))

    def sift(self, path, states):
        """Makes such a file from states of words that the model has written [count, dim]. With a file of `flare` half of them should be those of
        `Session.ahead`."""
        x = np.ascontiguousarray(states, 'f')
        if x.ndim != 2 or x.shape[1] != self.dim:
            raise ValueError('wrong states')
        check(self.dll.zd_sift(self.h, file_name(path), x.ctypes.data, len(x)))

    def eye(self, path):
        """Lets a hybrid model see, with the file of its eye."""
        check(self.dll.zd_eye(self.h, file_name(path)))

    def see(self, rgb, most=0, cancel=None):
        """Shows a picture to the model: bytes [height, width, 3]. The result has token numbers that stand for it in a conversation, as
        many as its details need, 1024 or `most` at most. The model remembers the last pictures, and those that a session has."""
        a, size, ids = np.ascontiguousarray(rgb, 'u1'), (C.c_int * 3)(), np.empty(max(most, 1024), 'i8')
        if a.ndim != 3 or a.shape[2] != 3:
            raise Error('expected an array [height, width, 3]')
        flag = C.addressof(cancel.flag) if cancel else None
        check(self.dll.zd_see(self.h, a.ctypes.data, a.shape[0], a.shape[1], most, size, ids.ctypes.data, flag))
        return Picture(size[0], size[1], ids[:size[0] * size[1]].copy(), bool(size[2]))

    def picture(self, vectors, rows, columns):
        """The same for vectors [rows * columns, dim] that another eye has made."""
        x, ids = np.ascontiguousarray(vectors, 'f'), np.empty(rows * columns, 'i8')
        if x.shape != (rows * columns, self.dim):
            raise Error('expected one vector for every part')
        check(self.dll.zd_picture(self.h, rows, columns, x.ctypes.data, ids.ctypes.data))
        return Picture(rows, columns, ids)

    def seen(self, what):
        """The vectors [rows * columns, dim] of a picture. Or those of some tokens in the table, for a model of kind 'large'."""
        ids = getattr(what, 'ids', what)
        x = np.empty((len(ids), self.dim), 'f')
        for i, y in zip(ids[:1] if ids is not what else ids, x):
            check(self.dll.zd_seen(self.h, int(i), y.ctypes.data))
        return x

    def guess(self, tokens, most=1):
        """Likely next tokens from the table in the file, each with the chance that it is right. The model is not
        asked."""
        ids, token, chance = np.ascontiguousarray(tokens, 'i8'), np.empty(most, 'i8'), np.empty(most, 'f')
        n = self.dll.zd_guess(self.h, ids.ctypes.data, ids.size, most, token.ctypes.data, chance.ctypes.data)
        if n < 0:
            raise Error(last_error())
        return list(zip(token[:n].tolist(), chance[:n].tolist()))

    def note(self):
        """What the maker of the file wrote about it."""
        return json.loads(self.dll.zd_note(self.h) or b'{}')

    def stats(self):
        a = np.zeros(12, 'i8')
        self.dll.zd_stats(self.h, a.ctypes.data)
        names = ('file', 'scratch', 'scratch_sets', 'selections', 'exact_scores', 'weights_held', 'disk_workspace',
                 'least', 'experts', 'experts_read', 'gpu', 'experts_copied')
        return dict(zip(names, a.tolist()), moved=self.dll.zd_moved(self.h), neural=self.dll.zd_helped(self.h), gripped=self.dll.zd_gripped(self.h), quick=bool(self.dll.zd_quick(self.h)))

    def close(self):
        if self.h:
            self.dll.zd_close(self.h)
            self.h = None

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()


class Session:
    """Token history of one conversation.

    domain='row' (default) gives results that do not depend on how the tokens are split into calls. domain='prompt'
    reproduces the quantisation of the original ONNX graph."""

    def __init__(self, model, capacity=2048, domain='row', handle=None):
        self.h = None
        if domain not in ('row', 'prompt'):
            raise Error('domain must be row or prompt')
        if not model.h:
            raise Error('the model is closed')
        self.model, self.capacity, self.domain, self.dll = model, capacity, domain, model.dll
        self.lock = threading.RLock()
        self.h = handle or self.dll.zd_session_open(model.h, capacity)
        if not self.h:
            raise Error(last_error())

    def _live(self):
        if not self.h:
            raise Error('the session is closed')

    def __len__(self):
        with self.lock:
            self._live()
            return self.dll.zd_length(self.h)

    def append(self, ids, cancel=None, states=0):
        """Append tokens and return the hidden state of the last one. A failed or cancelled call changes nothing. states: return
        what a scout needs of so many of the last ones, too, see `run`."""
        a = np.asarray(ids)
        if a.ndim != 1 or a.dtype.kind not in 'iu' or not len(a):
            raise Error('expected a list of token numbers')
        a, x = np.ascontiguousarray(a, 'i8'), np.empty(self.model.dim, 'f')
        flag = C.addressof(cancel.flag) if cancel else None
        with self.lock:
            self._live()
            if not states:
                check(self.dll.zd_append(self.h, a.ctypes.data, len(a), self.domain == 'prompt', x.ctypes.data, flag))
                return x
            y = np.empty((states, self.model.states * self.model.dim), 'f')
            check(self.dll.zd_append_states(self.h, a.ctypes.data, len(a), self.domain == 'prompt', x.ctypes.data, y.ctypes.data, states,
                                            flag))
            return x, y

    def ahead(self, token, count=3):
        """What the file of `Model.flare` says about the tokens after this one, which is not appended: states for `Model.select`."""
        x = np.empty((count, self.model.dim), 'f')
        with self.lock:
            self._live()
            check(self.dll.zd_ahead(self.h, int(token), count, x.ctypes.data))
        return x

    def tree(self, ids, parents):
        """The states after tokens with alternatives, [tokens, dim], from one pass.

        Token i follows token parents[i] < i. The first one follows the history, with parent -1. A state is the same as
        if the tokens on the way to it had been appended one at a time. The session does not change, see `keep`."""
        return run([(self, ids, parents)])[0]

    def keep(self, way):
        """Append tokens of the last `tree` without another pass. way: their numbers, 0 first, each one the parent of
        the next."""
        a = np.ascontiguousarray(way, 'i4')
        with self.lock:
            self._live()
            check(self.dll.zd_keep(self.h, a.ctypes.data, len(a)))

    def size(self):
        """Bytes of its cache."""
        with self.lock:
            self._live()
            return self.dll.zd_size(self.h)

    def filed(self):
        """How many of them are in the temporary file, see DISK."""
        with self.lock:
            self._live()
            return self.dll.zd_filed(self.h)

    def rewind(self, n):
        """Forget all tokens after the first n."""
        with self.lock:
            self._live()
            check(self.dll.zd_truncate(self.h, n))

    def fork(self):
        """Independent session with the same history. On macOS memory is shared until one side writes."""
        with self.lock:
            self._live()
            h = self.dll.zd_fork(self.h)
            if not h:
                raise Error(last_error())
            return Session(self.model, self.capacity, self.domain, h)

    def kv(self):
        """All keys and values [layers, 2, heads, tokens, dimensions of a head] as floating point numbers."""
        m = self.model
        with self.lock:
            out = np.empty((m.layers, 2, m.kv_heads, len(self), m.head), 'f')
            for layer in range(m.layers):
                for values in (0, 1):
                    check(self.dll.zd_export_kv(self.h, layer, values, out[layer, values].ctypes.data))
        return out

    def close(self):
        if not self.h:
            return
        with self.lock:
            if self.h:
                self.dll.zd_session_close(self.h)
                self.h = None

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()

    def __del__(self):
        try:
            self.close()
        except Exception:
            pass


def run(jobs, states=None):
    """One pass over the weights for the tokens of several sessions, at most 256 in total. jobs: [(session, tokens)].

    Returns one [tokens, dim] array per job, equal to appending the tokens one at a time. A session may appear once. A
    job (session, tokens, parents) does not append, see Session.tree. states=True, for hybrid models: returns a pair per job,
    with the states [tokens, 4 dim] after the last layer. For the sessions of a scout, states has one such array per job: a token
    starts from the state after the one before it, and the result is a guess for the one after it. The pairs have the states after
    its own layer then, from which it can go on with a token that it has guessed."""
    n = sum(len(job[1]) for job in jobs)
    if not 0 < n <= 256 or any(not len(job[1]) for job in jobs) or len({id(job[0]) for job in jobs}) != len(jobs):
        raise Error('expected 1 to 256 tokens and distinct sessions')
    lanes, before, out, held, i = (Lane * n)(), np.arange(-1, n - 1, dtype='i4'), [], [], 0
    shapes = [(len(job[1]), job[0].model.states * job[0].model.dim) for job in jobs]
    states = [np.empty(x, 'f') for x in shapes] if states is True else states and [np.array(y, 'f') for y in states]
    if states and [y.shape for y in states] != shapes:
        raise Error('expected a state for every token')
    rows = states and (C.c_void_p * n)(*[y[j:].ctypes.data for y in states for j in range(len(y))])
    try:
        for session in sorted((job[0] for job in jobs), key=id):  # one global order: no deadlock
            session.lock.acquire()
            held.append(session)
        for session, ids, *parents in jobs:
            session._live()
            x = np.empty((len(ids), session.model.dim), 'f')
            out.append(x)
            if parents:
                p = np.asarray(parents[0])
                if p.shape != (len(ids),) or p[0] != -1 or (p[1:] < 0).any():
                    raise Error('expected the number of an earlier token for every token but the first')
                before[i:i + len(ids)] = p + i
            before[i] = -1 if parents else -2
            for j, token in enumerate(ids):
                lanes[i] = Lane(session.h, int(token), x[j:].ctypes.data)
                i += 1
        check(held[0].dll.zd_run_states(lanes, before.ctypes.data, rows, n) if rows else held[0].dll.zd_run_tree(lanes, before.ctypes.data, n))
        return list(zip(out, states)) if states else out
    finally:
        for session in held:
            session.lock.release()
