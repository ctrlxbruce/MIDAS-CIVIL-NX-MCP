import asyncio, json, os, sys, time
from helper import Run
N = {str(i): {'X': float(i), 'Y': 0, 'Z': 0} for i in range(1, 4)}
async def main():
    async with Run('safety') as r:
        F, W, t = r.F, r.W, r.t
        s = await r.ok('midas_capabilities'); t('capabilities', s['connection']['ok'] and 'not_tested' in s and s['answers']['steel design (KDS)']['problems'], s)
        MAT = {'1': {'TYPE': 'CONC', 'NAME': 'M35', 'PARAM': [{'P_TYPE': 2, 'ELAST': 32e6, 'POISN': .2, 'THERMAL': 1.2e-5, 'DEN': 25, 'MASS': 0}]}}; SEC = {'1': {'SECTTYPE': 'DBUSER', 'SECT_NAME': 'R', 'SECT_BEFORE': {'SHAPE': 'SB', 'DATATYPE': 2, 'SECT_I': {'vSIZE': [1, .5]}}}}
        E = {'1': {'TYPE': 'BEAM', 'MATL': 1, 'SECT': 1, 'NODE': [1, 2], 'ANGLE': 0}, '2': {'TYPE': 'BEAM', 'MATL': 1, 'SECT': 1, 'NODE': [2, 3], 'ANGLE': 0}}; T = {'ELEM': E, 'NODE': N, 'MATL': MAT, 'SECT': SEC}
        n = await r.no('wrong key', 'did you mean X', 'midas_batch_write', title='abc', tables={'NODE': {'1': {'x': 1}}}); t('nothing sent', n == 0)
        await r.no('wrong type', 'wants integer', 'midas_batch_write', title='abc', tables={'ELEM': {'1': {'TYPE': 'BEAM', 'MATL': 'one'}}}); await r.no('missing node', 'node 9 does not exist', 'midas_batch_write', title='abc', tables=dict(T, ELEM={'1': dict(E['1'], NODE=[1, 9])})); await r.no('wrong key in single write', 'not on the official page', 'midas_db_write', table='NODE', records={'1': {'Q': 1}})
        await r.no('spelling of a value', 'write "UNILOAD"', 'midas_batch_write', title='abc', tables={'BMLD': {'1': {'ITEMS': [{'LCNAME': 'a', 'TYPE': 'UNI LOAD'}]}}})
        p, q = await r.plan('midas_batch_write', title='three nodes', tables=T); t('order of tables', [x['table'] for x in p['would_write']] == ['NODE', 'ELEM', 'MATL', 'SECT'] or [x['table'] for x in p['would_write']].index('NODE') < [x['table'] for x in p['would_write']].index('ELEM')); await r.no('plan used twice', 'used already', 'midas_apply_plan', plan_id=p['plan_id'], confirm=True)
        a = await r.ok('midas_snapshot'); b = await r.ok('midas_snapshot'); t('same hash', a['model_hash'] == b['model_hash'])
        c = await r.ok('midas_checkpoint', name='first'); t('checkpoint files', set(os.listdir(c['folder'])) == {'model.mct', 'model.json', 'snapshot.json', 'info.json'} and c['hash'] == a['model_hash'])
        F.db['NODE']['2']['X'] = 2.5; d = await r.ok('midas_model_diff', before=a['snapshot']); t('moved node found', not d['same'] and d['tables']['NODE']['changes'][0]['what'] == ['X: 2.0 -> 2.5'] and 'count is the same' in d['notes'][0], d)
        d = await r.ok('midas_model_diff', before='now', after=c['checkpoint']); t('diff the other way', d['tables']['NODE']['changes'][0]['what'] == ['X: 2.5 -> 2.0'], d)
        await r.no('restore asks', 'confirm', 'midas_restore', checkpoint=c['checkpoint']); s = await r.ok('midas_restore', checkpoint=c['checkpoint'], confirm=True); t('restored', s['same_as_checkpoint'] and F.db['NODE']['2']['X'] == 2.0 and s['model_before_this_restore'], s)
        f = os.path.join(c['folder'], 'model.mct'); open(f, 'a').write(' '); await r.no('changed checkpoint', 'was changed', 'midas_restore', checkpoint=c['checkpoint'], confirm=True)
        # old plan, clash, renumber
        s = await r.ok('midas_batch_write', title='one more', tables={'NODE': {'4': {'X': 9, 'Y': 0, 'Z': 0}}}); F.db['NODE']['3']['X'] = 7.0; n = await r.no('old plan', 'changed after this preview', 'midas_apply_plan', plan_id=s['plan_id'], confirm=True); t('old plan sends nothing', n == 0 and '4' not in F.db['NODE'])
        await r.no('used numbers', 'Already used', 'midas_batch_write', title='again', tables=T); p, q = await r.plan('midas_batch_write', title='again', tables=T, used_numbers='renumber'); t('new numbers', F.db['ELEM']['3']['NODE'] == [4, 5] and F.db['ELEM']['3']['MATL'] == 2 and p['info']['new_numbers']['NODE']['1'] == '4', F.db['ELEM'])
        # error in the middle is undone
        keep = json.dumps(F.db, sort_keys=True); s = await r.ok('midas_batch_write', title='will fail', tables={'NODE': {'50': {'X': 1, 'Y': 1, 'Z': 1}}, 'ELEM': {'50': dict(E['1'], NODE=[1, 50])}}); F.reject = 'ELEM'; await r.no('error in the middle', 'was removed again', 'midas_apply_plan', plan_id=s['plan_id'], confirm=True); F.reject = ''; t('undone', json.dumps(F.db, sort_keys=True) == keep)
        s = await r.ok('midas_batch_write', title='lost answer', tables={'NODE': {'60': {'X': 1, 'Y': 1, 'Z': 1}}}); F.fail['/db/NODE'] = None; F.fail.pop('/db/NODE'); s = await r.ok('midas_apply_plan', plan_id=s['plan_id'], confirm=True); t('written', '60' in F.db['NODE'])
        # jobs
        F.fail['/doc/ANAL'] = (504, {}); e, s = await r.call('midas_run_analysis', already_saved=True, confirm=True); t('lost analysis', s['state'] == 'unknown'); F.fail.clear(); n = await r.no('second analysis', 'not known', 'midas_run_analysis', already_saved=True, confirm=True); t('no second analysis', n == 0); j = s['job_id']
        s = await r.ok('midas_job_recovery', action='look', job_id=j); t('look at job', any('/doc/ANAL' in x for x in s['journal']) and s['model_now']['Node'], s); await r.no('settle needs words', 'what_happened', 'midas_job_recovery', action='settle', job_id=j); await r.ok('midas_job_recovery', action='settle', job_id=j, what_happened='reactions are there')
        s = await r.ok('midas_run_analysis', already_saved=True, confirm=True); t('fingerprint kept', len(s['model_hash']) == 64)
        # solver log
        f = os.path.join(W, 'a.mcb'); await r.no('no solver file', 'No solver file', 'midas_solver_log', model_path=f) if os.path.exists(f) else None; open(f, 'w').close(); g = os.path.join(W, 'a.out'); open(g, 'w').write(' ANALYSIS START\n 0 ERRORS, 0 WARNINGS\n ANALYSIS COMPLETED SUCCESSFULLY\n'); s = await r.ok('midas_solver_log', model_path=f); t('clean log', s['verdict'].startswith('no problem'), s)
        open(g, 'w').write('*** ERROR : singular matrix at node 5\n [WARNING] Rotational stiffness\n solution did not converge: not converged\n'); s = await r.ok('midas_solver_log', model_path=f); t('bad log', s['counts'] == {'error': 1, 'instability': 0, 'no_convergence': 1, 'warning': 1} and 'PROBLEMS' in s['verdict'], s)
        open(g, 'w').write('hello\n'); s = await r.ok('midas_solver_log', model_path=f); t('silent log is not good', 'NOT CLEAR' in s['verdict']); os.utime(g, (time.time()-9999,)*2); await r.no('old log', 'older than the last analysis', 'midas_solver_log', model_path=f)
        # project, security, window
        F.db['STAG'] = {'1': {'NAME': 'CS1'}}; s = await r.ok('midas_project', action='save_stage_as', path=os.path.join(W, 'cs1.mcb'), stage='CS1'); await r.no('wrong stage', 'CS1', 'midas_project', action='save_stage_as', path=os.path.join(W, 'cs2.mcb'), stage='X'); s = await r.ok('midas_project', action='export_json', path=os.path.join(W, 'm.json')); await r.no('import into full model', 'not empty', 'midas_project', action='import_json', path=os.path.join(W, 'm.json'), confirm=True); await r.ok('midas_project', action='close', confirm=True); s = await r.ok('midas_project', action='import_json', path=os.path.join(W, 'm.json'), confirm=True); t('json model back', s['model']['Node'] == 7, s)
        s = await r.ok('midas_security'); t('no key shown', 'test-key' not in json.dumps(s)); s = await r.ok('midas_security', action='journal', search='APPROVED'); t('approvals in journal', s['entries'] > 5 and 'test-key' not in json.dumps(s)); s = await r.ok('midas_security', action='old_files'); t('no old files', s['files'] == 0)
        s = await r.ok('midas_gui_bridge'); t('no window here', s['running'] is False, s); await r.no('no such window', 'not open any more', 'midas_gui_bridge', action='press', window=1, button='OK', confirm=True)
        a, b = r.good, r.bad
    # restart: job is remembered; read-only and folder limits
    async with Run('safety2', MIDAS_READ_ONLY='1', MIDAS_ALLOWED_DIRS='C:\\Allowed') as q:
        await q.no('read only', 'read only', 'midas_db_write', table='NODE', records={'1': {'X': 1}}); q.t('nothing written', not q.F.db.get('NODE')); await q.no('folder limit', 'MIDAS_ALLOWED_DIRS', 'midas_project', action='export_mct', path='C:\\Windows\\a.mct'); s = await q.ok('midas_status')
    print('safety: %d passed, %d failed %s' % (a+q.good, len(b+q.bad), b+q.bad)); return bool(b+q.bad)
sys.exit(asyncio.run(main()))
