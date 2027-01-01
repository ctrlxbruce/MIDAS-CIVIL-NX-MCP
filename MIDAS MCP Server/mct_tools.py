"""Reads counts from a .mct file and calls your own PSC Section Optimizer."""
import json, os, re, subprocess, sys
HERE = os.path.dirname(os.path.abspath(__file__))
PSC = os.environ.get('MIDAS_PSC_DIR') or os.path.join(os.path.dirname(HERE), 'PSC Section Optimizer')

def blocks(text):
    o = {}; cur = None; pend = ''
    for l in text.replace('\r', '').split('\n'):
        s = l.strip()
        if s.startswith('*'): cur = s.split(';')[0].split(',')[0].strip().upper(); o.setdefault(cur, []); pend = ''; continue
        if cur is None or not s or s.startswith(';'): continue
        if s.endswith('\\'): pend += s[:-1]+' '; continue
        o[cur].append(pend+s); pend = ''
    return o

def expected(path):
    """What PROJECTSTATUS should show after this .mct is imported into an empty model."""
    b = blocks(open(path, encoding='cp1252', errors='replace').read()); n = lambda k: len(b.get(k, []))
    named = lambda k: sum(1 for l in b.get(k, []) if re.match(r'NAME\s*=', l, re.I)); first = lambda k: len({l.split(',')[0].strip() for l in b.get(k, [])})
    cb = {}
    for l in b.get('*LOADCOMB', []):
        if re.match(r'NAME\s*=', l, re.I): t = l.split(',')[1].strip().upper(); cb[t] = cb.get(t, 0)+1
    e = {'Node': first('*NODE'), 'Element': first('*ELEMENT'), 'Material': first('*MATERIAL'), 'StaticLoadCase': first('*STLDCASE'), 'ElasticLink': n('*ELASTICLINK'),
         'TendonProfile': named('*TDN-PROFILE'), 'ConstructionStage': named('*STAGE'), 'LoadCombination': cb.get('GEN', 0), 'LoadComb(Concrete)': cb.get('CONC', 0)}
    return {k: v for k, v in e.items() if v}

def girders(path):
    """[elements of girder 1, of girder 2, ...] taken from the cable profiles of the .mct file"""
    o = []
    for l in blocks(open(path, encoding='cp1252', errors='replace').read()).get('*TDN-PROFILE', []):
        if not re.match(r'NAME\s*=', l, re.I): continue
        e = set()
        for t in l.split(',')[3].split():
            m = re.fullmatch(r'(\d+)(?:to(\d+)(?:by(\d+))?)?', t)
            if not m: raise ValueError('Element list of a cable not understood: '+t)
            e |= set(range(int(m[1]), int(m[2] or m[1])+1, int(m[3] or 1)))
        if e not in o: o.append(e)
    if not o or any(a & b for i, a in enumerate(o) for b in o[:i]): raise ValueError('The girders could not be told apart from the cables in this file')
    return o

def run_psc(script, args, timeout=3600):
    """Runs one program of the PSC Section Optimizer and returns (exit code, text)."""
    p = os.path.join(PSC, 'program', script) if not os.path.isabs(script) else script
    if not os.path.isfile(p) or not os.path.isdir(os.path.join(PSC, 'program')): raise FileNotFoundError('PSC Section Optimizer not found in %s. Set MIDAS_PSC_DIR to its folder.' % PSC)
    r = subprocess.run([sys.executable, '-X', 'utf8', p]+args, cwd=os.path.join(PSC, 'program'), stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding='utf8', errors='replace', timeout=timeout)
    return r.returncode, (r.stdout+'\n'+r.stderr).strip()

def psc_args(span=None, width=None, girders=None, special_vehicle=None, option=None, inputs=None, depth=None, strands=None, optimised=False, shape=None):
    a = []
    for k, v in (('--span', span), ('--width', width), ('--n', girders), ('--option', option), ('--depth', depth), ('--strands', strands)):
        if v is not None: a += [k, '%g' % v]
    if optimised: a.append('--optimised')
    if shape and shape != 'wide': a += ['--shape', shape]
    if special_vehicle is not None: a += ['--sv', '1' if special_vehicle else '0']
    for k, v in (inputs or {}).items():
        if not re.fullmatch(r'[A-Za-z_]\w*', k): raise ValueError('bad input name '+k)
        a.append('--set=%s=%r' % (k, float(v)))
    return a

def tidy(l):
    """One way of writing for a line: no blanks around commas, numbers in one form, element lists written out"""
    o = []
    for x in l.split(','):
        x = ' '.join(x.split())
        try: x = '%.6g' % float(x) if x and x.lower() not in ('nan', 'inf') else x
        except ValueError: x = ' '.join(str(i) for i in numbers(x)) if re.fullmatch(r'\d+(to\d+(by\d+)?)?( \d+(to\d+(by\d+)?)?)*', x) and ('to' in x or ' ' in x) else x
        o.append(x)
    while o and not o[-1]: o.pop()
    return ', '.join(o)
def numbers(s):
    o = []
    for x in s.split():
        g = re.fullmatch(r'(\d+)(?:to(\d+)(?:by(\d+))?)?', x)
        if not g: raise ValueError(x)
        o += range(int(g[1]), int(g[2] or g[1])+1, int(g[3] or 1))
    return sorted(o)
def named_blocks(text):
    """Like blocks, but loads are kept apart by the load case of the last *USE-STLD"""
    o = {}; case = ''; cur = None; pend = ''
    for l in text.replace('\r', '').split('\n'):
        s = l.strip()
        if s.startswith('*'):
            h = s.split(';')[0]; k = h.split(',')[0].strip().upper(); pend = ''; case = h.split(',', 1)[1].strip() if k == '*USE-STLD' and ',' in h else case
            cur = k+(' of '+case if case and k in LOADS else ''); o.setdefault(cur, []); continue
        if cur is None or not s or s.startswith(';'): continue
        if s.endswith('\\'): pend += s[:-1]+' '; continue
        o[cur].append(tidy(pend+s.split(';')[0])); pend = ''
    return o
LOADS = {'*SELFWEIGHT', '*CONLOAD', '*BEAMLOAD', '*PRESSURE', '*ELTEMPER', '*NDTEMPER', '*THERGRAD', '*BSTEMPER', '*BTEMPER', '*SPDISP', '*SYSTEMPER', '*PRESTRESS', '*TDN-PRESTRESS'}
BYID = {'*NODE', '*ELEMENT', '*MATERIAL', '*SECTION', '*THICKNESS'}
def compare(a, b, show=8):
    from collections import Counter
    A, B = (named_blocks(open(p, encoding='cp1252', errors='replace').read()) for p in (a, b)); o = {}; same = 0
    for k in dict.fromkeys(list(A)+list(B)):
        if k in ('*VERSION', '*ENDDATA') or k.startswith('*USE-STLD'): continue
        p, q = Counter(A.get(k, [])), Counter(B.get(k, []))
        if p == q: same += 1; continue
        gone, new = list((p-q).elements()), list((q-p).elements()); r = {'lines': [len(A.get(k, [])), len(B.get(k, []))]}
        if k in BYID:
            G, N = {l.split(',')[0]: l for l in gone}, {l.split(',')[0]: l for l in new}; ch = [i for i in G if i in N]; r['changed'] = len(ch); r['changes'] = [{'first': G[i], 'second': N[i]} for i in ch[:show]]; gone = [l for i, l in G.items() if i not in N]; new = [l for i, l in N.items() if i not in G]
        r.update({'only_in_first': len(gone), 'only_in_second': len(new)}); r.update({'examples_first': gone[:show]} if gone else {}); r.update({'examples_second': new[:show]} if new else {}); o[k] = r
    v = [(A.get('*VERSION') or ['?'])[0], (B.get('*VERSION') or ['?'])[0]]
    return {'same': not o, 'commands_that_are_the_same': same, 'versions': v, 'different': o, 'note': ('The files are from different versions of MIDAS (%s and %s): some lines then have more or fewer fields although they mean the same, for example load combinations, tapered groups and design materials.' % tuple(v)) if v[0] != v[1] else 'Order, blanks, comments and the way of writing numbers were not counted. Section dimensions behind the first line are compared too.'}
def mistakes(text):
    """Names that a file uses and does not define, and values the import would refuse or cut"""
    B = blocks(text); f = lambda l: [x.strip() for x in l.split(',')]; e = []; name = lambda k: [f(l)[0] for l in B.get(k, [])]
    from collections import Counter
    case = name('*STLDCASE'); d = [k for k, n in Counter(case).items() if n > 1]
    if d: e.append('Load case defined twice: '+', '.join(d[:5]))
    use = [x.strip() for x in re.findall(r'^\s*\*USE-STLD\s*,\s*([^;\r\n]+)', text, re.M | re.I)]; d = sorted({x for x in use if x not in case})
    if d: e.append('Loads for a load case that is not defined: '+', '.join(d[:5]))
    d = [k for k, L in B.items() for l in L if any(x.lower() in ('nan', 'inf', '-nan', '-inf', '#n/a', '#ref!', '#value!') for x in f(l))]
    if d: e.append('A value is not a number (nan, #REF! ...) in: '+', '.join(dict.fromkeys(d)))
    G = {'AELEM': ('*GROUP', 'structure group'), 'DELEM': ('*GROUP', 'structure group'), 'ABNDR': ('*BNDR-GROUP', 'boundary group'), 'DBNDR': ('*BNDR-GROUP', 'boundary group'), 'ALOAD': ('*LOAD-GROUP', 'load group'), 'DLOAD': ('*LOAD-GROUP', 'load group')}; step = {'AELEM': 2, 'DELEM': 2, 'ABNDR': 2, 'DBNDR': 1, 'ALOAD': 2, 'DLOAD': 2}; st = ''
    for l in B.get('*STAGE', []):
        k, _, r = l.partition('='); k = k.strip().upper(); r = f(r)
        if k == 'NAME': st = r[0]
        if k in G:
            have = set(name(G[k][0])); b = [x for x in r[::step[k]] if x and x not in have]
            if b: e.append('Stage %s: %s "%s" is not defined' % (st, G[k][1], b[0]))
    N = set(name('*NODE'))
    for k in ('*CONSTRAINT',):
        for l in B.get(k, []):
            try: b = [x for x in numbers(f(l)[0]) if str(x) not in N]
            except ValueError: continue
            if b: e.append('%s: node %s is not in the file' % (k, b[0]))
            c = f(l)[1] if len(f(l)) > 1 else ''
            if re.fullmatch(r'[01]+', c) and len(c) not in (6, 7): e.append('*CONSTRAINT: "%s" must have 6 or 7 digits' % c)
    E = set(name('*ELEMENT'))
    for l in B.get('*GROUP', []):
        r = f(l)
        for i, have, w in ((1, N, 'node'), (2, E, 'element')):
            try: b = [x for x in numbers(r[i]) if str(x) not in have] if len(r) > i and r[i] else []
            except ValueError: continue
            if b: e.append('Group "%s": %s %s is not in the file' % (r[0], w, b[0]))
    return e
