import asyncio, copy, json, math, os, sys
from helper import Run
from mini_fe import Frame
MAT = {'1': {'TYPE': 'CONC', 'NAME': 'M35', 'PARAM': [{'P_TYPE': 2, 'ELAST': 32e6, 'POISN': .2, 'THERMAL': 1.2e-5, 'DEN': 25, 'MASS': 0}]}}; SEC = {'1': {'SECTTYPE': 'DBUSER', 'SECT_NAME': 'R', 'SECT_BEFORE': {'OFFSET_PT': 'CC', 'SHAPE': 'SB', 'DATATYPE': 2, 'SECT_I': {'vSIZE': [1, .5]}}}}
def beam():
    U = lambda q: {'ITEMS': [{'ID': 1, 'LCNAME': 'SIDL', 'GROUP_NAME': '', 'CMD': 'BEAM', 'TYPE': 'UNILOAD', 'DIRECTION': 'GZ', 'USE_PROJECTION': False, 'USE_ECCEN': False, 'D': [0, 1, 0, 0], 'P': [q, q, 0, 0]}]}
    return {'UNIT': {'1': {'FORCE': 'KN', 'DIST': 'M', 'HEAT': 'KJ', 'TEMPER': 'C'}}, 'NODE': {str(i): {'X': 5.0*(i-1), 'Y': 0, 'Z': 0} for i in (1, 2, 3)}, 'ELEM': {str(i): {'TYPE': 'BEAM', 'MATL': 1, 'SECT': 1, 'NODE': [i, i+1], 'ANGLE': 0} for i in (1, 2)}, 'MATL': copy.deepcopy(MAT), 'SECT': copy.deepcopy(SEC),
            'CONS': {'1': {'ITEMS': [{'ID': 1, 'GROUP_NAME': '', 'CONSTRAINT': '1111000'}]}, '3': {'ITEMS': [{'ID': 1, 'GROUP_NAME': '', 'CONSTRAINT': '0111000'}]}}, 'STLD': {'1': {'NAME': 'SW', 'TYPE': 'D'}, '2': {'NAME': 'SIDL', 'TYPE': 'DC'}, '3': {'NAME': 'P', 'TYPE': 'L'}},
            'BODF': {'1': {'LCNAME': 'SW', 'GROUP_NAME': '', 'FV': [0, 0, -1]}}, 'BMLD': {'1': U(-10), '2': U(-10)}, 'CNLD': {'2': {'ITEMS': [{'ID': 1, 'LCNAME': 'P', 'FX': 0, 'FY': 0, 'FZ': -100, 'MX': 0, 'MY': 0, 'MZ': 0}]}}}
def slab(nx=4, ny=2, h=1.0):
    n = lambda i, j: j*(nx+1)+i+1; N = {str(n(i, j)): {'X': i*h, 'Y': j*h, 'Z': 0} for j in range(ny+1) for i in range(nx+1)}
    E = {str(j*nx+i+1): {'TYPE': 'PLATE', 'MATL': 1, 'SECT': 1, 'NODE': [n(i, j), n(i+1, j), n(i+1, j+1), n(i, j+1)], 'ANGLE': 0, 'STYPE': 1} for j in range(ny) for i in range(nx)}
    return {'UNIT': {'1': {'FORCE': 'KN', 'DIST': 'M', 'HEAT': 'KJ', 'TEMPER': 'C'}}, 'NODE': N, 'ELEM': E, 'MATL': copy.deepcopy(MAT), 'THIK': {'1': {'NAME': 't', 'TYPE': 'VALUE', 'bINOUT': False, 'T_IN': .3, 'T_OUT': 0}}, 'CONS': {k: {'ITEMS': [{'ID': 1, 'CONSTRAINT': '1111000'}]} for k in (str(n(0, 0)), str(n(nx, 0)), str(n(0, ny)))}, 'STLD': {'1': {'NAME': 'SW', 'TYPE': 'D'}, '2': {'NAME': 'PR', 'TYPE': 'L'}}, 'BODF': {'1': {'LCNAME': 'SW', 'FV': [0, 0, -1]}},
            'PRES': {k: {'ITEMS': [{'ID': 1, 'LCNAME': 'PR', 'CMD': 'PRES', 'ELEM_TYPE': 'PLATE', 'FACE_EDGE_TYPE': 'FACE', 'DIRECTION': 'GZ', 'FORCES': [-5, 0, 0, 0, 0]}]} for k in E}}
async def main():
    async with Run('checks') as r:
        F, W, t = r.F, r.W, r.t
        async def pre(db): F.db = db; return await r.ok('midas_preflight')
        s = await pre(beam()); t('good beam', s['ready_for_analysis'] and not s['errors'], s)
        # load beside the axis: from the offset point it is counted, from the centroid it is left out
        F.db = beam(); F.db['BMLD'] = {k: {'ITEMS': [dict(v['ITEMS'][0], USE_ECCEN=True, ECCEN_TYPE=1, ECCEN_DIR='LY', I_END=.4, USE_J_END=False, J_END=9)]} for k, v in F.db['BMLD'].items()}; s = await r.ok('midas_load_validation'); c = next(x for x in s['cases'] if x['case'] == 'SIDL'); t('offset load: force and moment', c['FX_FY_FZ'][2] == -100 and abs(c['moment_about_origin'][0]+40) < 1e-6 and not c.get('left_out'), c)
        for v in F.db['BMLD'].values(): v['ITEMS'][0]['ECCEN_TYPE'] = 0
        s = await r.ok('midas_load_validation'); c = next(x for x in s['cases'] if x['case'] == 'SIDL'); t('centroid load is told', 'eccentricity' in json.dumps(c), c)
        async def bad(name, word, f, base=beam, where='errors'):
            d = base(); f(d); s = await pre(d); t(name, any(word in x for x in s[where]) and (where == 'warnings' or not s['ready_for_analysis']), s)
        await bad('no support', 'not held', lambda d: d.pop('CONS')); await bad('turns about X', 'turns about X', lambda d: [q['ITEMS'][0].update(CONSTRAINT=q['ITEMS'][0]['CONSTRAINT'][:3]+'0000') for q in d['CONS'].values()]); await bad('slides', 'moves in X', lambda d: d['CONS']['1']['ITEMS'][0].update(CONSTRAINT='0111000'))
        await bad('missing material', 'valid material', lambda d: d['ELEM']['1'].update(MATL=9)); await bad('missing section', 'valid section', lambda d: d['ELEM']['1'].update(SECT=9)); await bad('missing node', 'nodes that do not exist', lambda d: d['ELEM']['1'].update(NODE=[1, 99]))
        await bad('double element', 'on top of each other', lambda d: d['ELEM'].update({'7': dict(d['ELEM']['1'], NODE=[2, 1])})); await bad('double node', 'same place', lambda d: (d['NODE'].update({'8': dict(d['NODE']['2'])}), d['ELEM']['2'].update(NODE=[8, 3]))); await bad('two self weights', 'Self weight is there 2 times', lambda d: d['BODF'].update({'2': d['BODF']['1']}))
        await bad('load on missing case', 'do not exist', lambda d: d['CNLD']['2']['ITEMS'][0].update(LCNAME='X')); await bad('torsion released', 'torsion', lambda d: d.update(FRLS={'1': {'ITEMS': [{'ID': 1, 'bVALUE': False, 'FLAG_I': '0001000', 'FLAG_J': '0001000'}]}})); await bad('mass twice', 'mass twice', lambda d: d.update(STYP={'1': {'bSELFWEIGHT': True}}, LTOM={'1': {'vLC': [{'LCNAME': 'SW', 'FACTOR': 1}]}}))
        def rig(d): d['NODE']['4'] = {'X': 5, 'Y': 1, 'Z': 0}; d['RIGD'] = {'2': {'ITEMS': [{'ID': 1, 'DOF': 111111, 'S_NODE': [4]}]}}
        d = beam(); rig(d); s = await pre(d); t('rigid link counted', s['ready_for_analysis'], s); await bad('slave held', 'supported in the same direction', lambda d: (rig(d), d['CONS'].update({'4': {'ITEMS': [{'ID': 1, 'CONSTRAINT': '0010000'}]}}))); await bad('two masters', 'more than one rigid link', lambda d: (rig(d), d['RIGD'].update({'1': {'ITEMS': [{'ID': 1, 'DOF': 111111, 'S_NODE': [4]}]}})))
        def bearing(d, sdr):                                             # beam on two bearings
            d['NODE'].update({'11': {'X': 0, 'Y': 0, 'Z': -.2}, '13': {'X': 10, 'Y': 0, 'Z': -.2}}); d['CONS'] = {k: {'ITEMS': [{'ID': 1, 'CONSTRAINT': '1111110'}]} for k in ('11', '13')}; d['ELNK'] = {str(i): {'NODE': n, 'LINK': 'GEN', 'ANGLE': 0, 'R_S': [False]*6, 'SDR': sdr, 'bSHEAR': False, 'DR': [.5, .5], 'BNGR_NAME': ''} for i, n in ((1, [11, 1]), (2, [13, 3]))}
        d = beam(); bearing(d, [1e6, 1e4, 1e4, 0, 0, 1e3]); s = await pre(d); t('bearings hold', s['ready_for_analysis'], s); await bad('free bearings', 'not held', lambda d: bearing(d, [1e6, 0, 0, 0, 0, 0]))
        def stage(d, act2): d['GRUP'] = {'1': {'NAME': 'A', 'E_LIST': [1]}, '2': {'NAME': 'B', 'E_LIST': [2]}}; d['STAG'] = {'1': {'NAME': 'CS1', 'DURATION': 5, 'ACT_ELEM': [{'GRUP_NAME': 'A', 'AGE': 0}]}, '2': {'NAME': 'CS2', 'DURATION': 5, 'ACT_ELEM': [{'GRUP_NAME': g, 'AGE': 0} for g in act2]}}
        d = beam(); stage(d, ['B']); s = await pre(d); t('good stages', not s['errors'], s); await bad('active twice', 'active already', lambda d: stage(d, ['A', 'B'])); await bad('never built', 'no stage builds', lambda d: stage(d, [])); await bad('group missing', 'does not exist', lambda d: stage(d, ['C']))
        # plates
        s = await pre(slab()); t('good slab', s['ready_for_analysis'], s); await bad('flipped plate', 'opposite normal', lambda d: d['ELEM']['1']['NODE'].reverse(), slab); await bad('turned axis', 'local x turned', lambda d: d['ELEM']['1'].update(NODE=d['ELEM']['1']['NODE'][1:]+d['ELEM']['1']['NODE'][:1]), slab); await bad('warped', 'warped', lambda d: d['NODE']['7'].update(Z=.3), slab, 'warnings')
        def split(d): d['NODE']['90'] = {'X': .5, 'Y': 1, 'Z': 0}; a = d['ELEM'].pop('5')['NODE']; q = d['ELEM']['1']; d['NODE']['91'] = {'X': .5, 'Y': 2, 'Z': 0}; d['ELEM']['91'] = dict(q, NODE=[a[0], 90, 91, a[3]]); d['ELEM']['92'] = dict(q, NODE=[90, a[1], a[2], 91]); d['PRES'].pop('5')
        await bad('mesh not joined', 'not joined', split, slab)
        F.db = slab(); s = await r.ok('midas_mesh_quality'); t('mesh numbers', s['good'] and s['summary']['area'] == 8 and s['summary']['smallest_angle'] == 90, s)
        s = await r.ok('midas_load_validation', expected_total={'SW': -60, 'PR': -41}); q = {x['case']: x for x in s['cases']}; t('slab weight 8 m2 x 0.3 x 25', q['SW']['FX_FY_FZ'] == [0, 0, -60.0] and q['SW']['result'] == 'agrees' and q['SW']['vertical_load_acts_at_X_Y'] == [2.0, 1.0], q); t('pressure 5 x 8', q['PR']['FX_FY_FZ'][2] == -40 and q['PR']['result'] == 'DOES NOT AGREE', q)
        # balance with the small frame program
        F.db = beam(); fr = Frame(F.db); F.table = fr.table; s = await r.ok('midas_load_validation'); q = {x['case']: x for x in s['cases']}; t('beam totals', q['SW']['FX_FY_FZ'][2] == -125 and q['SIDL']['FX_FY_FZ'][2] == -100 and q['P']['vertical_load_acts_at_X_Y'][0] == 5, q)
        C = ['SW(ST)', 'SIDL(ST)', 'P(ST)']; s = await r.ok('midas_result_qa', load_cases=C); t('in balance', s['usable'] and all(b['result'] == 'in balance' for b in s['balance']), s)
        s = await r.ok('midas_results', table='BEAMFORCE', load_cases=['P(ST)']); t('PL/4', abs(s['extremes']['Moment-y']['max']-250) < 1e-3, s['extremes'])
        o = fr.table; F.table = lambda a: (lambda x: (x[0], x[1][:-1]))(o(a)) if a['TABLE_TYPE'] == 'REACTIONG' else o(a); s = await r.ok('midas_result_qa', load_cases=C); t('missing reaction found', not s['usable'] and any('missing' in e for e in s['errors']), s)
        def twist(a): x = o(a); return (x[0], [r2[:5]+[r2[5]*1.05]+r2[6:] for r2 in x[1]]) if a['TABLE_TYPE'] == 'REACTIONG' else x
        F.table = twist; s = await r.ok('midas_result_qa', load_cases=C, tables=['REACTIONG']); t('not in balance', any('NOT IN BALANCE' == b['result'] for b in s['balance']) and not s['usable'], s); F.table = lambda a: (o(a)[0], [r2[:3]+['nan']*(len(r2)-3) for r2 in o(a)[1]]); s = await r.ok('midas_result_qa', load_cases=C, tables=['DISPLACEMENTG']); t('nan found', any('not numbers' in e for e in s['errors']), s)
        F.table = o; await r.ok('midas_run_analysis', already_saved=True, confirm=True); s = await r.ok('midas_result_qa', load_cases=C, tables=['REACTIONG']); t('results belong', s['results_and_model']['state'].startswith('belongs'), s); F.db['NODE']['2']['X'] = 5.1; s = await r.ok('midas_result_qa', load_cases=C, tables=['REACTIONG']); t('old results found', not s['usable'] and s['results_and_model']['changed_tables'] == ['NODE'], s)
        # envelopes: 2 permanent, moving load, inside combination, minus factor
        F.db = beam(); V = {'DL(ST)': {'': (100, 10)}, 'SD(ST)': {'': (-20, 5)}, 'LL(MV:max)': {'': (50, 7)}, 'LL(MV:min)': {'': (-30, -4)}, 'TR(ST)': {'': (8, 0)}, 'TF(ST)': {'': (-6, 1)}, 'EQ(RS)': {'': (12, 3)}}; H = ['Index', 'Elem', 'Load', 'Part', 'Axial', 'Shear-y', 'Shear-z', 'Torsion', 'Moment-y', 'Moment-z']; Z = {}
        def tab(a):
            n = a['LOAD_CASE_NAMES'][0]
            if a['TABLE_TYPE'] == 'BEAMFORCEVBM':
                if not n.startswith('LL'): return None
                m, v = V[n]['']; return H[:4]+['Component']+H[4:], [[1, 1, n, 'I[1]', 'Moment-y', 0, 0, v/2, 0, m, 0], [2, 1, n, 'I[1]', 'Shear-z', 0, 0, v, 0, m/2, 0]]
            if n in Z: return H, [[1, 1, n, 'I[1]', 0, 0, 0, 0, Z[n], 0]]
            if n not in V: return None
            m, v = V[n]['']; return H, [[1, 1, n, 'I[1]', 0, 0, v, 0, m, 0]]
        c = lambda k, n, f: {'ANAL': k, 'LCNAME': n, 'FACTOR': f}; L = {'1': {'NAME': 'TEMP', 'ACTIVE': 'STRENGTH', 'iTYPE': 1, 'vCOMB': [c('ST', 'TR', 1), c('ST', 'TF', 1)]}, '2': {'NAME': 'U1', 'ACTIVE': 'STRENGTH', 'iTYPE': 0, 'vCOMB': [c('ST', 'DL', 1.35), c('ST', 'SD', 1.75), c('MV', 'LL', 1.5), c('CBC', 'TEMP', -.9)]}, '3': {'NAME': 'U2', 'ACTIVE': 'STRENGTH', 'iTYPE': 0, 'vCOMB': [c('ST', 'DL', 1), c('RS', 'EQ', 1.5)]}, '4': {'NAME': 'ENV', 'ACTIVE': 'STRENGTH', 'iTYPE': 1, 'vCOMB': [c('CBC', 'U1', 1), c('CBC', 'U2', 1)]}, '5': {'NAME': 'SR', 'ACTIVE': 'SERVICE', 'iTYPE': 3, 'vCOMB': [c('ST', 'DL', 1), c('ST', 'SD', 1)]}}
        F.db['LCOM-CONC'] = L; F.table = tab; u1 = 1.35*100-1.75*20+1.5*50+.9*6; lo = 1.35*100-1.75*20-1.5*30-.9*8; Z.update({'ENV(CBC:max)': u1, 'ENV(CBC:min)': min(lo, 100-18)})
        s = await r.ok('midas_envelopes', combinations=['ENV'], components=['Moment-y']); w = {x['side']: x for x in s['worst']}; t('envelope max', abs(w['max']['value']-u1) < 1e-9 and w['max']['governing'] == '1.35 x DL(ST) + 1.75 x SD(ST) + 1.5 x LL(MV):max - 0.9 x TF(ST)', w); t('forces at the same time', abs(w['max']['at_the_same_time']['Shear-z']-(13.5+8.75+1.5*3.5-.9)) < 1e-9, w); t('envelope min', abs(w['min']['value']-min(lo, 82)) < 1e-9, w); t('same as MIDAS', s['compared_with_midas']['different'] == 0 and s['compared_with_midas']['compared'] == 2, s)
        Z['ENV(CBC:max)'] = 170; s = await r.ok('midas_envelopes', combinations=['ENV'], components=['Moment-y']); t('difference to MIDAS found', s['compared_with_midas']['different'] == 1, s); s = await r.ok('midas_envelopes', combinations=['SR'], components=['Moment-y'], compare_with_midas=False); t('srss', abs(s['worst'][0]['value']-math.hypot(100, 20)) < 1e-9 and s['worst'][0]['at_the_same_time'] is None, s)
        s = await r.ok('midas_combination_coverage'); t('no traffic said', s['traffic'].startswith('NO TRAFFIC') and 'P(ST)' in s['cases_in_no_combination'], s); L['1']['vCOMB'].append(c('CBC', 'ENV', 1)); await r.no('circle', 'in a circle', 'midas_envelopes'); s = await r.ok('midas_combination_coverage'); t('circle shown', s['circles'], s)
        # plates: Mxx 20, Myy 10, Mxy 5 at centre, thickness 0.3
        F.db = slab(); F.db['LCOM-CONC'] = {'1': {'NAME': 'U', 'ACTIVE': 'STRENGTH', 'iTYPE': 0, 'vCOMB': [c('ST', 'SW', 1.35)]}, '2': {'NAME': 'S', 'ACTIVE': 'SERVICE', 'iTYPE': 0, 'vCOMB': [c('ST', 'SW', 1)]}}; PH = ['Index', 'Elem', 'Load', 'Node', 'Fxx', 'Fyy', 'Fxy', 'Fmax', 'Fmin', 'Angle', 'Mxx', 'Myy', 'Mxy', 'Mmax', 'Mmin', 'Angle', 'Vxx', 'Vyy']; SH = ['Index', 'Elem', 'Load', 'Node']; X = ['Part', 'Sig-xx', 'Sig-yy', 'Sig-xy', 'Sig-Max', 'Sig-Min', 'Angle', 'Sig-EFF', 'Max-Shear']
        def ptab(a):
            o = []; K = (a.get('NODE_ELEMS') or {}).get('KEYS') or range(1, 9)
            for n in a['LOAD_CASE_NAMES']:
                f = 1.35 if n.startswith('U') else 1
                for e in K:
                    g = f*(2 if e == 3 else 1); mx, my, mt = 20*g, -10*g, 5*g; z = 6/.09/1000
                    if a['TABLE_TYPE'] == 'PLATEFORCEUL': o.append([1, e, n.split('(')[0], 'Cent', 0, 0, 0, 0, 0, 0, mx, my, mt, 0, 0, 0, 3*g, 4*g])
                    else: o.append([1, e, n.split('(')[0], 'Cent', 'Top', -mx*z, -my*z, -mt*z, 1, -1, 0, 2, 1, 'Bot', mx*z, my*z, mt*z, 1, -1, 0, 2, 1])
            return (PH if a['TABLE_TYPE'] == 'PLATEFORCEUL' else SH+X+X), o
        F.table = ptab; s = await r.ok('midas_plate_results'); q = {(x['result'], x['side']): x for x in s['sets']['ULS']['worst']}; t('worst plate', q['Mxx', 'max']['value'] == 54 and q['Mxx', 'max']['element'] == 3 and q['Mxx', 'max']['XYZ'] == [2.5, .5, 0] and q['Vmax', 'max']['value'] == 13.5, q); t('sls apart', {x['result']: x['value'] for x in s['sets']['SLS']['worst'] if x['side'] == 'max'}['Mxx'] == 40); t('sign from stresses', 'bottom (-z) face; stress = 1.000' in s['sets']['ULS']['sign_of_moments'], s['sets']['ULS']['sign_of_moments']); t('stress worst', abs({(x['result'], x['side']): x for x in s['sets']['ULS']['worst_stress_MPa']}['Sig-xx bottom', 'max']['value']-3.6) < 1e-6); t('axes', s['local_axes'][0]['x'] == 'global X' and s['local_axes'][0]['number'] == 8, s['local_axes']); t('csv', os.path.isfile(s['csv']))
        s = await r.ok('midas_plate_results', other_cases=['SW(ST)'], numbers='1to2', stresses=False); t('some plates', s['sets']['single']['rows'] == 2); await r.no('no such plate', 'Not plate elements', 'midas_plate_results', other_cases=['SW(ST)'], numbers='99')
        import plates
        t('wood 1', plates.wood(20, 10, 5) == (25, 15, 0, 0)); a = plates.wood(20, -10, 5); t('wood 2', a == (22.5, 0, 0, -11.25), a); a = plates.wood(5, -10, 6); t('wood 3', abs(a[0]-(5+36/10)) < 1e-9, a); t('principal', [round(x, 4) for x in plates.principal(20, 10, 5)[:2]] == [22.0711, 7.9289])
        f = os.path.join(W, 'x.mct'); open(f, 'w').write('*UNIT\n KN, M, KJ, C\n*NODE\n 1,0,0,0\n 2,1,0,0\n 2,2,0,0\n*ELEMENT\n 1, BEAM, 1, 1, 1, 9, 0\n'); s = await r.ok('midas_mct_inventory', path=f); t('mct mistakes', not s['good'] and len(s['errors']) == 3, s)
    # reactions of Civil NX 2026 for braking on the 24 m T-beam of 30-12-2026: the links pass 200 kN but not 200 x 0.3 kNm
    import checks, numpy as np
    N = {str(i+1): {'X': 24.0*(i//3), 'Y': 3.0*(i%3-1), 'Z': 0.0} for i in range(6)}; N.update({str(i+7): {'X': 24.0*(i//3), 'Y': 3.0*(i%3-1), 'Z': -.3} for i in range(6)}); Z = {k: {} for k in ('RIGD', 'CONS')}
    M = checks.Model(None, {'NODE': N, 'ELEM': {str(i+1): {'TYPE': 'BEAM', 'NODE': [i+1, i+4]} for i in range(3)}, 'ELNK': {str(i+1): {'NODE': [i+7, i+1], 'LINK': 'GEN', 'bSHEAR': False} for i in range(6)}, **Z})
    Q = {'Braking': {**{7+i: [-66.6667, 0, -5.8333, 0, 0, 0] for i in range(3)}, **{10+i: [0, 0, 5.8333, 0, 0, 0] for i in range(3)}}}; A = lambda m: {'Braking': {'F': np.array([200., 0, 0]), 'M': np.array([0, m, 0.]), 'left_out': {}}}
    b = checks.balance(M, Q, A(420.))[0]; t('braking with links that pass no moment', b['result'] == 'in balance' and abs(b['moment_not_passed_by_bearing_links']-60) < .1, b); t('a real gap is still found', checks.balance(M, Q, A(480.))[0]['result'] == 'NOT IN BALANCE')
    for x in M.T['ELNK'].values(): x['bSHEAR'] = True
    t('links with a shear place are not excused', checks.balance(M, Q, A(420.))[0]['result'] == 'NOT IN BALANCE')
    print('checks: %d passed, %d failed %s' % (r.good, len(r.bad), r.bad)); return bool(r.bad)
sys.exit(asyncio.run(main()))
