"""Starts the real server (stdio) against its own simulated MIDAS and its own work folder, so that several groups can run at the same time."""
import json, os, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__)); TOP = os.path.dirname(HERE); sys.path[:0] = [HERE, TOP]
from fake_midas import make
from mcp import Client, StdioServerParameters
from mcp.client.stdio import stdio_client
class Run:
    def __init__(self, name, **env):
        self.name = name; self.F = make(); self.W = tempfile.mkdtemp(prefix='midas_%s_' % name); self.good = 0; self.bad = []
        self.env = dict(os.environ, MIDAS_BASE_URL=self.F.url, MIDAS_MAPI_KEY='test-key', MIDAS_WORK_DIR=self.W, TMP=self.W, TEMP=self.W, PYTHONUTF8='1', **env)
    async def __aenter__(self): self.c = Client(stdio_client(StdioServerParameters(command=sys.executable, args=[os.path.join(TOP, 'server.py')], env=self.env))); await self.c.__aenter__(); return self
    async def __aexit__(self, *a): return await self.c.__aexit__(*a)
    def t(self, name, ok, more=None):
        self.good += bool(ok)
        if not ok: self.bad.append(name); print('FAIL', self.name, name, '' if more is None else str(more)[:900])
    async def call(self, n, /, **a):
        r = await self.c.call_tool(n, a); s = r.content[0].text if r.content else ''
        try: s = json.loads(s)
        except ValueError: pass
        while isinstance(s, dict) and s.get('state') == 'running':
            r = await self.c.call_tool('midas_job_status', {'job_id': s['job_id'], 'wait_seconds': 40}); s = json.loads(r.content[0].text)
        return r.is_error, s
    async def ok(self, n, /, **a):
        """Result of a tool that must work"""
        e, s = await self.call(n, **a); bad = e or isinstance(s, dict) and s.get('state') in ('failed', 'unknown'); self.t(n+' works', not bad, s)
        return {} if bad else s['result'] if isinstance(s, dict) and 'job_id' in s and 'result' in s else s
    async def no(self, name, word, n, /, **a):
        k = lambda: len([x for x in self.F.log if x[0] != 'GET' and not x[1].startswith('/post')]); b = k(); e, s = await self.call(n, **a); m = str(s.get('message') if isinstance(s, dict) else s); self.t(name+' refused', (e or isinstance(s, dict) and s.get('state') in ('failed', 'unknown')) and word.lower() in m.lower(), s); return k()-b
    async def plan(self, n, /, **a):
        """Preview of a generator, then write it"""
        k = len(self.F.log); p = await self.ok(n, **a); self.t(n+' preview sends nothing', all(x[0] == 'GET' or x[1].startswith('/post') for x in self.F.log[k:]))
        if not p.get('plan_id'): self.t(n+' gives a plan', False, p); return p, {}
        r = await self.ok('midas_apply_plan', plan_id=p['plan_id'], confirm=True); self.t(n+' written the same', r.get('all_values_read_back_the_same') is True, r); return p, r
