"""Tools from what other public projects measured on the running program: known traps, the program's own key lists, result tables, taking loads out, parts of a combination, comparing two .mct files."""
import facts, mct_tools, results, safety, schema, envelope
from core import *
from midas_client import shape
from tools_model import plan
RT = json.load(open(os.path.join(HERE, 'result_tables.json'), encoding='utf8'))

@tool('midas_known_risks', RO)
def midas_known_risks(words: Annotated[str, Field(description='Table or topic, such as "STCT", "delete", "analysis", "load case". Empty = all')] = '') -> str:
    """Known traps of the Civil NX API: what the program really does where the manual is silent or wrong, and what this server does about it. Look here before writing records by hand and when an answer looks odd."""
    return out({'risks': facts.risks(words), 'source': 'Measured on the real program by other public projects in 2026, not by this server. Later versions can differ.'})

@tool('midas_live_schema', RO)
def midas_live_schema(table: str, from_program: Annotated[bool, Field(description='true asks the open Civil NX (GET /info) and stores the answer on this PC; false uses the list that came with this server')] = False) -> str:
    """Keys of a model table as the program itself lists them, with their exact place inside the record, type and allowed values. More exact than the manual page. With from_program=true it also shows what is new or gone in the version on this PC."""
    n = dbname(table); T = 'DB/'+n.upper(); L = schema.live(); old = L['api'].get(T); o = {'table': n, 'from': '%s, read %s' % (L['program'], L['captured'])}
    if from_program:
        d = midas.call('GET', '/info/db/'+n); s = d.get('Argument') or (d.get('schema') or {}).get('Argument') or d; F = schema.flat(s if isinstance(s, dict) else {})
        if not F: raise MidasError('The program gave no key list for %s: %s' % (n, str(d)[:200]))
        if old: o['new_in_this_version'] = [k for k in F if k not in old]; o['gone_in_this_version'] = [k for k in old if k not in F]
        schema.keep_live(T, F, WORK); old = F; o['from'] = 'the open Civil NX'
    if not old: raise MidasError('No key list for %s here. Try from_program=true, or midas_manual_page.' % n)
    W = {'s': 'text', 'n': 'number', 'i': 'whole number', 'b': 'true/false', 'a': 'list', 'o': 'object', '': 'any'}; o['keys'] = {k: W.get(v if isinstance(v, str) else v[0], v)+('' if isinstance(v, str) else ': '+', '.join(map(str, v[1]))) for k, v in old.items()}
    if n.upper() in facts.WEAK: o['warning'] = 'On the real program '+facts.WEAK[n.upper()]
    if n.upper() in facts.SELFNUM: o['numbers'] = 'MIDAS gives new records its own number: the highest one + 1.'
    return out(o)

@tool('midas_result_tables', RO)
def midas_result_tables(words: Annotated[str, Field(description='Such as "cable", "tendon stress", "composite", "plate strain". Empty = names of all')] = '') -> str:
    """Finds the right result table for midas_results by words: name, meaning, columns and extra inputs."""
    q = words.lower().split()
    if not q: return out({'tables': sorted(RT)})
    S = sorted(((-sum(x in (k+' '+v[0]+' '+' '.join(v[1])).lower() for x in q), k) for k, v in RT.items())); return out({'found': [{'table': k, 'meaning': RT[k][0], 'columns': RT[k][1], 'inputs': RT[k][2]} for n, k in S if n][:15] or 'Nothing found. Leave words empty for all names.', 'source': 'Manual pages; 4 of them were compared with the real program by the project midas-nx.'})

@tool('midas_remove_loads', ADD)
def midas_remove_loads(load_cases: Annotated[list[str], Field(min_length=1, max_length=60, description='Static load case names without (ST)')], tables: Annotated[Optional[list[Literal['CNLD', 'BMLD', 'PRES', 'SDSP', 'ETMP', 'NTMP', 'GTMP', 'BTMP', 'BODF']]], Field(description='Empty = all kinds of load')] = None, numbers: Annotated[Optional[str], Field(description='Only these nodes or elements, such as "1to20 25"')] = None) -> str:
    """Takes the loads of some load cases out of the model; the loads of other cases at the same node or element stay. The load case itself stays. Returns a preview with a plan number. Use it before writing new loads into a case that has old ones, so that nothing counts twice."""
    from tools_checks import numlist
    want = {str(x) for x in numlist(numbers)} if numbers else None; p = safety.Plan('Remove loads of '+', '.join(load_cases)[:40]); have = {r.get('NAME') for r in p.have('STLD').values()}; bad = [c for c in load_cases if c not in have]; n = {}
    if bad: raise MidasError('Not in the model: '+', '.join(bad))
    for t in tables or ['CNLD', 'BMLD', 'PRES', 'SDSP', 'ETMP', 'NTMP', 'GTMP', 'BTMP']:
        if t == 'BODF': continue
        for k, r in p.have(t).items():
            L = r.get('ITEMS') or []; keep = [x for x in L if x.get('LCNAME') not in load_cases]
            if len(keep) < len(L) and (want is None or k in want): p.change(t, k, dict(r, ITEMS=keep)); n[t] = n.get(t, 0)+len(L)-len(keep)
    b = [k for k, r in p.have('BODF').items() if r.get('LCNAME') in load_cases] if not want and (not tables or 'BODF' in tables) else []
    if b: p.notes.append('Self weight of these cases (BODF %s) is not removed by the plan: delete it with midas_db_delete if it must go too.' % ', '.join(b))
    p.info['load_lines_removed'] = n; return out(p.save())

@tool('midas_combination_parts', RO)
def midas_combination_parts(combination: str, element: Annotated[int, Field(ge=1)], part: Annotated[Literal['I', '1/4', '2/4', '3/4', 'J'], Field(description='Place along the beam')] = 'I', table: Literal['concrete', 'general', 'steel'] = 'concrete') -> str:
    """Splits one linear combination at one beam section into its load cases: factor, value and share of every case for axial force, shear, torsion and moment, and compares the sum with the value MIDAS gives. Shows which load governs and finds wrong factors. For envelopes use midas_envelopes first; it names the governing combination."""
    T = envelope.tree(midas, {'concrete': 'LCOM-CONC', 'general': 'LCOM-GEN', 'steel': 'LCOM-STEEL'}[table]); own = {'concrete': 'CBC', 'general': 'CB', 'steel': 'CBS'}[table]
    if combination not in T: raise MidasError('No combination "%s". Names: %s' % (combination, ', '.join(list(T)[:30])))
    if T[combination][0]: raise MidasError('"%s" is not a sum (it is an envelope or a combination of absolute values). midas_envelopes shows which of its parts governs.' % combination)
    F = {}
    def go(n, f, seen=()):
        if n in seen: raise MidasError('Combination %s uses itself.' % n)
        for a, c, k in T[n][1]:
            if a.startswith('CB') and c in T and not T[c][0]: go(c, f*k, seen+(n,))
            else: F[a, c] = F.get((a, c), 0)+f*k
    go(combination, 1); C = ['Axial', 'Shear-y', 'Shear-z', 'Torsion', 'Moment-y', 'Moment-z']
    def read(name):
        H, D = results.table(midas, 'BEAMFORCE', [name], [element], last=True); R = [r for r in results.named(H, D, ['Part']+C) if re.split(r'[\[\s]', str(r['Part']).strip().replace('Part', ''))[0] == part]
        if len(R) != 1: raise MidasError('%s: %d rows for element %d, part %s.' % (name, len(R), element, part))
        return [results.num(R[0][c]) or 0 for c in C]
    def work():
        rows = []; lo, hi = [0]*6, [0]*6
        for (a, c), f in F.items():
            V = [read('%s(%s)' % (c, a))] if a in ('ST', 'CS') else (lambda v: [v, [-x for x in v]])(read('%s(RS)' % c)) if a == 'RS' else [read('%s(%s:%s)' % (c, a, s)) for s in ('max', 'min')]; E = [[v*f for v in q] for q in V]; mn, mx = [min(z) for z in zip(*E)], [max(z) for z in zip(*E)]; lo = [x+y for x, y in zip(lo, mn)]; hi = [x+y for x, y in zip(hi, mx)]
            rows.append({'case': c, 'kind': a, 'factor': round(f, 5), 'share': dict(zip(C, [round(x, 3) for x in mx] if len(V) == 1 else [[round(x, 3), round(y, 3)] for x, y in zip(mn, mx)]))})
        for i, c in enumerate(C): s = max(abs(lo[i]), abs(hi[i])); [r.setdefault('percent_of_sum', {}).__setitem__(c, round(100*(r['share'][c] if not isinstance(r['share'][c], list) else max(r['share'][c], key=abs))/s, 1)) for r in rows if s > 1e-6]
        o = {'combination': combination, 'element': element, 'part': part, 'units': 'kN, m', 'rows': rows, 'sum': dict(zip(C, [round(y, 3) if abs(x-y) < 1e-9 else [round(x, 3), round(y, 3)] for x, y in zip(lo, hi)]))}
        try:
            g = all(len({x, y}) == 1 for x, y in zip(lo, hi)); M = [read('%s(%s)' % (combination, own))] if g else [read('%s(%s:%s)' % (combination, own, s)) for s in ('min', 'max')]; m0, m1 = M[0], M[-1]
            bad = [c for i, c in enumerate(C) if abs(m0[i]-lo[i]) > max(.01, .005*abs(lo[i])) or abs(m1[i]-hi[i]) > max(.01, .005*abs(hi[i]))]; o['midas_value'] = dict(zip(C, m1 if g else [[x, y] for x, y in zip(m0, m1)])); o['agrees_with_midas'] = not bad
            if bad: o['WARNING'] = 'The sum is not the value of MIDAS for: '+', '.join(bad)
        except MidasError as e: o['agrees_with_midas'] = 'not compared: %s' % e
        return o
    return busy('combination parts', 'a combination is being split', work, 40)

@tool('midas_mct_compare', RO)
def midas_mct_compare(first: str, second: str, examples: Annotated[int, Field(ge=1, le=50)] = 8) -> str:
    """Compares two .mct files by meaning, without MIDAS: per command the lines that are new, gone or changed. Order, blanks, comments and the way of writing a number do not count. For two revisions of one model, or a file before and after it went through MIDAS."""
    return out(mct_tools.compare(filepath(first, ('.mct',), True), filepath(second, ('.mct',), True), examples))
