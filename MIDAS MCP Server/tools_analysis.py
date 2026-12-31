"""Settings of special analyses (preview, then midas_apply_plan), readiness, and results with checks."""
import analysis as A_, checks
from core import *
from tools_model import plan
from tools_checks import state, numlist as parse_numbers
Mass = Annotated[Optional[dict[str, float]], Field(description='Load cases that make the mass, with factor, such as {"B1 Self weight": 1, "Wearing coat": 1}. Empty = keep the mass of the model')]
Modes = Annotated[Optional[int], Field(ge=1, le=1000, description='Empty = keep the eigenvalue settings of the model')]

@tool('midas_analysis_check', RO)
def midas_analysis_check() -> str:
    """Which analyses the open model is set up for (static, moving load, construction stage, prestress losses, eigenvalue, response spectrum, buckling, nonlinear, time history, settlement) and what is still missing for each. Run it with midas_preflight before midas_run_analysis; one run does all analyses that are set up."""
    return out(A_.ready(midas))

@tool('midas_eigenvalue', ADD)
def midas_eigenvalue(modes: Annotated[int, Field(ge=1, le=1000)], method: Annotated[Literal['lanczos', 'subspace', 'ritz'], Field(description='ritz reaches 90 % mass with fewer modes')] = 'lanczos', mass_cases: Mass = None, directions: Annotated[Literal['X', 'Y', 'Z', 'XY', 'XYZ'], Field(description='For ritz')] = 'XYZ') -> str:
    """Settings for natural frequencies and vibration modes, with the mass. Returns a preview with a plan number. After the analysis: midas_analysis_results(eigenvalue)."""
    return plan('Eigenvalue analysis', lambda p: A_.eigen(p, modes, method, mass_cases, directions))

@tool('midas_response_spectrum', ADD)
def midas_response_spectrum(cases: Annotated[list[A_.SpectrumCase], Field(min_length=1, max_length=20)], spectra: Annotated[list[A_.Spectrum], Field(max_length=10, description='New spectra; empty = use those in the model')] = [], modal_combination: Literal['CQC', 'SRSS', 'ABS'] = 'CQC', modes: Modes = None, mass_cases: Mass = None) -> str:
    """Own response spectra, for example site specific ones. For the IRC:6 spectrum use midas_seismic_load. Returns a preview with a plan number."""
    return plan('Response spectrum', lambda p: A_.spectrum(p, spectra, cases, modal_combination, modes, mass_cases))

@tool('midas_buckling', ADD)
def midas_buckling(variable: Annotated[dict[str, float], Field(min_length=1, description='Load cases that grow until buckling, with factor')], constant: Annotated[dict[str, float], Field(description='Load cases that stay as they are')] = {}, modes: Annotated[int, Field(ge=1, le=100)] = 10, axial_only: Annotated[bool, Field(description='Geometric stiffness from axial force only')] = False) -> str:
    """Settings for linear buckling (arch ribs, steel girders during erection, slender piers). Returns a preview with a plan number. After the analysis: midas_analysis_results(buckling)."""
    return plan('Buckling', lambda p: A_.buckling(p, variable, constant, modes, axial_only))

@tool('midas_nonlinear', ADD)
def midas_nonlinear(kind: Literal['p_delta', 'geometric'], cases: Annotated[dict[str, float], Field(min_length=1, description='Load cases with factor')], steps: Annotated[int, Field(ge=1, le=200, description='Load steps (geometric)')] = 5, iterations: Annotated[int, Field(ge=1, le=500)] = 30, tolerance: Annotated[float, Field(gt=0, le=.1)] = .001) -> str:
    """Settings for P-Delta or geometric nonlinear analysis (Newton-Raphson with load steps). Returns a preview with a plan number. After the analysis: midas_analysis_results(nonlinear)."""
    return plan('Nonlinear analysis', lambda p: A_.nonlinear(p, kind, cases, steps, iterations, tolerance))

@tool('midas_time_history', ADD)
def midas_time_history(cases: Annotated[list[A_.History], Field(min_length=1, max_length=20)], records: Annotated[list[A_.Record], Field(max_length=20, description='Ground acceleration records in g; empty = use those in the model')] = [], modes: Modes = None, mass_cases: Mass = None) -> str:
    """Linear time history for earthquake records: functions, cases (modal or direct integration), ground acceleration, damping, mass. The records must come from the user. Returns a preview with a plan number."""
    return plan('Time history', lambda p: A_.history(p, records, cases, modes, mass_cases))

@tool('midas_analysis_results', RO)
def midas_analysis_results(kind: Literal['static', 'moving_load', 'construction_stage', 'prestress_losses', 'eigenvalue', 'response_spectrum', 'buckling', 'nonlinear', 'time_history'], cases: Annotated[Optional[list[str]], Field(max_length=40, description='Names without type. Empty = all of this kind')] = None,
                           hand_value: Annotated[Optional[float], Field(description='moving_load: total moment of all lanes by hand, kNm. construction_stage: total vertical load of the last stage, kN')] = None, check_case: Annotated[Optional[str], Field(description='eigenvalue: gravity case with the same weight as the mass, for a hand check of the frequency from its sag')] = None,
                           stage: Annotated[Optional[str], Field(description='prestress_losses: stage name; empty = last')] = None, tendon_groups: Optional[list[str]] = None, model_path: Annotated[Optional[str], Field(description='nonlinear: path of the .mcb, to read the solver file for convergence')] = None,
                           quantity: Annotated[Literal['displacement', 'velocity', 'acceleration', 'beam_force', 'beam_stress', 'plate_force'], Field(description='time_history')] = 'displacement', numbers: Annotated[Optional[str], Field(description='time_history: nodes or elements, "5,9"')] = None, start: Annotated[float, Field(ge=0)] = 0, end: Optional[float] = None, every: Annotated[int, Field(ge=1)] = 1) -> str:
    """Results of one kind of analysis with checks: static balance; moving load moments against a hand value; reactions of every stage; tendon losses; frequencies, mass in the modes (90 %) and a hand check; buckling factors; spectrum reactions; convergence; time history peaks. Units kN, m. Never use results when "usable" is false."""
    def go():
        if kind == 'static':
            c = [x+'(ST)' for x in cases or [r.get('NAME') for r in midas.table('STLD').values()]][:40]; q = checks.qa(checks.Model(), c, ['REACTIONG', 'DISPLACEMENTG']); o, e, w = {k: v for k, v in q.items() if k not in ('errors', 'warnings')}, q['errors'], q['warnings']
        elif kind == 'eigenvalue': o, e, w = A_.r_eigen(midas, check_case)
        elif kind == 'buckling': o, e, w = A_.r_buckling(midas)
        elif kind == 'response_spectrum': o, e, w = A_.r_spectrum(midas, cases)
        elif kind == 'prestress_losses': o, e, w = A_.r_losses(midas, stage, tendon_groups)
        elif kind == 'construction_stage': o, e, w = A_.r_stages(midas, hand_value)
        elif kind == 'moving_load': o, e, w = A_.r_moving(midas, cases, hand_value)
        elif kind == 'nonlinear': o, e, w = A_.r_nonlinear(midas, filepath(model_path, ('.mcb',)) if model_path else None, cases)
        else:
            if not cases or len(cases) != 1 or not numbers: raise MidasError('Time history needs one case and numbers of nodes or elements.')
            o, e, w = A_.r_history(midas, cases[0], quantity, parse_numbers(numbers), start, end, every)
        s = state(); e = list(dict.fromkeys(e))
        if s['state'].startswith('OLD'): e.insert(0, 'The model was changed after the analysis (%s). These results are old.' % ', '.join(s['changed_tables']))
        return dict({'usable': not e, 'kind': kind}, **o, errors=e, warnings=list(dict.fromkeys(w)), results_and_model=s['state'])
    return busy('results '+kind, 'results are being read', go, 40)
