"""The calculation tools: every published example, then checks by a second method that shares no code with the tools (trial wedges, a stiffness frame, integration of stresses, equilibrium), then wrong input through the real server."""
import asyncio, math, os, sys
import numpy as np
from helper import Run
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import server, core, verify
from verify_cases import CASES
good, bad = [0], []
def t(name, ok, more=None):
    good[0] += bool(ok)
    if not ok: bad.append(name); print('FAIL verify', name, '' if more is None else str(more)[:500])
near = lambda a, b, p=.5: abs(a-b) <= p/100*max(abs(b), 1e-9)
call = verify.call
def wedge(phi, delta, alpha, beta, kh=0, kv=0):
    """Highest thrust of all plane wedges, by the triangle of forces: coefficient of 1/2 g H2"""
    p, d, a, b = map(math.radians, (phi, delta, alpha, beta)); T = np.linspace(b+1e-4, math.pi/2-1e-4, 60001); A = .5*np.cos(T-a)*math.cos(a-b)/(math.cos(a)**2*np.sin(T-b)); W = A*(1+kv); c = np.cos(T-p-d-a); P = np.where(c > 1e-6, (W*np.sin(T-p)+A*(1+kv)*kh*np.cos(T-p))/np.maximum(c, 1e-6), 0); return 2*P.max()
def stiff(spans, over, a, n=20):
    """Continuous beam by the stiffness method, unit load at a: moment and shear functions from the reactions"""
    r9 = lambda v: round(float(v), 9)+0.0; a = r9(a); S = [0.0]+[r9(v) for v in np.cumsum(spans)]; X = sorted({a, r9(sum(spans)+over), r9(-over)}|set(S)); N = len(X); K = np.zeros((2*N, 2*N))
    for i, l in enumerate(np.diff(X)):
        k = np.array([[12, 6*l, -12, 6*l], [6*l, 4*l*l, -6*l, 2*l*l], [-12, -6*l, 12, -6*l], [6*l, 2*l*l, -6*l, 4*l*l]])/l**3; s = [2*i, 2*i+1, 2*i+2, 2*i+3]; K[np.ix_(s, s)] += k
    F = np.zeros(2*N); F[2*X.index(a)] = -1; fix = [2*X.index(s) for s in S]; free = [i for i in range(2*N) if i not in fix]; u = np.zeros(2*N); u[free] = np.linalg.solve(K[np.ix_(free, free)], F[free]); R = K@u-F; return S, [R[i] for i in fix]
async def main():
    for r in verify.run():
        for q in r['checks']: t('%s: %s' % (r['title'], q['what']), q['ok'], (q, r.get('error')))
    rng = np.random.default_rng(7); u = lambda a, b: float(rng.uniform(a, b))
    # earth pressure against trial wedges
    for i in range(12):
        phi, de, al, be, kh, kv = u(24, 42), u(0, 22), u(0, 10), u(0, 12), u(.02, .15), u(0, .06); o = call('irc_earth_pressure', dict(phi=phi, unit_weight=18, height=5, wall_friction=de, wall_lean=al, fill_slope=be, earthquake=dict(Ah=kh, Av=kv)))
        t('active wedge %d' % i, near(o['Ka'], wedge(phi, de, al, be), .02), (o['Ka'], wedge(phi, de, al, be))); w = max(wedge(phi, de, al, be, kh/(1+s*kv), s*kv) for s in (1, -1)); t('earthquake wedge %d' % i, near(o['earthquake']['Ca'], w, .02), (o['earthquake']['Ca'], w))
    # influence lines against the stiffness method
    import irc6
    for i in range(10):
        sp = [u(10, 50) for _ in range(rng.integers(1, 5))]; ov = u(.2, 2); x = u(.05, .95)*sum(sp); B = irc6.Beam(sp, ov, [x]); M, V = B.line('M', x), B.line('V', x)
        for a in [-ov, sum(sp)+ov]+[u(0, sum(sp)) for _ in range(3)]:
            j = int(np.argmin(abs(B.X-a))); a = float(B.X[j]); S, R = stiff(sp, ov, a); m = sum(r*(x-s) for r, s in zip(R, S) if s < x)-max(0, x-a); v = sum(r for r, s in zip(R, S) if s < x)-(a < x); t('influence line %d' % i, abs(M[j]-m) < 1e-6*sum(sp) and abs(V[j]-v) < 1e-6, (a, x, M[j], m, V[j], v))
            t('reactions %d' % i, all(abs(B.line('R', s)[j]-r) < 1e-6 for s, r in zip(S, R)))
    # temperature stresses that hold themselves in balance
    for i in range(6):
        S = [dict(top=0, bottom=.25, width=u(3, 14)), dict(top=.25, bottom=round(u(1.2, 3), 3), width=u(.4, 1.2))]; h = round(S[1]['bottom']+.25, 3); S.append(dict(top=S[1]['bottom'], bottom=h, width=u(1, 6))); Z = sorted({0, .15, .25, h}|{min(h, round(k*h/2000, 6)) for k in range(2001)}); zs = Z
        W = lambda z: next(s['width'] for s in S if s['top'] <= z <= s['bottom']); mid = [(a+b)/2 for a, b in zip(zs, zs[1:])]
        import irc6 as c6
        o = c6.gradient([(s['top'], s['bottom'], s['width']) for s in S], 33e6, 1.2e-5, 1, None, mid, None)
        for k in ('heating', 'cooling'):
            s = np.array([q['balanced_MPa'] for q in o[k]['stresses']]); f = s*np.array([W(z) for z in mid])*np.diff(zs); g = np.abs(f).sum(); t('no axial force left %d %s' % (i, k), abs(f.sum()) < 2e-3*g, (f.sum(), g)); t('no moment left %d %s' % (i, k), abs((f*np.array(mid)).sum()) < 2e-3*g*h)
    # strength of a slab: the steel asked for gives back the moment in the general section program
    for i in range(6):
        fck, d, M = int(rng.integers(5, 13))*5, u(.3, 1.4), 0; M = .10*fck*d*d*1e3; o = call('irc_flexure_steel', dict(width=1, effective_depth=d, fck=fck, fyk=500, moment=M)); n = 10; dia = math.sqrt(o['steel_mm2']/n*4/math.pi)
        if not 6 <= dia <= 50: continue
        q = call('irc_section_capacity', dict(section=dict(shape='rectangle', name='s', width=1, depth=d+.06), fck=fck, fyk=500, steel=[dict(kind='row', diameter=dia, number=n, first=[-.45, -d], last=[.45, -d])], loads=[dict(N=0, M_y=M)])); t('steel gives the moment %d' % i, near(q['ULS'][0]['strength_same_direction_kNm'], M, .6), (q['ULS'][0], M))
    # shear: the links and the strut angle carry exactly the force; struts not above their limit
    for i in range(10):
        b, d, f = u(.2, 1), u(.5, 2.5), int(rng.integers(6, 13))*5; o = call('irc_shear_design', dict(web_width=b, effective_depth=d, fck=f, fyk=500, shear=1, tension_steel=.01*b*d*1e6)); V = u(o['VRdc_kN']/o['VRdmax_45_kN']+.02, .98)*o['VRdmax_45_kN']; o = call('irc_shear_design', dict(web_width=b, effective_depth=d, fck=f, fyk=500, shear=V, tension_steel=.01*b*d*1e6)); c = o['cot_theta']
        t('links carry the shear %d' % i, near(o['links_mm2_per_mm']*.9*d*1e3*500/1.15*c/1e3, V, .01)); s = V*1e3/(b*.9*d*1e6)*(c+1/c); t('struts %d' % i, s <= o['nu']*.67*f/1.5*1.0001 and 1 <= c <= 2.5, (s, o['nu'], c))
    o = call('irc_shear_design', dict(web_width=.3, effective_depth=1, fck=40, fyk=500, shear=5000, tension_steel=3000)); t('too much shear fails', o['passed'] is False)
    # wall in its plane: concrete left in one-way compression after the steel has taken its part
    for i in range(12):
        x, y, s = u(-4, 6), u(-4, 6), u(-5, 5); o = call('irc_membrane_design', dict(sigma_x=x, sigma_y=y, tau=s, thickness=.4, fck=40, fyk=500))
        if o['reinforcement_needed']: a, b = x+o['ftd_x_MPa'], y+o['ftd_y_MPa']; e = np.linalg.eigvalsh([[a, s], [s, b]]); t('membrane %d' % i, abs(e[0]) < 1e-3 and near(e[1], o['concrete_MPa'], .01) and min(o['ftd_x_MPa'], o['ftd_y_MPa']) >= 0, (e, o))
        else: t('membrane %d' % i, np.linalg.eigvalsh([[x, s], [s, y]])[0] >= 0)
    # partly prestressed beam: forces and moment from the stresses again
    for i in range(6):
        b, h = u(.15, .6), u(.4, 1.2); dp = .82*h; A = .0025*b*h*1e6; P = 1000*A/1e3; o = call('irc_partial_prestress', dict(width=b, depth=h, tendon_depth=dp, tendon_area=A, stress=1000, fck=45, moment=1)); M = 1.6*o['decompression']['moment_kNm']; q = call('irc_partial_prestress', dict(width=b, depth=h, tendon_depth=dp, tendon_area=A, stress=1000, fck=45, moment=M))['with_moment']; x = q['zero_stress_depth_mm']/1e3
        C = q['top_MPa']*1e3*b*x/2; t('partial prestress %d' % i, near(C, q['steel_force_kN'], .05) and near(C*(dp-x/3), M, .05), (C, q, M)); e = q['steel_strain_1e3']*1e-3*195000*A/1e3; t('steel strain %d' % i, near(e, q['steel_force_kN'], .05))
    # torsion constant and shares; columns; combinations
    o = call('irc_torsion_design', dict(torque=100, fck=40, fyk=500, rectangles=[dict(name='a', b=1, h=1), dict(name='b', b=20, h=.5)])); t('St Venant square 0.1406', near(o['parts'][0]['k'], .14058, .05)); t('St Venant thin 1/3', near(o['parts'][1]['k'], (1-.63*.025)/3, .1)); t('shares', near(sum(p['T_kNm'] for p in o['parts']), 100, .001))
    c = dict(length=10, area=1, inertia=1/12, fck=40, fyk=500, steel=10000, N=5000, bottom={'rotation': 0}); fix, free = {'rotation': 0}, {}
    t('cantilever 2.2 l', near(call('irc_column_slenderness', dict(c, braced=False, top=free))['le_over_l'], 1.1*2, 3)); t('braced pinned 1.0 l', near(call('irc_column_slenderness', dict(c, braced=True, bottom=free, top=free))['le_over_l'], 1, .01)); t('braced fixed', .5 < call('irc_column_slenderness', dict(c, braced=True, top=fix))['le_over_l'] < .62)
    o = call('irc_combine_effects', dict(effects=dict(dead=100, live=[50, -20], quake=[30, -30], thermal=[10, -10], earth=20), limits=['strength', 'seismic', 'quasi_permanent', 'foundation_2'])); t('strength by hand', near(o['strength']['greatest'][0], 135+30+75+9, .01), o['strength']['greatest']); t('strength least', near(o['strength']['least'][0], 100+20-30-9, .01), o['strength']['least']); t('seismic by hand', near(o['seismic']['greatest'][0], 135+20+45+10+5, .01), o['seismic']); t('quasi-permanent', near(o['quasi_permanent']['greatest'][0], 125, .01)); t('foundation 2', near(o['foundation_2']['greatest'][0], 100+26+65+8, .01), o['foundation_2']['greatest'])
    # a prestressed section without top steel: the strength is the far end of the range
    sec = dict(section=dict(shape='rectangle', name='s', width=.4, depth=1), fck=45, fyk=500, steel=[dict(kind='tendons', area=1500, places=[[0, -.9]], strength=1860, stress_after_losses=1000)]); a = call('irc_section_capacity', dict(sec, loads=[dict(N=0, M_y=1200)]))['ULS'][0]; b = call('irc_section_capacity', dict(sec, loads=[dict(N=0, M_y=600)]))['ULS'][0]; T = 1500*.87*1860/1.15/1e3; x = T/(.80952*.67*45/1.5*400)*1e3; t('prestressed strength', near(a['strength_same_direction_kNm'], T*(.9-.41597*x/1e3), .5) and a['ok'], (a, T*(.9-.41597*x/1e3))); t('same strength for any moment', near(a['strength_same_direction_kNm'], b['strength_same_direction_kNm'], .01), b)
    t('stirrup stress fyk / 1.15', near(call('irc_rc_section_check', dict(section=dict(b=.3, h=.8, fck=35, fyk=500, bars=[dict(diameter=25, number=6)], centroid=.06, cover=.04, stirrup_diameter=10, stirrup_legs=2, stirrup_spacing=.15), forces=[dict(M_uls=300, V_uls=400)], creep=2, crack_limit=.3))['checks'][5]['limit'], 157.08/150*666*434.783*2.5/1e3, .1))
    # the report on the disk is the one the program makes now
    p = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'VERIFICATION.md'); t('VERIFICATION.md is up to date', os.path.isfile(p) and open(p, encoding='utf8').read() == verify.markdown())
    new = [n for n, f in core.TOOLS.items() if f.__module__ == 'tools_irc']; t('every new tool has an example', set(new)-{'irc_verification'} <= {c['tool'] for c in CASES}, set(new)-{c['tool'] for c in CASES})
    async with Run('verify') as r:
        done = set()
        for c in CASES:
            if c['tool'] in done or c.get('book_input'): continue
            done.add(c['tool']); s = await r.ok(c['tool'], **c['input']); t(c['tool']+' states the check', c['tool'] in ('irc_section_capacity', 'irc_rc_section_check') or any('responsible engineer' in n for n in s.get('notes', [])))
            await r.no(c['tool']+' misspelt input', '', c['tool'], **dict(c['input'], nonsense=1)); k = next((x for x in c['input'] if core.mcp._tool_manager._tools[c['tool']].fn_metadata.arg_model.model_fields[x].is_required()), None)
            if k: await r.no(c['tool']+' missing input', '', c['tool'], **{a: b for a, b in c['input'].items() if a != k})
        s = await r.ok('irc_verification'); t('the tool reports itself', s['checks'] == s['within_tolerance'] and s['outside'] == 0 and not s['results'], s); s = await r.ok('irc_verification', topic='punching'); t('one topic', s['examples'] >= 4 and all(v['values'] for v in s['results']))
        N = r.no; E = 'irc_earth_pressure'
        await N('steep fill', 'too steep', E, phi=30, unit_weight=18, height=5, fill_slope=35); await N('steep in an earthquake', 'too steep', E, phi=30, unit_weight=18, height=5, fill_slope=28, earthquake=dict(Ah=.18)); await N('density in kN', '', E, phi=30, unit_weight=18, height=5, earthquake=dict(Ah=.1, saturated_density=20))
        await N('box or rectangles', 'box or rectangles', 'irc_torsion_design', torque=1, fck=30, fyk=500); await N('two arrangements', 'exactly one', 'irc_bearing_force', horizontal_force=1); await N('reaction in the span', 'only at a support', 'irc_live_load_effects', spans=[30], combinations=[{'name': 'a', 'loads': [{'vehicle': 'Class A'}]}], sections=[{'x': 5, 'of': ['reaction']}]); await N('outside the bridge', 'outside', 'irc_live_load_effects', spans=[30], combinations=[{'name': 'a', 'loads': [{'vehicle': 'Class A'}]}], sections=[{'x': 31, 'of': ['moment']}])
        await N('gap in the strips', 'without gaps', 'irc_temperature_stress', strips=[dict(top=0, bottom=.2, width=1), dict(top=.3, bottom=1, width=1)]); await N('levels', 'above', 'irc_water_current', velocity=1, flood_level=10, scour_level=0, parts=[dict(name='p', top=1, bottom=2, width=1)]); await N('scour above water', 'below the water', 'irc_water_current', velocity=1, flood_level=0, scour_level=10, parts=[dict(name='p', top=2, bottom=1, width=1)]); await N('punching beyond 2 d', '2 d', 'irc_punching_shear', column=[1, 1], effective_depth=.5, force=100, fck=30, rho_x=.005, rho_y=.005, distances=[2]); await N('thin shell', 'does not fit', 'irc_shell_design', thickness=.15, cover=.04, bar_x=16, bar_y=16, spacing=.1, fck=30, fyk=500, force=dict(n_x=0, n_y=0, n_xy=0, m_x=1, m_y=1, m_xy=0)); await N('two free ends', 'holds the rotation', 'irc_column_slenderness', length=10, area=1, inertia=.1, fck=40, fyk=500, steel=1e4, N=100, braced=False, bottom={}, top={}); await N('no quake', 'needs quake', 'irc_combine_effects', effects=dict(dead=1), limits=['seismic']); await N('steel radius alone', 'section_depth', 'irc_column_slenderness', length=10, area=1, inertia=.1, fck=40, fyk=500, steel=1e4, N=100, braced=True, bottom={}, top={}, steel_radius=.3)
        t('nothing was sent to MIDAS', not [x for x in r.F.log if x[0] != 'GET'], r.F.log[:3])
    n, m = good[0]+r.good, len(bad)+len(r.bad); print('%d passed, %d failed' % (n, m)); return bool(m)
if __name__ == '__main__': sys.exit(asyncio.run(main()))
