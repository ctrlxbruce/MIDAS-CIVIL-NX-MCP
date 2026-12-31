"""Reads the text files the MIDAS solver leaves beside the model. Patterns, not a full grammar: unknown lines are never called good."""
import glob, os, re, time
from midas_client import MidasError
EXT = ('.out', '.log', '.msg', '.err', '.anl')
KIND = (('error', r'\berrors?\b(?!\s*(?:[:=]\s*0\b|norm|toler))|\bfatal\b|\babnormal(?:ly)?\b|not\s+positive\s+definite|analysis\s+(?:was\s+)?(?:stopped|terminated)(?!\s+(?:normally|successfully))'),
        ('instability', r'\[4005\]|singular|instab|unstable|zero\s+(?:pivot|stiffness)|mechanism|rigid\s+body\s+m(?:otion|ode)'),
        ('no_convergence', r'\[4024\]|not\s+conver|no\s+converg|diverg|fail(?:ed|s)?\s+to\s+converge|max(?:imum)?\s+(?:number\s+of\s+)?iterations?\s+(?:reached|exceeded)'),
        ('warning', r'\bwarnings?\b(?!\s*[:=]\s*0\b)|\bcaution\b'))
GOOD = r'(?:analysis|solution|job|problem)\b.{0,60}(?:successfully|normally)|(?:successfully|normally)\s+(?:completed|terminated|ended)|\bcompleted\b.{0,30}(?:successfully|normally)'
ZERO = r'(?:\b0|\bno)\s+(?:errors?|warnings?)|(?:errors?|warnings?)\s*[:=]\s*0\b'

def files(path):
    b, e = os.path.splitext(path)
    if e.lower() in EXT: return [path] if os.path.isfile(path) else []
    return [b+x for x in EXT if os.path.isfile(b+x)]+[f for x in ('_*.log', '_*.out') for f in sorted(glob.glob(glob.escape(b)+x), key=os.path.getmtime)[-6:]]          # newer versions write <model>_*.log
def read(path, since=None, show=25):
    F = files(path)
    if not F: raise MidasError('No solver file (%s) beside %s. Save the model as .mcb, run the analysis, and give the path of that .mcb.' % (', '.join(EXT), path))
    new = [f for f in F if since is None or os.path.getmtime(f) >= since-2]
    if not new: raise MidasError('All solver files are older than the last analysis (%s), so they belong to another run. Not used: %s' % (time.strftime('%d-%m-%Y %H:%M', time.localtime(since)), ', '.join(map(os.path.basename, F))))
    o = {'files': [], 'not_used_because_older': [os.path.basename(f) for f in F if f not in new]}; N = {k: 0 for k, _ in KIND}; L = {k: [] for k, _ in KIND}; good = []; tail = []; codes = set()
    for f in new:
        raw = open(f, 'rb').read(30_000_000); t = raw.decode('utf-16') if raw[:2] in (b'\xff\xfe', b'\xfe\xff') else raw.decode('utf8', 'replace') if b'\0' not in raw[:2000] else ''
        o['files'].append({'file': f, 'bytes': os.path.getsize(f), 'time': time.strftime('%d-%m-%Y %H:%M:%S', time.localtime(os.path.getmtime(f)))})
        if not t: o.setdefault('not_text', []).append(f); continue
        lines = t.splitlines(); tail += lines[-12:]
        for i, l in enumerate(lines, 1):
            s = l.strip()
            if not s: continue
            if re.search(GOOD, s, re.I): good.append(s[:200])
            q = re.sub(ZERO, '', s, flags=re.I)
            for k, p in KIND:
                if re.search(p, q, re.I):
                    N[k] += 1; codes.update(re.findall(r'\[(\d{4})\]', s))
                    if len(L[k]) < show: L[k].append('%s:%d %s' % (os.path.basename(f), i, s[:220]))
                    break
    if '4005' in codes: o['note_4005'] = 'Message 4005: a node has no stiffness in some direction. MIDAS holds it by itself and still says success, so results there can be wrong.'
    o['counts'] = N; o['lines'] = {k: v for k, v in L.items() if v}; o['said_finished'] = good[-3:]
    o['verdict'] = 'PROBLEMS: do not use the results before these lines are solved' if N['error'] or N['instability'] or N['no_convergence'] else 'no problem line found, and the file says it finished' if good else 'NOT CLEAR: no problem line found, but no line that says it finished either. Read the last lines and the Message Window'
    o['last_lines'] = [x.strip()[:200] for x in tail if x.strip()][-12:]; return o

def why(path, since):
    """What the solver wrote before it failed, in one line for an error message"""
    if not path: return 'The model has no known file name, so the solver files could not be read'
    try: o = read(path, since, 6)
    except MidasError: return 'The solver wrote no file, so MIDAS stopped before the solver started: read the Message Window of Civil NX'
    L = [x for v in ('error', 'instability', 'no_convergence') for x in o['lines'].get(v, [])]; return ('Solver: ' if L else 'No error line in the solver files; last lines: ')+' | '.join((L or o['last_lines'])[-6:])[:1200]
