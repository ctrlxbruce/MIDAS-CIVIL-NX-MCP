"""Calculation tools to IRC:112-2020 and IRC:6-2017 that work without MIDAS. Every one is checked against worked examples: irc_verification, VERIFICATION.md."""
import irc112, irc6
from core import *
from pydantic import model_validator
P = lambda text, **k: Field(gt=0, description=text, **k)
Pos = Annotated[float, Field(gt=0)]; Fck = Annotated[float, Field(ge=15, le=90, description='Cube strength, MPa')]; Fyk = Annotated[float, Field(ge=240, le=600, description='MPa')]; NonNeg = Annotated[float, Field(ge=0)]; Deg = Annotated[float, Field(ge=-60, le=60)]
Shape_ = Literal['square', 'circular', 'triangular_nose_30_or_less', 'triangular_nose_30_60', 'triangular_nose_60_90', 'arcs_equilateral', 'arcs_90']

# ------------------------------------------------------------------ IRC:112
@tool('irc_concrete_properties', RO)
def irc_concrete_properties(fck: Fck, age_days: Annotated[Optional[float], Field(gt=0, description='Strength and stiffness at this age too')] = None, cement: Literal['normal', 'rapid', 'slow'] = 'normal') -> str:
    """Concrete M15 to M90 to IRC:112 Table 6.5 and Annexure A2: mean strength, tension strength, Ecm, design strength, strains of the parabola-rectangle and block diagrams, stress limits, values at an early age."""
    return out(irc112.materials(fck, age_days, cement))
@tool('irc_creep_shrinkage', RO)
def irc_creep_shrinkage(fck: Annotated[float, Field(ge=25, le=95, description='MPa')], area: Annotated[float, P('Concrete area, m2')], drying_perimeter: Annotated[float, P('Perimeter in contact with air, m (inside of a box: half)')], humidity: Annotated[float, Field(ge=20, le=100, description='Mean relative humidity, %')], loading_age: Annotated[float, P('days')], ages: Annotated[list[Pos], Field(min_length=1, max_length=30, description='Ages of interest, days')], curing_end: Annotated[float, Field(ge=0, description='Drying starts, days')] = 7, cement: Literal['normal', 'rapid', 'slow'] = 'normal', Ec: Annotated[Optional[float], P('MPa; gives creep strain for 10 MPa')] = None, kh: Annotated[Optional[float], Field(ge=.5, le=1, description='Own value of kh in place of Table 6.7')] = None) -> str:
    """Shrinkage (autogenous + drying) and creep coefficient at each age and between ages to IRC:112 clauses 6.4.2.6, 6.4.2.7 and Annexure A2.5. Use it to check the time-dependent data of the model or for differential shrinkage of a deck slab."""
    return out(irc112.creep_shrinkage(fck, area, drying_perimeter, humidity, curing_end, loading_age, ages, cement, Ec, kh))
@tool('irc_flexure_steel', RO)
def irc_flexure_steel(width: Annotated[float, P('m')], effective_depth: Annotated[float, P('m')], fck: Fck, fyk: Fyk, moment: Annotated[float, P('ULS, kNm')], bar: Annotated[Optional[float], P('mm; gives the spacing')] = None) -> str:
    """Tension steel that a rectangular section or slab strip needs for an ultimate moment, IRC:112 clause 8.2, with the limit of the neutral axis and the least steel."""
    return out(irc112.flexure(width, effective_depth, fck, fyk, moment, bar, None))
@tool('irc_biaxial_bending', RO)
def irc_biaxial_bending(N: Annotated[float, Field(ge=0, description='ULS compression, kN')], Mx: float, My: float, N_capacity: Annotated[float, P('Axial capacity without moment, kN')], Mx_capacity: Annotated[float, P('Moment capacity about x under N, kNm')], My_capacity: Pos, circular: bool = False) -> str:
    """Interaction of moments about both axes to IRC:112 eq. 8.3 from known capacities. irc_section_capacity gives an exact check for any shape."""
    return out(irc112.biaxial(N, Mx, My, N_capacity, Mx_capacity, My_capacity, circular))
@tool('irc_membrane_design', RO)
def irc_membrane_design(sigma_x: Annotated[float, Field(description='MPa, compression +')], sigma_y: float, tau: float, thickness: Annotated[float, P('m')], fck: Fck, fyk: Fyk) -> str:
    """Steel and concrete stress of a wall, web or plate under forces in its plane, IRC:112 clause 9.4.1. Use it with plate stresses from MIDAS."""
    return out(irc112.membrane(sigma_x, sigma_y, tau, thickness, fck, fyk))
class PlateForce(Strict): n_x: Annotated[float, Field(description='kN/m, compression +')]; n_y: float; n_xy: float; m_x: Annotated[float, Field(description='kNm/m, + compresses the top')]; m_y: float; m_xy: float; v_x: Annotated[float, Field(description='kN/m')] = 0; v_y: float = 0
@tool('irc_shell_design', RO)
def irc_shell_design(thickness: Annotated[float, P('m')], cover: Annotated[float, P('m')], bar_x: Annotated[float, P('mm, outer layer')], bar_y: Annotated[float, P('mm')], spacing: Annotated[float, P('m, both ways and both faces')], fck: Fck, fyk: Fyk, force: PlateForce, principal_stresses: Annotated[Optional[tuple[float, float, float]], Field(description='MPa, tension +: adds the test whether the shell is cracked')] = None) -> str:
    """Shell or plate element with eight internal forces to IRC:112 Annexure B-1 (sandwich model): steel of each face, concrete stress, shear without links, cracking criterion. Suits deck slabs, diaphragms and box walls modelled with plates."""
    f = force; return out(irc112.shell(thickness, cover, bar_x, bar_y, spacing, fck, fyk, (f.n_x, f.n_y, f.n_xy), (f.m_x, f.m_y, f.m_xy), (f.v_x, f.v_y), principal_stresses))
class Uncracked(Strict): I: Annotated[float, P('Second moment of area, m4')]; S: Annotated[float, P('First moment of the part above the level, m3')]; k: Annotated[float, Field(gt=0, le=1, description='Share of the transfer length reached')] = 1
class Duct(Strict): diameter: Annotated[float, P('Outer, m')]; number: Annotated[int, Field(ge=1, le=10, description='Side by side at this level')] = 1; kind: Literal['steel_grouted', 'plastic_grouted', 'ungrouted'] = 'steel_grouted'
@tool('irc_shear_design', RO)
def irc_shear_design(web_width: Annotated[float, P('m; give the ducts below, or take them off here by 10.3.3.3 (5)')], effective_depth: Annotated[float, P('m')], fck: Fck, fyk: Fyk, shear: Annotated[float, Field(ge=0, description='ULS, kN, less the vertical part of the prestress')], tension_steel: Annotated[float, Field(ge=0, description='mm2')], axial_stress: Annotated[float, Field(ge=0, description='MPa, compression')] = 0, lever_arm: Annotated[Optional[float], P('m; empty = 0.9 d')] = None, link_spacing: Annotated[Optional[float], P('m; gives the area of links per spacing')] = None, link_fyk: Annotated[Optional[float], Field(ge=240, le=600, description='MPa, if other steel')] = None, uncracked: Annotated[Optional[Uncracked], Field(description='Prestressed web that stays uncracked: eq. 10.4')] = None, ducts: Annotated[list[Duct], Field(max_length=6, description='Ducts side by side at the worst level: web_width is then the full web and the struts get the nominal web of 10.3.3.3 (5)')] = []) -> str:
    """Shear to IRC:112 clause 10.3: resistance without links, limits of the struts, strut angle, vertical links, least links and extra tension force. Also the resistance of an uncracked prestressed web."""
    return out(irc112.shear(web_width, effective_depth, fck, fyk, shear, tension_steel, axial_stress, lever_arm, link_spacing, link_fyk, uncracked.model_dump() if uncracked else None, [d.model_dump() for d in ducts]))
@tool('irc_fatigue_check', RO)
def irc_fatigue_check(steel: Literal['bars', 'welded_bars', 'links', 'strand_pretensioned', 'tendon_plastic_duct', 'tendon_curved_steel_duct', 'tendon_splice'], stress_range: Annotated[Optional[float], Field(ge=0, description='Method II: steel stress range from the fatigue load train with its 40 % impact, MPa')] = None, frequent_stress_range: Annotated[Optional[float], Field(ge=0, description='Method I: steel stress range in the frequent combination, MPa')] = None, place: Annotated[Literal['simple_span', 'continuous_span', 'inner_support', 'deck_slab'], Field(description='Table A8.1')] = 'simple_span', critical_length: Annotated[float, Field(gt=0, le=90, description='Of the influence line, m: the span; for shear in the middle region 0.4 of the span')] = 30, passages_per_year: Annotated[Literal[2.0, .5], Field(description='Millions: 2.0 expressway, national, state highway and heavy traffic; 0.5 other roads')] = 2.0, design_life: Annotated[float, Field(gt=0, le=200)] = 100, bar: Annotated[float, P('mm')] = 16, bend_diameter: Annotated[Optional[float], P('Mandrel of a bent bar, mm')] = None, distance_to_joint: Annotated[Optional[float], Field(ge=0, description='Section to the expansion joint, m')] = None, bar_area: Annotated[Optional[float], P('Bars in the section, mm2: with tendon_area for the bond factor of A8.5')] = None, tendon_area: Annotated[Optional[float], P('mm2')] = None, tendon_diameter: Annotated[Optional[float], P('mm; for a bundle 1.6 x root of its area')] = None, bond_ratio: Annotated[float, Field(gt=0, le=1, description='Bond strength of tendon to bar, A8.5')] = .5) -> str:
    """Fatigue of bars, links and tendons of a concrete road bridge to IRC:112 Annexure A-8 (Amendments 1, 4, 6): method I (deemed to satisfy) and method II (damage equivalent stress) with the fatigue load train of IRC:6 clause 204.6."""
    if len({bar_area is None, tendon_area is None, tendon_diameter is None}) > 1: raise MidasError('The bond factor needs bar_area, tendon_area and tendon_diameter together.')
    return out(irc112.fatigue(steel, stress_range, place, critical_length, passages_per_year, design_life, bar, bend_diameter, distance_to_joint, frequent_stress_range, bar_area, tendon_area, tendon_diameter, bond_ratio))
@tool('irc_girder_stability', RO)
def irc_girder_stability(length: Annotated[float, P('Precast girder, m')], flange_width: Annotated[float, P('Pressed flange, m')], depth: Annotated[float, P('m')], restraint_spacing: Annotated[Optional[float], P('Distance of restraints against twisting, m; empty = length')] = None, during_erection: Annotated[bool, Field(description='true: transient limits 70 and 3.5; false: 50 and 2.5')] = True) -> str:
    """Lateral stability of a slender precast girder before the deck holds it, IRC:112 clause 11.4: slenderness, depth to width and distance of the restraints."""
    return out(irc112.stability(length, flange_width, depth, restraint_spacing, during_erection))
@tool('irc_interface_shear', RO)
def irc_interface_shear(shear: Annotated[float, P('ULS shear after the slab is cast, kN')], lever_arm: Annotated[float, P('m')], joint_width: Annotated[float, P('m')], surface: Literal['very_smooth', 'smooth', 'rough', 'indented'], fck: Annotated[float, Field(ge=15, le=90, description='Weaker concrete, MPa')], fyk: Fyk, steel_per_m: Annotated[float, Field(ge=0, description='Steel across the joint, mm2 per m')], beta: Annotated[float, Field(gt=0, le=1, description='Share of the compression that comes from the new concrete')] = 1, normal_stress: Annotated[float, Field(ge=0, description='MPa')] = 0, steel_angle: Annotated[float, Field(ge=45, le=90)] = 90) -> str:
    """Shear in the joint between precast girder and cast deck slab, IRC:112 clause 10.3.4: stress, resistance, steel needed."""
    return out(irc112.interface(shear, lever_arm, joint_width, beta, surface, fck, fyk, steel_per_m, normal_stress, steel_angle))
@tool('irc_flange_shear', RO)
def irc_flange_shear(force_change: Annotated[float, P('Change of the force in one side of the flange over the length, kN')], length: Annotated[float, P('m, at most half the distance from zero to greatest moment')], flange_thickness: Annotated[float, P('m')], fck: Fck, fyk: Fyk, flange: Literal['compression', 'tension'] = 'compression', cot_theta: Annotated[Optional[float], Field(ge=1, le=2)] = None, bending_steel: Annotated[float, Field(ge=0, description='Steel for transverse bending, mm2 per m')] = 0) -> str:
    """Shear between web and flange of T, I and box sections, IRC:112 clause 10.3.5."""
    return out(irc112.flange_shear(force_change, length, flange_thickness, fck, fyk, flange == 'compression', cot_theta, bending_steel))
@tool('irc_punching_shear', RO)
def irc_punching_shear(column: Annotated[tuple[Pos, NonNeg], Field(description='m: size along the eccentricity and across it; diameter and 0 for a round column')], effective_depth: Annotated[float, P('mean of both directions, m')], force: Annotated[float, P('ULS, kN')], fck: Fck, rho_x: Annotated[float, Field(ge=0, le=.04, description='Steel ratio')], rho_y: Annotated[float, Field(ge=0, le=.04)], moment: Annotated[float, Field(ge=0, description='kNm')] = 0, soil_pressure: Annotated[float, Field(ge=0, description='Footing or pile cap: net upward pressure, kN/m2')] = 0, distances: Annotated[Optional[list[Pos]], Field(max_length=10, description='m from the column; empty = 2 d for a slab, the worst up to 2 d for a footing')] = None, axial_stress: float = 0) -> str:
    """Punching of a slab or footing around an inner column to IRC:112 clause 10.4 with moment: face of the column and control perimeters, with relief by the soil pressure."""
    return out(irc112.punching(column[0], column[1], effective_depth, force, moment, fck, rho_x, rho_y, soil_pressure, distances, axial_stress))
class Rect(Strict): name: str; b: Annotated[float, P('m')]; h: Annotated[float, P('m')]; share: Annotated[float, Field(gt=0, le=1, description='0.5 for a deck slab that also spans across')] = 1
class Box(Strict): Ak: Annotated[float, P('Area inside the middle line of the walls, m2')]; uk: Annotated[float, P('Length of that line, m')]; t: Annotated[float, P('Wall thickness, m')]
@tool('irc_torsion_design', RO)
def irc_torsion_design(torque: Annotated[float, P('ULS, kNm')], fck: Fck, fyk: Fyk, box: Optional[Box] = None, rectangles: Annotated[Optional[list[Rect]], Field(min_length=1, max_length=12, description='Open section split into rectangles')] = None, edge_to_bar: Annotated[float, Field(ge=0, le=.3, description='Edge to the middle of the long bars, m')] = .05, cot_theta: Annotated[float, Field(ge=1, le=2.5)] = 1, shear: Annotated[float, Field(ge=0, description='kN, together with the torque')] = 0, shear_strut_capacity: Annotated[Optional[float], P('VRd,max, kN')] = None, axial_stress: Annotated[float, Field(ge=0)] = 0) -> str:
    """Torsion of a box or of a T or I section to IRC:112 clause 10.5: share of each part by St Venant stiffness, wall stress, closed links, long steel, struts with shear."""
    if (box is None) == (rectangles is None): raise MidasError('Give box or rectangles.')
    if shear and not shear_strut_capacity: raise MidasError('shear needs shear_strut_capacity from irc_shear_design.')
    return out(irc112.torsion(torque, fck, fyk, [r.model_dump() for r in rectangles or []], box.model_dump() if box else None, edge_to_bar, cot_theta, shear, shear_strut_capacity, axial_stress))
class End(Strict): rotation: Annotated[Optional[float], Field(ge=0, description='Rotation of the end for a unit moment, rad per kNm; 0 = fixed; empty = pinned or free')] = None
@tool('irc_column_slenderness', RO)
def irc_column_slenderness(length: Annotated[float, P('Clear length, m')], area: Annotated[float, P('m2')], inertia: Annotated[float, P('m4 in the direction of bending')], fck: Fck, fyk: Fyk, steel: Annotated[float, Field(ge=0, description='All long bars, mm2')], N: Annotated[float, P('ULS, kN')], braced: bool, bottom: End, top: End, effective_length: Annotated[Optional[float], P('m, if known')] = None, creep_effective: Annotated[float, Field(ge=0, le=5)] = 0, moment_ratio: Annotated[Optional[float], Field(ge=-1, le=1, description='Small / large end moment, braced columns only')] = None, Ecm: Annotated[Optional[float], P('GPa')] = None, effective_depth: Annotated[Optional[float], P('m; gives the second order moment')] = None, section_depth: Annotated[Optional[float], P('m, with steel_radius')] = None, steel_radius: Annotated[Optional[float], P('Radius of gyration of all bars, m, when they lie on all sides')] = None, first_order_moment: NonNeg = 0, curvature_divisor: Annotated[float, Field(ge=8, le=12, description='10 usual, 8 for constant moment')] = 10) -> str:
    """Slender column or pier to IRC:112 chapter 11: effective length from the end stiffness, slenderness and its limit, imperfection, second order moment by nominal curvature, design moment."""
    if steel_radius and not section_depth: raise MidasError('steel_radius needs section_depth.')
    return out(irc112.column(length, area, inertia, Ecm, fck, fyk, steel, N, bottom.rotation, top.rotation, braced, effective_length, creep_effective, moment_ratio, effective_depth, steel_radius, section_depth, first_order_moment, curvature_divisor, .4, True))
@tool('irc_thin_beam_stability', RO)
def irc_thin_beam_stability(length: Annotated[float, P('Between lateral restraints, m')], compression_flange_width: Annotated[float, P('m')], depth: Annotated[float, P('m')], situation: Literal['persistent', 'transient']) -> str:
    """Sideways buckling of slender girders to IRC:112 clause 11.4, such as a precast girder before the slab is cast."""
    return out(irc112.thin_beam(length, compression_flange_width, depth, situation == 'persistent'))
@tool('irc_crack_width', RO)
def irc_crack_width(width: Annotated[float, P('m')], depth: Annotated[float, P('m')], effective_depth: Annotated[float, P('m')], steel: Annotated[float, P('mm2')], fck: Fck, moment: Annotated[float, P('SLS, kNm')], bar: Annotated[float, P('mm')], cover: Annotated[float, P('to the bars, m')], bar_spacing: Annotated[float, P('m')], creep: Annotated[float, Field(ge=0, le=5)] = 0, permanent_share: Annotated[float, Field(ge=0, le=1, description='Permanent moment / moment')] = 1, limit: Annotated[float, P('mm')] = .3, Ecm: Annotated[Optional[float], P('GPa')] = None, fct: Annotated[Optional[float], P('MPa')] = None) -> str:
    """Stresses and crack width of a rectangular section or slab strip to IRC:112 clauses 12.2 and 12.3.4, short and long term, and the steel stress that would just keep the limit."""
    return out(irc112.service(width, depth, effective_depth, steel, fck, moment, creep, permanent_share, bar, cover, bar_spacing, Ecm, fct, limit))
@tool('irc_least_crack_steel', RO)
def irc_least_crack_steel(fck: Fck, width: Annotated[float, P('m')], tension_depth: Annotated[float, P('Height in tension just before cracking, m')], part_depth: Annotated[float, P('Height of the web or flange, m')], steel_stress: Annotated[float, Field(gt=0, le=600, description='MPa allowed right after cracking')], pure_tension: bool = False, mean_stress: Annotated[float, Field(description='MPa, compression +')] = 0, fct: Annotated[Optional[float], P('MPa')] = None) -> str:
    """Least steel for crack control to IRC:112 clause 12.3.3."""
    return out(irc112.least_crack_steel(fck, width, tension_depth, part_depth, steel_stress, pure_tension, mean_stress, fct))
@tool('irc_partial_prestress', RO)
def irc_partial_prestress(width: Annotated[float, P('m')], depth: Annotated[float, P('m')], tendon_depth: Annotated[float, P('m')], tendon_area: Annotated[float, P('mm2')], stress: Annotated[float, P('Effective prestress, MPa')], fck: Fck, moment: Annotated[Optional[float], P('kNm')] = None, Ecm: Annotated[Optional[float], P('GPa')] = None, Ep: Annotated[float, P('MPa')] = 195000, fct: Annotated[float, Field(ge=0, description='MPa, 0 = cracked concrete carries no tension')] = 0) -> str:
    """Rectangular beam with a bonded tendon in service: stresses at transfer, decompression at the tendon, and stresses of the cracked section under a moment, with the rise of the steel stress for the crack check."""
    return out(irc112.partial_prestress(width, depth, tendon_depth, tendon_area, stress, fck, moment, Ecm, Ep, fct))
@tool('irc_end_block', RO)
def irc_end_block(jacking_force: Annotated[float, P('One anchorage, kN')], plate: Annotated[float, P('Side of the bearing plate, m')], block_height: Annotated[float, P('Height that belongs to this anchorage, m')], block_width: Annotated[float, P('m')], fck_transfer: Annotated[float, P('Cube strength at stressing, MPa')], steel_stress: Annotated[float, Field(gt=0, le=435, description='MPa')], bursting_factor: Annotated[Optional[float], Field(gt=0, le=.5, description='Own value in place of Table 13.1')] = None, spalling_factor: Annotated[float, Field(gt=0, le=.1)] = .03, load_factor: Annotated[float, Field(ge=1, le=1.5)] = 1) -> str:
    """Bursting and spalling steel behind a post-tensioning anchorage to IRC:112 clause 13.5 (Table 13.1), with the concrete stress."""
    return out(irc112.end_block(jacking_force, plate, block_height, block_width, fck_transfer, steel_stress, bursting_factor, spalling_factor, load_factor))
@tool('irc_ductile_confinement', RO)
def irc_ductile_confinement(shape: Literal['rectangle', 'circle'], b: Annotated[float, P('Width or diameter, m')], N: Annotated[float, P('Seismic combination, kN')], fck: Fck, fyk: Fyk, long_steel_ratio: Annotated[float, Field(ge=0, le=.06)], cover: Annotated[float, P('to the ties, m')], tie: Annotated[float, P('mm')], spacing: Annotated[float, P('along the pier, m')], h: Annotated[Optional[float], P('m, rectangle')] = None, legs_across_b: Annotated[int, Field(ge=2, le=80, description='Tie legs counted across the width b; they run along h')] = 2, legs_across_h: Annotated[int, Field(ge=2, le=80, description='Counted across h; they run along b')] = 2, hoop_diameter: Annotated[Optional[float], P('m, circle')] = None, long_bar: Annotated[Optional[float], P('mm')] = None) -> str:
    """Ties or hoops in the plastic hinge of a pier to IRC:112 clause 17.2.1: confinement given and needed, spacing."""
    if shape == 'rectangle' and not h: raise MidasError('A rectangle needs h.')
    return out(irc112.confinement(shape, b, h, N, fck, fyk, long_steel_ratio, cover, tie, spacing, legs_across_b, legs_across_h, hoop_diameter, long_bar))
@tool('irc_anchorage_lap', RO)
def irc_anchorage_lap(fck: Fck, fyk: Fyk, bar: Annotated[float, Field(ge=6, le=40, description='mm')], good_bond: bool = True, steel_needed_over_given: Annotated[float, Field(gt=0, le=1)] = 1, bent: bool = False, compression: bool = False, lapped_percent: Annotated[float, Field(ge=0, le=100, description='Bars lapped at one place')] = 50, epoxy_coated: bool = False) -> str:
    """Bond stress, anchorage length and lap length of ribbed bars to IRC:112 clause 15.2."""
    return out(irc112.anchorage(fck, fyk, bar, good_bond, steel_needed_over_given, bent, compression, lapped_percent, epoxy_coated))

# ------------------------------------------------------------------ IRC:6
Vehicle = Literal['Class A', 'Class B', 'Class 70R wheeled', 'Class 70R tracked', 'SV 385 t']
class LaneLoad(Strict): vehicle: Vehicle; lanes: Annotated[int, Field(ge=1, le=6)] = 1
class Combo(Strict): name: Annotated[str, Field(min_length=1, max_length=40)]; loads: Annotated[list[LaneLoad], Field(min_length=1, max_length=4)]
class Section(Strict): x: Annotated[float, Field(ge=0, description='m from the first support')]; of: Annotated[list[Literal['moment', 'shear', 'reaction']], Field(min_length=1, max_length=3, description='reaction only at a support')]
@tool('irc_live_load_effects', RO)
def irc_live_load_effects(spans: Annotated[list[Pos], Field(min_length=1, max_length=12, description='m')], sections: Annotated[list[Section], Field(min_length=1, max_length=40)], combinations: Annotated[list[Combo], Field(min_length=1, max_length=20)], overhang: Annotated[float, Field(ge=0, le=5, description='Deck beyond the end bearings, m')] = 0, steel_bridge: bool = False, impact_span: Annotated[Optional[float], P('m; empty = smallest span')] = None, trains: Annotated[int, Field(ge=1, le=3, description='Vehicles one behind the other in a lane')] = 1, train_gap: Annotated[Optional[float], P('Last to first axle, m; empty = 20 for Class A, 30 for 70R')] = None, one_way: Annotated[bool, Field(description='Vehicles run only in the direction of x')] = False, lane_reduction: bool = True) -> str:
    """Moments, shears and reactions of IRC live load on simple and continuous beams by influence lines, with impact and lane reduction. Use it as an independent check of the moving load results of MIDAS."""
    B = [0.0]
    for s in spans: B.append(B[-1]+s)
    for s in sections:
        if 'reaction' in s.of and min(abs(s.x-b) for b in B) > 1e-6: raise MidasError('A reaction is only at a support: x = %s m' % ', '.join('%g' % b for b in B))
    return out(irc6.live_effects(spans, overhang, [s.model_dump() for s in sections], [(c.name, [(l.vehicle, l.lanes) for l in c.loads]) for c in combinations], steel_bridge, impact_span, trains, train_gap, one_way, lane_reduction))
@tool('irc_load_factors', RO)
def irc_load_factors(span: Annotated[float, P('Loaded length for the impact, m')], steel_bridge: bool = False, carriageway: Annotated[Optional[float], P('m; gives lanes and reduction')] = None, footway_width: Annotated[Optional[float], Field(gt=0, le=10, description='m; gives the footway load')] = None) -> str:
    """Impact, congestion, design lanes, lane reduction and footway load of IRC:6 for one span."""
    return out(irc6.factors(span, steel_bridge, carriageway, footway_width))
class SimpleSpan(Strict): dead_at_free_end: Annotated[float, P('kN')]; live_at_free_end: Annotated[float, Field(ge=0, description='kN')]
class PierLoads(Strict): Fh_left: NonNeg; Fh_right: NonNeg; near_max: Annotated[float, P('Dead + live on the free bearings of the left span on this pier, kN')]; near_min: Pos; far_max: Annotated[float, P('Dead + live on the free bearings at the other end of the right span, kN')]; far_min: Pos
class ContinuousLoads(Strict): left: Annotated[float, P('Dead + live on all free bearings left of the fixed one, kN')]; right: Pos; sharing: Annotated[int, Field(ge=0, le=20, description='Other supports that share the force')] = 0
class Elastomeric(Strict): shear_rating: Annotated[float, P('kN/m of all bearings of one end')]; movement: Annotated[float, Field(ge=0, description='m')]
@tool('irc_bearing_force', RO)
def irc_bearing_force(horizontal_force: Annotated[float, Field(ge=0, description='Braking or seismic force on the deck, kN')], simple: Optional[SimpleSpan] = None, pier: Annotated[Optional[PierLoads], Field(description='Pier with fixed bearings of the right and free bearings of the left span')] = None, continuous: Optional[ContinuousLoads] = None, elastomeric: Optional[Elastomeric] = None, friction_adding: Annotated[float, Field(ge=0, le=.6)] = .05, friction_relieving: Annotated[float, Field(ge=0, le=.6)] = .03) -> str:
    """Longitudinal force on fixed and free bearings, on a pier between two spans, in a continuous bridge or on elastomeric bearings to IRC:6 clause 211.5. Give exactly one arrangement."""
    g = [(k, v) for k, v in (('simple', simple), ('pier', pier), ('continuous', continuous), ('elastomeric', elastomeric)) if v]
    if len(g) != 1: raise MidasError('Give exactly one of simple, pier, continuous, elastomeric.')
    k, v = g[0]; a = {'simple': lambda: dict(Rg=v.dead_at_free_end, Rq=v.live_at_free_end), 'pier': lambda: dict(Fh_left=v.Fh_left, Fh_right=v.Fh_right, R_near_max=v.near_max, R_near_min=v.near_min, R_far_max=v.far_max, R_far_min=v.far_min), 'continuous': lambda: dict(R_left=v.left, R_right=v.right, others=v.sharing), 'elastomeric': lambda: v.model_dump()}[k]()
    return out(irc6.bearing_forces(k, horizontal_force, a, friction_adding, friction_relieving))
class WaterPart(Strict):
    name: str; top: Annotated[float, Field(description='Level, m')]; bottom: float; width: Annotated[float, P('Seen along the pier, m')]; length: Annotated[Optional[float], P('Seen across the pier, m')] = None; shape: Shape_ = 'square'; K: Annotated[Optional[float], Field(gt=0, le=2, description='Own shape factor, 1.25 for a pile group')] = None; K_across: Annotated[Optional[float], Field(gt=0, le=2)] = None
    @model_validator(mode='after')
    def ok(self):
        if self.top <= self.bottom: raise ValueError('top must be above bottom')
        return self
@tool('irc_water_current', RO)
def irc_water_current(velocity: Annotated[float, P('Mean velocity, m/s')], flood_level: float, scour_level: float, parts: Annotated[list[WaterPart], Field(min_length=1, max_length=10, description='Pier, cap, well, piles')], skew: Annotated[float, Field(ge=0, le=60, description='Current to the pier, degrees')] = 0, extra_angle: Annotated[float, Field(ge=0, le=30)] = 20) -> str:
    """Water current forces and moments on pier, cap, well or piles to IRC:6 clause 210, with the current turned 20 degrees either way."""
    return out(irc6.water(velocity, flood_level, scour_level, [{'name': p.name, 'top': p.top, 'bottom': p.bottom, 'width': p.width, 'length': p.length or p.width, 'shape': p.shape, 'K': p.K, 'K_normal': p.K_across} for p in parts], skew, extra_angle))
@tool('irc_centrifugal_force', RO)
def irc_centrifugal_force(live_load: Annotated[float, P('kN on the span, without impact')], speed: Annotated[float, P('km/h')], radius: Annotated[float, P('m')], road_above_level: Annotated[float, Field(ge=0, description='Height of the road above the level of interest, m')] = 0) -> str:
    """Centrifugal force of vehicles on a curved bridge, IRC:6 clause 212."""
    return out(irc6.centrifugal(live_load, speed, radius, road_above_level))
@tool('irc_buoyancy', RO)
def irc_buoyancy(weight: Annotated[float, P('kN')], area: Annotated[float, P('m2')], water_head: Annotated[float, P('m above the base')], share: Annotated[float, Field(gt=0, le=1, description='1 full; 0.15 pore pressure')] = 1, weight_factor: Annotated[float, Field(gt=0, le=1)] = .9) -> str:
    """Uplift by water and safety against floating, IRC:6 clause 213, such as an underpass or a tank."""
    return out(irc6.buoyancy(weight, area, water_head, share, weight_factor))
@tool('irc_vehicle_collision', RO)
def irc_vehicle_collision(speed: Annotated[float, P('km/h')], protected: Annotated[bool, Field(description='Behind a crash barrier')], foot_bridge: bool = False) -> str:
    """Collision of a vehicle with a pier or bridge support, IRC:6 clause 221."""
    return out(irc6.collision(speed, protected, foot_bridge))
@tool('irc_barge_impact', RO)
def irc_barge_impact(displacement: Annotated[float, P('Loaded or empty mass, t')], speed: Annotated[float, P('m/s')], hydrodynamic_factor: Annotated[float, Field(ge=1.05, le=1.25, description='1.05 clearance over half the draft, 1.25 under a tenth')] = 1.05, contact_height: Annotated[Optional[float], P('m; gives force per metre')] = None) -> str:
    """Barge impact on a pier in a waterway, IRC:6 clause 219: energy, damage length, force."""
    return out(irc6.barge(displacement, speed, hydrodynamic_factor, contact_height))
@tool('irc_snow_load', RO)
def irc_snow_load(span: Annotated[float, P('m')], width: Annotated[float, P('m')], depths: Annotated[list[Pos], Field(min_length=1, max_length=5, description='m')] = [.25, .5], density: Annotated[float, P('kN/m3; 500 kg/m3 in the hills')] = 5) -> str:
    """Snow load on a simple span with the live load that goes with it, IRC:6 clause 220."""
    return out(irc6.snow(span, density, depths, width, None))
@tool('irc_railing_load', RO)
def irc_railing_load(post_spacing: Annotated[float, P('m')], post_height: Annotated[float, P('m')], load: Annotated[float, P('kN/m')] = 1.5) -> str:
    """Forces in the rail and posts of a pedestrian railing, IRC:6 clause 206.5."""
    return out(irc6.railing(load, post_spacing, post_height))
class Quake(Strict): Ah: Annotated[float, Field(gt=0, le=.4, description='Z/2 by clause 214.1.2')]; Av: Annotated[float, Field(ge=0, le=.3)] = 0; submerged_weight: Annotated[Optional[float], P('Buoyant unit weight, kN/m3: adds the submerged case')] = None; saturated_density: Annotated[float, Field(gt=1, le=3, description='g/cm3')] = 2.0; water_depth: Annotated[Optional[float], P('Water above the base, m: partly submerged fill')] = None
@tool('irc_earth_pressure', RO)
def irc_earth_pressure(phi: Annotated[float, Field(gt=0, lt=60, description='degrees')], unit_weight: Annotated[float, P('kN/m3')], height: Annotated[float, P('m')], wall_friction: Annotated[Optional[float], Field(ge=0, le=22.5, description='Empty = 2/3 phi, at most 22.5')] = None, wall_lean: Annotated[float, Field(ge=-20, le=30, description='Back of the wall from the vertical, degrees')] = 0, fill_slope: Annotated[float, Field(ge=-30, le=45)] = 0, surcharge_height: Annotated[float, Field(ge=0, le=3, description='Live load as fill, m; 1.2 in IRC:6')] = 0, surcharge: Annotated[float, Field(ge=0, description='kN/m2')] = 0, cohesion: Annotated[float, Field(ge=0, description='kN/m2')] = 0, at_rest: bool = False, passive: bool = False, earthquake: Optional[Quake] = None) -> str:
    """Earth pressure on abutments, walls, box sides and wells to IRC:6 clause 214: active, passive, at rest, live load surcharge, cohesion, earthquake (Mononobe-Okabe) for dry, submerged and partly submerged fill, with points of application."""
    q = earthquake; return out(irc6.earth(phi, unit_weight, height, wall_friction, wall_lean, fill_slope, surcharge_height, cohesion, surcharge, q and q.submerged_weight, q and q.water_depth, at_rest, passive, q.Ah if q else 0, q.Av if q else 0, q.saturated_density if q else 2.0))
@tool('irc_bridge_temperature', RO)
def irc_bridge_temperature(shade_max: Annotated[float, Field(ge=-20, le=60, description='Highest shade air temperature of the place, C')], shade_min: Annotated[float, Field(ge=-60, le=40)], metal: bool = False, snowbound: bool = False) -> str:
    """Range of bridge temperature for movements and restraint, IRC:6 clause 215.2 (Amendment 6)."""
    if shade_max <= shade_min: raise MidasError('shade_max must be above shade_min.')
    return out(irc6.effective_temperature(shade_max, shade_min, metal, snowbound))
class Strip(Strict): top: Annotated[float, Field(ge=0, description='Depth from the top, m')]; bottom: Annotated[float, P('m')]; width: Annotated[float, P('m')]
@tool('irc_temperature_stress', RO)
def irc_temperature_stress(strips: Annotated[list[Strip], Field(min_length=1, max_length=60, description='Section as strips from top to bottom without gaps')], E: Annotated[float, P('MPa')] = 33000, alpha: Annotated[float, P('per C')] = 12e-6, spans: Annotated[int, Field(ge=1, le=12, description='Equal spans; 2 or more adds the stress at the inner support')] = 1, slab_of_steel_composite: Annotated[Optional[float], Field(ge=.2, le=.3, description='Slab thickness, m, for Fig. 15b')] = None, surfacing: Annotated[float, Field(ge=0, le=.2, description='Thickness of the wearing coat, m (Tables 15A to 15C)')] = .05, steel_deck: Annotated[Optional[Literal['steel_box', 'steel_i']], Field(description='Steel deck plate, Fig. 15c')] = None, before_amendment_6: Annotated[bool, Field(description='Old Fig. 17a, only to repeat a design made before May 2021')] = False, depths: Annotated[list[NonNeg], Field(max_length=30, description='Where stresses are wanted, m')] = []) -> str:
    """Self-balancing and continuity stresses of the temperature gradient, heating and cooling, for any section, IRC:6 clause 215.3. Checks the beam section temperature results of MIDAS."""
    S = sorted((s.top, s.bottom, s.width) for s in strips)
    if S[0][0] or any(abs(a[1]-b[0]) > 1e-9 for a, b in zip(S, S[1:])) or any(b <= a for a, b, _ in S): raise MidasError('The strips must follow each other from depth 0 without gaps.')
    return out(irc6.gradient(S, E*1e3, alpha, spans, slab_of_steel_composite, depths, None, surfacing, steel_deck, before_amendment_6))
class PierWind(Strict): area: Annotated[float, P('m2 seen across')]; drag: Annotated[float, Field(gt=0, le=3, description='Table 10; in service for height / breadth = 40')]; height: Annotated[Optional[float], P('Top of this part above the ground, m; empty = that of the deck')] = None
@tool('irc_wind_force', RO)
def irc_wind_force(basic_speed: Annotated[float, Field(ge=33, le=60, description='m/s')], terrain: Annotated[Literal['TC1', 'TC2', 'TC3', 'TC4', 'plain', 'with_obstructions'], Field(description=irc6.WL.TERRAIN_TEXT)], height: Annotated[float, P('Top of the deck above the lowest ground or water, m (old rule: middle of the deck)')], deck_width: Annotated[float, P('m')], solid_depth: Annotated[float, P('m')], length: Annotated[float, P('m')], drag: Annotated[Literal['slab', 'single_beam_or_box', 'beams_or_boxes', 'single_plate_girder', 'plate_girders'] | float, Field(description='Kind of deck, or the drag factor itself')], clear_gap: Annotated[Optional[float], Field(ge=0, description='Between beams or boxes, m')] = None, girder_spacing: Annotated[Optional[float], P('m')] = None, live_load_height: Annotated[Optional[float], P('Top of the live load above ground, m (3 m above the road): adds the case with live load')] = None, parapet_height: Annotated[float, Field(ge=0, le=3, description='Solid part that hides the live load, m')] = 0, gust: Annotated[float, Field(ge=1, le=3, description='Old rule only')] = 2, pier: Optional[PierWind] = None,
                   span: Annotated[Optional[float], P('Between supports, m; empty = length')] = None, pier_height: Annotated[Optional[float], P('m; empty = height')] = None, return_period: Annotated[Optional[Literal[5, 10, 25, 50, 100]], Field(description='Years; empty = 100, before the deck is cast 10')] = None, hills: bool = False, place: Literal['inland', 'cyclone_coast', 'offshore'] = 'inland', wind_angle: Annotated[Optional[float], Field(ge=0, le=60, description='Degrees from square to the bridge, for spans above 40 m or piers above 20 m')] = None, truss: bool = False, before_deck: Annotated[bool, Field(description='Bare girders during erection')] = False, girder: Literal['concrete_i', 'box', 'rolled_i', 'round', 'plate'] = 'concrete_i', number_of_girders: Annotated[int, Field(ge=1, le=20)] = 3, face_angle: Annotated[float, Field(ge=0, le=60)] = 0, camber: Annotated[float, Field(ge=0, le=10)] = 0, foot_bridge: bool = False) -> str:
    """Wind forces on a deck and pier by hand to IRC:6 clause 209, as replaced by Amendment 10 from 1 October 2026 (terrain TC1 to TC4), or the old Table 12: across, along and vertical, without and with live load. midas_wind_load puts them into the model."""
    pr = pier.model_dump() if pier else None
    if terrain in irc6.WL.OLD: return out(irc6.wind(basic_speed, terrain, height, deck_width, solid_depth, length, drag, clear_gap, girder_spacing, live_load_height, parapet_height, gust, pr))
    return out(irc6.wind_new(basic_speed, terrain, height, deck_width, solid_depth, length, drag, clear_gap, girder_spacing, live_load_height, parapet_height, pr, span, pier_height, return_period, hills, place, wind_angle, truss, before_deck, girder, number_of_girders, face_angle, camber, foot_bridge))
Value = float | tuple[float, float]
class Effects(Strict):
    dead: Annotated[Optional[float], Field(description='Dead load + SIDL without surfacing')] = None; surfacing: Optional[float] = None; earth: Optional[float] = None; prestress: Optional[float] = None; other: Annotated[Optional[float], Field(description='Creep, shrinkage, settlement, water: factor 1')] = None
    live: Annotated[Optional[Value], Field(description='One value or (max, min), with impact')] = None; special: Annotated[Optional[Value], Field(description='Special vehicle')] = None; wind: Annotated[Optional[Value], Field(description='With live load')] = None; wind_no_live: Annotated[Optional[Value], Field(description='Full wind without live load')] = None; thermal: Optional[Value] = None; surcharge: Optional[Value] = None; quake: Optional[Value] = None; accident: Annotated[Optional[Value], Field(description='Vehicle collision, barge impact or floating bodies')] = None; construction_dead: Annotated[Optional[float], Field(description='Launching girder, formwork, temporary prestressing frame')] = None; construction_live: Annotated[Optional[Value], Field(description='0.5 kN/m2 and equipment with 10 % (cl. 218)')] = None
@tool('irc_combine_effects', RO)
def irc_combine_effects(effects: Annotated[Effects, Field(description='One force or stress at one place, any unit')], limits: Annotated[list[Literal['strength', 'seismic', 'rare', 'frequent', 'quasi_permanent', 'foundation_1', 'foundation_2', 'accidental', 'construction', 'construction_rare', 'construction_seismic']], Field(min_length=1, max_length=11)] = ['strength', 'rare', 'frequent', 'quasi_permanent'], wind_with_temperature: bool = False) -> str:
    """All combinations of IRC:6 Annex B (Tables B.2 to B.4) for one known effect, such as the moment at midspan, with the greatest and least total. Checks midas_irc_combinations by hand."""
    e = {k: v for k, v in effects.model_dump().items() if v is not None}; e = {k: (max(v), min(v)) if isinstance(v, (list, tuple)) else v for k, v in e.items()}
    for k in ('live', 'special', 'wind', 'wind_no_live', 'thermal', 'surcharge', 'quake', 'accident', 'construction_live'):
        if k in e and not isinstance(e[k], tuple): e[k] = (max(e[k], 0.0), min(e[k], 0.0))
    return out(irc6.combinations(e, limits, wind_with_temperature))
class Item(Strict): name: str; group: Literal['dead', 'surfacing', 'earth', 'counterweight', 'counterweight_uncertain', 'live', 'special', 'thermal', 'wind', 'surcharge', 'water']; overturning: Annotated[float, Field(ge=0, description='kNm, or kN for sliding')] = 0; restoring: Annotated[float, Field(ge=0)] = 0
@tool('irc_equilibrium_check', RO)
def irc_equilibrium_check(items: Annotated[list[Item], Field(min_length=2, max_length=60)], sliding: bool = False) -> str:
    """Overturning, uplift or sliding of a whole structure to IRC:6 Table B.1 (basic combination), such as a curved box girder on single bearings or a deck during launching."""
    return out(irc6.equilibrium([i.model_dump() for i in items], sliding))

@tool('irc_verification', RO)
def irc_verification(topic: Annotated[Optional[str], Field(description='Part of a tool name or title, such as shear; empty = all')] = None) -> str:
    """Runs this server's calculation tools again on worked examples of the IRC:112 handbook (IRC:SP:105-2015) and the IRC:6 commentary (IAStructE) and on closed formulas, and lists book value, own value and difference. Run it after an update or when the user asks how far the numbers can be trusted."""
    import verify
    return out(verify.summary(topic))
