"""Tools for the rarer tables and shapes. All of them only make a preview; midas_apply_plan writes it."""
import more as M
import analysis, anymodel as A, bridge
from typing import Union
from core import *
from tools_model import plan
Group = Annotated[str, Field(min_length=1, max_length=20)]; Mat = Union[bridge.Material, str, int]

@tool('midas_force_deformation_function', ADD)
def midas_force_deformation_function(name: Group, kind: Literal['force', 'moment'], points: Annotated[list[tuple[float, float]], Field(min_length=2, max_length=200, description='[displacement m, force kN] or [rotation rad, moment kNm], rising')], symmetric: Annotated[bool, Field(description='true: the points from [0, 0] on count for both directions')] = True) -> str:
    """Force-deformation (or moment-rotation) function for nonlinear elastic links: gaps, stoppers, sliding or yielding bearings, soil. Put it on a link with midas_boundary (kind force_deformation). Returns a preview with a plan number."""
    return plan('Function '+name, lambda p: M.force_function(p, name, kind, symmetric, points))

@tool('midas_stage_age_and_creep', ADD)
def midas_stage_age_and_creep(ages: Annotated[list[M.Age], Field(max_length=200, description='Elements that become older in the stage of the load group (time load)')] = [], creep: Annotated[list[M.Creep], Field(max_length=200, description='Own creep coefficient of elements')] = []) -> str:
    """Construction stage data of single elements: extra age in days (time load, for parts of different age) and an own creep coefficient. Each works through a load group that a stage switches on. Returns a preview with a plan number."""
    return plan('Stage age and creep', lambda p: M.stage_time(p, ages, creep))

@tool('midas_stage_camber', ADD)
def midas_stage_camber(values: Annotated[list[M.NodeCamber], Field(max_length=5000)] = [], parabola: Annotated[Optional[M.Arch], Field(description='Instead of values: a parabola over one line of nodes')] = None) -> str:
    """User camber of nodes for the camber output of a construction stage analysis: single values or a parabola along a girder. Returns a preview with a plan number."""
    return plan('Camber', lambda p: M.camber(p, values, parabola))

@tool('midas_pipe_cooling', ADD)
def midas_pipe_cooling(pipes: Annotated[list[M.Cooling], Field(min_length=1, max_length=200)]) -> str:
    """Cooling pipes in mass concrete for a heat of hydration model: pipe path through mesh nodes, water, flow, from which stage to which. Needs the solids and stages of midas_hydration_heat first. Returns a preview with a plan number."""
    return plan('Pipe cooling', lambda p: M.pipe_cooling(p, pipes))

@tool('midas_heat_graph', ADD)
def midas_heat_graph(places: A.Nums, stresses: Annotated[list[Literal['x', 'y', 'z', 'largest', 'P1', 'P2', 'P3']], Field(min_length=1, max_length=7)] = ['largest'], elements: Annotated[bool, Field(description='places are elements, not nodes')] = False) -> str:
    """Defines the graphs of temperature and stress over time at nodes or solid elements of a heat of hydration model. Returns a preview with a plan number."""
    return plan('Heat graphs', lambda p: M.heat_graph(p, places, list(dict.fromkeys(stresses)), elements))

@tool('midas_nodal_mass', ADD)
def midas_nodal_mass(masses: Annotated[list[M.Mass], Field(min_length=1, max_length=500)], add_to_existing: bool = False) -> str:
    """Lumped masses at nodes for eigenvalue, response spectrum and time history analysis, in tonnes. Loads become mass with midas_eigenvalue instead. Returns a preview with a plan number."""
    return plan('Nodal masses', lambda p: M.nodal_mass(p, masses, add_to_existing))

@tool('midas_notional_size', ADD)
def midas_notional_size(parts: Annotated[list[M.Notional], Field(min_length=1, max_length=500)]) -> str:
    """Notional size (2 Ac/u) or volume-surface ratio of single elements for creep and shrinkage. Without a value it is calculated from the outline of the section or the plate thickness. Returns a preview with a plan number."""
    return plan('Notional size', lambda p: M.notional(p, parts))

@tool('midas_node_local_axis', ADD)
def midas_node_local_axis(axes: Annotated[list[M.Axes], Field(min_length=1, max_length=500)]) -> str:
    """Local axes of nodes, for skew or curved supports and inclined rollers: by heading, along an element, by angles, or by two directions. Supports and springs of the node then act in these axes. Returns a preview with a plan number."""
    return plan('Node axes', lambda p: M.node_axes(p, axes))

@tool('midas_part_temperature', ADD)
def midas_part_temperature(temperatures: Annotated[list[M.Warmth], Field(min_length=1, max_length=500)]) -> str:
    """Temperature of single elements or nodes as a load, such as warm cables against a cold deck. For the whole model or gradients of the code use midas_temperature_load. Returns a preview with a plan number."""
    return plan('Temperature of parts', lambda p: M.warmth(p, temperatures))

@tool('midas_support_excitation', ADD)
def midas_support_excitation(motions: Annotated[list[M.Excite], Field(min_length=1, max_length=500)], records: Annotated[list[analysis.Record], Field(max_length=30, description='Empty: the records are in the model already')] = [], cases: Annotated[list[A.DynCase], Field(max_length=10, description='New time history cases; empty: they are in the model')] = [], wave: Annotated[Optional[M.Wave], Field(description='Travelling wave: the delay of each support follows from its place')] = None, modes: Annotated[Optional[int], Field(ge=1, le=500)] = None, mass_cases: Annotated[Optional[dict[str, float]], Field(description='Load cases that become mass, with factor')] = None) -> str:
    """Time history analysis with a different ground motion at each support (long bridges): own record, factor and delay per support, or a wave that travels along the bridge. For the same motion everywhere use midas_time_history. Returns a preview with a plan number."""
    return plan('Support excitation', lambda p: M.support_motion(p, records, cases, motions, wave, modes, mass_cases))

@tool('midas_solid_loft', ADD)
def midas_solid_loft(group: Group, material: Mat, faces: Annotated[list[Annotated[list[A.Vec], Field(min_length=3, max_length=12)]], Field(min_length=2, max_length=50, description='Faces one after the other, each a list of corner points in m; same number and order of corners')], across: Annotated[int, Field(ge=1, le=60, description='Elements along each side (four corners) or half side')] = 4, along: Annotated[list[Annotated[int, Field(ge=1, le=200)]], Field(min_length=1, max_length=49, description='Elements between two faces: one number, or one per part')] = [4], smooth: Annotated[bool, Field(description='Smooth curve through the faces instead of straight parts')] = False) -> str:
    """Solid body of 8 node elements through two or more faces: tapered pier, pier cap, wedge, anchor block, curved block. Gives the volume. Returns a preview with a plan number."""
    return plan('Solid '+group, lambda p: M.loft_solid(p, faces, across, along, smooth, material, group))

@tool('midas_import_mesh', ADD)
def midas_import_mesh(path: Annotated[str, Field(description='Full path of a .msh file of Gmsh, text, version 2.2 or 4.1')], group: Group, material: Mat, what: Literal['solids', 'plates'] = 'solids', thickness: Annotated[Optional[float], Field(gt=0, le=10, description='Plates only, m')] = None, scale: Annotated[float, Field(gt=0, le=1000, description='0.001 when the file is in mm')] = 1, move: A.Vec = [0, 0, 0]) -> str:
    """Reads a mesh file of Gmsh (first order tetrahedra, prisms, hexahedra, or triangles and quadrangles) and makes solids or plates of it. Turns inside-out elements round and gives volume or area. Returns a preview with a plan number."""
    return plan('Mesh '+group, lambda p: M.mesh_file(p, path, what, scale, move, material, thickness, group))

@tool('midas_join_crossings', ADD)
def midas_join_crossings(elements: A.Nums, tolerance: Annotated[float, Field(gt=0, le=.05, description='Largest gap between two axes, m')] = .001, node_group: Annotated[str, Field(max_length=20, description='New group for the joint nodes')] = '') -> str:
    """Finds where line elements cross or touch each other between their nodes, divides them there and joins them in one node; beam loads and groups are shared among the pieces. Returns a preview with a plan number."""
    return plan('Join crossings', lambda p: M.crossings(p, elements, tolerance, node_group))

@tool('midas_plate_loft', ADD)
def midas_plate_loft(group: Group, material: Mat, thickness: Annotated[float, Field(gt=0, le=10, description='m')], lines: Annotated[list[A.Nums], Field(min_length=2, max_length=50, description='Two or more lines of nodes that are in the model, each a list of numbers in order or a structure group; same number of nodes in each')], between: Annotated[int, Field(ge=1, le=100, description='Plates between two lines')] = 1, smooth: Annotated[bool, Field(description='Curved surface through all lines')] = False, closed: Annotated[bool, Field(description='Each line is a ring')] = False) -> str:
    """Plates between two or more lines of nodes: slab between girders, web between chords, curved shell, pipe. Returns a preview with a plan number."""
    return plan('Plates '+group, lambda p: M.loft_plates(p, lines, between, smooth, closed, material, thickness, group))

@tool('midas_soft_selection', ADD)
def midas_soft_selection(radius: Annotated[float, Field(gt=0, le=10000, description='m')], centre_nodes: Annotated[Optional[str], Field(description='Node numbers or structure group')] = None, points: Annotated[list[A.Vec], Field(max_length=200)] = [], falloff: Literal['linear', 'parabolic', 'smooth'] = 'linear', within: Annotated[Optional[str], Field(description='Only these nodes or this group')] = None, load: Annotated[Optional[M.SoftLoad], Field(description='Also makes nodal loads with these weights')] = None) -> str:
    """Nodes round a centre with a weight that falls from 1 to 0 at the radius. Alone it only lists them; with load it gives a preview of nodal loads that fade out, with a plan number."""
    from safety import Plan
    W = M.soft(Plan('soft'), centre_nodes, points, radius, falloff, within)
    if load: return plan('Soft load '+load.case, lambda p: M.soft_load(p, W, load))
    return out({'nodes': len(W), 'sum_of_weights': round(sum(w for _, w in W), 4), 'weights': {str(n): w for n, w in W[:600]}, 'not_listed': max(0, len(W)-600)})

@tool('midas_cutting_line', ADD)
def midas_cutting_line(lines: Annotated[list[M.CutLine], Field(max_length=50)] = [], planes: Annotated[list[M.CutPlane], Field(max_length=50)] = [], colour: Annotated[tuple[int, int, int], Field(description='Red, green, blue, 0 to 255')] = (255, 0, 0)) -> str:
    """Cutting lines and cutting planes through plates, for diagrams of plate forces and stresses along them. Make the picture afterwards with midas_result_contours (cutting). Returns a preview with a plan number."""
    if any(not 0 <= c <= 255 for c in colour): raise MidasError('Colours go from 0 to 255.')
    return plan('Cutting lines', lambda p: M.cutting(p, lines, planes, colour))
