"""Worked examples run through the tools. Book numbers with source, example and printed page only; no text of the books. verify_cases.json-like data live in verify_cases.py."""
import inspect, json, re
from pydantic import TypeAdapter
from core import TOOLS
SOURCES = {'H': 'IRC:SP:105-2015, Explanatory Handbook to IRC:112-2011', 'C': 'Commentary with Worked Examples for IRC:6-2017, Volume 2 (Indian Association of Structural Engineers)', 'T112': 'IRC:112-2020, tables of the code', 'T6': 'IRC:6-2017, tables of the code', 'F': 'closed formula of structural mechanics, worked by hand'}
def call(name, kw, book=None):
    """The tool with checked input. book = {(input, field): value}: a value of the book that the tool itself refuses, only to repeat its numbers"""
    f = TOOLS[name]; a = {}
    for k, p in inspect.signature(f).parameters.items():
        if k in kw: a[k] = TypeAdapter(p.annotation).validate_python(kw[k])
        elif p.default is inspect.Parameter.empty: raise KeyError('%s needs %s' % (name, k))
    if set(kw)-set(a): raise KeyError('%s has no input %s' % (name, ', '.join(set(kw)-set(a))))
    for (k, x), v in (book or {}).items(): setattr(a[k], x, v)
    return json.loads(f(**a))
def get(o, path):
    for k in path.split('/'): o = o[int(k)] if isinstance(o, list) else o[k]
    return o
def run(topic=None):
    """[{source, title, page, tool, note, checks: [{what, book, target, own, difference_percent, tolerance_percent, ok, slip}]}]"""
    from verify_cases import CASES
    R = []
    for c in CASES:
        if topic and not re.search(re.escape(topic), c['tool']+' '+c['title'], re.I): continue
        try: o = call(c['tool'], c['input'], c.get('book_input')); err = None
        except Exception as e: o, err = None, '%s: %s' % (type(e).__name__, e)
        L = []
        for ch in c['checks']:
            what, path, book, tol = ch[:4]; slip = ch[4] if len(ch) > 4 else None; target = slip[0] if slip else book
            try: v = get(o, path) if o is not None else None; v = float(v) if v is not None else None
            except (KeyError, IndexError, TypeError): v = None
            if len(ch) > 5 and v is not None: v *= ch[5]
            d = None if v is None else (abs(v-target)/abs(target)*100 if target else abs(v)*100); L.append({'what': what, 'book': book, 'own': None if v is None else float('%.5g' % v), 'difference_percent': None if v is None else round((v-book)/abs(book)*100 if book else v*100, 2), 'tolerance_percent': tol, 'ok': d is not None and d <= tol, **({'corrected_value': target, 'why_the_book_differs': slip[1]} if slip else {})})
        R.append(dict({'source': c['source'], 'title': c['title'], 'page': c['page'], 'tool': c['tool'], 'checks': L}, **({'note': c['note']} if c.get('note') else {}), **({'error': err} if err else {})))
    return R
def summary(topic=None):
    R = run(topic); n = sum(len(r['checks']) for r in R); ok = sum(q['ok'] for r in R for q in r['checks']); slip = sum('corrected_value' in q for r in R for q in r['checks'])
    return {'examples': len(R), 'checks': n, 'within_tolerance': ok, 'outside': n-ok, 'book_value_corrected': slip, 'by_source': {SOURCES[s]: [sum(q['ok'] for r in R if r['source'] == s for q in r['checks']), sum(len(r['checks']) for r in R if r['source'] == s)] for s in SOURCES if any(r['source'] == s for r in R)},
            'results': [{'source': SOURCES[r['source']].split(',')[0], 'example': r['title'], 'page': r['page'], 'tool': r['tool'], 'error': r.get('error'), 'note': r.get('note'), 'values': [[q['what'], q['book'], q['own'], '%s %%' % q['difference_percent'], 'ok' if q['ok'] else 'OUTSIDE']+([q['why_the_book_differs']] if 'why_the_book_differs' in q else []) for q in r['checks']]} for r in (R if topic else [x for x in R if x.get('error') or not all(q['ok'] for q in x['checks'])])],
            'note': 'Book value, own value, difference. Without a topic only the examples outside the tolerance are listed; VERIFICATION.md has all. This proves the formulas of the tools, not the results of MIDAS and not your input.'}

def markdown():
    """VERIFICATION.md"""
    R = run(); s = summary(); n, tools = s['checks'], sorted({r['tool'] for r in R}); slips = [(r, q) for r in R for q in r['checks'] if 'corrected_value' in q]; num = lambda v: '-' if v is None else '%.5g' % v
    L = ['# Verification of the calculation tools', '', 'Every row is made by the program itself: the tool of the server is called with the input of a published example or of a formula worked by hand, and its answer is set beside the known value. Repeat it with `python verify.py` or, in the chat, with the tool `irc_verification`.', '', '| | |', '|---|---|', '| Examples | %d |' % len(R), '| Values compared | %d |' % n, '| Within the tolerance | **%d** |' % s['within_tolerance'], '| Tools covered | %d |' % len(tools), '| Values where the book departs from its own rule or numbers | %d, all listed below |' % len(slips), '']
    L += ['| Source | Values that agree | Values compared |', '|---|---|---|']+['| %s | %d | %d |' % (k, a, b) for k, (a, b) in s['by_source'].items()]
    D = sorted(abs(q['difference_percent']) for r in R for q in r['checks'] if 'corrected_value' not in q and q['difference_percent'] is not None); L += ['', 'Without the values of the next list, half of the differences are below %.2g %%, 95 %% are below %.2g %% and the largest is %.2g %%; most of it is the rounding of the printed numbers.' % (D[len(D)//2], D[int(.95*len(D))], D[-1]), '']
    L += ['## What this proves and what it does not', '', '- It proves that the formulas of these tools give the results of the published examples.', '- It does **not** prove results of MIDAS Civil NX, models made by the generators, or your input. Those are tested apart: `tests/run_all.py` with a simulated MIDAS, and `LIVE TEST.bat` on your own Civil NX.', '- The handbook IRC:SP:105 explains IRC:112-2011; the tools follow IRC:112-2020. The examples used here have the same rules in both, except where a note says so.', '- The books belong to the Indian Roads Congress and to the Indian Association of Structural Engineers. This page gives only the number of the example, its page, and numbers. For the examples themselves please buy the books.', '']
    L += ['## Where the book departs from its own rule or numbers', '', 'The tool was not bent to fit these. The corrected value is worked by hand; the check runs against it. Please check these places yourself before you copy them from a book.', '', '| Example | Page | Value | Book | Corrected | Tool | Why |', '|---|---|---|---|---|---|---|']+['| %s | %s | %s | %s | %s | %s | %s |' % (r['title'], r['page'].replace('PDF p. ', ''), q['what'], num(q['book']), num(q['corrected_value']), num(q['own']), q['why_the_book_differs']) for r, q in slips]+['']
    for k, name in SOURCES.items():
        X = [r for r in R if r['source'] == k]
        if not X: continue
        L += ['## '+name[0].upper()+name[1:], '']
        for r in X:
            L += ['**%s** (%s), `%s`%s' % (r['title'], r['page'], r['tool'], '. '+r['note'] if r.get('note') else ''), '', '| Value | Known | Tool | Difference |', '|---|---|---|---|']+['| %s | %s | %s | %s |' % (q['what'], num(q['book']), num(q['own']), 'see the list above' if 'corrected_value' in q else ('%.2f %%' % q['difference_percent'] if q['book'] else 'same')) for q in r['checks']]+['']
    return '\n'.join(L)
if __name__ == '__main__':
    import os, server
    t = markdown(); s = summary(); open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'VERIFICATION.md'), 'w', encoding='utf8', newline='\n').write(t); print('%d of %d values within the tolerance; VERIFICATION.md written' % (s['within_tolerance'], s['checks']))
