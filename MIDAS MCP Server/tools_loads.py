"""Tools for loads. All of them only make a preview; midas_apply_plan writes it."""
import loads as L_
from core import *
from tools_model import plan
Groups = Annotated[list[str], Field(min_length=1, max_length=30, description='Structure groups of all girders side by side, such as ["B1 G1", "B1 G2", "B1 G3"], or the one group of a plate deck')]
Head = Annotated[Optional[float], Field(ge=-360, le=360, description='Plate deck only: direction of the bridge in degrees from global X')]

@tool('midas_dead_load', ADD)
def midas_dead_load(girder_groups: Groups, loads: Annotated[list[L_.Load], Field(max_length=50, description='Slab strips, formwork and other structural weight that is not in the sections')] = [], self_weight_case: Annotated[Optional[str], Field(max_length=20, description='Makes the self weight of the model in this load case')] = None, heading: Head = None) -> str:
    """Dead load of the structure (type DC): self weight and strips of slab or line loads across the deck, shared between the girders. Returns a preview with totals; write it with midas_apply_plan, then check with midas_load_validation."""
    def go(p):
        p.unit()
        if self_weight_case:
            if p.have('BODF'): raise MidasError('The model has self weight already (%s). A second one would count it twice.' % ', '.join(str(r.get('LCNAME')) for r in p.have('BODF').values()))
            c = p.case(self_weight_case, 'DC', 'Self weight'); p.add('BODF', {'LCNAME': c, 'GROUP_NAME': p.group('LDGR', c), 'FV': [0, 0, -1]})
        if loads: L_.permanent(p, L_.Deck(p, girder_groups, heading), loads, lambda q: 'DC')
    if not loads and not self_weight_case: raise MidasError('Give loads or self_weight_case.')
    return plan('Dead load', go)

@tool('midas_superimposed_load', ADD)
def midas_superimposed_load(girder_groups: Groups, wearing_coat: Annotated[list[L_.Load], Field(max_length=10, description='Type DW; IRC:6 gives it its own factor 1.75')] = [], other: Annotated[list[L_.Load], Field(max_length=50, description='Crash barriers, railings, footpaths, services: type DC. A name with barrier or parapet goes on as nodal loads, everything else as beam loads')] = [], stage_cases: Annotated[bool, Field(description='Second copy of every load as a case of the type construction stage, for midas_construction_stage; the copies stay out of the combinations')] = False, heading: Head = None) -> str:
    """Superimposed dead load across the deck: crash barriers as nodal loads at their centre line, all others as beam loads at the deck top; wearing coat separate from barriers, footpaths and services, because IRC:6 Table B.2 has other factors for them. Returns a preview with totals."""
    if not wearing_coat and not other: raise MidasError('Give wearing_coat or other.')
    return plan('Superimposed load', lambda p: (lambda d: (L_.permanent(p, d, wearing_coat, lambda q: 'DW'), L_.permanent(p, d, other, lambda q: 'DC'), stage_cases and L_.permanent(p, d, wearing_coat+other, None, cs=True)))(L_.Deck(p, girder_groups, heading)))

@tool('midas_vehicle_library', ADD)
def midas_vehicle_library(standard: Annotated[list[Literal['Class A', 'Class B', 'Class 70R', 'Class AA', 'Class 40R']], Field(description='Vehicles of MIDAS for IRC:6. Amendment 10 has only Class A and 70R for new bridges; the others are for load rating of old ones')] = [], special_vehicle: Annotated[bool, Field(description='SV 3850 kN of IRC:6 cl. 204.5')] = False, own: Annotated[list[L_.OwnVehicle], Field(max_length=20)] = [], span: Annotated[Optional[float], Field(gt=0, le=200, description='Lists impact and largest moment for this span')] = None, steel: bool = False) -> str:
    """IRC:6 vehicles for moving loads. Without a choice it lists axle loads, and for a span the impact, congestion factor and hand values of moment and shear. With a choice it returns a preview with a plan number."""
    if standard or special_vehicle or own: return plan('Vehicles', lambda p: L_.vehicles(p, standard, own, special_vehicle))
    o = {'axles_kN': {k: v[0] for k, v in L_.AXLES.items()}, 'spacing_m': {k: v[1] for k, v in L_.AXLES.items()}, 'Class 70R tracked': '700 kN on 4.57 m'}
    if span: o.update(impact_percent={k: round(100*L_.impact(t, span, steel), 2) for k, t in (('Class A', 'A'), ('70R wheeled', 'W'), ('70R tracked', 'T'))}, congestion_factor=round(L_.congestion(span), 4), one_vehicle_simple_span_without_impact={k: [round(x, 1) for x in L_.simple(k, span)] for k in ('Class A', 'Class 70R wheeled', 'Class 70R tracked', 'SV 385 t')}, footway_kN_m2={'4 kN/m2 reduced for the span, 1.5 m wide': round(L_.footway(span, 1.5, False), 3), 'crowd load, not reduced': 5.0})
    return out(o)

@tool('midas_lane_generator', ADD)
def midas_lane_generator(traffic: L_.Traffic) -> str:
    """Line lanes for every vehicle arrangement of IRC:6 Table 6A between two kerbs (Class A trains, 70R, mixed, near the left and the right kerb), with impact factors. Returns a preview with a plan number. midas_moving_load makes the lanes itself, so this tool is only needed for lanes alone."""
    return plan('Lanes', lambda p: L_.lanes(p, traffic))

@tool('midas_moving_load', ADD)
def midas_moving_load(traffic: L_.Traffic, lanes_are_in_model: Annotated[bool, Field(description='true when midas_lane_generator was applied before with the same input')] = False) -> str:
    """Complete IRC:6 moving load: code India, vehicles, lanes, one moving load case for each arrangement of Table 6A, lane reduction, analysis control; with hand values to compare. Returns a preview with a plan number. Then run the analysis and look at the results of the (MV:max) and (MV:min) cases."""
    return plan('Moving load', lambda p: L_.moving(p, traffic, not lanes_are_in_model))

@tool('midas_surface_lanes', ADD)
def midas_surface_lanes(node_lines: Annotated[dict[str, list[int]], Field(min_length=1, description='Lane name: nodes in a row along the bridge')], vehicle: Literal['Class A', 'Class 70R'], offset: Annotated[float, Field(description='From the nodes to the lane centre, + right')], width: Annotated[float, Field(gt=0, le=10, description='Lane width, m')], impact_span: Annotated[float, Field(gt=0)], steel: bool = False) -> str:
    """Traffic lanes on a plate deck along rows of nodes, with the impact factor of IRC:6, and the vehicle. Returns a preview with a plan number. Positions of vehicles: midas_lane_generator rules, Table 6A."""
    def go(p):
        p.unit(); N = p.now('NODE'); k = 'A' if vehicle == 'Class A' else 'R'; f = L_.impact('A', impact_span, steel) if k == 'A' else max(L_.impact('W', impact_span, steel), L_.impact('T', impact_span, steel)); L_.vehicles(p, [vehicle])
        for n, L in node_lines.items():
            if len(L) < 2 or any(str(x) not in N for x in L): raise MidasError('Lane %s: fewer than two nodes, or a node is not in the model.' % n)
            p.add('SLAN', {'NAME': n, 'WIDTH': width, 'WHEEL_SPACE': L_.WHEEL[k], 'SKEW_START': 0, 'SKEW_END': 0, 'MV_DIR': 'BOTH', 'LANE_ITEMS': [{'NODE': x, 'OFFSET': offset, 'IMPACT_SPAN_TYPE': 'IF/CDA', 'IMPACT_FACTOR_INDIA': round(f, 5), 'SPAN_LENGTH': 0} for x in L]})
        if not p.have('MVLDID'): p.add('MVLDID', {'LCNAME': 'LL '+vehicle, 'DESC': 'IRC:6-2017', 'SCALE_FACTOR': [1, .9, .8, .8], 'NUM_LOADED_LANES': len(node_lines), 'SUB_LOAD_ITEMS': [{'SCALE_FACTOR': 1, 'MIN_NUM_LOADED_LANES': 0, 'MAX_NUM_LOADED_LANES': len(node_lines), 'VEHICLE_CLASS_1': vehicle, 'SELECTED_LANES': list(node_lines)}]})
        else: p.warn.append('The model has moving load cases already; only the lanes are made.')
        p.info['impact_percent'] = round(100*f, 2)
    return plan('Surface lanes', go)

@tool('midas_footway_load', ADD)
def midas_footway_load(girder_groups: Groups, strips: Annotated[list[list[float]], Field(min_length=1, max_length=4, description='[from, to] offsets of each footway, + left')], span: Annotated[float, Field(gt=0, le=150)], crowd: Annotated[bool, Field(description='true: 5 kN/m2 without reduction (towns, pilgrimage); false: 4 kN/m2, less for long spans')], heading: Head = None) -> str:
    """Pedestrian load on footways with the reduction for span and width of IRC:6 cl. 206.3, one load case per footway. Returns a preview with a plan number."""
    def go(p):
        d = L_.Deck(p, girder_groups, heading); o = []
        for i, s in enumerate(strips, 1):
            if len(s) != 2 or s[0] == s[1]: raise MidasError('Every footway needs [from, to].')
            q = L_.footway(span, abs(s[1]-s[0]), crowd); c = p.case('Footway %d' % i, 'L', 'IRC:6 cl. 206.3'); o.append({'case': c, 'kN_m2': round(q, 4), 'total_kN': round(d.down(c, s[0], s[1], q, p.group('LDGR', c)), 2)})
        p.info['footways'] = o
    return plan('Footway load', go)

@tool('midas_braking_load', ADD)
def midas_braking_load(girder_groups: Groups, carriageway: Annotated[float, Field(gt=4, le=23.6, description='Between kerbs, m')], road_height: Annotated[float, Field(description='Road surface above the node line, m')], unit_length: Annotated[Optional[float], Field(gt=0, description='Length of the span or continuous unit; empty = length of the groups')] = None, with_moment: Annotated[bool, Field(description='Puts on the moment from acting 1.2 m above the road (cl. 211.3)')] = True, heading: Head = None) -> str:
    """Braking force of IRC:6 cl. 211 (20 % of the first train, 10 % of the following, 5 % of further lanes) as an even load along the deck. Returns a preview with the working and a plan number."""
    def go(p):
        d = L_.Deck(p, girder_groups, heading); L = unit_length or d.length; F, how = L_.braking_force(L, carriageway); c = p.case('Braking', 'BRK', 'IRC:6 cl. 211', True); d.push(c, F, 'along', road_height+1.2, p.group('LDGR', c), with_moment); p.info.update(force_kN=F, working=how, length_m=round(L, 3), height_above_nodes_m=round(road_height+1.2, 3)); p.notes.append('No impact (cl. 211.2). Combinations use both signs. Friction of the bearings (cl. 211.5) is a separate check.')
        if not with_moment: p.warn.append('The moment from the height was left out on request.')
    return plan('Braking', go)

@tool('midas_wind_load', ADD)
def midas_wind_load(wind: L_.Wind) -> str:
    """Wind on the superstructure and on live load, IRC:6 cl. 209 as replaced by Amendment 10 from 1 October 2026 (terrain TC1 to TC4), also on bare girders during erection: across, along, vertical, with the overturning from the height. Above 36 m/s at the deck it makes two sets, without and with traffic. Ask the user for the basic wind speed, terrain category, height, pier height and coast. Returns a preview with the working and a plan number."""
    return plan('Wind', lambda p: L_.wind(p, wind))

@tool('midas_temperature_load', ADD)
def midas_temperature_load(uniform: Annotated[Optional[L_.Temperature], Field(description='Rise and fall from the shade temperatures')] = None, gradient_groups: Annotated[Optional[list[str]], Field(description='Beam groups for the gradient over the depth')] = None, depth: Annotated[Optional[float], Field(gt=0, description='Total depth when it cannot be read from the section, m')] = None, composite_slab: Annotated[Optional[float], Field(gt=0, description='Steel composite: slab thickness in m (Fig. 15b)')] = None, surfacing: Annotated[float, Field(ge=0, le=.2, description='Thickness of the wearing coat, m: Tables 15A to 15C have other values for 50 and 100 mm')] = .05, steel_deck: Annotated[Optional[Literal['steel_box', 'steel_i']], Field(description='Steel deck plate (Fig. 15c)')] = None, width: Annotated[Optional[float], Field(gt=0, description='One width for sections that are not PSC, composite or rectangular')] = None) -> str:
    """Temperature of IRC:6 cl. 215: uniform rise and fall, and the gradient over the depth for heating and cooling (Amendment 6: Fig. 15a to 15c with Tables 15A to 15C). Returns a preview with a plan number."""
    if not uniform and not gradient_groups: raise MidasError('Give uniform or gradient_groups.')
    return plan('Temperature', lambda p: (L_.uniform(p, uniform) if uniform else None, L_.gradient(p, gradient_groups, depth, composite_slab, width, surfacing, steel_deck) if gradient_groups else None))

@tool('midas_seismic_load', ADD)
def midas_seismic_load(seismic: L_.Seismic) -> str:
    """Earthquake along, across and vertical, IRC:6 cl. 218 (static coefficient on the nodes, or response spectrum with masses and modes). Ask the user for zone, importance and soil. Write other loads first: the mass comes from the load cases in the model. Returns a preview with a plan number."""
    return plan('Seismic', lambda p: L_.seismic(p, seismic))

@tool('midas_settlement_load', ADD)
def midas_settlement_load(supports: Annotated[list[L_.Support], Field(min_length=1, max_length=60)], least: Annotated[int, Field(ge=1)] = 1, most: Annotated[Optional[int], Field(ge=1, description='Largest number of supports that settle together; empty = all')] = None) -> str:
    """Different settlement of supports: MIDAS finds the worst set. Returns a preview with a plan number."""
    return plan('Settlement', lambda p: L_.settlement(p, supports, least, most or len(supports)))
