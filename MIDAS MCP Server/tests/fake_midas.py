"""A small stand-in for Civil NX, only for testing this server. Reply shapes copy the examples of the official manual. It does no structural analysis."""
import json, os, re, sys, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__)))); import facts, mct_tools
class State: pass
def make():
    S = State(); S.db = {'UNIT': {'1': {'FORCE': 'KN', 'DIST': 'M', 'HEAT': 'KJ', 'TEMPER': 'C'}}}; S.count = {}; S.fail = {}; S.log = []; S.drop = 0; S.slow = 0; S.wipe = 0; S.fz = 50; S.round = 0; S.code = 'CBC'; S.lose = ''; S.table = None; S.reject = ''; S.extra = None; S.none = False; S.tablekey = ''; S.merges = 0
    class H(BaseHTTPRequestHandler):
        def log_message(self, *a): pass
        def send(self, c, o):
            b = json.dumps(o).encode(); self.send_response(c); self.send_header('Content-Length', str(len(b))); self.end_headers(); self.wfile.write(b)
        def go(self):
            n = int(self.headers.get('Content-Length') or 0); body = json.loads(self.rfile.read(n) or b'null'); p = self.path; m = self.command; S.log.append((m, p, body))
            if self.headers.get('MAPI-Key') != 'test-key': return self.send(401, {'message': 'invalid key'})
            if p in S.fail: c, o = S.fail[p]; return self.send(c, o) if c else self.connection.close()
            x = S.extra(m, p, body) if S.extra else None
            if x is not None: return self.send(*x)
            if p == '/ope/PROJECTSTATUS':
                k = {'Node': len(S.db.get('NODE', {})), 'Element': len(S.db.get('ELEM', {}))}; k.update(S.count)
                return self.send(200, {'PROJECTSTATUS': {'HEAD': ['Name', 'Count', 'LastNo.'], 'DATA': [[a, str(k[a]), '0'] for a in ('Node', 'Element')], 'HEAD_LOAD': ['Name', 'Count'], 'DATA_LOAD': [[a, str(v)] for a, v in k.items() if a not in ('Node', 'Element')]}})
            if p.startswith('/db/'):
                q = p[4:].split('/'); t = q[0].upper(); d = S.db.setdefault(t, {})
                if t == S.reject and m in ('POST', 'PUT'): return self.send(400, {'error': {'message': 'wrong format'}})
                if m in ('POST', 'PUT') and not getattr(S, 'lenient', False):          # refused by the real program on 30-12-2026
                    A = [r for r in body['Assign'].values() if isinstance(r, dict)]
                    if t == 'BMLD' and any(facts.nothing(t, x) for r in A for x in r.get('ITEMS') or []): return self.send(400, {'error': {'message': '[Error] Load value has(have) been incorrectly entered'}})
                    if t == 'MVCTID' and any('VHMAX' not in r or 'bL' not in r for r in A): return self.send(400, {'error': {'message': 'Wrong Field'}})
                    if t == 'STAG' and any(x['DAY'] not in ('FIRST', 'LAST') and float(x['DAY']) not in r.get('ADD_STEP', []) for r in A for x in r.get('ACT_LOAD') or []): return self.send(400, {'error': {'message': '[Error] Errors detected in Construction Stage Data.(Item:Delay Time)'}})
                    if t in ('SECT', 'TDNA', 'MATL'):
                        body = json.loads(json.dumps(body))
                        for r in body['Assign'].values():
                            if t == 'SECT': r.pop('CALC_OPT', None)
                            if t == 'TDNA' and not r.get('bTP'): r.pop('CNT', None)
                            if t == 'MATL' and str(r.get('TYPE')).upper() == 'USER': r['TYPE'] = 'USER'
                if m == 'POST' and t in facts.SELFNUM and not t.startswith('LCOM'):          # own numbers, but the answer repeats the asked ones
                    n = max(map(int, d), default=0)
                    for i, k in enumerate(sorted(body['Assign'], key=int), 1): d[str(n+i)] = json.loads(json.dumps(body['Assign'][k]))
                    return self.send(200, {t: body['Assign']})
                if m == 'PUT' and not S.drop and not S.round and any(isinstance((r or {}).get('ITEMS'), list) for r in body['Assign'].values()):      # lines are joined by ID; none is removed; missing keys come from the first line
                    for k, r in body['Assign'].items():
                        old = (d.get(k) or {}).get('ITEMS') or []; L = {x.get('ID'): x for x in json.loads(json.dumps(old))}
                        for x in r['ITEMS']: L[x.get('ID')] = dict({a: b for a, b in (old[0] if old else {}).items() if a in facts.ITEMS.get(t, {})}, **x)
                        d[k] = dict(r, ITEMS=list(L.values())); S.merges += 1
                    return self.send(200, {t: body['Assign']})
                if m == 'GET': return self.send(200, {t: d} if d else {'message': ''})
                if t == 'STCT' and not getattr(S, 'lenient', False):          # the stage control comes with the first stage and stays as long as there is one
                    if m == 'POST' and set(body['Assign']) & set(d): return self.send(400, {'error': {'message': 'Key Already Exist'}})
                    if m == 'DELETE' and S.db.get('STAG'): return self.send(400, {'error': {'message': '[Error] Construction Stage Analysis Control Data cannot be deleted when the Construction Stage is registered.'}})
                if t == 'STAG' and m == 'POST' and not S.db.get('STCT') and not getattr(S, 'lenient', False): S.db['STCT'] = {'1': {'bLAST_FINAL': True, 'iINC_NLA': 0, 'iNLA_TYPE': 0, 'bINC_PDL': False, 'bINC_TDE': False}}
                if m == 'DELETE': d.pop(q[1], None) if len(q) > 1 and not S.wipe else d.clear(); return self.send(200, {t: {}})
                if t.startswith('LCOM'):                               # a term with an unknown code is dropped, as a real program may do
                    for k, r in body['Assign'].items():
                        if r['NAME'] == S.lose: continue
                        d[k] = dict(r, NO=int(k), bCB=False, vCOMB=[x for x in r['vCOMB'] if not x['ANAL'].startswith('CB') or x['ANAL'] == S.code])
                elif not S.drop: d.update(json.loads(json.dumps(body['Assign']).replace('-100', '-99')) if S.round else body['Assign'])
                if t == 'MATL':                                        # as the real program: the mass density is kept only when it is switched on
                    for k in body['Assign']:
                        if k in d and not d[k].get('bMASS_DENS'): d[k] = dict(d[k], PARAM=[{a: b for a, b in x.items() if a != 'MASS'} for x in d[k].get('PARAM') or []])
                return self.send(200, {t: body['Assign']})
            if p in ('/doc/IMPORTMXT', '/doc/IMPORT') and open(body['Argument'], encoding='utf8', errors='replace').read(1) == '{': S.db = json.JSONDecoder().raw_decode(open(body['Argument'], encoding='utf8').read())[0]; S.count = {}; return self.send(200, {'message': 'complete'})
            if p == '/doc/IMPORTMXT': S.count = mct_tools.expected(body['Argument']); S.count.update(getattr(S, 'wrong', {})); return self.send(200, {'message': 'complete'})
            if p == '/doc/NEW': S.count = {}; S.db = {'UNIT': S.db['UNIT']}; return self.send(200, {'message': 'complete'})
            if p == '/doc/SAVE': return self.send(200, {'message': 'complete'})
            if p == '/doc/CLOSE': S.count = {}; S.db = {'UNIT': S.db['UNIT']}; return self.send(200, {'message': 'complete'})
            if p in ('/doc/EXPORTMXT', '/doc/EXPORT'): open(body['Argument'], 'w', encoding='utf8').write(json.dumps(S.db)+('\n*ENDDATA\n' if p.endswith('MXT') else '')); return self.send(200, {'message': 'complete'})
            if p == '/doc/STAGAS': open(body['Argument']['EXPORT_PATH'], 'w').write('x'); return self.send(200, {'message': 'complete'})
            if p == '/doc/OPEN':
                S.count = {'Node': 3, 'Element': 2}; return self.send(200, {'message': 'complete'})
            if p == '/config/ver': return self.send(200, {'VER': {'NAME': 'Civil NX', 'VERSION': '2026 (v2.3)'}})
            if p == '/mapikey/verify': return self.send(200, {'user': 'someone', 'program': 'civil', 'keyVerified': True, 'status': 'connected'})
            if p.startswith('/info/db/'): return self.send(200, {'Argument': {'type': 'object', 'properties': {'X': {'type': 'number'}, 'NEWKEY': {'type': 'string', 'enum': ['a', 'b']}}}})
            if p == '/doc/SAVEAS': open(body['Argument'], 'w').write('x'); return self.send(200, {'message': 'complete'})
            if p == '/view/CAPTURE':
                if ' ' in body['Argument'].get('RESULT_GRAPHIC', {}).get('CURRENT_MODE', ''): return self.send(400, {'error': {'message': 'unknown mode'}})
                from PIL import Image
                Image.new('RGB', (160, 90), 'white').save(body['Argument']['EXPORT_PATH']); return self.send(200, {'message': 'complete'})
            if p == '/doc/ANAL' and not getattr(S, 'lenient', False):          # stops of the real program, 01-01-2027
                import checks; D = lambda t: S.db.get(t) or {}; V = {k for k, r in D('SECT').items() if (r.get('SECT_BEFORE') or {}).get('SHAPE') == 'VALU'}
                if D('STAG') and checks.stage_supports(D)[0]: return self.send(400, {'error': {'message': '[Error] Boundary Condition has not been defined'}})
                if any(x.get('bPSC') and str(D('ELEM').get(e, {}).get('SECT')) in V for e, r in D('BTMP').items() for x in r['ITEMS']): return self.send(200, {'message': 'MIDAS CIVIL NX Analysis failed'})
            if p == '/doc/ANAL': time.sleep(S.slow); return self.send(200, {'message': 'complete'})
            if p == '/post/TABLE' and body['Argument']['TABLE_TYPE'] == 'EIGENVALUEMODE' and not body['Argument'].get('COMPONENTS'): return self.send(200, {'error': {'message': 'Unknown Error'}})
            if p == '/post/TABLE' and S.none: return self.send(200, {'message': 'no result'})
            if p == '/post/TABLE' and S.table:
                a = body['Argument']; r = S.table(a)
                return self.send(200, {S.tablekey or a['TABLE_NAME']: dict({'FORCE': a.get('UNIT', {}).get('FORCE', 'kN'), 'DIST': a.get('UNIT', {}).get('DIST', 'm'), 'HEAD': r[0], 'DATA': [[str(x) for x in q] for q in r[1]]})} if r else {'message': 'no result'})
            if p == '/post/TABLE':
                a = body['Argument']; C = [re.sub(r'\((?:\w+?)(?::(\w+))?\)$', lambda g: '(%s)' % g[1] if g[1] else '', c) for c in a.get('LOAD_CASE_NAMES') or []]; full = lambda h, r: [q[:h.index('Load')]+[c]+q[h.index('Load')+1:] for c in C for q in r] if C and 'Load' in h else r
                hd = lambda h, r: self.send(200, {a['TABLE_NAME']: {'FORCE': 'kN', 'DIST': 'm', 'HEAD': h, 'DATA': full(h, r)}})
                if a.get('LOAD_CASE_NAMES') == ['Point(ST)']:      # typed-in answers of the 10 m beam
                    k = a['TABLE_TYPE']; return hd(['Index', 'Node', 'Load', 'FX', 'FY', 'FZ'], [['1', '1', 'Point', '0', '0', str(S.fz)], ['2', '3', 'Point', '0', '0', '50.0']]) if k == 'REACTIONG' else hd(['Index', 'Node', 'Load', 'DX', 'DY', 'DZ'], [['1', '2', 'Point', '0', '0', '-0.0128600823']]) if k == 'DISPLACEMENTG' else hd(['Index', 'Elem', 'Load', 'Part', 'Moment-y'], [['1', '1', 'Point', 'J', '250.0'], ['2', '2', 'Point', 'I', '250.0']])
                k = a['TABLE_TYPE']
                if k == 'ELASTICLINK' or k == 'BEAMSTRESS': return self.send(200, {'message': 'no result'})
                if k == 'BEAMSTRESSPSC': return self.send(200, {a['TABLE_NAME']: {'FORCE': 'N', 'DIST': 'mm', 'HEAD': ['Index', 'Elem', 'Load', 'Part', 'Section Position', 'Sig-xx (Summation)'], 'DATA': [['1', '7', 'SW', 'I', '1', '-14.5'], ['2', '8', 'SW', 'J', '3', '1.2']]}})
                if k == 'TNDN_LOSS_FORCE': return hd(['Index', 'Elem', 'Part', 'Force(After Immediate Loss):A'], [['1', '7', 'I', '1500.5']])
                if k.startswith('TNDN'): return hd(['Index', 'Tendon Name', 'Tendon Elongation/Begin'], [['1', 'G1-C1', '0.081']])
                if k == 'ELEMENTWEIGHT': return hd(['Index', 'No', 'Type', 'No', 'Name', 'Total Weight'], [['1', '7', 'BEAM', '1', 'M50', '44.1']])
                if k.startswith('LOAD_SUMMARY') or k == 'SECTIONALL': return hd(['Index', 'Load', 'Sum'], [['1', 'SW', '-100.0']])
                if k == 'EIGENVALUEMODE': return self.send(200, {a['TABLE_NAME']: {'FORCE': 'kN', 'DIST': 'm', 'HEAD': ['Index', 'Node', 'Mode', 'UZ'], 'DATA': [['1', '1', '1', '0.5']], 'SUB_TABLES': [{'EIGENVALUEANALYSIS': {'HEAD': ['Mode No', 'Period (sec)'], 'DATA': [['1', '0.321']]}}]}})
                if a['TABLE_TYPE'] == 'BEAMFORCE': return hd(['Index', 'Elem', 'Load', 'Part', 'Shear-z', 'Moment -y'], [[str(i), str(i), '+ve TPG', 'I', str(-i), str(i*10)] for i in range(1, 159)])
                if 'missing(ST)' in a.get('LOAD_CASE_NAMES', []): return self.send(200, {'message': 'no result'})
                return self.send(200, {a['TABLE_NAME']: {'FORCE': 'kN', 'DIST': 'm', 'HEAD': ['Index', 'Node', 'Load', 'FX', 'FY', 'FZ'], 'DATA': full(['Index', 'Node', 'Load'], [['1', '1', 'DL', '0.0', '0.5', '160.9'], ['2', '2', 'DL', '0.0', '-0.5', '525.8']]),
                    'SUB_TABLES': [{'SUMMATIONOFREACTIONFORCESPRINTOUT': {'HEAD': ['Load', 'FZ(kN)'], 'DATA': [['DL', '686.7']]}}]}})
            self.send(404, {'message': 'not found'})
        do_GET = do_POST = do_PUT = do_DELETE = go
    s = ThreadingHTTPServer(('127.0.0.1', 0), H); threading.Thread(target=s.serve_forever, daemon=True).start(); S.url = 'http://127.0.0.1:%d' % s.server_port; return S
