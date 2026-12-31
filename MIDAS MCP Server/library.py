"""Search in the MIDAS manual and in your own code books. Everything stays on this PC, in the folder "library".
python library.py manual            downloads the text of the official MIDAS online manual
python library.py codes "C:\\Codes"   reads your own PDF books (IRC:6, IRC:112, handbooks); the PDF files stay where they are"""
import glob, html, json, os, re, sqlite3, sys, time
HERE = os.path.dirname(os.path.abspath(__file__)); DIR = os.environ.get('MIDAS_LIBRARY_DIR') or os.path.join(HERE, 'library')
SITE = 'https://support.midasuser.com/api/v2/help_center/en-us/articles'
path = lambda kind: os.path.join(DIR, kind+'.db')

def plain(body):
    t = re.sub(r'<(script|style).*?</\1>', '', body, flags=re.S | re.I); t = html.unescape(re.sub(r'<[^>]+>', '', re.sub(r'</(p|tr|li|h\d|div|pre)>|<br\s*/?>', '\n', t)))
    return re.sub(r'\n\s*\n+', '\n', t.replace('\xa0', ' ')).strip()

def save(kind, books, rows):
    os.makedirs(DIR, exist_ok=True); f = path(kind); n = f+'.new'
    if os.path.exists(n): os.remove(n)
    c = sqlite3.connect(n); c.execute('create table book(name primary key, file, pages)'); c.execute('create virtual table page using fts5(book unindexed, ref unindexed, title, body, tokenize="porter unicode61")')
    c.executemany('insert into book values(?,?,?)', books); c.executemany('insert into page values(?,?,?,?)', rows); c.commit(); c.close(); os.replace(n, f)

def build_manual():
    import requests
    from concurrent.futures import ThreadPoolExecutor
    cat = json.load(open(os.path.join(HERE, 'catalog.json'), encoding='utf8')); want = {str(p['id']) for e in cat['api'] for p in e['pages']} | {str(m['id']) for m in cat['manual']}
    def get(url, **q):
        for k in range(5):
            r = requests.get(url, params=q, timeout=90)
            if r.status_code not in (429, 503): break
            time.sleep(min(60, int(r.headers.get('Retry-After') or 10)))
        r.raise_for_status(); return r.json()
    def part(n):
        d = get(SITE+'.json', per_page=100, page=n, sort_by='created_at', sort_order='asc'); return d['page_count'], [(str(a['id']), a['title'], plain(a['body'] or '')) for a in d['articles'] if str(a['id']) in want]
    def one(i):
        try: a = get('%s/%s.json' % (SITE, i))['article']; return str(a['id']), a['title'], plain(a['body'] or '')
        except (requests.exceptions.RequestException, KeyError, ValueError): return None
    last, got = part(1)
    with ThreadPoolExecutor(3) as x:
        for _, g in x.map(part, range(2, last+1)): got += g; print('.', end='', flush=True)
        got = {g[0]: g for g in got}; got.update({g[0]: g for g in x.map(one, sorted(want-set(got))) if g})
    if len(got) < .9*len(want): raise SystemExit('Only %d of %d manual pages came. The old library was kept; try again later.' % (len(got), len(want)))
    save('manual', [('MIDAS manual', 'support.midasuser.com', len(got))], [('MIDAS manual', i, t, b) for i, t, b in got.values()]); print('\nManual ready: %d of %d pages.' % (len(got), len(want)))

def build_codes(folder):
    import pypdfium2 as pdf
    files = sorted(glob.glob(os.path.join(glob.escape(os.path.abspath(folder)), '**', '*.pdf'), recursive=True)); books, rows = [], []
    if not files: raise SystemExit('No PDF files in '+folder)
    for f in files:
        name = os.path.splitext(os.path.basename(f))[0]
        if name in [b[0] for b in books]: print('Skipped, same name twice: '+f); continue
        try: d = pdf.PdfDocument(f)
        except pdf.PdfiumError as e: print('Skipped, cannot be opened: %s (%s)' % (f, e)); continue
        side = os.path.splitext(f)[0]+'.ocr.json'; ocr = json.load(open(side, encoding='utf8')) if os.path.isfile(side) else []; bare = 0
        for i in range(len(d)):
            t = d[i].get_textpage().get_text_range().replace('\r\n', '\n').strip()
            if len(t) < 40 and i < len(ocr): t = ocr[i]
            bare += len(t) < 40; rows.append((name, str(i+1), '', t))
        books.append((name, f, len(d))); print('%-60s %4d pages%s' % (name[:60], len(d), ', %d without text (pictures only: these cannot be searched, but can be shown)' % bare if bare else '')); d.close()
    save('codes', books, rows); print('Code books ready: %d books, %d pages.' % (len(books), len(rows)))

def db(kind):
    if not os.path.isfile(path(kind)): return None
    c = sqlite3.connect(path(kind)); c.row_factory = sqlite3.Row; return c
def books(kind='codes'):
    c = db(kind); r = [dict(x) for x in c.execute('select * from book')] if c else []; c and c.close(); return r
def search(kind, query, limit=10, book=None):
    """Pages with all words first; if there are none, pages with some of the words."""
    c = db(kind)
    if not c: return None
    w = ['"%s"' % x for x in re.findall(r'[\w.]+', query) if x.strip('.')]
    if not w: c.close(); return []
    q = 'select book, ref, title, snippet(page, 3, "", "", " ... ", 40) as text from page where page match ?'+(' and book = ?' if book else '')+' order by bm25(page, 0, 0, 8, 1) limit ?'; r = []
    for join in (' ', ' OR '):
        r = [dict(x) for x in c.execute(q, [join.join(w)]+([book] if book else [])+[limit])]
        if r: break
    c.close(); return r
def read(kind, ref, book=None):
    c = db(kind)
    if not c: return None
    r = c.execute('select title, body from page where ref = ?'+(' and book = ?' if book else ''), [str(ref)]+([book] if book else [])).fetchone(); c.close(); return dict(r) if r else None

if __name__ == '__main__':
    if sys.argv[1:2] == ['manual']: build_manual()
    elif sys.argv[1:2] == ['codes'] and len(sys.argv) == 3: build_codes(sys.argv[2])
    else: print(__doc__)
