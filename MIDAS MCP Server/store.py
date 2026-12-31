"""Jobs that survive a restart (SQLite), with owner, heartbeat, request key and list of output files."""
import hashlib, json, os, re, sqlite3, threading, time, uuid
from contextlib import closing
from midas_client import MidasError, MidasUnknownState
BEAT, DEAD = 5, 45            # seconds

class Store:
    def __init__(self, folder):
        self.file = os.path.join(folder, 'jobs.db'); self.live = {}; self.lock = threading.Lock(); self.ready = False
    def db(self):
        os.makedirs(os.path.dirname(self.file), exist_ok=True); c = sqlite3.connect(self.file, timeout=10, isolation_level=None)
        if not self.ready:
            c.execute('PRAGMA journal_mode=WAL')
            c.execute('CREATE TABLE IF NOT EXISTS jobs(id TEXT PRIMARY KEY, kind TEXT, key TEXT, state TEXT, start REAL, finish REAL, beat REAL, pid INT, request TEXT, result TEXT, message TEXT, files TEXT, note TEXT)'); self.ready = True
        return c
    def set(self, i, **v):
        with closing(self.db()) as c: c.execute('UPDATE jobs SET %s WHERE id=?' % ','.join(k+'=?' for k in v), [*v.values(), i])
    def row(self, i):
        with closing(self.db()) as c:
            c.row_factory = sqlite3.Row; r = c.execute('SELECT * FROM jobs WHERE id=?', (i,)).fetchone()
        return self.fresh(dict(r)) if r else None
    def fresh(self, r):
        """A job whose server is gone is 'interrupted': nobody knows whether MIDAS finished it."""
        if r['state'] == 'running' and r['id'] not in self.live and time.time()-r['beat'] > DEAD:
            r.update(state='interrupted', message='The server stopped while this job was running. MIDAS may have finished it.'); self.set(r['id'], state=r['state'], message=r['message'])
        return r
    def list(self, limit=20, kind=None):
        with closing(self.db()) as c:
            c.row_factory = sqlite3.Row; R = [dict(r) for r in c.execute('SELECT * FROM jobs %s ORDER BY start DESC LIMIT ?' % ('WHERE kind=?' if kind else ''), ([kind] if kind else [])+[limit])]
        return [self.fresh(r) for r in R]
    def open_question(self, kind):
        """The newest job of this kind, if its end is not known."""
        r = next(iter(self.list(1, kind)), None); return r if r and r['state'] in ('unknown', 'interrupted') else None

    def record(self, kind, result):
        """A piece of work that was done inside another one"""
        i = uuid.uuid4().hex[:8]; now = time.time()
        with closing(self.db()) as c: c.execute('INSERT INTO jobs(id,kind,key,state,start,finish,beat,pid,request,result) VALUES(?,?,?,?,?,?,?,?,?,?)', (i, kind, '', 'done', now, now, now, os.getpid(), 'null', json.dumps(result, default=str)))
        return i
    def start(self, kind, fn, request=None):
        key = hashlib.sha256(json.dumps([kind, request], sort_keys=True, default=str).encode()).hexdigest()[:16] if request is not None else ''
        with self.lock:
            if key:
                for r in self.list(50, kind):
                    if r['key'] == key and r['state'] == 'running': return r['id']      # the same request is running already
            i = uuid.uuid4().hex[:8]; now = time.time()
            with closing(self.db()) as c: c.execute('INSERT INTO jobs(id,kind,key,state,start,beat,pid,request) VALUES(?,?,?,?,?,?,?,?)', (i, kind, key, 'running', now, now, os.getpid(), json.dumps(request, default=str)[:4000]))
            self.live[i] = done = threading.Event()
        def run():
            v = {}
            try: o = fn(); v = {'state': 'done', 'result': json.dumps(o, ensure_ascii=False, default=str), 'files': json.dumps(outputs(o))}
            except MidasUnknownState as e: v = {'state': 'unknown', 'message': str(e)}
            except Exception as e: v = {'state': 'failed', 'message': str(e) if isinstance(e, (MidasError, FileNotFoundError, ValueError)) else '%s: %s' % (type(e).__name__, e)}
            finally:
                try: self.set(i, finish=time.time(), **v)
                finally: done.set(); self.live.pop(i, None)
        def beat():
            while not done.wait(BEAT):
                try: self.set(i, beat=time.time())
                except sqlite3.Error: pass
        threading.Thread(target=run, daemon=True).start(); threading.Thread(target=beat, daemon=True).start(); return i

    def show(self, i):
        r = self.row(i)
        if not r: return None
        o = {'job_id': i, 'kind': r['kind'], 'state': r['state'], 'seconds': round((r['finish'] or time.time())-r['start'])}
        if r['result']: o['result'] = json.loads(r['result'])
        for k in ('message', 'note'):
            if r[k]: o[k] = r[k]
        return o
    def wait(self, i, seconds):
        e = self.live.get(i)
        if e: e.wait(seconds)
        return self.show(i)

def outputs(o):
    """Every file named in an answer, with size and hash, so that a later change can be seen."""
    f = set()
    def go(v):
        if isinstance(v, dict): [go(x) for x in v.values()]
        elif isinstance(v, (list, tuple)): [go(x) for x in v]
        elif isinstance(v, str) and len(v) < 400 and re.match(r'^[A-Za-z]:[\\/]', v) and os.path.isfile(v): f.add(v)
    go(o); return [{'file': x, 'bytes': os.path.getsize(x), 'sha256': sha(x)} for x in sorted(f)[:200]]
def sha(p):
    h = hashlib.sha256()
    with open(p, 'rb') as f:
        for b in iter(lambda: f.read(1 << 20), b''): h.update(b)
    return h.hexdigest()
