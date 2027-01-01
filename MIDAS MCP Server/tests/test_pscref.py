"""PSC I-girder decks: every span has the loads, stages and combinations of the 30 m reference model, the deck ends at the girder ends and the girders have a wide bulb"""
import asyncio, os, re, sys
from helper import Run
import mct_tools
P = os.path.join(mct_tools.PSC, 'program'); sys.path.insert(0, P)
import check_ref as C
text = lambda p: open(p, encoding='cp1252').read().replace('\r', ''); REF = text(os.path.join(P, 'ref_30m.mct')); keys = lambda v: [l.split(';')[0].strip() for l in v.split('\n') if l.startswith('*')]
def block(t, k, case=None):
    if case: t = t.split('*USE-STLD, '+case+'\n')[1].split('*USE-STLD')[0]
    r = t.split('\n'+k, 1)[1].split('\n*', 1)[0].split('\n')[1:]; return [l for l in r if l.strip() and not l.lstrip().startswith(';')]
async def main():
    async with Run('psc reference') as r:
        t = r.t; s = await r.ok('psc_make_mct', span=30, girder_shape='mct'); x = text(s['path']); K = [k for k in dict.fromkeys(keys(REF)) if ',' not in k]; d = [k for k in K if k not in ('*NODE', '*ELEMENT', '*GROUP', '*SECTION', '*DGN-SECT', '*TDN-PROFILE', '*RIGIDLINK', '*ELTEMPER', '*BSTEMPER', '*BEAMLOAD', '*LINELANE(ID)', '*PSC-DGN-OPTION', '*PSC-PRINT-OPT', '*PSC-EXPOSURE_CLASS', '*PSC-SHEAR-CONNECTOR', '*SPAN-INFO', '*DIAGRAM-GROUP') and re.split(r'\n'+re.escape(k)+r'[ \n]', x)[1:] and re.split(r'\n'+re.escape(k)+r'[ \n]', x)[1].split('\n*')[0] != re.split(r'\n'+re.escape(k)+r'[ \n]', REF)[1].split('\n*')[0]]; t('30 m with the girder of the file: other blocks letter by letter', not d, d)
        def look(x):
            T = C.table(C.read(x)); S = T['sec']; N = T['node']; e = [v for v in T['el'].values() if S[v[1]]['name'] == 'End Slab left'][0]; g = S[2]['end'][0][1]; return N[e[2]][0]-S[8]['b']/2, S[8]['off'], g[0]*2, g[4]*2
        for a in ({'span': 20}, {'span': 30}, {'span': 40}, {'span': 35, 'width': 11, 'girders': 4}):
            n = '%g m' % a['span']; s = await r.ok('psc_make_mct', **a); x = text(s['path']); t(n+': same commands in the same order', keys(x) == keys(REF)); bad, info = C.compare(C.read(x), C.read(REF)); t(n+': layout of the reference', not bad, bad); t(n+': whole check', not C.check(x)[0], C.check(x)[0])
            for k in ('*STLDCASE', '*STAGE-CTRL', '*SPLDCASE', '*SFUNCTION', '*EIGEN-CTRL', '*VEHICLE', '*PSC-DGN-PARAM')+(('*LOADCOMB', '*MVLDCASE')+(('*STAGE  ',) if a['span'] == 30 else ()) if a['span'] in (30, 40) else ()): t(n+': '+k.strip()+' as in the reference', block(x, k) == block(REF, k))
            x0, off, web, bulb = look(x); t(n+': deck stops at the girder end, bulb wider than the end block', abs(x0-525) < .6 and off == ['CT']+['0']*6 and bulb-web > 200, (x0, off, web, bulb))
            c = block(x, '*BEAMLOAD', 'SIDL CB.1'); g = a.get('girders', 3); t(n+': barrier is a beam load of the two outer girders', len(c)*g == 2*len(block(x, '*BEAMLOAD', 'WET CONC.')) and all('YES, 0, LY, ' in l and '-0.008' in l for l in c) and '*CONLOAD' not in x)
            await r.call('midas_project', action='new', confirm=True); i = await r.ok('midas_import_mct', path=s['path']); t(n+': counts after the import', i['result'] == 'counts agree', i)
        q = await r.ok('psc_design_check', span=35); t('check of the same girder', q['passed'] and q['section_m']['bb'] == 1.0 and q['section_m']['D'] == 1.82 and 0 < q['crack_width_mm'] < .2, q.get('failed_checks')); q = await r.ok('psc_design_check', span=35, girder_shape='mct'); t('check of the girder of the file', q['passed'] and q['section_m']['D'] == 2.15 and 0 < q['crack_width_mm'] < .2, q.get('failed_checks'))
        e, s = await r.call('psc_make_mct', span=35, inputs={'Vb': 47}); t('wind is part of the reference', s['state'] == 'failed' and 'part of the reference layout' in s['message'], s)
        s = await r.ok('psc_make_mct', span=28, inputs={'zone': 5}, depth=1.8); x = text(s['path']); t('zone V', 'IRC6-ZONE-V,' in x and 'IRC6-ZONE-IV' not in x and not C.check(x)[0] and '1.80 m deep' in s['report'])
        print('psc reference: %d passed, %d failed' % (r.good, len(r.bad)), r.bad, flush=True)
    return len(r.bad)
if __name__ == '__main__': os._exit(bool(asyncio.run(main())))
