"""Connection to MIDAS Civil NX through the official Open API. One request is sent once: nothing is repeated automatically."""
import contextlib, json, os, re, tempfile, threading, time
from urllib.parse import urlsplit
import requests

SERVERS = {'INDIA': 'https://moa-engineers-in.midasit.com:443/civil', 'GLOBAL': 'https://moa-engineers.midasit.com:443/civil',
           'KOREA': 'https://moa-engineers-kr.midasit.com:443/civil', 'EUROPE': 'https://moa-engineers-gb.midasit.com:443/civil',
           'USA': 'https://moa-engineers-us.midasit.com:443/civil', 'CHINA': 'https://moa-engineers.midasit.cn:443/civil'}

class MidasError(Exception):
    """A problem the user can act on."""
class MidasUnknownState(MidasError):
    """The request was sent but no clear answer came back. MIDAS may or may not have done it."""

def check_url(url):
    u = urlsplit(url); h = u.hostname or ''
    local = h in ('127.0.0.1', 'localhost')
    if not local and not (u.scheme == 'https' and h.endswith(('.midasit.com', '.midasit.cn'))):
        raise MidasError('MIDAS_BASE_URL must be an https address of midasit.com, as shown in Civil NX > Apps > API Settings.')
    return url.rstrip('/')

def registry_key():
    """Key that Civil NX itself stored for this Windows user (same place the MIDASIT Python library reads)."""
    try: import winreg
    except ImportError: return ''
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, 'Software\\MIDAS') as m:
            names = [winreg.EnumKey(m, i) for i in range(winreg.QueryInfoKey(m)[0])]
    except OSError: return ''
    for n in names:
        if not n.startswith('CVLwNX'): continue
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, 'Software\\MIDAS\\%s\\CONNECTION' % n) as k:
                v = str(winreg.QueryValueEx(k, 'Key')[0]).strip()
                if v: return v
        except OSError: pass
    return ''

class PcLock:
    """One program at a time: Claude Code and Codex may both have this server running. Windows frees the lock if a program stops."""
    def __init__(self): self.f = None; self.path = os.path.join(tempfile.gettempdir(), 'midas_mcp_server.lock')
    def take(self, wait=20):
        import msvcrt
        f = open(self.path, 'a+'); t = time.time()+wait
        while True:
            try: f.seek(0); msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1); self.f = f; return
            except OSError:
                if time.time() > t: f.close(); raise MidasError('Another program is using MIDAS through this server (for example Codex or a second Claude window). Nothing was sent.')
                time.sleep(.2)
    def free(self):
        import msvcrt
        if self.f: self.f.seek(0); msvcrt.locking(self.f.fileno(), msvcrt.LK_UNLCK, 1); self.f.close(); self.f = None

def find(d, name):
    """Value of a key without regard to capitals (MVLDid comes back as MVLDID)."""
    if isinstance(d, dict):
        for k, v in d.items():
            if k.upper() == name.upper(): return v
    return None

BAD = r'\b(error|errors|fail(ed|ure)?|invalid|denied|not found|cannot|can not|unable|wrong (key|field|value|type)|not allowed|not exist|path is wrong|unknown error|not supported)\b'
GONE = (408, 502, 503, 504)                       # the relay gave up waiting; MIDAS itself may still be working
def refusal(d, method, path):
    """Why this answer is not a success, or ''. MIDAS sends errors with status 200 and 201 too, in several forms."""
    if not isinstance(d, dict): return ''
    e = next((v for k, v in d.items() if k.lower() in ('error', 'errors') and v), None)
    if e: return 'an error'
    if d.get('success') is False or d.get('SUCCESS') is False and not path.upper().startswith(('/DESIGN', '/RATING')): return 'no success'
    if method == 'GET' or path.lower().startswith('/post/'): return ''
    m = next((v for k, v in d.items() if k.lower() == 'message'), None)
    if m is None or not isinstance(m, str): return ''
    if re.search(BAD, m, re.I): return 'an error'
    if not m.strip() and method in ('POST', 'PUT') and path.lower().startswith('/db/'): return 'an empty answer, which means that nothing was stored,'
    return ''
def parts(records, n=1000, size=300_000):
    """Records in pieces of at most n and about 300 kB, in rising order of the numbers"""
    o = {}; b = 0
    for k in sorted(records, key=lambda k: (0, int(k)) if str(k).isdigit() else (1, 0)):
        l = len(json.dumps(records[k], default=str))
        if o and (len(o) >= n or b+l > size): yield o; o = {}; b = 0
        o[k] = records[k]; b += l
    if o: yield o
def shape(d):
    """The table inside a result answer. Its name may be the asked one, "empty" or "Result Table": it is known by HEAD and DATA."""
    if not isinstance(d, dict): return None
    if 'HEAD' in d and 'DATA' in d: return d
    T = [v for v in d.values() if isinstance(v, dict) and 'HEAD' in v]; return next((v for v in T if v.get('DATA')), T[0] if T else None)

class Midas:
    def __init__(self, url=None, key=None):
        self._url = url or os.environ.get('MIDAS_BASE_URL', ''); self._key = key or os.environ.get('MIDAS_MAPI_KEY', '')
        self.busy = ''; self.owner = None; self.lock = threading.Lock(); self.pc = PcLock(); self.journal = ''; self.file = None; self.stage = ''; self.remarks = []

    def claim(self, text):
        """Keeps MIDAS for one long job. The job itself calls own() first and release() at the end."""
        with self.lock:
            if self.busy: raise MidasError('MIDAS is busy: '+self.busy)
            self.pc.take(5); self.busy = text; self.owner = None
    def own(self): self.owner = threading.get_ident()
    def release(self):
        with self.lock: self.pc.free(); self.busy = ''; self.owner = None
    def note(self, text):
        if self.journal:
            try:
                os.makedirs(os.path.dirname(self.journal), exist_ok=True)
                with open(self.journal, 'a', encoding='utf8') as f: f.write(time.strftime('%Y-%m-%d %H:%M:%S ')+text+'\n')
            except OSError: pass

    def key(self):
        k = self._key or (registry_key() if os.environ.get('MIDAS_KEY_FROM_REGISTRY') == '1' else '')
        if not k: raise MidasError('No MAPI-Key. In Civil NX open Apps > API Settings, copy the key and store it with SET KEY.bat. Never paste it in chat.')
        return k

    def url(self):
        if not self._url: self._url = SERVERS['INDIA']
        return check_url(SERVERS.get(self._url.upper(), self._url))
    def hide(self, t):
        """Text without the key"""
        k = self._key or (registry_key() if os.environ.get('MIDAS_KEY_FROM_REGISTRY') == '1' else ''); return t.replace(k, '***') if k else t

    def call(self, method, path, body=None, timeout=120):
        """Returns the decoded reply or raises."""
        mine = self.owner == threading.get_ident()
        if self.busy and not mine: raise MidasError('MIDAS is busy: %s. Wait for it to finish (midas_job_status).' % self.busy)
        url = self.url()+path; key = self.key(); change = method != 'GET' and not path.lower().startswith('/post/')
        if change and os.environ.get('MIDAS_READ_ONLY') == '1' and not path.lower().startswith('/view/'): raise MidasError('This server is set to read only (MIDAS_READ_ONLY=1). Nothing was sent.')
        with contextlib.nullcontext() if mine and self.busy else self.lock:                         # a long job keeps MIDAS by "busy", so the lock stays free and the job can be ended
            if self.busy and not mine: raise MidasError('MIDAS is busy: '+self.busy)
            if not self.busy: self.pc.take()
            if change: self.note('SENT %s %s %s' % (method, path, str(body)[:200]))
            try: r = requests.request(method, url, json=body, headers={'MAPI-Key': key}, timeout=(15, timeout), allow_redirects=False)
            except requests.exceptions.SSLError: raise MidasError('The security certificate of the MIDAS server could not be checked, so nothing was sent.')
            except requests.exceptions.ConnectTimeout: raise MidasError('The MIDAS server did not answer. Check the internet connection. Nothing was sent.')
            except requests.exceptions.RequestException as e:
                if change: raise MidasUnknownState('No answer to %s %s (%s). MIDAS may still have done it. Look at the model before trying again.' % (method, path, type(e).__name__))
                raise MidasError('Could not read from MIDAS (%s). Check the internet connection and that Civil NX is open.' % type(e).__name__)
            finally:
                if not self.busy: self.pc.free()
        if change: self.note('ANSWER %d %s' % (r.status_code, self.hide(r.text[:200].replace('\n', ' '))))
        try: d = r.json()
        except ValueError: d = None
        said = self.hide(self.said(d))
        if r.status_code in (401, 403): raise MidasError('MIDAS refused the MAPI-Key%s. Copy the key again from Civil NX > Apps > API Settings.' % said)
        if r.status_code == 404: raise MidasError('Not found (404) for %s%s. Civil NX must be open and show "Connected" in Apps > API Settings, or this path does not exist in this version%s.' % (path, said, self.alive()))
        if r.status_code in GONE and change: raise MidasUnknownState('The MIDAS server answered %d to %s%s. MIDAS may still be working on it. Look at the model before trying again.' % (r.status_code, path, said))
        if not 200 <= r.status_code < 300: raise MidasError('MIDAS answered HTTP %d to %s %s%s' % (r.status_code, method, path, said))
        if d is None: raise (MidasUnknownState if change else MidasError)('MIDAS sent an unreadable answer to %s %s.' % (method, path))
        bad = refusal(d, method, path)
        if bad: raise MidasError('MIDAS reported %s for %s%s%s' % (bad, path, said, '. "Wrong Field" often means a wrong value or a missing record, not a wrong key.' if re.search('wrong (field|key)', said, re.I) else ''))
        if isinstance(d, dict): self.remarks += ['%s: %s' % (path, str(v)[:200]) for k, v in d.items() if v and (k.lower() in ('warning', 'warnings', 'notice') or k.lower() == 'message' and '[warning]' in str(v).lower())]; del self.remarks[:-50]
        self.track(method, path, body); return d
    def track(self, method, path, body):
        """Remembers under which file name the open document was saved or opened by this server"""
        p = path.upper(); a = body.get('Argument') if isinstance(body, dict) else None
        if p in ('/DOC/SAVEAS', '/DOC/OPEN') and isinstance(a, str): self.file = a
        elif p in ('/DOC/NEW', '/DOC/CLOSE'): self.file = None
    def verify(self):
        """What the relay says about the key and the program. "connected" does not mean that Civil NX answers: an open window can block it."""
        u = re.sub(r'/[^/]+$', '', self.url()) if urlsplit(self.url()).path else self.url()
        try: r = requests.get(u+'/mapikey/verify', headers={'MAPI-Key': self.key()}, timeout=(8, 10), allow_redirects=False); d = r.json()
        except (requests.exceptions.RequestException, ValueError): return {}
        return {k: d[k] for k in ('program', 'keyVerified', 'status') if k in d} if isinstance(d, dict) else {}
    def alive(self):
        v = self.verify(); return '. The relay says: %s%s' % (v.get('status'), '' if v.get('keyVerified', True) else ', and the key is not accepted') if v.get('status') else ''

    def peek(self, method, path, body=None):
        """A small question that may go out while a long job keeps MIDAS. Only for reading."""
        try: r = requests.request(method, self.url()+path, json=body, headers={'MAPI-Key': self.key()}, timeout=(10, 20), allow_redirects=False); d = r.json()
        except (requests.exceptions.RequestException, ValueError) as e: raise MidasError('no readable answer (%s)' % type(e).__name__)
        if r.status_code != 200 or not isinstance(d, dict) or refusal(d, 'GET', path): raise MidasError('HTTP %d%s' % (r.status_code, self.said(d)))
        return d

    @staticmethod
    def said(d):
        if not isinstance(d, dict): return ''
        q = {str(k).lower(): v for k, v in d.items()}; e = q.get('error') or q.get('errors') or q.get('message', ''); e = next((v for k, v in e.items() if k.lower() == 'message'), e) if isinstance(e, dict) else e
        return ': '+str(e)[:600] if e else ''

    # ---- analysis
    def has_results(self):
        """True, False, or None when MIDAS did not answer: asks for the displacement of one node"""
        try:
            n = next(iter(self.table('NODE')), None) if not hasattr(self, '_node') else self._node
            t = shape(self.peek('POST', '/post/TABLE', {'Argument': {'TABLE_NAME': 'SS_Table', 'TABLE_TYPE': 'DISPLACEMENTG', 'UNIT': {'FORCE': 'kN', 'DIST': 'm'}, 'STYLES': {'FORMAT': 'Fixed', 'PLACE': 6}, **({'NODE_ELEMS': {'KEYS': [int(n)]}} if n else {})}}))
            return bool(t and t.get('DATA'))
        except MidasError as e: return None if 'readable' in str(e) or re.search(r'HTTP (408|5\d\d)', str(e)) else False
    def solver_files(self, since):
        """(newest change, stage text) of the solver files of this run; None if there are none"""
        import glob
        if not self.file: return None
        b = glob.escape(os.path.splitext(self.file)[0]); F = [f for p in ('_*.log', '.out', '.log', '.msg') for f in glob.glob(b+p)]; F = [(os.path.getmtime(f), f) for f in F if os.path.getmtime(f) >= since-2]
        if not F: return None
        try:
            with open(max(F)[1], 'rb') as g: g.seek(0, 2); g.seek(max(0, g.tell()-20000)); q = re.findall(r'LABEL\s*=\s*\[?([^\]\r\n]{1,60})', g.read().decode('utf8', 'replace'))
        except OSError: q = []
        return max(F)[0], q[-1].strip() if q else ''
    def analyse(self, body=None, timeout=4*3600, patient=240, quiet=20, step=5):
        """Runs the analysis once. The relay can lose the answer of a long run, so the solver files are followed and a result is asked for."""
        try: self._node = next(iter(self.table('NODE')), None)
        except MidasError: self._node = None
        box = {}; t0 = time.time()
        def go():
            self.own()
            try: box['d'] = self.call('POST', '/doc/ANAL', body or {}, timeout)
            except BaseException as e: box['e'] = e
        me = self.owner; free = not self.busy
        if free: go(); self.owner = me
        else:
            h = threading.Thread(target=go, daemon=True); h.start(); empty = 0; seen = None
            while h.is_alive() and time.time()-t0 < timeout:
                h.join(step)
                if not h.is_alive() or time.time()-t0 < patient: continue
                f = self.solver_files(t0); self.stage = f[1] if f else ''
                if f and time.time()-f[0] >= quiet:
                    r = self.has_results()
                    if r and seen != f[0]: seen = f[0]; h.join(quiet); continue                       # asked twice, with no change of the files between: a solver can be silent for a while
                    if r: self.owner = me; self.note('ANALYSIS answer did not come; the solver files are quiet and results are there'); return {'midas_reply': 'The answer was lost on the way (long run). The solver files are quiet and results can be read.', 'results_found': True}
                    empty = empty+1 if r is False else empty
                    if empty >= 3: self.owner = me; raise MidasError('The solver stopped writing, but MIDAS has no results. Read midas_solver_log and the Message Window.')
                    time.sleep(step)
            self.owner = me
            if h.is_alive(): raise MidasUnknownState('No answer to the analysis after %d minutes.' % (timeout//60))
        e = box.get('e')
        if isinstance(e, MidasUnknownState):
            t = time.time()+min(patient, 3*step); f = None
            while self.file and time.time() < t and not f: f = self.solver_files(t0); f or time.sleep(min(step, 1))
            while f and time.time()-t0 < timeout:
                if time.time()-f[0] >= quiet:
                    r = self.has_results()
                    if r: return {'midas_reply': 'The answer was lost on the way. The solver files are quiet and results can be read.', 'results_found': True}
                    if r is False: raise MidasError('The solver stopped writing, but MIDAS has no results. Read midas_solver_log and the Message Window.')
                time.sleep(step); f = self.solver_files(t0)
            raise e
        if isinstance(e, MidasError):
            import solverlog
            raise MidasError('%s %s.' % (e, solverlog.why(self.file, t0)))
        if e: raise e
        r = self.has_results(); o = {'midas_reply': box['d'], 'results_found': r}
        if not r: o['WARNING'] = 'MIDAS said the analysis is complete, but no displacement could be read. Do not use results before midas_solver_log and the Message Window were read.'
        return o

    # ---- model data
    def table(self, name):
        """{id: record} of one /db table; {} when the table is empty."""
        d = self.call('GET', '/db/'+name); t = find(d, name)
        if t is None:
            if isinstance(d, dict) and (not d or not d.get('message', 'x')): return {}
            raise MidasError('Unexpected answer for table %s%s' % (name, self.said(d)))
        return {str(k): v for k, v in t.items()} if isinstance(t, dict) else {}

    def status(self):
        d = find(self.call('GET', '/ope/PROJECTSTATUS'), 'PROJECTSTATUS')
        if not isinstance(d, dict): raise MidasError('Unexpected answer for PROJECTSTATUS')
        o = {}
        for r in list(d.get('DATA') or [])+list(d.get('DATA_LOAD') or []):
            try: o[re.sub(r'\s', '', str(r[0]))] = int(float(r[1]))
            except (ValueError, IndexError, TypeError): pass
        if 'Node' not in o or 'Element' not in o: raise MidasError('PROJECTSTATUS came back without node and element counts')
        return o
