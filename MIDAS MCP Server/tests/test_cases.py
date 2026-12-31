"""Load cases of results. The simulated MIDAS leaves cases out without a word, as the real one does; the server must notice every time."""
import asyncio, os, re, sys
from helper import Run
import results
c = lambda k, n, f=1: {'ANAL': k, 'LCNAME': n, 'FACTOR': f}
comb = lambda n, L, i=0, act='STRENGTH': {'NAME': n, 'ACTIVE': act, 'iTYPE': i, 'vCOMB': L}
RH = ['Index', 'Node', 'Load', 'FX', 'FY', 'FZ', 'MX', 'MY', 'MZ']; BH = ['Index', 'Elem', 'Load', 'Part', 'Axial', 'Shear-y', 'Shear-z', 'Torsion', 'Moment-y', 'Moment-z']
PH = ['Index', 'Elem', 'Load', 'Node', 'Fxx', 'Fyy', 'Fxy', 'Fmax', 'Fmin', 'Angle', 'Mxx', 'Myy', 'Mxy', 'Mmax', 'Mmin', 'Angle', 'Vxx', 'Vyy']
class Real:
    """Rules of the program: which name gives rows, how the answer calls it, and which stage mode is on"""
    def __init__(self, db, drop=()): self.db = db; self.drop = set(drop); self.stage = False; self.asked = []
    def two(self, k, n):
        if k in ('MV', 'SM', 'TH'): return True
        if k not in results.COMB: return False
        r = next((r for r in self.db.get(results.COMB[k], {}).values() if r['NAME'] == n), None); return bool(r) and (r['iTYPE'] == 1 or any(self.two(x['ANAL'], x['LCNAME']) for x in r['vCOMB']))
    def known(self, k, n):
        if k == 'CS': return n in ('Dead Load', 'Summation')
        T, f = {**{k: (t, 'NAME') for k, t in results.COMB.items()}, 'ST': ('STLD', 'NAME'), 'MV': ('MVLDID', 'LCNAME'), 'RS': ('SPLC', 'NAME')}[k]; return any(r.get(f) == n for r in self.db.get(T, {}).values())
    def table(self, a):
        self.asked.append(a); self.stage = a.get('OPT_CS', self.stage) and bool(self.db.get('STAG')); o = []; K = a['TABLE_TYPE']
        C = a.get('LOAD_CASE_NAMES') or [r['NAME']+'(ST)' for r in self.db['STLD'].values()]
        for q in C:
            g = re.fullmatch(r'(.+)\((\w+)(?::(max|min))?\)', q)
            if not g: continue
            n, k, s = g.groups()
            if q in self.drop or not self.known(k, n) or (k == 'CS') != bool(self.stage) or bool(s) != self.two(k, n): continue
            for st in [r['NAME'] for r in self.db['STAG'].values()] if k == 'CS' else ['']:
                z = {'max': 9.0, 'min': -9.0}.get(s, 5.0)+(100 if st == 'CS2' else 10 if st else 0); row = [1, 1, n+('(%s)' % s if s else '')]
                if K == 'REACTIONG': r = row+[0, 0, z, 0, 0, 0]
                elif K == 'BEAMFORCE': r = row+['I[1]', 0, 0, 0, 0, z, 0]
                else: r = row+['Cent', 0, 0, 0, 0, 0, 0, z, 0, 0, z, 0, 0, 0, 0]
                o.append(r[:3]+[st, '001(last)']+r[3:] if k == 'CS' else r)
        H = {'REACTIONG': RH, 'BEAMFORCE': BH, 'PLATEFORCEUL': PH}.get(K)
        if not H: return None
        if self.stage: H = H[:3]+['Stage', 'Step']+H[3:]
        return (H, o) if o else None
def model(stages=False):
    d = {'STLD': {str(i): {'NAME': n, 'TYPE': t} for i, (n, t) in enumerate((('DL', 'D'), ('SIDL', 'DW'), ('Wind (up)', 'W')), 1)}, 'MVLDID': {'1': {'LCNAME': 'LL'}}, 'SPLC': {'1': {'NAME': 'EQ'}},
         'NODE': {str(i): {'X': x, 'Y': y, 'Z': 0} for i, (x, y) in enumerate(((0, 0), (1, 0), (1, 1), (0, 1)), 1)}, 'ELEM': {'1': {'TYPE': 'PLATE', 'MATL': 1, 'SECT': 1, 'NODE': [1, 2, 3, 4]}}, 'THIK': {'1': {'NAME': 'T', 'T_IN': .3}},
         'LCOM-GEN': {'1': comb('Static', [c('ST', 'DL', 1.35), c('ST', 'SIDL', 1.75)]), '2': comb('Traffic', [c('ST', 'DL', 1.35), c('MV', 'LL', 1.5)]), '3': comb('Nested', [c('CB', 'Traffic'), c('ST', 'SIDL', 1.75)]), '4': comb('ULS-ENV', [c('CB', 'Static'), c('CB', 'Nested')], 1), '5': comb('Deep', [c('CB', 'Nested')])},
         'LCOM-CONC': {'1': comb('C-ULS', [c('ST', 'DL', 1.35), c('MV', 'LL', 1.5)]), '2': comb('C-SLS', [c('ST', 'DL')], 0, 'SERVICE')}}
    if stages: d['STAG'] = {'1': {'NAME': 'CS1', 'DURATION': 7}, '2': {'NAME': 'CS2', 'DURATION': 30}}
    return d
async def main():
    async with Run('cases') as r:
        F, t = r.F, r.t; unit = dict(F.db)
        def new(stages=False, drop=()):
            F.db.clear(); F.db.update({'UNIT': unit['UNIT']}); F.db.update(model(stages)); q = Real(F.db, drop); F.table = q.table; return q
        R = lambda *C, **a: r.ok('midas_results', table='REACTIONG', load_cases=list(C), **a); N = lambda name, word, *C, **a: r.no(name, word, 'midas_results', table='REACTIONG', load_cases=list(C), **a)
        # 1 missing case
        five = ['DL(ST)', 'SIDL(ST)', 'Static(CB)', 'LL(MV:max)', 'LL(MV:min)']; new(); s = await R(*five); t('five asked, five came', s['rows'] == 5 and s['load_cases'] == five and 'notes' not in s, s)
        for x in five: new(drop=[x]); await N('dropped '+x, 'no result for '+x, *five)
        new(); await N('unknown name', 'near names: SIDL', 'DL(ST)', 'SIDLL(ST)'); await N('only unknown', 'not in the table STLD', 'ABC(ST)'); await N('no stages', 'no construction stages', 'DL(ST)', 'Summation(CS)')
        s = await R('Wind (up)(ST)'); t('brackets in the name', s['rows'] == 1, s);
        # 2 highest and lowest value
        for n, two in (('Static', 0), ('Traffic', 1), ('Nested', 1), ('Deep', 1), ('ULS-ENV', 1)):
            q = new(); s = await R(n+'(CB)'); t(n+' without a side', s['load_cases'] == ([n+'(CB:max)', n+'(CB:min)'] if two else [n+'(CB)']) and s['rows'] == 1+two, s)
        new(); s = await R('Static(CB:max)'); t('static with :max', s['load_cases'] == ['Static(CB)'] and 'one value' in s['notes'][0], s); s = await R('C-ULS(CB:max)'); t('table of the combination', s['load_cases'] == ['C-ULS(CBC:max)'], s); s = await R('LL(MV:all)'); t('all', s['rows'] == 2, s); s = await R('SIDL'); t('type found', s['load_cases'] == ['SIDL(ST)'], s)
        new(drop=['ULS-ENV(CB:min)']); await N('only the lowest is missing', 'ULS-ENV(CB:min)', 'DL(ST)', 'ULS-ENV(CB)')
        # 3 construction stages
        q = new(True); s = await R('DL(ST)', 'Summation(CS)', 'Traffic(CB)'); t('two requests', [a.get('OPT_CS') for a in q.asked] == [True, False] and [a['LOAD_CASE_NAMES'] for a in q.asked] == [['Summation(CS)'], ['DL(ST)', 'Traffic(CB:max)', 'Traffic(CB:min)']], q.asked); t('put together', s['rows'] == 5, s)
        q = new(True); await R('Summation(CS)'); s = await R('DL(ST)'); t('back from the stage view', s['rows'] == 1 and q.asked[-1]['OPT_CS'] is False, s); q = new(); await R('DL(ST)'); t('no stage switch without stages', 'OPT_CS' not in q.asked[-1])
        s = None; new(True); s = await R('Summation(CS)', 'DL(ST)', stage_steps=['CS2:001(last)']); t('step sent only for stages', F.log[-1][2]['Argument'].get('STAGE_STEP') is None, F.log[-1]); await N('unknown step', 'CS9', 'Summation(CS)', stage_steps=['CS9:001(last)']); await N('step without stage case', 'Stage steps go', 'DL(ST)', stage_steps=['CS2:001(last)'])
        new(True, ['Summation(CS)']); await N('stage case dropped', 'Summation(CS)', 'DL(ST)', 'Summation(CS)'); new(True, ['DL(ST)']); await N('other case dropped beside stages', 'DL(ST)', 'DL(ST)', 'Summation(CS)')
        H = results.merge([{'HEAD': ['Index', 'Load', 'Stage', 'Angle', 'M', 'Angle'], 'DATA': []}, {'HEAD': ['Index', 'Load', 'Angle', 'M', 'Angle'], 'DATA': []}])['HEAD']; t('columns stay in place', H == ['Index', 'Load', 'Stage', 'Angle', 'M', 'Angle'], H)
        D = results.merge([{'HEAD': ['Index', 'Load', 'Stage', 'Angle', 'M', 'Angle'], 'DATA': [[1, 'S', 'CS1', 1, 2, 3]]}, {'HEAD': ['Index', 'Load', 'Angle', 'M', 'Angle'], 'DATA': [[1, 'DL', 4, 5, 6]]}])['DATA']; t('values under their column', D == [['1', 'S', 'CS1', 1, 2, 3], ['2', 'DL', '', 4, 5, 6]], D)
        # 4 report and plates
        new(True); s = await r.ok('midas_report_reactions', load_cases=['DL(ST)', 'Summation(CS)', 'ULS-ENV(CB)'], folder=r.W); t('report with both kinds', os.path.isfile(s['excel']), s)
        from openpyxl import load_workbook
        v = {str(x) for w in load_workbook(s['excel']) for q in w.iter_rows(values_only=True) for x in q}; t('all in the report', {'DL', 'Summation', 'ULS-ENV(max)', 'ULS-ENV(min)', 'CS2'} <= v, sorted(v)[:60])
        new(drop=['ULS-ENV(CB:min)']); await r.no('report without a case', 'ULS-ENV(CB:min)', 'midas_report_reactions', load_cases=['DL(ST)', 'ULS-ENV(CB)'], folder=r.W)
        new(drop=['DL(ST)']); await r.no('report with nothing', 'No report was made', 'midas_report_reactions', load_cases=['DL(ST)'], folder=r.W)
        q = new(); s = await r.ok('midas_plate_results', stresses=False); A = [a['LOAD_CASE_NAMES'] for a in q.asked if a['TABLE_TYPE'] == 'PLATEFORCEUL']; t('plates look inside the combination', any({'C-ULS(CBC:max)', 'C-ULS(CBC:min)'} <= set(x) for x in A) and any('C-SLS(CBC)' in x for x in A), A); w = {x['side']: x['value'] for x in s['sets']['ULS']['worst'] if x['result'] == 'Mxx'}; t('plate max and min', w == {'max': 9, 'min': -9}, w)
        new(drop=['C-ULS(CBC:min)']); await r.no('plates without a case', 'C-ULS(CBC:min)', 'midas_plate_results', stresses=False); new(True); s = await r.ok('midas_plate_results', other_cases=['Summation(CS)', 'DL(ST)'], stresses=False); t('plates with stages', s['sets']['single']['rows'] == 3, s)
        new(drop=['LL(MV:min)']); await r.no('direct check of moving load', 'LL(MV:min)', 'midas_analysis_results', kind='moving_load')
        s = await r.ok('midas_api_call', endpoint='POST/TABLE', body={'Argument': {'TABLE_NAME': 'T', 'TABLE_TYPE': 'REACTIONG', 'LOAD_CASE_NAMES': ['DL(ST)', 'LL(MV:min)']}}); t('direct call warns', 'LL(MV:min)' in s.get('WARNING', ''), s)
        # 5 order of the moving load, form of lanes
        F.table = None; F.db.clear(); F.db.update({'UNIT': unit['UNIT'], 'NODE': {'1': {'X': 0, 'Y': 0, 'Z': 0}, '2': {'X': 5, 'Y': 0, 'Z': 0}}, 'ELEM': {'7': {'TYPE': 'BEAM', 'MATL': 1, 'SECT': 1, 'NODE': [1, 2]}}, 'GRUP': {'1': {'NAME': 'Cross'}}})
        import copy
        lane = {'COMMON': {'LL_NAME': 'L1', 'LOAD_DIST': 'LANE', 'GROUP_NAME': '', 'SKEW_START': 0, 'SKEW_END': 0, 'MOVING': 'BOTH', 'WHEEL_SPACE': 1.8, 'WIDTH': 0, 'OPT_AUTO_LANE': False, 'ALLOW_WIDTH': 0}, 'LANE_ITEMS': [{'ELEM': 7, 'ECC': 0, 'SPAN': 0, 'IMPACT_SPAN': 0, 'IMPACT_FACTOR': .2}]}
        veh = {'MVLD_CODE': 7, 'STANDARD_CODE': 'IRC:6-2000', 'VEHICLE_LOAD_NAME': 'Class A', 'VEHICLE_LOAD_NUM': 1, 'VEHICLE_TYPE_NAME': 'Class A'}; case = {'LCNAME': 'LL', 'DESC': '', 'SCALE_FACTOR': [1, .9, .8, .8], 'NUM_LOADED_LANES': 1, 'SUB_LOAD_ITEMS': [{'SCALE_FACTOR': 1, 'MIN_NUM_LOADED_LANES': 0, 'MAX_NUM_LOADED_LANES': 1, 'VEHICLE_CLASS_1': 'Class A', 'SELECTED_LANES': ['L1']}]}
        W = lambda name, word, T, q: r.no(name, word, 'midas_db_write', table=T, records={'1': q})
        def bad(f, **k): q = copy.deepcopy(lane); f(q); return q
        await W('case before its lane', 'lane "L1" does not exist', 'MVLDID', case); await W('vehicle before the code', 'INDIA first', 'MVHL', veh)
        await W('unknown distribution', 'LOAD_DIST', 'LLANID', bad(lambda q: q['COMMON'].update(LOAD_DIST='BEAM'))); await W('cross without a group', 'needs GROUP_NAME', 'LLANID', bad(lambda q: q['COMMON'].update(LOAD_DIST='CROSS'))); await W('group not there', 'structure group "X"', 'LLANID', bad(lambda q: q['COMMON'].update(LOAD_DIST='CROSS', GROUP_NAME='X')))
        await W('empty lane', 'has no path', 'LLANID', bad(lambda q: q.update(LANE_ITEMS=[]))); await W('no such element', 'element 99', 'LLANID', bad(lambda q: q['LANE_ITEMS'][0].update(ELEM=99))); await W('impact from no span', 'span length is missing', 'LLANID', bad(lambda q: q['LANE_ITEMS'][0].update(IMPACT_SPAN=1)))
        i = len(F.log); p, q = await r.plan('midas_batch_write', title='moving load', tables={'MVLDID': {'1': case}, 'MVHL': {'1': veh}, 'LLANID': {'1': lane}, 'MVCD': {'1': {'CODE': 'INDIA'}}}); o = [x[1].split('/')[2].upper() for x in F.log[i:] if x[0] == 'POST' and x[1].startswith('/db/')]; t('code, lane, vehicle, case', o == ['MVCD', 'LLANID', 'MVHL', 'MVLDID'], o)
        s = await r.ok('midas_db_write', table='LLANID', records={'2': bad(lambda q: (q['COMMON'].update(LL_NAME='L2'), q['LANE_ITEMS'][0].update(IMPACT_FACTOR=1.26)))}); t('factor instead of the added part', any('126 percent' in x for x in s['warnings']), s)
        await W('case without vehicle', 'SUB_LOAD_ITEMS is empty', 'MVLDID', dict(case, LCNAME='X', SUB_LOAD_ITEMS=[]))
        # combinations that are not known in the tables: both ways are tried
        K = results.Cases(type('M', (), {'table': lambda self, n: {}})()); t('unknown stays unknown', K.two('A', 'CB') is None and K.two('A', 'MV') is True and K.two('A', 'CS') is False)
        F.db.clear(); F.db.update({'UNIT': unit['UNIT'], 'LCOM-GEN': {'1': comb('A', [c('CB', 'B')]), '2': comb('B', [c('CB', 'A')])}}); K = results.Cases(type('M', (), {'table': lambda self, n: F.db.get(n, {})})()); t('circle ends', K.two('A', 'CB') is None)
    print('cases: %d passed, %d failed %s' % (r.good, len(r.bad), r.bad)); sys.exit(bool(r.bad))
asyncio.run(main())
