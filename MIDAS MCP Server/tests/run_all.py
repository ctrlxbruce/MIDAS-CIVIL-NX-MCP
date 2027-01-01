"""Every test group, several at the same time, each with its own simulated MIDAS and folder. Nothing is sent to the real MIDAS."""
import os, subprocess, sys, tempfile, time
from concurrent.futures import ThreadPoolExecutor
H = os.path.dirname(os.path.abspath(__file__)); G = [('run_tests.py',), ('test_cases.py',), ('test_verify.py',), ('test_general.py', 'c'), ('test_analysis.py',), ('test_model.py',), ('test_checks.py',), ('test_safety.py',), ('test_loads.py', 'a'), ('test_loads.py', 'b'), ('test_study.py', 'a'), ('test_study.py', 'b'), ('test_study.py', 'c'), ('test_extra.py', 'a'), ('test_extra.py', 'b'), ('test_extra.py', 'c'), ('test_general.py', 'a'), ('test_general.py', 'b'), ('test_more.py', 'a'), ('test_more.py', 'b'), ('test_more.py', 'c'), ('test_psc.py',), ('test_pscref.py',), ('test_live.py',), ('test_real.py',), ('test_shear.py',)]
def one(g):
    d = tempfile.mkdtemp(prefix='midas_all_'); t = time.time(); r = subprocess.run([sys.executable, '-X', 'utf8', os.path.join(H, g[0]), *g[1:]], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=dict(os.environ, TMP=d, TEMP=d)); return r.returncode, r.stdout.decode('utf8', 'replace').splitlines(), time.time()-t
bad = 0
with ThreadPoolExecutor(max(3, (os.cpu_count() or 4)*2//3)) as X:                     # more at once overloads the PC and answers come too late
    for g, (c, L, t) in zip(G, X.map(one, G)):
        bad += bool(c); print('%-20s %4.0f s  %s' % (' '.join(g), t, next((x for x in reversed(L) if 'passed, ' in x and 'print(' not in x), 'STOPPED')), flush=True)
        if c: print('\n'.join('    '+x[:400] for x in [x for x in L if x.startswith('FAIL') or 'Error' in x and "Tool '" not in x][-12:]))
print('ALL GROUPS PASSED' if not bad else '%d GROUPS WITH FAILURES' % bad); sys.exit(bool(bad))
