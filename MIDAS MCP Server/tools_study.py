"""Studies: many models from one recipe, search for the best, comparison with earlier results, many files, two result files."""
import shutil
import study as S_, store as st_
from typing import Union
from core import *
Recipe = Annotated[list[S_.Step], Field(min_length=1, max_length=40, description='Steps from an empty model, in order')]; Measures = Annotated[list[S_.Measure], Field(min_length=1, max_length=40)]
Values = Annotated[dict[str, list[Union[float, str]]], Field(min_length=1, max_length=6, description='{"0.bridge_input.spans.0": [25, 30, 35]}: number of the step, then the way to the value in its input')]
SAY = 'New models would be opened in MIDAS one after the other, analysed and saved in the work folder. The model that is open now is first saved as a copy.'
def prepare(recipe, measures, V):
    R = [s.model_dump() for s in recipe]; names = [m.name for m in measures]
    if len(set(names)) != len(names): raise MidasError('Two measures have the same name.')
    for m in measures:
        if m.of in S_.TAB and not m.cases: raise MidasError('The measure "%s" needs cases.' % m.name)
    S_.check_recipe(R)
    for k, L in V.items():
        if not L or len(set(map(str, L))) != len(L): raise MidasError('Values of %s are empty or double.' % k)
        for v in L: S_.check_recipe(S_.variant(R, {k: v}))
    return R
def folder(): d = os.path.join(WORK, 'studies'); os.makedirs(d, exist_ok=True); return d

@tool('midas_parametric_study', CHG)
def midas_parametric_study(recipe: Recipe, variables: Values, measures: Measures, together: Annotated[bool, Field(description='true: first values together, second values together, ...; false: every combination')] = False, confirm: Confirm = False) -> str:
    """Builds and analyses one model for every value or combination of values (spans, depths, numbers of girders ...), checks each before and after the analysis, and gives a table of the measured results as CSV. All inputs are checked before MIDAS is touched. Finished variants are kept: the same call again goes on after a stop. At most 60 variants."""
    R = prepare(recipe, measures, variables); V = {k: v for k, v in variables.items()}
    if together and len({len(v) for v in V.values()}) > 1: raise MidasError('With together every variable needs the same number of values.')
    n = len(next(iter(V.values()))) if together else S_.math.prod(map(len, V.values()))
    if n > 60: raise MidasError('%d variants are too many for one call (60).' % n)
    C = [dict(zip(V, c)) for c in (zip(*V.values()) if together else S_.itertools.product(*V.values()))]
    for c in C: S_.check_recipe(S_.variant(R, c))
    ask(confirm, '%d variants. %s' % (len(C), SAY))
    def go():
        keep = S_.set_aside(folder()); O = [dict(S_.one(S_.variant(R, c), measures, c), variant=c) for c in C]; bad = [o for o in O if o['state'] != 'done']
        return {'variants': len(O), 'failed': len(bad), 'kept_from_before': sum(bool(o.get('kept_from_before')) for o in O), 'results': O[:60], 'csv': S_.table_out('parametric_study', V, O, measures), 'copy_of_open_model': keep, 'note': 'The last variant is open in MIDAS now. Values of different places or cases do not act together.'}
    return busy('parametric study', 'a parametric study is running', go, 30, ['study', R, variables, [m.model_dump() for m in measures], together])

@tool('midas_optimization', CHG)
def midas_optimization(recipe: Recipe, variables: Values, measures: Measures, minimise: Annotated[dict[str, float], Field(min_length=1, description='Measure: weight or rate, such as {"concrete": 9000, "strand": 120}')], limits: Annotated[list[S_.Limit], Field(description='What must be kept, from the user or the code, such as {"measure": "sag", "at_least": -0.04}')] = [], start: Annotated[dict[str, Union[float, str]], Field(description='First guess; empty = middle')] = {}, most_runs: Annotated[int, Field(ge=1, le=80)] = 25, confirm: Confirm = False) -> str:
    """Looks for the cheapest variant that keeps the limits, by real MIDAS runs over the given values. With few combinations all are calculated; otherwise it goes from the start to better neighbours and says that this is only a local best. It checks only the limits given here: the design to the code must follow. Finished runs are kept."""
    R = prepare(recipe, measures, variables); bad = (set(minimise) | {l.measure for l in limits})-{m.name for m in measures}
    if bad: raise MidasError('No measure named '+', '.join(sorted(bad)))
    if any(l.at_least is None and l.at_most is None for l in limits): raise MidasError('A limit needs at_least or at_most.')
    if set(start)-set(variables): raise MidasError('start names something that is no variable.')
    ask(confirm, 'Up to %d variants. %s' % (most_runs, SAY))
    def go():
        keep = S_.set_aside(folder()); o, O = S_.optimise(R, variables, measures, minimise, limits, most_runs, start); return dict(o, runs=len(O), failed=sum(x['state'] != 'done' for x in O), csv=S_.table_out('optimization', variables, O, measures), copy_of_open_model=keep, note='Open the file of the best variant for the design. The last calculated variant is open in MIDAS now.' if o['best'] else 'No variant keeps all limits.')
    return busy('optimization', 'an optimization is running', go, 30, ['optimum', R, variables, minimise, [l.model_dump() for l in limits], most_runs])

@tool('midas_regression_test', CHG)
def midas_regression_test(action: Literal['list', 'record', 'run'], name: Annotated[Optional[str], Field(pattern=r'^[\w-]{1,40}$', description='Name of the test; empty with run = all')] = None, recipe: Annotated[Optional[list[S_.Step]], Field(max_length=40, description='For record')] = None, measures: Annotated[Optional[list[S_.Measure]], Field(max_length=40, description='For record')] = None,
                          hand_values: Annotated[dict[str, float], Field(description='Hand answers for measures, checked when recording')] = {}, tolerance_percent: Annotated[float, Field(gt=0, le=20)] = .5, confirm: Confirm = False) -> str:
    """Keeps the answers of a model as a test and repeats it later, for example after an update of Civil NX or of this server. 'record' builds, analyses and stores the values (first compared with hand values if given); 'run' builds everything anew and compares."""
    d = os.path.join(WORK, 'regression'); F = {f[:-5]: os.path.join(d, f) for f in sorted(os.listdir(d)) if f.endswith('.json')} if os.path.isdir(d) else {}
    if action == 'list': return out({'tests': [{k: json.load(open(f, encoding='utf8')).get(k) for k in ('name', 'made', 'values', 'checked_by_hand')} for f in F.values()]})
    if action == 'record':
        if not (name and recipe and measures): raise MidasError('record needs name, recipe and measures.')
        if name in F: raise MidasError('The test %s exists already. Give a new name.' % name)
        R = prepare(recipe, measures, {}); bad = set(hand_values)-{m.name for m in measures}
        if bad: raise MidasError('No measure named '+', '.join(bad))
    elif name and name not in F: raise MidasError('No test %s. Tests: %s' % (name, ', '.join(F) or 'none'))
    elif not F: raise MidasError('There is no test yet.')
    ask(confirm, SAY); off = lambda a, b: 100*abs(a-b)/max(abs(a), abs(b)) if a != b else 0
    def fresh(R, M):
        """Never a kept answer: a test must calculate"""
        m = os.path.join(d, 'model_%s.mcb' % stamp()); o = {}; S_.build(R, m); S_.analyse(o); return {q.name: S_.measure(q) for q in M}, m
    def go():
        os.makedirs(d, exist_ok=True); keep = S_.set_aside(folder())
        if action == 'record':
            v, m = fresh(R, measures); bad = {k: {'hand': h, 'midas': v[k], 'percent': round(off(h, v[k]), 3)} for k, h in hand_values.items() if off(h, v[k]) > tolerance_percent}
            if bad: raise MidasError('Not recorded, the hand values do not agree: %s' % bad)
            json.dump({'name': name, 'made': time.strftime('%d-%m-%Y %H:%M'), 'recipe': R, 'measures': [q.model_dump() for q in measures], 'values': v, 'tolerance_percent': tolerance_percent, 'checked_by_hand': sorted(hand_values)}, open(os.path.join(d, name+'.json'), 'w', encoding='utf8'), indent=1); return {'recorded': name, 'values': v, 'checked_by_hand': sorted(hand_values), 'model': m, 'copy_of_open_model': keep, 'warning': None if hand_values else 'Without hand values the test only shows changes, not that the answer is right.'}
        O = []
        for n, f in F.items():
            if name and n != name: continue
            t = json.load(open(f, encoding='utf8'))
            try: v, m = fresh(t['recipe'], [S_.Measure(**q) for q in t['measures']])
            except MidasUnknownState: raise
            except MidasError as e: O.append({'test': n, 'passed': False, 'why': str(e)[:500]}); continue
            c = [{'measure': k, 'before': a, 'now': v.get(k), 'percent': round(off(a, v[k]), 4), 'ok': off(a, v[k]) <= t['tolerance_percent']} for k, a in t['values'].items()]; O.append({'test': n, 'passed': all(x['ok'] for x in c), 'compare': c, 'model': m})
        return {'passed': all(x['passed'] for x in O), 'tests': O, 'copy_of_open_model': keep}
    return busy('regression test', 'a regression test is running', go, 30, ['regression', action, name, stamp()])

@tool('midas_batch', CHG)
def midas_batch(files: Annotated[list[str], Field(min_length=1, max_length=100, description='Full paths of .mcb or .mct files')], measures: Measures, analyse: Annotated[bool, Field(description='false: files with results')] = True, confirm: Confirm = False) -> str:
    """Opens many model files one after the other, analyses them and reads the same results from each: one table as CSV. Works on copies, so the files and their results stay as they are. A file that is finished and unchanged is not calculated again; the same call goes on after a stop."""
    P = [filepath(f, ('.mcb', '.mct'), True) for f in dict.fromkeys(files)]; M = [m.model_dump() for m in measures]
    if not analyse and any(f.lower().endswith('.mct') for f in P): raise MidasError('An .mct file has no results: analyse must be true.')
    ask(confirm, '%d files would be opened in MIDAS one after the other%s. The model that is open now is first saved as a copy.' % (len(P), ' and analysed' if analyse else ''))
    def one(f):
        k = S_.key('batch', st_.sha(f), M, analyse); d = os.path.join(folder(), k); r = os.path.join(d, 'result.json')
        if os.path.isfile(r): return dict(json.load(open(r, encoding='utf8')), variant={'model': f}, kept_from_before=True)
        os.makedirs(d, exist_ok=True); b, e = os.path.splitext(os.path.basename(f)); c = os.path.join(d, '%s_%s%s' % (b, stamp(), e)); o = {'variant': {'model': f}, 'file': c, 'state': 'done', 'values': {}}
        shutil.copy2(f, c)
        if not analyse:
            for x in os.listdir(os.path.dirname(f)):                       # the result files lie beside the model
                if os.path.splitext(x)[0] == b and x.lower() != os.path.basename(f).lower(): shutil.copy2(os.path.join(os.path.dirname(f), x), os.path.splitext(c)[0]+os.path.splitext(x)[1])
        try:
            if e.lower() == '.mcb': midas.call('POST', '/doc/OPEN', {'Argument': c}, 900)
            else:
                midas.call('POST', '/doc/NEW', {'Argument': {}}, 900); midas.call('POST', '/doc/IMPORTMXT', {'Argument': c}, 900); import mct_tools; s = midas.status(); x = {k: (v, s.get(k)) for k, v in mct_tools.expected(c).items() if s.get(k) != v}
                if x: raise MidasError('The counts in MIDAS are not those of the file: %s' % x)
                m = os.path.splitext(c)[0]+'.mcb'; midas.call('POST', '/doc/SAVEAS', {'Argument': m}, 900); o['file'] = S_.saved(m)
            if not midas.status()['Element']: raise MidasError('The opened model is empty.')
            if analyse: S_.analyse(o)
            for q in measures: o['values'][q.name] = S_.measure(q)
        except MidasUnknownState: raise
        except MidasError as x: o.update(state='failed', why=str(x)[:600], values={}); return o
        json.dump(o, open(r+'.part', 'w', encoding='utf8')); os.replace(r+'.part', r); return o
    def go():
        keep = S_.set_aside(folder()); O = [one(f) for f in P]; return {'files': len(O), 'failed': sum(o['state'] != 'done' for o in O), 'kept_from_before': sum(bool(o.get('kept_from_before')) for o in O), 'results': O, 'csv': S_.table_out('batch', ['model'], O, measures), 'copy_of_open_model': keep, 'note': 'A copy of the last file is open in MIDAS now.'}
    return busy('batch', 'many files are being calculated', go, 30, ['batch', P, M, analyse])

@tool('midas_compare_results', RO)
def midas_compare_results(first_csv: str, second_csv: str, absolute: Annotated[float, Field(ge=0, description='Differences up to this value are left out, in the unit of the files')], percent: Annotated[float, Field(ge=0, le=100)]) -> str:
    """Compares two result files of midas_results (same table) row by row, for example two revisions of a model: rows beyond both limits, missing rows, largest difference per column."""
    return out(S_.compare(filepath(first_csv, ('.csv',), True), filepath(second_csv, ('.csv',), True), absolute, percent))

@tool('midas_mesh_sensitivity', RO)
def midas_mesh_sensitivity(sizes_and_values: Annotated[list[tuple[Annotated[float, Field(gt=0)], float]], Field(min_length=2, max_length=10, description='[element size, result] of each mesh')]) -> str:
    """Is the mesh fine enough? From the same result with two or more meshes: change, order of convergence, value for an infinitely fine mesh, and whether the value runs away at a singular point. Get the values with midas_parametric_study over the divisions."""
    if len({h for h, _ in sizes_and_values}) < len(sizes_and_values): raise MidasError('Two meshes have the same size.')
    return out(S_.mesh(sizes_and_values))
