"""The simulated MIDAS behaves here like the real program was measured to behave: joined load lines, own numbers, hidden errors, lost answers."""
import asyncio, json, os, sys, threading, time
from helper import Run, HERE
sys.path.insert(0, os.path.dirname(HERE))
import benchmark, envelope, facts, mct_tools, midas_client, results, safety, schema, solverlog
from midas_client import Midas, MidasError, MidasUnknownState, refusal, shape, parts
MAT = {'1': {'TYPE': 'CONC', 'NAME': 'M35', 'PARAM': [{'P_TYPE': 2, 'ELAST': 32e6, 'POISN': .2, 'THERMAL': 1.2e-5, 'DEN': 25, 'MASS': 0}]}}; SEC = {'1': {'SECTTYPE': 'DBUSER', 'SECT_NAME': 'R', 'SECT_BEFORE': {'SHAPE': 'SB', 'DATATYPE': 2, 'SECT_I': {'vSIZE': [1, .5]}}}}
B = {'NODE': {str(i): {'X': float(i), 'Y': 0, 'Z': 0} for i in range(1, 4)}, 'MATL': MAT, 'SECT': SEC, 'ELEM': {str(i): {'TYPE': 'BEAM', 'MATL': 1, 'SECT': 1, 'NODE': [i, i+1], 'ANGLE': 0} for i in (1, 2)}, 'STLD': {'1': {'NAME': 'A', 'TYPE': 'D', 'DESC': ''}, '2': {'NAME': 'B', 'TYPE': 'L', 'DESC': ''}}, 'LDGR': {'1': {'NAME': 'G'}},
     'CNLD': {'2': {'ITEMS': [{'ID': 1, 'LCNAME': 'A', 'GROUP_NAME': 'G', 'FZ': -5}, {'ID': 2, 'LCNAME': 'B', 'FZ': -7}]}}}
def small(t):
    # answers
    R = lambda d, m='POST', p='/db/NODE': bool(refusal(d, m, p))
    t('hidden errors', all(R({k: v}) for k, v in (('Error', {'message': 'x'}), ('ERROR', 'x'), ('message', 'Wrong Field'), ('message', 'Wrong Key'), ('message', 'Unknown Error'), ('message', 'error status'), ('message', 'Analysis is not allowed.'), ('MESSAGE', 'path is wrong'), ('message', ''))))
    t('good answers', not any(R(*x) for x in (({'message': ''}, 'GET'), ({'message': ''}, 'DELETE'), ({'NODE': {}},), ({'message': 'MIDAS CIVIL NX command complete'}, 'POST', '/doc/SAVE'), ({'message': 'no result'}, 'POST', '/post/TABLE'))))
    t('table by shape', all(shape({k: {'HEAD': ['a'], 'DATA': [[1]]}})['DATA'] == [[1]] for k in ('empty', 'Result Table', 'SS_Table')) and shape({'message': 'x'}) is None and shape({'a': {'HEAD': [], 'DATA': []}, 'b': {'HEAD': ['x'], 'DATA': [[1]]}})['DATA'])
    p = list(parts({str(i): {'x': 'y'*1000} for i in range(1000, 0, -1)})); t('pieces under 300 kB in order', len(p) == 4 and next(iter(p[0])) == '1' and sum(map(len, p)) == 1000 and max(len(json.dumps(q)) for q in p) < 330_000)
    t('key is hidden', Midas('http://127.0.0.1:1', 'secret-key').hide('bad secret-key') == 'bad ***')
    # comparing
    d = benchmark.differences; t('left out empty values are fine', not d({'a': '', 'b': [], 'c': 1, 'e': False, 'f': 0}, {'c': 1.000001})); t('real loss is found', d({'a': 'x', 'c': 2}, {'c': 1}) and d({'a': 5}, {})); t('extra load line is found', 'more lines' in d({'ITEMS': [{'ID': 1}]}, {'ITEMS': [{'ID': 1}, {'ID': 2}]})[0]); t('code in capitals', not d({'CODE': 'India_irc'}, {'CODE': 'INDIA_IRC'}) and d({'NAME': 'a'}, {'NAME': 'A'}))
    # records
    c = facts.check; t('own numbers', c('STLD', {'7': {'NAME': 'x'}}, 'add', {'1': 1})[0] and not c('STLD', {'2': {'NAME': 'x'}}, 'add', {'1': 1})[0] and not c('NODE', {'7': {}}, 'add', {'1': 1})[0]); t('seven digits', c('CONS', {'1': {'ITEMS': [{'CONSTRAINT': '111111'}]}})[0] and c('CONS', {'1': {'ITEMS': [{'CONSTRAINT': '11111111'}]}})[0] and not c('CONS', {'1': {'ITEMS': [{'CONSTRAINT': '1110000'}]}})[0])
    t('solver stopper', c('STCT', {'1': {'bINC_TDE': True, 'iNLA_TYPE': 0}})[0] and not c('STCT', {'1': {'bINC_TDE': True, 'iNLA_TYPE': 1}})[0]); r = {'1': {'mX': 1}}; c('NMAS', r); t('rotational mass', r['1']['rmZ'] == 0); t('long name is only a warning', c('STLD', {'1': {'NAME': 'Longitudnal Wind Load (Str.)'}}) [0] == [] and c('STLD', {'1': {'NAME': 'Longitudnal Wind Load (Str.)'}})[1]); t('weak table', c('REBB', {'1': {}})[1])
    q, n = facts.merge({'2': {'ITEMS': [{'ID': 1, 'LCNAME': 'A', 'FZ': -5}, {'ID': 2, 'LCNAME': 'A', 'FZ': -7, 'FX': 1}, {'ID': 3, 'LCNAME': 'A', 'GROUP_NAME': 'G', 'FZ': 1}]}}); t('same nodal loads added', n == 1 and [x['FZ'] for x in q['2']['ITEMS']] == [-12, 1] and q['2']['ITEMS'][0]['FX'] == 1)
    # refused by Civil NX on 30-12-2026
    z = {'LCNAME': 'A', 'CMD': 'BEAM', 'TYPE': 'UNILOAD', 'DIRECTION': 'GZ', 'D': [0, 1, 0, 0], 'P': [-0.0, 0, 0, 0]}; t('zero beam load', c('BMLD', {'1': {'ITEMS': [z]}})[0] and not c('BMLD', {'1': {'ITEMS': [dict(z, P=[-1, 1, 0, 0])]}})[0] and facts.nothing('CNLD', {'LCNAME': 'A', 'FX': 0}) and not facts.nothing('CNLD', {'FX': 0, 'MZ': 2}) and not facts.nothing('BTMP', {'NUM': 0}))
    S = lambda d, a: {'1': {'NAME': 'S', 'DURATION': 14, 'ADD_STEP': a, 'ACT_LOAD': [{'LOAD_NAME': 'L', 'DAY': d}]}}; t('load day needs its step', c('STAG', S('7.000000', []))[0] and not c('STAG', S('7.000000', [7]))[0] and not c('STAG', S('LAST', []))[0])
    t('moving load control is whole', not c('MVCTID', {'1': facts.control(1)})[0]+c('MVCTID', {'1': facts.control(1)})[1] and c('MVCTID', {'1': {'iIGP': 0}})[1] and set(json.load(open(os.path.join(os.path.dirname(HERE), 'live_schemas.json'), encoding='utf8'))['api']['DB/MVCTID'])-set(facts.control(1)) == {'DIST'})
    V = lambda a: {'1': {'NAME': 'U', 'vCOMB': [{'ANAL': a, 'LCNAME': 'Dead Load', 'FACTOR': 1}]}}; t('no stage result in a combination', c('LCOM-CONC', V('CS'))[0] and not c('LCOM-CONC', V('ST'))[0])
    t('create only key', not d({'CALC_OPT': True, 'A': 1}, {'A': 1}) and d({'CALC_OPT': True}, {'CALC_OPT': False}))
    p = os.path.join(W, 'mm.mcb'); t0 = time.time(); t('no solver file is said', 'before the solver started' in solverlog.why(p, t0) and 'no known file' in solverlog.why(None, t0)); open(p[:-4]+'_Static Load.out', 'w').write('x\nERROR : singular at node 5\n'); t('solver message is given', 'singular at node 5' in solverlog.why(p, t0), solverlog.why(p, t0))
    # keys of the program
    e, w = schema.check('DB/MVCTID', {'1': {'bRG': False, 'RGN': ''}}); t('old moving load keys are found', e or len(w) == 2, (e, w)); e, w = schema.check('DB/MVCTID', {'1': {'bRGP': False, 'RGP': ''}}); t('right moving load keys', not e and not w, (e, w)); e, w = schema.check('DB/CNLD', {'1': {'FX': 1}}); t('key at the wrong place', w and 'ITEMS.FX' in w[0], w)
    t('lost cases', results.lost(['Node', 'Load'], [[1, 'A'], [1, 'B']], ['A(ST)', 'B(ST)', 'C(ST)']) == ['C(ST)'] and results.lost(['Node', 'Load'], [[1, 'other']], ['A(ST)']) == ['A(ST)'] and not results.lost(['Node'], [[1]], ['A(ST)']))
    # mct
    a = '*UNIT\n N, mm\n*NODE\n 1, 0, 0, 0\n 2, 1.50, 0, 0\n*ELEMENT\n 1, BEAM, 1, 1, 1, 2, 0\n*STLDCASE\n A, D,\n*USE-STLD, A\n*CONLOAD\n 1to2, 0, 0, -5, 0, 0, 0, \n*ENDDATA\n'
    f = lambda n, s: open(os.path.join(W, n), 'w').write(s) and os.path.join(W, n); q = mct_tools.compare(f('a.mct', a), f('b.mct', a.replace('1.50', '1.5').replace('1to2', '1 2').replace('*NODE', '*NODE ; x')), 3); t('same meaning', q['same'], q); q = mct_tools.compare(f('a.mct', a), f('c.mct', a.replace('1.50', '1.6').replace('-5', '-6')), 3); t('changes named', q['different']['*NODE']['changed'] == 1 and q['different']['*CONLOAD of A']['only_in_second'] == 1, q)
    m = mct_tools.mistakes; t('good file', m(a) == [], m(a)); bad = a.replace('*USE-STLD, A', '*USE-STLD, Z').replace('1.50', '#REF!').replace('*ENDDATA', '*STLDCASE\n A, D,\n*GROUP\n g1, 1 9, 1, 0\n*STAGE\n NAME=S1, 1, YES, NO\n AELEM=g1, 7, g9, 7\n ABNDR=b1, DEFORMED\n*CONSTRAINT\n 5, 111, \n*ENDDATA'); L = ' | '.join(m(bad)); t('mistakes found', all(x in L for x in ('twice', 'not defined: Z', '#REF!', 'node 9', 'structure group "g9"', 'boundary group "b1"', 'node 5', '6 or 7 digits')), L)
    # solver files of newer versions
    g = os.path.join(W, 'm1.mcb'); open(g, 'w').write('x'); open(os.path.join(W, 'm1_fes.log'), 'w').write('WARNING [4005] node 7\nLABEL=[CS3(Step-2)]\nWARNING [4024] x\nANALYSIS COMPLETED SUCCESSFULLY\n'); o = solverlog.read(g); t('new log names', o['counts']['instability'] == 1 and o['counts']['no_convergence'] == 1 and 'note_4005' in o and 'PROBLEMS' in o['verdict'], o)
def watcher(t):
    """A run whose answer never comes, on a copy of the client with short times"""
    from fake_midas import make
    F = make(); F.db.update(json.loads(json.dumps(B))); m = Midas(F.url, 'test-key'); g = os.path.join(W, 'long.mcb'); open(g, 'w').write('x'); m.file = g; log = os.path.join(W, 'long_1.log'); m.claim('analysis'); m.own()
    def ans(b): return {'SS_Table': {'HEAD': ['Node', 'DZ'], 'DATA': [['1', '0.1']]}}
    F.slow = 60; open(log, 'w').write('LABEL=[CS2(Step-1)]'); t0 = time.time(); q = m.analyse(patient=1, quiet=1, step=.3); t('lost answer, results there', q['results_found'] and 'lost' in q['midas_reply'] and time.time()-t0 < 15, q); t('stage is read from the log', 'CS2' in m.stage)
    m.release(); t('MIDAS is free again although the old request still waits', m.status()['Node'] == 3)
    m.claim('analysis'); m.own(); F.none = True; open(log, 'w').write('x')
    try: m.analyse(patient=1, quiet=.5, step=.2); t('no results is an error', False)
    except MidasUnknownState: t('no results is an error', False)
    except MidasError as e: t('no results is an error', 'no results' in str(e), e)
    m.release(); F.slow = 0; m.claim('analysis'); m.own(); q = m.analyse(patient=1, quiet=.5, step=.2); t('"complete" without results is told', q['results_found'] is False and 'WARNING' in q); m.release(); F.none = False
    m.claim('analysis'); m.own(); F.fail['/doc/ANAL'] = (504, {}); open(log, 'w').write('x'); q = m.analyse(patient=1, quiet=.5, step=.2); t('504 with results', q['results_found'] is True); m.file = None
    try: m.analyse(patient=1, quiet=.5, step=.2); t('504 without files is unknown', False)
    except MidasUnknownState: t('504 without files is unknown', True)
    m.release()
async def main():
    async with Run('real') as r:
        global W
        W, F, t = r.W, r.F, r.t; small(t); h = threading.Thread(target=watcher, args=(t,)); h.start()
        p, q = await r.plan('midas_batch_write', title='base model', tables=B); t('all keys are sent', F.db['CNLD']['2']['ITEMS'][1]['FX'] == 0 and F.db['CNLD']['2']['ITEMS'][1]['GROUP_NAME'] == '', F.db['CNLD'])
        # own numbers
        await r.no('gap number', 'own numbers', 'midas_batch_write', title='gap', tables={'STLD': {'9': {'NAME': 'C', 'TYPE': 'D', 'DESC': ''}}}); await r.no('gap number in a single write', 'own numbers', 'midas_db_write', table='STLD', records={'9': {'NAME': 'C', 'TYPE': 'D', 'DESC': ''}})
        # taking loads out: a PUT alone would keep them
        keep = json.dumps(F.db, sort_keys=True); await r.no('dropping a line in a single write', 'never removes a line', 'midas_db_write', table='CNLD', records={'2': {'ITEMS': [{'ID': 2, 'LCNAME': 'B', 'FZ': -7}]}}, mode='change', confirm=True)
        p, q = await r.plan('midas_remove_loads', load_cases=['A']); t('one case is out, the other stays', [x['LCNAME'] for x in F.db['CNLD']['2']['ITEMS']] == ['B'] and p['info']['load_lines_removed'] == {'CNLD': 1}, F.db['CNLD']); p, q = await r.plan('midas_remove_loads', load_cases=['B']); t('empty record is gone', not F.db['CNLD']); await r.no('unknown case', 'Not in the model', 'midas_remove_loads', load_cases=['X'])
        F.db.clear(); F.db.update(json.loads(keep))
        # undo of a changed record
        s = await r.ok('midas_batch_write', title='will fail', tables={'CNLD': {'2': {'ITEMS': [dict(x, GROUP_NAME=x['GROUP_NAME']) for x in F.db['CNLD']['2']['ITEMS']]+[{'ID': 3, 'LCNAME': 'B', 'GROUP_NAME': 'G', 'FX': 9}]}}, 'EIGV': {'1': {'TYPE': 'LANCZOS', 'iFREQ': 5}}, 'STLD': {'3': {'NAME': 'C', 'TYPE': 'D', 'DESC': ''}}}, used_numbers='replace'); F.reject = 'EIGV'; await r.no('error after a change', 'was removed again', 'midas_apply_plan', plan_id=s['plan_id'], confirm=True); F.reject = ''; F.db.pop('EIGV', None); t('model as before', json.dumps({k: v for k, v in F.db.items() if v}, sort_keys=True) == json.dumps({k: v for k, v in json.loads(keep).items() if v}, sort_keys=True), F.db['CNLD'])
        # names that do not exist
        await r.no('missing load group', 'load group "Q"', 'midas_batch_write', title='abc', tables={'BMLD': {'1': {'ITEMS': [{'ID': 1, 'LCNAME': 'A', 'GROUP_NAME': 'Q', 'CMD': 'BEAM', 'TYPE': 'UNILOAD', 'DIRECTION': 'GZ', 'D': [0, 1, 0, 0], 'P': [-1, -1, 0, 0]}]}}}); await r.no('missing node in group', 'node 77', 'midas_batch_write', title='abc', tables={'GRUP': {'1': {'NAME': 'g', 'P_TYPE': 0, 'N_LIST': [1, 77], 'E_LIST': [1]}}}); await r.no('missing group in stage', 'structure group "zz"', 'midas_batch_write', title='abc', tables={'STAG': {'1': {'NAME': 'CS1', 'DURATION': 1, 'ACT_ELEM': [{'GRUP_NAME': 'zz', 'AGE': 7}]}}})
        # delete looks for users
        await r.no('section in use', 'elements 1to2', 'midas_db_delete', table='SECT', ids=[1], confirm=True); await r.no('load case in use', 'CNLD at 2', 'midas_db_delete', table='STLD', ids=[1], confirm=True); await r.no('node in use', 'elements', 'midas_db_delete', table='NODE', ids=[2], confirm=True); await r.ok('midas_db_delete', table='STLD', ids=[1], although_used=True, confirm=True); F.db['STLD']['1'] = B['STLD']['1']
        # hidden errors of the program
        F.fail['/db/NODE'] = (201, {'ERROR': {'MESSAGE': 'Wrong Field'}}); await r.no('error inside 201', 'Wrong Field', 'midas_db_read', table='NODE'); F.fail.clear(); F.tablekey = 'empty'; F.table = lambda a: (['Index', 'Node', 'Load', 'FZ'], [[1, 1, 'A', 5]]); s = await r.ok('midas_results', table='REACTIONG', load_cases=['A(ST)']); t('table named "empty" is read', s['rows'] == 1, s); await r.no('missing case', 'no result for B(ST)', 'midas_results', table='REACTIONG', load_cases=['A(ST)', 'B(ST)']); F.tablekey = ''; await r.no('wrong table', 'REACTIONG', 'midas_results', table='REACTIONX'); F.table = None; s = await r.ok('midas_results', table='EIGENVALUEMODE'); t('components are sent', F.log[-1][2]['Argument']['COMPONENTS'][:2] == ['Node', 'Mode'])
        # combination in its parts
        V = {'A(ST)': 10., 'B(ST)': -4., 'U1(CBC)': 13.5-6}; F.db['LCOM-CONC'] = {'1': {'NAME': 'U1', 'ACTIVE': 'STRENGTH', 'iTYPE': 0, 'vCOMB': [{'ANAL': 'ST', 'LCNAME': 'A', 'FACTOR': 1.35}, {'ANAL': 'ST', 'LCNAME': 'B', 'FACTOR': 1.5}]}, '2': {'NAME': 'E', 'ACTIVE': 'STRENGTH', 'iTYPE': 1, 'vCOMB': []}}
        F.table = lambda a: (['Index', 'Elem', 'Load', 'Part', 'Axial', 'Shear-y', 'Shear-z', 'Torsion', 'Moment-y', 'Moment-z'], [[1, 1, a['LOAD_CASE_NAMES'][0], q, 0, 0, 0, 0, V[a['LOAD_CASE_NAMES'][0]]*f, 0] for q, f in (('I[1]', 1), ('2/4', .5), ('J[2]', 0))]); s = await r.ok('midas_combination_parts', combination='U1', element=1); t('parts and sum', s['sum']['Moment-y'] == 7.5 and s['agrees_with_midas'] is True and s['rows'][0]['share']['Moment-y'] == 13.5, s); V['U1(CBC)'] = 9; s = await r.ok('midas_combination_parts', combination='U1', element=1, part='2/4'); t('wrong sum is told', s['agrees_with_midas'] is False and 'Moment-y' in s['WARNING'], s); await r.no('envelope is no sum', 'not a sum', 'midas_combination_parts', combination='E', element=1); F.table = None
        # files and analysis
        await r.no('analysis of an unnamed model', 'file name', 'midas_run_analysis', confirm=True); f = os.path.join(W, 'my.mcb'); await r.ok('midas_project', action='save_as', path=f); n = len(F.log); s = await r.ok('midas_run_analysis', confirm=True); L = [x[1] for x in F.log[n:]]; t('saved before the analysis', L.index('/doc/SAVE') < L.index('/doc/ANAL') and s['results_found'] is True, s); await r.no('Program Files', 'access denied', 'midas_project', action='open', path='C:\\Program Files\\x.mcb', confirm=True) if os.path.isfile('C:\\Program Files\\x.mcb') else None; s = await r.ok('midas_project', action='open', path=f, confirm=True)
        s = await r.ok('midas_status'); t('relay state, no name of the user', s['relay']['status'] == 'connected' and 'someone' not in json.dumps(s), s)
        s = await r.ok('midas_known_risks', words='STCT'); t('risks', 'STCT' in s['risks'][0]['about'] and len((await r.ok('midas_known_risks'))['risks']) >= 25); s = await r.ok('midas_live_schema', table='CNLD'); t('live keys', s['keys']['ITEMS.FX'] == 'number'); s = await r.ok('midas_live_schema', table='NODE', from_program=True); t('new key of this version', 'NEWKEY' in s['new_in_this_version'] and 'Y' in s['gone_in_this_version'], s)
        s = await r.ok('midas_result_tables', words='tendon stress limit'); t('table found', any(x['table'] == 'TNDN_STRS_LIMIT_CHECK' for x in s['found'][:3]), s); s = await r.ok('midas_mct_compare', first=os.path.join(W, 'a.mct'), second=os.path.join(W, 'c.mct')); t('compare tool', not s['same'])
        h.join(60); t('watcher finished', not h.is_alive())
    print('real: %d passed, %d failed %s' % (r.good, len(r.bad), r.bad), flush=True); os._exit(bool(r.bad))
asyncio.run(main())
