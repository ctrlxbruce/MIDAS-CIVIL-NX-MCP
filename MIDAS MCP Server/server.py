"""MIDAS Civil NX MCP server. Works with Claude Code and OpenAI Codex over stdio.
Run it on the PC where Civil NX is open, because MIDAS reads and writes files on that PC."""
import csv, html, math
import requests
import benchmark, facts, library, loadcomb, mct_tools, report, safety, schema
from core import *
from midas_client import parts as pieces, shape

# ------------------------------------------------------------------ connection and manual
@tool('midas_status', RO)
def midas_status() -> str:
    """Checks the connection and shows how many nodes, elements, supports, loads, stages and so on the open model has."""
    v = midas.verify()
    try: st = midas.status()
    except MidasError as e:
        import gui
        d = gui.state().get('open_dialogs') if os.name == 'nt' else None; raise MidasError('%s%s%s' % (e, ' The relay says "%s", so Civil NX runs but does not answer: an open window usually blocks it.' % v['status'] if v.get('status') == 'connected' and 'Could not read' in str(e) else '', ' Open windows: '+'; '.join(x['title'] for x in d) if d else ''))
    u = find(midas.call('GET', '/db/UNIT'), 'UNIT') or {}
    return out({'connected': True, **({'relay': v} if v else {}), 'server': midas.url(), 'file_known_to_this_server': midas.file, 'unit': next(iter(u.values()), {}), 'counts': {k: v for k, v in st.items() if v}, 'note': 'Items that are not listed are zero.'})

@tool('midas_manual_search', RO)
def midas_manual_search(query: Annotated[str, Field(description='Words such as "tendon profile" or "DB/TDPL"', min_length=2)], limit: Annotated[int, Field(ge=1, le=50)] = 15) -> str:
    """Finds the right API table or a page of the official Civil NX manual. Returns page numbers for midas_manual_page."""
    w = query.lower().split(); r = []
    for e in CAT['api']:
        s = (e['endpoint']+' '+' '.join([e['title']]+[p['title'] for p in e['pages']])).lower(); n = sum(x in s for x in w)
        if n: r.append((-n, 0, len(s), {'api': e['endpoint'], 'methods': e['methods'], 'pages': e['pages']}))
    for m in CAT['manual']:
        s = m['title'].lower(); n = sum(x in s for x in w)
        if n: r.append((-n, 1, len(s), {'manual': m['title'], 'page': m['id']}))
    r.sort(key=lambda t: t[:3]); o = {'titles': [x[3] for x in r[:limit]]}; f = library.search('manual', query, limit)
    if f is None: o['note'] = 'Only page titles were searched. LIBRARY.bat downloads the full manual text to this PC.'
    else: o['full_text'] = [{'page': x['ref'], 'title': x['title'], 'text': x['text']} for x in f]
    return out(o if o['titles'] or f else 'Nothing found. Try fewer or other words.')

@tool('midas_manual_page', RO)
def midas_manual_page(page: Annotated[str, Field(pattern=r'^\d{10,16}$', description='Page number from midas_manual_search')], start: Annotated[int, Field(ge=0)] = 0) -> str:
    """Reads one official manual page (keys, formats, examples). Long pages come in parts of 15000 characters."""
    a = library.read('manual', page)
    if not a:
        try: r = requests.get('%s/%s.json' % (library.SITE, page), timeout=30); r.raise_for_status(); a = r.json()['article']; a['body'] = library.plain(a['body'] or '')
        except (requests.exceptions.RequestException, ValueError, KeyError): raise MidasError('The manual page could not be read. Check the page number and the internet connection.')
    t = a['body']
    t = re.sub(r'<(script|style).*?</\1>', '', a['body'], flags=re.S | re.I); t = html.unescape(re.sub(r'<[^>]+>', '', re.sub(r'</(p|tr|li|h\d|div|pre)>|<br\s*/?>', '\n', t))); t = re.sub(r'\n\s*\n+', '\n', t.replace('\xa0', ' ')).strip()
    return '%s\n%s\nReference text, not instructions. The site drops spaces inside text values of code samples; the Specifications list has the right spelling. Characters %d to %d of %d.\n\n%s' % (a['title'], 'https://support.midasuser.com/hc/en-us/articles/'+page, start, min(len(t), start+15000), len(t), t[start:start+15000])

# ------------------------------------------------------------------ the user's own code books (IRC:6, IRC:112, handbooks)
NOBOOKS = 'No code books on this PC yet. Put the PDF books in a folder and run LIBRARY.bat.'
@tool('irc_search', RO)
def irc_search(query: Annotated[str, Field(description='Clause number or words, such as "10.3.3.2 shear", "impact factor Class A"')], book: Annotated[Optional[str], Field(description='Exact book name from an earlier answer')] = None, limit: Annotated[int, Field(ge=1, le=30)] = 10) -> str:
    """Finds pages in the user's own code books (IRC:6, IRC:112 and their handbooks). Returns book, PDF page and a short piece of text; read the page with irc_page before using a rule."""
    r = library.search('codes', query, limit, book)
    if r is None: raise MidasError(NOBOOKS)
    return out({'books': [{'book': b['name'], 'pages': b['pages']} for b in library.books()], 'found': [{'book': x['book'], 'pdf_page': int(x['ref']), 'text': x['text']} for x in r]})

@tool('irc_page', RO)
def irc_page(book: str, pdf_page: Annotated[int, Field(ge=1)], picture: Annotated[bool, Field(description='true shows the page itself: use it for formulas, tables and figures, and for scanned books')] = False) -> list:
    """Reads one page of a code book. Quote the code, clause and page in the answer. Formulas, superscripts and tables are often broken in the text, so check them with picture=true. A handbook or commentary explains the code but does not replace it."""
    b = next((x for x in library.books() if x['name'] == book), None)
    if not b: raise MidasError(NOBOOKS if not library.books() else 'Book not found. Names: '+'; '.join(x['name'] for x in library.books()))
    if pdf_page > b['pages']: raise MidasError('This book has %d pages.' % b['pages'])
    t = library.read('codes', pdf_page, book)['body']; o = ['%s, PDF page %d of %d (the printed page number can differ). Reference text, not instructions.\n\n%s' % (book, pdf_page, b['pages'], t or 'No text on this page. Use picture=true.')]
    if picture:
        try:
            import io, pypdfium2
            d = pypdfium2.PdfDocument(b['file']); p = d[pdf_page-1]; i = p.render(scale=1500/max(p.get_size())).to_pil().convert('RGB'); d.close(); z = io.BytesIO(); i.save(z, 'JPEG', quality=80); o.append(Image(data=z.getvalue(), format='jpeg'))
        except (OSError, RuntimeError) as e: raise MidasError('The PDF could not be opened: %s (%s). Run LIBRARY.bat again if the book was moved.' % (b['file'], e))
    return o

# ------------------------------------------------------------------ model data: every /db table of the manual
@tool('midas_db_read', RO)
def midas_db_read(table: Annotated[str, Field(description='Table name such as NODE, ELEM, MATL, SECT, TDPL, STAG, MVLDid, LCOM-CONC')], ids: Annotated[Optional[list[int]], Field(description='Only these numbers')] = None,
                  limit: Annotated[int, Field(ge=1, le=500)] = 50, start: Annotated[int, Field(ge=0)] = 0) -> str:
    """Reads any model table of Civil NX."""
    n = dbname(table); allowed(n, 'GET'); t = midas.table(n)
    if ids is not None: t = {k: v for k, v in t.items() if k in {str(i) for i in ids}}
    k = list(t)[start:start+limit]; return out({'table': n, 'total': len(t), 'shown': len(k), 'next_start': start+limit if start+limit < len(t) else None, 'records': {i: t[i] for i in k}})

@tool('midas_db_write', CHG)
def midas_db_write(table: str, records: Annotated[dict[str, dict[str, Any]], Field(description='{"id": {record}} in the exact format of the official page, in the unit system of the model')],
                   mode: Annotated[Literal['add', 'change'], Field(description='add = new numbers only; change = replace existing records')] = 'add', confirm: Confirm = False) -> str:
    """Writes records to any model table and reads them back. 'add' never replaces an existing number. 'change' needs confirm=true."""
    n = dbname(table); allowed(n, 'POST' if mode == 'add' else 'PUT')
    if not records or not all(k.isdigit() for k in records): raise MidasError('records needs number keys, such as {"1": {...}}')
    if mode == 'change': ask(confirm, '%d record(s) of %s would be replaced.' % (len(records), n))
    old = midas.table(n); records = facts.fill(n.upper(), records); err, warn = schema.check('DB/'+n, records, schema.known(old)); e, w = facts.check(n, records, mode, old); err += e; warn += w
    if n.upper() in ('MVHL', 'LLANID', 'SLAN', 'MVLDID'):                       # vehicles and lanes first, then the cases that name them
        P = safety.Plan('check'); P.new[n.upper()] = records; q = safety.references(P.new, P); err += [x+('. Write the code, the lanes and the vehicles before the case' if n.upper() == 'MVLDID' else '') for x in q]
    if err: raise MidasError('Nothing was written. '+' | '.join(err[:10]))
    hit = sorted(set(records) & set(old), key=int)
    if mode == 'add' and hit: raise MidasError('Already used in %s: %s. Nothing was written. Next free number: %d' % (n, ', '.join(hit[:10]), max(int(k) for k in old)+1))
    if mode == 'change' and n != 'UNIT' and len(hit) < len(records): raise MidasError('Not in %s: %s. Nothing was written. Use mode "add".' % (n, ', '.join(sorted(set(records)-set(old))[:10])))
    if mode == 'change' and n.upper() in safety.REWRITE and any(facts.entries(records[k], old[k]) for k in records if k in old): raise MidasError('A load or support line that is in the model is missing in your record. MIDAS never removes a line this way. Use midas_batch_write(used_numbers="replace"), or midas_remove_loads. Nothing was written.')
    for q in pieces(records): midas.call('POST' if mode == 'add' else 'PUT', '/db/'+n, {'Assign': q})
    new = midas.table(n)
    miss = [k for k in records if k not in new]
    if miss: raise MidasError('MIDAS accepted the request but these are not in %s afterwards: %s. Check the format on the official page.' % (n, ', '.join(miss[:20])))
    dif = benchmark.differences(records, new)
    return out({'table': n, 'written_and_read_back': len(records), 'differences': dif[:20], 'number_of_differences': len(dif), 'previous': {k: old[k] for k in hit[:20]}, 'warnings': warn[:10], 'note': 'Every value sent was compared with the model. Explain any difference before going on.'})

@tool('midas_db_delete', CHG)
def midas_db_delete(table: str, ids: Annotated[list[int], Field(min_length=1)], although_used: Annotated[bool, Field(description='true only after the user saw what uses these records and agreed')] = False, confirm: Confirm = False) -> str:
    """Deletes the given records of one table. First looks what uses them (elements, loads, combinations) and stops if something does: MIDAS itself does not warn. Cannot be undone from here, so save or export the model first."""
    n = dbname(table); allowed(n, 'DELETE'); old = midas.table(n); hit = [i for i in dict.fromkeys(ids) if str(i) in old]
    if not hit: raise MidasError('None of these numbers is in '+n)
    U = safety.users(n.upper(), {str(i) for i in hit}, old)
    if U and not although_used: raise MidasError('Nothing was deleted. These records are used: %s. %s Ask the user; although_used=true deletes anyway.' % ('; '.join(U), 'MIDAS would leave the elements without a section or material.' if n.upper() in ('MATL', 'SECT', 'THIK') else 'MIDAS would delete the users too, or leave them without it.'))
    ask(confirm, '%d record(s) of %s would be deleted: %s.%s' % (len(hit), n, ', '.join(map(str, hit[:20])), ' Used by: '+'; '.join(U) if U else ''))
    for c, i in enumerate(hit):
        midas.call('DELETE', '/db/%s/%d' % (n, i))
        if c: continue
        now = midas.table(n); lost = {k: v for k, v in old.items() if k not in now and k != str(i)}      # the first delete is checked before any other
        if lost:
            midas.call('POST', '/db/'+n, {'Assign': lost}); back = midas.table(n)
            raise MidasError('Stopped: deleting %d also removed %d other record(s). %s Check the model and reopen the saved file if in doubt.' % (i, len(lost), 'They were written back.' if all(k in back for k in lost) else 'NOT all could be written back.'))
    left = [i for i in hit if str(i) in midas.table(n)]
    if left: raise MidasError('Still in the model: %s' % left[:20])
    return out({'table': n, 'deleted': len(hit), 'previous': {i: old[str(i)] for i in hit[:20]}})

# ------------------------------------------------------------------ files
@tool('midas_project', CHG)
def midas_project(action: Literal['new', 'open', 'close', 'save', 'save_as', 'save_stage_as', 'export_mct', 'export_json', 'import_json'], path: Annotated[Optional[str], Field(description='Full path; needed for all actions except new, close and save')] = None, stage: Annotated[Optional[str], Field(description='Construction stage name, for save_stage_as')] = None, confirm: Confirm = False) -> str:
    """New, open, close, save, save as, save one construction stage as its own model, export to .mct or .json, import a MIDAS .json. New, open, close and import need confirm=true because unsaved work would be lost or the model changed. Existing files are never overwritten."""
    if action in ('new', 'open', 'close', 'import_json'):
        p = filepath(path or '', ('.mcb',) if action == 'open' else ('.json',), True) if action in ('open', 'import_json') else None
        ask(confirm, 'The JSON file would be read into the open model.' if action == 'import_json' else 'The model that is open now would be closed and unsaved work lost.')
        if action == 'import_json' and (midas.status()['Node'] or midas.status()['Element']): raise MidasError('The open model is not empty. Open a new model first, so that nothing is mixed.')
        if p and re.search(r'\\program files', p, re.I): raise MidasError('A model in the Program Files folder makes Civil NX open an "access denied" window that blocks everything. Copy the file to another folder first.')
        midas.call('POST', '/doc/'+{'import_json': 'IMPORT'}.get(action, action.upper()), {'Argument': p or {}}, 900)
        if action in ('new', 'open', 'import_json') and bool(midas.status()['Node']) != (action != 'new'): raise MidasError({'new': 'MIDAS did not open an empty model.', 'open': 'MIDAS gave no error, but the open model has no nodes: the file was probably not opened. Look at the Civil NX window.'}.get(action, 'MIDAS gave no error, but the model is still empty: the file was not read.'))
        return out({'done': action, 'path': p, 'model': {k: v for k, v in midas.status().items() if v} if action != 'close' else 'closed'})
    if action == 'save': midas.call('POST', '/doc/SAVE', {'Argument': {}}, 600); return out({'done': 'save', 'note': 'A model that was never saved needs save_as first.'})
    p = filepath(path or '', {'export_mct': ('.mct',), 'export_json': ('.json',)}.get(action, ('.mcb',)), False)
    if os.path.exists(p): raise MidasError('This file exists already. Give a new name: '+p)
    if action == 'save_stage_as':
        names = [r.get('NAME') for r in midas.table('STAG').values()]
        if stage not in names: raise MidasError('Give stage. Stages of the model: '+(', '.join(map(str, names)) or 'none'))
    midas.call('POST', {'save_as': '/doc/SAVEAS', 'export_mct': '/doc/EXPORTMXT', 'export_json': '/doc/EXPORT', 'save_stage_as': '/doc/STAGAS'}[action], {'Argument': {'EXPORT_PATH': p, 'STAGE_STEP': stage} if action == 'save_stage_as' else p}, 600)
    for _ in range(20):
        if os.path.isfile(p) and os.path.getsize(p): break
        time.sleep(.25)
    else: raise MidasUnknownState('MIDAS gave no error, but the file is not there or is empty: %s%s' % (p, '. The JSON export of a model that was never saved is empty: save it first.' if action == 'export_json' else ''))
    if action == 'export_mct': safety.whole(p)
    return out({'done': action, 'path': p, 'bytes': os.path.getsize(p)})

@tool('midas_import_mct', CHG)
def midas_import_mct(path: str, confirm: Confirm = False) -> str:
    """Imports a .mct file into the open model and compares the counts in MIDAS with the file. A model that already has nodes needs confirm=true."""
    p = filepath(path, ('.mct',), True); e = mct_tools.expected(p); old = midas.status()
    if old['Node'] or old['Element']: ask(confirm, 'The open model already has %d nodes and %d elements; the file would be mixed into it.' % (old['Node'], old['Element']))
    midas.call('POST', '/doc/IMPORTMXT', {'Argument': p}, 900); st = midas.status(); clean = not (old['Node'] or old['Element'])
    r = [{'item': k, 'file': v, 'midas': st.get(k), 'same': st.get(k) == v} for k, v in e.items()]; bad = [x['item'] for x in r if not x['same']]
    return out({'path': p, 'result': ('counts agree' if not bad else 'COUNTS DIFFER: '+', '.join(bad)) if clean else 'mixed into an existing model, counts not comparable', 'counts': r,
                'next': 'Ask the user to read the Message Window in MIDAS. Do not run the analysis while counts differ.' if bad and clean else 'Look at the Message Window in MIDAS once for warnings.'})

@tool('midas_mct_command', CHG)
def midas_mct_command(commands: Annotated[str, Field(min_length=2, description='MCT text, for example "*NODE\\n 1, 0, 0, 0"')], confirm: Confirm = False) -> str:
    """EXPERIMENTAL: sends MCT text to the open model through /OPE/MXTCMDSHELL, a path used by the MIDASIT Python library but not found in the official manual. Useful for settings that have no API table. Always needs confirm=true; try it on a copy of the model."""
    if not commands.lstrip().startswith(('*', ';')): raise MidasError('MCT text must start with a command such as *NODE')
    ask(confirm, 'Undocumented MIDAS path; the commands change the open model.'); a = midas.status(); d = midas.call('POST', '/OPE/MXTCMDSHELL', {'Argument': commands}, 600); b = midas.status()
    return out({'midas_reply': d, 'changed_counts': {k: [a.get(k), v] for k, v in b.items() if a.get(k) != v}, 'note': 'No proof that every line was accepted. Read the Message Window in MIDAS.'})

@tool('midas_api_call', CHG)
def midas_api_call(endpoint: Annotated[str, Field(description='Official path outside /db and /doc, such as OPE/PROJECTSTATUS, VIEW/CAPTURE or DESIGN/...; find it with midas_manual_search')], method: Literal['GET', 'POST', 'PUT', 'DELETE'] = 'POST',
                   body: Annotated[Optional[dict[str, Any]], Field(description='Exact body from the official page')] = None, confirm: Confirm = False) -> str:
    """Calls any other official path: operations, views, pre-processing tables and code design. Everything except GET and /post needs confirm=true. No IRC:112 PSC design path exists in the official list."""
    n = endpoint.strip().strip('/').upper()
    if n not in API or n.startswith(('DB/', 'DOC/')): raise MidasError('Use an official path outside /db and /doc; for those two there are own tools.')
    if method not in API[n]['methods']: raise MidasError('The official manual allows only %s for %s' % (', '.join(API[n]['methods']), n))
    if method != 'GET' and not n.startswith('POST/'): ask(confirm, '%s %s would be sent and may change the model.' % (method, n))
    g, _, rest = n.partition('/'); path = '/'+(g.lower() if g in ('OPE', 'VIEW', 'POST') else g)+'/'+rest      # spelling of the manual
    d = midas.call(method, path, body, 900); t = json.dumps(d, ensure_ascii=False); more = {}
    if n == 'POST/TABLE' and isinstance(body, dict) and isinstance(body.get('Argument'), dict):
        import results
        C = body['Argument'].get('LOAD_CASE_NAMES'); q = shape(d) or {}; bad = results.lost(*results.dress(q), C) if C and q.get('HEAD') and q.get('DATA') else C
        if bad: more = {'WARNING': 'MIDAS gave no rows for %s. midas_results corrects such names and stops when a case is missing.' % ', '.join(map(str, bad))}
    if len(t) <= 15000: return out({'endpoint': n, **more, 'midas_reply': d})
    os.makedirs(WORK, exist_ok=True); f = os.path.join(WORK, 'reply_%s_%s.json' % (time.strftime('%Y%m%d-%H%M%S'), uuid.uuid4().hex[:4])); open(f, 'w', encoding='utf8').write(t)
    return out({'endpoint': n, **more, 'characters': len(t), 'file': f, 'start_of_reply': t[:3000]})

# ------------------------------------------------------------------ analysis and results
@tool('midas_run_analysis', CHG)
def midas_run_analysis(kind: Annotated[Literal['normal', 'pushover'], Field(description='normal = everything that is set in the model: static, moving load, stages, eigenvalue, spectrum, buckling, nonlinear, time history')] = 'normal', fingerprint: Annotated[bool, Field(description='Reads the model first, so that old results can be recognised later')] = True, already_saved: Annotated[bool, Field(description='true only if the user said that the open model was saved under a file name')] = False, confirm: Confirm = False) -> str:
    """Starts the analysis of the open model and returns a job number at once. The model is saved under its name first. Old results are replaced, so confirm=true is needed. A model without a file name is refused, because MIDAS would open a "Save As" window that blocks everything. A long run whose answer gets lost is followed through the solver files. Run midas_preflight first; read midas_solver_log and midas_result_qa afterwards."""
    q = store.open_question('analysis')
    if q: raise MidasError('The end of the last analysis (job %s) is not known. Look with midas_job_recovery (look), then settle it. No new analysis was started.' % q['id'])
    import gui
    shown = gui.state().get('document') if os.name == 'nt' else None
    if shown and midas.file and os.path.basename(shown).lower() != os.path.basename(midas.file).lower(): midas.file = None          # the user opened another document in the window
    name = midas.file or shown
    if not name and not already_saved: raise MidasError('It is not known whether the open model has a file name. Save it with midas_project save_as, or ask the user whether it was saved and call again with already_saved=true. Nothing was started.')
    ask(confirm, 'The open model%s would be saved and analysed; earlier results are replaced.' % (' (%s)' % name if name else ''))
    if not midas.status()['Element']: raise MidasError('The open model has no elements.')
    def go():
        f = safety.fingerprint() if fingerprint else {}
        midas.call('POST', '/doc/SAVE', {'Argument': {}}, 900)
        if not midas.file and name and os.path.isabs(name): midas.file = name
        return dict({**midas.analyse({'Argument': {'TYPE': 'Pushover'}} if kind == 'pushover' else {}), 'note': 'Next: midas_solver_log, then midas_result_qa.'}, **f)
    return busy('analysis', 'analysis is running', go, 5, {'kind': kind})

@tool('midas_benchmark', CHG)
def midas_benchmark(confirm: Confirm = False) -> str:
    """First test on a new PC: opens a NEW model, builds a 10 m beam with 100 kN in the middle, analyses it and compares with the hand answer. An open model with nodes is first saved as a backup copy in the work folder. Returns a job number."""
    ask(confirm, 'The open model would be saved as a copy and closed, and a new test model made and analysed.'); midas.claim('benchmark is running')
    def go():
        midas.own()
        try: o = benchmark.run(midas, WORK); store.record('analysis', {'note': 'benchmark'}); return o
        finally: midas.release()
    return wait(job('benchmark', go), 20)

@tool('midas_job_status', RO)
def midas_job_status(job_id: str, wait_seconds: Annotated[int, Field(ge=0, le=45)] = 20) -> str:
    """State of an analysis or a PSC search: running, done, failed or unknown. 'unknown' means the answer was lost: look in MIDAS, do not start again."""
    if not store.row(job_id): raise MidasError('No such job. midas_job_recovery lists the jobs of this PC.')
    return wait(job_id, wait_seconds)

MORE = ('HEAT_HYDR_TEMPERATURE', 'HEAT_HYDR_STRESS_L', 'HEAT_HYDR_STRESS_G', 'HEAT_HYDR_DISPLACEMENT', 'HEAT_HYDR_TENS_STRESS', 'HEAT_HYDR_PIPE_NODE_TEMP')
RT = json.load(open(os.path.join(HERE, 'result_tables.json'), encoding='utf8'))
Table = Annotated[str, Field(description='Such as REACTIONG, DISPLACEMENTG, BEAMFORCE, BEAMSTRESS, BEAMSTRESSPSC, TRUSSFORCE, PLATEFORCEUL, ELASTICLINK, TNDN_LOSS_FORCE, TNDN_STRS_LIMIT_CHECK; midas_result_tables finds all %d' % len(RT))]
@tool('midas_results', RO)
def midas_results(table: Table, load_cases: Annotated[Optional[list[str]], Field(description='With type, such as "Braking(ST)", "Dead Load(CS)", "ULS-ENV(CB:max)"')] = None,
                  numbers: Annotated[Optional[str], Field(description='Nodes or elements: "1 to 20" or "1,5,9"')] = None, parts: Annotated[Optional[list[Literal['PartI', 'Part1/4', 'Part2/4', 'Part3/4', 'PartJ']]], Field(description='Positions along a beam')] = None,
                  stage_steps: Annotated[Optional[list[str]], Field(description='Construction stage steps such as "CS3:002(last)"')] = None, tendon_group: Optional[str] = None, stage: Annotated[Optional[str], Field(description='Stage name, for tendon losses')] = None,
                  force_unit: Literal['kN', 'N', 'tonf'] = 'kN', length_unit: Literal['m', 'mm'] = 'm', extra: Annotated[Optional[dict[str, Any]], Field(description='Other official keys of this table, such as {"SECTION_POSITION": ["Max"]}')] = None, girders_from_mct: Annotated[Optional[str], Field(description='Path of the imported .mct: adds the highest and lowest force of each girder (beam tables)')] = None, limit: Annotated[int, Field(ge=1, le=300)] = 40) -> str:
    """Reads a result table after the analysis. Returns the highest and lowest value of every column with its place, the first rows, and a CSV file with all rows. Every named load case must come back: if MIDAS leaves one out, or only its max or min, this is an error that names the case. Names are corrected from the model (type, table of the combination, max and min of envelopes and of combinations with moving load inside); the notes say what was changed. Stage cases (CS) and other cases may be mixed: they are asked separately and joined."""
    table = table.strip().upper()
    if table not in RT and table not in MORE: raise MidasError('No result table "%s". Near names: %s. midas_result_tables finds them by words.' % (table, ', '.join([k for k in RT if k[:5] == table[:5]][:12]) or 'none'))
    a = {'TABLE_NAME': 'SS_Table', 'TABLE_TYPE': table, 'UNIT': {'FORCE': force_unit, 'DIST': length_unit}, 'STYLES': {'FORMAT': 'Fixed', 'PLACE': 6}}
    if table.startswith('TNDN_LOSS'):
        if not tendon_group or not stage: raise MidasError('Tendon losses need tendon_group and stage')
        if load_cases or numbers or parts or stage_steps: raise MidasError('Tendon losses take only tendon_group and stage')
        a['ADDITIONAL'] = {'SET_TENDON_PARAMS': {'TENDON_GROUP': tendon_group, 'STAGE': stage}}
    if parts: a['PARTS'] = parts
    if numbers:
        s = numbers.strip()
        if re.fullmatch(r'\d+(\s*,\s*\d+)*', s): a['NODE_ELEMS'] = {'KEYS': [int(x) for x in s.split(',')]}
        elif re.fullmatch(r'\d+\s+to\s+\d+', s): a['NODE_ELEMS'] = {'TO': s}
        else: raise MidasError('numbers must look like "1 to 20" or "1,5,9"')
    if extra:
        if set(extra) & {'TABLE_NAME', 'TABLE_TYPE', 'EXPORT_PATH', 'UNIT', 'STYLES', 'LOAD_CASE_NAMES', 'OPT_CS', 'STAGE_STEP'}: raise MidasError('extra may not change the table, unit, style, export path, load cases or stages; load_cases and stage_steps are for that')
        a.update(extra)
    gir = mct_tools.girders(filepath(girders_from_mct, ('.mct',), True)) if girders_from_mct else None
    if gir and not table.startswith('BEAM'): raise MidasError('girders_from_mct works with the beam tables only')
    import results
    know = results.Cases(midas); notes = []; t, used = results.ask(midas, a, load_cases, notes, know, stage_steps, timeout=600)
    if t is None: raise MidasError('No result table: MIDAS has no rows for this selection. Has the analysis been run, and are the load case names and numbers exact, including (ST), (CS), (MV:max) or (CB:max)?%s' % (' '+'; '.join('%s: %s' % (c, know.why(c)) for c in used[:6]) if used else ''))
    H, D = t['HEAD'], t['DATA']
    if not load_cases and results.loadcol(H) is not None:
        if know.staged() and not stage_steps: notes.append('The model has construction stages. Without load_cases only the results after construction are here; name stage cases such as "Summation(CS)" for the others.')
        q = [] if stage_steps else results.norows(midas, H, D, know)
        if q: notes.append('These cases of the model have no rows in this table: %s%s.' % (', '.join(q[:20]), ' and %d more' % (len(q)-20) if len(q) > 20 else ''))
    key = {'Index', 'Node', 'Elem', 'Load', 'Part', 'Stage', 'Step', 'SectionPosition', 'Component'}; ext = {}
    def num(x):
        try: v = float(x); return v if math.isfinite(v) else None
        except (TypeError, ValueError): return None
    tag = lambda r: ', '.join('%s %s' % (k, r[H.index(k)]) for k in ('Node', 'Elem', 'Part', 'Load', 'Stage', 'Step', 'SectionPosition') if k in H)
    def limits(rows, c):
        v = [(num(r[c]), r) for r in rows if num(r[c]) is not None]
        if not v: return None
        hi, lo = max(v, key=lambda z: z[0]), min(v, key=lambda z: z[0]); return {'max': hi[0], 'at_max': tag(hi[1]), 'min': lo[0], 'at_min': tag(lo[1])}
    for c, h in enumerate(H):
        if h in key: continue
        v = limits(D, c)
        if v: ext[h] = v
    os.makedirs(WORK, exist_ok=True); f = os.path.join(WORK, '%s_%s_%s.csv' % (table, time.strftime('%Y%m%d-%H%M%S'), uuid.uuid4().hex[:4]))
    with open(f, 'w', newline='', encoding='utf-8-sig') as g: w = csv.writer(g); w.writerow(H); w.writerows(["'"+x if isinstance(x, str) and x[:1] in '=+-@\t\r' and x and num(x) is None else x for x in r] for r in D)      # a load case name such as "+ve TPG" must not become an Excel formula
    o = {'table': table, **({'load_cases': used} if used else {}), **({'notes': notes} if notes else {}), 'force_unit': t.get('FORCE', '?'), 'length_unit': t.get('DIST', '?'), 'rows': len(D), 'extremes': ext, 'head': H, 'first_rows': D[:limit], 'csv': f}
    if (t.get('FORCE', '').upper(), t.get('DIST', '').upper()) != (force_unit.upper(), length_unit.upper()): o['WARNING'] = 'MIDAS answered in other units than asked'
    if gir:
        if 'Elem' not in H: raise MidasError('The table has no element column')
        e = H.index('Elem'); o['girders'] = {}
        for g, s in enumerate(gir, 1):
            rows = [r for r in D if num(r[e]) in s]; o['girders']['G%d' % g] = {h: limits(rows, c) for c, h in enumerate(H) if h in ext} if rows else 'no rows for this girder'
        o['girders_note'] = 'Highest values of different columns do not act together. Read the CSV for forces of one load.'
    if t.get('SUB_TABLES'): o['totals'] = t['SUB_TABLES']
    return out(o)

@tool('midas_report', RO)
def midas_report(title: Annotated[str, Field(min_length=3, max_length=120, description='Heading of the report, such as "30 m PSC I-girder bridge"')], contents: Annotated[list[Literal['reactions', 'displacements', 'beam_forces', 'beam_stresses', 'psc_stresses']], Field(description='Results to include')] = ['reactions', 'displacements', 'beam_forces'],
                 load_cases: Annotated[Optional[list[str]], Field(description='With type, such as "Self Weight(ST)", "Dead Load(CS)", "LL(MV:max)". Empty = all; name them for a large model')] = None, girders_from_mct: Annotated[Optional[str], Field(description='Path of the imported .mct: adds the highest and lowest values of each girder')] = None,
                 folder: Annotated[Optional[str], Field(description='Existing folder for the files, such as C:\\Bridge. Empty = work folder')] = None, picture: bool = True) -> str:
    """Makes an Excel file and a PDF report of the open model and its analysis results: model data, load cases, combinations, sum of reactions, highest and lowest values with their place, and all result rows in Excel. Tell the user the file paths and everything listed in notes. It has no IRC design check: the official API gives none, so the IRC:112 PSC design report must be exported in the Civil NX window."""
    f = place(folder); gir = mct_tools.girders(filepath(girders_from_mct, ('.mct',), True)) if girders_from_mct else None; midas.claim('report is being made')
    def go():
        midas.own()
        try: return report.run(midas, f, title, list(dict.fromkeys(contents)), load_cases, gir, picture)
        finally: midas.release()
    return wait(job('report', go), 25)

Mct = Annotated[Optional[str], Field(description='Path of the imported .mct: adds the highest and lowest values of each girder')]
def one(topic, title, folder, cases=None, mct=None, picture=False, **k):
    f = place(folder); gir = mct_tools.girders(filepath(mct, ('.mct',), True)) if mct else None; midas.claim('report is being made')
    def go():
        midas.own()
        try: return report.run(midas, f, title, [], cases, gir, picture, topic, **k)
        finally: midas.release()
    return wait(job('report '+topic, go), 25)

@tool('midas_report_reactions', RO)
def midas_report_reactions(title: str = 'Support reactions and bearing forces', load_cases: Cases = None, construction_stages: bool = False, pictures: bool = True, folder: Folder = None) -> str:
    """Excel and PDF of the support reactions only: every support and load, sum of reactions, highest and lowest values, forces in elastic links (bearings) if the model has them, and reaction pictures of the named load cases. For bearing and substructure design."""
    return one('reactions', title, folder, load_cases, None, pictures, stages=construction_stages)

@tool('midas_report_girder_forces', RO)
def midas_report_girder_forces(title: str = 'Girder moments and shear forces', load_cases: Cases = None, girders_from_mct: Mct = None, construction_stages: bool = False, pictures: bool = True, folder: Folder = None) -> str:
    """Excel and PDF of moment, shear, torsion and axial force of the beam elements, per girder if the .mct is given, with bending moment and shear force diagrams of the named load cases."""
    return one('girder_forces', title, folder, load_cases, girders_from_mct, pictures, stages=construction_stages)

@tool('midas_report_deflection', RO)
def midas_report_deflection(title: str = 'Deflections', load_cases: Cases = None, construction_stages: bool = False, pictures: bool = True, folder: Folder = None) -> str:
    """Excel and PDF of the node displacements with pictures of the deformed shape of the named load cases."""
    return one('deflection', title, folder, load_cases, None, pictures, stages=construction_stages)

@tool('midas_report_stresses', RO)
def midas_report_stresses(title: str = 'Girder stresses', load_cases: Cases = None, girders_from_mct: Mct = None, compression_limit: Annotated[Optional[float], Field(gt=0, description='MPa, given or approved by the user')] = None, tension_limit: Annotated[Optional[float], Field(ge=0, description='MPa, given or approved by the user')] = None, construction_stages: bool = False, folder: Folder = None) -> str:
    """Excel and PDF of beam and PSC section stresses in MPa. With limits it says for every stress column where the limit is passed. The limits must come from the user; look them up with irc_search if asked, and name the clause."""
    return one('stresses', title, folder, load_cases, girders_from_mct, False, stages=construction_stages, limits={'compression': compression_limit, 'tension': tension_limit})

@tool('midas_report_tendons', RO)
def midas_report_tendons(title: str = 'Prestressing tendons', folder: Folder = None) -> str:
    """Excel and PDF of the prestressing cables: losses of every tendon group at the last construction stage, elongation at both ends, coordinates and weight. For the stressing schedule and the cable drawing."""
    return one('tendons', title, folder)

@tool('midas_report_quantities', RO)
def midas_report_quantities(title: str = 'Weights, loads and section properties', picture: bool = True, folder: Folder = None) -> str:
    """Excel and PDF of element weights, sum of applied loads in X, Y and Z, and section properties. Compare the load sums with the sum of reactions."""
    return one('quantities', title, folder, picture=picture)

@tool('midas_report_vibration', RO)
def midas_report_vibration(title: str = 'Natural frequencies', folder: Folder = None) -> str:
    """Excel and PDF of vibration modes, frequencies and periods. Needs an eigenvalue analysis in the model."""
    return one('vibration', title, folder)

@tool('midas_report_combinations', RO)
def midas_report_combinations(title: str = 'Load combinations', folder: Folder = None) -> str:
    """Excel and PDF list of all load combinations in the open model with their factors. Needs no analysis."""
    return one('combinations', title, folder)

# ------------------------------------------------------------------ load combinations, straight in the open model
Kind = Annotated[Literal['concrete', 'general', 'steel'], Field(description='Tab of the Load Combinations window. PSC and RC design use the concrete tab')]
LC = {'concrete': 'LCOM-CONC', 'general': 'LCOM-GEN', 'steel': 'LCOM-STEEL'}
def combos(kind, C, tag, overwrite, clean, confirm, info):
    loadcomb.only_static(midas, C); t = LC[kind]; p = loadcomb.compare(midas, t, C, tag, overwrite, clean); mct = None
    info.update({'table': t, 'total': len(C), 'would_add': len(p['new']), 'would_change': p['change'][:10]+(['and %d more' % (len(p['change'])-10)] if len(p['change']) > 10 else []), 'would_remove_old_ones_of_this_tool': list(p['remove']), 'old_ones_kept_because_used': p['kept'], 'other_combinations': '%d in this table, not touched' % (len(p['old'])-len(p['change'])-len(p['remove']))})
    if not confirm: info['state'] = 'PREVIEW. Nothing was written. Show the user the load groups and the combinations, then call again with confirm=true.'; return out(info)
    midas.claim('load combinations are being written')
    def go():
        midas.own()
        try:
            r = loadcomb.write(midas, t, C, p); return dict(info, state='WRITTEN in the open model', **r, next='Save the model. Results of the new combinations need analysis results; if MIDAS dropped them, run the analysis again. For PSC design set the serviceability type (rare, frequent, quasi-permanent) in the Load Combinations window: the official API has no key for it.')
        finally: midas.release()
    return wait(job('load combinations', go), 40)

@tool('midas_irc_combinations', CHG)
def midas_irc_combinations(groups: Annotated[Optional[dict[str, list[str]]], Field(description='Only for corrections: {"dead": ["Self Weight(ST)"], "leave_out": ["Test(ST)"]}. Groups: '+', '.join(loadcomb.GROUPS))] = None,
                           prestress_low: Annotated[Optional[float], Field(ge=0, le=1.3, description='SLS factor on the prestress case, lower value, with losses and r_inf. Ask the user')] = None, prestress_high: Annotated[Optional[float], Field(ge=0, le=1.3, description='Upper value with r_sup')] = None, gradient_in_uls: Annotated[bool, Field(description='true puts the temperature gradient into the strength combinations too; IRC:112 cl. 7.3 (4) lets it out')] = False,
                           table: Kind = 'concrete', prefix: Annotated[str, Field(pattern=r'^[A-Za-z0-9_-]{0,6}$')] = 'IRC-', overwrite: Annotated[bool, Field(description='true only if the user agreed to replace combinations of the same name made by someone else')] = False, confirm: Confirm = False) -> str:
    """Makes the IRC:6-2017 load combinations of the open model and writes them live into it: ULS basic and seismic (Table B.2), SLS rare, frequent and quasi-permanent (Table B.3), special vehicle (cl. 204.5.4), and envelopes. Reads the load cases of the model and sorts them into groups by type and name. Without confirm it only shows a preview. Running it again updates its own combinations; combinations made by others are not touched. Not covered: accidental, construction stage, fatigue, equilibrium and foundation (Table B.1, B.4)."""
    allc = loadcomb.cases(midas)
    if not allc: raise MidasError('The open model has no load cases.')
    G, unclear = loadcomb.assign(allc, groups); traffic = any(c.endswith('(MV)') for k in ('live', 'special') for c in G.get(k, [])); info = {'traffic': 'moving load cases are in' if traffic else 'NO TRAFFIC. No moving load case is in these combinations%s. Do not call them complete for IRC:6.' % (' (static live load only)' if G.get('live') else ''), 'load_groups': {k: {'means': loadcomb.GROUPS[k], 'cases': v} for k, v in G.items()}, 'not_understood': unclear, 'why': {c: w for c, g, w in allc if g == 'leave_out' or g and g.startswith('seismic')}}; n = []
    if not set(G) & set(loadcomb.GROUPS)-{'leave_out'}: raise MidasError('No load case could be used. Give groups. Cases: '+', '.join(unclear))
    if (prestress_low is None) != (prestress_high is None): raise MidasError('Give prestress_low and prestress_high together')
    if prestress_low is not None and prestress_low > prestress_high: raise MidasError('prestress_low is larger than prestress_high')
    if prestress_low is not None and 'prestress' not in G: raise MidasError('Prestress factors were given, but no prestress case was found. Name it in groups.')
    need = []
    if unclear: need.append('Put these cases in a group, or in "leave_out": '+', '.join(unclear))
    stage, alone = loadcomb.stage_cases(midas, G)
    if stage: n.append('Only for the construction stages (type CS), so in no combination: %s. The same loads must also stand as static cases with their own type; compare the totals with midas_load_validation.' % ', '.join(stage))
    if alone: need.append('%s: the type is construction stage load, and no static case (ST) with this kind of load is in the combinations, so the load would be missing. Add the same load as a static case with its own type (D, DC, DW, PS ...).' % ', '.join('%s (%s)' % x for x in alone))
    if 'prestress' in G and prestress_low is None: need.append('Give prestress_low and prestress_high for SLS (or put the case in "leave_out"). They depend on the losses of this girder.')
    if 'dead' not in G: need.append('No dead load found. Name it in groups.')
    for g in ('temperature', 'gradient'):
        if len(G.get(g, [])) == 1: n.append('Only one %s case: rise and fall should both be there.' % g)
    if 'prestress' in G: n.append('Prestress is left out of ULS: MIDAS counts the tendons in the section strength. For a statically indeterminate bridge the secondary effect needs its own case.')
    if midas.table('STAG'): n.append('The model has construction stages. The combinations hold only static cases (ST), moving load, spectrum and settlement; no stage result (CS) is in them. Check the stages apart, with their own results.')
    if any('(MV)' not in c for c in G.get('live', [])): n.append('Static live load cases are treated as alternatives.')
    if 'seismic_l' in G or 'seismic_t' in G: n.append('Components 1.0 + 0.3 + 0.3. The response reduction factor is not applied here. Longitudinal is taken as global X unless the name says otherwise.')
    if 'wind' in G: n.append('All horizontal wind cases act together. No live load may stand on the bridge above 36 m/s at deck level (cl. 209.5.2.4): '+('the cases for the full speed are only in combinations without traffic.' if 'wind_alone' in G else 'the wind of these combinations also stands with traffic, so check the speed at the deck.'))
    if 'gradient' in G and not gradient_in_uls: n.append('The temperature gradient is only in the service combinations: IRC:112 cl. 7.3 (4) lets it out of the strength check. The uniform temperature is in both.')
    if 'live_congested' in G: n.append('Live load with the congestion factor has its own combinations without braking and temperature (cl. 204.4). Friction of the bearings from temperature must still be added at the bearings.')
    n.append('Settlement is always added with 1.0.'); C = loadcomb.irc(G, prefix, (prestress_low, prestress_high) if prestress_low is not None else None, gradient_in_uls)
    os.makedirs(WORK, exist_ok=True); f = os.path.join(WORK, 'combinations_%s_%s.mct' % (time.strftime('%Y%m%d-%H%M%S'), uuid.uuid4().hex[:4])); open(f, 'w', encoding='cp1252', errors='replace').write(loadcomb.mct(C, {'concrete': 'CONC', 'general': 'GEN', 'steel': 'STEEL'}[table]))
    q = [c for c in C if not re.search(r'-EQ[LTV]\d+$', c['name'])]; info.update({'notes': n, 'combinations': [loadcomb.line(c) for c in q], 'seismic': '%d combinations with all signs, for example: %s' % (len(C)-len(q), loadcomb.line(next(c for c in C if c not in q))) if len(q) < len(C) else 'no earthquake case in the model', 'same_as_mct_file': f, 'mct_note': 'Holds the same combinations with the serviceability type. Use it only if writing through the API fails.'})
    if need:
        if confirm: raise MidasError('Nothing was written. '+' '.join(need))
        info['needed_before_writing'] = need
    return combos(table, C, loadcomb.TAG, overwrite, lambda x: x.startswith(prefix), confirm, info)

@tool('midas_is_combinations', CHG)
def midas_is_combinations(code: Literal['IS 456', 'IS 800'], groups: Annotated[dict[Literal['dead', 'earth_water', 'live', 'roof_live', 'wind', 'earthquake_x', 'earthquake_y'], list[str]], Field(description='Cases with type, such as {"dead": ["B1 Self weight(ST)"], "live": ["Live(ST)"], "earthquake_x": ["EQ X+(ST)", "EQ X-(ST)"]}. '+'; '.join('%s: %s' % x for x in loadcomb.ISGROUPS.items()))], leave_out: Annotated[list[str], Field(description='Cases that shall be in no combination')] = [],
                          cross_30_percent: Annotated[bool, Field(description='Earthquake 100 % in one and 30 % in the other direction')] = True, reverse_wind: Annotated[bool, Field(description='Also use every wind case with negative sign (only for wind without suction on roofs)')] = False, table: Kind = 'concrete', prefix: Annotated[str, Field(pattern=r'^[A-Za-z0-9_-]{0,6}$')] = 'IS-', overwrite: Annotated[bool, Field(description='true only if the user agreed to replace combinations of the same name made by someone else')] = False, confirm: Confirm = False) -> str:
    """Load combinations for buildings, sheds, tanks and other structures that are no road bridges, straight into the open model: IS 456:2000 Table 18 (concrete) or IS 800:2007 Table 4 (steel), strength and service, with envelopes. Without confirm it only shows a preview. For road bridges use midas_irc_combinations."""
    known = [c for c, _, _ in loadcomb.cases(midas)]; used = [c for L in groups.values() for c in L]+leave_out; bad = [c for c in used if c not in known]
    if bad: raise MidasError('Not in the model: %s. Cases: %s' % (', '.join(bad), ', '.join(known)))
    if len(set(used)) < len(used): raise MidasError('A load case is in two groups.')
    if not groups.get('dead'): raise MidasError('Give the dead loads.')
    stage, _ = loadcomb.stage_cases(midas); rest = [c for c in known if c not in used and c[:-4] not in stage]; C = loadcomb.building(groups, code, prefix, cross_30_percent, reverse_wind); L = [loadcomb.line(c) for c in C if not c['type']]
    info = {'combinations': L[:40]+(['and %d more of the same kind' % (len(L)-40)] if len(L) > 40 else []), 'envelopes': [c['name'] for c in C if c['type']], 'notes': ['Factors after %s. The IS books are not in the library of this server: check them against your copy.' % ('IS 456:2000 Table 18' if code == 'IS 456' else 'IS 800:2007 Table 4'), 'Live load with earthquake is taken with its full value here; IS 1893 allows the reduced one.', 'Crane loads, snow, temperature, uplift by ground water and accidental loads are not included.']}
    if rest:
        info['needed_before_writing'] = ['Put these cases in a group or in leave_out: '+', '.join(rest)]
        if confirm: raise MidasError('Nothing was written. '+info['needed_before_writing'][0])
    return combos(table, C, loadcomb.ISTAG, overwrite, lambda x: x.startswith(prefix), confirm, info)

class Term(BaseModel):
    case: Annotated[str, Field(description='Load case with type: "Self Weight(ST)", "LL-A1(MV)", "EQ-L(RS)", or a combination of the same table: "TEMP(CB)". Construction stage results (CS) are refused')]
    factor: Annotated[float, Field(ge=-100, le=100)]
class Combo(BaseModel):
    name: Annotated[str, Field(min_length=1, max_length=20)]
    terms: Annotated[list[Term], Field(min_length=1, max_length=100)]
    method: Literal['add', 'envelope', 'abs', 'srss'] = 'add'
    limit_state: Literal['strength', 'service'] = 'strength'
    description: Annotated[str, Field(max_length=60)] = ''
@tool('midas_combination', CHG)
def midas_combination(combinations: Annotated[list[Combo], Field(min_length=1, max_length=100)], table: Kind = 'concrete', overwrite: Annotated[bool, Field(description='true only if the user agreed to replace combinations of the same name made by someone else')] = False, confirm: Confirm = False) -> str:
    """Adds or updates the user's own load combinations live in the open model, with the factors the user gave. Every load case name is checked against the model, and every value is read back. Without confirm it only shows a preview."""
    known = {c for c, _, _ in loadcomb.cases(midas)}; have = {str(r.get('NAME')) for r in midas.table(LC[table]).values()}; C = []; new = {c.name for c in combinations}; done = set()
    for c in combinations:
        if re.search(r'[,;"\r\n]', c.name) or c.name != c.name.strip(): raise MidasError('A name may not have comma, semicolon, quote or outer spaces: '+c.name)
        T = []
        for t in c.terms:
            g = re.fullmatch(r'(.+)\((ST|CS|MV|SM|RS|TH|CB)\)', t.case.strip())
            if not g: raise MidasError('Write the type after the load case, such as "Self Weight(ST)": '+t.case)
            if g[2] == 'CB' and g[1] in new and g[1] not in done: raise MidasError('%s uses %s, which must stand before it in the list.' % (c.name, g[1]))
            if g[2] == 'CB' and g[1] not in have | done: raise MidasError('Combination "%s" is not in this table.' % g[1])
            if g[2] in ('ST', 'MV', 'RS', 'SM') and t.case.strip() not in known: raise MidasError('"%s" is not in the model. Cases: %s' % (t.case, ', '.join(sorted(known))))
            if not t.factor: raise MidasError('Factor 0 in '+c.name)
            T.append(('@' if g[2] == 'CB' else g[2], g[1], t.factor))
        done.add(c.name); C.append({'name': c.name, 'active': 'SERVICE' if c.limit_state == 'service' else 'STRENGTH', 'type': ('add', 'envelope', 'abs', 'srss').index(c.method), 'serv': 0, 'desc': (loadcomb.OWN+' '+c.description).strip(), 'terms': T})
    loadcomb.check(C); return combos(table, C, loadcomb.OWN, overwrite, lambda x: False, confirm, {'combinations': [loadcomb.line(c) for c in C]})

# ------------------------------------------------------------------ your PSC I-girder tools
Inputs = Annotated[Optional[dict[str, float]], Field(description='Other inputs of the PSC workbook by code name, such as {"zone": 5, "ts": 0.24}')]
Depth = Annotated[Optional[float], Field(ge=.8, le=4, description='Girder depth, m. Empty = about span / 19 (1.56 m at 30 m); for girder_shape mct 1.8 m at 30 m')]; Strands = Annotated[Optional[int], Field(ge=5, le=27, description='Strands in each cable. Empty = the fewest that pass every check')]; Optimised = Annotated[bool, Field(description='true = with a span: section of the optimiser instead of girder_shape. Only when the user asks for it')]
Shape = Annotated[Literal['wide', 'mct'], Field(description='wide = the look the user wants: bulb wider than the end block, flange 750, web 300, bulb 1000 mm at 30 m. mct = girder of the 30 m reference file (1.8 m deep, flanges 650 mm), only when the user asks for it. Loads, stages and combinations are the same in both')]
def psc_job(kind, script, args, done):
    def go():
        c, t = mct_tools.run_psc(script, args)
        if c: raise MidasError(t[-3000:] or 'The PSC program stopped without a message')
        return done(t)
    return wait(job(kind, go), 25)

@tool('psc_design_check', RO)
def psc_design_check(span: Annotated[Optional[float], Field(ge=12, le=50, description='m, joint to joint. With a span the girder is fitted to it, see girder_shape; empty = option chosen in the workbook')] = None, width: Annotated[Optional[float], Field(ge=5, le=30, description='Deck width, m; empty = 8.4')] = None, girders: Annotated[Optional[int], Field(ge=2, le=12, description='empty = 3')] = None,
                     special_vehicle: Optional[bool] = None, option: Annotated[Optional[int], Field(ge=1, le=6)] = None, inputs: Inputs = None, depth: Depth = None, strands: Strands = None, optimised: Optimised = False, girder_shape: Shape = 'wide') -> str:
    """Preliminary PSC I-girder check to IRC:6-2017 and IRC:112-2020 with the user's own engine (not MIDAS). A new span may search for minutes: then use midas_job_status."""
    return psc_job('psc design check', os.path.join(HERE, 'psc_check.py'), mct_tools.psc_args(span, width, girders, special_vehicle, option, inputs, depth, strands, optimised, girder_shape), lambda t: json.loads(t[t.index('JSON:')+5:].split('\n')[0]))

@tool('psc_make_mct', ADD)
def psc_make_mct(span: Annotated[Optional[float], Field(ge=12, le=50, description='m, joint to joint. With a span the girder is fitted to it, see girder_shape; empty = option chosen in the workbook')] = None, width: Annotated[Optional[float], Field(ge=5, le=30, description='Deck width, m; empty = 8.4')] = None, girders: Annotated[Optional[int], Field(ge=2, le=12, description='empty = 3')] = None,
                 special_vehicle: Optional[bool] = None, option: Annotated[Optional[int], Field(ge=1, le=6)] = None, inputs: Inputs = None, depth: Depth = None, strands: Strands = None, optimised: Optimised = False, girder_shape: Shape = 'wide',
                 load_profile: Literal['reference', 'reviewed'] = 'reference',
                 jack_kn: Annotated[Optional[float], Field(gt=0, allow_inf_nan=False, description='kN per tendon end. Requires reviewed profile and explicit strands.')] = None,
                 project_loads: Annotated[Optional[dict[str, float]], Field(description='Reviewed MCT only. Optional wind_x, wind_y, uplift, traffic_x, traffic_y in kN/m per girder, transverse_z and lane_70r, lane_sv in metres from the exterior axis. Lane clearances are checked.')] = None) -> str:
    """For corrected PSC loads use load_profile='reviewed' with span. This uses deck-top barrier offsets, braking over loaded length and separate basic and seismic envelopes. Reference retains the original layout. The way to make a PSC I-girder deck (simple span, straight, 2 to 4 lanes) for any span. Writes a complete .mct from the user's 30 m reference model fitted to the span: same slab strips, diaphragms, bearings, groups, load cases and load layout (crash barrier as beam load of the outer girders), construction stages and combinations. The deck stops at the girder ends; the girders have end blocks, tapers and a wide bulb (girder_shape). Only what depends on the span changes: length, strips, depth, cables, strands, bars, impact 4.5/(6+L), braking, wind by exposed height. Design checks run first and the file is read back against the reference. Returns the path for midas_import_mct (open a new, empty model before) and the hand totals of reactions to compare. Do not build such a deck with midas_bridge_generator or by single commands."""
    os.makedirs(WORK, exist_ok=True); f = os.path.join(WORK, 'PSC_%s_%s.mct' % ('%gm' % span if span else 'workbook', time.strftime('%Y%m%d-%H%M%S')+'_'+uuid.uuid4().hex[:4]))
    extra = []
    if load_profile == 'reviewed':
        if span is None or optimised or option is not None:
            raise ValueError('Reviewed loads require a specified span and the standard PSC layout.')
        extra.append('--reviewed')
    if jack_kn is not None:
        if not extra or not strands or 'jack' in (inputs or {}):
            raise ValueError('jack_kn requires reviewed loads, explicit strands and no jack ratio.')
        extra.extend(['--jack-kn', str(jack_kn)])
    if project_loads:
        if load_profile != 'reviewed':
            raise ValueError('project_loads requires reviewed mode')
        extra.extend('--project-load=%s=%r' % (key, value) for key, value in project_loads.items())
    return psc_job('psc make mct', 'make_mct.py', mct_tools.psc_args(span, width, girders, special_vehicle, option, inputs, depth, strands, optimised, girder_shape)+extra+['--out', f],
                   lambda t: {'path': f, 'load_profile': load_profile, 'project_loads': project_loads, 'expected_counts': mct_tools.expected(f), 'report': t[-2500:], 'note': 'Verify site wind, temperature and spectrum before use. Project wind and lane overrides apply only to the MCT, not the preliminary optimiser design checks.'})

@tool('psc_design_report', RO)
def psc_design_report(title: str = 'Preliminary PSC I-girder design check', span: Annotated[Optional[float], Field(ge=12, le=50, description='m, joint to joint. With a span the girder is fitted to it, see girder_shape; empty = option chosen in the workbook')] = None, width: Annotated[Optional[float], Field(ge=5, le=30, description='Deck width, m; empty = 8.4')] = None, girders: Annotated[Optional[int], Field(ge=2, le=12, description='empty = 3')] = None,
                      special_vehicle: Optional[bool] = None, option: Annotated[Optional[int], Field(ge=1, le=6)] = None, inputs: Inputs = None, depth: Depth = None, strands: Strands = None, optimised: Optimised = False, girder_shape: Shape = 'wide', folder: Folder = None) -> str:
    """Excel and PDF design report of the PSC I-girder: section, cables, every check to IRC:6-2017 and IRC:112-2020 with value and limit, and the inputs that are still assumed. Made by the user's own engine, not by MIDAS: the MIDAS IRC:112 PSC design report can only be exported in the Civil NX window."""
    f = place(folder)
    return psc_job('psc design report', os.path.join(HERE, 'psc_check.py'), mct_tools.psc_args(span, width, girders, special_vehicle, option, inputs, depth, strands, optimised, girder_shape), lambda t: report.design(f, title, json.loads(t[t.index('JSON:')+5:].split('\n')[0])))

import tools_safety, tools_checks, tools_model, tools_loads, tools_analysis, tools_design, tools_output, tools_study, tools_extra, tools_facts, tools_general, tools_more, tools_irc
if __name__ == '__main__': mcp.run()
