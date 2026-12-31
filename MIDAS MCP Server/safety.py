"""Snapshot, compare, checkpoint, restore, and writing by plan: preview first, refuse old plans, read back, undo on error."""
import copy, hashlib, json, os, re, time
import benchmark, facts, schema
from core import CASE, WORK, API, midas, stamp
from midas_client import MidasError, MidasUnknownState, parts
CORE = ('UNIT', 'STYP', 'GRUP', 'BNGR', 'LDGR', 'TDGR', 'NODE', 'ELEM', 'MATL', 'SECT', 'THIK', 'TDMT', 'TDME', 'TMAT', 'EDMP', 'MLFC', 'SKEW', 'CONS', 'NSPR', 'ELNK', 'RIGD', 'FRLS', 'PRLS', 'OFFS', 'STLD', 'BODF', 'CNLD', 'BMLD', 'PRES', 'SDSP',
        'ETMP', 'STMP', 'NTMP', 'GTMP', 'BTMP', 'TDNT', 'TDNA', 'TDPL', 'NMAS', 'LTOM', 'SMPT', 'SMLC', 'MVCD', 'LLANID', 'SLAN', 'MVHL', 'MVHC', 'MVLDID', 'MVCTID', 'SPFC', 'SPLC', 'EIGV', 'BUCK', 'PDEL', 'NLCT', 'THIS', 'THFC', 'THGA', 'THMS', 'STAG', 'STCT', 'CSCS', 'TMLD', 'CRPC', 'CMCS',
        'LCOM-GEN', 'LCOM-CONC', 'LCOM-STEEL', 'DCON', 'DSTL', 'TSGR', 'ESSF', 'WSSF', 'ETFC', 'CCFC', 'HSFC', 'HSPT', 'HECB', 'HAHS', 'HSTG', 'HHCT', 'HPCE', 'HHND', 'CUTL', 'CLWP')
CORE = tuple(t for t in CORE if 'DB/'+t in API and 'GET' in API['DB/'+t]['methods'])
FIRST = ('UNIT', 'STYP', 'BNGR', 'LDGR', 'TDGR', 'MATL', 'SECT', 'THIK', 'NODE', 'ELEM', 'GRUP')        # a record goes in after the records it names: a group after its nodes and elements
ORDER = {t: i for i, t in enumerate(list(FIRST)+[t for t in CORE if t not in FIRST])}
NODEKEY = {'NODE', 'SKEW', 'CONS', 'NSPR', 'CNLD', 'SDSP', 'NTMP', 'NMAS', 'RIGD', 'HSPT', 'THMS', 'CMCS'}          # tables whose number is a node number
ELEMKEY = {'ELEM', 'FRLS', 'PRLS', 'OFFS', 'BMLD', 'PRES', 'ETMP', 'GTMP', 'BTMP', 'ESSF', 'HECB', 'HAHS', 'PTNS', 'PSSF', 'WSSF', 'TMLD', 'CRPC', 'EDMP'}

def clean(v):
    """One form for every value, so that 5 and 5.0 or a missing blank text do not look like a change."""
    if isinstance(v, bool) or v is None: return v
    if isinstance(v, (int, float)): return float('%.9g' % v)+0.0
    if isinstance(v, dict): return {k: clean(x) for k, x in v.items() if k != 'NO'}
    if isinstance(v, list): return [clean(x) for x in v]
    return v
def digest(o): return hashlib.sha256(json.dumps(clean(o), sort_keys=True, ensure_ascii=False).encode()).hexdigest()
def read(tables, m=midas): return {t: m.table(CASE.get(t, t)) for t in tables}

def snapshot(tables=None, m=midas):
    """All model tables with one hash each and one for the model."""
    T, bad = {}, {}
    for t in tables or CORE:
        try: T[t] = m.table(CASE.get(t, t))
        except MidasUnknownState: raise
        except MidasError as e: bad[t] = str(e)[:200]
    if len(bad) > len(T): raise MidasError('Most tables could not be read, so there is no snapshot. First error: '+next(iter(bad.values())))
    H = {t: digest(r) for t, r in T.items()}
    return {'made': time.strftime('%Y-%m-%d %H:%M:%S'), 'unit': next(iter(T.get('UNIT', {}).values()), {}), 'counts': {t: len(r) for t, r in T.items() if r}, 'hash': digest(H), 'hashes': H, 'not_read': bad, 'tables': T}
def save(s, name='snapshot'):
    d = os.path.join(WORK, 'snapshots'); os.makedirs(d, exist_ok=True); f = os.path.join(d, '%s_%s.json' % (name, stamp())); json.dump(s, open(f, 'w', encoding='utf8'), ensure_ascii=False); return f
def load(path):
    s = json.load(open(path, encoding='utf8'))
    if not isinstance(s, dict) or 'tables' not in s or digest({t: digest(r) for t, r in s['tables'].items()}) != s.get('hash'): raise MidasError('This is not a snapshot of this server, or the file was changed: '+path)
    return s

def diff(a, b, show=20):
    """What changed from snapshot a to snapshot b, table by table"""
    o = {}; notes = []
    for t in dict.fromkeys(list(a['tables'])+list(b['tables'])):
        if t in a['not_read'] or t in b['not_read'] or t not in a['tables'] or t not in b['tables']: notes.append(t+' was not read in both snapshots'); continue
        if a['hashes'][t] == b['hashes'][t]: continue
        A, B = a['tables'][t], b['tables'][t]; add = [k for k in B if k not in A]; gone = [k for k in A if k not in B]; ch = [k for k in A if k in B and clean(A[k]) != clean(B[k])]
        if not add and not gone and not ch: continue
        o[t] = {'before': len(A), 'after': len(B), 'added': short(add, show), 'removed': short(gone, show), 'changed': len(ch), 'changes': [{'id': k, 'what': fields(clean(A[k]), clean(B[k]))[:8]} for k in ch[:show]]}
        if t in ('NODE', 'ELEM') and len(A) == len(B): notes.append('%s: the count is the same (%d), but the content is not.' % (t, len(A)))
    if clean(a['unit']) != clean(b['unit']): notes.append('THE UNIT SYSTEM CHANGED: %s -> %s. The same numbers now mean other values.' % (a['unit'], b['unit']))
    return {'same': not o, 'tables': o, 'notes': notes, 'not_covered': 'Only tables that the API gives. Design settings, results and view settings are not compared.'}
def fields(a, b, at=''):
    if isinstance(a, dict) and isinstance(b, dict): return [x for k in dict.fromkeys(list(a)+list(b)) for x in (fields(a[k], b[k], (at+' '+k).strip()) if k in a and k in b else ['%s: %s' % ((at+' '+k).strip(), 'new '+str(b[k])[:60] if k in b else 'removed '+str(a[k])[:60])])]
    if isinstance(a, list) and isinstance(b, list) and len(a) == len(b): return [x for i, (p, q) in enumerate(zip(a, b)) for x in fields(p, q, '%s[%d]' % (at, i))]
    return [] if a == b else ['%s: %s -> %s' % (at, str(a)[:60], str(b)[:60])]
def ranges(k):
    """[1,2,3,7] -> "1to3 7" """
    k = sorted(int(x) for x in k); o = []
    for x in k:
        if o and o[-1][1] == x-1: o[-1][1] = x
        else: o.append([x, x])
    return ' '.join('%d' % a if a == b else '%dto%d' % (a, b) for a, b in o)
def short(k, n): s = ranges(k) if k and all(str(x).isdigit() for x in k) else ', '.join(map(str, k)); return {'number': len(k), 'ids': s[:40*n]} if k else 0

# ------------------------------------------------------------------ checkpoint and restore
def export(path, how='EXPORTMXT', m=midas):
    m.call('POST', '/doc/'+how, {'Argument': path}, 900)
    for _ in range(40):
        if os.path.isfile(path) and os.path.getsize(path): return path
        time.sleep(.25)
    raise MidasError('MIDAS gave no error, but the file is not there: %s. Civil NX must run on this PC.' % path)
def checkpoint(name='', tables=None, m=midas):
    """MCT file (for restoring), JSON file of MIDAS (second copy) and a snapshot (for checking)."""
    d = os.path.join(WORK, 'checkpoints', stamp()+(('_'+re.sub(r'\W+', '_', name)[:30]) if name else '')); os.makedirs(d); s = snapshot(tables, m); notes = []
    f = whole(export(os.path.join(d, 'model.mct'), m=m))
    try: export(os.path.join(d, 'model.json'), 'EXPORT', m)
    except MidasUnknownState: raise
    except MidasError as e: notes.append('No JSON copy: %s' % e)
    json.dump(s, open(os.path.join(d, 'snapshot.json'), 'w', encoding='utf8'), ensure_ascii=False)
    json.dump({'made': s['made'], 'name': name, 'counts': s['counts'], 'hash': s['hash'], 'mct_sha256': sha(f), 'notes': notes}, open(os.path.join(d, 'info.json'), 'w', encoding='utf8'), indent=1); return {'checkpoint': os.path.basename(d), 'folder': d, 'hash': s['hash'], 'counts': s['counts'], 'notes': notes}
def whole(f):
    """An .mct file that was written to its end"""
    with open(f, 'rb') as g: g.seek(0, 2); n = g.tell(); g.seek(max(0, n-4000)); t = g.read()
    if b'*ENDDATA' not in t.replace(b'\0', b'').upper(): raise MidasError('The exported file has no *ENDDATA at its end, so it is not complete and no safe copy: '+f)
    return f
def sha(p): import store; return store.sha(p)
def checkpoints():
    d = os.path.join(WORK, 'checkpoints'); o = []
    for n in sorted(os.listdir(d), reverse=True) if os.path.isdir(d) else []:
        try: o.append(dict(json.load(open(os.path.join(d, n, 'info.json'), encoding='utf8')), checkpoint=n))
        except (OSError, ValueError): pass
    return o
def find_checkpoint(name):
    if not re.fullmatch(r'[\w-]+', name) or not os.path.isfile(os.path.join(WORK, 'checkpoints', name, 'info.json')): raise MidasError('No such checkpoint. Names: '+', '.join(c['checkpoint'] for c in checkpoints()[:10]))
    d = os.path.join(WORK, 'checkpoints', name); i = json.load(open(os.path.join(d, 'info.json'), encoding='utf8'))
    if sha(os.path.join(d, 'model.mct')) != i['mct_sha256']: raise MidasError('The file model.mct of this checkpoint was changed after it was made. Not used.')
    return d, load(os.path.join(d, 'snapshot.json'))
def restore(name, m=midas):
    """New model + import of the checkpoint. The model that was open is saved as a checkpoint before."""
    d, old = find_checkpoint(name); st = m.status(); now = checkpoint('before_restore', m=m) if st['Node'] or st['Element'] else None
    m.call('POST', '/doc/NEW', {'Argument': {}}, 600)
    if m.status()['Node']: raise MidasError('MIDAS did not open an empty model. Nothing was imported.')
    m.call('POST', '/doc/IMPORTMXT', {'Argument': os.path.join(d, 'model.mct')}, 1800)
    new = snapshot(list(old['tables']), m); x = diff(old, new, 5)
    return {'restored': name, 'same_as_checkpoint': x['same'], 'differences': x['tables'], 'notes': x['notes'], 'model_before_this_restore': now and now['checkpoint'], 'next': 'The restored model has no file name yet. Save it with midas_project save_as under a new name. Results are gone: run the analysis again.'}

# ------------------------------------------------------------------ plan and apply
NORESULT = {'LCOM-GEN', 'LCOM-CONC', 'LCOM-STEEL', 'DCON', 'DSTL', 'TDGR', 'CUTL', 'CLWP', 'HHND', 'CMCS'}                  # changing these does not make analysis results old
def fingerprint(m=midas):
    s = snapshot([t for t in CORE if t not in NORESULT], m); return {'model_hash': s['hash'], 'table_hashes': s['hashes'], 'tables_not_read': list(s['not_read'])}
def results_state(m=midas):
    """Do the results in MIDAS belong to the model that is open now?"""
    from core import store
    r = next((x for x in store.list(20, 'analysis') if x['state'] != 'failed'), None)
    if not r: return {'state': 'not known', 'why': 'The analysis was not started by this server on this PC.'}
    if r['state'] != 'done': return {'state': 'not known', 'why': 'The last analysis job is "%s".' % r['state'], 'job_id': r['id']}
    q = json.loads(r['result']); old = q.get('table_hashes')
    if not old: return {'state': 'not known', 'why': 'The analysis was started without a model fingerprint.', 'job_id': r['id']}
    new = fingerprint(m)['table_hashes']; ch = [t for t in old if new.get(t) != old[t]]
    return {'state': 'OLD: the model was changed after the analysis' if ch else 'belongs to this model', 'changed_tables': ch, 'job_id': r['id']}

def nextid(t, m=midas, have=None): return max((int(k) for k in (have if have is not None else m.table(CASE.get(t, t)))), default=0)+1
class Plan:
    """Collects records for several tables. Nothing is sent. Tables with ITEMS (loads, supports) are joined with what is there."""
    def __init__(self, title, m=midas): self.title = title; self.m = m; self.old = {'UNIT': m.table('UNIT')}; self.new = {}; self.notes = []; self.info = {}; self.warn = []; self.err = []; self.raw = set()
    def have(self, t):
        if t not in self.old: self.old[t] = self.m.table(CASE.get(t, t))
        return self.old[t]
    def now(self, t): return dict(self.have(t), **self.new.get(t, {}))
    def next(self, t): return nextid(t, have=self.now(t))
    def add(self, t, r, i=None):
        """New record; returns its number"""
        i = i or self.next(t)
        if str(i) in self.now(t): raise MidasError('%s %s is used already. Nothing was written. Next free number: %d' % (t, i, self.next(t)))
        self.new.setdefault(t, {})[str(i)] = r; return i
    def change(self, t, i, r): self.have(t); self.new.setdefault(t, {})[str(i)] = r
    def item(self, t, i, r):
        """One more line in the ITEMS list of a record"""
        if facts.nothing(t, r): return
        L = copy.deepcopy((self.now(t).get(str(i)) or {}).get('ITEMS') or []); n = max([x.get('ID', 0) for x in L], default=0)+1; L.append(dict({'ID': n}, **r)); self.new.setdefault(t, {})[str(i)] = {'ITEMS': L}
    def named(self, t, key, name, r, same=True):
        """Uses the record with this name, or makes it. Returns the number."""
        for i, q in self.now(t).items():
            if str(q.get(key)).strip() == name: return int(i)
        return self.add(t, dict({key: name}, **r))
    def case(self, name, typ, desc='', once=False):
        """The load case with this name, made if missing. once: a load that a tool works out in full, so a second run would double it"""
        for i, q in self.now('STLD').items():
            if q.get('NAME') == name:
                if once and i in self.have('STLD') and any(x.get('LCNAME') == name for t in ('CNLD', 'BMLD', 'PRES', 'BTMP', 'ETMP', 'STMP') for r in self.have(t).values() for x in (r.get('ITEMS') or [r])): raise MidasError('Load case "%s" has loads already; a second run would add the same load again. Take the old ones out with midas_remove_loads, then repeat. Nothing was written.' % name)
                if q.get('TYPE') != typ: self.warn.append('Load case "%s" is in the model already with type %s, not %s.' % (name, q.get('TYPE'), typ))
                return name
        if len(name) > 20: raise MidasError('Load case name longer than 20 characters: '+name)
        self.add('STLD', {'NAME': name, 'TYPE': typ, 'DESC': desc}); return name
    def group(self, t, name):
        if name: self.named(t, 'NAME', name, {'BNGR': {'AUTOTYPE': 0}}.get(t, {}))
        return name or ''
    def unit(self, *want):
        """The generators calculate in kN and m; the model must be in these units, so that no number is misread."""
        u = next(iter(self.old['UNIT'].values()), {}); f, d = str(u.get('FORCE')).upper(), str(u.get('DIST')).upper()
        if (f, d) != ('KN', 'M'): raise MidasError('The open model is in %s, %s. This tool works in kN and m: change the unit system in MIDAS (Tools > Unit System) or with midas_db_write UNIT, then call again. Nothing was written.' % (f, d))

    def save(self):
        """Checks the records and stores the plan. Returns the preview."""
        steps = []
        for t in sorted(self.new, key=lambda t: ORDER.get(t, 999)):
            old = self.have(t); r = self.new[t] = facts.fill(t, self.new[t])
            if t == 'CNLD':
                r, n = facts.merge(r); self.new[t] = r
                if n: self.notes.append('%d nodal loads of the same case at the same node were added up, as MIDAS would do.' % n)
            A = {k: v for k, v in r.items() if k not in old}; C = {k: v for k, v in r.items() if k in old and clean(v) != clean(old[k])}
            for mode, R in (('add', A), ('change', C)):
                if not R: continue
                verb = 'POST' if mode == 'add' else 'PUT'
                if verb not in API['DB/'+t]['methods']: self.err.append('The API allows no %s for %s' % (verb, t))
                e, w = schema.check('DB/'+t, R, schema.known(old)); self.err += ['%s %s' % (t, x) for x in e]; self.warn += ['%s %s' % (t, x) for x in w]; e, w = facts.check(t, R, mode, old); self.err += e; self.warn += w; steps.append({'table': t, 'mode': mode, 'records': R})
        self.err += references({t: self.now(t) for t in self.new}, self)
        if self.err: raise MidasError('The plan is not right, so nothing was stored or sent: '+' | '.join(dict.fromkeys(self.err[:15]))+(' | and %d more' % (len(self.err)-15) if len(self.err) > 15 else ''))
        if not steps: return {'state': 'NOTHING TO DO', 'title': self.title, 'info': self.info, 'notes': self.notes}
        i = stamp(); d = os.path.join(WORK, 'plans'); os.makedirs(d, exist_ok=True)
        p = {'plan_id': i, 'title': self.title, 'made': time.strftime('%Y-%m-%d %H:%M:%S'), 'steps': steps, 'base': {t: digest(r) for t, r in self.old.items()}}
        json.dump(p, open(os.path.join(d, i+'.json'), 'w', encoding='utf8'), ensure_ascii=False)
        return {'state': 'PREVIEW. Nothing was written yet.', 'plan_id': i, 'title': self.title, 'would_write': [{'table': s['table'], 'mode': s['mode'], 'records': len(s['records']), 'ids': ranges(s['records'])[:200] if all(k.isdigit() for k in s['records']) else ', '.join(s['records'])[:200], 'example': next(iter(s['records'].values())) if len(str(next(iter(s['records'].values())))) < 900 else str(next(iter(s['records'].values())))[:900]} for s in steps],
                'info': self.info, 'warnings': list(dict.fromkeys(self.warn))[:30], 'notes': self.notes, 'next': 'Show the user what would be written and every warning. After a yes: midas_apply_plan(plan_id, confirm=true).'}

def references(R, p):
    """Numbers used in the new records must exist."""
    e = []; ids = lambda t: set(p.now(t))
    for i, r in p.new.get('ELEM', {}).items():
        n = [str(x) for x in r.get('NODE') or [] if x]
        if set(n) - ids('NODE'): e.append('ELEM %s: node %s does not exist' % (i, ', '.join(sorted(set(n)-ids('NODE'))[:5])))
        if len(set(n)) != len(n) and r.get('TYPE') != 'WALL': e.append('ELEM %s uses a node twice' % i)
        plate = r.get('TYPE') in ('PLATE', 'PLSTRS', 'WALL')
        if str(r.get('MATL')) not in ids('MATL'): e.append('ELEM %s: material %s does not exist' % (i, r.get('MATL')))
        if r.get('TYPE') not in ('SOLID', 'PLSTRN', 'AXISYM') and str(r.get('SECT')) not in ids('THIK' if plate else 'SECT'): e.append('ELEM %s: %s %s does not exist' % (i, 'thickness' if plate else 'section', r.get('SECT')))
    if 'THMS' in p.new:
        N = {str((r.get('COMMON') or {}).get('NAME')) for r in p.now('THIS').values()}
        for x in {str(x.get('LCNAME')) for q in p.new['THMS'].values() for x in q.get('ITEMS') or []}-N: e.append('THMS: time history case "%s" does not exist' % x)
    for t in p.new:
        if t in NODEKEY-{'NODE'} | ELEMKEY-{'ELEM'}:
            b = [k for k in p.new[t] if k not in ids('NODE' if t in NODEKEY else 'ELEM')]
            if b: e.append('%s: %s %s does not exist' % (t, 'node' if t in NODEKEY else 'element', ', '.join(b[:5])))
        for q in p.new[t].values():
            for x in q.get('ITEMS') or [] if isinstance(q, dict) else []:
                if isinstance(x, dict) and t != 'THMS' and x.get('LCNAME') and x['LCNAME'] not in {c.get('NAME') for c in p.now('STLD').values()}: e.append('%s: load case "%s" does not exist' % (t, x['LCNAME']))
            c = q.get('LCNAME') if t in ('BODF', 'STMP', 'PNLA') else None
            if c and c not in {x.get('NAME') for x in p.now('STLD').values()}: e.append('%s: load case "%s" does not exist' % (t, c))
    for M, G, what in ((facts.BNGR, 'BNGR', 'boundary group'), (facts.LDGR, 'LDGR', 'load group')):
        for t in set(M) & set(p.new):
            have = {str(g.get('NAME')) for g in p.now(G).values()}
            for i, r in p.new[t].items():
                for x in (r.get('ITEMS') if isinstance(r.get('ITEMS'), list) else [r]) if isinstance(r, dict) else []:
                    g = x.get(M[t]) if isinstance(x, dict) else None
                    if g and g not in have: e.append('%s: %s "%s" does not exist' % (t, what, g))
    for i, r in p.new.get('GRUP', {}).items():
        for k, t in (('N_LIST', 'NODE'), ('E_LIST', 'ELEM')):
            b = {str(x) for x in r.get(k) or []}-ids(t) if r.get(k) else set()
            if b: e.append('GRUP "%s": %s %s does not exist' % (r.get('NAME'), 'node' if t == 'NODE' else 'element', ', '.join(sorted(b)[:5])))
    if 'STAG' in p.new:
        N = {t: {str(g.get('NAME')) for g in p.now(t).values()} for t in ('GRUP', 'BNGR', 'LDGR')}
        for r in p.new['STAG'].values():
            for k, f, t in (('ACT_ELEM', 'GRUP_NAME', 'GRUP'), ('DACT_ELEM', 'GRUP_NAME', 'GRUP'), ('ACT_BNGR', 'BNGR_NAME', 'BNGR'), ('DACT_BNGR', 'BNGR_NAME', 'BNGR'), ('ACT_LOAD', 'LOAD_NAME', 'LDGR'), ('DACT_LOAD', 'LOAD_NAME', 'LDGR')):
                for x in r.get(k) or []:
                    g = x.get(f) if isinstance(x, dict) else x
                    if g and str(g) not in N[t]: e.append('STAG "%s": %s "%s" does not exist' % (r.get('NAME'), {'GRUP': 'structure group', 'BNGR': 'boundary group', 'LDGR': 'load group'}[t], g))
    if 'TDNA' in p.new:
        N = {str(g.get('NAME')) for g in p.now('TDNT').values()} | ids('TDNT')
        for r in p.new['TDNA'].values():
            if r.get('TDN_PROP') and str(r['TDN_PROP']) not in N: e.append('TDNA "%s": tendon property "%s" does not exist' % (r.get('NAME'), r['TDN_PROP']))
            b = {str(x) for x in r.get('ELEM') or []}-ids('ELEM')
            if b: e.append('TDNA "%s": element %s does not exist' % (r.get('NAME'), ', '.join(sorted(b)[:5])))
    for t, k, h in (('LLANID', 'ELEM', 'ELEM'), ('SLAN', 'NODE', 'NODE')):
        for i, r in p.new.get(t, {}).items():
            c = r.get('COMMON') or r; b = {str(x.get(k)) for x in r.get('LANE_ITEMS') or [] if isinstance(x, dict) and x.get(k)}; b = b-ids(h) if b else b
            if b: e.append('%s "%s": %s %s does not exist' % (t, c.get('LL_NAME') or c.get('NAME'), 'element' if k == 'ELEM' else 'node', ', '.join(sorted(b)[:5])))
            if t == 'LLANID' and c.get('GROUP_NAME') and str(c['GROUP_NAME']) not in {str(g.get('NAME')) for g in p.now('GRUP').values()}: e.append('LLANID "%s": structure group "%s" does not exist' % (c.get('LL_NAME'), c['GROUP_NAME']))
    if any(r.get('MVLD_CODE') == 7 for r in p.new.get('MVHL', {}).values()):
        c = {str(r.get('CODE')).upper() for r in p.now('MVCD').values()}
        if c != {'INDIA'}: e.append('MVHL: an Indian vehicle (MVLD_CODE 7) needs the moving load code INDIA first (table MVCD); the model has %s' % (', '.join(c) or 'none'))
    if 'MVLDID' in p.new:
        N = {str((g.get('COMMON') or g).get('LL_NAME') or g.get('NAME')) for t in ('LLANID', 'SLAN') for g in p.now(t).values()}; V = {str(g.get('VEHICLE_LOAD_NAME')) for g in p.now('MVHL').values()} | {str(g.get('NAME')) for g in p.now('MVHC').values()}
        for r in p.new['MVLDID'].values():
            if not r.get('SUB_LOAD_ITEMS') and not r.get('OPT_LC_FOR_PERMIT_LOAD'): e.append('MVLDID "%s": SUB_LOAD_ITEMS is empty; the case needs its vehicle and lanes' % r.get('LCNAME'))
            for x in r.get('SUB_LOAD_ITEMS') or []:
                b = [l for l in x.get('SELECTED_LANES') or [] if str(l) not in N]
                if b: e.append('MVLDID "%s": lane "%s" does not exist' % (r.get('LCNAME'), b[0]))
                if x.get('VEHICLE_CLASS_1') and str(x['VEHICLE_CLASS_1']) not in V: e.append('MVLDID "%s": vehicle "%s" does not exist' % (r.get('LCNAME'), x['VEHICLE_CLASS_1']))
    for i, r in p.new.get('HPCE', {}).items():
        if {str(x) for x in r.get('ITEMS') or []}-ids('NODE'): e.append('HPCE %s: a node does not exist' % i)
    for i, r in p.new.get('ELNK', {}).items():
        if r.get('LINK') == 'MULTI LINEAR' and str(r.get('MLFC')) not in ids('MLFC'): e.append('ELNK %s: function %s does not exist' % (i, r.get('MLFC')))
        if {str(x) for x in r.get('NODE', [])}-ids('NODE'): e.append('ELNK %s: a node does not exist' % i)
    return list(dict.fromkeys(e))

def users(t, ids, old, m=midas):
    """What in the model uses these records, in words. MIDAS does not warn before it deletes them."""
    o = []; T = lambda n: m.table(CASE.get(n, n)); say = lambda w, L: o.append('%s %s' % (w, short(L, 3)['ids'] if all(str(x).isdigit() for x in L) else ', '.join(map(str, L[:6])))) if L else None
    if t in ('MATL', 'SECT', 'THIK'):
        plate = lambda r: r.get('TYPE') in ('PLATE', 'PLSTRS', 'WALL'); say('elements', [k for k, r in T('ELEM').items() if str(r.get('MATL' if t == 'MATL' else 'SECT')) in ids and (t == 'MATL' or plate(r) == (t == 'THIK'))])
    elif t in ('NODE', 'ELEM'):
        if t == 'NODE': say('elements', [k for k, r in T('ELEM').items() if ids & {str(x) for x in r.get('NODE') or [] if x}]); say('elastic links', [k for k, r in T('ELNK').items() if ids & {str(x) for x in r.get('NODE') or []}])
        for x in ('CONS', 'NSPR', 'CNLD', 'NMAS', 'SKEW', 'NTMP', 'THMS', 'CMCS') if t == 'NODE' else ('BMLD', 'PRES', 'FRLS', 'ETMP', 'EDMP', 'TMLD', 'CRPC'): say(x+' at', [k for k in T(x) if k in ids])
        say('groups', [r.get('NAME') for r in T('GRUP').values() if ids & {str(x) for x in r.get('N_LIST' if t == 'NODE' else 'E_LIST') or []}])
        if t == 'ELEM': say('tendons', [r.get('NAME') for r in T('TDNA').values() if ids & {str(x) for x in r.get('ELEM') or []}])
    elif t == 'MLFC': say('elastic links', [k for k, r in T('ELNK').items() if r.get('LINK') == 'MULTI LINEAR' and str(r.get('MLFC')) in ids])
    elif t == 'STLD':
        N = {old[i].get('NAME') for i in ids}
        for x in ('CNLD', 'BMLD', 'PRES', 'SDSP', 'ETMP', 'NTMP', 'BTMP'): say(x+' at', [k for k, r in T(x).items() if any(q.get('LCNAME') in N for q in r.get('ITEMS') or [] if isinstance(q, dict))])
        say('self weight', [r.get('LCNAME') for r in T('BODF').values() if r.get('LCNAME') in N])
        for x in ('LCOM-CONC', 'LCOM-GEN', 'LCOM-STEEL'): say('combinations', [r.get('NAME') for r in T(x).values() if any(q.get('ANAL') == 'ST' and q.get('LCNAME') in N for q in r.get('vCOMB') or [])])
    elif t in ('GRUP', 'BNGR', 'LDGR'):
        N = {old[i].get('NAME') for i in ids}; K = {'GRUP': ('ELEM', 'GRUP_NAME'), 'BNGR': ('BNGR', 'BNGR_NAME'), 'LDGR': ('LOAD', 'LOAD_NAME')}[t]
        say('construction stages', [r.get('NAME') for r in T('STAG').values() if any((q.get(K[1]) if isinstance(q, dict) else q) in N for a in ('ACT_', 'DACT_') for q in r.get(a+K[0]) or [])])
        for x, f in (facts.BNGR if t == 'BNGR' else facts.LDGR if t == 'LDGR' else {}).items(): say(x+' at', [k for k, r in T(x).items() if any(q.get(f) in N for q in (r.get('ITEMS') if isinstance(r.get('ITEMS'), list) else [r]) if isinstance(q, dict))])
    return o

def load_plan(i):
    f = os.path.join(WORK, 'plans', i+'.json')
    if not re.fullmatch(r'[\w-]+', i) or not os.path.isfile(f): raise MidasError('No such plan. Make the preview again.')
    p = json.load(open(f, encoding='utf8'))
    if p.get('state'): raise MidasError('This plan was used already (%s). Make a new preview.' % p['state'])
    return p, f
def apply(i, backup=True, m=midas):
    """Writes a stored plan. Refuses if the model changed since the preview; undoes its own records on an error."""
    p, f = load_plan(i); old = read(p['base'], m); st = [t for t, h in p['base'].items() if digest(old[t]) != h]
    if st: raise MidasError('The model was changed after this preview (%s). Nothing was written. Make the preview again.' % ', '.join(st))
    c = checkpoint('before_'+p['title'], list(dict.fromkeys(list(p['base'])+[t for t in ('NODE', 'ELEM')])), m) if backup and (m.status()['Node'] or m.status()['Element']) else None
    def mark(s): p['state'] = s; json.dump(p, open(f, 'w', encoding='utf8'), ensure_ascii=False)
    mark('started '+time.strftime('%Y-%m-%d %H:%M:%S')); done = []; o = {}
    def end(e, rest):
        left = undo(done, old, m); mark('failed'); raise type(e)('%s. %s%s' % (str(e).rstrip('.'), 'Everything this plan had written was removed again.' if not left else 'NOT everything could be undone: %s.' % '; '.join(left[:6]), ' Checkpoint: %s (midas_restore).' % c['checkpoint'] if c else ''))
    for s in p['steps']:
        t = s['table']; n = CASE.get(t, t); verb = 'POST' if s['mode'] == 'add' else 'PUT'; ids = list(s['records']); lost = 0
        if t in OWN and verb == 'POST' and set(ids) <= set(m.table(n)): verb = 'PUT'          # MIDAS made this record itself, together with the table before it
        for a, part in enumerate(parts(s['records'])):
            done.append((t, s['mode'], list(part)))
            try:
                again = [k for k in part if s['mode'] == 'change' and t in REWRITE and facts.entries(part[k], old[t].get(k))]          # a PUT removes no load line: these records are deleted and written new
                for k in again: m.call('DELETE', '/db/%s/%s' % (n, k))
                fresh = {k: part[k] for k in again if part[k].get('ITEMS')}                         # no line left: the record stays deleted
                if fresh: m.call('POST', '/db/'+n, {'Assign': fresh}, 600)
                if len(again) < len(part): m.call(verb, '/db/'+n, {'Assign': {k: v for k, v in part.items() if k not in again}}, 600)
            except MidasUnknownState as e:                          # the answer was lost: look, do not send again
                now = m.table(n)
                if any(k not in now for k in part) or benchmark.differences(part, now): mark('unknown'); raise MidasUnknownState('%s The table %s does not hold everything that was sent. Look at the model, or go back with midas_restore%s.' % (e, t, ' '+c['checkpoint'] if c else ''))
                lost += 1
            except MidasError as e: end(e, a)
        now = m.table(n); gone = {k for k in ids if t in REWRITE and s['records'][k].get('ITEMS') == []}; miss = [k for k in ids if (k in now) == (k in gone)]; d = benchmark.differences({k: v for k, v in s['records'].items() if k in now}, now)
        if miss or s['mode'] == 'add' and any(k not in now for k in old[t]): end(MidasError('MIDAS took the request, but %s is not complete afterwards (%s)' % (t, short(miss, 3) or 'older records are missing')), 0)
        o['%s %s' % (t, s['mode'])] = dict({'records': len(ids), 'read_back': 'same' if not d else '%d values differ' % len(d)}, **({'differences': d[:10]} if d else {}), **({'note': 'One answer was lost; the model was read and has the records.'} if lost else {}))
    mark('done'); return {'state': 'WRITTEN', **({'remarks_from_midas': m.remarks[-5:]} if getattr(m, 'remarks', None) else {}), 'title': p['title'], 'tables': o, 'all_values_read_back_the_same': all('differences' not in x for x in o.values()), 'checkpoint_before': c and c['checkpoint'], 'model': {k: v for k, v in m.status().items() if k in ('Node', 'Element')}, 'next': 'Explain every difference to the user. Earlier results do not belong to this model any more. The model is not saved yet.'}
REWRITE = (NODEKEY | ELEMKEY)-{'NODE', 'ELEM'}
OWN = {'STCT': 'STAG'}                                                               # MIDAS makes the first record with the other table, and lets it go only after that one
def undo(done, old, m=midas):
    """Takes back the records of a plan, last table first."""
    left = []; late = [x for x in done if x[0] in OWN and x[1] == 'add']; done = late+[x for x in done if x not in late]
    for t, mode, ids in reversed(done):
        n = CASE.get(t, t)
        try:
            now = m.table(n)
            if mode == 'change':
                bad = [k for k in ids if clean(now.get(k)) != clean(old[t][k])]
                if t in REWRITE:                                                     # a PUT would keep the new load lines beside the old ones
                    for k in bad:
                        if k in now: m.call('DELETE', '/db/%s/%s' % (n, k))
                    for q in parts({k: old[t][k] for k in bad}): m.call('POST', '/db/'+n, {'Assign': q})
                else:
                    for q in parts({k: old[t][k] for k in bad}): m.call('PUT', '/db/'+n, {'Assign': q})
                now = m.table(n); left += ['%s %s: %s' % (t, k, ', '.join(fields(clean(old[t][k]), clean(now.get(k)))[:2]) or 'not as before') for k in bad if clean(now.get(k)) != clean(old[t][k])][:3]; continue
            ids = [k for k in now if k not in old[t]] if t in facts.SELFNUM else [k for k in ids if k in now]          # MIDAS may have given other numbers
            if len(ids) > 300: left.append('%d new records of %s are still there' % (len(ids), t)); continue
            if ids and 'DELETE' not in API['DB/'+t]['methods']: left.append('%s: the API has no delete' % t); continue
            for c, k in enumerate(sorted(ids, key=int, reverse=True)):
                m.call('DELETE', '/db/%s/%s' % (n, k))
                if not c and any(q not in m.table(n) for q in now if q != k): left.append('%s: deleting one record removed others; stopped' % t); return left
            if any(k in m.table(n) for k in ids): left.append('%s: some records are still there' % t)
        except MidasError as e:
            if t not in OWN or mode != 'add' or any(m.table(CASE.get(OWN[t], OWN[t]))): left.append('%s: %s' % (t, e))          # settings of stages that are gone do nothing
    return left

# ------------------------------------------------------------------ the user's own list of records, with new numbers if needed
REF = {'NODE': 'NODE', 'ELEM': 'ELEM', 'MATL': 'MATL', 'SECT': 'SECT', 'THIK': 'THIK'}
def renumber(T, p):
    """Moves clashing numbers of NODE, ELEM, MATL, SECT and THIK to free ones and corrects every place that uses them."""
    M = {}
    for t in REF:
        if t in T: n = p.next(t); used = set(p.now(t)); M[t] = {}; free = max([n]+[int(k)+1 for k in T[t]])
        for k in T.get(t, {}):
            if k in used: M[t][k] = str(free); free += 1
    f = lambda t, x: type(x)(M.get(t, {}).get(str(x), x)) if not isinstance(x, bool) else x
    o = {}
    for t, R in T.items():
        o[t] = {}
        for k, r in R.items():
            r = copy.deepcopy(r)
            if t == 'ELEM': r['NODE'] = [f('NODE', x) for x in r.get('NODE', [])]; r['MATL'] = f('MATL', r.get('MATL')); r['SECT'] = f('THIK' if r.get('TYPE') in ('PLATE', 'PLSTRS', 'WALL') else 'SECT', r.get('SECT'))
            if t == 'ELNK': r['NODE'] = [f('NODE', x) for x in r.get('NODE', [])]
            if t == 'RIGD':
                for x in r.get('ITEMS', []): x['S_NODE'] = [f('NODE', q) for q in x.get('S_NODE', [])]
            if t == 'GRUP': r.update({a: [f(b, x) for x in r[a]] for a, b in (('N_LIST', 'NODE'), ('E_LIST', 'ELEM')) if a in r})
            if t == 'SMPT': r['ITEMS'] = [f('NODE', x) for x in r.get('ITEMS', [])]
            if t == 'CSCS' and 'SEC' in r: r['SEC'] = f('SECT', r['SEC'])
            if t == 'TDNA':
                if 'ELEM' in r: r['ELEM'] = [f('ELEM', x) for x in r['ELEM']]
                if 'INS_ELEM' in r: r['INS_ELEM'] = f('ELEM', r['INS_ELEM'])
            if t == 'LLANID':
                for x in r.get('LANE_ITEMS', []): x['ELEM'] = f('ELEM', x['ELEM'])
            if t == 'SLAN':
                for x in r.get('LANE_ITEMS', []): x['NODE'] = f('NODE', x['NODE'])
            o[t][f('NODE' if t in NODEKEY else 'ELEM' if t in ELEMKEY else t if t in REF else '', k)] = r
    return o, {t: v for t, v in M.items() if v}
