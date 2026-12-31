"""Design and rating: what the official API can run, plus an own IRC:112 section check."""
import design as D_, rcc, safety
from core import *
from tools_model import plan
from tools_checks import state, table_file, numlist
Elems = Annotated[Optional[str], Field(description='Elements such as "1to20". Empty = all members')]
CODES = {'rc': ('DCON', ('IRC:112-2020', 'IRC:112-2011', 'IRC:21-2000', 'IS456:2000', 'AASHTO-LRFD20')), 'steel': ('DSTL', ('IRC:24-2010', 'IS:800-2007', 'IS:800-1984', 'AASHTO-LRFD20'))}
def begin():
    """Design on old or missing results is refused."""
    s = state()
    if s['state'].startswith('OLD'): raise MidasError('The model was changed after the analysis (%s). Run the analysis again before the design.' % ', '.join(s['changed_tables']))
    return s['state']
def perform_body(elements): n = numlist(elements); return {'PERFORM_TYPE': 'ELEMS', 'ELEMS': {'KEYS': n}} if n else {'PERFORM_TYPE': 'ALL'}
def combos(names):
    C = [r.get('NAME') for r in midas.table(names).values()]
    if not C: raise MidasError('The model has no load combinations in the %s tab. The design needs them.' % names)
    return len(C)

@tool('midas_design_code', ADD)
def midas_design_code(kind: Literal['rc', 'steel'], code: Literal['IRC:112-2020', 'IRC:112-2011', 'IRC:21-2000', 'IS456:2000', 'IRC:24-2010', 'IS:800-2007', 'IS:800-1984', 'AASHTO-LRFD20']) -> str:
    """Sets the design code of the open model for the Civil NX design window: concrete IRC:112-2020 and older, steel IRC:24-2010 or IS:800. Returns a preview with a plan number. Setting the code runs no design."""
    t, L = CODES[kind]
    if code not in L: raise MidasError('Codes for %s: %s' % (kind, ', '.join(L)))
    def go(p):
        i = next(iter(p.have(t)), '1'); r = dict(p.have(t).get(i) or {}, DGNCODE=code); p.info['before'] = (p.have(t).get(i) or {}).get('DGNCODE')
        (p.change if i in p.have(t) else lambda a, b, c: p.add(a, c, int(b)))(t, i, r)
    return plan('Design code', go)

@tool('midas_rc_design', CHG)
def midas_rc_design(code: Literal['AASHTO-LRFD24', 'AASHTO-LRFD20', 'KDS-41-20-2022'], member: Literal['beam', 'column', 'plate_beam', 'plate_column'], action: Annotated[Literal['check', 'design'], Field(description='check: given bars; design: MIDAS finds bars')] = 'check', limit_state: Literal['STRENGTH', 'SERVICEABILITY'] = 'STRENGTH', elements: Elems = None, confirm: Confirm = False) -> str:
    """Runs the RC design of MIDAS for beams, columns or plates and reads the result table: rows that are not OK, highest ratios, all rows as CSV. Codes: AASHTO or Korean only, because the official API runs no IRC:112 design; use irc_rc_section_check for IRC:112. Needs analysis results, concrete combinations and bars."""
    if member.startswith('plate') and code.startswith('KDS'): raise MidasError('The Korean code has no plate design in the API.')
    ask(confirm, 'The RC design would run in MIDAS and replace earlier design results; the design code of the model is set to %s.' % code); s = begin(); n = combos('LCOM-CONC'); base = '/design/RC/%s/%s%s' % (code, D_.MEMBER[member], action[0].upper())
    def go():
        c = D_.setcode(midas, '/design/RC/DRC', D_.RC[code]); r = D_.perform(midas, base+'-ANAL', perform_body(elements)); e = numlist(elements); a = {'TABLE_NAME': 'T', 'RESULT': 0}
        if not member.startswith('plate'): a.update(TABLE_TYPE='MEMB', PRI_SORT=1)
        if member != 'column' : a['LIMIT_STATE'] = limit_state
        if e: a['ELEMS'] = {'KEYS': e}
        T, bad = D_.tables(midas, base+'-TABLE', [('RC %s %s' % (member, action), a)], table_file); return dict(c, passed=not bad, problems=bad, tables=T, midas_reply=r, combinations=n, results_and_model=s, NOTE=D_.NOIRC % code)
    return busy('RC design', 'RC design is running', go, 25)

PT = {'flexure': 'PSC_FLEXURE', 'shear': 'PSC_SHEAR', 'shear_torsion': 'PSC_SHEAR_TORSION', 'stress_stages': 'PSC_STRESS_CS', 'stress_service': 'PSC_STRESS_SERVICE', 'principal_stages': 'PSC_PRINCIPAL_CS', 'principal_service': 'PSC_PRINCIPAL_SVC_E', 'crack_width': 'PSC_CRACK_WIDTH', 'design_forces': 'PSC_DGN_FORCE'}
@tool('midas_psc_design', CHG)
def midas_psc_design(tables: Annotated[list[Literal['flexure', 'shear', 'shear_torsion', 'stress_stages', 'stress_service', 'principal_stages', 'principal_service', 'crack_width', 'design_forces']], Field(min_length=1)] = ['flexure', 'shear', 'stress_stages', 'stress_service'], report_folder: Annotated[Optional[str], Field(description='Folder for the Excel report of MIDAS; empty = no report')] = None, confirm: Confirm = False) -> str:
    """Runs the PSC design of MIDAS to AASHTO-LRFD24, reads the result tables (rows not OK, highest ratios, CSV) and can export the Excel report of MIDAS. The official API runs no IRC:112 PSC design: use psc_design_check for IRC:112. Needs analysis results, PSC sections, tendons, combinations and design positions."""
    ask(confirm, 'The PSC design to AASHTO-LRFD24 would run in MIDAS and replace earlier design results, also those made to IRC:112 in the window.'); f = place(report_folder) if report_folder else None; s = begin(); n = combos('LCOM-CONC')
    if not any(r.get('SECTTYPE') in ('PSC', 'COMPOSITE') for r in midas.table('SECT').values()): raise MidasError('The model has no PSC section.')
    def go():
        c = D_.setcode(midas, '/design/PSC/DSPSC', 'AASHTO-LRFD24'); b = '/design/PSC/AASHTO-LRFD24/'; r = D_.perform(midas, b+'PSC-ANAL', {'1': {'TYPE': 'PSC_PERFORM_DESIGN'}}); T, bad = D_.tables(midas, b+'TABLE', [(x, {'TABLE_NAME': 'T', 'TABLE_TYPE': PT[x]}) for x in dict.fromkeys(tables)], table_file)
        x = D_.excel(midas, b+'REPORT', f, 'PSC_design_AASHTO_'+stamp()) if f else None; return dict(c, passed=not bad, problems=bad, tables=T, report=x, midas_reply=r, combinations=n, results_and_model=s, NOTE=D_.NOIRC % 'AASHTO-LRFD24')
    return busy('PSC design', 'PSC design is running', go, 25)

@tool('midas_steel_design', CHG)
def midas_steel_design(confirm: Confirm = False) -> str:
    """Runs the steel code check of MIDAS with the steel code that is set in the model (midas_design_code: IRC:24-2010, IS:800-2007 and others) and gives the stress ratio, slenderness and deflection of every member and section. Needs analysis results and combinations in the steel tab. Composite girders are not covered by the API: check them in the Civil NX window."""
    ask(confirm, 'The steel code check would run in MIDAS and replace earlier check results.'); s = begin(); n = combos('LCOM-STEEL'); code = next((r.get('DGNCODE') for r in midas.table('DSTL').values()), None)
    if not code: raise MidasError('No steel design code is set in the model. Set it first with midas_design_code.')
    def go():
        r = midas.call('POST', '/post/STEELCODECHECK', {'Argument': {}}, 3600); o = {'design_code': code, 'combinations': n, 'results_and_model': s}; bad = []
        for k, i, w in (('vELEM', 'ELEM', 'members'), ('vSECT', 'SECT', 'sections')):
            v = D_.analysis_find(r, k) or []
            if any(D_.num(x.get('RAT')) is None for x in v): raise MidasError('A ratio in the answer is not a number. Not used.')
            v = sorted(v, key=lambda x: -x['RAT']); o[w] = {'checked': len(v), 'over_1': [x[i] for x in v if x['RAT'] > 1][:200], 'highest': v[:15]}; bad += ['%s: %d above 1' % (w, len(o[w]['over_1']))] if o[w]['over_1'] else []
        if not o['members']['checked']: raise MidasError('MIDAS checked no member. Has the analysis been run? Answer: '+str(r)[:300])
        d = [x['ELEM'] for x in D_.analysis_find(r, 'vELEM') if D_.num(x.get('DEFA')) and abs(D_.num(x.get('DEF')) or 0) > abs(x['DEFA'])]; bad += ['deflection above the limit: %d members' % len(d)] if d else []; return dict({'passed': not bad, 'problems': bad}, **o, NOTE='The numbers come from MIDAS. Compare one member by hand before use, and check effective lengths and combinations.')
    return busy('steel design', 'steel check is running', go, 25)

RT = {'flexure': 'PSC_RATING_FLEXURE', 'shear': 'PSC_RATING_SHEAR', 'stress_design': 'PSC_RATING_STRESS_DGN', 'stress_legal': 'PSC_RATING_STRESS_LEG', 'summary_flexure': 'PSC_RATING_STR_SUM_FLEX', 'summary_shear': 'PSC_RATING_STR_SUM_SHEAR', 'summary_service_design': 'PSC_RATING_SVC_SUM_DGN', 'summary_service_legal': 'PSC_RATING_SVC_SUM_LEG', 'summary_service_permit': 'PSC_RATING_SVC_SUM_PER'}
@tool('midas_bridge_rating', CHG)
def midas_bridge_rating(tables: Annotated[list[Literal['flexure', 'shear', 'stress_design', 'stress_legal', 'summary_flexure', 'summary_shear', 'summary_service_design', 'summary_service_legal', 'summary_service_permit']], Field(min_length=1)] = ['summary_flexure', 'summary_shear'], report_folder: Annotated[Optional[str], Field(description='Folder for the Excel report of MIDAS; empty = no report')] = None, confirm: Confirm = False) -> str:
    """Load rating of a PSC bridge in MIDAS to AASHTO-LRFR19: runs it, gives the lowest rating factors and rows below 1, and can export the Excel report. The API has no IRC:SP:37 rating. Rating cases (RTGS), positions and factors must be in the model."""
    ask(confirm, 'The load rating would run in MIDAS and replace earlier rating results.'); f = place(report_folder) if report_folder else None; s = begin(); b = '/rating/PSC/AASHTO-LRFR19/'
    try: g = midas.call('GET', b+'RTGS')
    except MidasUnknownState: raise
    except MidasError: g = {}
    if not any(isinstance(v, dict) and v for v in (g or {}).values()): raise MidasError('The model has no rating cases (RATING/PSC/AASHTO-LRFR19/RTGS). Define them first; find the format with midas_manual_search.')
    def go():
        c = D_.setcode(midas, '/rating/PSC/DSRPSC', 'AASHTO-LRFR19'); r = D_.perform(midas, b+'RPSC-ANAL', {'1': {'TYPE': 'PERFORM_RATING'}}); T, bad = D_.tables(midas, b+'TABLE', [(x, {'TABLE_NAME': 'T', 'TABLE_TYPE': RT[x]}) for x in dict.fromkeys(tables)], table_file)
        x = D_.excel(midas, b+'REPORT', f, 'PSC_rating_'+stamp(), SAVE_IMAGE_OPTION=False) if f else None; return dict(c, passed=not bad, problems=bad, tables=T, report=x, midas_reply=r, results_and_model=s, NOTE='Rating to AASHTO, not to IRC:SP:37. A rating factor of 1 or more means the load may pass under that code.')
    return busy('rating', 'load rating is running', go, 25)

@tool('irc_rc_section_check', RO)
def irc_rc_section_check(section: rcc.RcSection, forces: Annotated[list[rcc.RcForces], Field(min_length=1, max_length=200)], creep: Annotated[float, Field(ge=0, le=5, description='Creep coefficient for quasi-permanent load')], crack_limit: Annotated[float, Field(gt=0, le=.4, description='mm, Table 12.1: 0.3 moderate, 0.2 severe and worse')]) -> str:
    """RC beam, slab, footing or wall section to IRC:112-2020 with formulas: bending, shear with and without stirrups, least and most steel, concrete and steel stress, crack width; value, limit and clause of each. Works without MIDAS. Bars, cover, creep and crack limit must come from the user. For plates take the design moments from midas_plate_results. Not for columns with axial force."""
    return out(rcc.check(section, forces, creep, crack_limit))
