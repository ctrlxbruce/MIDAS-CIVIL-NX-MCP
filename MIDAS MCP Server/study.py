"""Models from a recipe: build, analyse, measure. Each finished variant is kept by a fingerprint, so a stopped study goes on where it was."""
import copy, hashlib, itertools, json, math, os, time
import numpy as np
import pydantic
import checks, results, safety
from core import *
from results import num
RECIPE = ('midas_bridge_generator', 'midas_material_library', 'midas_section_generator', 'midas_auto_mesh', 'midas_substructure', 'midas_bearing_generator', 'midas_diaphragm_generator', 'midas_tendon_generator', 'midas_time_dependent', 'midas_construction_stage', 'midas_dead_load', 'midas_superimposed_load', 'midas_lane_generator', 'midas_moving_load', 'midas_surface_lanes',
          'midas_footway_load', 'midas_braking_load', 'midas_wind_load', 'midas_temperature_load', 'midas_seismic_load', 'midas_settlement_load', 'midas_eigenvalue', 'midas_response_spectrum', 'midas_buckling', 'midas_nonlinear', 'midas_time_history', 'midas_batch_write')
CODE = hashlib.sha256(b''.join(open(os.path.join(HERE, f), 'rb').read().replace(b'\r', b'') for f in ('bridge.py', 'parts.py', 'loads.py', 'analysis.py', 'checks.py', 'results.py'))).hexdigest()[:12]
class Step(Strict):
    tool: Annotated[str, Field(description='Name of a tool that returns a plan, such as midas_bridge_generator, midas_superimposed_load, midas_moving_load, midas_eigenvalue')]; input: Annotated[dict[str, Any], Field(description='Exact input of that tool')]
class Measure(Strict):
    name: Annotated[str, Field(min_length=1, max_length=40)]; of: Literal['moment', 'shear', 'axial', 'torsion', 'displacement_z', 'reaction_z', 'plate_mxx', 'plate_myy', 'frequency', 'buckling_factor', 'concrete_volume', 'steel_weight', 'strand_mass']
    cases: Annotated[Optional[list[str]], Field(description='With type, such as "B1 Slab(ST)", "LL 2xA 1(MV:max)"')] = None; pick: Literal['max', 'min', 'absmax'] = 'absmax'; numbers: Annotated[Optional[str], Field(description='Elements or nodes, "1to20"; empty = all')] = None; mode: Annotated[int, Field(ge=1, description='For frequency')] = 1
TAB = {'moment': ('BEAMFORCE', 'Moment-y'), 'shear': ('BEAMFORCE', 'Shear-z'), 'axial': ('BEAMFORCE', 'Axial'), 'torsion': ('BEAMFORCE', 'Torsion'), 'displacement_z': ('DISPLACEMENTG', 'DZ'), 'reaction_z': ('REACTIONG', 'FZ'), 'plate_mxx': ('PLATEFORCEUL', 'Mxx'), 'plate_myy': ('PLATEFORCEUL', 'Myy')}

def measure(q):
    """One number out of the open, analysed model"""
    import analysis, tools_checks, tools_output
    if q.of == 'frequency':
        R = analysis.r_eigen(midas)[0]['modes']
        if len(R) < q.mode: raise MidasError('Only %d modes.' % len(R))
        return R[q.mode-1]['frequency_Hz']
    if q.of == 'buckling_factor': return analysis.r_buckling(midas)[0]['lowest_positive']
    if q.of in ('concrete_volume', 'steel_weight', 'strand_mass'):
        M = checks.Model()
        if q.of == 'strand_mass': return sum(v[2] for v in tools_output.strands(M).values())
        R, left = tools_output.quantities(M)
        if any('not known' in x['why'] for x in left): raise MidasError('Not everything could be counted: %s' % left[:3])
        return sum(r[6] for r in R if r[0] == 'concrete') if q.of == 'concrete_volume' else sum(r[6] for r in R if r[0] == 'steel')*78.5
    if not q.cases: raise MidasError('The measure "%s" needs cases.' % q.name)
    k, c = TAB[q.of]; H, D = results.table(midas, k, q.cases, tools_checks.numlist(q.numbers), **({'NODE_FLAG': {'CENTER': True, 'NODES': True}} if k.startswith('PLATE') else {})); V = [(num(r[c]), r['Load']) for r in results.named(H, D, [c, 'Load'])]
    if any(v is None for v, _ in V): raise MidasError('%s: a value is not a number.' % q.name)
    miss = {results.base(x)[0].lower() for x in q.cases}-{results.base(l)[0].lower() for _, l in V}
    if miss: raise MidasError('%s: no rows for %s.' % (q.name, ', '.join(sorted(miss))))
    v = [x for x, _ in V]; return max(v) if q.pick == 'max' else min(v) if q.pick == 'min' else max(map(abs, v))

def put(recipe, path, value):
    """"0.bridge_input.spans.0" = step 0, bridge_input, spans, first span"""
    p = path.split('.')
    try: at = recipe[int(p[0])]['input']
    except (ValueError, IndexError): raise MidasError('A path starts with the number of the step (0, 1, ...): '+path)
    try:
        for k in p[1:-1]: at = at[int(k)] if isinstance(at, list) else at[k]
        k = int(p[-1]) if isinstance(at, list) else p[-1]
        if k not in (range(len(at)) if isinstance(at, list) else at): raise KeyError(k)
        at[k] = value
    except (KeyError, ValueError, IndexError, TypeError): raise MidasError('The recipe has no place "%s". A variable must be in the recipe with a first value.' % path)
def variant(recipe, change):
    r = copy.deepcopy(recipe)
    for k, v in change.items(): put(r, k, v)
    return r
def check_recipe(recipe):
    """All inputs are checked before MIDAS is touched"""
    for i, s in enumerate(recipe):
        if s['tool'] not in RECIPE: raise MidasError('Step %d: %s cannot be in a recipe. Possible: %s' % (i, s['tool'], ', '.join(RECIPE)))
        try: typed(s['tool'], s['input'])
        except pydantic.ValidationError as e: raise MidasError('Step %d, %s: %s' % (i, s['tool'], '; '.join('%s: %s' % ('.'.join(map(str, x['loc'])), x['msg']) for x in e.errors()[:5])))
    if not any(s['tool'] in ('midas_bridge_generator', 'midas_batch_write', 'midas_auto_mesh', 'midas_substructure') for s in recipe): raise MidasError('The recipe makes no structure: it starts from an empty model.')
def typed(name, args):
    """The inputs of a tool, read as the server would read them"""
    import inspect
    f = TOOLS[name]; S = inspect.signature(f, eval_str=True).parameters; bad = set(args)-set(S)
    if bad: raise MidasError('%s has no input %s.' % (name, ', '.join(sorted(bad))))
    F = {k: (p.annotation, ... if p.default is p.empty else p.default) for k, p in S.items()}; m = pydantic.create_model(name, __config__=pydantic.ConfigDict(extra='forbid', arbitrary_types_allowed=True), **F)(**args); return f, {k: getattr(m, k) for k in args}

def saved(f):
    for _ in range(40):
        if os.path.isfile(f) and os.path.getsize(f): return f
        time.sleep(.25)
    raise MidasError('MIDAS gave no error, but the file is not there: %s. Civil NX must run on this PC. Stopped.' % f)
def set_aside(folder):
    """The model that is open now is kept as a copy before anything else is opened"""
    s = midas.status()
    if not (s['Node'] or s['Element']): return None
    f = os.path.join(folder, 'open_model_before_%s.mcb' % stamp()); midas.call('POST', '/doc/SAVEAS', {'Argument': f}, 900); return saved(f)
def analyse(o, mark=False):
    q = checks.preflight(checks.Model())
    if q['errors']: raise MidasError('Not analysed: '+' | '.join(map(str, q['errors'][:4])))
    f = safety.fingerprint() if mark else {}; midas.call('POST', '/doc/SAVE', {'Argument': {}}, 900); q = midas.analyse(); store.record('analysis', dict(q, **f))          # else the results are measured against an older model
    if not q['results_found']: raise MidasError(q['WARNING'])
    C = [r.get('NAME')+'(ST)' for r in midas.table('STLD').values() if r.get('TYPE') not in ('CS', 'TCS')]; L = checks.loads(checks.Model()); C = [c for c in C if c[:-4] in L]
    if C:
        b = checks.balance(checks.Model(), results.reactions(midas, C[:40]), L); bad = ['%s (applied %s, reactions %s, differences %s %% and moment %s %%)' % (x['case'], x['applied_FX_FY_FZ'], x['reactions_FX_FY_FZ'], x['difference_percent'], x['moment_difference_percent']) for x in b if x['result'] == 'NOT IN BALANCE']
        if bad: raise MidasError('Loads and reactions are not in balance: '+', '.join(bad))
        o['balance_checked'] = len(b)
def build(recipe, file):
    midas.call('POST', '/doc/NEW', {'Argument': {}}, 900)
    if midas.status()['Node'] or midas.status()['Element']: raise MidasError('The new model is not empty. Stopped.')
    midas.call('POST', '/doc/SAVEAS', {'Argument': file}, 900); saved(file); midas.call('PUT', '/db/UNIT', {'Assign': {'1': {'FORCE': 'KN', 'DIST': 'M'}}}); w = []
    for i, s in enumerate(recipe):
        f, a = typed(s['tool'], s['input']); r = json.loads(f(**a))
        if r.get('state') == 'NOTHING TO DO': continue
        if not r.get('plan_id'): raise MidasError('Step %d (%s) gave no plan.' % (i, s['tool']))
        w += ['%s: %s' % (s['tool'], x) for x in r.get('warnings') or []]; q = safety.apply(r['plan_id'], False)
        if not q['all_values_read_back_the_same']: raise MidasError('Step %d (%s): MIDAS holds other values than were sent: %s' % (i, s['tool'], '; '.join('%s: %s' % (t, ', '.join(x['differences'])) for t, x in q['tables'].items() if 'differences' in x)[:1500]))
    return w
def key(*x): return hashlib.sha256(json.dumps([CODE, *x], sort_keys=True, default=str).encode()).hexdigest()[:16]
def one(recipe, measures, tag=None):
    """One variant, or its kept answer"""
    M = [m.model_dump() for m in measures]; k = key(recipe, M); d = os.path.join(WORK, 'studies', k); f = os.path.join(d, 'result.json')
    if os.path.isfile(f): return dict(json.load(open(f, encoding='utf8')), kept_from_before=True)
    os.makedirs(d, exist_ok=True); m = os.path.join(d, 'model_%s.mcb' % stamp()); o = {'variant': tag, 'file': m, 'state': 'done', 'values': {}}; json.dump(recipe, open(os.path.join(d, 'recipe.json'), 'w', encoding='utf8'), default=str)
    try:
        o['warnings'] = build(recipe, m)
        if any(q.of not in ('concrete_volume', 'steel_weight', 'strand_mass') for q in measures): analyse(o)
        for q in measures:
            v = measure(q)
            if v is None or not math.isfinite(v): raise MidasError('%s has no value.' % q.name)
            o['values'][q.name] = v
    except MidasUnknownState: raise
    except (MidasError, ValueError) as e: o.update(state='failed', why=str(e)[:600], values={}); return o          # not kept: it may work next time
    json.dump(o, open(f+'.part', 'w', encoding='utf8'), default=str); os.replace(f+'.part', f); return o
def table_out(name, V, R, measures):
    from tools_checks import table_file
    H = [*V, *[m.name for m in measures], 'state', 'why', 'file']; return table_file(name, H, [[*[r['variant'].get(k) for k in V], *[r['values'].get(m.name) for m in measures], r['state'], r.get('why', ''), r['file']] for r in R])

class Limit(Strict): measure: str; at_least: Optional[float] = None; at_most: Optional[float] = None
def broken(L, v):
    """How far the limits are passed, 0 = all kept"""
    s = 0
    for l in L:
        x = v[l.measure]
        if l.at_most is not None and x > l.at_most: s += (x-l.at_most)/max(abs(l.at_most), 1e-9)
        if l.at_least is not None and x < l.at_least: s += (l.at_least-x)/max(abs(l.at_least), 1e-9)
    return s
def optimise(recipe, V, measures, weights, L, runs, start):
    """Every combination if there are few enough, else one variable after the other from the start"""
    names = {m.name for m in measures}; bad = (set(weights) | {l.measure for l in L})-names
    if bad: raise MidasError('No measure named '+', '.join(sorted(bad)))
    P = list(V); S = {}; new = [0]
    def run(ix):
        if ix not in S:
            c = {p: V[p][i] for p, i in zip(P, ix)}; r = dict(one(variant(recipe, c), measures, c), variant=c); new[0] += 1
            r['score'] = [1e9, 0] if r['state'] != 'done' else [round(broken(L, r['values']), 9), sum(w*r['values'][k] for k, w in weights.items())]; S[ix] = r
        return S[ix]
    if math.prod(map(len, V.values())) <= runs:
        for ix in itertools.product(*[range(len(V[p])) for p in P]): run(ix)
        how = 'all combinations were calculated'; end = True
    else:
        at = tuple(V[p].index(start[p]) if p in start and start[p] in V[p] else len(V[p])//2 for p in P); run(at); end = False
        while not end and new[0] < runs:
            b = at
            for i in range(len(P)):
                for d in (-1, 1):
                    while 0 <= at[i]+d < len(V[P[i]]) and new[0] < runs:
                        n = at[:i]+(at[i]+d,)+at[i+1:]
                        if run(n)['score'] < run(at)['score']: at = n
                        else: break
            end = at == b and new[0] < runs
        how = 'one variable after the other: no neighbour is better, but another corner of the range may be' if end else 'stopped at the number of runs: the search is not finished'
    b = min(S.values(), key=lambda r: r['score']); return {'best': b if b['state'] == 'done' and b['score'][0] == 0 else None, 'search': how, 'finished': end, 'closest_if_no_good_one': b if b['score'][0] else None}, list(S.values())

def mesh(points):
    """[(element size, value)], fine first after sorting: order of convergence and value for size zero (Richardson)"""
    P = sorted(points); h = [a for a, _ in P]; f = [b for _, b in P]; o = {'sizes': h, 'values': f, 'change_of_the_last_refinement_percent': round(100*(f[0]-f[1])/f[0], 3) if f[0] else None}
    if len(P) < 3: o['verdict'] = 'Two meshes only show the change. A third mesh is needed to judge.'; return o
    a, b = f[1]-f[0], f[2]-f[1]; r1, r2 = h[1]/h[0], h[2]/h[1]
    if abs(a) < 1e-12*max(1, abs(f[0])): o.update(verdict='The two finest meshes give the same value.', converged=True); return o
    if a*b <= 0: o.update(verdict='The values go up and down: the meshes are too coarse, or the value sits at a singular point (corner, point support, point load).', converged=False); return o
    lo, hi = .01, 12.0; g = lambda p: (r2**p-1)*r1**p/(r1**p-1)-b/a
    if g(lo)*g(hi) > 0: o.update(verdict='The changes do not become smaller: no convergence. A singular point (corner, point support) grows without end.' if abs(b) <= abs(a) else 'The order of convergence could not be found.', converged=False); return o
    for _ in range(200): m = (lo+hi)/2; lo, hi = (m, hi) if g(m)*g(lo) > 0 else (lo, m)
    e = f[0]-a/(r1**m-1); d = 100*abs(f[0]-e)/abs(e) if e else None; o.update(order=round(m, 3), value_for_size_zero=e, error_of_the_finest_mesh_percent=round(d, 3) if d is not None else None, converged=d is not None and d < 5, verdict='Finest mesh is within %.2f %% of the extrapolated value.' % d if d is not None else ''); return o

def compare(a, b, absolute, percent):
    """Two CSV files of midas_results, row by row"""
    import csv
    def read(f):
        R = list(csv.reader(open(f, encoding='utf-8-sig', newline='')))
        if len(R) < 2: raise MidasError('No rows in '+f)
        H = R[0]; I = [i for i, h in enumerate(H) if h in results.KEYS and h != 'Index'] or [0]; o = {}; n = {}
        for r in R[1:]: k = tuple(r[i] for i in I); n[k] = n.get(k, 0)+1; o[k+(n[k],)] = r
        return H, o
    H, A = read(a); G, B = read(b)
    if H != G: raise MidasError('The two files have different columns.')
    C = [i for i, h in enumerate(H) if h not in results.KEYS]; bad = []; W = {}; n = 0
    for k in A.keys() & B.keys():
        for i in C:
            x, y = num(A[k][i]), num(B[k][i])
            if x is None or y is None:
                if A[k][i] != B[k][i]: bad.append({'row': k[:-1], 'column': H[i], 'first': A[k][i], 'second': B[k][i]})
                continue
            n += 1; d = abs(x-y); p = 100*d/max(abs(x), abs(y)) if d else 0
            if d > W.get(H[i], (0,))[0]: W[H[i]] = (d, p, k[:-1])
            if d > absolute and p > percent: bad.append({'row': k[:-1], 'column': H[i], 'first': x, 'second': y, 'difference': d, 'percent': round(p, 3)})
    bad.sort(key=lambda x: -x.get('difference', 1e99)); la, lb = sorted(A.keys()-B.keys()), sorted(B.keys()-A.keys())
    return {'same_within_limits': not bad and not la and not lb, 'values_compared': n, 'different': len(bad), 'largest_differences': bad[:30], 'only_in_first': [k[:-1] for k in la[:20]], 'only_in_second': [k[:-1] for k in lb[:20]], 'rows_missing': len(la)+len(lb), 'largest_per_column': {h: {'difference': d, 'percent': round(p, 3), 'row': k} for h, (d, p, k) in W.items()}}
