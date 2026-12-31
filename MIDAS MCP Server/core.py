"""What all tool files share: the server object, the connection, confirmations, paths, jobs."""
import functools, json, os, re, threading, time, uuid
from typing import Annotated, Any, Literal, Optional
from pydantic import BaseModel, ConfigDict, Field
from mcp.server.mcpserver import Image, MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations
from midas_client import Midas, MidasError, MidasUnknownState, find
from store import Store

HERE = os.path.dirname(os.path.abspath(__file__)); WORK = os.environ.get('MIDAS_WORK_DIR') or os.path.join(HERE, 'work')
CAT = json.load(open(os.path.join(HERE, 'catalog.json'), encoding='utf8')); API = {e['endpoint'].upper(): e for e in CAT['api']}
API.setdefault('DB/WSSF', {'endpoint': 'DB/WSSF', 'title': 'Wall Stiffness Scale Factor (not in the manual; format of the MIDASIT library)', 'methods': ['DELETE', 'GET', 'POST', 'PUT'], 'pages': []})
CASE = {'LLANID': 'LLANid', 'MVLDID': 'MVLDid', 'MVCTID': 'MVCTid'}
midas = Midas(); midas.journal = os.path.join(WORK, 'journal.txt'); store = Store(WORK)
mcp = MCPServer('midas_civil_mcp', instructions=open(os.path.join(HERE, 'instructions.txt'), encoding='utf8').read())
RO = ToolAnnotations(readOnlyHint=True, destructiveHint=False, idempotentHint=True, openWorldHint=True)
ADD = ToolAnnotations(readOnlyHint=False, destructiveHint=False, idempotentHint=False, openWorldHint=True)
CHG = ToolAnnotations(readOnlyHint=False, destructiveHint=True, idempotentHint=False, openWorldHint=True)
Confirm = Annotated[bool, Field(description='true only after the user approved this exact action in chat')]
Folder = Annotated[Optional[str], Field(description='Existing folder for the files, such as C:\\Bridge. Empty = work folder')]
Cases = Annotated[Optional[list[str]], Field(description='With type, such as "Self Weight(ST)", "LL-A1(MV:max)", "IRC-ULS-ENV(CB:max)", "Dead Load(CS)". Empty = all; name them for a large model and to get diagrams')]
class Strict(BaseModel): model_config = ConfigDict(extra='forbid')          # a misspelt input is refused, not ignored

TOOLS = {}                                                     # name: function without the MCP cover, for recipes
def tool(name, ann):
    """Registers a tool; expected problems reach the client as tool errors, not as normal text. Approved actions go to the journal."""
    def deco(f):
        TOOLS[name] = f
        @functools.wraps(f)
        def g(*a, **k):
            if k.get('confirm'): midas.note('APPROVED %s %s' % (name, json.dumps({x: v for x, v in k.items() if x != 'confirm'}, default=str)[:300]))
            try: return f(*a, **k)
            except MidasUnknownState as e: raise ToolError('UNKNOWN STATE: '+str(e))
            except (MidasError, FileNotFoundError, ValueError) as e: raise ToolError(str(e))
        r = mcp.tool(name=name, annotations=ann)(g); t = mcp._tool_manager._tools[name]; m = t.fn_metadata.arg_model
        m.model_config['extra'] = 'forbid'; m.model_rebuild(force=True); t.parameters['additionalProperties'] = False        # the SDK drops unknown names without a word
        return r
    return deco

def out(o): return json.dumps(o, ensure_ascii=False, indent=1, default=str)
def ask(ok, text):
    if not ok: raise MidasError('Not done. '+text+' Ask the user, then call again with confirm=true.')
def stamp(): return time.strftime('%Y%m%d-%H%M%S')+'_'+uuid.uuid4().hex[:4]
def inside(p):
    """Only folders the owner allowed (MIDAS_ALLOWED_DIRS, separated by ;) and the work folder."""
    A = [x for x in os.environ.get('MIDAS_ALLOWED_DIRS', '').split(';') if x.strip()]
    if not A: return p
    n = lambda x: os.path.normcase(os.path.realpath(x)); q = n(p)
    if not any(q == n(a) or q.startswith(n(a).rstrip('\\/')+os.sep) for a in A+[WORK]): raise MidasError('This folder is not in MIDAS_ALLOWED_DIRS: '+p)
    return p
def filepath(p, ext, exists=None):
    if not re.match(r'^[A-Za-z]:[\\/]', p): raise MidasError('Give the full path on this PC, such as C:\\Bridge\\model.mcb')
    p = inside(os.path.normpath(p))
    if os.path.splitext(p)[1].lower() not in ext: raise MidasError('The file must end in '+' or '.join(ext))
    if exists and not os.path.isfile(p): raise MidasError('File not found: '+p)
    if exists is False and not os.path.isdir(os.path.dirname(p)): raise MidasError('Folder not found: '+os.path.dirname(p))
    return p
def place(folder):
    if folder and (not re.match(r'^[A-Za-z]:[\\/]', folder) or not os.path.isdir(folder)): raise MidasError('Folder not found. Give the full path of a folder on this PC.')
    return inside(os.path.normpath(folder)) if folder else WORK
def dbname(t):
    n = re.sub(r'^/?(db/)?', '', t.strip(), flags=re.I).upper()
    if 'DB/'+n not in API: raise MidasError('Table "%s" is not in the official manual. Find the name with midas_manual_search.' % t)
    return CASE.get(n, n)
def allowed(n, m):
    ok = API['DB/'+n.upper()]['methods']
    if m not in ok: raise MidasError('The official manual allows only %s for %s' % (', '.join(ok), n))

def job(kind, fn, request=None): return store.start(kind, fn, request)
def wait(i, seconds): return out(store.wait(i, seconds))
def busy(kind, text, fn, seconds=25, request=None):
    """Runs fn as a job that keeps MIDAS for itself."""
    midas.claim(text)
    def go():
        midas.own()
        try: return fn()
        finally: midas.release()
    try: i = job(kind, go, request)
    except BaseException: midas.release(); raise
    return wait(i, seconds)
def finish(i, seconds=0):
    """Result of a job that was started by another tool; raises when it did not end well."""
    r = store.wait(i, seconds)
    if r['state'] != 'done': raise MidasError(r.get('message', r['state']))
    return r['result']
