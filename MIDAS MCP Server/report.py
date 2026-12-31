"""Excel and PDF report of the open MIDAS model and its results. Copies MIDAS values; it makes no design checks."""
import math, os, re, time
import facts, results
from midas_client import MidasError, MidasUnknownState
RES = {'reactions': ('REACTIONG', 'Reactions'), 'displacements': ('DISPLACEMENTG', 'Displacements'), 'beam_forces': ('BEAMFORCE', 'Beam forces'), 'beam_stresses': ('BEAMSTRESS', 'Beam stresses'), 'psc_stresses': ('BEAMSTRESSPSC', 'PSC beam stresses')}
KEY = ('Index', 'Group', 'No', 'No.', 'Type', 'Name', 'Mode', 'Tendon', 'TendonName', 'Shape', 'ID', 'Node', 'Elem', 'Load', 'Part', 'Stage', 'Step', 'SectionPosition', 'SectionPart', 'Component')
def num(x):
    try: v = float(x); return v if math.isfinite(v) else None
    except (TypeError, ValueError): return None
def where(H, r): return ', '.join('%s %s' % (k, r[H.index(k)]) for k in KEY[1:] if k in H and str(r[H.index(k)]).strip())
def extremes(H, D):
    o = []
    for c, h in enumerate(H):
        v = [(num(r[c]), r) for r in D if num(r[c]) is not None] if h not in KEY else []
        if v: hi, lo = max(v, key=lambda z: z[0]), min(v, key=lambda z: z[0]); o.append([h, hi[0], where(H, hi[1]), lo[0], where(H, lo[1])])
    return o
def totals(H, D, skip=()):
    """Sum of the reactions of each load. Only for static cases and construction stages; envelopes and moving loads do not add up."""
    if not {'Load', 'FX', 'FY', 'FZ'} <= set(H): return []
    s = {}
    for r in D:
        g = lambda k: str(r[H.index(k)]) if k in H else ''
        if g('Load') in skip or re.search(r'\((MV|CB|CBC|SM|RS|TH)\b|[:(](max|min|all)', g('Load'), re.I) or re.search('max|min', g('Step')+g('Stage'), re.I): continue
        v = [num(r[H.index(k)]) for k in ('FX', 'FY', 'FZ')]
        if None in v: continue
        t = s.setdefault((g('Load'), g('Stage'), g('Step')), [0, 0, 0]); s[g('Load'), g('Stage'), g('Step')] = [a+b for a, b in zip(t, v)]
    return [list(k)+v for k, v in s.items()]

TOPICS = {      # topic: (result tables, pictures as (picture kind, component))
    'reactions': ([('REACTIONG', 'Reactions'), ('ELASTICLINK', 'Bearing links')], [('reaction', 'FZ')]),
    'girder_forces': ([('BEAMFORCE', 'Beam forces')], [('beam', 'My'), ('beam', 'Fz')]),
    'deflection': ([('DISPLACEMENTG', 'Displacements')], [('shape', 'DZ')]),
    'stresses': ([('BEAMSTRESSPSC', 'PSC beam stresses'), ('BEAMSTRESS', 'Beam stresses')], []),
    'tendons': ([('TNDN_LOSS_FORCE', 'Tendon loss'), ('TNDN_ELONGATION', 'Tendon elongation'), ('TNDN_COORDINATES', 'Tendon coordinates'), ('TNDN_WEIGHT_PROFILE', 'Tendon weight')], []),
    'quantities': ([('ELEMENTWEIGHT', 'Element weight'), ('LOAD_SUMMARY_X', 'Load summary X'), ('LOAD_SUMMARY_Y', 'Load summary Y'), ('LOAD_SUMMARY_Z', 'Load summary Z'), ('SECTIONALL', 'Section properties')], []),
    'vibration': ([('EIGENVALUEMODE', 'Vibration modes')], []),
    'combinations': ([], [])}
OPTIONAL = {'ELASTICLINK', 'BEAMSTRESS', 'BEAMSTRESSPSC'}                       # models without these are normal
NOCASE = ('TNDN', 'ELEMENTWEIGHT', 'LOAD_SUMMARY', 'SECTIONALL', 'EIGEN')
def split_case(c):
    """"ULS-ENV(CB:max)" -> name, type, Max"""
    g = re.fullmatch(r'(.*)\((ST|CS|RS|TH|MV|SM|CB\w*)(?::(max|min|all))?\)', c.strip(), re.I); return (g[1], g[2].upper()[:2], (g[3] or 'max').capitalize()) if g else None
def graphic(kind, comp, case):
    n, t, x = case; o = {'LOAD_CASE_COMB': {'TYPE': t, 'MINMAX': x, 'NAME': n, 'STEP_INDEX': 1}, 'TYPE_OF_DISPLAY': {'VALUES': {'OPT_CHECK': True}, 'LEGEND': {'OPT_CHECK': True}}}
    if kind == 'beam': o.update(COMPONENTS={'PART': 'Total', 'COMP': comp}, DISPLAY_OPTIONS={'FIDELITY': 'Exact', 'FILL': 'Solid', 'SCALE': 1.0}); o['TYPE_OF_DISPLAY']['CONTOUR'] = {'OPT_CHECK': True}
    else: o['COMPONENTS'] = {'COMP': comp, 'OPT_LOCAL_CHECK': False}
    if kind == 'shape': o['TYPE_OF_DISPLAY'].update(DEFORM={'OPT_CHECK': True}, UNDEFORMED={'OPT_CHECK': True})
    return {'beam': ('Beam Diagrams', 'BeamDiagrams'), 'reaction': ('Reaction Forces/Moments', 'ReactionForces/Moments'), 'shape': ('Deformed Shape', 'DeformedShape')}[kind], o

def run(m, folder, title, parts, cases, girders, picture, topic=None, stages=False, limits=None, formats=('xlsx', 'pdf')):
    """parts: result kinds of the full report; topic: one of TOPICS for a report about one thing"""
    os.makedirs(folder, exist_ok=True); base = os.path.join(folder, 'MIDAS_%s_%s' % (topic or 'Report', time.strftime('%Y%m%d-%H%M%S'))); n = 1
    while any(os.path.exists(base+x) for x in ('.xlsx', '.pdf')): n += 1; base = re.sub(r'(_\d+-\d+)(_\d+)?$', r'\1_%d' % n, base)
    st = m.status(); notes, T, imgs, SUB = [], {}, [], []; want, pics = TOPICS[topic] if topic else ([RES[p] for p in parts], [])
    def table(n):
        try: return m.table(n)
        except MidasError as e: notes.append('%s could not be read: %s' % (n, e)); return {}
    know = results.Cases(m); asked = cases; full = not topic; unit = table('UNIT').get('1', {}); model = {n: table(n) if full or n in {'combinations': ('STLD',), 'tendons': ('STAG',)}.get(topic, ()) else {} for n in ('MATL', 'SECT', 'STLD', 'STAG')}
    combos = [(n, r) for n in ('LCOM-GEN', 'LCOM-CONC', 'LCOM-STEEL') for r in table(n).values()]
    if topic == 'combinations' and not combos: raise MidasError('The open model has no load combinations.')
    def get(kind, name, extra=None, quiet=False):
        a = {'TABLE_NAME': 'SS_Table', 'TABLE_TYPE': kind, 'UNIT': {'FORCE': 'N', 'DIST': 'mm'} if limits else {'FORCE': 'kN', 'DIST': 'm'}, 'STYLES': {'FORMAT': 'Fixed', 'PLACE': 6}}; a.update(extra or {})
        free = kind.startswith(NOCASE); said = []; t, _ = results.ask(m, a, None if free else cases, said, know, stages=stages and not free)
        notes.extend(x for x in said if x not in notes)
        if t is None:
            if not quiet: notes.append(name+': MIDAS returned no rows. Has the analysis been run, and are the load case names exact?')
            return
        H, D = t['HEAD'], t['DATA']; q = results.norows(m, H, D, know) if not free and not cases and not stages else []
        if q: notes.append('%s: no rows for these cases of the model: %s%s.' % (name, ', '.join(q[:12]), ' and %d more' % (len(q)-12) if len(q) > 12 else ''))
        for d in t.get('SUB_TABLES') or []:
            for k, v in d.items() if isinstance(d, dict) else []:
                if isinstance(v, dict) and v.get('HEAD') and v.get('DATA'): SUB.append((name+': '+str(k).lower(), [str(h) for h in v['HEAD']], [[r[i] if i < len(r) else '' for i in range(len(v['HEAD']))] for r in v['DATA']]))
        u = (t.get('FORCE', '?'), t.get('DIST', '?')); ask = tuple(a['UNIT'].values())
        if (u[0].upper(), u[1].upper()) != (ask[0].upper(), ask[1].upper()): notes.append('%s: MIDAS answered in %s, %s and not in %s, %s.' % ((name,)+u+ask))
        return H, D, '%s, %s' % u
    if asked: cases = know.correct(asked, notes)
    if stages and cases and not any(results.split(c)[1] == 'CS' for c in cases): notes.append('Construction stages were asked for, but no stage case such as "Summation(CS)" is among the named cases.')
    if not cases and not stages and want and any(not k.startswith(NOCASE) for k, _ in want) and know.staged(): notes.append('The model has construction stages: these are the results after construction. Results of the stages come with construction_stages or with cases such as "Summation(CS)".')
    for kind, name in want:
        try:
            if kind == 'TNDN_LOSS_FORCE':
                g = [r.get('NAME') for r in table('TDGR').values()]; last = [r.get('NAME') for r in model['STAG'].values()][-1:]
                if not g or not last: notes.append('Tendon loss: the model has no tendon group or no construction stage.'); continue
                for x in g:
                    v = get(kind, '%s of group %s' % (name, x), {'ADDITIONAL': {'SET_TENDON_PARAMS': {'TENDON_GROUP': x, 'STAGE': last[0]}}})
                    if v and (name not in T or T[name][0][1:] == v[0]): T[name] = (['Group']+v[0], (T[name][1] if name in T else [])+[[x]+r for r in v[1]], '%s; stage %s' % (v[2], last[0]))
                continue
            v = get(kind, name, quiet=bool(topic) and kind in OPTIONAL)
            if v: T[name] = v
        except (results.MissingCase, MidasUnknownState): raise                 # a report without an asked case would look complete
        except MidasError as e: notes.append('%s: %s' % (name, e))
    main = [n for k, n in want if not k.startswith(NOCASE) and not (topic and k in OPTIONAL)]
    if cases and main and not any(n in T for n in main): raise results.MissingCase('No report was made: MIDAS has no rows in %s for %s. Has the analysis been run?' % (', '.join(main), '; '.join('%s (%s)' % (c, know.why(c)) for c in cases[:6])))
    if topic == 'stresses' and not T: notes.append('No stresses came back. Has the analysis been run, and are the load case names exact?')
    def shot(f, extra):
        m.call('POST', '/view/CAPTURE', {'Argument': dict({'EXPORT_PATH': f, 'SET_HIDDEN': True, 'WIDTH': 1600, 'HEIGHT': 900}, **extra)}, 120)
        for _ in range(20):
            if os.path.isfile(f) and os.path.getsize(f): return True
            time.sleep(.25)
        return False
    if picture and (full or topic == 'quantities'):
        try: (imgs.append(('Model', base+'_model.png')) if shot(base+'_model.png', {'SET_MODE': 'pre'}) else notes.append('MIDAS made no picture of the model.'))
        except MidasError as e: notes.append('Picture of the model: %s' % e)
    if picture and pics and T:
        ok = [c for c in map(split_case, cases or []) if c]
        if not ok: notes.append('No diagrams, because no load case was named.')
        if len(ok)*len(pics) > 12: notes.append('Diagrams were made for the first %d load cases only.' % (12//len(pics)))
        for i, (c, (kind, comp)) in enumerate([(c, p) for c in ok[:12//len(pics)] for p in pics], 1):
            f = '%s_%d_%s.png' % (base, i, comp); modes, o = graphic(kind, comp, c); err = 'no picture came'
            for w in modes:                                                    # the manual writes the mode with spaces, its samples without
                try:
                    if shot(f, {'SET_MODE': 'post', 'RESULT_GRAPHIC': dict({'CURRENT_MODE': w}, **o)}): imgs.append(('%s %s, %s(%s) %s' % (modes[0], comp, c[0], c[1], c[2]), f)); err = None; break
                except MidasError as e: err = str(e)
            if err: notes.append('Diagram %s of %s: %s' % (comp, c[0], err))
    if want and not T: raise MidasError('No report was made, because MIDAS gave no results. '+' | '.join(notes))
    S = {'title': title, 'date': time.strftime('%d-%m-%Y %H:%M'), 'unit': unit, 'counts': st, 'model': model, 'combos': combos if full or topic in ('combinations', 'reactions') else [], 'tables': T, 'notes': notes, 'imgs': imgs, 'girders': girders, 'cases': cases, 'topic': topic, 'sub': SUB, 'limits': limits, 'foot': FOOT}
    blocks = summary(S); x = excel(S, blocks, base+'.xlsx') if 'xlsx' in formats else None; p = pdf(S, blocks, base+'.pdf') if 'pdf' in formats else None
    return {'excel': x, 'pdf': p, 'picture': imgs[0][1] if imgs else None, 'pictures': [f for _, f in imgs], 'rows': {k: len(v[1]) for k, v in T.items()}, 'notes': notes, 'complete': not notes}

def design(folder, title, q):
    """Report of the preliminary PSC girder check. q = answer of psc_check.py"""
    os.makedirs(folder, exist_ok=True); base = os.path.join(folder, 'PSC_design_check_'+time.strftime('%Y%m%d-%H%M%S')); flat = lambda v: ', '.join('%s %s' % (k, flat(x)) for k, x in v.items()) if isinstance(v, dict) else ', '.join(map(flat, v)) if isinstance(v, (list, tuple)) else '%g' % round(v, 4) if isinstance(v, float) else '' if v is None else str(v)
    B = [('Result', '', ['Item', 'Value'], [['Preliminary check', 'ALL CHECKS PASS' if q['passed'] else 'NOT PASSED: '+flat(q['failed_checks'])], ['Span, joint to joint (m)', flat(q['span_m'])], ['Deck width (m)', flat(q['deck_width_m'])], ['Number of girders', q['girders']], ['Special vehicle', 'yes' if q['special_vehicle'] else 'no'], ['Section (m)', flat(q['section_m'])], ['Cables', flat(q['cables'])], ['Span / depth', flat(q['span_depth'])]], [3, 7]),
         ('Checks', 'Units as named in each check.', ['Check', 'Value', 'Limit', 'Result', 'Ratio (up to 1 is OK)'], [[c['check'], flat(c['value']), flat(c['limit']), 'OK' if c['ok'] else 'NOT OK', flat([x for x in c['more'] if x is not None])] for c in q['checks']], [4.6, 1.4, 1.4, 1, 1.6])]
    if q['inputs_still_assumed']: B.append(('Inputs that are still assumed', 'Confirm these with site data before the design is used.', ['Input', 'Value', 'Unit', 'Meaning'], [[c['input'], flat(c['value']), c['unit'], c['meaning']] for c in q['inputs_still_assumed']], [1.4, 1.4, 1.2, 6]))
    S = {'title': title, 'date': time.strftime('%d-%m-%Y %H:%M'), 'tables': {}, 'notes': [], 'imgs': [], 'foot': 'Preliminary check to IRC:6-2017 and IRC:112-2020 by the PSC Section Optimizer. It is not the MIDAS PSC design report. A responsible engineer must check it.'}
    return {'excel': excel(S, B, base+'.xlsx'), 'pdf': pdf(S, B, base+'.pdf'), 'passed': q['passed'], 'failed_checks': q['failed_checks'], 'inputs_still_assumed': len(q['inputs_still_assumed'])}

def against(H, D, lim):
    """Rows of a stress table beyond the limits the user gave (MPa, tension +)"""
    o = []
    for c, h in enumerate(H):
        if not re.search(r'summation|^Cb|combined', h, re.I): continue
        v = [(num(r[c]), r) for r in D if num(r[c]) is not None]
        for name, bad, pick in (('compression', lambda x: lim.get('compression') is not None and x < -abs(lim['compression']), min), ('tension', lambda x: lim.get('tension') is not None and x > abs(lim['tension']), max)):
            if lim.get(name) is None or not v: continue
            w = pick(v, key=lambda z: z[0]); n = sum(bad(x) for x, _ in v); o.append([h, name, (-1 if name == 'compression' else 1)*abs(float(lim[name])), w[0], where(H, w[1]), 'OK' if not n else 'NOT OK in %d rows' % n])
    return o

def summary(S):
    """[(heading, note, column names, rows, column widths)] used in both files"""
    M = S['model']; B = [('Model', '', ['Item', 'Value'], [['Nodes', S['counts'].get('Node')], ['Elements', S['counts'].get('Element')], ['Unit system of the model', ', '.join('%s' % S['unit'].get(k) for k in ('FORCE', 'DIST') if S['unit'].get(k)) or 'not read'], ['Results in this report', 'N, mm (stress in MPa)' if S['limits'] else 'kN, m'], ['Load cases asked for', ', '.join(S['cases']) if S['cases'] else 'all']], [3, 7])]
    if M['MATL']: B.append(('Materials', '', ['No.', 'Name', 'Type'], [[k, r.get('NAME'), r.get('TYPE')] for k, r in M['MATL'].items()], [1, 5, 4]))
    if M['SECT']: B.append(('Sections', '', ['No.', 'Name', 'Type'], [[k, r.get('SECT_NAME'), r.get('SECTTYPE')] for k, r in M['SECT'].items()], [1, 5, 4]))
    if M['STLD']: B.append(('Static load cases', '', ['No.', 'Name', 'Type', 'Description'], [[k, r.get('NAME'), r.get('TYPE'), r.get('DESC')] for k, r in M['STLD'].items()], [1, 3, 2, 4]))
    if M['STAG']: B.append(('Construction stages', '', ['No.', 'Name', 'Duration (days)'], [[k, r.get('NAME'), r.get('DURATION')] for k, r in M['STAG'].items()], [1, 6, 3]))
    if S['combos']: B.append(('Load combinations', '', ['Table', 'Name', 'Terms'], [[n, r.get('NAME'), ' + '.join('%s x %s(%s)' % (c.get('FACTOR'), c.get('LCNAME'), c.get('ANAL')) for c in r.get('vCOMB') or [])] for n, r in S['combos']], [1.6, 2.4, 6]))
    if 'Reactions' in S['tables']:
        H, D, u = S['tables']['Reactions']; t = totals(H, D, {r.get('NAME') for _, r in S['combos']})
        if t: B.append(('Sum of reactions', 'kN. Compare with the applied loads. Moving loads, envelopes and combinations are left out, because their values do not act together.', ['Load', 'Stage', 'Step', 'FX', 'FY', 'FZ'], t, [3, 2, 2, 1.3, 1.3, 1.3]))
    for n, h, d in S['sub']: B.append((n, '', h, [[num(v) if num(v) is not None else v for v in r] for r in d], [1]*len(h)))
    for n, (H, D, u) in S['tables'].items():
        if S['limits'] and 'stress' in n:
            r = against(H, D, S['limits'])
            if r: B.append((n+': against the limits given by the user', 'MPa, tension +. The limits were typed in by the user; this tool did not take them from a code.', ['Component', 'Limit for', 'Limit', 'Worst value', 'at', 'Result'], r, [1.8, 1.4, 1, 1.2, 3.4, 1.6]))
        c = ['Component', 'Highest', 'at', 'Lowest', 'at']; w = [1.6, 1.4, 3, 1.4, 3]; note = u+'. The values of different rows do not act together.'
        B.append((n+': highest and lowest values', note, c, extremes(H, D), w))
        if S['girders'] and n.startswith(('Beam', 'PSC')) and 'Elem' in H:
            e = H.index('Elem'); rows = [['G%d' % g]+x for g, s in enumerate(S['girders'], 1) for x in extremes(H, [r for r in D if num(r[e]) in s])]; B.append((n+' of each girder', note, ['Girder']+c, rows, [1]+w))
    if S['notes']: B.append(('Not in this report', 'These parts are missing or need attention.', ['Note'], [[n] for n in S['notes']], [10]))
    return B
FOOT = 'Values copied from MIDAS Civil NX. This report contains no design check to IRC. A responsible engineer must check the model and the results.'

def excel(S, B, f):
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter
    W = Workbook(); w = W.active; w.title = 'Summary'; bold = Font(name='Arial', size=10, bold=True); norm = Font(name='Arial', size=10); fill = PatternFill('solid', fgColor='D9E2EC')
    def cell(w, r, c, v, font=norm, bg=None):
        x = w.cell(r, c); x.value = v; x.font = font
        if isinstance(v, str): x.data_type = 's'                   # a load case named "=..." or "+ve" stays text
        if isinstance(v, float): x.number_format = '0.000000' if 0 < abs(v) < 1 else '#,##0.000'
        if bg: x.fill = bg
        x.alignment = Alignment(vertical='top', wrap_text=isinstance(v, str) and len(v) > 22)
    cell(w, 1, 1, S['title'], Font(name='Arial', size=14, bold=True)); w['A1'].alignment = Alignment(wrap_text=False); w['A2'] = 'Made on '+S['date']; w['A3'] = S['foot']; r = 5
    for a in ('A2', 'A3'): w[a].font = norm
    for h, note, C, R, _ in B:
        cell(w, r, 1, h, Font(name='Arial', size=12, bold=True)); w.cell(r, 1).alignment = Alignment(wrap_text=False); r += 1
        if note: w.cell(r, 1, note).font = norm; r += 1
        for c, v in enumerate(C, 1): cell(w, r, c, v, bold, fill)
        for row in R:
            r += 1
            for c, v in enumerate(row, 1): cell(w, r, c, v if isinstance(v, (int, float, str)) or v is None else str(v))
        r += 2
    for c, k in enumerate((26, 24, 34, 24, 34, 34), 1): w.column_dimensions[get_column_letter(c)].width = k
    w.page_setup.orientation = 'landscape'; w.page_setup.paperSize = 9; w.page_setup.fitToHeight = 0; w.sheet_properties.pageSetUpPr.fitToPage = True
    for n, (H, D, u) in S['tables'].items():
        s = W.create_sheet(n[:31]); s.freeze_panes = 'A3'; s['A1'] = n+' ('+u+')'; s['A1'].font = bold
        for c, h in enumerate(H, 1): cell(s, 2, c, h, bold, fill); s.column_dimensions[get_column_letter(c)].width = 22 if h in ('Load', 'Stage', 'Step') else 13
        if len(D) > 1048000: S['notes'].append(n+': more rows than an Excel sheet can hold; the last rows are missing in the sheet.')
        for i, row in enumerate(D[:1048000], 3):
            for c, v in enumerate(row, 1):
                k = num(v); x = s.cell(i, c); x.value = v if k is None else int(k) if H[c-1] in ('Index', 'Node', 'Elem') and k == int(k) else k
                if k is None and isinstance(v, str): x.data_type = 's'
        s.auto_filter.ref = 'A2:%s%d' % (get_column_letter(len(H)), min(len(D), 1048000)+2); s.page_setup.orientation = 'landscape'; s.page_setup.paperSize = 9; s.page_setup.fitToHeight = 0; s.sheet_properties.pageSetUpPr.fitToPage = True; s.print_title_rows = '2:2'
    W.save(f); return f

def pdf(S, B, f):
    from html import escape
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.platypus import Image, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
    F, Fb = 'Helvetica', 'Helvetica-Bold'; d = os.path.join(os.environ.get('WINDIR', 'C:\\Windows'), 'Fonts')
    if all(os.path.isfile(os.path.join(d, x)) for x in ('arial.ttf', 'arialbd.ttf')): F, Fb = 'Arial', 'Arial-Bold'; pdfmetrics.registerFont(TTFont(F, os.path.join(d, 'arial.ttf'))); pdfmetrics.registerFont(TTFont(Fb, os.path.join(d, 'arialbd.ttf')))
    P = lambda s, n, b=False, **k: ParagraphStyle('x', fontName=Fb if b else F, fontSize=s, leading=s*1.25, **k); small, head, right = P(8, 0), P(8, 0, True), P(8, 0, alignment=2); wide = A4[0]-30*mm
    show = lambda v: '' if v is None else ('{:,.6f}' if 0 < abs(v) < 1 else '{:,.3f}').format(v) if isinstance(v, float) else str(v)
    E = [Paragraph(escape(S['title']), P(16, 0, True)), Spacer(1, 2*mm), Paragraph('Made on '+S['date'], P(9, 0)), Paragraph(S['foot'], P(9, 0)), Spacer(1, 3*mm)]
    for h, g in S['imgs']:
        try: i = Image(g); k = min(wide/i.imageWidth, 95*mm/i.imageHeight); i.drawWidth, i.drawHeight = i.imageWidth*k, i.imageHeight*k; E += [Paragraph(escape(h), P(9, 0, True, keepWithNext=1, spaceBefore=6, spaceAfter=3)), i]
        except Exception as e: S['notes'].append('The picture could not be placed in the PDF: %s' % e)
    for h, note, C, R, W in B:
        E += [Spacer(1, 3*mm), Paragraph(escape(h), P(11, 0, True, keepWithNext=1))]+([Paragraph(escape(note), P(8, 0, keepWithNext=1))] if note else [])
        rows = R[:400]; t = Table([[Paragraph(escape(c), head) for c in C]]+[[Paragraph(escape(show(v)), right if isinstance(v, float) else small) for v in r] for r in rows], colWidths=[wide*x/sum(W) for x in W], repeatRows=1, spaceBefore=1*mm)
        t.setStyle(TableStyle([('GRID', (0, 0), (-1, -1), .4, colors.HexColor('#9AA5B1')), ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#D9E2EC')), ('VALIGN', (0, 0), (-1, -1), 'TOP'), ('TOPPADDING', (0, 0), (-1, -1), 2), ('BOTTOMPADDING', (0, 0), (-1, -1), 2)])); E.append(t)
        if len(R) > 400: E.append(Paragraph('First 400 of %d rows. All rows are in the Excel file.' % len(R), small))
    def foot(c, doc): c.setFont(F, 8); c.drawString(15*mm, 9*mm, S['title'][:90]); c.drawRightString(A4[0]-15*mm, 9*mm, 'Page %d' % doc.page)
    SimpleDocTemplate(f, pagesize=A4, leftMargin=15*mm, rightMargin=15*mm, topMargin=14*mm, bottomMargin=16*mm, title=S['title']).build(E, onFirstPage=foot, onLaterPages=foot); return f
