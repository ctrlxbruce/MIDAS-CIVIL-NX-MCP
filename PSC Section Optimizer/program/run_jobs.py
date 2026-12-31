"""Runs optimisation jobs in parallel; plain python objects so results can be saved as JSON."""
import os, sys, time
from concurrent.futures import ProcessPoolExecutor
from psc_engine import *
def clean(o):
    if isinstance(o, dict): return {('|'.join(k) if isinstance(k, tuple) else k): clean(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)): return [clean(v) for v in o]
    if isinstance(o, np.bool_): return bool(o)
    if isinstance(o, np.floating): return float(o)
    if isinstance(o, np.integer): return int(o)
    return o
def job(a):
    P, D = a; q = optimise(P, D); q['D'] = D; q['P'] = P; return clean(q)
def girder_counts(P):
    """spacing between 2.0 and 3.3 m, overhang = half spacing"""
    return [n for n in range(2, 13) if 2.0 <= P['B']/n <= 3.3 and n >= 3] or [3]
def run(cases, workers=None):
    """cases = list of P; returns {index: [result per depth]}"""
    jobs = [(i, P, D) for i, P in enumerate(cases) for D in depths(P)]; out = {}
    with ProcessPoolExecutor(workers or max(1, min(10, (os.cpu_count() or 2)-2))) as ex:
        for (i, _, D), q in zip(jobs, ex.map(job, [(P, D) for _, P, D in jobs])): out.setdefault(i, []).append(q)
    return out
def best(rs): ok = [q for q in rs if q['ok']]; return min(ok, key=lambda q: q['cost']) if ok else None
