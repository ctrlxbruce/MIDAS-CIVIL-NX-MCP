"""python tests/run_tests.py    Starts the real server as Claude Code or Codex does (stdio) and calls its tools against fake_midas.py. It is no proof for real Civil NX."""
import asyncio, json, os, shutil, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__)); TOP = os.path.dirname(HERE); sys.path.insert(0, HERE)
from fake_midas import make
from mcp import Client, StdioServerParameters
from mcp.client.stdio import stdio_client
F = make(); W = tempfile.mkdtemp(); LIB = os.path.join(W, 'library'); ok = [0]; bad = []
def t(name, c):
    ok[0] += bool(c)
    if not c: bad.append(name); print('FAIL', name)
def books():
    from reportlab.pdfgen import canvas
    os.environ['MIDAS_LIBRARY_DIR'] = LIB; sys.path.insert(0, TOP); import library; b = os.path.join(W, 'books'); os.makedirs(b); p = canvas.Canvas(os.path.join(b, 'Test Code.pdf'))
    for x in ('First page about loads and other matters of a test book', 'Clause 10.3 shear reinforcement: stirrup spacing in a test book'): p.drawString(50, 700, x); p.showPage()
    p.save(); library.build_codes(b); library.save('manual', [('MIDAS manual', '', 1)], [('MIDAS manual', '99999999999', 'Tendon', 'text about a tapered anchorage')])
async def main():
    env = dict(os.environ, MIDAS_BASE_URL=F.url, MIDAS_MAPI_KEY='test-key', MIDAS_WORK_DIR=W, MIDAS_LIBRARY_DIR=LIB, PYTHONUTF8='1')
    async with Client(stdio_client(StdioServerParameters(command=sys.executable, args=[os.path.join(TOP, 'server.py')], env=env))) as c:
        async def call(n, **a):
            r = await c.call_tool(n, a); s = r.content[0].text if r.content else ''
            try: return r.is_error, json.loads(s)
            except ValueError: return r.is_error, s
        async def no(name, word, n, **a):
            before = len([x for x in F.log if x[0] != 'GET' and not x[1].startswith('/post')]); e, s = await call(n, **a); after = len([x for x in F.log if x[0] != 'GET' and not x[1].startswith('/post')])
            t(name+' refused', e and word.lower() in str(s).lower()); return after-before
        L = (await c.list_tools()).tools; t('189 tools', len(L) == 189); t('all labelled', all(x.annotations and x.description for x in L))
        e, s = await call('midas_status'); t('status', not e and s['connected'] and s['unit']['DIST'] == 'M')
        e, s = await call('midas_manual_search', query='tendon profile'); t('search', not e and s['titles'][0].get('api') == 'DB/TDNA' and 'LIBRARY.bat' in s['note']); await no('no books', 'LIBRARY.bat', 'irc_search', query='shear')
        books(); e, s = await call('irc_search', query='shear stirrup'); t('book search', not e and s['found'][0]['pdf_page'] == 2 and s['found'][0]['book'] == 'Test Code'); e, s = await call('irc_page', book='Test Code', pdf_page=2); t('book page', not e and 'stirrup' in s)
        p = await c.call_tool('irc_page', {'book': 'Test Code', 'pdf_page': 2, 'picture': True}); t('book picture', not p.is_error and [x.type for x in p.content] == ['text', 'image'] and len(p.content[1].data) > 5000); await no('no such page', '2 pages', 'irc_page', book='Test Code', pdf_page=9); await no('no such book', 'Test Code', 'irc_page', book='X', pdf_page=1)
        e, s = await call('irc_search', query='" OR ) shear*'); t('odd signs in search', not e); e, s = await call('midas_manual_search', query='tapered anchorage'); t('manual full text', not e and s['full_text'][0]['page'] == '99999999999'); e, s = await call('midas_manual_page', page='99999999999'); t('manual page offline', not e and 'anchorage' in s)
        # writing
        e, s = await call('midas_db_write', table='NODE', records={'1': {'X': 0, 'Y': 0, 'Z': 0}, '2': {'X': 5, 'Y': 0, 'Z': 0}}); t('add nodes', not e and s['written_and_read_back'] == 2)
        t('no send', await no('used number', 'already used', 'midas_db_write', table='NODE', records={'2': {'X': 9}}) == 0); t('kept', F.db['NODE']['2']['X'] == 5)
        t('no send 2', await no('change without yes', 'confirm', 'midas_db_write', table='NODE', records={'2': {'X': 9}}, mode='change') == 0)
        e, s = await call('midas_db_write', table='node', records={'2': {'X': 6, 'Y': 0, 'Z': 0}}, mode='change', confirm=True); t('change', not e and F.db['NODE']['2']['X'] == 6 and s['previous']['2']['X'] == 5)
        await no('unknown table', 'not in the official', 'midas_db_write', table='FOO', records={'1': {}}); await no('path trick', 'not in the official', 'midas_db_read', table='NODE/../../doc/NEW')
        e, s = await call('midas_db_write', table='UNIT', records={'1': {'DIST': 'MM'}}, mode='change', confirm=True); t('unit', not e)
        F.drop = 1; await no('silent loss found', 'not in', 'midas_db_write', table='ELEM', records={'1': {'TYPE': 'BEAM'}}); F.drop = 0
        e, s = await call('midas_db_read', table='MVLDid'); t('empty table', not e and s['total'] == 0); t('official spelling', F.log[-1][1] == '/db/MVLDid')
        t('no delete', await no('delete without yes', 'confirm', 'midas_db_delete', table='NODE', ids=[2]) == 0)
        e, s = await call('midas_db_delete', table='NODE', ids=[2], confirm=True); t('delete one only', not e and list(F.db['NODE']) == ['1'])
        F.db['NODE'].update({'3': {'X': 1}, '4': {'X': 2}}); F.wipe = 1; await no('table wipe stopped', 'written back', 'midas_db_delete', table='NODE', ids=[3], confirm=True); t('others restored', set(F.db['NODE']) == {'1', '4'}); F.wipe = 0; F.db['NODE'].pop('4')
        # errors
        F.fail['/ope/PROJECTSTATUS'] = (200, {'error': {'message': 'boom'}}); await no('error with status 200', 'boom', 'midas_status'); F.fail['/ope/PROJECTSTATUS'] = (404, {'message': 'client does not exist'}); await no('not connected', 'Connected', 'midas_status'); F.fail.clear()
        F.fail['/doc/SAVE'] = (0, 0); n = await no('lost answer', 'unknown state', 'midas_project', action='save'); t('sent once', n == 1); F.fail['/doc/SAVE'] = (504, {}); t('gateway sent once', await no('gateway timeout', 'unknown state', 'midas_project', action='save') == 1); F.fail.clear()
        F.round = 1; e, s = await call('midas_db_write', table='CNLD', records={'1': {'ITEMS': [{'ID': 1, 'FZ': -100}]}}); t('difference inside a list', not e and 'FZ' in str(s['differences']) and s['number_of_differences'] == 1); F.round = 0; F.db.pop('CNLD')
        F.fail['/doc/SAVE'] = (200, {'message': 'Save failed'}); await no('failure told in message', 'save failed', 'midas_project', action='save'); F.fail.clear()
        import midas_client; k = midas_client.PcLock(); k.take(); n = await no('second program', 'another program', 'midas_status'); k.free(); e, s = await call('midas_status'); t('free after second program', not e)
        # files
        t('new asks', await no('new without yes', 'confirm', 'midas_project', action='new') == 0); f = os.path.join(W, 'a.mct')
        e, s = await call('midas_project', action='export_mct', path=f); t('export', not e and s['bytes']); t('no overwrite', await no('overwrite', 'exists', 'midas_project', action='export_mct', path=f) == 0); await no('relative path', 'full path', 'midas_project', action='save_as', path='x.mcb'); await no('wrong type', 'must end', 'midas_project', action='save_as', path=os.path.join(W, 'x.exe'))
        # helper for jobs, PSC to MIDAS
        async def psc(n, **a):
            e, s = await call(n, **a)
            while not e and s['state'] == 'running': e, s = await call('midas_job_status', job_id=s['job_id'], wait_seconds=30)
            return e, s
        t('benchmark asks', await no('benchmark without yes', 'confirm', 'midas_benchmark') == 0); e, s = await psc('midas_benchmark', confirm=True); r = s.get('result', {}); t('benchmark', r.get('passed') is True and os.path.isfile(r['file']) and os.path.isfile(r['backup_of_open_model']))
        F.fz = 30; e, s = await psc('midas_benchmark', confirm=True); t('wrong answer found', s['result']['passed'] is False); F.fz = 50; F.round = 1; e, s = await psc('midas_benchmark', confirm=True); t('wrong load stops before analysis', s['state'] == 'failed' and 'No analysis' in s['message']); F.round = 0; e, s = await call('midas_status'); t('free after failed job', not e); F.log[:] = []
        e, s = await psc('psc_design_check'); t('assumed inputs shown', len(s['result']['inputs_still_assumed']) > 0); t('design check', not e and s['state'] == 'done' and s['result']['passed'] in (True, False) and len(s['result']['checks']) > 10); print('  design check:', s.get('result', {}).get('span_m'), 'm, passed', s.get('result', {}).get('passed'), ',', len(s.get('result', {}).get('checks', [])), 'checks', s.get('message', ''))
        e, s = await psc('psc_make_mct'); t('make mct', not e and s['state'] == 'done'); mct = s.get('result', {}).get('path', ''); print('  mct:', s.get('result', {}).get('expected_counts'), s.get('message', ''))
        t('import asks', await no('import into used model', 'confirm', 'midas_import_mct', path=mct) == 0); await call('midas_project', action='new', confirm=True)
        e, s = await call('midas_import_mct', path=mct); t('import', not e and s['result'] == 'counts agree'); await call('midas_project', action='new', confirm=True)
        F.wrong = {'LoadComb(Concrete)': 3}; e, s = await call('midas_import_mct', path=mct); t('partial import found', not e and 'DIFFER' in s['result']); F.wrong = {}
        # analysis
        t('analysis asks', await no('analysis without yes', 'confirm', 'midas_run_analysis', already_saved=True) == 0); F.slow = 9; e, s = await call('midas_run_analysis', already_saved=True, confirm=True); t('returns at once', not e and s['state'] == 'running'); j = s['job_id']
        await no('busy', 'busy', 'midas_status'); await no('second start', 'busy', 'midas_run_analysis', already_saved=True, confirm=True); e, s = await call('midas_job_status', job_id=j, wait_seconds=30); t('analysis done', s['state'] == 'done'); t('one analysis', sum(x[1] == '/doc/ANAL' for x in F.log) == 1)
        F.fail['/doc/ANAL'] = (504, {}); e, s = await call('midas_run_analysis', already_saved=True, confirm=True); s = (await call('midas_job_status', job_id=s['job_id'], wait_seconds=30))[1] if s['state'] == 'running' else s; t('analysis lost', s['state'] == 'unknown'); F.fail.clear(); e, s = await call('midas_status'); t('free again', not e)
        # results
        e, s = await call('midas_results', table='REACTIONG', load_cases=['DL(ST)'], numbers='1 to 2'); t('results', not e and s['extremes']['FZ']['max'] == 525.8 and os.path.isfile(s['csv']) and 'totals' in s); t('request format', F.log[-1][2]['Argument']['NODE_ELEMS'] == {'TO': '1 to 2'})
        e, s = await call('midas_results', table='BEAMFORCE', girders_from_mct=mct); t('girder forces', not e and len(s['girders']) == 3 and s['girders']['G1']['Moment-y']['max'] < s['girders']['G2']['Moment-y']['max'] and "'+ve TPG" in open(s['csv'], encoding='utf-8-sig').read()); print('  girders:', {k: v['Moment-y']['max'] for k, v in s['girders'].items()} if not e else s)
        t('journal without key', 'SENT POST /doc/ANAL' in open(os.path.join(W, 'journal.txt'), encoding='utf8').read() and 'test-key' not in open(os.path.join(W, 'journal.txt'), encoding='utf8').read())
        e, s = await psc('midas_report', title='Test <bridge> & report', contents=['reactions', 'displacements', 'beam_forces'], girders_from_mct=mct, folder=W); r = s.get('result', {})
        t('report', s['state'] == 'done' and all(os.path.getsize(r[k]) > 3000 for k in ('excel', 'pdf')) and os.path.isfile(r['picture']) and r['rows']['Beam forces'] == 158)
        if r:
            from openpyxl import load_workbook
            w = load_workbook(r['excel']); v = [[c.value for c in x] for x in w['Summary'].iter_rows()]; t('report sum of reactions', any(x[0] == 'DL' and abs(x[5]-686.7) < 1e-6 for x in v)); t('report girders', any(x[0] == 'G3' for x in v) and w['Beam forces']['C3'].value == '+ve TPG' and w['Beam forces']['F3'].value == 10); print('  report:', r['pdf'], r['notes'])
        await no('report folder', 'folder not found', 'midas_report', title='abc', folder='C:\\no such folder'); e, s = await psc('midas_report', title='abc', contents=['reactions'], load_cases=['missing(ST)'], picture=False); t('empty report refused', s['state'] == 'failed' and 'No report was made' in s['message']); e, s = await call('midas_status'); t('free after report', not e)
        # report for one thing
        from openpyxl import load_workbook
        async def rp(n, **a):
            e, s = await psc(n, **a); r = s.get('result', {}) if isinstance(s, dict) else {}; good = not e and s['state'] == 'done' and all(os.path.getsize(r[k]) > 2000 for k in ('excel', 'pdf'))
            if not good: print('  ', n, s)
            return good, r, [[c.value for c in x] for x in load_workbook(r['excel'])['Summary'].iter_rows()] if good else []
        F.db.update({'TDGR': {'1': {'NAME': 'G1'}, '2': {'NAME': 'G2'}}, 'STAG': {'1': {'NAME': 'CS1'}, '2': {'NAME': 'CS2'}}}); has = lambda v, *w: any(all(x in r for x in w) for r in v)
        g, r, v = await rp('midas_report_reactions', load_cases=['DL(ST)', 'LL(MV:max)'], folder=W); t('reactions report', g and has(v, 'DL', 686.7) and len(r['pictures']) == 2 and not any('no rows' in n for n in r['notes'])); x = [q[2]['Argument']['RESULT_GRAPHIC'] for q in F.log if q[1] == '/view/CAPTURE' and 'RESULT_GRAPHIC' in q[2]['Argument']][-1]; t('picture request', x['LOAD_CASE_COMB'] == {'TYPE': 'MV', 'MINMAX': 'Max', 'NAME': 'LL', 'STEP_INDEX': 1})
        g, r, v = await rp('midas_report_girder_forces', girders_from_mct=mct, load_cases=['DL(ST)']); t('girder report', g and has(v, 'G3', 'Moment-y') and len(r['pictures']) == 2); g, r, v = await rp('midas_report_deflection', construction_stages=True); t('deflection report', g and any('No diagrams' in x for x in r['notes'])); t('stage switch', [q for q in F.log if q[1] == '/post/TABLE'][-1][2]['Argument']['OPT_CS'] is True)
        g, r, v = await rp('midas_report_stresses', compression_limit=14, tension_limit=2); t('stress limits', g and has(v, 'compression', -14, 'NOT OK in 1 rows') and has(v, 'tension', 2, 'OK')); g, r, v = await rp('midas_report_tendons'); t('tendon report', g and r['rows']['Tendon loss'] == 2 and [q[2]['Argument']['ADDITIONAL']['SET_TENDON_PARAMS'] for q in F.log if q[1] == '/post/TABLE' and 'ADDITIONAL' in q[2]['Argument']][-1] == {'TENDON_GROUP': 'G2', 'STAGE': 'CS2'})
        g, r, v = await rp('midas_report_quantities'); t('quantities report', g and r['rows']['Load summary Z'] == 1); g, r, v = await rp('midas_report_vibration'); t('vibration report', g and has(v, 0.321))
        g, r, v = await rp('psc_design_report', folder=W); t('design report', g and has(v, 'OK') and r['passed'] in (True, False)); print('  design report:', r)
        # load combinations in the open model
        e, s = await psc('midas_report_combinations'); t('no combinations yet', 'no load combinations' in s['message'])
        F.db.update({'STAG': {}, 'STLD': {str(i): {'NAME': n, 'TYPE': k} for i, (n, k) in enumerate((('SW', 'D'), ('WC', 'DW'), ('Rise', 'T'), ('Fall', 'T'), ('Brake', 'BRK'), ('PS', 'PS'), ('Odd', 'USER')), 1)}, 'MVLDID': {'1': {'LCNAME': 'LL-A'}, '2': {'LCNAME': 'LL-70R'}}, 'SPLC': {'1': {'NAME': 'EQ-L', 'DIR': 'XY', 'ANGLE': 0}}, 'LCOM-CONC': {'5': {'NO': 5, 'bCB': False, 'NAME': 'Mine', 'ACTIVE': 'STRENGTH', 'iTYPE': 0, 'DESC': 'by hand', 'vCOMB': [{'ANAL': 'ST', 'LCNAME': 'SW', 'FACTOR': 2}]}}})
        C = F.db['LCOM-CONC']; hand = json.dumps(C['5']); irc = dict(groups={'leave_out': ['Odd(ST)']}, prestress_low=.7, prestress_high=.9)
        n = len(F.log); e, s = await call('midas_irc_combinations'); t('preview sends nothing', not e and s['state'].startswith('PREVIEW') and s['not_understood'] == ['Odd(ST)'] and len(s['needed_before_writing']) == 2 and all(q[0] == 'GET' for q in F.log[n:])); t('traffic is stated', 'traffic' in s and ('moving load' in s['traffic'] or s['traffic'].startswith('NO TRAFFIC')))
        t('unclear case stops', await no('unclear case', 'Odd(ST)', 'midas_irc_combinations', confirm=True) == 0); await no('unknown case', 'not in the model', 'midas_irc_combinations', groups={'dead': ['X(ST)']}); await no('unknown group', 'Unknown load group', 'midas_irc_combinations', groups={'x': []})
        await no('stage result in a group', 'do not go into load combinations', 'midas_irc_combinations', groups={'dead': ['Dead Load(CS)']}); await no('stage result in own combination', 'do not go into load combinations', 'midas_combination', confirm=True, combinations=[{'name': 'X1', 'terms': [{'case': 'Dead Load(CS)', 'factor': 1}]}])
        F.db['STLD']['1']['TYPE'] = 'CS'; e, s = await call('midas_irc_combinations', **irc); t('load only in stages is asked', any('SW (dead)' in x and 'would be missing' in x for x in s['needed_before_writing']) and not any('SW ' in x for x in s['combinations']))
        await no('load only in stages is not written', 'would be missing', 'midas_irc_combinations', confirm=True, **irc); await no('stage load type in a group', 'type construction stage load', 'midas_irc_combinations', confirm=True, **dict(irc, groups={'leave_out': ['Odd(ST)'], 'dead': ['SW(ST)']})); await no('stage load type in own combination', 'type construction stage load', 'midas_combination', confirm=True, combinations=[{'name': 'X1', 'terms': [{'case': 'SW(ST)', 'factor': 1}]}])
        F.db['STLD']['1']['TYPE'] = 'D'; F.db['STLD']['8'] = {'NAME': 'CS SW', 'TYPE': 'CS'}; e, s = await call('midas_irc_combinations', **irc); t('stage twin stays out', not e and 'needed_before_writing' not in s and any('CS SW' in x for x in s['notes']) and not any('CS SW' in x for x in s['combinations'])); e, s = await call('midas_combination_coverage'); t('stage case is no gap', s['only_for_the_stages'] == ['CS SW(ST)'] and 'CS SW(ST)' not in s['cases_in_no_combination']); F.db['STLD'].pop('8')
        for F.code in ('CB', 'CBC'):
            for k in list(C): C.pop(k) if k != '5' else None
            e, s = await psc('midas_irc_combinations', confirm=True, **irc); r = s.get('result', {}); N = {x['NAME']: x for x in C.values()}; f = lambda n: {x['LCNAME']: x['FACTOR'] for x in N[n]['vCOMB']}
            t('written with '+F.code, s['state'] == 'done' and r['code_for_nested'] == F.code and len(C) == r['total']+1 and json.dumps(C['5']) == hand)
            if s['state'] != 'done': print(s); break
        t('IRC factors', f('IRC-U1-LL-TEMP') == {'SW': 1.35, 'WC': 1.75, 'IRC-LL': 1.5, 'IRC-BRK': 1.5, 'IRC-TEMP-U': .9} and f('IRC-U3-TEMP')['IRC-LL'] == 1.15 and f('IRC-U8-EQL2')['EQ-L'] == -1.5 and f('IRC-U8M-EQL1')['SW'] == 1 and f('IRC-F1-LL-TEMP-PMIN') == {'SW': 1, 'IRC-SURF': 1, 'PS': .7, 'IRC-LL': .75, 'IRC-BRK': .75, 'IRC-TEMP-U': .5} and N['IRC-ULS-ENV']['iTYPE'] == 1 and N['IRC-SLS-QP']['ACTIVE'] == 'SERVICE')
        ids = {x['NAME']: k for k, x in C.items()}; F.db['SPLC'] = {}; e, s = await psc('midas_irc_combinations', confirm=True, **dict(irc, prestress_low=.65)); t('update keeps numbers and clears old', s['state'] == 'done' and not s['result']['added'] and len(s['result']['removed']) == 4 and all(ids[x['NAME']] == k for k, x in C.items()) and {x['FACTOR'] for x in C[ids['IRC-QP-PMIN']]['vCOMB'] if x['LCNAME'] == 'PS'} == {.65} and json.dumps(C['5']) == hand)
        keep = json.dumps(C, sort_keys=True); F.lose = 'IRC2-ULS-ENV'; e, s = await psc('midas_irc_combinations', confirm=True, prefix='IRC2-', **irc); t('failure puts all back', s['state'] == 'failed' and 'put back as before' in s['message'] and json.dumps(C, sort_keys=True) == keep); F.lose = ''; e, s = await call('midas_status'); t('free after failed write', not e)
        F.fail['/db/LCOM-CONC'] = (0, 0); e, s = await call('midas_irc_combinations'); t('lost read', e); F.fail.clear()
        one = [{'name': 'Test LL', 'terms': [{'case': 'SW(ST)', 'factor': 1.35}, {'case': 'LL-A(MV)', 'factor': 1.5}]}, {'name': 'Test Env', 'method': 'envelope', 'limit_state': 'service', 'terms': [{'case': 'Test LL(CB)', 'factor': 1}, {'case': 'Mine(CB)', 'factor': 1}]}]
        e, s = await call('midas_combination', combinations=one); t('own preview', not e and 'PREVIEW' in s['state'] and s['combinations'][0] == 'Test LL = 1.35 SW + 1.5 LL-A'); e, s = await psc('midas_combination', combinations=one, confirm=True); N = {x['NAME']: x for x in C.values()}; t('own combination', s['state'] == 'done' and N['Test Env']['iTYPE'] == 1 and [x['ANAL'] for x in N['Test Env']['vCOMB']] == ['CBC', 'CBC'] and json.dumps(C['5']) == hand)
        await no('own wrong case', 'not in the model', 'midas_combination', combinations=[{'name': 'A', 'terms': [{'case': 'Nope(ST)', 'factor': 1}]}], confirm=True); t('foreign name safe', await no('foreign name', 'did not make', 'midas_combination', combinations=[{'name': 'Mine', 'terms': [{'case': 'SW(ST)', 'factor': 1}]}], confirm=True) == 0)
        g, r, v = await rp('midas_report_combinations'); t('combinations report', g and has(v, 'Mine') and has(v, 'IRC-ULS-ENV'))
        await no('no result', 'analysis', 'midas_results', table='REACTIONG', load_cases=['missing(ST)']); await no('losses need stage', 'tendon_group', 'midas_results', table='TNDN_LOSS_FORCE'); e, s = await call('midas_results', table='REACTIONG', length_unit='mm'); t('unit warning', 'WARNING' in s); await no('export path blocked', 'extra may not', 'midas_results', table='REACTIONG', extra={'EXPORT_PATH': 'C:\\x'})
        t('call not sent', await no('api call asks', 'confirm', 'midas_api_call', endpoint='VIEW/CAPTURE', body={}) == 0); await no('api call no db', 'outside', 'midas_api_call', endpoint='DB/NODE', method='DELETE'); e, s = await call('midas_api_call', endpoint='OPE/PROJECTSTATUS', method='GET'); t('api call', not e and 'PROJECTSTATUS' in s['midas_reply'])
        await no('mct shell asks', 'confirm', 'midas_mct_command', commands='*NODE\n 1,0,0,0')
    env['MIDAS_MAPI_KEY'] = 'wrong'
    async with Client(stdio_client(StdioServerParameters(command=sys.executable, args=[os.path.join(TOP, 'server.py')], env=env))) as c:
        r = await c.call_tool('midas_status', {}); t('wrong key', r.is_error and 'MAPI-Key' in r.content[0].text and 'wrong' not in r.content[0].text)
    env['MIDAS_BASE_URL'] = 'https://example.com/civil'
    async with Client(stdio_client(StdioServerParameters(command=sys.executable, args=[os.path.join(TOP, 'server.py')], env=env))) as c:
        r = await c.call_tool('midas_status', {}); t('foreign server refused', r.is_error and 'midasit.com' in r.content[0].text)
asyncio.run(main()); shutil.rmtree(W, ignore_errors=True); print('%d passed, %d failed' % (ok[0], len(bad))); sys.exit(bool(bad))
