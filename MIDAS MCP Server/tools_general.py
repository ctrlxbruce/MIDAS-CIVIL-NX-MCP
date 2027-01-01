"""Tools for every kind of structure: buildings, sheds, culverts, tanks, cable-stayed bridges, free frames, and work on any model. All of them only make a preview; midas_apply_plan writes it."""
import anymodel as A, general as G, bridge
from core import *
from tools_model import plan
Group = Annotated[str, Field(min_length=1, max_length=20)]

@tool('midas_building_generator', ADD)
def midas_building_generator(building: G.Building) -> str:
    """Building or other storeyed frame (RC, steel, plant structure) from one input: bays, storeys, columns that may change with height, beams both ways, slabs as plates or as load on the beams, shear walls, bracing, rigid floors, floor loads and masonry loads with totals, self weight. Loads and sizes must come from the user. Returns a preview with a plan number."""
    return plan('Building '+building.name, lambda p: G.building(p, building))

@tool('midas_shed_generator', ADD)
def midas_shed_generator(shed: G.Shed) -> str:
    """Industrial shed or warehouse: gable portal frames, ties, purlins, X bracing, roof dead and live load, wind cases from given pressures. Returns a preview with a plan number."""
    return plan('Shed '+shed.name, lambda p: G.shed(p, shed))

@tool('midas_culvert_generator', ADD)
def midas_culvert_generator(culvert: G.Culvert) -> str:
    """RC box culvert or underpass with one or more cells as a 1 m frame on soil springs: self weight, fill, wearing coat, live load on top, earth pressure left and right, traffic surcharge, water inside. Returns a preview with a plan number."""
    return plan('Culvert '+culvert.name, lambda p: G.culvert(p, culvert))

@tool('midas_tank_generator', ADD)
def midas_tank_generator(tank: G.Tank) -> str:
    """Water tank, basin, sump or silo of plates, rectangular or circular, with base, walls, roof, soil springs or supports, liquid pressure and earth outside. Gives the hoop force by hand for circular tanks. Returns a preview with a plan number."""
    return plan('Tank '+tank.name, lambda p: G.tank(p, tank))

@tool('midas_cable_stayed_generator', ADD)
def midas_cable_stayed_generator(bridge_input: G.CableStayed) -> str:
    """Cable-stayed bridge with one or two pylons and two cable planes (fan, semi-fan, harp): edge girders, cross beams, H pylons, cables, supports, deck dead load on the cross beams and a first guess of the cable tensions; the answer names the groups for the load tools. For a start only: final tensions, sag and stages are found in MIDAS. Returns a preview with a plan number."""
    return plan('Cable-stayed '+bridge_input.name, lambda p: G.cable_stayed(p, bridge_input))

@tool('midas_draw_structure', ADD)
def midas_draw_structure(structure: G.Free) -> str:
    """Any structure from named points: beams, trusses, tension-only or compression-only members, plates, supports. For towers, gantries, trestles, portals, machine frames and everything without an own generator. Uses nodes that are in the model at the same place. Returns a preview with a plan number."""
    return plan('Structure', lambda p: G.free(p, structure))

@tool('midas_copy_elements', ADD)
def midas_copy_elements(elements: A.Nums, move: A.Move, group: Annotated[str, Field(min_length=1, max_length=16, description='Structure group of the copies')], times: Annotated[int, Field(ge=1, le=100)] = 1, with_supports: bool = False, with_loads: Annotated[bool, Field(description='Nodal, beam and plate loads; only for straight moves')] = False) -> str:
    """Copies elements by a straight move, a turn about a vertical axis or a mirror, once or many times, and joins them with nodes at the same place. Returns a preview with a plan number."""
    def go(p): p.unit(); A.duplicate(p, A.numbers(p, elements), move, times, group, with_supports, with_loads)
    return plan('Copy to '+group, go)

@tool('midas_extrude', ADD)
def midas_extrude(what: Literal['nodes_to_beams', 'lines_to_plates', 'plates_to_solids'], numbers: A.Nums, by: Annotated[A.Vec, Field(description='One step, m')], steps: Annotated[int, Field(ge=1, le=500)], group: Group, material: Annotated[Any, Field(description='Name in the model, or a material as in midas_material_library')], section: Annotated[Any, Field(description='nodes_to_beams: name in the model, or a section as in midas_section_generator')] = None, thickness: Annotated[Optional[float], Field(gt=0, le=20, description='lines_to_plates, m')] = None, angle: float = 0) -> str:
    """Pulls nodes to beams, lines to plates, or plates to solid elements. Returns a preview with a plan number."""
    from pydantic import TypeAdapter
    s = section if section is None or isinstance(section, str) else TypeAdapter(bridge.Section).validate_python(section); m = material if isinstance(material, str) else bridge.Material.model_validate(material)
    return plan('Extrude '+group, lambda p: A.extrude(p, what, numbers, by, steps, group, m, s, thickness, angle))

@tool('midas_divide_beams', ADD)
def midas_divide_beams(elements: A.Nums, pieces: Annotated[int, Field(ge=2, le=100)]) -> str:
    """Divides beams into equal pieces and shares their loads, temperature, stiffness factors and groups among the pieces, with a preview. Refuses what it cannot share (tendons, releases, tapered sections). Returns a preview with a plan number."""
    return plan('Divide beams', lambda p: A.divide(p, elements, pieces))

@tool('midas_boundary', ADD)
def midas_boundary(group: Annotated[str, Field(min_length=1, max_length=20, description='Boundary group')], supports: Annotated[list[A.Hold], Field(max_length=100)] = [], springs: Annotated[list[A.Spring], Field(max_length=200)] = [], soil: Annotated[list[A.Soil], Field(max_length=50, description='Soil springs under plates or beams, by the area of each node')] = [], links: Annotated[list[A.Link], Field(max_length=2000)] = [], rigid_links: Annotated[list[A.Rigid], Field(max_length=500)] = [], releases: Annotated[list[A.Release], Field(max_length=100)] = []) -> str:
    """Supports, point springs, soil springs, elastic links, rigid links and beam end releases on any model. Returns a preview with a plan number; run midas_preflight afterwards."""
    return plan('Boundary '+group, lambda p: A.boundaries(p, group, supports, springs, soil, links, rigid_links, releases))

@tool('midas_general_load', ADD)
def midas_general_load(case: G.Case, type: G.Kind, loads: Annotated[list[A.AnyLoad], Field(min_length=1, max_length=200)], group: Annotated[Optional[str], Field(max_length=20, description='Load group; empty = name of the case')] = None, before_composite: Annotated[bool, Field(description='Composite sections in a model without stages: the girder alone carries this case')] = False) -> str:
    """Loads on any structure in one load case: nodal, line loads (even, changing along a line, points), plate pressure, liquid or earth pressure, floor loads on beams, wheel patches on plates, support displacement, pretension, self weight. Gives the total in X, Y, Z to compare with the reactions. Returns a preview with a plan number."""
    return plan('Load '+case, lambda p: A.general_loads(p, case, type, group, loads, before_composite))

@tool('midas_building_seismic', ADD)
def midas_building_seismic(earthquake: A.Quake) -> str:
    """Static earthquake load on a building to IS 1893 (Part 1):2016: seismic weight of every floor from the loads of the model, period, Ah with the least value, base shear, floor forces, 5 % eccentricity. For bridges use midas_seismic_load. Returns a preview with a plan number."""
    return plan('Earthquake on building', lambda p: A.quake(p, earthquake))

@tool('midas_building_wind', ADD)
def midas_building_wind(wind: A.Wind) -> str:
    """Wind load on a building to IS 875 (Part 3):2015 with a force coefficient from the user: k2 by height, design pressure, force on every floor. For bridges use midas_wind_load. Returns a preview with a plan number."""
    return plan('Wind on building', lambda p: A.windload(p, wind))

@tool('midas_storey_drift', RO)
def midas_storey_drift(cases: Annotated[list[str], Field(min_length=1, max_length=20, description='With type, such as "EQ X+(ST)"')], limit: Annotated[float, Field(gt=0, le=.05, description='Allowed drift / storey height: 0.004 for earthquake (IS 1893), 0.002 for wind')], levels: Annotated[Optional[list[float]], Field(description='Global Z of the floors, m; empty = floors rigid in plan')] = None, base: Optional[float] = None) -> str:
    """Storey drift, top movement and twisting of a building after the analysis, against a limit."""
    return out(A.drift(midas, cases, levels, base, limit))

@tool('midas_railway_load', ADD)
def midas_railway_load(rail: A.Rail) -> str:
    """Moving loads of Indian railway bridges: tracks as lanes, trains of the IRS Bridge Rules (25t Loading-2008, DFC, Modified B.G., metre gauge), dynamic augment, one case for each loading. Returns a preview with a plan number. For roads use midas_moving_load."""
    return plan('Railway load', lambda p: A.rail(p, rail))

@tool('midas_dynamic_load', ADD)
def midas_dynamic_load(signals: Annotated[list[A.Signal], Field(min_length=1, max_length=50)], cases: Annotated[list[A.DynCase], Field(min_length=1, max_length=20)], forces: Annotated[list[A.DynForce], Field(min_length=1, max_length=500)], modes: Annotated[Optional[int], Field(ge=1, le=500, description='Number of modes, when the eigenvalue settings are not in the model')] = None, mass_cases: Annotated[Optional[dict[str, float]], Field(description='Load cases that become mass, with factor')] = None) -> str:
    """Forces that change with time, without earthquake: machines (sine), blast, impact, people. As nodal forces, or a static load case that follows a signal. For ground motion use midas_time_history. Returns a preview with a plan number."""
    return plan('Dynamic load', lambda p: A.dynamic(p, signals, cases, forces, modes, mass_cases))
