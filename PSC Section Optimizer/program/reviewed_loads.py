"""Optional PSC loading rules. MCT lengths are mm and forces are kN."""
from itertools import product
from math import isclose, isfinite


def project_inputs(deck, options):
    """Wind per girder in kN/m. Symmetric lane distances measured inward."""
    wind = dict(wind_x='wl', wind_y='wt', uplift='wu', traffic_x='lwl', traffic_y='lwt')
    for item in options:
        key, raw = item.split('=', 1)
        value = float(raw)
        if not isfinite(value):
            raise ValueError('Non-finite project load')
        if key in wind and value >= 0:
            deck['load'][wind[key]] = value / 1000
        elif key == 'transverse_z':
            deck['load']['ez'] = value * 1000
        elif key in ('lane_70r', 'lane_sv') and value >= 0 and deck['NL'] == 2:
            deck[key] = value * 1000
        else:
            raise ValueError('Unknown or invalid project load (lane overrides require two lanes): ' + key)


def fields(line):
    return [v.strip() for v in line.split(',')]


def prepare_template(blocks):
    """Use the same explicit exceptions for generation and reference comparison."""
    blocks.b[0][1].insert(0, '; PSC reviewed loads v1')
    barrier = blocks.get('*BEAMLOAD', 'SIDL CB.1')[2]
    for i, line in enumerate(barrier):
        a = fields(line)
        if a[3:8] != ['GZ', 'NO', 'YES', '0', 'LY']:
            raise ValueError('Unexpected barrier load format')
        a[6] = '1'
        barrier[i] = '  ' + ', '.join(a)

    rows = blocks.get('*LOADCOMB')[2]
    start = next(i for i, l in enumerate(rows) if 'NAME=ULS-ENV,' in l)
    end = next(i for i in range(start+1, len(rows)) if 'NAME=' in rows[i])
    # Preserve all eight factored branches and expose the two families separately.
    names = [fields(l)[0][5:] for l in rows if 'NAME=U' in l and fields(l)[0][6:7].isdigit()]
    if names != ['U1-LL', 'U2-LL-W', 'U3-TEMP', 'U4-WIND', 'U5-SV', 'U6-DL', 'U7-EQ', 'U8-EQ-MIN']:
        raise ValueError('Unexpected PSC strength cases')

    def envelope(name, children):
        yield '   NAME=' + name + ', CONC, STRENGTH, 0, 1, , 0, 0, 0, 1'
        for i in range(0, len(children), 3):
            yield '        ' + ', '.join('CBC, ' + x + ', 1' for x in children[i:i+3])

    rows[start:end] = [*envelope('ULS-BASIC', names[:6]),
                       *envelope('ULS-SEISMIC', names[6:]),
                       *envelope('ULS-ENV', ['ULS-BASIC', 'ULS-SEISMIC'])]


def braking_kn(lanes):
    return .2 * 981 + .05 * 554 * max(0, lanes-2)


def apply_profile(blocks, deck):
    prepare_template(blocks)
    for key in ('lane_70r', 'lane_sv'):
        if key in deck:
            blocks.b[0][1].insert(1, '; PSC %s mm = %.12g' % (key, deck[key]))
    # Integrate on actual girder elements rather than joint-to-joint length.
    length = 0.
    for line in deck['line']:
        for e in line:
            i, j = deck['el'][e][2:4]
            length += abs(deck['node'][j][0] - deck['node'][i][0])
    intensity = braking_kn(deck['NL']) / length
    rows = blocks.get('*BEAMLOAD', 'Braking')[2]
    for i, line in enumerate(rows):
        a = fields(line)
        if a[3:8] != ['GX', 'NO', 'YES', '0', 'LZ']:
            raise ValueError('Unexpected braking format')
        a[12] = a[14] = format(intensity, '.12g')
        rows[i] = '  ' + ', '.join(a)


def validate(table, totals, height):
    errors = []
    data = table['D']
    lanes = next(int(fields(l)[6]) for l in data['*MVLDCASE(ID)', ''] if 'NAME=CA L,' in l)
    if not isclose(totals['Braking'], braking_kn(lanes), abs_tol=1e-5):
        errors.append('Integrated braking force differs from the train resultant')
    for line in data['*BEAMLOAD', 'SIDL CB.1']:
        a = fields(line)
        if a[5:8] != ['YES', '1', 'LY'] or a[8] != a[9] or float(a[12]) != -.008:
            errors.append('Barrier must use deck-top LY offset and 8 kN/m')
            break
    stages = '\n'.join(data['*STAGE', '']).split('NAME=CS-4,')[-1]
    if not all(g + ', FIRST' in stages for g in ('SIDL CB', 'SIDL WC')):
        errors.append('Both finishes must activate in CS-4')
    for case in ('+ve TPG', '-ve TPG'):
        bottom = 0
        for row in data['*BSTEMPER', case]:
            v = fields(row)
            if v[0] != 'ELEMENT':
                bottom = 0
                remaining = int(v[3])
                continue
            remaining -= 1
            top, end = float(v[7]), float(v[9])
            if top != bottom or not top < end <= height+.01 or (not remaining and abs(end-height) > .01):
                errors.append('Invalid thermal profile in ' + case)
                break
            bottom = end

    combos = {}
    for line in data['*LOADCOMB', '']:
        a = fields(line)
        if a[0].startswith('NAME='):
            name = a[0][5:]
            if name in combos:
                errors.append('Duplicate combination ' + name)
            terms = []
            combos[name] = (a[2], int(a[4]), terms)
        else:
            terms.extend((k, n, float(f)) for k, n, f in zip(a[::3], a[1::3], a[2::3]))
    for key, members in [('TEMP-U', {'Temp. Rise', 'Temp. Fall'}), ('TEMP-G', {'+ve TPG', '-ve TPG'})]:
        _, op, terms = combos[key]
        if op != 1 or set(terms) != {('ST', n, 1.) for n in members}:
            errors.append('Thermal alternatives must be enveloped in ' + key)
    for key in ('SLS-RARE', 'SLS-FREQ', 'SLS-QP'):
        status, op, terms = combos[key]
        if status != 'SERVICE' or op != 1 or not terms or any(combos[n][:2] != ('SERVICE', 0) for _, n, _ in terms):
            errors.append('Invalid service envelope ' + key)
    vectors = set()
    for _, name, factor in combos['EQ'][2]:
        _, op, terms = combos[name]
        axes = {n: f for k, n, f in terms if k == 'RS'}
        if op or factor != 1 or len(terms) != 3:
            errors.append('Invalid seismic branch ' + name)
        vectors.add(tuple(axes.get('EQ-'+axis) for axis in 'LTV'))
    expected = {tuple(s * (1 if i == lead else .3) for i, s in enumerate(signs))
                for lead in range(3) for signs in product((-1, 1), repeat=3)}
    if vectors != expected or len(combos['EQ'][2]) != 24:
        errors.append('Seismic envelope must contain all 24 signed directions')
    for name in ('U7-EQ', 'U8-EQ-MIN'):
        _, op, terms = combos[name]
        if op or ('CBC', 'EQ', 1.5) not in terms or not any(k == 'CS' for k, _, _ in terms):
            errors.append('Seismic and permanent effects must be additive in ' + name)
    return errors
