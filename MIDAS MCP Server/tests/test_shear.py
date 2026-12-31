"""The shear check and correction of .mct files, on a small made-up deck: three girders of 20 m."""
import asyncio, os, sys
from helper import Run
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__)))); import mct_shear
def deck(good=False):
    X = [0, .5, 1.5, 2, 3, 10, 17, 18, 18.5, 19.5, 20]; T = [('End', 'c'), ('End', 'c'), ('End-Mid1', 't'), ('End-Mid2', 't'), ('Mid', 'c'), ('Mid', 'c'), ('Mid-End1', 't'), ('Mid-End2', 't'), ('End', 'c'), ('End', 'c')]
    row = lambda h: ['0.2, 0.15, 0, 0, 0.975, 0.15, 0, 0, 0.325', '%g, 0.4, 0, 0, 0.35, 0, 0' % h]*2
    N, E, S, GR = [], [], ['1, COMPOSITE, Mid, CT, 0, 0, 0, 0, 0, 0, YES, NO, NO, CI', ', , NO', *row(.15), '2.5, 1, 0', '2, COMPOSITE, End, CT, 0, 0, 0, 0, 0, 0, YES, NO, NO, CI', ', , NO', *row(.35), '2.5, 1, 0'], []
    tap = lambda n, name, a, b: ['%d, TAPERED, %s, CT, 0, 0, 0, 0, 0, 0, 0, 0, YES, NO, NO, CPCI, 1, 1, CMP-CI' % (n, name), '1, 0, 2.5', ', , NO', *row(a), *row(b)]; have, use, nm, cable = [1, 2], [], [], []
    for g in range(3):
        k = {}
        for i, (name, t) in enumerate(T):
            if t == 't':
                q = '%s G%d' % (name, g+1); a, b = (.35, .15) if name.startswith('End') else (.15, .35); n0 = 10+len(use); use.append(n0+20); have.append(n0); k[i] = n0+20; S += tap(n0, q, a, b)+tap(n0+20, q, a, b)
        N += ['%d, %g, %g, 0' % (g*20+i+1, x, 2.5*g) for i, x in enumerate(X)]; e0 = g*20+1; E += ['%d, BEAM, 1, %d, %d, %d, 0, 0' % (e0+i, k.get(i, 1 if name == 'Mid' else 2), e0+i, e0+i+1) for i, (name, t) in enumerate(T)]; cable += ['NAME=C%d, T, BEAM, %dto%d, 0, 0, SPLINE, 2D' % (g, e0, e0+9), '0, NO, 0, 0']
    rec = lambda n, s: ['SECT=%d, YES, NO, NO' % n, s, 'I, P32, 1, 1, 1, 0, 1.7, 0, 1']; none = 'NO, , , , NO, , , , , , NO, , , , NO, , , NO, , '; st = lambda a: 'YES, 0.2, 90, %g, NO, , , , , , NO, , , , NO, , , YES, 0.04, YES' % a
    lane = lambda n, e0, ecc, sp, im, by: ['NAME=%s, CROSS, G, 0, 0, BOTH, 1.8, 0, NO, 0']+['%d, %g, %g, %g, %d, NO' % (e0+i, ecc, sp, im, by) for i in range(10)]
    L = [('*UNIT', ['KN, M, KJ, C']), ('*NODE', N), ('*ELEMENT', E), ('*CONSTRAINT', ['2 10 22 30 42 50, 1111111, S']), ('*SECTION', S), ('*DGN-SECT', S), ('*STLDCASE', ['SW, D , ', 'WET, CS, ', 'BR, BRK, ', 'WI, W , ']),
         ('*REBAR-PSC', sum((rec(n, none) for n in have), [])), ('*DGN-REBAR-PSC', sum((rec(n, st(.0027 if n == 1 else .0007)) for n in have), [])), ('*CPOSECT4CS', ['SEC=%d, CS-1, NORMAL, YES' % n for n in have]), ('*TDN-PROFILE', cable),
         ('*LINELANE(ID)', [x % n if '%s' in x else x for n, a in (('W1', (1, -.6, 0, 1.26, 0)), ('A1', (41, .35, 0, 1.26, 0)), ('S1', (1, -.6, 20, 0, 1))) for x in lane(n, *a)]), ('*VEHICLE', ['NAME=Class 70R, 1, Class 70R, IRC:6-2000', 'NAME=Class A, 1, Class A, IRC:6-2000', 'NAME=Special Vehicle, 2, 0, 0', '58, 3.2']),
         ('*MVLDCASE(ID)', ['NAME=M%d, NO, 1' % i+'\n1, 0, 1, %s, %s' % v for i, v in enumerate((('Class 70R', 'W1'), ('Class A', 'A1'), ('Special Vehicle', 'S1')))]),
         ('*LOADCOMB', ['NAME=LL, CONC, STRENGTH, 0, 1, , 0, 0, 0, 1', 'MV, M0, 1, MV, M1, 1, MV, M2, 1', 'NAME=U1, CONC, STRENGTH, 0, 0, , 0, 0, 0, 1', 'ST, SW, 1.35, CBC, LL, 1.5, ST, BR, 1.15', 'ST, WI, 0.9', 'NAME=U2, CONC, STRENGTH, 0, 0, , 0, 0, 0, 1', 'ST, SW, 1, CBC, LL, 1.5', 'NAME=ULS, CONC, STRENGTH, 0, 1, , 0, 0, 0, 1', 'CBC, U1, 1, CBC, U2, 1']),
         ('*PSC-DGN-PARAM', ['22, 0, 0, 0, 45, 0, 0, NO, 0']), ('*PSC-SHEAR-CONNECTOR', ['1to10 21to30 41to50, YES, 1, 1, 90, 90, 0.003, 0.003, 550000, 550000']), ('*ENDDATA', [])]
    return '\n'.join('\n'.join([k]+['   '+x for x in v]+['']) for k, v in L)
async def main():
    async with Run('shear') as r:
        t = r.t; p, q = os.path.join(r.W, 'a.mct'), os.path.join(r.W, 'b.mct'); open(p, 'w').write(deck()); cw = [-1, 6]
        s = await r.ok('midas_mct_shear_check', path=p, carriageway=cw); have = {f['point'] for f in s['faults']}
        twin = type('d', (), {'rows': lambda self, k: ['   CS Self Weight, CS, ', '   Self Weight, DC, ', '   CS Barrier, CS, ', '   PREST. 1, CS, ']})(); t('stage copy of a static case is no missing load', mct_shear.missing_dead(twin) == ['CS Barrier'], mct_shear.missing_dead(twin))
        SR = {'*STLDCASE': ['WET, CS, ', 'WC, CS, ', 'CB, CS, '], '*STAGE-CTRL': ['DL, DW, SW', 'Erection Load 2, DW, WET', 'Erection Load 3, DW, WC'], '*LOADCOMB': ['NAME=U1, CONC, STRENGTH, 0, 0, , 0, 0, 0, 1', 'CS, DL, 1.35, CS, Erection Load 2, 1.35, CS, Dead Load, 1.35']}; sr = type('d', (), {'rows': lambda self, k: SR.get(k, [])})()
        t('loads that come in from the stage results are not missing', mct_shear.missing_dead(sr) == ['WC'], mct_shear.missing_dead(sr))
        for x in ('impact factor', 'special vehicle impact', 'lane position', 'special vehicle factor', 'web taper', 'stirrups missing', 'stage composite data missing', 'stirrups the wrong way round', 'stirrups cannot be built', 'design code', 'slab joint surface'): t('finds '+x, x in have, have)
        t('names the load left out', 'WET' in str(s['warnings'])); t('no lanes without kerbs', 'lane position' not in {f['point'] for f in (await r.ok('midas_mct_shear_check', path=p))['faults']})
        a = dict(path=p, save_as=q, carriageway=cw, end_stirrups=[2, 16, 75], middle_stirrups=[2, 16, 125], end_dowels=[2, 16, 150], middle_dowels=[2, 16, 200]); b0 = open(p, 'rb').read(); c = await r.ok('midas_mct_shear_correct', **a); t('nothing left', c['faults_left'] == [], c['faults_left']); t('first file untouched', open(p, 'rb').read() == b0)
        import mct_shear as m; d = m.Deck(open(q).read()); W = [d.S[d.E[e]['sec']]['half'] for e in (3, 4, 7, 8)]; near = lambda x, y: abs(x-y) < 1e-5
        t('one straight taper', all(near(x, y) for u, v in zip(W, ((.35, .35-.2/3), (.35-.2/3, .15), (.15, .15+.4/3), (.15+.4/3, .35))) for x, y in zip(u, v)), W); L = d.lanes()
        t('impact 4.5/(6+L)', near(L['W1']['impact'], round(4.5/25, 4)) and near(L['S1']['impact'], .0001) and not L['S1']['by_span'], L); t('lane places', near(L['W1']['y'], -1+1.2+1.395) and near(L['A1']['y'], 4.65) and near(L['S1']['y'], 2.2), {k: v['y'] for k, v in L.items()})
        t('stirrups in every table', all(abs(d.steel(k)[n]-(2*201.062/(125 if n == 1 else 75))) < .001 for k in ('*REBAR-PSC', '*DGN-REBAR-PSC') for n in d.used)); C = {x['name']: x for x in d.combos()}; I = {n: {i[1]: float(i[2]) for i in x['items']} for n, x in C.items()}
        t('special vehicle combination', I['LL'] == {'M0': 1, 'M1': 1} and I['LIVE LOAD SV'] == {'M2': 1} and I['BASIC-SV'] == {'SW': 1.35, 'LIVE LOAD SV': 1.15} and I['ULS'] == {'U1': 1, 'U2': 1, 'BASIC-SV': 1} and list(C).index('BASIC-SV') < list(C).index('ULS'), I)
        f = m.F(d.rows('*PSC-SHEAR-CONNECTOR')[0]); t('joint', f[2] == '2' and near(float(f[6]), .0080425) and f[8] == '500000', f); t('code', m.F(d.rows('*PSC-DGN-PARAM')[0])[0] == '32')
        await r.no('existing file', 'there already', 'midas_mct_shear_correct', **a); await r.no('odd bars', 'usual stirrup', 'midas_mct_shear_correct', **dict(a, save_as=os.path.join(r.W, 'c.mct'), end_stirrups=[24, 12, 200])); await r.no('same file', 'there already', 'midas_mct_shear_correct', **dict(a, save_as=p))
        mm = os.path.join(r.W, 'x.mct'); open(mm, 'w').write('*UNIT\n KN, M, KJ, C\n*NODE\n 1, 0, 0, 0\n'); await r.no('no PSC deck', 'No composite', 'midas_mct_shear_check', path=mm)
    print('shear: %d passed, %d failed %s' % (r.good, len(r.bad), r.bad)); return bool(r.bad)
if __name__ == '__main__': sys.exit(asyncio.run(main()))
