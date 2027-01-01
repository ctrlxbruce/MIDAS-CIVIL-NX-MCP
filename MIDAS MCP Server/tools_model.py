"""Tools that make parts of a model. All of them only make a preview; midas_apply_plan writes it."""
import bridge, parts, checks, pscdeck, safety
from core import *

def plan(title, fn):
    p = safety.Plan(title); fn(p); return out(p.save())
@tool('midas_material_library', ADD)
def midas_material_library(materials: Annotated[Optional[list[bridge.Material]], Field(max_length=50, description='Empty = list the known grades')] = None) -> str:
    """Materials for a bridge: concrete M15 to M90 with Ecm of IRC:112-2020 Table 6.5, structural steel, strand, own materials. Without input it lists the values. With input it returns a preview with a plan number; nothing is written until midas_apply_plan."""
    if not materials: return out({'concrete_Ecm_GPa_IRC112_Table_6.5': {'M%d' % k: v for k, v in bridge.ECM.items()}, 'other_values_used': {'concrete': 'Poisson 0.2, 12e-6 per C, 25 kN/m3 (IRC:6 cl. 203, Amendment 9: 25 up to 100 kg of steel per m3, 26 up to 200 kg, 27 above; fresh concrete 1 more)', 'steel': 'E 200000 MPa, Poisson 0.3, 12e-6, 78.5 kN/m3', 'strand': 'E 195000 MPa'}, 'note': 'For aggregates other than quartzite or granite multiply E: limestone 0.9, sandstone 0.7, basalt 1.2 (note 2 of the table).'})
    return plan('Materials', lambda p: (p.unit(), [bridge.material(p, m) for m in materials], p.info.update(used_numbers={m.name or m.grade: bridge.lookup(p, 'MATL', 'NAME', m.name or m.grade) for m in materials})))

@tool('midas_section_generator', ADD)
def midas_section_generator(sections: Annotated[list[bridge.Section], Field(min_length=1, max_length=50)], offset: Annotated[Literal['CC', 'CT', 'CB'], Field(description='Point of the section on the node line: centre, top, bottom')] = 'CC') -> str:
    """Sections in m: rectangle, circle, pipe, PSC I-girder (also with deck slab), box girder with one or more cells, steel I and box, angles, channels, tees, composite steel I, composite steel tub, composite precast girder with slab, tapered, any polygon. Area and second moments are worked out by hand here, to compare with MIDAS (OPE/SECTPROP). Returns a preview with a plan number."""
    return plan('Sections', lambda p: (p.unit(), [bridge.section(p, s, offset) for s in sections]))

@tool('midas_alignment', RO)
def midas_alignment(alignment: bridge.Alignment, stations: Annotated[list[float], Field(min_length=1, max_length=500, description='m from the start')], offsets: Annotated[list[float], Field(min_length=1, max_length=50, description='m from the axis, + left')] = [0.0], skew: Annotated[float, Field(ge=-60, le=60)] = 0) -> str:
    """Coordinates of a straight, curved, sloping or skew bridge axis at given stations and offsets. Use it to check the alignment before midas_bridge_generator, which takes the same input."""
    L = bridge.Line(alignment); t = math_tan(skew); return out({'length': L.L, 'points': [{'station': s, 'offset': y, **bridge.xyz(L.point(s+y*t, y)), 'heading': round(L.heading(s+y*t), 5)} for s in stations for y in offsets], 'warning': 'Stations beyond the alignment go straight on.' if max(stations) > L.L+1e-9 or min(stations) < 0 else None})
def math_tan(d): import math; return math.tan(math.radians(d))

@tool('midas_bridge_generator', ADD)
def midas_bridge_generator(bridge_input: bridge.Bridge) -> str:
    """Whole superstructure from one input (version 1.0): beam, girder grillage, box girder spine, or slab of plates; straight, curved or skew; simple or continuous; with bearings, groups, self weight and deck slab load. Not for PSC I-girder decks: those are made with psc_make_mct. Missing or unknown inputs are refused, never filled in: ask the user for spans, sections, grades, bearings. Returns a preview with a plan number; write it with midas_apply_plan, then run midas_preflight and midas_load_validation."""
    return plan('Bridge '+bridge_input.name, lambda p: bridge.bridge(p, bridge_input))

@tool('midas_psc_deck_generator', ADD)
def midas_psc_deck_generator(deck: pscdeck.PscDeck) -> str:
    """NOT the usual way: PSC I-girder decks are made with psc_make_mct, which copies the user's reference model for any span; this tool refuses unless psc_other_layout=true, which needs the user's own words. Deck of precast post-tensioned PSC I-girders with a cast slab, several simple spans or more than 4 lanes: Composite-I sections hanging from the top of the slab, solid end blocks with tapers and tapered groups, bearing lines inside the girder ends, diaphragms below the slab, weightless slab strips side by side out to the deck edge, a row of nodes for each crash barrier (barrier_from_edge), rigid links and bearings, load cases of girder and slab, and the input for midas_construction_stage. Ask the user for every size. Returns a preview with a plan number. Afterwards: loads, tendons (midas_tendon_generator), stages, combinations."""
    return plan('PSC deck '+deck.name, lambda p: pscdeck.deck(p, deck))

@tool('midas_bearing_generator', ADD)
def midas_bearing_generator(nodes: Annotated[list[int], Field(min_length=1, max_length=200, description='Nodes over the bearings')], bearing: bridge.Bearing, role: Annotated[Literal['fixed', 'long', 'cross', 'free'], Field(description='long: moves along the bridge; cross: moves across. Not used by rubber bearings')], heading: Annotated[float, Field(ge=-360, le=360, description='Direction of the bridge, degrees from global X')] = 0, group: Annotated[str, Field(min_length=1, max_length=20)] = 'Bearings') -> str:
    """Bearings under existing nodes: pot or spherical (fixed, guided, free), rubber (stiffness from size, layers and G) or plain supports. A new lower node, an elastic link and a fixed support are made for each. Returns a preview with a plan number."""
    def go(p):
        p.unit(); B = bridge.Build(p); X = p.now('NODE')
        for n in nodes:
            if str(n) not in X: raise MidasError('Node %d is not in the model.' % n)
            if str(n) in p.now('CONS'): raise MidasError('Node %d is supported already.' % n)
            bridge.bearing(p, B, n, [X[str(n)][c] for c in 'XYZ'], bearing, role, heading, group)
        B.G = {k+' '+str(p.next('GRUP')): v for k, v in B.G.items()}; B.done()
    return plan('Bearings', go)

@tool('midas_diaphragm_generator', ADD)
def midas_diaphragm_generator(girder_groups: Annotated[list[str], Field(min_length=2, max_length=30, description='Structure groups of neighbouring girders in order, such as ["B1 G1", "B1 G2"]')], places: Annotated[list[float], Field(min_length=1, max_length=50, description='Distance from the first girder node, m')], section: Annotated[Any, Field(description='Name of a section in the model, or a section as in midas_section_generator')], material: Annotated[Any, Field(description='Name of a material in the model, or a material as in midas_material_library')], name: Annotated[str, Field(min_length=1, max_length=20)] = 'Diaphragms') -> str:
    """Cross beams between existing girders at given places. The girders must have nodes there. Returns a preview with a plan number."""
    from pydantic import TypeAdapter
    s = section if isinstance(section, str) else TypeAdapter(bridge.Section).validate_python(section); m = material if isinstance(material, str) else bridge.Material.model_validate(material)
    def go(p):
        p.unit(); B = bridge.Build(p); k, _ = bridge.sec(p, s); mm = bridge.mat(p, m); N = []
        for g in girder_groups:
            E, L = parts.chain(p, g); x = 0; r = {0.0: p.now('ELEM')[str(E[0])]['NODE'][0]}
            for e in E: x += bridge.length(p, e); r[round(x, 6)] = p.now('ELEM')[str(e)]['NODE'][1]
            row = []
            for d in places:
                q = min(r, key=lambda v: abs(v-d))
                if abs(q-d) > .02: raise MidasError('Girder %s has no node at %.3f m; the nearest is at %.3f m.' % (g, d, q))
                row.append(r[q])
            N.append(row)
        for a, b in zip(N, N[1:]):
            for i, j in zip(a, b): B.line(i, j, mm, k, name)
        B.done()
    return plan('Diaphragms', go)

@tool('midas_auto_mesh', ADD)
def midas_auto_mesh(corners: Annotated[list[list[float]], Field(min_length=4, max_length=4, description='Four corners [X, Y, Z] in order around the area')], first_side: Annotated[int, Field(ge=1, le=400, description='Plates along corner 1 to 2')], second_side: Annotated[int, Field(ge=1, le=400, description='Plates along corner 2 to 3')], thickness: Annotated[float, Field(gt=0, le=20, description='m')], material: str, name: Annotated[str, Field(min_length=1, max_length=20)], holes: Annotated[list[list[int]], Field(description='Plates left out: [first, last along side 1, first, last along side 2], counted from 1')] = [], join: Annotated[bool, Field(description='Use nodes of the model that lie at the same place')] = True) -> str:
    """Regular plate mesh over a four-sided area, also skew or tapered, with openings. It joins with nodes that are already there. Returns a preview with a plan number. For other shapes use midas_mesh_in_midas."""
    import numpy as np
    def go(p):
        p.unit(); C = [np.array(c, float) for c in corners]
        if any(len(c) != 3 for c in C): raise MidasError('Every corner needs X, Y and Z.')
        if checks.plates(checks.Model(None, {'NODE': {str(i+1): bridge.xyz(c) for i, c in enumerate(C)}, 'ELEM': {'1': {'TYPE': 'PLATE', 'NODE': [1, 2, 3, 4]}}}))[1][1].get('max_angle', 999) >= 179: raise MidasError('The four corners do not make a proper four-sided area.')
        m = bridge.mat(p, material); t = bridge.thick(p, thickness); B = bridge.Build(p); old = {tuple(round(float(r[c]), 3) for c in 'XYZ'): int(k) for k, r in p.now('NODE').items()} if join else {}; N = {}; used = 0; cut = lambda i, j: any(h[0] <= i+1 <= h[1] and h[2] <= j+1 <= h[3] for h in holes)
        if any(len(h) != 4 for h in holes): raise MidasError('A hole needs four numbers.')
        def at(i, j):
            nonlocal used
            if (i, j) not in N:
                u, v = i/first_side, j/second_side; P = C[0]*(1-u)*(1-v)+C[1]*u*(1-v)+C[2]*u*v+C[3]*(1-u)*v; k = tuple(round(float(x), 3) for x in P); N[i, j] = old.get(k) or B.node(P); used += k in old
            return N[i, j]
        for j in range(second_side):
            for i in range(first_side):
                if not cut(i, j): B.plate([at(i, j), at(i+1, j), at(i+1, j+1), at(i, j+1)], m, t, name)
        B.done(); q = checks.mesh(checks.Model(None, {'NODE': p.now('NODE'), 'ELEM': p.new['ELEM']})); p.info.update(joined_nodes=used, quality=q.get('summary')); p.warn += q['errors']+q['warnings']
    return plan('Mesh '+name, go)

@tool('midas_mesh_in_midas', CHG)
def midas_mesh_in_midas(action: Literal['automesh', 'divide'], argument: Annotated[dict[str, Any], Field(description='The "Argument" object of the official page OPE/AUTOMESH or OPE/DIVIDEELEM')], confirm: Confirm = False) -> str:
    """Lets MIDAS itself mesh an area or divide elements (OPE/AUTOMESH, OPE/DIVIDEELEM). MIDAS chooses the new numbers, so there is no preview: a checkpoint is made first, and afterwards the change of nodes and elements and the mesh quality are reported."""
    ep = {'automesh': 'OPE/AUTOMESH', 'divide': 'OPE/DIVIDEELEM'}[action]; import schema
    err, warn = schema.check(ep, {'Argument': argument}, set()); ask(confirm, 'MIDAS would change nodes and elements of the open model (%s).' % action)
    if err: raise MidasError('Not sent: '+' | '.join(err[:8]))
    def go():
        c = safety.checkpoint('before_'+action); a = safety.load(os.path.join(c['folder'], 'snapshot.json')); midas.call('POST', '/'+ep.replace('OPE/', 'ope/'), {'Argument': argument}, 900); b = safety.snapshot(list(a['tables'])); d = safety.diff(a, b, 5)
        if d['same']: raise MidasError('MIDAS gave no error, but the model did not change. Checkpoint: '+c['checkpoint'])
        q = checks.mesh(checks.Model()); return {'changed': d['tables'], 'quality': {k: q.get(k) for k in ('plates', 'summary', 'errors', 'warnings')}, 'checkpoint_before': c['checkpoint'], 'warnings': warn[:5], 'next': 'Loads and groups on divided elements may need a look: midas_preflight, midas_load_validation.'}
    return busy('mesh in MIDAS', 'MIDAS is meshing', go, 45)

@tool('midas_substructure', ADD)
def midas_substructure(part: parts.Sub) -> str:
    """One pier (columns, cap, fixed or on footing springs), abutment wall of plates with earth pressure and surcharge, raft on soil springs, or pile group with soil springs. Soil values must come from the soil report: ask for them. Returns a preview with a plan number."""
    return plan('Substructure '+part.name, lambda p: parts.substructure(p, part))

@tool('midas_tendon_generator', ADD)
def midas_tendon_generator(property: parts.TendonProperty, load_case: Annotated[str, Field(min_length=1, max_length=20)] = 'Prestress', parabolas: Annotated[list[parts.Parabola], Field(max_length=200)] = [], cables: Annotated[list[parts.Cable], Field(max_length=200)] = []) -> str:
    """Post-tensioned tendons in girders: property, profiles (parabola with ends and middle, or own points) and jacking stress. Checks that the duct lies inside the section and the jacking stress against IRC:112 cl. 7.9.2. Returns a preview with a plan number."""
    if not parabolas and not cables: raise MidasError('Give parabolas or cables.')
    return plan('Tendons', lambda p: parts.tendons(p, property, parabolas+cables, load_case))

@tool('midas_time_dependent', ADD)
def midas_time_dependent(materials: Annotated[list[parts.TimeMaterial], Field(min_length=1, max_length=20)]) -> str:
    """Creep, shrinkage and strength gain of concrete (IRC:112 or IRC:18) and the link to the materials. Returns a preview with a plan number."""
    return plan('Time dependent material', lambda p: parts.timedep(p, materials))

@tool('midas_construction_stage', ADD)
def midas_construction_stage(stages: Annotated[list[parts.Stage], Field(min_length=1, max_length=100)], creep_and_shrinkage: bool, final_stage: Annotated[Optional[str], Field(description='Empty = the last stage')] = None, composite: Annotated[list[parts.Composite], Field(description='Composite sections built in two stages: girder first, slab later')] = []) -> str:
    """Construction stages from existing structure, boundary and load groups, with the control data of the stage analysis. Refuses groups that do not exist, are active twice or are removed before they are active. Make this the last step of the model: first static load cases with their own type (D, DC, DW, PS) and load combinations of these only; then the stage loads as their own cases of the type construction stage load (CS), last in the list, in load groups that no static case uses; then the stages. Returns a preview with a plan number."""
    return plan('Construction stages', lambda p: parts.stages(p, stages, final_stage, creep_and_shrinkage, composite=composite))
