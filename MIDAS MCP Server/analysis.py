"""Settings of the special analyses, what a model still lacks for each, and results with checks."""
import math, re
import numpy as np
import checks, facts, loads, results
from core import *
from midas_client import shape
from results import num

def single(p, t, r):
    """Tables with one record: replaces it and says so."""
    if p.have(t):
        k = next(iter(p.have(t))); p.warn.append('The earlier %s settings are replaced: %s' % (t, str(p.have(t)[k])[:200])); p.change(t, k, r)
    else: p.add(t, r, 1)
def known(p, names):
    miss = [n for n in names if n not in {r.get('NAME') for r in p.have('STLD').values()}]
    if miss: raise MidasError('No static load case named %s. Cases: %s' % (', '.join(miss), ', '.join(r.get('NAME', '') for r in p.have('STLD').values()) or 'none'))

# ------------------------------------------------------------------ settings
def eigen(p, modes, method, mass_cases, directions):
    p.unit()
    if mass_cases:
        M = checks.Model(p.m); L = checks.loads(M); known(p, mass_cases); empty = [c for c in mass_cases if c not in L]
        if empty: raise MidasError('No loads in the case '+', '.join(empty))
        loads.mass_from(p, M, L, mass_cases); p.info['mass_weight_kN'] = round(-sum(k*L[c]['F'][2] for c, k in mass_cases.items()), 2)
    elif not mass(p.m): raise MidasError('The model has no mass. Give mass_cases, such as {"B1 Self weight": 1, "Wearing coat": 1}.')
    single(p, 'EIGV', {'TYPE': 'LANCZOS', 'iFREQ': modes, 'bMINMAX': False, 'FRMIN': 0, 'FRMAX': 0, 'bSTRUM': True} if method == 'lanczos' else {'TYPE': 'EIGEN', 'iFREQ': modes, 'iITER': 30, 'iDIM': 0, 'TOL': 1e-10} if method == 'subspace' else
           {'TYPE': 'RITZ', 'bINCNL': False, 'iGNUM': 1, 'vRITZ': [{'KIND': 'GROUND', 'GROUND': 'ACC'+d, 'iNOG': math.ceil(modes/len(directions))} for d in directions]})
def mass(m): return any(r.get('bSELFWEIGHT') for r in m.table('STYP').values()) or bool(m.table('NMAS')) or any(r.get('vLC') for r in m.table('LTOM').values())

class Spectrum(Strict):
    name: Annotated[str, Field(min_length=1, max_length=40)]; points: Annotated[list[tuple[float, float]], Field(min_length=2, max_length=500, description='[period s, acceleration in g], period rising')]; damping: Annotated[float, Field(ge=0, le=20, description='Percent')] = 5
class SpectrumCase(Strict):
    name: Annotated[str, Field(min_length=1, max_length=20)]; spectrum: str; direction: Literal['horizontal', 'vertical']; angle: Annotated[float, Field(ge=-360, le=360, description='Degrees from global X')] = 0; scale: Annotated[float, Field(gt=0, le=10)] = 1
def spectrum(p, S, C, combine, modes, mass_cases):
    p.unit()
    for s in S:
        T = [a for a, _ in s.points]
        if any(b <= a for a, b in zip(T, T[1:])) or T[0] < 0 or any(v < 0 for _, v in s.points): raise MidasError('Spectrum %s: periods must rise and accelerations must not be negative.' % s.name)
        if max(v for _, v in s.points) > 3: p.warn.append('Spectrum %s: more than 3 g. Are the values in g and not in m/s2?' % s.name)
        p.named('SPFC', 'NAME', s.name, {'iTYPE': 1, 'iMETHOD': 0, 'SCALE': 1, 'GRAV': 9.806, 'DRATIO': s.damping/100, 'DESC': '', 'aFUNC': [{'PERIOD': a, 'VALUE': b} for a, b in s.points]})
    have = {r.get('NAME') for r in p.now('SPFC').values()}
    for c in C:
        if c.spectrum not in have: raise MidasError('No spectrum named '+c.spectrum)
        if c.name in {r.get('NAME') for r in p.now('SPLC').values()}: raise MidasError('Spectrum case %s is in the model already.' % c.name)
        p.add('SPLC', {'NAME': c.name, 'DIR': 'Z' if c.direction == 'vertical' else 'XY', 'ANGLE': c.angle, 'SCALE': c.scale, 'PMFT': 1, 'bDAMP': False, 'INTERP': 'LINEAR', 'DESC': '', 'COMTYPE': combine, 'bADDSIGN': False, 'iSIGNTYPE': 0, 'bMODE': False, 'aFUNCNAME': [c.spectrum]})
    if modes or not p.have('EIGV'): eigen(p, modes or 30, 'lanczos', mass_cases, 'XYZ')
    elif mass_cases: raise MidasError('Give modes together with mass_cases.')
    elif not mass(p.m): raise MidasError('The model has no mass. Give modes and mass_cases.')

def buckling(p, variable, constant, modes, axial):
    known(p, [*variable, *constant]); two = set(variable) & set(constant)
    if two: raise MidasError('%s is given as variable and as constant.' % ', '.join(two))
    single(p, 'BUCK', {'MODE_NUM': modes, 'OPT_POSITIVE': True, 'OPT_CONSIDER_AXIAL_ONLY': axial, 'LOAD_FACTOR_FROM': 0, 'LOAD_FACTOR_TO': 0, 'OPT_STURM_SEQ': True, 'ITEMS': [{'LCNAME': c, 'FACTOR': f, 'LOAD_TYPE': t} for t, q in enumerate((variable, constant)) for c, f in q.items()]})
    p.notes += ['The critical factor multiplies the variable loads only; constant loads stay as they are.', 'This is the elastic critical load of the perfect structure. Members need several elements over their length to show their own buckling.']
def nonlinear(p, kind, cases, steps, iterations, tol):
    known(p, cases)
    if kind == 'p_delta':
        if p.have('NLCT'): raise MidasError('The model has nonlinear analysis settings (NLCT). MIDAS runs either that or P-Delta: delete NLCT first.')
        single(p, 'PDEL', {'ITER': iterations, 'TOL': tol, 'PDEL_CASES': [{'LCNAME': c, 'FACTOR': f} for c, f in cases.items()]}); p.notes.append('The geometric stiffness of these cases together acts on every analysis of the model.'); return
    if p.have('PDEL'): raise MidasError('The model has P-Delta settings (PDEL). MIDAS runs either that or a nonlinear analysis: delete PDEL first.')
    if any(abs(f-1) > 1e-9 for f in cases.values()): raise MidasError('For a geometric nonlinear analysis the cases have factor 1: put the full load, with its factors, in one load case.')
    single(p, 'NLCT', {'NONLINEAR_TYPE': 'GEOM', 'ITERATION_METHOD': 'NEWTON', 'NUMBER_STEPS': steps, 'MAX_ITERATIONS': iterations, 'OPT_ENERGY_NORM': False, 'ENERGY_NORM': tol, 'OPT_DISPLACEMENT_NORM': True, 'DISPLACEMENT_NORM': tol, 'OPT_FORCE_NORM': True, 'FORCE_NORM': tol,
           'NEWTON_ITEMS': [{'ITERATION_METHOD': 'NEWTON', 'LCNAME': c, 'NUMBER_STEPS': steps, 'MAX_ITERATIONS': iterations, 'LOAD_FACTORS': [round((i+1)/steps, 6) for i in range(steps)]} for c in cases]})
    p.notes.append('Results of a nonlinear analysis must not be added in load combinations: put all loads that act together in one load case.')

class Record(Strict):
    name: Annotated[str, Field(min_length=1, max_length=20)]; points: Annotated[list[tuple[float, float]], Field(min_length=2, max_length=50000, description='[time s, acceleration in g], time rising')]
class History(Strict):
    name: Annotated[str, Field(min_length=1, max_length=20)]; x: Annotated[Optional[str], Field(description='Record along global X (or along angle)')] = None; y: Optional[str] = None; z: Optional[str] = None; scale: Annotated[tuple[float, float, float], Field(description='Factors of the records in X, Y, Z')] = (1, 1, 1); angle: float = 0
    end_time: Annotated[float, Field(gt=0, le=1000)]; step: Annotated[float, Field(gt=0, le=1)]; output_every: Annotated[int, Field(ge=1, le=1000)] = 1; method: Literal['modal', 'direct'] = 'modal'; damping: Annotated[float, Field(ge=0, le=30, description='Percent of critical, all modes')]
    damping_periods: Annotated[Optional[tuple[float, float]], Field(description='Direct integration only: two periods in s at which the mass and stiffness damping has this value')] = None
def timecase(p, h):
    if h.name in {(r.get('COMMON') or {}).get('NAME') for r in p.now('THIS').values()}: raise MidasError('Time history case %s is in the model already.' % h.name)
    r = {'COMMON': {'NAME': h.name, 'DESC': '', 'iATYPE': 1, 'iAMETHOD': 1 if h.method == 'modal' else 2, 'iTHTYPE': 1, 'iGEOM': 0, 'ENDTIME': h.end_time, 'INC': h.step, 'iOUT': h.output_every, 'INITLOAD': 0, 'INITMETHOD': 'ORDER', 'bSUBSEQ': False, 'bKEEP': False, 'bDVA': False, 'iMDTYPE': 1 if h.method == 'modal' else 2}}
    if h.method == 'modal': r.update(DALL=h.damping/100, aDAMP=[])
    else:
        if not h.damping_periods or min(h.damping_periods) <= 0 or h.damping_periods[0] == h.damping_periods[1]: raise MidasError(h.name+': direct integration needs damping_periods, two different periods in s.')
        r['COMMON']['iNMM'] = 1; r.update(iCOEF=2, bMASSP=True, bSTIFFP=True, iCALC=2, FP1=h.damping_periods[0], DR1=h.damping/100, FP2=h.damping_periods[1], DR2=h.damping/100)
    p.add('THIS', r)
def timemass(p, H, modes, mass_cases):
    if any(h.method == 'modal' for h in H) and (modes or not p.have('EIGV')): eigen(p, modes or 30, 'lanczos', mass_cases, 'XYZ')
    elif mass_cases: raise MidasError('Give modes together with mass_cases.')
    elif not mass(p.m): raise MidasError('The model has no mass. Give modes and mass_cases.')
def records(p, R):
    """Ground motion records; returns the time step of each"""
    dt = {}
    for r in R:
        T = [a for a, _ in r.points]
        if any(b <= a for a, b in zip(T, T[1:])): raise MidasError('Record %s: time must rise.' % r.name)
        dt[r.name] = min(b-a for a, b in zip(T, T[1:])); top = max(abs(v) for _, v in r.points); p.info.setdefault('records', {})[r.name] = {'largest_g': top, 'seconds': T[-1]}
        if top > 2: p.warn.append('Record %s: more than 2 g. Are the values in g and not in m/s2?' % r.name)
        p.named('THFC', 'NAME', r.name, {'DESC': '', 'FUNCTYPE': 1, 'iTYPE': 1, 'iMETHOD': 0, 'SCALE': 1, 'GRAV': 9.806, 'aFUNCDATA': [{'TIME': a, 'VALUE': b} for a, b in r.points]})
    return dt
def history(p, R, H, modes, mass_cases):
    p.unit(); dt = records(p, R)
    have = {r.get('NAME') for r in p.now('THFC').values()}
    for h in H:
        F = [h.x, h.y, h.z]; bad = [f for f in F if f and f not in have]
        if bad or not any(F): raise MidasError('%s: %s' % (h.name, 'no record named '+', '.join(bad) if bad else 'give at least one record (x, y or z)'))
        for f in filter(None, F):
            if f in dt and h.step > dt[f]*1.0001: p.warn.append('%s: the time step %g s is longer than the step of %s (%g s); peaks are cut off.' % (h.name, h.step, f, dt[f]))
        timecase(p, h); g = {'NAME': h.name, 'ANGLE': h.angle}
        for d, f, s in zip('XYZ', F, h.scale): g.update({'FUNC'+d: f or 'NONE', 'SCALE'+d: s if f else 0, 'ATIME'+d: 0})
        p.add('THGA', g)
    timemass(p, H, modes, mass_cases)
    p.notes += ['The time step should be at most a tenth of the shortest period that matters.', 'Unused directions are written with the function name NONE and factor 0, because the official format needs all three names. Look at the preview of the first case in MIDAS.']

# ------------------------------------------------------------------ is the model ready for it?
KINDS = ('static', 'moving_load', 'construction_stage', 'prestress_losses', 'eigenvalue', 'response_spectrum', 'buckling', 'nonlinear', 'time_history', 'settlement')
def ready(m):
    M = checks.Model(m); T = lambda t: m.table(CASE.get(t, t)); names = {r.get('NAME') for r in M['STLD'].values()}; o = {}; ms = mass(m); lost = lambda q: sorted({c for c in q if c not in names}); eg = bool(T('EIGV'))
    def put(k, on, *miss): o[k] = {'set_up': bool(on) and not any(miss), 'missing': [x for x in miss if x]} if on or k == 'static' else {'set_up': False, 'missing': ['not asked for in this model']}
    L = checks.loads(M) if names else {}; put('static', L, not L and 'no load case with loads')
    mv = T('MVLDID') or T('MVLD'); lanes = T('LLANID') or T('LLAN') or T('SLAN'); put('moving_load', mv or lanes or T('MVHL'), not mv and 'moving load cases (midas_moving_load)', not lanes and 'traffic lanes', not T('MVHL') and 'vehicles')
    st = T('STAG'); put('construction_stage', st, not T('STCT') and 'construction stage control (STCT)', not any((s.get('ACT_ELEM') or s.get('ACT_BNGR') or s.get('ACT_LOAD')) for s in st.values()) and 'the stages switch nothing on')
    td = T('TDPL'); put('prestress_losses', T('TDNA') or td, not T('TDNT') and 'tendon property', not td and 'stressing forces (TDPL)', not st and 'construction stages: without them there are only immediate losses', not T('TDMT') and 'creep and shrinkage of the concrete (TDMT)')
    put('eigenvalue', eg, not ms and 'mass'); rs = T('SPLC'); fn = {r.get('NAME') for r in T('SPFC').values()}; put('response_spectrum', rs, not eg and 'eigenvalue settings', not ms and 'mass', any(f not in fn for r in rs.values() for f in r.get('aFUNCNAME') or []) and 'a spectrum that a case uses')
    b = T('BUCK'); x = lost(i.get('LCNAME') for r in b.values() for i in r.get('ITEMS') or []); put('buckling', b, x and 'load cases '+', '.join(x)); n = T('NLCT'); d = T('PDEL')
    x = lost(i.get('LCNAME') for r in [*n.values(), *d.values()] for k in ('NEWTON_ITEMS', 'ARCLEN_ITEMS', 'DISPCT_ITEMS', 'PDEL_CASES') for i in r.get(k) or []); put('nonlinear', n or d, x and 'load cases '+', '.join(x), n and d and 'a decision: P-Delta and nonlinear settings are both there')
    h = T('THIS'); g = {r.get('NAME') for r in T('THGA').values()} | {x.get('LCNAME') for r in T('THMS').values() for x in r.get('ITEMS') or []}; dyn = any(T(t) for t in ('THNL', 'THSL') if 'DB/'+t in API); put('time_history', h, not ms and 'mass', not eg and any((r.get('COMMON') or {}).get('iAMETHOD') == 1 for r in h.values()) and 'eigenvalue settings', not dyn and [c for c in ((r.get('COMMON') or {}).get('NAME') for r in h.values()) if c not in g] and 'ground acceleration or dynamic loads of a case')
    put('settlement', T('SMLC') or T('SMPT'), not T('SMLC') and 'settlement cases (SMLC)', not T('SMPT') and 'settlement groups (SMPT)'); w = []
    if n and (mv or rs or h): w.append('A geometric nonlinear analysis cannot be combined with moving load, spectrum or time history results.')
    if b and st: w.append('Buckling belongs to the finished structure of the postprocess stage, not to a construction stage.')
    return {'analyses': o, 'will_run': [k for k in KINDS if o[k]['set_up']], 'started_but_not_complete': [k for k in KINDS if not o[k]['set_up'] and o[k]['missing'] != ['not asked for in this model']], 'warnings': w}

# ------------------------------------------------------------------ results
def raw(m, a, path='/post/TABLE'):
    a = dict({'UNIT': {'FORCE': 'kN', 'DIST': 'm'}, 'STYLES': {'FORMAT': 'Fixed', 'PLACE': 9}}, **a); a.update({'COMPONENTS': facts.COMPONENTS[a['TABLE_TYPE']]} if a.get('TABLE_TYPE') in facts.COMPONENTS else {}); r = m.call('POST', path, {'Argument': a}, 900)
    v = shape(r)
    if not v or not v.get('HEAD') or not v.get('DATA'): raise MidasError('MIDAS gave no rows (%s). Has this analysis been run?' % (a.get('TABLE_TYPE') or a.get('TEXT_TYPE') or path))
    H = [''.join(str(h).split()) for h in v['HEAD']]
    if any(len(q) != len(H) for q in v['DATA']): raise MidasError('Rows do not fit the heading. Not used.')
    if any(str(v.get(k, w)).upper() != w.upper() for k, w in a['UNIT'].items()): raise MidasError('MIDAS answered in %s, %s and not in %s. Not used.' % (v.get('FORCE'), v.get('DIST'), a['UNIT']))
    return H, v['DATA'], {re.sub(r'[^A-Z0-9]', '', str(k).upper()): (([''.join(str(h).split()) for h in t['HEAD']]), t['DATA']) for d in v.get('SUB_TABLES') or [] if isinstance(d, dict) for k, t in d.items() if isinstance(t, dict) and t.get('HEAD')}
def sub(S, word):
    for k, v in S.items():
        if word in k: return v
    raise MidasError('The answer has no part %s. Parts: %s' % (word, ', '.join(S) or 'none'))
def col(H, *start):
    for s in start:
        for i, h in enumerate(H):
            if h.upper().startswith(s.upper()): return i
    raise MidasError('No column %s in %s' % (start[0], ', '.join(H)))

def r_eigen(m, case=None):
    _, _, S = raw(m, {'TABLE_NAME': 'T', 'TABLE_TYPE': 'EIGENVALUEMODE'}); H, D = sub(S, 'EIGENVALUE'); e = []; w = []; i, f, t, q = col(H, 'Mode'), col(H, 'Frequency(cycle'), col(H, 'Period'), col(H, 'Tolerance')
    R = [{'mode': int(num(r[i])), 'frequency_Hz': num(r[f]), 'period_s': num(r[t])} for r in D]; o = {'modes': R[:60], 'number_of_modes': len(R)}
    if any(None in r.values() for r in R): e.append('A frequency is not a number.')
    elif any(b['frequency_Hz'] < a['frequency_Hz']*.999 for a, b in zip(R, R[1:])): w.append('The frequencies do not rise from mode to mode.')
    if R and not any(None in r.values() for r in R):
        if R[0]['frequency_Hz'] < .05: e.append('The first frequency is almost zero (%g Hz): part of the structure is loose.' % R[0]['frequency_Hz'])
        if any(r['frequency_Hz'] > 1e-9 and abs(r['frequency_Hz']*r['period_s']-1) > .02 for r in R): e.append('Frequency and period do not belong together.')
    if any((num(r[q]) or 0) > 1e-3 for r in D): w.append('Some modes did not converge well (tolerance above 0.001).')
    try:
        H, D = next(v for k, v in S.items() if 'MASS' in k and any('(%)' in h for h in v[0])); s = {d: max(num(r[col(H, 'TRAN-%sSUM' % d)]) or 0 for r in D) for d in 'XYZ'}; o['mass_in_modes_percent'] = s; k = {d: [num(r[col(H, 'TRAN-%sMASS' % d)]) or 0 for r in D] for d in 'XYZ'}
        o['strongest_mode'] = {d: {'mode': int(np.argmax(v))+1, 'percent': max(v)} for d, v in k.items()}
        for d, v in s.items():
            if v < 90: w.append('Only %.1f %% of the mass in %s is in the modes. IRC:6 needs 90 %%: ask for more modes, or Ritz vectors.' % (v, d))
    except StopIteration: w.append('MIDAS gave no mass participation; the 90 % check was not made.')
    if case:                                                            # Rayleigh: frequency from the sag under the same weight
        M = checks.Model(m); N = loads.masses(M, {case: 1}); H, D = results.table(m, 'DISPLACEMENTG', [case+'(ST)']); U = {int(num(r['Node'])): num(r['DZ']) for r in results.named(H, D, ['Node', 'DZ']) if num(r['Node']) is not None}; a = sum(w_*abs(U.get(n, 0)) for n, w_ in N.items()); b = sum(w_*U.get(n, 0)**2 for n, w_ in N.items())
        if b <= 0: raise MidasError('Case %s gives no sag; no hand check possible.' % case)
        hand = math.sqrt(9.806*a/b)/2/math.pi; o['hand_check'] = {'method': 'Rayleigh, from the sag under '+case, 'frequency_Hz': round(hand, 4)}
        near = min((r['frequency_Hz'] for r in R), key=lambda x: abs(x-hand)); o['hand_check'].update(nearest_mode_Hz=near, difference_percent=round((near/hand-1)*100, 2))
        if abs(near/hand-1) > .1: w.append('No mode is within 10 %% of the hand value. Is the mass in the model the same as the load %s?' % case)
    return o, e, w
def r_buckling(m):
    _, _, S = raw(m, {'TABLE_NAME': 'T', 'TABLE_TYPE': 'BUCKLINGMODE'}); H, D = sub(S, ''); i, v = col(H, 'Mode'), col(H, 'Eigenvalue'); R = [(int(num(r[i])), num(r[v])) for r in D]; e = []; w = []
    if any(x is None for _, x in R): raise MidasError('A buckling factor is not a number.')
    P = [x for x in R if x[1] > 0]; o = {'factors': [{'mode': a, 'factor': b} for a, b in R[:60]], 'lowest_positive': min((x[1] for x in P), default=None)}
    if not P: e.append('No positive buckling factor: the loads do not press this structure, or the settings are wrong.')
    else:
        l = o['lowest_positive']
        if l < 1: e.append('The structure buckles below the applied load (factor %.3g).' % l)
        elif l < 10: w.append('Factor %.3g is below 10: second order effects should be looked at (P-Delta or geometric nonlinear analysis).' % l)
    if len(P) < len(R): w.append('Negative factors mean buckling under loads in the opposite direction.')
    return o, e, w
def r_spectrum(m, cases):
    L = [r.get('NAME') for r in m.table('SPLC').values()]; C = [c+'(RS)' for c in cases or L]
    if not C: raise MidasError('The model has no response spectrum case.')
    bad = [c for c in cases or [] if c not in L]
    if bad: raise MidasError('No spectrum case '+', '.join(bad))
    R = results.reactions(m, C); fn = {r.get('NAME'): max(a['VALUE'] for a in r.get('aFUNC') or [{'VALUE': 0}])*(r.get('SCALE') or 1) for r in m.table('SPFC').values()}; o = {'cases': {}}; e = []; w = []; eo, ee, ew = r_eigen(m); w += ew; e += ee; o['mass_in_modes_percent'] = eo.get('mass_in_modes_percent')
    for r in m.table('SPLC').values():
        n = r.get('NAME')
        if n+'(RS)' not in C: continue
        q = R.get(n)
        if not q: e.append('No reactions for '+n); continue
        v = np.abs(np.array(list(q.values()))); o['cases'][n] = {'sum_of_reactions_without_sign_kN': [round(x, 2) for x in v[:, :3].sum(0)], 'largest_reaction_kN': [round(x, 2) for x in v[:, :3].max(0)], 'highest_spectrum_value_g': round(sum(fn.get(f, 0) for f in r.get('aFUNCNAME') or [])*(r.get('SCALE') or 1), 4)}
        if v[:, :3].max() < 1e-9: e.append(n+': all reactions are zero. Mass, spectrum or direction is missing.')
    w.append('Spectrum results have no sign and belong to different moments: they must be combined with both signs, and reactions of one case do not balance.'); return o, e, w
def r_history(m, case, what, numbers, start, end, every, unit_dist='m'):
    C = {(r.get('COMMON') or {}).get('NAME'): r['COMMON'] for r in m.table('THIS').values() if r.get('COMMON')}
    if case not in C: raise MidasError('No time history case %s. Cases: %s' % (case, ', '.join(C) or 'none'))
    c = C[case]; end = end or c['ENDTIME']; T = {'displacement': 'TH_DISP', 'velocity': 'TH_VELOCITY', 'acceleration': 'TH_ACCEL', 'beam_force': 'TH_BEAMFORCE', 'beam_stress': 'TH_BEAMSTRESS', 'plate_force': 'TH_PLATE_UNIT_FORCE'}[what]
    a = {'TEXT_TYPE': T, 'NODE_ELEMS': {'KEYS': numbers}, 'TH_CASE_NAME': [case], 'STEP': {'FROM': start, 'TO': end, 'STEPS': every}}
    if what in ('displacement', 'velocity', 'acceleration'): a['REF_PT'] = 'Ground'
    H, D, _ = raw(m, a, '/post/TEXT'); t = col(H, 'Time'); k = col(H, 'Node', 'Elem'); part = H.index('Part') if 'Part' in H else None; o = {'case': case, 'rows': len(D), 'extremes': {}}; e = []; w = []; got = {int(num(r[k])) for r in D if num(r[k]) is not None}
    if set(numbers)-got: e.append('No rows for '+checks.some(sorted(set(numbers)-got)))
    for i, h in enumerate(H):
        if h in ('Index', 'Load', 'Part') or i in (t, k): continue
        V = [(num(r[i]), r) for r in D]
        if any(v is None for v, _ in V): e.append(h+' holds values that are not numbers'); continue
        at = lambda r: {'number': int(num(r[k])), 'time_s': num(r[t]), **({'part': r[part]} if part is not None else {})}; hi, lo = max(V, key=lambda z: z[0]), min(V, key=lambda z: z[0]); o['extremes'][h] = {'max': hi[0], 'at_max': at(hi[1]), 'min': lo[0], 'at_min': at(lo[1])}
        if V and max(abs(hi[0]), abs(lo[0])) > 0 and max(abs(v) for v, r in V if num(r[t]) >= end-(end-start)*.05-1e-9) > .9*max(abs(hi[0]), abs(lo[0])) and len({num(r[t]) for _, r in V}) > 20: w.append('%s is still near its largest value at the end: the time is perhaps too short.' % h)
    return o, e, w
def r_losses(m, stage, groups):
    st = [r.get('NAME') for r in m.table('STAG').values()]; g = groups or [r.get('NAME') for r in m.table('TDGR').values()]; e = []; w = []; o = {'stage': stage or (st[-1] if st else None), 'groups': {}}
    if not g or not o['stage']: raise MidasError('Tendon losses need a tendon group and a construction stage. The model has %d groups and %d stages.' % (len(g), len(st)))
    if stage and stage not in st: raise MidasError('No stage '+stage)
    for x in g:
        try: H, D, _ = raw(m, {'TABLE_NAME': 'T', 'TABLE_TYPE': 'TNDN_LOSS_FORCE', 'ADDITIONAL': {'SET_TENDON_PARAMS': {'TENDON_GROUP': x, 'STAGE': o['stage']}}})
        except MidasError as q: e.append('%s: %s' % (x, q)); continue
        a = col(H, 'Force(AfterImmediateLoss)'); r = next((i for i, h in enumerate(H) if 'AfterAllLoss' in h), None); A = [num(q[a]) for q in D]
        if None in A or min(A) <= 0: e.append(x+': the force after immediate loss is not a positive number everywhere.'); continue
        v = o['groups'][x] = {'after_immediate_loss_kN': {'largest': max(A), 'smallest': min(A)}}
        if r is None: w.append(x+': MIDAS gave no column for all losses.'); continue
        Q = [num(q[r]) for q in D]
        if None in Q: e.append(x+': the ratio after all losses is not a number.'); continue
        if max(Q) > 1.5: Q = [q/100 for q in Q]                          # some versions write percent
        v['time_dependent_loss_percent'] = {'largest': round((1-min(Q))*100, 2), 'smallest': round((1-max(Q))*100, 2)}; v['force_after_all_losses_kN'] = {'largest': round(max(p*q for p, q in zip(A, Q)), 1), 'smallest': round(min(p*q for p, q in zip(A, Q)), 1)}
        if min(Q) < .6: w.append('%s: more than 40 %% loss with time. Check creep, shrinkage and the durations.' % x)
        if max(Q) > 1.02: w.append(x+': force grows with time at some place. Look at the deck slab stage and the time settings.')
        if max(Q) > .9999 and min(Q) > .9999: w.append(x+': no loss with time at all. Are creep, shrinkage and relaxation switched on?')
    return o, e, w
def r_stages(m, expected):
    st = [r.get('NAME') for r in m.table('STAG').values()]
    if not st: raise MidasError('The model has no construction stages.')
    H, D, _ = raw(m, {'TABLE_NAME': 'T', 'TABLE_TYPE': 'REACTIONG', 'OPT_CS': True}); n, l, z = col(H, 'Node'), col(H, 'Load'), col(H, 'FZ'); s = H.index('Stage') if 'Stage' in H else None; k = H.index('Step') if 'Step' in H else None; X = {}; e = []; w = []
    if s is None: raise MidasError('The answer has no stage column; stages could not be told apart.')
    for r in D:
        if num(r[n]) is None or re.search('max|min', str(r[s])+str(r[k] if k is not None else ''), re.I): continue
        v = num(r[z])
        if v is None: e.append('Stage %s: a reaction is not a number.' % r[s]); continue
        q = X.setdefault(str(r[s]), {}).setdefault(re.sub(r'\(CS\)$', '', str(r[l])).strip(), {}); key = str(r[k]) if k is not None else ''; q[key] = q.get(key, 0)+v
    O = {a: {b: round(list(c.values())[-1], 2) for b, c in q.items()} for a, q in X.items()}; o = {'sum_of_FZ_kN_last_step': O, 'stages_in_model': st}
    miss = [a for a in st if not any(a == b or b.startswith(a+':') or b.startswith(a+'(') for b in X)]
    if miss: e.append('No results for the stages '+', '.join(miss))
    last = list(O.values())[-1] if O else {}; tot = next((v for a, v in last.items() if a.lower() == 'summation'), None); self_ = {a: v for a, v in last.items() if re.search('primary|creep|shrink', a, re.I)}
    for a, v in self_.items():
        if tot and abs(v) > .005*abs(tot): e.append('%s gives a total reaction of %.1f kN; it must be zero, because prestress, creep and shrinkage hold themselves in balance.' % (a, v))
    if expected is not None:
        if tot is None: w.append('No "Summation" row; the hand total was not compared.')
        elif abs(tot-expected) > .01*abs(expected): e.append('Total reaction of the last stage %.1f kN, hand value %.1f kN.' % (tot, expected))
        else: o['hand_total'] = 'agrees'
    return o, e, w
def r_moving(m, cases, hand):
    L = [r.get('NAME') or r.get('LCNAME') for r in (m.table('MVLDid') or m.table('MVLD')).values()]; C = cases or L; e = []; w = []; o = {'cases': {}}
    if not C: raise MidasError('The model has no moving load case.')
    bad = [c for c in C if c not in L]
    if bad: raise MidasError('No moving load case %s. Cases: %s' % (', '.join(bad), ', '.join(L)))
    H, D = results.table(m, 'BEAMFORCE', ['%s(MV:%s)' % (c, x) for c in C for x in ('max', 'min')]); R = results.named(H, D, ['Elem', 'Load', 'Part', 'Shear-z', 'Moment-y']); B = {}
    for r in R:
        n, _, x = results.base(r['Load']); a, b = num(r['Shear-z']), num(r['Moment-y'])
        if a is None or b is None: e.append('Element %s: a value is not a number.' % r['Elem']); continue
        B.setdefault(n, {}).setdefault(x or ('max' if b >= 0 else 'min'), []).append((a, b, r['Elem'], r['Part']))
    for c in C:
        q = B.get(c)
        if not q: e.append('No results for '+c); continue
        M = max((v for x in q.values() for v in x), key=lambda v: v[1]); V = max((v for x in q.values() for v in x), key=lambda v: abs(v[0])); N = min((v for x in q.values() for v in x), key=lambda v: v[1]); o['cases'][c] = {'largest_moment_kNm': M[1], 'at': 'element %s %s' % M[2:], 'smallest_moment_kNm': N[1], 'largest_shear_kN': abs(V[0]), 'shear_at': 'element %s %s' % V[2:]}
        if max(abs(M[1]), abs(N[1]), abs(V[0])) < 1e-6: e.append(c+': all forces are zero. The lanes do not touch the structure.')
        if hand and M[1] > hand*1.02: e.append('%s: one girder gets %.0f kNm, more than the whole hand moment %.0f kNm.' % (c, M[1], hand))
        if hand and M[1] < .1*hand: w.append('%s: the largest girder moment is only %.0f %% of the hand moment.' % (c, 100*M[1]/hand))
    if hand is None: w.append('No hand moment was given (midas_vehicle_library gives it for a simple span; times lanes, impact and congestion).')
    return o, e, w
def r_nonlinear(m, path, cases):
    import solverlog
    o = {}; e = []; w = []; n = m.table('NLCT'); d = m.table('PDEL')
    if not n and not d: raise MidasError('The model has no nonlinear or P-Delta settings.')
    C = cases or [i['LCNAME'] for r in [*n.values(), *d.values()] for k in ('NEWTON_ITEMS', 'ARCLEN_ITEMS', 'DISPCT_ITEMS', 'PDEL_CASES') for i in r.get(k) or []]; H, D = results.table(m, 'DISPLACEMENTG', [c+'(ST)' for c in C]); o['largest_displacement_m'] = {}
    for r in results.named(H, D, ['Node', 'Load', 'DX', 'DY', 'DZ']):
        v = [num(r[k]) for k in ('DX', 'DY', 'DZ')]
        if None in v: e.append('Node %s: a displacement is not a number.' % r['Node']); continue
        c = results.base(r['Load'])[0]; s = math.sqrt(sum(x*x for x in v)); q = o['largest_displacement_m'].get(c, {'value': -1})
        if s > q['value']: o['largest_displacement_m'][c] = {'value': s, 'node': r['Node']}
    miss = [c for c in C if c not in o['largest_displacement_m']]
    if miss: e.append('No results for '+', '.join(miss))
    if path:
        q = solverlog.read(path); o['solver'] = {k: q[k] for k in ('verdict', 'counts', 'lines')}
        if q['counts']['no_convergence'] or q['counts']['error'] or q['counts']['instability']: e.append('The solver file has lines about errors or missing convergence.')
    else: w.append('Convergence was not checked: give model_path, so that the solver file can be read.')
    w.append('Do not add these results in combinations.'); return o, e, w
