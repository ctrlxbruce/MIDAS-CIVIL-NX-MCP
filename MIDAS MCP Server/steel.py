"""Truss bridges and arch bridges as records for a plan. Units kN, m. The way the parts are put together (chords, hangers, struts, K bracing) follows the arch and truss examples of the
MIT library midas_civil of MIDASIT; the code here is new."""
import math
from typing import Annotated, Literal, Optional, Union
from pydantic import Field, model_validator
import bridge as b, loads
from core import Strict
from midas_client import MidasError
Pos = b.Pos; Sec = Union[b.Section, str]; Mat = Union[b.Material, str]
class Member(Strict): section: Sec; material: Mat; angle: Annotated[float, Field(ge=-360, le=360, description='Beta angle. 0 = depth upright, in vertical members along global X (along the bridge); 90 turns it across')] = 0
class Common(Strict):
    name: Annotated[str, Field(min_length=1, max_length=8, pattern=r'^[\w -]+$')]; span: Pos; panels: Annotated[int, Field(ge=4, le=60, description='Even number')]; width: Annotated[float, Field(gt=0, description='Between the two trusses, ribs or main girders, centre to centre, m')]; height: Annotated[float, Field(gt=0, description='Centre to centre of the chords; arch: rise, m')]
    cross_beam: Member; stringers: Annotated[Optional[Member], Field(description='Empty = the slab lies on the cross beams; the load tools then put the deck loads there')] = None; stringer_offsets: Annotated[list[float], Field(max_length=20, description='Distance from the bridge axis, m')] = []; deck_bracing: Annotated[Optional[Member], Field(description='X bracing in the deck level, pinned')] = None
    @model_validator(mode='after')
    def even(self):
        if self.panels % 2: raise ValueError('panels must be an even number')
        if bool(self.stringers) != bool(self.stringer_offsets): raise ValueError('give stringers and stringer_offsets together')
        if len(set(self.stringer_offsets)) < len(self.stringer_offsets) or any(abs(y) >= self.width/2-1e-6 for y in self.stringer_offsets): raise ValueError('stringer_offsets are double or not between the trusses')
        return self
class Truss(Common):
    kind: Literal['truss']; bearings: b.Bearing; pattern: Annotated[Literal['pratt', 'howe', 'warren', 'warren_with_verticals'], Field(description='pratt: diagonals in tension; howe: in compression')]; joints: Annotated[Literal['pinned', 'rigid'], Field(description='pinned: diagonals and verticals carry only axial force. Chords always run through. Without top_bracing the verticals (warren: the diagonals) stay rigid, because their frames hold the top chord')]
    bottom_chord: Member; top_chord: Member; diagonals: Member; verticals: Optional[Member] = None; end_posts: Annotated[Member, Field(description='Sloping end members')]; top_struts: Annotated[Optional[Member], Field(description='Between the top chords; empty = open (pony) truss')] = None; top_bracing: Annotated[Optional[Member], Field(description='X bracing between the top chords, pinned')] = None
    @model_validator(mode='after')
    def ok(self):
        if self.pattern != 'warren' and not self.verticals: raise ValueError('this pattern needs verticals')
        if self.pattern == 'warren' and self.verticals: raise ValueError('warren has no verticals; take warren_with_verticals')
        if self.top_bracing and not self.top_struts: raise ValueError('top_bracing needs top_struts')
        return self
class Arch(Common):
    kind: Literal['bowstring', 'deck_arch']; bearings: Annotated[Optional[b.Bearing], Field(description='Bowstring: needed. Deck arch: the deck ends stand on abutments with these bearings, which move along the bridge; empty = the deck ends stand on end columns from the springings')] = None; curve: Literal['parabola', 'circle'] = 'parabola'; rib: Member; main_girder: Annotated[Member, Field(description='Bowstring: tie. Deck arch: deck girder')]; hangers: Annotated[Member, Field(description='Bowstring: hangers (axial only). Deck arch: columns (rigid)')]
    struts: Annotated[Optional[Member], Field(description='Between the ribs')] = None; strut_panels: Annotated[list[int], Field(description='Panel points with a strut, counted from 0 at the left end')] = []; rib_bracing: Annotated[Optional[Member], Field(description='X bracing between struts, pinned')] = None
    deck_above_crown: Annotated[Optional[float], Field(gt=0, description='Deck arch: deck girder above the crown of the rib, m')] = None
    @model_validator(mode='after')
    def ok(self):
        if bool(self.struts) != bool(self.strut_panels): raise ValueError('give struts and strut_panels together')
        if len(set(self.strut_panels)) < len(self.strut_panels): raise ValueError('strut_panels has a number twice')
        if self.kind == 'bowstring' and not self.bearings: raise ValueError('a bowstring needs bearings')
        if any(not 1 <= i <= self.panels-1 for i in self.strut_panels): raise ValueError('strut_panels must lie between 1 and panels-1')
        if self.rib_bracing and len(self.strut_panels) < 2: raise ValueError('rib_bracing needs two or more struts')
        if (self.kind == 'deck_arch') != (self.deck_above_crown is not None): raise ValueError('deck_above_crown is for the deck arch, and needed there')
        return self
Steel = Annotated[Union[Truss, Arch], Field(discriminator='kind')]

class Maker:
    def __init__(s, p, q): p.unit(); s.p, s.q = p, q; s.B = b.Build(p); s.nm = q.name+' '; s.used = {}; s.pins = 0
    def of(s, m):
        k = id(m)
        if k not in s.used: s.used[k] = (b.mat(s.p, m.material), b.sec(s.p, m.section)[0], m.angle)
        return s.used[k]
    def beam(s, a, c, m, g): t, k, w = s.of(m); return s.B.line(a, c, t, k, s.nm+g, w)
    def side(s, E, g):
        """One line of members also as a group of its own: loads across the deck, lanes and wind need single lines"""
        N = s.p.new['ELEM']; s.B.put(s.nm+g, [n for e in E for n in N[str(e)]['NODE'][:2]], E)
    def pin(s, a, c, m, g): i = s.beam(a, c, m, g); s.p.new['ELEM'][str(i)]['TYPE'] = 'TRUSS'; s.pins += 1; return i
    def cross(s, A, C, m, g):
        """X bracing between two lines of nodes"""
        for i in range(len(A)-1): s.pin(A[i], C[i+1], m, g); s.pin(C[i], A[i+1], m, g)
    def floor(s, L, R, X, z):
        """Cross beams at every panel point, stringers on them, bracing"""
        q = s.q; Y = sorted(q.stringer_offsets, reverse=True); G = []
        for i, x in enumerate(X):
            N = [L[i]]+[s.B.node((x, y, z)) for y in Y]+[R[i]]; G.append(N)
            for a, c in zip(N, N[1:]): s.beam(a, c, q.cross_beam, 'Cross beams')
        for j in range(1, len(Y)+1):
            s.side([s.beam(a[j], c[j], q.stringers, 'Stringers') for a, c in zip(G, G[1:])], 'Stringer %d' % j)
        if q.deck_bracing: s.cross(L, R, q.deck_bracing, 'Deck bracing')
    def finish(s, brg, extra=()):
        p, q = s.p, s.q; info = []
        for n, P, role in brg: low = b.bearing(p, s.B, n, P, q.bearings, role, 0, s.nm+'Bearings'); info.append({'node': n, 'support_node': low, 'moves': role, 'x': P[0], 'y': P[1]})
        s.B.done(); p.info['bearings'] = info; c = p.case((s.nm+'Self weight')[:20], 'DC', 'Self weight')
        if p.have('BODF'): p.warn.append('The model has self weight already; none was added.')
        else: p.add('BODF', {'LCNAME': c, 'GROUP_NAME': '', 'FV': [0, 0, -1]})
        w = {}
        for e, r in p.new['ELEM'].items(): w[r['SECT']] = w.get(r['SECT'], 0)+b.length(p, e)
        N = p.now('SECT'); p.info['length_by_section_m'] = {N[str(k)]['SECT_NAME']: round(v, 2) for k, v in w.items()}; p.info['axial_only_members'] = s.pins
        lines = [s.nm+'Stringer %d' % (j+1) for j in range(len(q.stringer_offsets))] or [s.nm+('Bottom chord ' if q.kind == 'truss' else 'Main girder ')+k for k in 'LR']; i = lambda L: {'span_m': round(L, 3), 'Class A': round(100*loads.impact('A', L, True), 2), 'Class 70R': round(100*max(loads.impact('W', L, True), loads.impact('T', L, True)), 2)}
        p.info['for_the_load_tools'] = {'girder_groups': lines, 'cross_beam_group': s.nm+'Cross beams'}; p.info['impact_percent_by_member'] = dict({'trusses' if q.kind == 'truss' else 'arches and main girders': i(q.span), 'cross beams': i(q.width)}, **({'stringers': i(q.span/q.panels)} if q.stringers else {}))
        p.notes.append('Impact goes with the span of the member (IRC:6 cl. 208.5, note). The lanes have one impact, for the impact_span given there: for cross beams and stringers multiply the live load results by (1 + own impact) / (1 + impact of the lanes), or make the moving load again with their span.')
        p.notes += ['Lines are the centre lines of the members; joints have no eccentricity. Deck slab, connections, gussets and bolts are not in the model: add their weight as a load.', 'The deck slab is not modelled as stiffness. Put its loads on the cross beams or stringers.']+list(extra)
        if not q.stringers: p.notes.append('No stringers: the slab lies on the cross beams. The load tools put deck loads between the %s on the cross beams when they get the groups named in for_the_load_tools.' % ('trusses' if q.kind == 'truss' else 'main girders'))
        elif q.kind == 'truss': p.notes.append('The stringers run through and are rigidly joined to the cross beams, so they take part of the force of the bottom chord. If they are cut at the cross beams in the real bridge, check the bottom chord with M/h too.')
def truss(p, q):
    s = Maker(p, q); n = q.panels; d = q.span/n; X = [round(i*d, 6) for i in range(n+1)]; w = q.width/2; H = q.height; T = []; warren = q.pattern.startswith('warren'); plain = q.pattern == 'warren'
    web = s.beam if q.joints == 'rigid' else s.pin; frames = not q.top_bracing; post = s.beam if frames else web          # without bracing above, only the frames of posts and cross beams hold the top chord sideways
    if plain and frames: web = s.beam
    if frames and q.joints == 'pinned': p.notes.append('No top bracing: the %s are beams with rigid joints although joints is pinned, because their frames with the cross beams hold the top chord sideways. Their angle matters: 90 turns the depth across the bridge.' % ('diagonals' if plain else 'verticals'))
    for y, k in ((w, 'L'), (-w, 'R')):
        N = [s.B.node((x, y, 0)) for x in X]; s.side([s.beam(a, c, q.bottom_chord, 'Bottom chord') for a, c in zip(N, N[1:])], 'Bottom chord '+k)
        if plain:                                                           # top points in the middle of the panels
            U = [s.B.node((x+d/2, y, H)) for x in X[:-1]]; s.beam(N[0], U[0], q.end_posts, 'End posts'); s.beam(U[-1], N[-1], q.end_posts, 'End posts')
            for i in range(1, n): web(U[i-1], N[i], q.diagonals, 'Diagonals'); web(N[i], U[i], q.diagonals, 'Diagonals')
        else:
            U = [s.B.node((x, y, H)) for x in X[1:-1]]; s.beam(N[0], U[0], q.end_posts, 'End posts'); s.beam(U[-1], N[-1], q.end_posts, 'End posts')
            for i in range(1, n): post(N[i], U[i-1], q.verticals, 'Verticals')
            for i in range(1, n-1):                                          # panel from point i to i+1; U[i-1] stands over N[i]
                left = i < n/2; down = (i % 2 == 1) if warren else (left == (q.pattern == 'pratt'))
                web(*((U[i-1], N[i+1]) if down else (N[i], U[i])), q.diagonals, 'Diagonals')
        s.side([s.beam(a, c, q.top_chord, 'Top chord') for a, c in zip(U, U[1:])], 'Top chord '+k); T.append((N, U))
    (L, UL), (R, UR) = T; s.floor(L, R, X, 0)
    if q.top_struts: [s.beam(a, c, q.top_struts, 'Top struts') for a, c in zip(UL, UR)]
    else: p.warn.append('Open truss without struts between the top chords: check the top chord against buckling sideways (stiffness of the U frames).')
    if q.top_bracing: s.cross(UL, UR, q.top_bracing, 'Top bracing')
    elif q.top_struts: p.warn.append('No bracing between the top chords: wind goes only through frame action of the struts.')
    a = math.degrees(math.atan2(H, d/2 if plain else d)); p.info['truss'] = {'panel_m': round(d, 4), 'height_to_span': '1/%.1f' % (q.span/H), 'angle_of_diagonals_degrees': round(a, 1), 'chord_force_by_hand': 'M/h with h = %g m, half of the moment in each truss' % H}
    if not 35 <= a <= 65: p.warn.append('The diagonals stand at %.0f degrees. Between about 40 and 60 degrees is usual.' % a)
    s.finish([(L[0], (0, w, 0), 'fixed'), (R[0], (0, -w, 0), 'cross'), (L[-1], (q.span, w, 0), 'long'), (R[-1], (q.span, -w, 0), 'free')])
def rib_height(q, x):
    f, l = q.height, q.span
    if q.curve == 'parabola': return 4*f*x*(l-x)/l**2
    r = (l*l/4+f*f)/2/f; return math.sqrt(max(r*r-(x-l/2)**2, 0))-(r-f)
def arch(p, q):
    s = Maker(p, q); n = q.panels; d = q.span/n; X = [round(i*d, 6) for i in range(n+1)]; w = q.width/2; tied = q.kind == 'bowstring'; T = []; zd = 0 if tied else q.height+q.deck_above_crown
    if q.curve == 'circle' and q.height > q.span/2: raise MidasError('A circular arch cannot rise more than half its span.')
    for y, k in ((w, 'L'), (-w, 'R')):
        N = [s.B.node((x, y, zd)) for x in X]; s.side([s.beam(a, c, q.main_girder, 'Main girders') for a, c in zip(N, N[1:])], 'Main girder '+k); U = [s.B.node((x, y, rib_height(q, x))) for x in X[1:-1]]
        if tied: U = [N[0]]+U+[N[-1]]
        else: U = [s.B.node((0, y, 0))]+U+[s.B.node((q.span, y, 0))]
        [s.beam(a, c, q.rib, 'Ribs') for a, c in zip(U, U[1:])]
        for i in range(n+1):
            if tied and 0 < i < n: s.pin(N[i], U[i], q.hangers, 'Hangers')
            if not tied and (0 < i < n or not q.bearings): s.beam(U[i], N[i], q.hangers, 'Columns')
        T.append((N, U))
    (L, UL), (R, UR) = T; s.floor(L, R, X, zd); K = sorted(set(q.strut_panels)); [s.beam(UL[i], UR[i], q.struts, 'Rib struts') for i in K]
    if q.rib_bracing: s.cross([UL[i] for i in K], [UR[i] for i in K], q.rib_bracing, 'Rib bracing')
    if not K: p.warn.append('The ribs are not joined to each other: check them against buckling sideways (midas_buckling).')
    p.info['arch'] = {'rise_to_span': '1/%.1f' % (q.span/q.height), 'panel_m': round(d, 4), 'thrust_by_hand': 'w l^2/(8 f) = %.4f x (w per rib in kN/m)' % (q.span**2/8/q.height)}
    if tied: s.finish([(L[0], (0, w, 0), 'fixed'), (R[0], (0, -w, 0), 'cross'), (L[-1], (q.span, w, 0), 'long'), (R[-1], (q.span, -w, 0), 'free')], ['Hangers carry axial force only, also compression. Real hangers may need a tension-only element and a first stressing in a construction stage.', 'Run midas_buckling for the ribs.'])
    else:
        for U in (UL, UR): [b.support(p, n0, '1111110', s.nm+'Springings') for n0 in (U[0], U[-1])]
        p.notes.append('The springings are fixed in all directions. '+('The deck ends stand on bearings of the abutments, which let it move along the bridge (rubber with its own stiffness) and hold it across on the left side; along the bridge the columns hold the deck.' if q.bearings else 'The deck ends stand on end columns from the springings, without bearings. Give bearings when they stand on the abutments.'))
        s.finish([(N[j], (x, y, zd), r) for (N, _), y, r in zip(T, (w, -w), ('long', 'free')) for j, x in ((0, 0), (-1, q.span))] if q.bearings else [], ['Run midas_buckling for the ribs.'])
def steel(p, q): (truss if q.kind == 'truss' else arch)(p, q)
