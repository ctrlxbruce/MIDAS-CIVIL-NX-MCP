"""Wind on bridges by clause 209 of IRC:6-2017 as replaced by Amendment 10 (in force from 1 October 2026). Speeds in m/s, pressures in N/m2, lengths in m."""
import numpy as np
from midas_client import MidasError
TERRAIN = ('TC1', 'TC2', 'TC3', 'TC4'); OLD = ('plain', 'with_obstructions')
TERRAIN_TEXT = 'By clause 209 of Amendment 10, in force since 1 October 2026: TC1 = sea coast, flat plain without trees; TC2 = open land with scattered obstructions of 1.5 to 10 m; TC3 = towns, woods, industrial areas; TC4 = centres of large cities. plain and with_obstructions = the old Table 12, only for designs that were fixed before that date'
VB = [33, 39, 44, 47, 50, 55]
K1 = {5: [.82, .76, .73, .71, .70, .67], 10: [.87, .83, .81, .80, .79, .77], 25: [.94, .92, .91, .91, .90, .89], 50: [1]*6, 100: [1.05, 1.06, 1.07, 1.07, 1.08, 1.08]}                       # Table 1
Z = [10, 15, 20, 30, 50, 100, 150, 200, 250, 300, 350, 400, 450, 500]
K2 = {'TC1': [1.05, 1.09, 1.12, 1.15, 1.20, 1.26, 1.30, 1.32, 1.34, 1.35, 1.35, 1.35, 1.35, 1.35], 'TC2': [1.00, 1.05, 1.07, 1.12, 1.17, 1.24, 1.28, 1.30, 1.32, 1.34, 1.35, 1.35, 1.35, 1.35],      # Table 3
      'TC3': [.91, .97, 1.01, 1.06, 1.12, 1.20, 1.24, 1.27, 1.29, 1.31, 1.32, 1.34, 1.35, 1.35], 'TC4': [.80, .80, .80, .97, 1.10, 1.20, 1.24, 1.27, 1.28, 1.30, 1.31, 1.32, 1.33, 1.34]}
KM = {'TC1': [.78, .82, .85, .88, .93, .99, 1.03, 1.06, 1.08, 1.09, 1.11, 1.12, 1.13, 1.14], 'TC2': [.67, .71, .75, .79, .84, .92, .96, .99, 1.02, 1.04, 1.05, 1.07, 1.08, 1.09],                 # Table 4
      'TC3': [.50, .55, .58, .64, .70, .79, .84, .88, .91, .93, .95, .97, .98, .99], 'TC4': [.24, .30, .34, .40, .48, .58, .65, .69, .72, .75, .77, .79, .81, .83]}
GUST = {'TC1': 2.0, 'TC2': 2.0, 'TC3': 2.5, 'TC4': 3.5}
ANGLE = [0, 15, 30, 45, 60]; SKEW = {'truss': ([1, .93, .87, .63, .33], [0, .16, .37, .55, .67]), 'other': ([1, .88, .82, .66, .34], [0, .12, .24, .32, .38])}                                       # Table 6
BARE = {'plate': 2.5, 'rolled_i': 2.2, 'concrete_i': 2.0, 'box': 2.1, 'round': 1.0}                                                                                                                # Table 8, II a)
CL, LIVE_LIMIT, LIVE_DEPTH = .9, 36.0, 3.0

def site(Vb, terrain, z, period=100, hills=False, place='inland'):
    """Design speed and pressure at the height z: 3 second gust (eq. 1, 2) and hourly mean (eq. 5, 6)"""
    if not 33 <= Vb <= 55: raise MidasError('The basic wind speeds of IRC:6 Fig. 2 lie between 33 and 55 m/s, not %g.' % Vb)
    k1 = float(np.interp(Vb, VB, K1[period])); k2 = float(np.interp(z, Z, K2[terrain])); km = float(np.interp(z, Z, KM[terrain])); k3 = 1.2 if hills else 1.0; k4 = 1.5 if place == 'offshore' else 1.3 if place == 'cyclone_coast' and Vb >= 50 else 1.0
    V, M = Vb*k1*k2*k3*k4, Vb*k1*km*k3*k4; return {'k1': k1, 'k2': k2, 'k2_hourly': km, 'k3': k3, 'k4': k4, 'speed_m_s': V, 'pressure_N_m2': .6*V*V, 'hourly_speed_m_s': M, 'hourly_pressure_N_m2': .6*M*M}
def both_columns(span, pier):
    """True when the forces are the larger of column 2 and column 3 of Tables 5 and 9"""
    if span > 200 or pier > 100: raise MidasError('A span above 200 m or a pier above 100 m needs a dynamic wind study (cl. 209.1, Appendix 1).')
    return span > 40 or pier > 20
def force_pressure(s, terrain, wide):
    """Pressure that is multiplied by area and shape factor, N/m2, and where it comes from"""
    g = GUST[terrain]*s['hourly_pressure_N_m2']
    return (g, 'hourly mean x gust factor %g (column 3)' % GUST[terrain]) if wide and g > s['pressure_N_m2'] else (s['pressure_N_m2'], '3 second gust (column 2)')
def along(truss, wide, angle=None):
    """(transverse, longitudinal) share of the force. Without an angle: the largest of each, which is on the safe side"""
    t, l = SKEW['truss' if truss else 'other']
    if wide: return (1.0, max(l)) if angle is None else (float(np.interp(angle, ANGLE, t)), float(np.interp(angle, ANGLE, l)))
    return 1.0, .5 if truss else .25
def drag(kind, b, d, before_deck=False, girder='concrete_i', gap=None, spacing=None, number=1, face=0.0, camber=0.0):
    """CD of Table 8 with notes 6 and 7"""
    r = b/d
    if not before_deck: c = float(np.interp(r, *([1, 2, 12], [2.2, 1.5, 1.0]) if kind == 'slab' else ([1, 2, 6], [2.2, 1.5, 1.3])))
    elif kind == 'plate_girders':
        if not spacing: raise MidasError('Plate girders before the deck is cast need girder_spacing.')
        c = min(4.0, 2*(1+spacing/20/d))
    elif kind == 'slab': raise MidasError('A slab bridge has no stage before the deck.')
    else:
        c = BARE['plate' if kind == 'single_plate_girder' else girder]
        if kind == 'beams_or_boxes':
            if gap is None: raise MidasError('Several beams or boxes before the deck is cast need clear_gap.')
            c *= 1.5 if gap/d <= 7 else number
    return c*(1-min(.30, .005*abs(face)))*(1+min(.25, .03*abs(camber)))
def least_foot_bridge(terrain): return 2000.0 if terrain in ('TC1', 'TC2') else 1500.0                                                                                                             # note to 209.5.1
