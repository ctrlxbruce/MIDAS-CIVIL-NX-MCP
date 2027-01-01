"""How the real Civil NX behaves where the manual is silent or wrong. Facts were measured on the running program by the project midas-nx (MIT) in 2026, some by other public projects;
none of them was measured by this server itself. They are used to refuse or repair a record before it is sent."""
import copy, re
# A new record gets the highest number + 1, whatever number was asked for
SELFNUM = set('BCGA-M1 CAMB CGLP CJFG CRGR EFCT EXLD FBLD GCMB GRDP HHCT IEHC IELC LTOM MLSP MVCT MVCTBS MVCTID MVCTTR MVLDCH MVLDID NLCT NLLP PJCF PNLA PNLD POGD PSLT SLAN SLANCH SLANOP SMCT SMLC SMPT SPAN SPFC STLD TDME TDMT THGC THIS TSGR'.split())
# A PUT fills keys that are left out of a new ITEMS line from the FIRST line of the record, so they are always sent
ITEMS = {'CNLD': dict(GROUP_NAME='', FX=0, FY=0, FZ=0, MX=0, MY=0, MZ=0),
         'BMLD': dict(GROUP_NAME='', USE_PROJECTION=False, USE_ECCEN=False, ECCEN_TYPE=0, I_END=0, USE_J_END=False, J_END=0, USE_ADDITIONAL=False, ADDITIONAL_I_END=0, USE_ADDITIONAL_J_END=False, ADDITIONAL_J_END=0)}
NOTSTORED = {'BMLD': {'ECCEN_TYPE', 'I_END', 'USE_J_END', 'J_END', 'ADDITIONAL_I_END', 'USE_ADDITIONAL_J_END', 'ADDITIONAL_J_END'}}      # not read back on a load without eccentricity
LONG = {'MATL': {'NAME': 16}, 'STLD': {'NAME': 20, 'DESC': 60}, 'MVLDID': {'LCNAME': 20, 'DESC': 60}, 'MVHL': {'VEHICLE_LOAD_NAME': 20, 'VEHICLE_TYPE_NAME': 40}, **{'LCOM-'+k: {'NAME': 20, 'DESC': 60} for k in ('GEN', 'CONC', 'STEEL', 'SRC', 'STLCOMP')}}
SEVEN = {'CONS': ('CONSTRAINT',), 'FRLS': ('FLAG_I', 'FLAG_J')}
BNGR = {'CONS': 'GROUP_NAME', 'NSPR': 'GROUP_NAME', 'GSPR': 'GROUP_NAME', 'RIGD': 'GROUP_NAME', 'FRLS': 'GROUP_NAME', 'PRLS': 'GROUP_NAME', 'OFFS': 'GROUP_NAME', 'HSPT': 'GROUP_NAME', 'HECB': 'GROUP_NAME', 'ELNK': 'BNGR_NAME', 'ESSF': 'GROUP_NAME', 'PSSF': 'GROUP_NAME', 'WSSF': 'GROUP_NAME'}
LDGR = {t: 'GROUP_NAME' for t in ('CNLD', 'BMLD', 'PRES', 'SDSP', 'ETMP', 'NTMP', 'GTMP', 'BTMP', 'STMP', 'BODF', 'PTNS', 'FBLA', 'TMLD', 'CRPC')}; LDGR['PNLA'] = 'LOAD_GROUP'
WEAK = {'NLLP': 'the link properties are stored incompletely', 'WVLD': 'no write was ever seen to work', 'REBB': 'no write was ever seen to work', 'REBC': 'no write was ever seen to work', 'REBR': 'no write was ever seen to work', 'TDMF': 'some values are not kept', 'RPSC': 'OPT_CRACKED is not read back', 'EPST': 'writing was refused',
        'EPSE': 'writing was refused', 'HPCE': 'writing was refused', 'MADO': 'the record may not be stored', 'SBDO': 'the record may not be stored', 'DOEL': 'the record may not be stored', 'SINF': 'the record may not be stored', 'MVLDPL': 'the record may not be stored', 'HHCT': 'some fields are not kept on Civil', 'NLCT': 'some fields are not kept on Civil', 'WALL': 'not a table of Civil NX', 'WSSF': 'this table is neither in the manual nor in the list of the program; only the MIDASIT library knows it, so it may be refused'}
COMPONENTS = {'EIGENVALUEMODE': ['Node', 'Mode', 'UX', 'UY', 'UZ', 'RX', 'RY', 'RZ']}             # without them: "Unknown Error"

ZERO = {'BMLD': ('P',), 'PRES': ('FORCES',), 'CNLD': ('FX', 'FY', 'FZ', 'MX', 'MY', 'MZ')}
def nothing(t, x):
    """A load line without any load"""
    return t in ZERO and any(k in x for k in ZERO[t]) and not any(any(x[k]) if isinstance(x[k], list) else x[k] for k in ZERO[t] if k in x)
def control(bridge):
    """Moving load analysis control for India, with every field of the official example: with some left out the program answers Wrong Field"""
    return {'iIGP': 0, 'UNUMT': 3, 'PLATE': 'NODAL', 'bSTRCALC': True, 'FRAME': 'AXIAL', 'bCSTRCALC': True, 'bREAC': True, 'bRGP': False, 'RGP': '', 'bDISP': True, 'bDGP': False, 'DGP': '', 'bFM': True, 'bFGP': False, 'FGP': '', 'bL': True, 'bLG': False, 'LGP': '', 'BRIDGE': bridge, 'TRACKS': 0, 'WIDTHTYPE': 0, 'WIDTH': 0, 'DEPTH': 0, 'VHMAX': 10}
def fill(t, R):
    """The same records with every value that MIDAS would else take from another load"""
    if t not in ITEMS: return R
    o = {}
    for k, r in R.items():
        r = copy.deepcopy(r); o[k] = r
        if isinstance(r, dict) and isinstance(r.get('ITEMS'), list): r['ITEMS'] = [dict(ITEMS[t], **x) if isinstance(x, dict) else x for x in r['ITEMS']]
    return o
def merge(R):
    """Two nodal loads of one case at one node are added up by MIDAS. They are added here, so that the preview shows what will be stored."""
    o = {}; n = 0; F = ('FX', 'FY', 'FZ', 'MX', 'MY', 'MZ')
    for k, r in R.items():
        L = r.get('ITEMS') if isinstance(r, dict) else None
        if not isinstance(L, list) or not all(isinstance(x, dict) for x in L): o[k] = r; continue
        S = {}
        for x in L:
            q = S.get((x.get('LCNAME'), x.get('GROUP_NAME') or ''))
            if q: n += 1; q.update({f: round((q.get(f) or 0)+(x.get(f) or 0), 9) for f in F})
            else: S[x.get('LCNAME'), x.get('GROUP_NAME') or ''] = dict(x)
        o[k] = dict(r, ITEMS=list(S.values()))
    return o, n
def check(t, R, mode='add', have=()):
    """(errors, warnings) of records that the real program would refuse, cut, or answer with a crash"""
    e, w = [], []; t = t.upper()
    if t in WEAK: w.append('%s: on the real program %s. Look at the model after writing.' % (t, WEAK[t]))
    if mode == 'add' and t in SELFNUM:
        n = max((int(k) for k in have), default=0); ids = sorted(int(k) for k in R); want = list(range(n+1, n+1+len(ids)))
        if ids != want: e.append('%s: MIDAS gives these records its own numbers. Use %d%s, not %s' % (t, want[0], ' to %d' % want[-1] if len(want) > 1 else '', ', '.join(map(str, ids[:6]))))
    for k, r in R.items():
        if not isinstance(r, dict): continue
        for f, n in LONG.get(t, {}).items():
            if len(str(r.get(f) or '')) > n: w.append('%s %s: %s is longer than %d characters. Files of MIDAS hold longer names, but the API was seen to cut them: compare after writing: "%s"' % (t, k, f, n, r[f]))
        L = [x for x in r.get('ITEMS') or [] if isinstance(x, dict)] if isinstance(r.get('ITEMS'), list) else []
        for x in L:
            for f in SEVEN.get(t, ()):
                if f in x and not re.fullmatch(r'[01]{7}', str(x[f])): e.append('%s %s: %s must have exactly 7 digits of 0 and 1, not "%s"' % (t, k, f, x[f]))
            if t == 'BMLD' and nothing(t, x): e.append('BMLD %s: a beam load with only zeros is refused by the program ("Load value incorrectly entered"). Leave it out' % k)
            if t == 'PRES' and str(x.get('DIRECTION')).upper() == 'NORMAL': e.append('PRES %s: "NORMAL" is refused by the program. Use LX, LY, LZ, GX, GY, GZ or VECTOR' % k)
        if t.startswith('LCOM') and any(isinstance(x, dict) and x.get('ANAL') == 'CS' for x in r.get('vCOMB') or []): e.append('%s %s: construction stage results (CS) do not go into load combinations. Use the static load case (ST)' % (t, k))
        if t == 'STAG':
            have_ = {float(d) for d in r.get('ADD_STEP') or []}
            for a in ('ACT_LOAD', 'DACT_LOAD'):
                for x in r.get(a) or []:
                    d = str(x.get('DAY', 'FIRST')) if isinstance(x, dict) else 'FIRST'
                    if re.fullmatch(r'[\d.]+', d) and float(d) not in have_: e.append('STAG %s: load group "%s" has day %g, but this day is not in ADD_STEP. The program refuses it (Delay Time)' % (k, x.get('LOAD_NAME'), float(d)))
        if t == 'MVCTID' and mode == 'add' and 'VHMAX' not in r: w.append('MVCTID: the program answered "Wrong Field" to a record without the railway fields. Send all fields of the official example (bL, bLG, LGP, TRACKS, WIDTHTYPE, WIDTH, DEPTH, VHMAX)')
        if t in ('LLANID', 'SLAN'): lane(t, k, r, e, w)
        if t == 'STCT' and r.get('bINC_TDE') is True and r.get('iNLA_TYPE') == 0: e.append('STCT: time dependent effects together with an independent nonlinear stage analysis (iNLA_TYPE 0) stops the solver of MIDAS with an error box. Use iNLA_TYPE 1 or leave the nonlinear analysis out')
        if t == 'MATL' and not r.get('bMASS_DENS'):
            for x in r.get('PARAM') or [] if isinstance(r.get('PARAM'), list) else []:
                if isinstance(x, dict) and x.get('MASS'): w.append('MATL %s: MASS %g is not used by MIDAS without bMASS_DENS true, so it is left out. The mass comes from the weight' % (k, x['MASS'])); x['MASS'] = 0
        if t == 'NMAS': r.update({f: r.get(f, 0) for f in ('rmX', 'rmY', 'rmZ')})                       # left out they once ended the program
        if t == 'MVHL' and r.get('VEH_DEFAULT') == {}: e.append('MVHL %s: with an empty VEH_DEFAULT the program stores nothing' % k)
    return e, w
def lane(t, k, r, e, w):
    """Form of a traffic lane, by the official pages: IMPACT_SPAN 0 = IMPACT_FACTOR is used, 1 = SPAN is used"""
    line = t == 'LLANID'; c = (r.get('COMMON') or {}) if line else r; n = c.get('LL_NAME' if line else 'NAME'); q = '%s %s%s: ' % (t, k, ' "%s"' % n if n else ''); L = [x for x in r.get('LANE_ITEMS') or [] if isinstance(x, dict)]; key = 'ELEM' if line else 'NODE'
    if not n: e.append(q+'the lane needs a name (%s)' % ('COMMON.LL_NAME' if line else 'NAME'))
    if not L and not r.get('SPECIAL_LANE_ITEMS'): e.append(q+'LANE_ITEMS is empty, so the lane has no path')
    if line:
        if c.get('LOAD_DIST') not in ('LANE', 'CROSS'): e.append(q+'LOAD_DIST must be LANE (load on the lane elements) or CROSS (load over the cross beams)')
        if c.get('LOAD_DIST') == 'CROSS' and not c.get('GROUP_NAME'): e.append(q+'LOAD_DIST CROSS needs GROUP_NAME, the structure group of the cross beams')
    if c.get('MOVING' if line else 'MV_DIR', 'BOTH') not in ('FORWARD', 'BACKWARD', 'BOTH'): e.append(q+'the direction must be FORWARD, BACKWARD or BOTH')
    if any(not x.get(key) for x in L): e.append(q+'every line of LANE_ITEMS needs %s' % key)
    I = [x.get(key) for x in L]
    if len(set(map(str, I))) < len(I): w.append(q+'the same %s comes more than once in the lane' % key.lower())
    for x in L:
        span = x.get('IMPACT_SPAN') == 1 if line else x.get('IMPACT_SPAN_TYPE') == 'SPAN_LENGTH'; f = x.get('IMPACT_FACTOR' if line else 'IMPACT_FACTOR_INDIA') or 0
        if line and x.get('IMPACT_SPAN', 0) not in (0, 1): e.append(q+'IMPACT_SPAN must be 0 (own factor) or 1 (from the span)'); break
        if span and not (x.get('SPAN' if line else 'SPAN_LENGTH') or 0) > 0: e.append(q+'the impact shall come from the span, but the span length is missing or zero'); break
        if not span and f >= 1: w.append(q+'impact factor %g. For IRC and IRS vehicles MIDAS needs the added part, 0.26 for 26 percent; %g would mean %g percent' % (f, f, 100*f)); break
def entries(new, old):
    """True if a line of ITEMS that is in the model is missing in the new record. A PUT never removes a line."""
    ids = lambda r: {x.get('ID') for x in r.get('ITEMS') or [] if isinstance(x, dict)} if isinstance(r, dict) and isinstance(r.get('ITEMS'), list) else set()
    return bool(ids(old)-ids(new))

RISKS = [  # (words, what happens, what this server does)
 ('DELETE table', 'A DELETE to a table without a number empties the whole table, even when the body names single records.', 'Only single numbers are deleted.'),
 ('DELETE SECT MATL THIK', 'A section or material that elements still use is deleted without a word; the elements then point at nothing.', 'midas_db_delete looks for users first and stops.'),
 ('DELETE NODE ELEM STLD', 'Deleting a node takes its elements and loads along; deleting a load case takes its loads and its terms in combinations.', 'midas_db_delete lists them first.'),
 ('PUT ITEMS CNLD BMLD PRES loads', 'A PUT joins load lines by ID. It never removes one, and keys that are left out come from the first line of the record.', 'All keys are sent; removing a line is done by deleting the record and writing it again.'),
 ('CNLD nodal load twice', 'Two nodal loads of the same case at the same node are added up to one.', 'They are added before the preview.'),
 ('number id key STLD TDMT TDME SPFC MVLDID', '42 tables give a new record their own number (highest + 1) and answer as if the asked number was used.', 'Other numbers are refused; after writing the table is read again.'),
 ('200 success answer error', 'An answer 200 or 201 can hold an error, a bare text such as "Wrong Field", or an empty text when nothing was stored. "Wrong Field" often means a wrong value, not a wrong key.', 'All these forms are read as errors, and every record is read back.'),
 ('ANAL analysis complete', 'The analysis can answer "complete" although it failed, and the relay can lose the answer of a run longer than about 4 minutes.', 'midas_run_analysis follows the solver files and asks for a result before it says done.'),
 ('ANAL SAVE unsaved dialog', 'Analysing a document without a file name opens a "Save As" window. It blocks every later request while the connection test still says connected.', 'The file name must be known, or the user must say that the model is saved.'),
 ('dialog blocks', 'Any open window of Civil NX (question, error, access denied for a file in Program Files) blocks all requests until someone closes it.', 'midas_status and midas_gui_bridge show open windows.'),
 ('SAVEAS OPEN IMPORT EXPORT file', 'SAVEAS, OPEN and IMPORT say "complete" although nothing happened, for example when the folder is missing. .mcbz files could not be opened again.', 'The file, or the model after opening, is looked at.'),
 ('TABLE load case missing', 'Result tables leave out load cases they do not know or that have no result, without saying so.', 'Every case, and max and min apart, is compared with the answer; a missing one is an error. Types and :max / :min are corrected from the model, also for combinations inside combinations.'),
 ('TABLE EIGENVALUEMODE', 'Mode shapes answer "Unknown Error" when COMPONENTS is left out.', 'COMPONENTS is always sent.'),
 ('TABLE TNDN tendon loss', 'A tendon loss table without a tendon group did not answer for more than 10 minutes.', 'The group must be given.'),
 ('TABLE construction stage OPT_CS', 'With OPT_CS true only stage results come back. Stage results and (ST), (CB) results need two requests. Without OPT_CS the program stays in the stage it shows.', 'Asked twice and put together; false is sent for the results after construction.'),
 ('STCT nonlinear time dependent', 'Time dependent effects with an independent nonlinear stage analysis stop the solver with an error box.', 'Refused.'),
 ('STCT construction stage control key exists', 'Civil NX makes the stage control itself together with the first stage: a POST is refused with "Key Already Exist", and it cannot be deleted while a stage is there (seen 30-12-2026).', 'It is written with PUT, and taken back after the stages.'),
 ('ELNK elastic link shear moment braking', 'An elastic link with bSHEAR false passes the shear, but not shear x link length. Braking 200 kN on 0.3 m high bearings misses 60 kNm (reactions of a 24 m T-beam, 30-12-2026).', 'The balance check allows for exactly this moment and says how big it is.'),
 ('BTMP temperature gradient outline section', 'The PSC form of the gradient (bPSC true) stopped the analysis on a PSC section given by its outline (SHAPE VALU), also with own widths and with one strip (real program, 30-12-2026 and 01-01-2027). The manual says the PSC form works "except for Value type PSC sections". PSC-I composite sections ran with it.', 'Outline sections get the General form (bPSC false) from the top, every strip with its own width; composite sections the PSC form with the width from the section.'),
 ('STAG construction stage Boundary Condition has not been defined', 'The analysis is refused when the supports of a stage are not active: the boundary group of the supports must be activated, and the support nodes must be in an active structure group (real program, 01-01-2027).', 'The bearing generators put supports and links into one boundary group and the support nodes into the group of the girder above; stages without an active support are refused before writing and before analysis.'),
 ('STAG INCRE_STEP', 'INCRE_STEP is kept only when bLOAD_STEP is true (manual, and seen on the real program 01-01-2027).', 'It is not sent otherwise.'),
 ('MATL MASS mass density bMASS_DENS', 'MASS of a material is kept only when bMASS_DENS is true. Else the program drops it without a word (seen on Civil NX 2026, 30-12-2026).', 'MASS is sent as 0 unless bMASS_DENS is true, with a warning if a value was given.'),
 ('BMLD beam load zero', 'A beam load with only zeros is refused with HTTP 400 (seen on Civil NX 2026, 30-12-2026).', 'Zero loads of the generators are left out; in own records they are an error before writing.'),
 ('STAG construction stage load day', 'A load day that is not an additional step of the stage is refused with "Delay Time" (seen 30-12-2026).', 'The day is put into ADD_STEP; in own records it is an error before writing.'),
 ('SECT CALC_OPT', 'This key is only used when a section is made and is never given back.', 'It is not counted as a difference.'),
 ('NMAS nodal mass', 'Rotational masses that are left out ended the program on older builds.', 'They are always sent.'),
 ('STEELCODECHECK', 'Without steel combinations a window opens and blocks everything.', 'midas_steel_design needs the combinations.'),
 ('DESIGN RC CD-ANAL OCHECK', 'RC column design without a design code, and /TEMP/DESIGN/SRC/.../OCHECK, end Civil NX.', 'Never call them by hand on real work.'),
 ('LLANID SLAN MVHL MVLDID moving load order lane vehicle', 'A moving load case names its vehicles and lanes. If they are not in the model when it is written, the case is empty or refused.', 'Always written as code, lanes, vehicles, cases; a case with an unknown lane or vehicle, a vehicle without the matching code and a lane with unknown elements are refused.'),
 ('MVCD moving load code', 'Changing the moving load code opens a question about deleting results, which blocks.', 'Set it before the analysis.'),
 ('SECT vSIZE', 'Changing vSIZE of a section with PUT does not work out its stiffness again.', 'Write a new section and give it to the elements.'),
 ('ELNK vertical bearing', 'For a vertical elastic link the local x axis is vertical: the vertical stiffness is the first value (SDx).', 'The bearing tools do this; check it in own records.'),
 ('GSTP stiffness 21', 'The 21 values are 6 diagonal values first, then the others row by row.', 'Check it in own records.'),
 ('NSPR spring', 'Springs use STIFF, DIR 0 to 6 and FUNCTION; there is no key SK.', 'The key check knows the keys of the program.'),
 ('VIEW CAPTURE picture result', 'A result picture without display options, or before SET_MODE post, shows the bare model; a missing folder gives no file and no error.', 'Both are sent; the file is looked at.'),
 ('NEW large model', 'A new document can crash the program while a very large model is open, and can block when no project is open.', 'Make a checkpoint first.'),
 ('names letters', 'Names keep only letters of the Windows code page; through the API longer names were cut (cases 20, materials 16, notes 60 letters), although .mct files can hold longer ones.', 'A warning is given and the name is read back.'),
 ('LCOM read one', 'Reading one combination by a number that does not exist still gives a record.', 'The whole table is read.'),
 ('weak tables', 'Writing is known to be broken or incomplete for: '+', '.join(sorted(WEAK)), 'A warning is in the preview.')]
def risks(words=''):
    q = words.lower().split(); S = [(-sum(x in (a+' '+b).lower() for x in q), i) for i, (a, b, _) in enumerate(RISKS)]
    return [{'about': RISKS[i][0], 'what_happens': RISKS[i][1], 'what_this_server_does': RISKS[i][2]} for n, i in sorted(S) if n or not q]
