"""First test on the PC with Civil NX. Step A: 10 m beam with a known answer. Step B: a 20 m beam made by the new generator tools, compared with the hand moment. Step P: the other generators, each on a new model; an error there is written down and the test goes on, so that one run shows everything. Step C: makes the 30 m PSC reference model, imports it into an EMPTY model, analyses it and reads the reactions. Step D: pictures. Every answer is kept in work\\live_test_*.json (no key in it)."""
import json, os, sys, time
import server as s
from mcp.server.mcpserver.exceptions import ToolError
log = {}; os.makedirs(s.WORK, exist_ok=True); F = os.path.join(s.WORK, 'live_test_%s.json' % time.strftime('%Y%m%d-%H%M%S'))
def do(name, f, /, *a, fatal=True, **k):
    print('\n--- '+name, flush=True)
    try: r = json.loads(f(*a, **k))
    except ToolError as e:
        log[name] = 'ERROR '+str(e); save()
        if not fatal: print('  FAILED: %s' % e); return None
        print('STOPPED: %s\nAnswers kept in %s' % (e, F)); sys.exit(1)
    while r.get('state') == 'running': print('  running, %d s' % r['seconds'], flush=True); r = json.loads(s.midas_job_status(r['job_id'], 45))
    log[name] = r; save()
    if r.get('state') == 'failed' and not fatal: print('  FAILED: %s' % r.get('message')); return None
    if r.get('state') in ('failed', 'unknown'): print('STOPPED: %s\nAnswers kept in %s' % (r.get('message'), F)); sys.exit(1)
    return r.get('result', r) if 'state' in r else r
def save(): json.dump(log, open(F, 'w', encoding='utf8'), ensure_ascii=False, indent=1)
def generators():
    """20 m x 0.5 x 1.0 m concrete beam, 25 kN/m3: 12.5 kN/m, moment 625 kNm, volume 10 m3"""
    import study, tools_study as T, tools_safety as Y
    beam = {'version': '1.0', 'name': 'B', 'kind': 'beam', 'spans': [20], 'divisions': 10, 'continuous': True, 'bearings': {'kind': 'pot_or_spherical', 'height': .3, 'vertical': 1e7}, 'section': {'shape': 'rectangle', 'name': 'R', 'depth': 1.0, 'width': .5}, 'material': {'kind': 'concrete', 'grade': 'M45'}}
    r = do('B generator tools', T.midas_regression_test, 'record', name='live_'+time.strftime('%Y%m%d-%H%M%S'), recipe=[study.Step(tool='midas_bridge_generator', input={'bridge_input': beam})], measures=[study.Measure(name='moment', of='moment', cases=['B Self weight(ST)']), study.Measure(name='volume', of='concrete_volume')], hand_values={'moment': 625, 'volume': 10}, confirm=True, fatal=False)
    if r is None: return None
    print('  20 m beam: moment %.2f kNm (hand 625), volume %.3f m3 (hand 10)' % (r['values']['moment'], r['values']['volume'])); return r
def names(tag=''):
    """How this MIDAS answers right, wrong and half names of load cases at one support. Reads only; nothing here stops the test."""
    import results; from midas_client import MidasError, shape
    m = s.midas; k = results.Cases(m); T = {}; node = int(next(iter(m.table('CONS') or m.table('NODE')))); f = lambda t: [r for r in k.rows(t)]
    ask = [n+'(ST)' for n in [r.get('NAME') for r in f('STLD')][:1]]; ask = [ask, ask+['no such case(ST)']] if ask else []
    for r in f('MVLDid')[:1]: ask += [[r['LCNAME']+x] for x in ('(MV)', '(MV:max)', '(MV:min)', '(MV:all)')]
    for c, t in results.COMB.items():
        for two in (False, True):
            r = next((r for r in f(t) if k.two(r.get('NAME'), c) is two), None); ask += [['%s(%s%s)' % (r['NAME'], c, x)] for x in ('', ':max', ':min', ':all')] if r else []
    if k.staged(): ask.append(['Summation(CS)'])
    for q in ask:
        for cs in ((None, True, False) if k.staged() else (None,)):
            a = {'TABLE_NAME': 'T', 'TABLE_TYPE': 'REACTIONG', 'UNIT': {'FORCE': 'kN', 'DIST': 'm'}, 'STYLES': {'FORMAT': 'Fixed', 'PLACE': 3}, 'NODE_ELEMS': {'KEYS': [node]}, 'LOAD_CASE_NAMES': q}; a.update({} if cs is None else {'OPT_CS': cs})
            try: t = shape(m.call('POST', '/post/TABLE', {'Argument': a}, 300)) or {}; H = t.get('HEAD') or []; i = results.loadcol(H); v = sorted({str(r[i]) for r in t.get('DATA') or []}) if i is not None else 'no rows'
            except MidasError as e: v = 'ERROR '+str(e)[:200]
            T['%s, OPT_CS %s' % (' + '.join(q), 'left out' if cs is None else cs)] = v; print('  %-60s -> %s' % (list(T)[-1], v), flush=True)
    log['names of load cases'+tag] = T; save(); return T

M45 = {'kind': 'concrete', 'grade': 'M45'}; M40 = {'kind': 'concrete', 'grade': 'M40'}; POT = {'kind': 'pot_or_spherical', 'height': .3, 'vertical': 1e7}; R = {'shape': 'rectangle', 'name': 'R', 'depth': 1.0, 'width': .5}
G18 = {'shape': 'i_girder', 'name': 'PSC18', 'depth': 1.8, 'top_width': .8, 'top_thickness': .15, 'top_haunch': .1, 'web': .3, 'bottom_haunch': .2, 'bottom_width': .7, 'bottom_thickness': .25}
BOX = {'shape': 'box_girder', 'name': 'BX', 'depth': 3, 'top_width': 12.14, 'box_width_top': 6.92, 'box_width_bottom': 4.92, 'top_slab': .25, 'cantilever_tip': .2, 'cantilever_root': .45, 'web': .45, 'bottom_slab': .2}
STEM = {'shape': 'i_girder', 'name': 'TB', 'depth': 1.63, 'top_width': .3, 'top_thickness': .1, 'top_haunch': 0, 'web': .3, 'bottom_haunch': 0, 'bottom_width': .3, 'bottom_thickness': .1}
def grid(): return {'version': '1.0', 'name': 'B1', 'kind': 'grillage', 'spans': [24], 'divisions': 6, 'continuous': False, 'bearings': POT, 'girders': {'number': 3, 'spacing': 2.8, 'section': STEM, 'material': M40}, 'deck': {'width': 8.4, 'thickness': .22, 'material': M40, 'weight_in_girder_section': False}, 'diaphragms': {'at': [0, .5, 1], 'section': {'shape': 'rectangle', 'name': 'Dia', 'depth': 1.4, 'width': .3}, 'material': M40}}        # RCC T-beam; PSC I-girder decks come from psc_make_mct only
def deck(kind, G, half, L, steel=False, cross=None):
    """Superimposed, moving, braking and temperature load and the combinations for one bridge"""
    return [('midas_superimposed_load', {'girder_groups': G, 'wearing_coat': [{'name': 'Wearing coat', 'from_offset': half, 'to_offset': -half, 'thickness': .065, 'unit_weight': 22}], 'other': [{'name': 'Crash barrier', 'from_offset': s*(half+.28), 'line': 7.69} for s in (1, -1)]}), 'analyse',
            ('midas_moving_load', {'traffic': dict({'girder_groups': G, 'left_kerb': half, 'right_kerb': -half, 'impact_span': L, 'steel': steel}, **({'cross_beam_group': cross} if cross else {}))}), ('midas_braking_load', {'girder_groups': G, 'carriageway': 2*half, 'road_height': .9}), ('midas_temperature_load', {'uniform': {'max_shade': 45, 'min_shade': 5, 'metal': steel}}), 'analyse', ('midas_irc_combinations', {'confirm': True})]
def tbeam(L):
    D = round(L/13, 2); return {'version': '1.0', 'name': 'T', 'kind': 'grillage', 'spans': [L], 'divisions': 8, 'continuous': False, 'bearings': POT, 'girders': {'number': 3, 'spacing': 3.0, 'section': {'shape': 'i_girder', 'name': 'TB', 'depth': D-.22, 'top_width': .3, 'top_thickness': .1, 'top_haunch': 0, 'web': .3, 'bottom_haunch': 0, 'bottom_width': .3, 'bottom_thickness': .1, 'slab_width': 2.8, 'slab_thickness': .22}, 'material': M40}, 'deck': {'width': 8.4, 'thickness': .22, 'material': M40, 'weight_in_girder_section': True}}
def truss():
    I = lambda n, d, b, f, w: {'section': {'shape': 'steel_i', 'name': n, 'depth': d, 'top_width': b, 'top_thickness': f, 'web': w, 'bottom_width': b, 'bottom_thickness': f}, 'material': {'kind': 'steel', 'grade': 'E350'}}; c = I('CH', .4, .4, .02, .012); d = I('DG', .3, .25, .012, .01); s = I('BR', .15, .15, .01, .008)
    return {'kind': 'truss', 'name': 'S', 'span': 30, 'panels': 6, 'width': 5.5, 'height': 6, 'pattern': 'warren_with_verticals', 'joints': 'rigid', 'bottom_chord': c, 'top_chord': c, 'end_posts': c, 'diagonals': d, 'verticals': d, 'cross_beam': I('XB', .7, .3, .02, .012), 'stringers': I('SR', .4, .2, .012, .008), 'stringer_offsets': [-1.8, -.6, .6, 1.8], 'deck_bracing': s, 'top_struts': s, 'top_bracing': s, 'bearings': POT}
def scenarios():
    G3 = ['B1 G%d' % i for i in range(1, 4)]; W = {'B1 Self weight': 1, 'B1 Slab': 1, 'Wearing coat': 1}; day = lambda *a: {x: 14 for x in a}
    return {
     'frequency': [('midas_bridge_generator', {'bridge_input': {'version': '1.0', 'name': 'B', 'kind': 'beam', 'spans': [20], 'divisions': 10, 'continuous': True, 'bearings': POT, 'section': R, 'material': M45}}), ('midas_eigenvalue', {'modes': 10, 'mass_cases': {'B Self weight': 1}}), 'analyse', ('midas_analysis_results', {'kind': 'eigenvalue', 'check_case': 'B Self weight'})],
     'loads': [('midas_bridge_generator', {'bridge_input': grid()}), ('midas_superimposed_load', {'girder_groups': G3, 'wearing_coat': [{'name': 'Wearing coat', 'from_offset': 3.75, 'to_offset': -3.75, 'thickness': .065, 'unit_weight': 22}], 'other': [{'name': 'Crash barrier', 'from_offset': 4.2, 'to_offset': 3.75, 'line': 7.5}, {'name': 'Crash barrier', 'from_offset': -3.75, 'to_offset': -4.2, 'line': 7.5}]}), 'analyse', ('midas_braking_load', {'girder_groups': G3, 'carriageway': 7.5, 'road_height': .9}), 'analyse', ('midas_wind_load', {'wind': {'girder_groups': G3, 'basic_speed': 39, 'terrain': 'TC2', 'height': 12, 'hills': False, 'kind': 'beams_or_boxes', 'deck_width': 8.4, 'exposed_depth': 3.1, 'depth': 2.0, 'clear_gap': 1.3, 'centroid_height': .5, 'road_height': .9, 'with_live_load': True, 'bridge_span': 24}}), 'analyse', ('midas_seismic_load', {'seismic': {'zone': 'V', 'importance': 1.2, 'soil': 'medium', 'damping': 5, 'method': 'static_coefficient', 'mass_cases': W}}), 'analyse', ('midas_irc_combinations', {'confirm': True}), 'analyse', 'names'],
     'temperature': [('midas_bridge_generator', {'bridge_input': grid()}), ('midas_temperature_load', {'uniform': {'max_shade': 45, 'min_shade': 5, 'metal': False}}), 'analyse', ('midas_temperature_load', {'gradient_groups': G3}), 'analyse', 'uplift'],
     'moving load': [('midas_bridge_generator', {'bridge_input': grid()}), ('midas_moving_load', {'traffic': {'girder_groups': G3, 'left_kerb': 3.75, 'right_kerb': -3.75, 'impact_span': 24, 'steel': False, 'cross_beam_group': 'B1 Strips'}}), 'analyse', 'names', ('midas_analysis_results', {'kind': 'moving_load'})],
     'stages': [('midas_bridge_generator', {'bridge_input': {'version': '1.0', 'name': 'B1', 'kind': 'beam', 'spans': [20], 'divisions': 10, 'continuous': True, 'bearings': POT, 'section': dict(R, depth=1.4), 'material': M45}}), ('midas_time_dependent', {'materials': [{'material': 'M45', 'grade': 45, 'humidity': 60, 'notional_size': .3, 'shrinkage_start': 3, 'cement': 'normal'}]}),
      ('midas_tendon_generator', {'property': {'name': '12T15', 'material': {'kind': 'strand', 'grade': '1860'}, 'strands': 12, 'strand_area': 140, 'duct': 90, 'strength': 1860, 'proof': 1670, 'friction': .17, 'wobble': .002, 'slip': 6, 'low_relaxation': True}, 'parabolas': [{'name': 'B1-C1', 'group': 'B1 Deck', 'end_z': 0, 'middle_z': -.5, 'stressed_at': 'both', 'stress': 1395}]}),
      ('midas_construction_stage', {'stages': [{'name': 'CS1', 'days': 14, 'elements': day('B1 Deck'), 'supports': ['Bearings'], 'loads': ['Prestress']}, {'name': 'CS2', 'days': 10000}], 'creep_and_shrinkage': True}), 'analyse', 'names', ('midas_analysis_results', {'kind': 'construction_stage'}), ('midas_analysis_results', {'kind': 'prestress_losses'})],
     **{'PSC I-girder %d m (loads, stages and combinations of the reference model)' % L: [('psc_make_mct', {'span': L}), 'analyse', 'names'] for L in (25, 40)},
     'RCC T-beam 24 m': [('midas_bridge_generator', {'bridge_input': tbeam(24)})]+deck('T', ['T G1', 'T G2', 'T G3'], 3.75, 24, cross='T Strips'),
     'box girder 40 m': [('midas_bridge_generator', {'bridge_input': {'version': '1.0', 'name': 'X', 'kind': 'box', 'spans': [40], 'divisions': 20, 'continuous': False, 'bearings': POT, 'section': BOX, 'material': M45, 'bearing_offsets': [2, -2], 'soffit': 1.7}})]+deck('X', ['X Deck'], 5.5, 40),
     'steel truss 30 m': [('midas_truss_generator', {'truss': truss()})]+deck('S', ['S Stringer %d' % i for i in (1, 2, 3, 4)], 2.125, 30, True, 'S Cross beams'),
     'sections': [('midas_material_library', {'materials': [M45, {'kind': 'steel', 'grade': 'E350'}, {'kind': 'strand', 'grade': '1860'}]}), ('midas_section_generator', {'sections': [G18, BOX, R, {'shape': 'steel_i', 'name': 'S1', 'depth': 1.0, 'top_width': .4, 'top_thickness': .02, 'web': .012, 'bottom_width': .4, 'bottom_thickness': .02}, {'shape': 'pipe', 'name': 'P1', 'diameter': .6, 'thickness': .01}, {'shape': 'circle', 'name': 'D1', 'diameter': 1.2}, {'shape': 'steel_composite_i', 'name': 'C1', 'web_height': 1.2, 'web': .012, 'top_width': .4, 'top_thickness': .02, 'bottom_width': .5, 'bottom_thickness': .03, 'slab_width': 3, 'slab_thickness': .22, 'concrete_E': 33000}, {'shape': 'super_t', 'name': 'T3', 'type': 'T3'}]}),
      ('midas_auto_mesh', {'corners': [[0, 0, 0], [6, 0, 0], [6, 4, 0], [0, 4, 0]], 'first_side': 6, 'second_side': 4, 'thickness': .3, 'material': 'M45', 'name': 'Plate'})]}
def bridge_psc(x): return not isinstance(x, str) and (x[0] == 'midas_psc_deck_generator' or 'psc_other_layout' in json.dumps(x[1]))          # must never be in the scenarios
def probe():
    """Every scenario on a new model. Writes down what MIDAS keeps differently, or refuses. Returns {scenario: {step: outcome}}"""
    import study, safety; from midas_client import MidasError, MidasUnknownState
    A = {}; log['P generators'] = A; d = os.path.join(s.WORK, 'studies'); os.makedirs(d, exist_ok=True)
    for name, S in scenarios().items():
        o = A[name] = {}; print('\n--- P '+name, flush=True)
        try: study.set_aside(d); study.build([], os.path.join(d, 'live_%s_%s.mcb' % (name, time.strftime('%Y%m%d-%H%M%S'))))
        except MidasUnknownState as e: o['new model'] = 'ERROR (state unknown, stopped) '+str(e); save(); print('  '+o['new model']); return A
        except MidasError as e: o['new model'] = 'ERROR '+str(e); save(); print('  '+o['new model']); continue
        for i, x in enumerate(S, 1):
            n = '%d %s' % (i, x if isinstance(x, str) else x[0]+(' '+x[1]['kind'] if 'kind' in x[1] else ''))
            try:
                if x == 'analyse': r = {}; study.analyse(r, True); v = dict(r, state='analysed')
                elif x == 'uplift': v = uplift()
                elif x == 'names': v = {'state': 'see "names of load cases, %s"' % name}; names(', '+name)
                else:
                    f, a = study.typed(*x); v = json.loads(f(**a))
                    while v.get('state') == 'running': v = json.loads(s.midas_job_status(v['job_id'], 45))
                    if v.get('state') in ('failed', 'unknown'): raise (MidasUnknownState if v['state'] == 'unknown' else MidasError)(str(v.get('message')))
                    if x[0] == 'psc_make_mct':                 # the file goes into the new model
                        g = v['result']; i_ = json.loads(s.midas_import_mct(g['path'], confirm=True)); same = i_['result'].startswith('counts agree'); v = {'state': 'written, read back the same' if same else 'DIFFERENT', 'file': g['path'], 'report': g['report']}; v.update({} if same else {'differences': i_['counts']})
                    if v.get('plan_id'):
                        w = v.get('warnings') or []; q = safety.apply(v['plan_id'], False); bad = {t: z['differences'] for t, z in q['tables'].items() if 'differences' in z}; v = {'state': 'DIFFERENT' if bad else 'written, read back the same', 'warnings': w}
                        if bad: v.update(differences=bad, model_has={t: dict(list(s.midas.table(safety.CASE.get(t.split()[0], t.split()[0])).items())[:2]) for t in bad})
            except MidasUnknownState as e: o[n] = 'ERROR (state unknown, stopped) '+str(e); save(); print('  %-44s %s' % (n, o[n][:300]), flush=True); return A
            except (MidasError, ToolError, ValueError, KeyError, TypeError, IndexError, StopIteration) as e: v = 'ERROR '+str(e)
            if isinstance(v, str) and x == 'analyse' and name == 'temperature' and i > 3 and 'nalysis failed' in v: o[n] = v; save(); why(o)
            o[n] = v; save(); print('  %-44s %s' % (n, v[:300] if isinstance(v, str) else v.get('state') if v.get('state') != 'DIFFERENT' else 'DIFFERENT %s' % str(v['differences'])[:300]), flush=True)
    return A
def uplift():
    """Does the gradient bend the simple span as the hand formula says: curvature x L2 / 8, up for heating?"""
    import checks, loads, results
    M = checks.Model(s.midas); g = next(r for r in M['GRUP'].values() if r['NAME'] == 'B1 G1'); e = str(g['E_LIST'][0]); q = M['SECT'][str(M.E[int(e)]['SECT'])]['SECT_BEFORE']['SECT_I']; a = M['MATL'][str(M.E[int(e)]['MATL'])]['PARAM'][0].get('THERMAL') or 1.2e-5
    R = [(w, [(float(p['X']), float(p['Y'])) for p in P['VERTEX']]) for w, k in ((1, 'OUTER_POLYGON'), (-1, 'INNER_POLYGON')) for P in q.get(k) or []]; N = sorted({n for i in g['E_LIST'] for n in M.nodes(M.E[int(i)])}, key=lambda n: M.X[n][0]); L = M.X[N[-1]][0]-M.X[N[0]][0]; mid = min(N, key=lambda n: abs(M.X[n][0]-M.X[N[0]][0]-L/2)); o = {}
    for x in M['BTMP'][e]['ITEMS']:
        H, D = results.table(s.midas, 'DISPLACEMENTG', [x['LCNAME']+'(ST)']); U = {int(results.num(r['Node'])): results.num(r['DZ']) for r in results.named(H, D, ['Node', 'DZ']) if results.num(r['Node']) is not None}
        o[x['LCNAME']] = {'hand_mm': round(float(loads.curvature(R, x['vSECTTMP'], a)*L*L/8*1000), 3), 'midas_mm': round((U[mid]-(U[N[0]]+U[N[-1]])/2)*1000, 3)}
    return {'state': 'agrees with the hand formula' if o and all(abs(v['midas_mm']-v['hand_mm']) <= .05*abs(v['hand_mm'])+.01 for v in o.values()) else 'DIFFERENT', 'differences': o}
def why(o):
    """The gradient stopped MIDAS: which form does it take? Changes only the gradient of the test model."""
    import study, safety; from midas_client import MidasError, MidasUnknownState
    m = s.midas; full = m.table('BTMP'); one = lambda r, f: {'ITEMS': [dict(x, vSECTTMP=f(x['vSECTTMP']), NUM=len(f(x['vSECTTMP']))) for x in r['ITEMS']]}
    V = [('no gradient', lambda q: []), ('PSC form, own widths', lambda q: [dict(x, REF=0, OPT_B=1, OPT_H1=3, OPT_H2=3) for x in q]), ('from the centroid', lambda q: q), ('first strip only', lambda q: q[:1]), ('first strip, width from the section', lambda q: [dict(q[0], REF=0, OPT_B=0, VAL_B=0, OPT_H1=3, OPT_H2=3)]), ('all strips, width from the section', lambda q: [dict(x, REF=0, OPT_B=0, VAL_B=0, OPT_H1=3, OPT_H2=3) for x in q]), ('without the strips of zero degrees', lambda q: [x for x in q if x['VAL_T1'] or x['VAL_T2']]), ('one element only', None)]
    for n, f in V:
        k = 'why: '+n
        try:
            for i in m.table('BTMP'): m.call('DELETE', '/db/BTMP/%s' % i)
            new = dict(list(full.items())[:1]) if f is None else {i: one(r, f) for i, r in full.items() if f([{'VAL_T1': 1, 'VAL_T2': 1}])}
            for r in new.values():
                for x in r['ITEMS']: x.update(bPSC='REF' in x['vSECTTMP'][0], REF='Centroid' if n == 'from the centroid' else x['REF'])
            if new: m.call('POST', '/db/BTMP', {'Assign': new}, 600)
            r = {}; study.analyse(r); o[k] = dict(r, state='analysed')
        except MidasUnknownState as e: o[k] = {'state': 'no answer: '+str(e)[:200]}; save(); return
        except MidasError as e: o[k] = {'state': 'stopped: '+str(e)[:200]}
        save(); print('  %-44s %s' % (k, o[k]['state'][:200]), flush=True)
def bad(A): return [(k, n) for k, o in A.items() for n, v in o.items() if isinstance(v, str) or v.get("state") == "DIFFERENT" or isinstance(v.get("result"), dict) and v["result"].get("usable") is False]
if __name__ == '__main__':
    st = do('1 connection', s.midas_status); print('Connected.', st['unit'], 'nodes', st['counts'].get('Node', 0))
    if st['counts'].get('Node') or st['counts'].get('Element'): print('STOPPED: open a new, empty model in Civil NX first. Nothing was changed.'); sys.exit(1)
    if '--yes' not in sys.argv and input('The empty model will be filled and analysed. Type YES to go on: ').strip().upper() != 'YES': sys.exit('Nothing was changed.')
    b = do('A benchmark', s.midas_benchmark, confirm=True)
    for c in b['compare']: print('  %-24s hand %12.6f   MIDAS %s   %s' % (c['item'], c['hand'], c['midas'], 'ok' if c['ok'] else 'DIFFERENT'))
    if not b['passed']: print('STOPPED: the 10 m beam does not agree with the hand answer. Answers kept in '+F); sys.exit(1)
    generators(); A = probe()
    if any('state unknown' in str(v) for o in A.values() for v in o.values()): print('\nSTOPPED: MIDAS did not answer. Look at the Civil NX window: a question or error box may be open. Answers kept in '+F); sys.exit(1)
    import study; from midas_client import MidasError
    try: study.set_aside(os.path.join(s.WORK, 'studies'))
    except MidasError as e: print('STOPPED: %s\nAnswers kept in %s' % (e, F)); sys.exit(1)
    do('new model', s.midas_project, 'new', confirm=True)
    m = do('2 make model', s.psc_make_mct, span=30.); print(m['report'])
    i = do('3 import', s.midas_import_mct, m['path'])
    for c in i['counts']: print('  %-22s file %5s   MIDAS %5s   %s' % (c['item'], c['file'], c['midas'], 'ok' if c['same'] else 'DIFFERENT'))
    if i['result'] != 'counts agree': print('STOPPED: %s. Read the Message Window in MIDAS. Answers kept in %s' % (i['result'], F)); sys.exit(1)
    do('3b save', s.midas_project, 'save_as', path=os.path.join(s.WORK, 'live_test_%s.mcb' % time.strftime('%Y%m%d-%H%M%S')))          # an analysis without a file name opens a window that blocks MIDAS
    do('4 analysis', s.midas_run_analysis, confirm=True); print('Analysis finished.')
    r = do('5 reactions', s.midas_results, 'REACTIONG', limit=5); print(json.dumps(r.get('totals', 'no totals sent'), indent=1)[:4000])
    print('\n--- 5b names of load cases', flush=True); names()
    import tools_output as O
    try: v = O.midas_view_capture(show=False)
    except ToolError as e: v = None; log['6 picture'] = 'ERROR '+str(e); save(); print('Picture:', e)
    if v: log['6 picture'] = json.loads(v[0]); save(); print('Picture:', log['6 picture']['pictures'][0]['file'])
    q = bad(A)+([('B', '20 m beam')] if isinstance(log['B generator tools'], str) or log['B generator tools'].get('state') == 'failed' else []); print('\nGENERATORS: '+('all steps as expected' if not q else '%d steps need a look: %s' % (len(q), '; '.join(' / '.join(x) for x in q))))
    print('\nCompare these totals with the reactions in the report of the file: they should agree within about 1 %%.\nAnswers kept in %s\nReactions in %s' % (F, r['csv']))
