"""Deck of precast PSC I-girders with a cast slab, built like the MIDAS examples for IRC: node line on top of the slab, end blocks and tapers, diaphragms below the slab, weightless slab strips side by side to the deck edge, a row of nodes for each crash barrier, rigid links down to the bearings."""
import math
from typing import Annotated, Literal, Optional, Union
from pydantic import Field, model_validator
from core import MidasError, Strict
from bridge import PSC_WAY, Bearing, Build, CompositeConcrete, IGirder, Line, Material, OFF, Pos, PscOther, TaperedComposite, Zero, bearing, length, line_load, mat, roles, same, section, weight_of

class EndBlock(Strict): web: Annotated[Optional[float], Field(gt=0, description='Web at the girder end, m; empty = as wide as the narrower flange (solid block)')] = None; length: Annotated[float, Field(gt=0, description='From the girder end with the thick web, m')]; taper: Annotated[float, Field(gt=0, description='Length in which the web becomes thin, m')]
class Diaphragms(Strict):
    end_thickness: Annotated[float, Field(gt=0, description='At the bearing lines, m')]; inner: Annotated[list[float], Field(description='Places between the bearing lines, 0 to 1, such as [0.5]; [] = none')]; inner_thickness: Optional[Pos] = None; depth: Annotated[Optional[float], Field(gt=0, description='Below the slab, m; empty = down to the bottom flange')] = None
class PscDeck(Strict):
    version: Literal['1.0']; name: Annotated[str, Field(min_length=1, max_length=8, pattern=r'^[\w-]+$', description='Starts the name of every group')]; girder_lengths: Annotated[list[Pos], Field(min_length=1, max_length=20, description='Simple spans: girder from end to end, m')]; gap: Annotated[float, Field(ge=0, le=5, description='Between the girder ends of two spans, m')] = .04
    bearing_inset: Annotated[float, Field(gt=0, le=3, description='Girder end to bearing line, m')]; girders: Annotated[int, Field(ge=2, le=30)]; spacing: Pos; girder: Annotated[IGirder, Field(description='Precast girder at midspan, without slab')]; girder_material: Union[Material, str]; end_block: Annotated[Optional[EndBlock], Field(description='null = the same section all along')]
    deck_width: Pos; slab_thickness: Pos; haunch: Zero = 0; slab_material: Union[Material, str]; diaphragms: Diaphragms; bearings: Bearing; strip_spacing: Annotated[float, Field(ge=.5, le=3, description='Width of the slab strips along the bridge, m')] = 2.0
    barrier_from_edge: Annotated[Optional[float], Field(gt=0, le=2, description='Centre of mass of the crash barrier from the deck edge, m (0.17 to 0.2 for a usual concrete barrier): makes a row of nodes there on both sides, which carries the barrier as nodal loads in midas_superimposed_load. null = no barrier')] = None
    edge_beams: Annotated[bool, Field(description='Weightless soft beams along the deck edges; not needed for the barrier load')] = False; stage_cases: Annotated[bool, Field(description='Copies of self weight and wet slab as cases of the type construction stage, for midas_construction_stage; they stay out of the combinations')] = True; psc_other_layout: PscOther = False
    @model_validator(mode='after')
    def ok(self):
        g = self.girder
        if not self.psc_other_layout: raise ValueError(PSC_WAY)
        if g.slab_width or g.slab_thickness: raise ValueError('the girder must be without slab here')
        if (self.girders-1)*self.spacing+g.top_width > self.deck_width+1e-6: raise ValueError('the girders stand outside the deck')
        if self.spacing < g.top_width: raise ValueError('the girders overlap')
        if any(not 0 < a < 1 for a in self.diaphragms.inner): raise ValueError('inner diaphragms stand between 0 and 1')
        if self.diaphragms.inner and not self.diaphragms.inner_thickness: raise ValueError('inner diaphragms need inner_thickness')
        if self.bearings.kind == 'simple': raise ValueError('bearings: pot_or_spherical or elastomeric, with a height')
        b = self.end_block; need = 2*((b.length+b.taper) if b else self.bearing_inset)
        if b and b.length < self.bearing_inset: raise ValueError('the bearing line must stand under the end block')
        if min(self.girder_lengths) <= need+.5: raise ValueError('the girder is too short for its end blocks and tapers')
        if b and b.web is not None and not g.web < b.web <= min(g.top_width, g.bottom_width): raise ValueError('the web of the end block must be thicker than the web, and not wider than the flanges')
        return self
def lines(q, L):
    """Places of the nodes along one girder, and the slab strips [(line, width)]: equal strips about as wide as strip_spacing, with a narrower one at each end, side by side over the whole deck.
    A strip is centred on its own line of nodes. A line never falls on a girder end, a bearing line or a diaphragm, so a strip and a diaphragm never share their nodes."""
    b = q.end_block; clear = L-2*q.bearing_inset; dia = {round(v, 6) for v in {q.bearing_inset, L-q.bearing_inset}|{q.bearing_inset+clear*a for a in q.diaphragms.inner}}; free = {0, round(L, 6)}|dia; cut = {round(v, 6) for v in (b.length, b.length+b.taper, L-b.length, L-b.length-b.taper)} if b else set(); keep = sorted(free|cut); W = q.strip_spacing
    for near in (.12, .08, .05):
        best = None
        for n in range(max(1, int(L/W/1.35)-1), int(L/W*1.8)+2):
            for a in {0.0}|{round(.2+.0125*i, 4) for i in range(int((W*1.3-.2)/.0125)+2)}|{round((L-n*W)/2, 6)}:
                w = (L-2*a)/n
                if a < 0 or 0 < a < .2 or a > w+1e-9 or not .55*W <= w <= 1.3*W: continue
                ln = [a/2]*(a > 0)+[a+(k+.5)*w for k in range(n)]+[L-a/2]*(a > 0); d = 9.0
                for v in ln:
                    for k in keep:
                        u = abs(v-k)
                        if u > 1e-6 or k in free: d = min(d, u)
                if d < near-1e-6: continue
                c = 10*abs(w-W)-min(d, .3)+(3 if ln[0] > q.bearing_inset else 0)      # first line behind the bearing, so that a wheel over the bearing also stands on a strip
                if best is None or c < best[0]-1e-9: best = c, [(round(v, 6), round(z, 6)) for v, z in zip(ln, [a]*(a > 0)+[w]*n+[a]*(a > 0))]
        if best: break
    else: raise MidasError('No layout of slab strips keeps clear of the bearing lines, diaphragms and tapers. Try another strip_spacing.')
    o = []
    for x in sorted(set(keep)|{v for v, _ in best[1]}):
        if not o or x-o[-1] > 2e-6: o.append(x)
    return o, best[1]
def deck(p, q):
    p.unit(); g = q.girder; B = Build(p); nm = q.name+' '; P0 = Line(length=sum(q.girder_lengths)+q.gap*len(q.girder_lengths)); mg, ms = mat(p, q.girder_material), mat(p, q.slab_material); E = {}
    for k, m in (('girder', mg), ('slab', ms)):
        r = p.now('MATL')[str(m)]['PARAM'][0]
        if r.get('ELAST') is None: raise MidasError('The %s material has no own E value (material of the MIDAS database). Use a material with own values, such as {"kind": "concrete", "grade": "M45"}.' % k)
        E[k] = r['ELAST']/1000
    t, H, over = q.slab_thickness, g.depth, (q.deck_width-(q.girders-1)*q.spacing)/2; Y = [(j-(q.girders-1)/2)*q.spacing for j in range(q.girders)]; share = [q.spacing if 0 < j < q.girders-1 else q.spacing/2+over for j in range(q.girders)]; same_width = max(share)-min(share) < 1e-6
    end = g.model_copy(update={'web': q.end_block.web or round(min(g.bottom_width, g.top_width)-.002, 4)}) if q.end_block else g; kinds = sorted(set(round(x, 6) for x in share), reverse=True); K = {}
    for w in kinds:                                                            # the slab that works with an inner and with an outer girder
        tag = '' if len(kinds) == 1 else ' inner' if w == round(share[1], 6) and q.girders > 2 else ' outer'; c = dict(slab_width=w, slab_thickness=t, haunch=q.haunch, girder_E=E['girder'], slab_E=E['slab'], weigh_slab=False)
        K[w, 'mid'] = section(p, CompositeConcrete(shape='concrete_composite', name=nm+'Mid'+tag, girder=g, **c), 'CT')[0]
        if q.end_block:
            K[w, 'end'] = section(p, CompositeConcrete(shape='concrete_composite', name=nm+'End'+tag, girder=end, **c), 'CT')[0]
            for k, a, b in (('left', end, g), ('right', g, end)): K[w, k] = section(p, TaperedComposite(shape='tapered_concrete_composite', name=nm+('End-Mid' if k == 'left' else 'Mid-End')+tag, start=a, end=b, **c), 'CT')[0]
    base = p.now('MATL')[str(ms)]; par = {k: v for k, v in base['PARAM'][0].items() if k not in ('DEN', 'MASS')}; dummy = same(p, 'MATL', 'NAME', nm+'slab strip', dict(base, NAME=nm+'slab strip', TYPE='USER', PARAM=[dict(par, DEN=0, MASS=0)]))
    late = same(p, 'MATL', 'NAME', nm+'slab part', dict(base, NAME=nm+'slab part', PARAM=[dict(par, DEN=0, MASS=0)])) if q.stage_cases else None           # slab part of the sections in the stages: without weight, so that it cannot count beside the wet slab
    soft = same(p, 'MATL', 'NAME', nm+'edge', dict(base, NAME=nm+'edge', TYPE='USER', PARAM=[dict(par, ELAST=par['ELAST']/100, DEN=0, MASS=0)])) if q.edge_beams else None    # soft, so that it hands the barrier load to the strips and takes no part of the girder moment
    def plate(width, name, pt='CT', dz=0, depth=None): return same(p, 'SECT', 'SECT_NAME', name, {'SECTTYPE': 'DBUSER', 'SECT_NAME': name, 'SECT_BEFORE': dict({'OFFSET_PT': pt}, **dict(OFF, USER_OFFSET_REF=int(bool(dz)), VERT_OFFSET_OPT=int(bool(dz)), USERDEF_OFFSET_ZI=round(dz, 6)), SHAPE='SB', DATATYPE=2, SECT_I={'vSIZE': [round(depth or t, 6), round(width, 6)]})})
    dd = q.diaphragms.depth or round(g.depth-g.bottom_thickness, 6)
    if dd > g.depth+1e-6: raise MidasError('The diaphragm is deeper than the girder.')
    kd = {'end': plate(q.diaphragms.end_thickness, nm+'End diaphragm', dz=-t-q.haunch, depth=dd)}
    if q.diaphragms.inner: kd['inner'] = plate(q.diaphragms.inner_thickness, nm+'Diaphragm', dz=-t-q.haunch, depth=dd)
    edge = plate(.5, nm+'Edge beam') if q.edge_beams else None; W = {}; brg = []; tap = 0; x0 = 0.0; soffit = t+q.haunch+H; wide = over > .05; tips = [-q.deck_width/2]*wide+Y+[q.deck_width/2]*wide; yb = None
    if q.barrier_from_edge:
        yb = q.deck_width/2-q.barrier_from_edge
        if not wide or min(abs(yb-abs(y)) for y in tips) < .05: p.warn.append('No own row of nodes for the barrier at %.3f m: another row is too close. Its nodal loads go to the rows beside it, total and moment stay the same.' % yb); yb = None
        else: tips = sorted(tips+[-yb, yb])
    for s, L in enumerate(q.girder_lengths):
        X, ST = lines(q, L); ST = [(next(i for i, x in enumerate(X) if abs(x-v) < 3e-6), w) for v, w in ST]; own = {i for i, _ in ST}; N = {y: [B.node((x0+x, y, 0)) if y in Y or i in own else None for i, x in enumerate(X)] for y in tips}; b = q.end_block; tag = 'S%d ' % (s+1) if len(q.girder_lengths) > 1 else ''
        for j, y in enumerate(Y):
            w = round(share[j], 6); T = {'left': [], 'right': []}
            for i, (u, v) in enumerate(zip(X, X[1:])):
                if tag: B.put(nm+tag+'G%d' % (j+1), N[y][i:i+2], [B.e])
                m = (u+v)/2; z = min(m, L-m); part = 'mid' if not b or z > b.length+b.taper else 'end' if z < b.length else 'left' if m < L/2 else 'right'; e = B.line(N[y][i], N[y][i+1], mg, K[w, part], nm+'G%d' % (j+1)); W[e] = -(share[j]*t+q.haunch*g.top_width)
                if part in T: T[part].append(e)
            for k, l in T.items():
                if len(l) > 1: p.add('TSGR', {'NAME': '%s%sG%d %s' % (nm, tag, j+1, k), 'ELEMLIST': l, 'ZVAR': 'LINEAR', 'YVAR': 'LINEAR'}); tap += 1
        for i, w in ST:
            k = plate(w, nm+'Strip %g' % round(w*1000), 'CT')
            for y1, y2 in zip(tips, tips[1:]): B.line(N[y1][i], N[y2][i], dummy, k, nm+'Strips')
        if wide and q.edge_beams:
            for y, side in ((tips[0], 'right'), (tips[-1], 'left')):
                r = [n for n in N[y] if n]
                for a, c in zip(r, r[1:]): B.line(a, c, soft, edge, nm+'Edge '+side)
        clear = L-2*q.bearing_inset; D = [(q.bearing_inset, 'end'), (L-q.bearing_inset, 'end')]+[(q.bearing_inset+clear*a, 'inner') for a in sorted(q.diaphragms.inner)]
        for x, k in D:
            i = min(range(len(X)), key=lambda i: abs(X[i]-x))
            for y1, y2 in zip(Y, Y[1:]): B.line(N[y1][i], N[y2][i], ms, kd[k], nm+'Diaphragms')
        R = roles(2, q.girders); p.group('BNGR', nm+'Rigid')
        for a, x in enumerate((q.bearing_inset, L-q.bearing_inset)):
            i = min(range(len(X)), key=lambda i: abs(X[i]-x))
            for j, y in enumerate(Y):
                P = (x0+x, y, -soffit); n = B.node(P); p.item('RIGD', N[y][i], {'GROUP_NAME': nm+'Rigid', 'DOF': 111111, 'S_NODE': [n]}); B.tie.append((n, N[y][i])); low = bearing(p, B, n, P, q.bearings, R(a, j), 0.0, nm+'Bearings'); brg.append({'span': s+1, 'x': round(x0+x, 4), 'y': round(y, 4), 'girder': j+1, 'role': R(a, j) if q.bearings.kind != 'elastomeric' else 'rubber', 'deck_node': N[y][i], 'bearing_node': n, 'support_node': low})
                r = p.new['ELNK'][str(p.next('ELNK')-1)]; r['SDR'] = [v if v else 100 for v in r['SDR']]
        x0 += L+q.gap
    p.info['sections_by_hand'] = {a: v for a, v in p.info.get('sections_by_hand', {}).items()}; B.G[nm+'Girders'] = (set().union(*[B.G[nm+'G%d' % (j+1)][0] for j in range(q.girders)]), set().union(*[B.G[nm+'G%d' % (j+1)][1] for j in range(q.girders)])); B.done()
    if p.have('BODF'): raise MidasError('The model has self weight already (%s). This generator makes its own.' % ', '.join(str(r.get('LCNAME')) for r in p.have('BODF').values()))
    sw, sl = p.case(nm+'Self weight', 'DC', 'Girders and diaphragms'), p.case(nm+'Slab', 'DC', 'Deck slab, haunch'); p.add('BODF', {'LCNAME': sw, 'GROUP_NAME': p.group('LDGR', sw), 'FV': [0, 0, -1]}); p.group('LDGR', sl)
    dry = weight_of(p, ms)
    for e, w in W.items(): line_load(p, e, sl, w*dry, at=0)
    if q.stage_cases:
        a, c = p.case('CS Self weight', 'CS', 'Only for the stages'), p.case('CS Wet slab', 'CS', 'Fresh concrete %g kN/m3' % (dry+1)); p.add('BODF', {'LCNAME': a, 'GROUP_NAME': p.group('LDGR', a), 'FV': [0, 0, -1]}); p.group('LDGR', c)
        for e, w in W.items(): line_load(p, e, c, w*(dry+1), at=0)
    comp = sorted({r['SECT_NAME'] for r in p.new['SECT'].values() if r['SECTTYPE'] == 'COMPOSITE' or r['SECT_BEFORE'].get('SHAPE') == 'CPCI'})
    p.info.update(bearings=brg[:80], nodes_along=lines(q, q.girder_lengths[0])[0], strip_lines_and_widths=lines(q, q.girder_lengths[0])[1], barrier_offsets=[round(yb, 4), round(-yb, 4)] if yb else None, slab_load_total_kN=round(dry*sum(w*length(p, e) for e, w in W.items()), 3), tapered_groups=tap, composite_sections=comp, soffit_below_node_line_m=round(soffit, 4))
    if q.stage_cases: p.info['stages_for_midas_construction_stage'] = {'stages': [{'name': 'CS1 Girders', 'days': 1, 'elements': {nm+'Girders': 28}, 'supports': [nm+'Rigid', nm+'Bearings'], 'loads': ['CS Self weight', 'load groups of the cables, one group for each cable, one after the other at day 0.2, 0.4, 0.6 ... of this stage']}, {'name': 'CS2 Wet slab', 'days': 14, 'loads': ['CS Wet slab']}, {'name': 'CS3 Deck', 'days': 14, 'elements': {nm+'Diaphragms': 14, nm+'Strips': 14, **({nm+'Edge left': 14, nm+'Edge right': 14} if wide and q.edge_beams else {})}}, {'name': 'CS4 Finishes', 'days': 10000, 'loads': ['load groups of the CS cases of wearing coat and barriers (stage_cases in midas_superimposed_load)']}], 'composite': [{'section': c, 'girder_stage': 'CS1 Girders', 'slab_stage': 'CS3 Deck', 'slab_material': p.now('MATL')[str(late)]['NAME'], 'girder_age': 28, 'slab_age': 14, 'girder_notional_size': 'm, 2 Ac / u', 'slab_notional_size': 'm, 2 Ac / u'} for c in comp], 'time_dependent_materials': [p.now('MATL')[str(i)]['NAME'] for i in (mg, ms, late)], 'note': 'Ages, days and the sequence are those of a checked 30 m PSC deck: all cables at a girder age of 28 days before the slab, wet slab the next day, slab part of the sections 14 days later, finishes 14 days after that; put in your own if the site differs. The load of the wet slab stays on to the end, and the slab part of the sections has the weightless material "%sslab part", so that the slab counts once (the MIDAS example instead takes the wet slab off and lets the slab part weigh itself). Check it: the sum of the reactions must be the same in CS2 and CS3 but for the diaphragms.' % nm}
    b = q.end_block
    if b:
        if b.length < max(.6, end.web)-1e-9: p.warn.append('End block %.2f m long: IRC:18 asked for at least 0.6 m and its own width (%.2f m).' % (b.length, end.web))
        if (end.web-g.web)/2/b.taper > 1/6+1e-6: p.warn.append('The web gets thicker faster than 1 in 6 (IRC:18): taper of at least %.2f m.' % (3*(end.web-g.web)))
        p.notes.append('The tapers run over several elements by tapered groups. Before the PSC design turn them into tapered sections (Convert to Tapered Section), and switch on "Change Local Axis of Tapered Section" in the main control data.')
    else: p.warn.append('No end block: the anchorages need a thick web at the girder ends in most post-tensioned girders.')
    if weight_of(p, mg) < 26: p.warn.append('Girder concrete weighs %g kN/m3 here. IRC:6 cl. 203 (Amendment 9, since March 2026) has 25 up to 100 kg of steel per m3, 26 up to 200 kg and 27 above: a PSC girder usually has more than 100 kg. Give weight in the material.' % weight_of(p, mg))
    if not same_width: p.notes.append('Outer girders carry %.3f m of slab, inner ones %.3f m; they have their own sections.' % (share[0], share[1] if q.girders > 2 else share[0]))
    if g.web < .2: p.warn.append('Web of %.0f mm: it must hold at least 200 mm and the duct (IRC:18, and cover by IRC:112).' % (g.web*1000))
    if t < .2: p.warn.append('Slab of %.0f mm: 200 mm is the usual least thickness of a deck slab.' % (t*1000))
    p.notes += ['Node line = top of the deck slab, every section hangs below it. In the load tools road_height is the thickness of the wearing coat, centroid_height is negative, a centre of mass is about %.2f m below the nodes.' % (.4*soffit), 'The composite sections have the density ratio 0, so their self weight is the girder alone; the slab is in the load case "%s". Slab strips have no weight, lie side by side and cover the deck once%s. cross_beam_group of midas_moving_load: "%sStrips".' % (sl, '; the edge beams have E/100, so that they carry no girder moment' if q.edge_beams else '', nm), 'Every slab strip has its own line of nodes; none stands on a bearing line or diaphragm.', 'Loads: crash barrier as nodal loads on its row of nodes, all others as beam loads measured from the offset point, which is the deck top.', 'Free directions of the bearing links have 100 kN/m, only so that a single girder does not stand loose in the first stage.']
    return B
