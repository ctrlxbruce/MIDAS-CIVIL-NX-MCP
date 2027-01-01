"""The generator step of the live test, against the simulated MIDAS"""
import copy, json, os, sys, tempfile
from fake_midas import make
F = make(); W = tempfile.mkdtemp(prefix='midas_live_'); os.environ.update(MIDAS_BASE_URL=F.url, MIDAS_MAPI_KEY='test-key', MIDAS_WORK_DIR=W); sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from mini_fe import Frame
unit = {'UNIT': copy.deepcopy(F.db['UNIT']), 'STYP': {'1': {'STYP': 0, 'MASS': 1, 'bSELFWEIGHT': False, 'GRAV': 9.806}}}; F.db = copy.deepcopy(unit); F.table = lambda a: Frame(F.db).table(a)
def new(m, p, b):
    if p == '/doc/NEW': F.db = copy.deepcopy(unit); F.count = {}; return 200, {'message': 'complete'}
    if p == '/doc/SAVEAS': json.dump(F.db, open(b['Argument'], 'w')); return 200, {'message': 'complete'}
F.extra = new
import live_test
v = live_test.generators()['values']; ok = abs(v['moment']-625) < .5 and abs(v['volume']-10) < 1e-6; T = live_test.names(); ok2 = T.get('B Self weight(ST), OPT_CS left out') == ['B Self weight'] and len(T) == 2; import study, safety; study.analyse({}, True); ok4 = safety.results_state()['state'] == 'belongs to this model'; F.db['STLD']['1']['DESC'] = 'changed'; ok4 = ok4 and safety.results_state()['changed_tables'] == ['STLD']; A = live_test.probe(); q = live_test.bad(A); print('steps to look at', q); E = {(k, n): v for k, o in A.items() for n, v in o.items() if n.split()[0].isdigit() and not n.split()[1].startswith(('midas_analysis_results', 'analyse', 'names', 'uplift'))}; N = sum(not isinstance(x, str) and x[0] != 'midas_analysis_results' for o in live_test.scenarios().values() for x in o); ok3 = len(E) == N > 30 and not any(live_test.bridge_psc(x) for o in live_test.scenarios().values() for x in o) and all(isinstance(v, dict) and v['state'] != 'DIFFERENT' for v in E.values()) and A['temperature']['6 uplift']['state'].startswith('agrees') and A['temperature']['6 uplift']['differences']['Temp gradient +']['midas_mm'] > 1; print('uplift', A['temperature'].get('6 uplift')); print({n: v if isinstance(v, str) else v.get('state') for o in A.values() for n, v in o.items()}); n = ok+ok2+ok3+ok4
print('parts', bool(ok), bool(ok2), bool(ok3), bool(ok4), len(E), N, [k for k, v in E.items() if not isinstance(v, dict) or v['state'] == 'DIFFERENT'])
print('live: %d passed, %d failed' % (n, 4-n), flush=True); os._exit(n < 4)
