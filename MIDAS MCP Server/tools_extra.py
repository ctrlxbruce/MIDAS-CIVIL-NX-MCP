"""More tools: truss and arch bridges, heat of hydration, strength of concrete sections, finding and changing parts, 3D view, progress of the analysis.
Several ideas come from the MIT libraries midas_civil (MIDASIT) and concreteproperties (Robbie van Leeuwen); see THIRD_PARTY.md."""
import anymodel, bridge, checks, detail, fiber, hydration, safety, solidview, steel
from core import *
from tools_checks import numlist
from tools_model import plan
Union_ = int | str
Numbers = Annotated[str, Field(description='Element numbers like "1to20 35 40to50by2", or the name of a structure group')]

@tool('midas_truss_generator', ADD)
def midas_truss_generator(truss: steel.Truss) -> str:
    """Steel truss bridge from one input: Pratt, Howe or Warren trusses, end posts, cross beams, stringers, top struts, X bracing, bearings and self weight. All sizes must come from the user. Returns a preview with a plan number."""
    return plan('Truss '+truss.name, lambda p: steel.steel(p, truss))

@tool('midas_arch_generator', ADD)
def midas_arch_generator(arch: steel.Arch) -> str:
    """Arch bridge from one input: bowstring (tied arch with hangers) or deck arch (columns on the ribs), parabola or circle, with ribs, main girders, cross beams, stringers, struts, X bracing, supports and self weight. Returns a preview with a plan number."""
    return plan('Arch '+arch.name, lambda p: steel.steel(p, arch))

@tool('midas_hydration_heat', ADD)
def midas_hydration_heat(mass: hydration.Mass) -> str:
    """Heat of hydration of a pile cap, raft or thick block poured in lifts: solid elements, heat source, convection faces, ground, stages and analysis control for MIDAS, together with an own calculation of the highest temperature and the difference core to surface. Needs a new model. Returns a preview with a plan number."""
    return plan('Heat of hydration '+mass.name, lambda p: hydration.make(p, mass))

@tool('irc_section_capacity', RO)
def irc_section_capacity(section: Annotated[bridge.Plain, Field(description='Concrete shape: rectangle, circle, pipe, box_girder, i_girder or polygon, in m')], fck: Annotated[float, Field(ge=15, le=60, description='MPa')], fyk: Annotated[float, Field(ge=250, le=600, description='MPa')], steel: Annotated[list[fiber.Steel], Field(min_length=1, max_length=60, description='Bars as places, rows or a ring, and tendons. y = 0 is the middle of the section, z = 0 its top, down is negative; a polygon keeps its own coordinates')],
                         loads: Annotated[list[fiber.Load], Field(min_length=1, max_length=100, description='ULS forces')], service: Annotated[list[fiber.Service], Field(max_length=50, description='SLS forces for the stress limits')] = [], creep: Annotated[Optional[float], Field(ge=0, le=5, description='For the quasi-permanent stresses')] = None, slender: Annotated[Optional[fiber.Slender], Field(description='For the slenderness limit of a column')] = None,
                         interaction_at_N: Annotated[Optional[list[float]], Field(max_length=6, description='kN; gives the curve M_y against M_z')] = None, curvature_at_N: Annotated[Optional[float], Field(description='kN; gives moment against curvature')] = None) -> str:
    """Strength of a column, pile, pier or any concrete section under axial force with bending about both axes to IRC:112-2020: use of each load, interaction curve, moment-curvature, SLS stresses, column steel and slenderness limit. Works without MIDAS. Preliminary check; second order moments are not added."""
    return out(fiber.check(section, fck, fyk, steel, loads, service, creep, slender, interaction_at_N, curvature_at_N))

@tool('midas_tapered_group', ADD)
def midas_tapered_group(name: Annotated[str, Field(min_length=1, max_length=20)], elements: Numbers, depth: Annotated[Literal['linear', 'polynomial'], Field(description='Change of the depth along the whole group')], exponent: Annotated[Optional[float], Field(gt=0, le=6, description='Polynomial: 2 for a parabola')] = None, flat_end: Annotated[Literal['i', 'j'], Field(description='End with the horizontal tangent')] = 'i', distance: Annotated[float, Field(ge=0, description='From that end to the plane of symmetry, m')] = 0) -> str:
    """Lets one tapered section run over many elements in a line, such as the haunch of a continuous girder. The elements must have the same tapered section. Returns a preview with a plan number."""
    def go(p):
        p.unit(); L = anymodel.numbers(p, elements); E = p.have('ELEM')
        s = {E[str(i)].get('SECT') for i in L}; S = p.have('SECT')
        if any(E[str(i)].get('TYPE') != 'BEAM' for i in L) or len(s) > 1 or S.get(str(next(iter(s))), {}).get('SECTTYPE') != 'TAPERED': raise MidasError('All elements must be beams with one and the same tapered section.')
        if (depth == 'polynomial') != (exponent is not None): raise MidasError('exponent is for the polynomial change, and needed there.')
        for i, r in p.have('TSGR').items():
            if r.get('NAME') == name or set(r.get('ELEMLIST') or []) & set(L): raise MidasError('Tapered group "%s" has this name or some of these elements already.' % r.get('NAME'))
        p.add('TSGR', dict({'NAME': name, 'ELEMLIST': L, 'ZVAR': 'POLY' if exponent else 'LINEAR', 'YVAR': 'LINEAR'}, **({'ZEXP': exponent, 'ZFROM': flat_end, 'ZDIST': distance} if exponent else {})))
    return plan('Tapered group '+name, go)

@tool('midas_find', ADD)
def midas_find(places: Annotated[list[detail.Place], Field(max_length=10, description='All of them must fit: box, line, plane, ball, polygon')] = [], types: Annotated[Optional[list[Literal['BEAM', 'TRUSS', 'TENSTR', 'COMPTR', 'PLATE', 'PLSTRS', 'WALL', 'SOLID']]], Field()] = None, material: Annotated[Optional[Union_], Field(description='Name or number')] = None, section: Annotated[Optional[Union_], Field(description='Name or number, for beams and trusses')] = None,
               groups: Optional[list[str]] = None, whole: Annotated[bool, Field(description='true: all nodes of an element must fit. false: one is enough')] = True, tolerance: Annotated[float, Field(gt=0, le=1, description='Length unit of the model')] = .001, save_as_group: Annotated[Optional[str], Field(max_length=30, description='New structure group for what is found')] = None) -> str:
    """Finds nodes and elements by place, type, material, section or group, for example all nodes on the line of a bearing. With save_as_group it also returns a preview with a plan number for a new group."""
    if not (places or types or material is not None or section is not None or groups): raise MidasError('Give at least one condition.')
    M = checks.Model(); N, E = detail.pick(M, places, tolerance, whole, types, material, section, groups); o = {'nodes': len(N), 'elements': len(E), 'node_numbers': safety.ranges(N)[:6000], 'element_numbers': safety.ranges(E)[:6000]}
    if len(N) <= 30: o['places'] = {n: [round(float(x), 5) for x in M.X[n]] for n in N}
    if save_as_group:
        if not N and not E: raise MidasError('Nothing was found, so there is no group to make.')
        def go(p):
            if any(r.get('NAME') == save_as_group for r in p.have('GRUP').values()): raise MidasError('Structure group "%s" is in the model already.' % save_as_group)
            p.add('GRUP', {'NAME': save_as_group, 'P_TYPE': 0, 'N_LIST': N, 'E_LIST': E})
        o['group'] = json.loads(plan('Group '+save_as_group, go))
    return out(o)

@tool('midas_change_properties', ADD)
def midas_change_properties(elements: Numbers, material: Annotated[Optional[Union_], Field(description='Name or number in the model')] = None, section: Annotated[Optional[Union_], Field(description='Name or number of a section in the model; for plates the thickness number')] = None, angle: Annotated[Optional[float], Field(ge=-360, le=360, description='Beta angle of line elements')] = None,
                            stiffness: Annotated[Optional[dict[Literal['area', 'shear_y', 'shear_z', 'torsion', 'Iyy', 'Izz', 'weight'], Annotated[float, Field(ge=0, le=100)]]], Field(description='Factors on beams, such as {"Iyy": 0.7} for a cracked section; the others stay 1')] = None, boundary_group: str = '',
                            plate_stiffness: Annotated[Optional[dict[Literal['axial_x', 'axial_y', 'shear', 'bending_x', 'bending_y', 'torsion', 'out_shear_x', 'out_shear_y'], Annotated[float, Field(gt=0, le=100)]]], Field(description='Factors on plates, such as {"bending_x": 0.25, "bending_y": 0.25} for a cracked slab; the others stay 1')] = None,
                            wall_stiffness: Annotated[Optional[dict[Literal['shear', 'bending', 'axial', 'torsion', 'out_shear', 'out_bending'], Annotated[float, Field(gt=0, le=100)]]], Field(description='Factors on WALL elements (models that came from Gen); the others stay 1')] = None,
                            local_z_towards: Annotated[Optional[list[float]], Field(min_length=3, max_length=3, description='Turns line elements so that their local z (depth) points as far as possible in this global direction')] = None) -> str:
    """Gives existing elements another material, section, beta angle, direction of the local axis or stiffness factors (beams, plates and walls). Returns a preview with a plan number."""
    def go(p):
        L = anymodel.numbers(p, elements); E = p.have('ELEM')
        if wall_stiffness:
            import more
            if plate_stiffness or stiffness: raise MidasError('Give only one kind of stiffness factors.')
            more.wall_stiffness(p, L, wall_stiffness, boundary_group)
        if material is None and section is None and angle is None and not stiffness and not plate_stiffness and not wall_stiffness and not local_z_towards: raise MidasError('Nothing to change was given.')
        line = {E[str(i)].get('TYPE') in checks.LINE for i in L}; q = {}
        if (section is not None or angle is not None or stiffness) and (len(line) > 1 or (angle is not None or stiffness) and line == {False}): raise MidasError('Section, angle and stiffness factors need line elements only; for plates only material and thickness.')
        if (local_z_towards or plate_stiffness) and (len(line) > 1 or line == {bool(plate_stiffness)}) or local_z_towards and (plate_stiffness or angle is not None): raise MidasError('local_z_towards is for line elements and goes without angle; plate_stiffness is for plates.')
        if material is not None: q['MATL'] = bridge.lookup(p, 'MATL', 'NAME', material)
        if section is not None:
            q['SECT'] = bridge.lookup(p, 'SECT', 'SECT_NAME', section) if line == {True} else section
            if line == {False} and (any(E[str(i)].get('TYPE') not in checks.PLANE for i in L) or str(section) not in p.have('THIK')): raise MidasError('For plates give the number of a thickness that is in the model.')
        if angle is not None: q['ANGLE'] = angle
        for i in L if q else []: p.change('ELEM', i, dict(E[str(i)], **q))
        if local_z_towards:
            import numpy as np
            v = np.array(local_z_towards, float); N = p.have('NODE')
            for i in L:
                a, c = [np.array([float(N[str(n)][k]) for k in 'XYZ']) for n in E[str(i)]['NODE'][:2]]; x, y, z = checks.beam_axes(a, c)
                if np.hypot(v@y, v@z) < 1e-6*max(np.linalg.norm(v), 1e-9) or not np.linalg.norm(v): raise MidasError('Element %d lies along that direction.' % i)
                p.change('ELEM', i, dict(p.now('ELEM')[str(i)], ANGLE=round(float(np.degrees(np.arctan2(-(v@y), v@z))), 6)+0.0))
        if plate_stiffness:
            if boundary_group: p.group('BNGR', boundary_group)
            v = {k: plate_stiffness.get(n, 1) for k, n in (('AXIAL_X', 'axial_x'), ('AXIAL_Y', 'axial_y'), ('SHEAR', 'shear'), ('OUT_BENDING_X', 'bending_x'), ('OUT_BENDING_Y', 'bending_y'), ('OUT_TORSION', 'torsion'), ('OUT_SHEAR_X', 'out_shear_x'), ('OUT_SHEAR_Y', 'out_shear_y'))}; old = [i for i in L if str(i) in p.have('PSSF')]
            if old: raise MidasError('Plates %s have stiffness factors already. Delete them first (table PSSF).' % checks.some(old))
            for i in L: p.item('PSSF', i, dict(v, GROUP_NAME=boundary_group))
        if stiffness:
            if boundary_group: p.group('BNGR', boundary_group)
            v = {k: stiffness.get(n, 1) for k, n in (('AREA_SF', 'area'), ('ASY_SF', 'shear_y'), ('ASZ_SF', 'shear_z'), ('IXX_SF', 'torsion'), ('IYY_SF', 'Iyy'), ('IZZ_SF', 'Izz'), ('WGT_SF', 'weight'))}; have = p.have('ESSF')
            old = [i for i in L if any((x.get('GROUP_NAME') or '') == boundary_group for x in (have.get(str(i)) or {}).get('ITEMS') or [])]
            if old: raise MidasError('Elements %s have stiffness factors in this boundary group already. Delete them first (table ESSF).' % checks.some(old))
            for i in L: p.item('ESSF', i, dict(v, GROUP_NAME=boundary_group))
            if v['IYY_SF'] < .1 or v['IZZ_SF'] < .1: p.warn.append('A stiffness factor below 0.1 can make the structure unstable.')
        p.info['elements'] = len(L); p.warn.append('Results of an earlier analysis do not belong to the changed model any more.')
    return plan('Change of properties', go)

@tool('midas_bend_to_alignment', ADD)
def midas_bend_to_alignment(alignment: bridge.Alignment, start: Annotated[list[float], Field(min_length=3, max_length=3, description='Point of the old straight axis that becomes the start of the alignment, m')], direction: Annotated[float, Field(ge=-360, le=360, description='Direction of the old straight axis, degrees from global X')] = 0) -> str:
    """Moves a whole straight model onto a curved or sloping alignment. Distances across and heights above the axis stay; upright members and bearing links are turned. Tells what must be checked by hand (skew supports, tendons, loads in global X or Y). Returns a preview with a plan number."""
    return plan('Bend to alignment', lambda p: detail.bend(p, start, direction, alignment))

@tool('midas_line_to_plate', ADD)
def midas_line_to_plate(elements: Numbers, size: Annotated[float, Field(gt=.005, le=5, description='Plate size, m')], name: Annotated[str, Field(min_length=1, max_length=12, pattern=r'^[\w -]+$', description='Starts the group names')], rigid_ends: Annotated[bool, Field(description='Rigid links at both ends to the old nodes')] = True) -> str:
    """Makes a plate model of one straight steel member (I, box or pipe with own sizes) from its beam elements, joined to the rest by rigid links, for local stresses. The old beams stay until the user deletes them. Returns a preview with a plan number."""
    return plan('Line to plate '+name, lambda p: detail.to_plates(p, numlist(elements), size, name, rigid_ends))

@tool('midas_model_viewer', RO)
def midas_model_viewer(plan_id: Annotated[Optional[str], Field(description='Shows the model as it would be after this plan, before anything is written')] = None, colour: Annotated[Literal['section', 'material', 'group', 'type'], Field()] = 'section', direction: Annotated[float, Field(ge=-360, le=360, description='View from, degrees from global X')] = -60, height: Annotated[float, Field(ge=-90, le=90, description='Degrees above the ground; 90 = plan')] = 25, solid: Annotated[Optional[bool], Field(description='true: beams with the real shape and offset of their sections; false: centre lines; empty = real shape up to 4000 elements')] = None, folder: Folder = None):
    """Draws the open model, or a plan that is not written yet, without the MIDAS window: a picture and an HTML file that can be turned, zoomed and clicked in any browser, also offline."""
    T = {}; title = 'Open model'
    if plan_id:
        p, _ = safety.load_plan(plan_id); title = 'Plan: '+p['title']; now = checks.Model()
        for s in p['steps']: T[s['table']] = dict(T.get(s['table']) or now[s['table']], **s['records'])
        for t in ('NODE', 'ELEM'): T.setdefault(t, now[t])
    M = checks.Model(T=T)
    if not M.X: raise MidasError('There are no nodes to show.')
    if len(M.E) > 60000: raise MidasError('More than 60000 elements: too many for this view.')
    d = place(folder); os.makedirs(d, exist_ok=True); f = os.path.join(d, 'model_view_'+stamp()); S = detail.scene(M, colour); body = len(M.E) <= 4000 if solid is None else solid; S = solidview.solids(M, S) if body else S; detail.page(S, title, f+'.html', len(M.E)); detail.picture(S, f+'.png', direction, height, title='%s: %d nodes, %d elements' % (title, len(M.X), len(M.E)))
    return [out({'html': f+'.html', 'picture': f+'.png', 'nodes': len(M.X), 'elements': len(M.E), 'colours': [k for k, _ in S['K']], 'note': ('Beams have the shape and offset of their sections; what is still a line has a section without known outline, or is an elastic link.' if body else 'Members are drawn as centre lines.')+' Supports are black triangles.'}), Image(path=f+'.png')]

@tool('midas_analysis_progress', RO)
def midas_analysis_progress() -> str:
    """How far a running analysis is, and the version of Civil NX. Works while another job keeps MIDAS busy. Uses two paths that are not in the official manual, so an older version may not answer."""
    o = {'job': midas.busy or 'no job of this server is running'}
    if midas.busy and midas.stage: o['stage_in_the_solver_file'] = midas.stage
    try: v = midas.peek('GET', '/config/ver'); v = v.get('VER') or {}; o['program'] = {k: v.get(k) for k in ('NAME', 'VERSION')}
    except MidasError as e: o['program'] = str(e)
    try:
        d = midas.peek('POST', '/ope/ANALSTATUS', {'Argument': {}}); s = find(d, 'ANAL_STATUS'); o['analysis'] = s if s else 'MIDAS gave no progress: %s' % str(d)[:300]
    except MidasError as e: o['analysis'] = 'No progress from MIDAS: %s' % e
    return out(o)
