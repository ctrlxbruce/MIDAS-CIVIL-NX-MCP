"""Tools: model check before the analysis, load totals, result check, plates, envelopes, file check."""
import csv
import checks, envelope, mct_shear, mct_tools, plates, safety
from core import *

Numbers = Annotated[Optional[str], Field(description='Node or element numbers, such as "1to20 35 40to50". Empty = all', max_length=2000)]
def numlist(s):
    if not s: return None
    o = []
    for p in re.split(r'[\s,]+', s.strip()):
        g = re.fullmatch(r'(\d+)(?:to(\d+))?(?:by(\d+))?', p)
        if not g: raise MidasError('Numbers must look like "1to20 35 40to50by2"')
        o += range(int(g[1]), int(g[2] or g[1])+1, int(g[3] or 1))
    if len(o) > 200000: raise MidasError('Too many numbers')
    return sorted(set(o))
def table_file(name, H, R):
    """All rows as CSV in the work folder. Text that Excel could read as a formula stays text."""
    os.makedirs(WORK, exist_ok=True); f = os.path.join(WORK, '%s_%s.csv' % (name, stamp())); s = lambda x: "'"+x if isinstance(x, str) and x[:1] in '=+-@' else round(x, 6) if isinstance(x, float) else x
    with open(f, 'w', newline='', encoding='utf-8-sig') as g: w = csv.writer(g); w.writerow(H); w.writerows([s(x) for x in r] for r in R)
    return f
def state():
    try: return safety.results_state()
    except MidasUnknownState: raise
    except MidasError as e: return {'state': 'not known', 'why': str(e)}

@tool('midas_preflight', RO)
def midas_preflight() -> str:
    """Checks the open model before an analysis: units, missing materials, sections or nodes, double nodes and elements, parts that are not held (movement of rigid bodies), rigid link conflicts, releases, plates, loads on missing cases, double self weight, construction stages. Run it before every analysis; errors must be solved first."""
    return busy('preflight', 'the model is being checked', lambda: checks.preflight(checks.Model()), 40)

@tool('midas_mesh_quality', RO)
def midas_mesh_quality(numbers: Annotated[Optional[str], Field(description='Plate numbers such as "1to200". Empty = all')] = None, max_aspect: Annotated[float, Field(gt=1, le=50)] = 4, min_angle: Annotated[float, Field(ge=1, lt=90)] = 40, max_angle: Annotated[float, Field(gt=90, lt=180)] = 140, max_warp_degrees: Annotated[float, Field(gt=0, le=90)] = 5) -> str:
    """Quality of the plate mesh: shape, corner angles, warping, opposite normals, turned local axes, sudden change of size, places where the mesh is not joined."""
    return busy('mesh quality', 'the mesh is being checked', lambda: checks.mesh(checks.Model(), max_aspect, (min_angle, max_angle), max_warp_degrees, only=set(numlist(numbers)) if numbers else None), 40)

@tool('midas_load_validation', RO)
def midas_load_validation(load_cases: Annotated[Optional[list[str]], Field(description='Names without type, such as ["Self Weight", "SIDL"]. Empty = all')] = None, expected_total: Annotated[Optional[dict[str, float]], Field(description='Total vertical load from a hand calculation, downward negative, in the units of the model: {"SIDL": -540}')] = None) -> str:
    """Adds up all loads of every static case from the model data: force, moment about the origin, place of the resultant. Finds double self weight and empty cases, and compares with hand totals. Works before the analysis."""
    def go():
        M = checks.Model(); L = checks.loads(M, load_cases); u = next(iter(M['UNIT'].values()), {}); o = []; names = {r.get('NAME') for r in M['STLD'].values()}
        for n in load_cases or []:
            if n not in names: raise MidasError('Load case "%s" is not in the model. Names: %s' % (n, ', '.join(map(str, names))))
        for n in sorted(names if not load_cases else load_cases, key=str):
            q = L.get(n)
            if not q: o.append({'case': n, 'loads': 'none'}); continue
            f, mo = q['F'], q['M']; r = {'case': n, 'FX_FY_FZ': checks.r3(f), 'moment_about_origin': checks.r3(mo), 'kinds': dict(q['kinds'])}
            if abs(f[2]) > 1e-9: r['vertical_load_acts_at_X_Y'] = checks.r3([-mo[1]/f[2], mo[0]/f[2]])
            if q['left_out']: r['NOT_IN_THE_TOTAL'] = dict(q['left_out'])
            if expected_total and n in expected_total: e = expected_total[n]; d = f[2]-e; r['expected_FZ'] = e; r['difference_percent'] = round(100*d/abs(e), 2) if e else None; r['result'] = 'agrees' if abs(d) <= .01*max(abs(e), 1e-9) else 'DOES NOT AGREE'
            o.append(r)
        sw = [r.get('LCNAME') for r in M['BODF'].values()]
        return {'unit': '%s, %s' % (u.get('FORCE'), u.get('DIST')), 'cases': o, 'self_weight_in': sw, 'warnings': (['Self weight is in more than one place: '+', '.join(map(str, sw))] if len(sw) > 1 else [])+[x for x in checks.preflight(M)['errors'] if 'twice' in x or 'times' in x]}
    return busy('load validation', 'loads are being added up', go, 40)

@tool('midas_result_qa', RO)
def midas_result_qa(load_cases: Annotated[list[str], Field(min_length=1, max_length=40, description='With type, such as "Self Weight(ST)", "LL(MV:max)"')], tables: Annotated[list[Literal['REACTIONG', 'DISPLACEMENTG', 'BEAMFORCE', 'PLATEFORCEUL']], Field(min_length=1)] = ['REACTIONG', 'DISPLACEMENTG', 'BEAMFORCE', 'PLATEFORCEUL']) -> str:
    """Checks results before anyone uses them: every case and every number is there, all values are finite, units are right, static cases are in balance (loads against reactions, forces and moments), displacements are possible, and the results belong to the model that is open now."""
    def go():
        o = checks.qa(checks.Model(), load_cases, tables); s = state(); o['results_and_model'] = s
        if s['state'].startswith('OLD'): o['errors'].insert(0, 'The model was changed after the analysis (%s). These results are old.' % ', '.join(s['changed_tables']))
        return dict({'usable': not o['errors']}, **o)
    return busy('result check', 'results are being checked', go, 40)

@tool('midas_plate_results', RO)
def midas_plate_results(uls_cases: Annotated[Optional[list[str]], Field(description='With type, such as "ULS-1(CBC)", "ULS-ENV(CBC:max)". Empty: strength combinations of the model')] = None, sls_cases: Annotated[Optional[list[str]], Field(description='Empty: service combinations of the model')] = None, other_cases: Annotated[Optional[list[str]], Field(description='Single cases, such as "Self Weight(ST)"')] = None,
                        numbers: Annotated[Optional[str], Field(description='Plate numbers such as "1to200". Empty = all')] = None, structure_group: Annotated[Optional[str], Field(description='Only plates of this group')] = None, position: Literal['both', 'centre', 'nodes'] = 'both', average_at_nodes: bool = False, stresses: bool = True) -> str:
    """Plate and slab results: Fxx, Fyy, Fxy, Mxx, Myy, Mxy, Vxx, Vyy per metre width in local axes, principal values, Wood-Armer reinforcement moments, top and bottom stresses in MPa, and the governing load, element, node and place for ULS and SLS apart. All rows go to a CSV file."""
    n = numlist(numbers)
    def go():
        S = {'ULS': uls_cases, 'SLS': sls_cases, 'single': other_cases}; g = None
        if not any(S.values()):
            g = plates.groups(midas); S = g
            if not any(S.values()): raise MidasError('The model has no combinations. Name the cases, such as other_cases=["Self Weight(ST)"].')
        M = checks.Model(); ids = n
        if structure_group:
            q = next((r for r in M['GRUP'].values() if r.get('NAME') == structure_group), None)
            if not q: raise MidasError('Structure group "%s" is not in the model.' % structure_group)
            e = {int(x) for x in q.get('E_LIST') or [] if M.E.get(int(x), {}).get('TYPE') == 'PLATE'}; ids = sorted(e & set(n) if n else e)
            if not ids: raise MidasError('The group has no plates.')
        S = {k: v for k, v in S.items() if v}
        if sum(map(len, S.values())) > 80: raise MidasError('%d combinations are too many at once. Name the envelopes or some of them.' % sum(map(len, S.values())))
        o, R = plates.run(midas, S, ids, position, average_at_nodes, stresses, M); K = ['set', 'load', 'element', 'at']+plates.SHOW+['angle']; o['csv'] = table_file('plates', K, [[r[k] for k in K] for r in R]); o['results_and_model'] = state()['state']; return o
    return busy('plate results', 'plate results are being read', go, 40)

@tool('midas_envelopes', RO)
def midas_envelopes(kind: Literal['beam', 'plate', 'reaction', 'displacement'] = 'beam', combinations: Annotated[Optional[list[str]], Field(max_length=60, description='Names without type. Empty = envelope combinations of the table')] = None, table: Literal['concrete', 'general', 'steel'] = 'concrete', components: Annotated[Optional[list[str]], Field(description='Such as ["Moment-y", "Shear-z"], ["Mxx"], ["FZ"]. Empty = all')] = None,
                    numbers: Annotated[Optional[str], Field(description='Elements or nodes, such as "1to20"')] = None, compare_with_midas: Annotated[bool, Field(description='Also reads the combination results of MIDAS and compares them')] = True) -> str:
    """Works out envelopes again from the single load cases: also combinations inside combinations, with signs. Tells for every maximum and minimum which cases and factors govern, where, and which other forces act at the same time. Finds combinations that go in a circle. A second, independent check of the MIDAS envelopes."""
    n = numlist(numbers); t = {'concrete': 'LCOM-CONC', 'general': 'LCOM-GEN', 'steel': 'LCOM-STEEL'}[table]
    def go():
        o, R = envelope.run(midas, t, combinations, kind, components, n, compare_with_midas); C = envelope.KIND[kind][4]; f = table_file('envelope_'+kind, ['combination', 'component', 'side', 'number', 'position', 'value', 'governing']+['same time '+c for c in C], [[r['combination'], r['component'], r['side'], r['number'], r['position'], r['value'], envelope.say(r['governing'])]+[(r['at_the_same_time'] or {}).get(c, '') for c in C] for r in R])
        o.update(csv=f, unit='kN, m', note='at_the_same_time is empty where it cannot be known (response spectrum, SRSS, or MIDAS gave no "by max value" table). Then combine the extremes on the safe side.', results_and_model=state()['state']); return o
    return busy('envelopes', 'envelopes are being worked out', go, 40)

@tool('midas_combination_coverage', RO)
def midas_combination_coverage(table: Literal['concrete', 'general', 'steel'] = 'concrete') -> str:
    """Which load cases of the open model are in the combinations and which are in none, combinations that go in a circle, names that do not exist, and whether there is real traffic load (moving load) at all."""
    return out(envelope.coverage(midas, {'concrete': 'LCOM-CONC', 'general': 'LCOM-GEN', 'steel': 'LCOM-STEEL'}[table]))

@tool('midas_mct_inventory', RO)
def midas_mct_inventory(path: str) -> str:
    """Looks into an .mct file without MIDAS: fingerprint, units, numbers of nodes and elements, load cases, stages, tendons, and plain mistakes such as double numbers, missing nodes or a file that was cut off."""
    return out(checks.inventory(filepath(path, ('.mct',), True)))

Kerbs = Annotated[list[float], Field(min_length=2, max_length=2, description='y of the two faces of the carriageway in m, in the axes of the model, such as [-0.95, 6.55]')]
Bars = Annotated[list[float], Field(min_length=3, max_length=3, description='[legs, bar diameter mm, spacing mm], such as [2, 16, 75]')]
def deck_text(p): return open(p, encoding='cp1252', errors='replace', newline='').read()
def stage_only(d):
    n = mct_shear.missing_dead(d); return ['These loads are of the type Construction Stage Load, so the static combinations do not hold them and the design shear is too small: %s. Not changed here.' % ', '.join(n)] if n else []
@tool('midas_mct_shear_check', RO)
def midas_mct_shear_check(path: str, carriageway: Annotated[Optional[list[float]], Field(min_length=2, max_length=2, description='y of the two kerb faces in m. Empty = lane positions are not checked')] = None) -> str:
    """Finds, without MIDAS, input faults that make a composite PSC I-girder deck fail in shear: impact entered as 1.26, lanes too near the kerb, special vehicle with the wrong factor or impact, web taper that starts again, stirrups missing, too few near the ends or impossible to build, weak slab joint, old design code."""
    try: d = mct_shear.Deck(deck_text(filepath(path, ('.mct',), True))); F = mct_shear.check(d, sorted(carriageway) if carriageway else None)
    except (ValueError, KeyError, IndexError) as e: raise MidasError('The file could not be checked: %s' % e)
    return out({'faults': F, 'number_of_faults': len(F), 'girders': len(d.G), 'bearing_span_m': round(d.span, 3), 'warnings': stage_only(d), 'note': 'This looks at the input only. It works out no shear force or resistance.'})

@tool('midas_mct_shear_correct', ADD)
def midas_mct_shear_correct(path: str, save_as: Annotated[str, Field(description='Full path of a new .mct file')], carriageway: Kerbs, end_stirrups: Bars, middle_stirrups: Bars, end_dowels: Bars, middle_dowels: Bars) -> str:
    """Writes a corrected copy of a composite PSC I-girder .mct: impact, lane places, special vehicle combinations, one straight web taper, the same real stirrups in every table, slab joint steel with rough surface, IRC:112-2020. The first file stays as it is. Work out the steel first (irc_shear, irc_interface_shear) and let the user approve it; "end" covers the end blocks and tapers, "dowels" are extra bars across the slab joint."""
    p = filepath(path, ('.mct',), True); q = filepath(save_as, ('.mct',), False)
    if os.path.exists(q): raise MidasError('The file is there already, take another name: '+q)
    for b in (end_stirrups, middle_stirrups, end_dowels, middle_dowels):
        if not (2 <= b[0] <= 6 and b[0] == int(b[0]) and 8 <= b[1] <= 25 and 60 <= b[2] <= 300): raise MidasError('Not a usual stirrup or dowel: %s. Legs 2 to 6, bar 8 to 25 mm, spacing 60 to 300 mm.' % b)
    a = sorted(carriageway)
    if a[1]-a[0] < 5.3: raise MidasError('This tool needs a carriageway of 5.3 m or more')
    try: t, r = mct_shear.correct(deck_text(p), a, end_stirrups, middle_stirrups, end_dowels, middle_dowels); r['warnings'] = stage_only(mct_shear.Deck(t))
    except (ValueError, KeyError, IndexError) as e: raise MidasError('Nothing was written: %s' % e)
    b0, b1 = mct_tools.mistakes(deck_text(p)), mct_tools.mistakes(t); bad = [x for x in b1 if x not in b0]
    if bad: raise MidasError('Nothing was written, the new file would hold a mistake: '+'; '.join(bad))
    open(q, 'x', encoding='cp1252', errors='replace', newline='').write(t.replace('\n', '\r\n')); r.update(path=q, note='Not yet run in MIDAS. Import it, run the analysis and the PSC design, and look at V_Rd,s, V_Rd,max and the slab joint.'); return out(r)
