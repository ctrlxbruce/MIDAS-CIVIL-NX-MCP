"""Load combinations written straight into the open model. Factors: IRC:6-2017 Table B.2 (strength) and Table B.3 (serviceability) of Amendment 8; special vehicle clause 204.5.4."""
import itertools, math, re
from midas_client import MidasError, MidasUnknownState
GROUPS = {'dead': 'Self weight, slab, crash barrier (SIDL except surfacing)', 'surfacing': 'Wearing coat', 'earth': 'Earth pressure', 'water': 'Water current, wave', 'shrinkage': 'Shrinkage and creep (SLS only)', 'settlement': 'Settlement (SLS only)', 'prestress': 'Prestress (SLS only)',
          'live': 'Carriageway live load: the cases are alternatives (envelope)', 'live_congested': 'Live load with the congestion factor (cl. 204.4): no braking, no temperature with it', 'special': 'Special vehicle', 'footway': 'Footway live load, and the 5 kN/m2 beside a single Class A lane: added to the live load', 'braking': 'Braking, tractive, centrifugal: act together, both signs', 'surcharge': 'Live load surcharge', 'temperature': 'Uniform temperature rise and fall: alternatives', 'gradient': 'Temperature gradient + and -: alternatives',
          'wind': 'Horizontal wind: the cases act together, both signs', 'wind_vertical': 'Vertical wind, both signs', 'wind_live': 'Wind on the live load: together with the wind, only in combinations with traffic', 'wind_alone': 'Full wind above 36 m/s: only without live load', 'wind_alone_vertical': 'The vertical part of it', 'seismic_l': 'Earthquake along the bridge', 'seismic_t': 'Earthquake across', 'seismic_v': 'Earthquake vertical', 'leave_out': 'Not used in any combination'}
BYTYPE = {'D': 'dead', 'DC': 'dead', 'DW': 'surfacing', 'PS': 'prestress', 'BRK': 'braking', 'BK': 'braking', 'CF': 'braking', 'T': 'temperature', 'TPG': 'gradient', 'W': 'wind', 'WL': 'wind_live', 'CR': 'shrinkage', 'SH': 'shrinkage', 'STL': 'settlement', 'EP': 'earth', 'EH': 'earth', 'LS': 'surcharge'}
CODES = {'LCOM-CONC': ['CBC', 'CB'], 'LCOM-STEEL': ['CBS', 'CB'], 'LCOM-GEN': ['CB']}
TAG, OWN = '[MCP-IRC6]', '[MCP-USER]'

STAGETYPE = {'CS': 'Construction Stage Load (CS)', 'TCS': 'Transient Construction Stage Load (TCS)'}
def only_static(m, C):
    """Combinations hold no construction stage: neither a stage result (CS) nor a static case of the type construction stage load. Stages come last and have their own results."""
    typ = {str(r.get('NAME')): r.get('TYPE') for r in m.table('STLD').values()}
    a = sorted({n for c in C for k, n, _ in c['terms'] if k == 'CS'}); b = sorted({n for c in C for k, n, _ in c['terms'] if k == 'ST' and typ.get(n) in STAGETYPE})
    if a: raise MidasError('Construction stage results do not go into load combinations: %s. Use the static load case (ST) in its place. Nothing was written.' % ', '.join(x+'(CS)' for x in a))
    if b: raise MidasError('These load cases have the type construction stage load: %s. They do not go into load combinations. Use the static load case of the same load (type D, DC, DW, PS ...) in its place. Nothing was written.' % ', '.join(b))
def stage_cases(m, used=()):
    """(load cases of the type construction stage load, those among them without a static case of the same kind in the combinations)"""
    staged = [str(r.get('NAME')) for r in m.table('STLD').values() if r.get('TYPE') in STAGETYPE]
    missing = []
    for name in staged:
        group = guess(name, 'USER')[0]
        if group in (None, 'leave_out'):
            continue
        if group not in used:
            missing.append((name, group))
        elif group == 'dead' and isinstance(used, dict):
            # A single Self Weight case cannot cover every staged dead action.
            for pattern in (r'\b(?:wet\s+conc\w*|slab)\b', r'\b(?:cb|barrier|parapet)\b'):
                if re.search(pattern, name, re.I) and not any(
                        re.search(pattern, case, re.I) for case in used[group]):
                    missing.append((name, group))
                    break
    return staged, missing
def seismic(name, d='', angle=0):
    n = name.lower()
    if re.search(r'vert|[-_ ](v|z)\b', n) or d == 'Z': return 'seismic_v'
    if re.search(r'trans|[-_ ](t|y)\b', n): return 'seismic_t'
    if re.search(r'long|[-_ ](l|x)\b', n): return 'seismic_l'
    return {0: 'seismic_l', 90: 'seismic_t'}.get(abs(round(float(angle or 0))) % 180) if d == 'XY' else None
def guess(name, typ):
    n = name.lower()
    if typ in STAGETYPE: return 'leave_out', 'load type %s: only for the stages, in no combination' % STAGETYPE[typ]
    if 'mass' in n: return 'leave_out', 'looks like a load for seismic mass only'
    g = BYTYPE.get(typ)
    if typ in ('D', 'DC', 'USER'):              # these types are often used for every load, so the name is read too
        for k, r in (('surfacing', r'wearing|surfacing|\bwc\b'), ('prestress', r'prest|tendon'), ('settlement', r'settle'), ('shrinkage', r'shrink|creep'), ('earth', r'earth pr'), ('surcharge', r'surcharge'), ('braking', r'brak|centrif'), ('gradient', r'gradient|tpg'), ('temperature', r'temp'), ('wind', r'wind'), ('dead', r'self|dead|\bsw\b|\bdl\b|sidl|barrier|slab|conc')):
            if re.search(r, n): g = k; break
    if g is None and re.search(r'footway|footpath|pedestrian|ll remaining', n): g = 'footway'
    if g is None and typ == 'L': return None, None
    if typ == 'E' or (typ == 'USER' and re.search(r'\beq\b|seism|earthq', n)): g = seismic(name)
    if g == 'wind' and re.search(r'uplift|vert', n): g = 'wind_vertical'
    if g in ('wind', 'wind_vertical') and re.search(r'no ?ll|no live|without l', n): g = g.replace('wind', 'wind_alone', 1)
    return g, None

def cases(m):
    """[(name with type, group or None, reason)] of every load case in the open model"""
    o = []
    for r in m.table('STLD').values(): g, w = guess(str(r.get('NAME')), r.get('TYPE')); o.append(('%s(ST)' % r.get('NAME'), g, w or 'load type %s' % r.get('TYPE')))
    for r in m.table('MVLDid').values(): n = str(r.get('LCNAME')); s = re.search(r'\bSV\b|special', n, re.I); f = re.search(r'fatigue|\bfat\b', n, re.I); o.append((n+'(MV)', 'leave_out' if f else 'special' if s else 'live_congested' if re.search(r'\bCF\b|congest', n) else 'live', 'fatigue: only the stress range counts, in no combination' if f else 'moving load case'))
    for r in m.table('SPLC').values(): n = str(r.get('NAME')); o.append((n+'(RS)', seismic(n, r.get('DIR'), r.get('ANGLE')), 'direction %s, angle %s' % (r.get('DIR'), r.get('ANGLE'))))
    for r in m.table('SMLC').values(): o.append(('%s(SM)' % r.get('NAME'), 'settlement', 'settlement case'))
    return o
def assign(all_cases, mapping):
    known = [c for c, _, _ in all_cases]; G = {k: [] for k in GROUPS}; given = {}
    for g, L in (mapping or {}).items():
        if g not in GROUPS: raise MidasError('Unknown load group "%s". Groups: %s' % (g, ', '.join(GROUPS)))
        for c in L:
            if c.endswith('(CS)') and g != 'leave_out': raise MidasError('Construction stage results do not go into load combinations: %s. Use the static load case (ST).' % c)
            if c not in known and not re.search(r'\((CS|TH)\)$', c): raise MidasError('Load case "%s" is not in the model. Cases: %s' % (c, ', '.join(known)))
            if c in given: raise MidasError('"%s" is in two groups' % c)
            given[c] = g; G[g].append(c)
    for c, g, _ in all_cases:
        if c not in given and g: G[g].append(c)
    return {k: v for k, v in G.items() if v}, [c for c, g, _ in all_cases if c not in given and not g]

def irc(G, prefix='IRC-', prestress=None, gradient_uls=False):
    """List of combinations; terms are (kind, name, factor) and kind '@' points to an earlier combination."""
    C = []; split = lambda c: re.fullmatch(r'(.*)\((ST|MV|RS|SM|CS|TH)\)', c).groups()[::-1]; ref = lambda g: [split(c) for c in G.get(g, [])]
    def add(name, terms, text, act='STRENGTH', env=0, serv=0):
        terms = [t for t in terms if t[2]]; C.append({'name': prefix+name, 'active': act, 'type': env, 'serv': serv, 'desc': '%s %s' % (TAG, text), 'terms': terms}); return ('@', prefix+name)
    mul = lambda refs, f: [(a, n, f) for a, n in refs]
    def either(name, refs, text): return refs if len(refs) < 2 else [add(name, mul(refs, 1), 'Envelope: '+text, env=1)]
    def both(name, refs, text): return either(name, [add(name+'-P', mul(refs, 1), text+' +'), add(name+'-N', mul(refs, -1), text+' -')], text) if refs else []
    LL = either('LL', ref('live'), 'live load'); SV = either('LL-SV', ref('special'), 'special vehicle'); BR = both('BRK', ref('braking'), 'braking'); FT, SU = ref('footway'), ref('surcharge')
    TU = either('TEMP-U', ref('temperature'), 'uniform temperature'); TG = either('TEMP-G', ref('gradient'), 'temperature gradient'); T = TU+TG
    if TU and TG: T = [add('TEMP', mul(T, 1), 'Uniform temperature + gradient')]
    TS, T = T, T if gradient_uls else TU                                    # IRC:112 cl. 7.3 (4): no gradient in the ultimate limit state, but in service
    def windy(tag, H, V, text): return either(tag, [add('%s-%d' % (tag, i), mul(H, h)+mul(V, v), '%s, signs %+d horizontal, %+d vertical' % (text, h, v)) for i, (h, v) in enumerate(itertools.product((1, -1) if H else (1,), (1, -1) if V else (1,)), 1)], text.lower()) if H or V else []
    W = windy('WIND', ref('wind')+ref('wind_live'), ref('wind_vertical'), 'Wind'); WA = windy('WINDX', ref('wind_alone'), ref('wind_alone_vertical'), 'Wind without traffic') or (windy('WINDX', ref('wind'), ref('wind_vertical'), 'Wind without traffic') if ref('wind_live') else W); LC = either('LLCF', ref('live_congested'), 'live load with congestion')
    SF = ref('surfacing'); SS = [add('SURF', [add('SURF-A', mul(SF, 1.2), 'Surfacing adding')+(1,), add('SURF-R', mul(SF, 1), 'Surfacing relieving')+(1,)], 'Surfacing 1.2 or 1.0, the worse one', act='SERVICE', env=1)] if SF else []
    L = lambda f: mul(LL+BR+FT, f)
    def perm(a, s=False): return mul(ref('dead'), a and 1.35 or 1)+mul(ref('surfacing'), a and 1.75 or 1)+mul(ref('earth'), 1.5 if a and not s else 1)+mul(ref('water'), 1)
    U = []; carriage = LL+BR+FT
    for a, x in ((1, ''), (0, '-MIN')):
        t = 'ULS basic, permanent loads '+('adding' if a else 'relieving')
        if carriage:
            if T or not W: U.append(add('U1-LL'+('-TEMP' if T else '')+x, perm(a)+L(1.5)+mul(SU, 1.2)+mul(T, .9), t+', live load leading'))
            if W: U.append(add('U2-LL-WIND'+x, perm(a)+L(1.5)+mul(SU, 1.2)+mul(W, .9), t+', live load leading, wind'))
        if T: U.append(add('U3-TEMP'+x, perm(a)+mul(T, 1.5)+L(1.15)+mul(SU, 1.2), t+', temperature leading'))
        if W: U.append(add('U4-WIND'+x, perm(a)+mul(W, 1.5)+L(1.15)+mul(SU, 1.2), t+', wind leading'))
        if SV: U.append(add('U5-SV'+x, perm(a)+mul(SV, 1.15)+mul(TU, .9), t+', special vehicle, cl. 204.5.4'))
        U.append(add('U6-DL'+x, perm(a), t+' only'))
        if WA: U.append(add('U7-WIND-DL'+x, perm(a)+mul(WA, 1.5), t+', wind without live load'))
        if LC: U.append(add('U9-CF'+x, perm(a)+mul(LC+FT, 1.5)+mul(SU, 1.2)+mul(W, .9), t+', congestion, cl. 204.4'))
        if LC and W: U.append(add('U10-CF-WIND'+x, perm(a)+mul(LC+FT, 1.15)+mul(SU, 1.2)+mul(W, 1.5), t+', wind leading, congestion'))
    E = {k: ref('seismic_'+k) for k in 'ltv' if ref('seismic_'+k)}
    for a, x in ((1, ''), (0, 'M')):
        for lead in E:
            for i, s in enumerate(itertools.product((1, -1), repeat=len(E)), 1):
                e = [t for (k, r), z in zip(E.items(), s) for t in mul(r, z*(1.5 if k == lead else .45))]
                U.append(add('U8%s-EQ%s%d' % (x, lead.upper(), i), perm(a, True)+e+(L(.2)+mul(SU, .2) if a else [])+mul(T, .5), 'ULS seismic, %s leading, permanent loads %s' % (lead.upper(), 'adding' if a else 'relieving')))
    add('ULS-ENV', mul(U, 1), 'Envelope of all ULS', env=1)
    P = [('-PMIN', prestress[0]), ('-PMAX', prestress[1])] if G.get('prestress') and prestress and prestress[0] != prestress[1] else [('', prestress[0] if prestress else 0)]; R, F, Q = [], [], []
    for x, p in P:
        perm_ = mul(ref('dead'), 1)+mul(SS, 1)+mul(ref('earth')+ref('shrinkage')+ref('settlement'), 1)+mul(ref('prestress'), p); wat = mul(ref('water'), 1)
        for K, k, t, serv, ll, la, tl, ta, su, sv in ((R, 'R', 'SLS rare', 0, 1, .75, 1, .6, .8, 1), (F, 'F', 'SLS frequent', 2, .75, .2, .6, .5, 0, .75)):
            z = dict(act='SERVICE', serv=serv)
            if carriage:
                if TS or not W: K.append(add(k+'1-LL'+('-TEMP' if TS else '')+x, perm_+wat+L(ll)+mul(SU, su)+mul(TS, ta), t+', live load leading', **z))
                if W: K.append(add(k+'2-LL-WIND'+x, perm_+wat+L(ll)+mul(SU, su)+mul(W, ta), t+', live load leading, wind', **z))
            if TS: K.append(add(k+'3-TEMP'+x, perm_+wat+mul(TS, tl)+L(la)+mul(SU, su), t+', temperature leading', **z))
            if W: K.append(add(k+'4-WIND'+x, perm_+wat+mul(W, tl)+L(la)+mul(SU, su), t+', wind leading', **z))
            if SV: K.append(add(k+'5-SV'+x, perm_+wat+mul(SV, sv)+mul(TU, ta), t+', special vehicle, cl. 204.5.4', **z))
            K.append(add(k+'6-DL'+x, perm_+wat, t+', permanent loads only', **z))
            if ref('wind_alone'): K.append(add(k+'7-WIND-DL'+x, perm_+wat+mul(WA, tl), t+', wind without live load', **z))
            if LC: K.append(add(k+'9-CF'+x, perm_+wat+mul(LC+FT, ll)+mul(SU, su)+mul(W, ta), t+', congestion, cl. 204.4', **z))
        Q.append(add('QP'+x, perm_+mul(TS, .5), 'SLS quasi-permanent', act='SERVICE', serv=1))
    for n, K, serv in (('SLS-RARE', R, 0), ('SLS-FREQ', F, 2), ('SLS-QP', Q, 1)): add(n, mul(K, 1), 'Envelope '+n, act='SERVICE', env=1, serv=serv)
    return check(C)

ISTAG = '[MCP-IS]'
ISGROUPS = {'dead': 'Self weight, slab, finishes, walls: act together', 'earth_water': 'Earth and liquid pressure: act together, never reduced to 0.9', 'live': 'Floor live loads: act together', 'roof_live': 'Roof live load: not together with wind or earthquake', 'wind': 'Every case is one wind direction with its own signs', 'earthquake_x': 'Alternatives, both signs', 'earthquake_y': 'Alternatives, both signs'}
def building(G, code, prefix='IS-', cross=True, reverse_wind=False):
    """Combinations of IS 456:2000 Table 18 or IS 800:2007 Table 4 with the earthquake directions of IS 1893"""
    split = lambda c: re.fullmatch(r'(.*)\((ST|MV|RS|SM|CS|TH)\)', c).groups()[::-1]; R = lambda g: [split(c) for c in G.get(g, [])]; C = []; cnt = {}
    mul = lambda refs, f: [(a, n, round(f*k, 6)) for a, n, k in refs]; one = lambda g: [(a, n, 1) for a, n in R(g)]
    def add(tag, text, *parts):
        terms = [t for q in parts for t in q if t[2]]
        if terms: cnt[tag] = cnt.get(tag, 0)+1; C.append({'name': '%s%s%d' % (prefix, tag, cnt[tag]), 'active': 'STRENGTH' if tag == 'U' else 'SERVICE', 'type': 0, 'serv': 0, 'desc': '%s %s' % (ISTAG, text), 'terms': terms})
    D, H, L, RL = one('dead'), one('earth_water'), one('live'), one('roof_live'); W = [[(a, n, s)] for a, n in R('wind') for s in ((1, -1) if reverse_wind else (1,))]; X, Y = R('earthquake_x'), R('earthquake_y'); E = []
    for P, Q in ((X, Y), (Y, X)):
        for a, n in P:
            for s in (1, -1):
                if cross and Q: E += [[(a, n, s), (b, m, .3*t)] for b, m in Q for t in (1, -1)]
                else: E.append([(a, n, s)])
    add('U', '1.5 DL + 1.5 LL', mul(D+H, 1.5), mul(L+RL, 1.5)); add('S', 'DL + LL', D+H, L+RL)
    for q, S in (('WL', W), ('EL', E)):
        for w in S:
            add('U', '1.2 (DL + LL + %s)' % q, mul(D+H, 1.2), mul(L, 1.2), mul(w, 1.2)); add('U', '1.5 (DL + %s)' % q, mul(D+H, 1.5), mul(w, 1.5)); add('U', '0.9 DL + 1.5 %s' % q, mul(D, .9), mul(H, 1.5), mul(w, 1.5))
            if code == 'IS 800' and L: add('U', '1.2 (DL + LL) + 0.6 %s' % q, mul(D+H, 1.2), mul(L, 1.2), mul(w, .6))
            add('S', 'DL + %s' % q, D+H, w)
            if L: add('S', 'DL + 0.8 LL + 0.8 %s' % q, D+H, mul(L, .8), mul(w, .8))
    if len(C) > 600: raise MidasError('%d combinations are too many. Give fewer earthquake or wind cases, or cross_30_percent=false.' % len(C))
    for tag, n, t in (('U', 'ULS-ENV', 'STRENGTH'), ('S', 'SLS-ENV', 'SERVICE')): L_ = [c['name'] for c in C if c['name'].startswith(prefix+tag)]; C.append({'name': prefix+n, 'active': t, 'type': 1, 'serv': 0, 'desc': ISTAG+' envelope', 'terms': [('@', x, 1) for x in L_]})
    return check(C)
def check(C):
    seen = set()
    for c in C:
        if len(c['name']) > 20: raise MidasError('Combination name longer than 20 characters: %s. Use a shorter prefix.' % c['name'])
        if c['name'] in seen: raise MidasError('Two combinations with the name '+c['name'])
        if not c['terms']: raise MidasError('Combination %s has no loads' % c['name'])
        if len({t[:2] for t in c['terms']}) < len(c['terms']) and not c['type']: raise MidasError('A load case is used twice in '+c['name'])
        seen.add(c['name'])
    return C
def line(c): return ('%s = %s' % (c['name'], (' | ' if c['type'] else ' + ').join('%g %s' % (f, n) for _, n, f in c['terms']))).replace('+ -', '- ')
def mct(C, kind):
    o = ['*LOADCOMB    ; Combinations']
    for c in C:
        o.append('   NAME=%s, %s, %s, 0, %d, , %d, 0, 0, 1' % (c['name'], kind, c['active'], c['type'], c['serv'])); t = ['%s, %s, %g' % ({'CONC': 'CBC', 'STEEL': 'CBS', 'GEN': 'CB'}[kind] if a == '@' else a, n, f) for a, n, f in c['terms']]
        o += ['        '+', '.join(t[i:i+3]) for i in range(0, len(t), 3)]
    return '\n'.join(o)+'\n'

def wrong(want, got):
    """Difference between a combination that was sent and the one MIDAS gives back"""
    if not got: return 'not in the model'
    k = lambda a: '@' if str(a).startswith('CB') else a; s = sorted((k(x['ANAL']), x['LCNAME'], round(float(x['FACTOR']), 5)) for x in want['vCOMB']); g = sorted((k(x.get('ANAL')), str(x.get('LCNAME')), round(float(x.get('FACTOR') or 0), 5)) for x in got.get('vCOMB') or [])
    if s != g: return 'terms sent %s, model has %s' % (s[:6], g[:6])
    return next(('%s sent %r, model has %r' % (n, want[n], got.get(n)) for n in ('NAME', 'iTYPE') if want[n] != got.get(n)), None)

def compare(m, table, C, tag, overwrite, clean):
    """What writing would do: numbers, new, changed, old ones of ours that are no longer needed"""
    old = m.table(table); by = {str(r.get('NAME')): k for k, r in old.items()}; mine = {n for n, k in by.items() if str(old[k].get('DESC') or '').startswith(tag)}; names = {c['name'] for c in C}
    foreign = [n for n in names if n in by and n not in mine]
    if foreign and not overwrite: raise MidasError('These names are already used by combinations that this tool did not make: %s. Nothing was written. Use another prefix or name, or overwrite=true after the user agreed.' % ', '.join(sorted(foreign)[:10]))
    gone = [n for n in mine-names if clean(n)]; used = {str(t.get('LCNAME')) for k, r in old.items() if r.get('NAME') not in gone and r.get('NAME') not in names for t in r.get('vCOMB') or [] if str(t.get('ANAL')).startswith('CB')}
    top = max(map(int, old), default=0); ids = {}
    for c in C:
        if c['name'] in by: ids[c['name']] = by[c['name']]
        else: top += 1; ids[c['name']] = str(top)
    return {'old': old, 'ids': ids, 'new': [n for n in ids if n not in by], 'change': [n for n in ids if n in by], 'remove': {n: by[n] for n in gone if n not in used}, 'kept': sorted(set(gone) & used)}

def write(m, table, C, plan):
    old, ids = plan['old'], plan['ids']; made, changed, removed = [], [], []; path = '/db/'+table; deep = {}
    for c in C: deep[c['name']] = 1+max((deep.get(n, 0) for a, n, _ in c['terms'] if a == '@'), default=0)
    seen = [t['ANAL'] for r in old.values() for t in r.get('vCOMB') or [] if str(t.get('ANAL')).startswith('CB')]; codes = list(dict.fromkeys(seen[:1]+CODES[table])); known = {str(r.get('NAME')) for r in old.values()}
    if table != 'LCOM-GEN' and seen: codes = [x for x in codes if x != 'CB']+['CB']
    rec = lambda c, code: {'NAME': c['name'], 'ACTIVE': c['active'] if table == 'LCOM-CONC' else 'ACTIVE', 'iTYPE': c['type'], 'DESC': c['desc'][:60], 'vCOMB': [{'ANAL': code if a == '@' else a, 'LCNAME': n, 'FACTOR': f} for a, n, f in c['terms']]}
    def send(L, code):
        R = {ids[c['name']]: rec(c, code) for c in L}
        for verb, S in (('POST', {k: r for k, r in R.items() if k not in old and k not in made}), ('PUT', {k: r for k, r in R.items() if k in old or k in made})):
            if S: (made if verb == 'POST' else changed).extend(k for k in S if k not in made and k not in changed); m.call(verb, path, {'Assign': S})
        now = m.table(table); return ['%s: %s' % (r['NAME'], w) for k, r in R.items() for w in [wrong(r, now.get(k))] if w]
    try:
        for d in range(1, max(deep.values())+1):
            L = [c for c in C if deep[c['name']] == d]
            nested = any(a == '@' for c in L for a, _, _ in c['terms'])
            while True:
                try: bad = send(L, codes[0])
                except MidasUnknownState: raise
                except MidasError as e: bad = [str(e)]
                if not bad: break
                if not nested or len(codes) < 2: raise MidasError('MIDAS did not take the combinations as sent: '+'; '.join(bad[:4]))
                codes.pop(0)                  # MIDAS uses another code for "combination inside a combination"
            if nested: codes = codes[:1]
        now = m.table(table); lost = [k for k in old if k not in now or (k not in changed and now[k] != old[k])]
        if lost: raise MidasError('Other combinations of the model changed: '+', '.join(lost[:10]))
        for n, k in plan['remove'].items():
            m.call('DELETE', '%s/%s' % (path, k)); removed.append(k); now = m.table(table); lost = [x for x in old if x not in now and x not in removed]
            if lost: raise MidasError('Deleting %s also removed other combinations' % n)
    except MidasUnknownState as e: raise MidasUnknownState('%s The combinations may be half written. Look at the Load Combinations window before anything else.' % e)
    except MidasError as e:
        try:
            now = m.table(table)
            for k in reversed(made):
                if k in now: m.call('DELETE', '%s/%s' % (path, k))
            now = m.table(table); lost = {k: r for k, r in old.items() if k not in now}; diff = {k: r for k, r in old.items() if k in now and now[k] != r}
            if lost: m.call('POST', path, {'Assign': lost})
            if diff: m.call('PUT', path, {'Assign': diff})
            ok = m.table(table) == old
        except MidasError: ok = False
        raise MidasError('%s. %s' % (e, 'Everything was put back as before.' if ok else 'It could NOT all be put back: look at the Load Combinations window, or reopen the saved file.'))
    sent = {'NAME', 'ACTIVE', 'iTYPE', 'DESC', 'vCOMB', 'NO', 'bES', 'bCB'}; extra = sorted({x for k in ids.values() for x in now[k]}-sent)
    act = sorted({'%s became %s' % (rec(c, '')['ACTIVE'], now[ids[c['name']]].get('ACTIVE')) for c in C if now[ids[c['name']]].get('ACTIVE') != rec(c, '')['ACTIVE']})
    return {'added': len(plan['new']), 'changed': len(plan['change']), 'removed': list(plan['remove']), 'code_for_nested': codes[0], 'read_back': 'every name, factor and load case agrees with what was sent', 'active_type_changed_by_midas': act, 'other_keys_from_midas': extra}
