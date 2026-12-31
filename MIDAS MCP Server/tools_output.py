"""Pictures of the model and of results, one-file reports, quantities with rates."""
import math
import numpy as np
import checks, report
from core import *
from tools_checks import numlist, table_file

def shot(f, extra, w=1600, h=900):
    """One picture. The file must really be there afterwards."""
    midas.call('POST', '/view/CAPTURE', {'Argument': dict({'EXPORT_PATH': f, 'WIDTH': w, 'HEIGHT': h}, **extra)}, 180)
    for _ in range(20):
        if os.path.isfile(f) and os.path.getsize(f): return f
        time.sleep(.25)
    raise MidasError('MIDAS gave no error, but made no picture: '+f)
VIEW = {'iso': (30, 15), 'front': (0, 0), 'side': (90, 0), 'top': (0, 90)}
class Part(Strict):
    group: Annotated[Optional[str], Field(description='Structure group')] = None; elements: Annotated[Optional[str], Field(description='"1to20"')] = None
def active(q):
    """Only a part of the model in the picture"""
    if not q or not (q.group or q.elements): return {}
    if q.group:
        if q.group not in {r.get('NAME') for r in midas.table('GRUP').values()}: raise MidasError('No structure group named '+q.group)
        return {'ACTIVE': {'ACTIVE_MODE': 'Identity', 'IDENTITY_TYPE': 'Group', 'IDENTITY_LIST': [q.group]}}
    E = midas.table('ELEM'); n = numlist(q.elements); miss = [i for i in n if str(i) not in E]
    if miss: raise MidasError('Element %s is not in the model.' % miss[:5])
    return {'ACTIVE': {'ACTIVE_MODE': 'Active', 'N_LIST': sorted({x for i in n for x in E[str(i)]['NODE'] if x}), 'E_LIST': n}}
def angle(view, a): h, v = a or VIEW[view]; return {'ANGLE': {'HORIZONTAL': h, 'VERTICAL': v}}
View = Literal['iso', 'front', 'side', 'top']; Angle = Annotated[Optional[tuple[float, float]], Field(description='[horizontal, vertical] in degrees, instead of view')]
def pictures(L, show):
    r = [out({'pictures': L[0], 'not_made': L[1], 'note': 'Look at every picture before it goes into a report.'})]
    return r+[Image(path=x['file']) for x in L[0][:3]] if show else r

@tool('midas_view_capture', RO)
def midas_view_capture(view: View = 'iso', view_angle: Angle = None, part: Optional[Part] = None, stage: Annotated[Optional[str], Field(description='Construction stage')] = None, node_numbers: bool = False, element_numbers: bool = False, hidden: Annotated[bool, Field(description='Solid look')] = True, zoom: Annotated[float, Field(ge=25, lt=200)] = 100, folder: Folder = None, show: Annotated[bool, Field(description='Also returns the picture itself')] = True) -> list:
    """Picture (PNG) of the open model: view or own angle, only one group or some elements, one construction stage, numbers. The model is not changed; the part shown in the window may change."""
    f = place(folder); os.makedirs(f, exist_ok=True); p = os.path.join(f, 'view_%s.png' % stamp()); d = {'NODE': {'NODE': node_numbers, 'NODE_NUMBER': node_numbers}, 'ELEMENT': {'ELEM_NUMBER': element_numbers}}
    if stage and stage not in {r.get('NAME') for r in midas.table('STAG').values()}: raise MidasError('No construction stage '+stage)
    shot(p, dict({'SET_MODE': 'post' if stage else 'pre', 'SET_HIDDEN': hidden, 'ZOOM_LEVEL': zoom, 'DISPLAY': d}, **angle(view, view_angle), **active(part), **({'STAGE_NAME': stage} if stage else {}))); return pictures(([{'file': p}], []), show)

KIND = {'displacement': (('Displacement Contour', 'DisplacementContour'), ('DX', 'DY', 'DZ', 'DXY', 'DXYZ', 'RX', 'RY', 'RZ')), 'beam_force': (('Beam Forces/Moments', 'BeamForces/Moments'), ('Fx', 'Fy', 'Fz', 'Mx', 'My', 'Mz')), 'beam_diagram': (('Beam Diagrams', 'BeamDiagrams'), ('Fx', 'Fy', 'Fz', 'Mx', 'My', 'Mz')),
        'beam_stress': (('Beam Stresses', 'BeamStresses'), ('Sax', 'Ssy', 'Ssz', 'Sby', 'Sbz', 'Combined')), 'plate_force': (('Plate Forces/Moments', 'PlateForces/Moments'), ('Fxx', 'Fyy', 'Fxy', 'Fmax', 'Fmin', 'FMax', 'Mxx', 'Myy', 'Mxy', 'Mmax', 'Mmin', 'MMax', 'Vxx', 'Vyy', 'VMax')), 'plate_stress': (('Plane-Stress/Plate Stresses', 'Plane-Stress/PlateStresses'), ('Sig-xx', 'Sig-yy', 'Sig-xy', 'Sig-max', 'Sig-min', 'Sig-eff', 'Max-Shear')),
        'truss_force': (('Truss Forces', 'TrussForces'), ('All', 'Tens.', 'Comp.')), 'reaction': (('Reaction Forces/Moments', 'ReactionForces/Moments'), ('FX', 'FY', 'FZ', 'MX', 'MY', 'MZ')), 'vibration': (('Vibration Mode Shapes', 'VibrationModeShapes'), ('Md-X', 'Md-Y', 'Md-Z', 'Md-XYZ')), 'buckling': (('Buckling Mode Shapes', 'BucklingModeShapes'), ('Md-X', 'Md-Y', 'Md-Z', 'Md-XYZ'))}
def contour(kind, comp, case, values, axes):
    on = {'OPT_CHECK': True}; T = {'CONTOUR': on, 'LEGEND': on, 'VALUES': {'OPT_CHECK': values}, 'UNDEFORMED': on}
    if kind in ('vibration', 'buckling'): return {'LOAD_CASE_COMB': {'NAME': case}, 'COMPONENTS': {'COMP': comp}, 'TYPE_OF_DISPLAY': dict(T, MODE_SHAPE=on)}
    c = report.split_case(case)
    if not c: raise MidasError('Load case "%s" needs its type, such as "Self Weight(ST)" or "ULS-ENV(CB:max)".' % case)
    o = {'LOAD_CASE_COMB': {'TYPE': c[1], 'MINMAX': c[2], 'NAME': c[0], 'STEP_INDEX': 1}, 'COMPONENTS': {'COMP': comp}, 'TYPE_OF_DISPLAY': dict(T, DEFORM=on) if kind == 'displacement' else T}
    if kind.startswith('beam'): o['COMPONENTS']['PART'] = 'Total'
    if kind == 'beam_stress': o['COMPONENTS']['COMP_SUB'] = 'Maximum'
    if kind == 'beam_diagram': o['DISPLAY_OPTIONS'] = {'FIDELITY': 'Exact', 'FILL': 'Solid', 'SCALE': 1.0}
    if kind in ('beam_force', 'beam_diagram', 'beam_stress'): o['OUTPUT_SECT_LOCATION'] = {'OPT_I': True, 'OPT_CENTER_MID': True, 'OPT_J': True} if kind != 'beam_stress' else {'OPT_MAX_MIN_MAX_ALL': 'Max'}
    if kind.startswith('plate'): o['OPTIONS'] = dict({'LOCAL_UCS': {'TYPE': 'Local' if axes == 'local' else 'UCS'}, 'AVERAGE_NODAL': {'TYPE': 'Element'}}, **({'SURFACE': 'Top'} if kind == 'plate_stress' else {}))
    return o
class Picture(Strict):
    kind: Literal['displacement', 'beam_force', 'beam_diagram', 'beam_stress', 'plate_force', 'plate_stress', 'truss_force', 'reaction', 'vibration', 'buckling']; component: Annotated[str, Field(description='Such as DZ, My, Mxx, Sig-eff, FZ, Md-XYZ')]; case: Annotated[str, Field(description='With type: "Self Weight(ST)", "ULS-ENV(CB:max)"; for vibration and buckling "Mode 1"')]
class Cutting(Strict):
    kind: Literal['line', 'plane']; names: Annotated[list[str], Field(min_length=1, max_length=50, description='Made with midas_cutting_line')]; scale: Annotated[float, Field(gt=0, le=1000)] = 1; normal: Annotated[bool, Field(description='Draw it out of the plates')] = True; reverse: bool = False; numbers: bool = True; only_largest: Annotated[bool, Field(description='Numbers only at the largest and smallest value')] = True
def cut(q):
    H = {r.get('NAME') for r in midas.table('CUTL' if q.kind == 'line' else 'CLWP').values()}; bad = [n for n in q.names if n not in H]
    if bad: raise MidasError('No cutting %s "%s" in the model. There are: %s. Make it with midas_cutting_line.' % (q.kind, bad[0], ', '.join(map(str, sorted(H))) or 'none'))
    return {'OPT_CHECK': True, 'CUTTING_MODE': q.kind, 'CUTTING_NAME': q.names, 'NORMAL_TO_PLANE': q.normal, 'SCALE_FACTOR': q.scale, 'REVERSE': q.reverse, 'VALUE_OUTPUT': q.numbers, 'MINMAX_ONLY': q.only_largest}
@tool('midas_result_contours', RO)
def midas_result_contours(pictures_wanted: Annotated[list[Picture], Field(min_length=1, max_length=30)], view: View = 'iso', view_angle: Angle = None, part: Optional[Part] = None, values: Annotated[bool, Field(description='Write the numbers in the picture')] = False, plate_axes: Literal['local', 'ucs'] = 'local', cutting: Annotated[Optional[Cutting], Field(description='Plate forces and stresses only: diagram along cutting lines or planes')] = None, folder: Folder = None, show: bool = True) -> list:
    """Coloured pictures of results (PNG): displacements, beam forces, diagrams and stresses, plate forces and stresses, truss forces, reactions, vibration and buckling shapes, and diagrams along cutting lines of plates. Needs analysis results. Plate signs depend on the element axes: check them with midas_mesh_quality."""
    f = place(folder); os.makedirs(f, exist_ok=True)
    for q in pictures_wanted:
        if q.component not in KIND[q.kind][1]: raise MidasError('%s has the components %s' % (q.kind, ', '.join(KIND[q.kind][1])))
    more = dict(angle(view, view_angle), **active(part)); B = [(q, contour(q.kind, q.component, q.case, values, plate_axes)) for q in pictures_wanted]; good, bad = [], []
    if cutting:
        if any(not q.kind.startswith('plate') for q in pictures_wanted): raise MidasError('Cutting lines go with plate_force and plate_stress only.')
        c = cut(cutting); [o['TYPE_OF_DISPLAY'].update(CUTTING_DIAGRAM=c) for _, o in B]
    for i, (q, o) in enumerate(B, 1):
        p = os.path.join(f, 'result_%s_%02d_%s_%s.png' % (stamp(), i, q.kind, re.sub(r'\W+', '', q.component))); err = ''
        for w in KIND[q.kind][0]:                                              # the manual writes the mode with spaces, its samples without
            try: shot(p, dict({'SET_MODE': 'post', 'SET_HIDDEN': True, 'RESULT_GRAPHIC': dict({'CURRENT_MODE': w}, **o)}, **more)); good.append({'file': p, 'kind': q.kind, 'component': q.component, 'case': q.case}); break
            except MidasUnknownState: raise
            except MidasError as e: err = str(e)
        else: bad.append({'kind': q.kind, 'component': q.component, 'case': q.case, 'why': err})
    if not good: raise MidasError('No picture was made: %s' % bad[0]['why'])
    return pictures((good, bad), show)

Topic = Annotated[Literal['full', 'reactions', 'girder_forces', 'deflection', 'stresses', 'tendons', 'quantities', 'vibration', 'combinations'], Field(description='full = model and results')]
def single(title, topic, cases, pictures_, folder, form):
    f = place(folder); return busy('report', 'report is being made', lambda: report.run(midas, f, title, ['reactions', 'displacements', 'beam_forces'] if topic == 'full' else [], cases, None, pictures_, None if topic == 'full' else topic, formats=(form,)), 25)
@tool('midas_excel_report', RO)
def midas_excel_report(title: Annotated[str, Field(min_length=3, max_length=120)], topic: Topic = 'full', load_cases: Cases = None, folder: Folder = None) -> str:
    """Only the Excel file of a report: summary sheet and one sheet per result table with filter. midas_report makes Excel and PDF together."""
    return single(title, topic, load_cases, False, folder, 'xlsx')
@tool('midas_pdf_report', RO)
def midas_pdf_report(title: Annotated[str, Field(min_length=3, max_length=120)], topic: Topic = 'full', load_cases: Cases = None, pictures: bool = True, folder: Folder = None) -> str:
    """Only the PDF of a report, with pictures of the named load cases. midas_report makes Excel and PDF together."""
    return single(title, topic, load_cases, pictures, folder, 'pdf')

# ------------------------------------------------------------------ quantities
def quantities(M):
    """[[what, material, item, count, length m, area m2, volume m3, weight kN]] and what could not be counted"""
    u = next(iter(M['UNIT'].values()), {})
    if (str(u.get('FORCE')).upper(), str(u.get('DIST')).upper()) != ('KN', 'M'): raise MidasError('Quantities need a model in kN and m.')
    V = {i: v for i, v, _ in checks.volumes(M)}; den = {k: next((float(p['DEN']) for p in r.get('PARAM') or [] if p.get('P_TYPE') == 2 and p.get('DEN') is not None), None) for k, r in M['MATL'].items()}; R = {}; left = {}
    for i, e in M.good().items():
        m = str(e.get('MATL')); line = e.get('TYPE') in checks.LINE; t = M['SECT' if line else 'THIK'].get(str(e.get('SECT'))) or {}; P = M.points(e); mat = M['MATL'].get(m, {}).get('NAME') or 'material '+m; item = (t.get('SECT_NAME') or t.get('NAME') or 'no. %s' % e.get('SECT')) if line else 'plate %s m' % (t.get('T_IN') or '?')
        if den.get(m) == 0: left[(mat, item, 'material without weight (help elements)')] = left.get((mat, item, 'material without weight (help elements)'), 0)+1; continue
        if V.get(i) is None: left[(mat, item, 'area or thickness not known')] = left.get((mat, item, 'area or thickness not known'), 0)+1; continue
        q = R.setdefault((m, line, str(e.get('SECT'))), [{'CONC': 'concrete', 'STEEL': 'steel'}.get(M['MATL'].get(m, {}).get('TYPE'), 'other'), mat, item, 0, 0.0, 0.0, 0.0, 0.0 if den.get(m) else None]); q[3] += 1; q[6] += V[i]
        if line: q[4] += float(np.linalg.norm(P[1]-P[0]))
        else: q[5] += float(checks.area(P))
        if q[7] is not None: q[7] += V[i]*den[m]
    return list(R.values()), [{'material': a, 'item': b, 'why': c, 'elements': n} for (a, b, c), n in left.items()]
def strands(M):
    """{tendon property: [tendons, length m, mass kg]} from the profile points"""
    o = {}; pr = M['TDNT']
    for r in M['TDNA'].values():
        q = pr.get(str(r.get('TDN_PROP'))) or {}; z = [(p['PT'][0], p['PT'][1]) for p in r.get('PROFZ') or [] if p.get('PT')]; y = [(p['PT'][0], p['PT'][1]) for p in r.get('PROFY') or [] if p.get('PT')]
        if len(z) < 2 or r.get('INPUT') != '2D': o.setdefault('not counted', [0, 0, 0])[0] += 1; continue
        X = sorted({a for a, _ in z+y}); X = sorted(set(X+[X[0]+(X[-1]-X[0])*i/200 for i in range(201)])); f = lambda P: np.interp(X, *zip(*sorted(P))) if len(P) > 1 else np.zeros(len(X)); L = float(np.sqrt(np.diff(X)**2+np.diff(f(y))**2+np.diff(f(z))**2).sum())
        s = o.setdefault(q.get('NAME') or 'property %s' % r.get('TDN_PROP'), [0, 0.0, 0.0]); s[0] += 1; s[1] += L; s[2] += L*float(q.get('AREA') or 0)*7850
    return o
class Rates(Strict):
    concrete_per_m3: Annotated[dict[str, float], Field(description='Material name: rate')] = {}; steel_per_tonne: Annotated[dict[str, float], Field(description='Structural steel, material name: rate')] = {}; strand_per_tonne: Optional[float] = None; rebar_per_tonne: Optional[float] = None; rebar_kg_per_m3: Annotated[dict[str, float], Field(description='Concrete name: kg of bars per m3, given by the user')] = {}
@tool('midas_quantity_takeoff', RO)
def midas_quantity_takeoff(title: str = 'Quantities from the MIDAS model', rates: Annotated[Optional[Rates], Field(description='Rates from the user, in rupees or another currency; never guess them')] = None, folder: Folder = None) -> str:
    """Quantities of the open model by material and section: concrete m3, structural steel t, plate areas, tendon length and strand mass; reinforcement only from kg/m3 that the user gives. With rates also amounts. Excel and PDF. Only what is modelled is counted: no kerbs, barriers, joints, formwork, laps or waste."""
    def go():
        M = checks.Model(); R, left = quantities(M); T = strands(M); q = rates or Rates(); B = []; cost = []; names = {r[1] for r in R}; e = [n for n in (*q.concrete_per_m3, *q.steel_per_tonne, *q.rebar_kg_per_m3) if n not in names]
        if e: raise MidasError('Rates for materials that are not in the model: %s. Materials: %s' % (', '.join(e), ', '.join(sorted(names))))
        if not R: raise MidasError('Nothing could be counted: %s' % left[:3])
        r3 = lambda x: None if x is None else round(x, 3); B.append(('Members', '', ['Kind', 'Material', 'Section or plate', 'Elements', 'Length (m)', 'Area (m2)', 'Volume (m3)', 'Weight (kN)'], [[a, b, c, n, r3(l) or None, r3(s) or None, r3(v), r3(w)] for a, b, c, n, l, s, v, w in R], [1.2, 1.6, 3, 1, 1.2, 1.2, 1.2, 1.2]))
        S = {}
        for a, b, _, _, _, _, v, w in R: x = S.setdefault((a, b), [0, 0]); x[0] += v; x[1] = None if w is None or x[1] is None else x[1]+w
        for (a, b), (v, w) in S.items():
            if a == 'concrete':
                cost.append(['Concrete '+b, round(v, 3), 'm3', q.concrete_per_m3.get(b)])
                if b in q.rebar_kg_per_m3: cost.append(['Reinforcement in %s (%g kg/m3, given by the user)' % (b, q.rebar_kg_per_m3[b]), round(v*q.rebar_kg_per_m3[b]/1000, 3), 't', q.rebar_per_tonne])
            elif a == 'steel': cost.append(['Structural steel '+b, round(v*7.85, 3), 't', q.steel_per_tonne.get(b)])
            else: cost.append([b, round(v, 3), 'm3', q.concrete_per_m3.get(b)])
        no = T.pop('not counted', None)
        if T: B.append(('Tendons', 'Length between the anchorages of the profile. Add the length for the jack.', ['Property', 'Tendons', 'Length (m)', 'Strand mass (kg)'], [[k, n, round(l, 3), round(g, 1)] for k, (n, l, g) in T.items()], [3, 1, 1.5, 1.5])); cost.append(['Prestressing strand', round(sum(x[2] for x in T.values())/1000, 3), 't', q.strand_per_tonne])
        rows = [[n, v, un, k, round(v*k, 2) if k is not None else None] for n, v, un, k in cost]; open_ = [n for n, _, _, k in cost if k is None]; tot = round(sum(r[4] or 0 for r in rows), 2); B.insert(0, ('Summary', 'Rates as given by the user.' if rates else 'No rates were given.', ['Item', 'Quantity', 'Unit', 'Rate', 'Amount'], rows+([['Total of the items with a rate', None, None, None, tot]] if rates else []), [4.5, 1.4, .8, 1.4, 1.8]))
        if left: B.append(('Not counted', '', ['Material', 'Item', 'Elements', 'Why'], [[x['material'], x['item'], x['elements'], x['why']] for x in left], [2, 3, 1, 4]))
        f = place(folder); os.makedirs(f, exist_ok=True); b = os.path.join(f, 'Quantities_'+stamp()); D = {'title': title, 'date': time.strftime('%d-%m-%Y %H:%M'), 'tables': {}, 'notes': [], 'imgs': [], 'foot': 'Quantities of the analysis model. Overlaps at joints are counted twice, and parts that are not modelled are missing. Not a bill of quantities.'}
        return {'summary': [dict(zip(('item', 'quantity', 'unit', 'rate', 'amount'), r)) for r in rows], 'total': tot if rates and not open_ else None, 'items_without_rate': open_ if rates else None, 'not_counted': left+([{'why': 'tendon profile not readable', 'elements': no[0]}] if no else []), 'excel': report.excel(D, B, b+'.xlsx'), 'pdf': report.pdf(D, B, b+'.pdf')}
    return busy('quantities', 'quantities are being counted', go, 30)
