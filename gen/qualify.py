"""Main board connectivity, distributed DDC simulations and TMDS sensitivity estimates.
Run from the repository root with KiCad Python, numpy and ngspice.
"""
from pathlib import Path
import csv
import math
import re
import subprocess

import numpy as np
import pcbnew

from blocks import HDMI_SIG, LANES, TS_A, TS_B, TS_COM, TS_SB
from main_pcb import chain
from grouter import seg_dist
from transition import bounds, plane_webs

board = pcbnew.LoadBoard('hw/main/hdmi-mux16.kicad_pcb')
out = Path('hw/main/build/qualification')
out.mkdir(parents=True, exist_ok=True)
pads = {fp.GetReference(): {p.GetNumber(): p.GetNetname() for p in fp.Pads()}
        for fp in board.GetFootprints()}
length = {}
for item in board.GetTracks():
    if item.Type() == pcbnew.PCB_TRACE_T:
        net = item.GetNetname()
        length[net] = length.get(net, 0) + pcbnew.ToMM(item.GetLength())


def require(test, msg):
    if not test:
        raise ValueError(msg)


def topology():
    """Follow all conductors using the switch truth table and actual pad assignments."""
    mux = [p for p in pads.values() if p.get('2') in ('MUX_EN', 'DMX_EN') and '43' in p]
    require(len(mux) == 16, 'mux count')
    # Physical paths from TI Fig 8-1, deliberately independent of the generator.
    channels = {'CK': ((18, 19), (31, 30)), 'D0': ((15, 16), (34, 33)),
                'D1': ((12, 13), (37, 36)), 'D2': ((9, 10), (40, 39))}
    rd = pads['U16']
    for pin in ('1', '6', '14', '20', '28'):
        require(rd[pin] == 'RD_VCC', 'redriver supply')
    require(all(p['16'] == '+3V3' and p['1'] == '+3V3' for p in mux), 'full-channel enable')
    for r, pair in {'R139': ('+3V3', 'RD_VCC'), 'R140': ('MUX_SCL', 'TAP_SCL'),
                    'R141': ('MUX_SDA', 'TAP_SDA')}.items():
        require((pads[r]['1'], pads[r]['2']) == pair, r)
    for n in range(16):
        for sink in 'AB':
            path = chain(n)
            left = n < 8
            sel = {'SEL_L%d' % k: 1 - ((n >> k) & 1) for k in range(3)}
            sel.update({'SEL_R%d' % k: (n >> k) & 1 for k in range(3)})
            sel.update(SEL_F=int(left), SEL_OUT=int(sink == 'B'))
            for port, up in zip(path[:-1] + ['OUT' + sink], path[1:] + ['RD']):
                p, = [v for v in mux if v['5'] == up + '_D2P']
                b = sel[p['17']]
                require(p['2'] == ('DMX_EN' if up == 'RD' else 'MUX_EN'), up)
                for k, lane in enumerate(LANES):
                    for i, pol in enumerate('PN'):
                        suffix = '_' + lane + pol
                        require(p[(TS_A, TS_B)[b][k][i]] == port + suffix, port + suffix)
                        require(p[TS_COM[k][i]] == up + suffix, up + suffix)
                        require(rd[str(channels[lane][0][i])] == 'MUX' + suffix, 'lane swap')
                        require(rd[str(channels[lane][1][i])] == 'RD' + suffix, 'redriver output')
                for sig, pin in TS_SB['com'].items():
                    prefix = up if up != 'RD' else ('DMX' if sig == 'HPD' else 'MUX')
                    require(p[pin] == prefix + '_' + sig, up + sig)
                    require(p[TS_SB['AB'[b]][sig]] == port + '_' + sig, port + sig)
            for port in (path[0], 'OUT' + sink):
                j, = [p for r, p in pads.items() if r.startswith('J') and p.get('1') == port + '_D2P']
                require(all(j[pin] == port + '_' + sig for pin, sig in HDMI_SIG.items()), port)
    for n in range(16):
        for sink in ('OUTA', 'OUTB'):
            totals = []
            for lane in LANES:
                total = 0
                for port in chain(n) + ['RD', sink]:
                    a, b = [length[f'{port}_{lane}{pol}'] for pol in 'PN']
                    require(abs(a-b) <= .15, f'{port} {lane} skew')
                    total += (a+b)/2
                totals.append(total)
            require(max(totals)-min(totals) <= 5, f'{n} {sink} skew')
    print('All 32 select combinations match HDMI, switch and physical redriver pad maps.')


def reference_planes():
    """Check all internal signal copper against the reserved return regions."""
    def xy(point):
        return pcbnew.ToMM(point.x), pcbnew.ToMM(point.y)

    left, top, right, bottom = bounds(board)
    returns, transitions = [], []
    inner = {}
    for t in board.GetTracks():
        net = t.GetNetname()
        if t.Type() == pcbnew.PCB_VIA_T:
            if net == 'GND':
                returns.append(xy(t.GetPosition()))
            elif net.startswith('MUX_') and net[-3:-1] in LANES and net[-1] in 'PN':
                transitions.append((net, *xy(t.GetPosition())))
            continue
        require(t.GetLayer() != pcbnew.In1_Cu, 'Unexpected L2 trace ' + net)
        if t.GetLayer() != pcbnew.In2_Cu:
            continue
        inner[net] = inner.get(net, 0.) + pcbnew.ToMM(t.GetLength())
        x, y = xy(t.GetStart())
        u, v = xy(t.GetEnd())
        r = pcbnew.ToMM(t.GetWidth()) / 2
        # Test the copper itself. The bounding box of an angled trace can
        # overlap a corner even when the trace stays outside the rectangle.
        corners = [(left, top), (right, top), (right, bottom), (left, bottom), (left, top)]
        gap = min(seg_dist((x, y), (u, v), a, b) for a, b in zip(corners, corners[1:]))
        require(not (left < x < right and top < y < bottom) and gap >= r - 1e-6,
                'L3 trace under TMDS crossover ' + net)
    require(len(transitions) == 16 and returns, 'Missing crossover vias')
    rows = [(n, x, y, round(min(math.dist((x, y), g) for g in returns), 3))
            for n, x, y in sorted(transitions)]
    require(max(r[-1] for r in rows) <= 1.10, 'Return via beyond 1.10 mm')
    require(sum(r[-1] <= .71 for r in rows) >= 6, 'Missing close inter-pair returns')
    webs = list(plane_webs(board))
    save('webs', ['layer', 'bank', 'x_mm', 'y_mm', 'continuous_120um'], webs)
    for layer in (pcbnew.In1_Cu, pcbnew.In2_Cu):
        name = board.GetLayerName(layer)
        row = sorted(w for w in webs if w[:2] == (name, 'row'))
        column = [w for w in webs if w[:2] == (name, 'column')]
        require(len(row) == len(column) == 3 and all(w[-1] for w in row + column),
                'Check all row and column ground webs on ' + name)
    save('returns', ['net', 'x_mm', 'y_mm', 'nearest_ground_via_mm'], rows)
    save('inner', ['net', 'length_mm'], [(n, round(d, 3)) for n, d in sorted(inner.items())])
    print('L3 routed nets:', len(inner), 'maximum distance to return via (mm):', max(r[-1] for r in rows))


def power_paths():
    """Single-route DC sensitivity, full length of each touched segment, no pour credit."""
    import heapq
    board.BuildConnectivity()
    graph = board.GetConnectivity()
    items = list(board.GetTracks()) + [p for f in board.GetFootprints() for p in f.Pads()]
    by_id = {i.m_Uuid.AsString(): i for i in items}

    def resistance(t):
        if t.Type() == pcbnew.PCB_PAD_T:
            return 0.
        if t.Type() == pcbnew.PCB_VIA_T:
            # 1.6 mm barrel with 20 um plating
            squares = 1.6 / (math.pi * pcbnew.ToMM(t.GetDrillValue()))
            thickness = .020
        else:
            squares = t.GetLength() / t.GetWidth()
            thickness = .035 if t.GetLayer() in (pcbnew.F_Cu, pcbnew.B_Cu) else .0175
        return 1.724e-5 * squares / thickness

    rows = []
    for net, start, end, ma in [('5V_IN', 'J1', 'Q1', 350), ('+5V', 'Q1', 'U1', 210),
                                ('+5V', 'Q1', 'U18', 110), ('+5V', 'Q1', 'U19', 110),
                                ('5V_OUTA', 'U18', 'J201', 55), ('5V_OUTB', 'U19', 'J202', 55),
                                ('+3V3', 'U1', 'R139', 210), ('RD_VCC', 'R139', 'U16', 150)]:
        pins = {k: i.GetParentFootprint().GetReference() for k, i in by_id.items()
                if i.Type() == pcbnew.PCB_PAD_T and i.GetNetname() == net}
        queue = [(0., k) for k, ref in pins.items() if ref == start]
        heapq.heapify(queue)
        dist = {}
        while queue:
            cost, key = heapq.heappop(queue)
            if key in dist:
                continue
            dist[key] = cost
            t = by_id[key]
            for item in list(graph.GetConnectedTracks(t)) + list(graph.GetConnectedPads(t)):
                other = item.m_Uuid.AsString()
                if item.GetNetname() == net and other not in dist:
                    heapq.heappush(queue, (cost + resistance(by_id[other]), other))
        targets = [k for k, ref in pins.items() if ref == end]
        require(targets and all(k in dist for k in targets), 'No copper route ' + net + ' to ' + end)
        ohm = max(dist[k] for k in targets)
        if end == 'R139':
            require(ohm < .15, 'U16 supply feed exceeds the rev B regression limit')
        rows.append([net, start, end, ma, round(1000*ohm, 2), round(ma*ohm, 2)])
        print('DC', rows[-1])
    save('power', ['net', 'from', 'to', 'load_mA', 'path_mOhm', 'drop_mV'], rows)


def ddc():
    # R140/R141 feed receive-only Schmitt inputs. The LV output is modelled
    # with a 50 ohm driver and a 10k pull-up. Check the incoming threshold
    # separately so the output model cannot conceal an invalid low.
    require(
        pads['U30']
        == {'1': 'TAP_SCL', '2': 'GND', '3': 'TAP_SDA', '4': 'RD_LVSDA', '5': '+3V3', '6': 'RD_LVSCL'},
        'Snoop buffer mapping',
    )
    for ref, sig in [('R85', 'SCL'), ('R86', 'SDA')]:
        require(pads[ref] == {'1': 'GND', '2': 'TAP_' + sig}, ref)
        require(board.FindFootprintByReference(ref).GetValue() == '220k', ref)
    rows = []
    for pull in (1500, 2000):
        for ron in (6, 9.5):
            for cap in (150, 300, 500, 700, 900):
                for ack in (100, 150):
                    for extra in (None, 10000, 4700):
                        deck = [
                            'DDC release',
                            'Vio io 0 3.3',
                            'Rlv io lv 10k',
                            'Clv lv 0 15p',
                            'Rbias n4 0 220k',
                            'Ctap n4 0 8p',
                            'Rdriver buf lv 50',
                            'Bbuf buf 0 v=3.3*(v(n4)>2.1)',
                            'Vcc v 0 5',
                            f'Rsrc v n0 {pull}',
                            'Rmon v n5 47k',
                            'Vctl en 0 pulse(5 0 2u 1n 1n 10u 20u)',
                            'Sack n5 0 en 0 sw',
                            f'.model sw sw(ron={ack} roff=1e12 vt=2.5 vh=0.1)',
                        ]
                        if extra:
                            deck.append(f'Rextra v n5 {extra}')
                        for i in range(6):
                            deck.append(f'C{i} n{i} 0 {cap / (4 if i in (0, 5) else 8)}p')
                            if i:
                                deck.append(f'R{i} n{i-1} n{i} {ron}')
                        deck += [
                            '.tran 2n 10u',
                            '.measure tran low FIND v(n0) AT=1u',
                            '.measure tran sink FIND v(n5) AT=1u',
                            '.measure tran tap FIND v(n4) AT=1u',
                            '.measure tran lvlow FIND v(lv) AT=1u',
                            '.measure tran lvhigh FIND v(lv) AT=9u',
                        ]
                        for i in (0, 5):
                            deck.append(
                                f'.measure tran tr{i} TRIG v(n{i}) VAL=1.5 RISE=1 TARG v(n{i}) VAL=3.5 RISE=1'
                            )
                        f = out / f'ddc-{pull}-{ron}-{cap}-{ack}-{extra}.cir'
                        f.write_text('\n'.join(deck + ['.end', '']))
                        log = subprocess.check_output(['ngspice', '-b', str(f)], text=True)
                        v = {
                            k: float(n)
                            for k, n in re.findall(
                                r'^(low|sink|tap|lvlow|lvhigh|tr0|tr5)\s+=\s+([-+.\de]+)', log, re.M
                            )
                        }
                        tr = max(v['tr0'], v['tr5']) * 1e6
                        valid = v['tap'] <= 0.8 and v['lvlow'] <= 0.3 and v['lvhigh'] >= 2.1
                        require(valid, 'Snoop input/output levels')
                        if cap <= 500:
                            require(tr <= 1, '500 pF DDC rise')
                        sink_ma = 1000 * v['sink'] / ack
                        rows.append(
                            [
                                pull,
                                ron,
                                cap,
                                ack,
                                extra or 0,
                                round(sink_ma, 3),
                                round(tr, 4),
                                v['low'],
                                v['tap'],
                                v['lvlow'],
                                v['lvhigh'],
                                tr <= 1,
                                valid,
                            ]
                        )
    save(
        'ddc',
        [
            'pull_ohm',
            'switch_ohm',
            'total_pF',
            'ack_ohm',
            'extra_pull_ohm',
            'sink_mA',
            'rise_us',
            'source_low_V',
            'buffer_input_V',
            'snoop_low_V',
            'snoop_high_V',
            'rise_ok',
            'snoop_ok',
        ],
        rows,
    )
    print('DDC snoop levels passed', len(rows), 'cases, rise > 1 us in', sum(not r[-2] for r in rows))


def hpd():
    require(board.FindFootprintByReference('R82').GetValue() == '4k7', 'HPD series value')
    for pin, net in zip(('22', '23', '8', '9'), ('OUT_HPD_A', 'OUT_HPD_B', 'SPARE0', 'SPARE1')):
        require(pads['U4'][pin] == net, 'Wrong U4 pin for ' + net)
    rows = []
    # Bound input error by 1 uA of leakage plus 25 mV of ADC/reference error.
    # Treat the killed path as a 1 ohm pull-down after the series resistor.
    for voltage in (0, 0.8, 2.4, 3.3, 5.0, 5.3):
        for source in (10, 1000, 2000, 4700):
            for mode in ('isolated', 'killed', 'released'):
                rd = 110000 if mode == 'released' else 1
                branch = 1e12 if mode == 'isolated' else 9.5 + 4700 + rd
                jack = voltage / (1 + source / 164000 + source / branch)
                ic = jack * rd / branch
                # Include resistor corners at the redriver. The kill current
                # is bounded by the minimum series resistance alone.
                weak = 9.5 + 4747 + rd
                ic_min = (voltage - 1e-6 * source) * rd / (weak * (1 + source / 162360) + source)
                kill_ma = voltage * 1000 / 4653 if mode == 'killed' else 0
                samples = []
                for upper in (81180, 82820):
                    for lower in (81180, 82820):
                        r = upper + source * branch / (source + branch)
                        v = voltage * branch / (source + branch) * lower / (r + lower)
                        require(r * lower / (r + lower) < 50000, "ADC source impedance")
                        err = 0.025 + 1e-6 * r * lower / (r + lower)
                        samples.extend((v - err, v + err))
                lo, hi = min(samples), max(samples)
                require(hi < 3.0, 'ADC headroom')
                if voltage <= 0.8:
                    require(hi < 0.65, 'HPD low threshold')
                elif mode != 'killed':
                    require(lo > 0.90, 'HPD high threshold')
                ok = 2.0 <= ic_min if voltage >= 2.4 and mode == 'released' else ic <= 0.8
                require(ok, 'Redriver HPD threshold')
                rows.append(
                    [
                        voltage,
                        source,
                        mode,
                        *[round(v, 4) for v in (jack, jack / 2, lo, hi, ic, kill_ma)],
                        round(ic_min, 4) if mode == 'released' else '',
                        ok,
                    ]
                )
    save(
        'hpd',
        [
            'V',
            'source_ohm',
            'mode',
            'jack_V',
            'adc_V',
            'adc_min_V',
            'adc_max_V',
            'ic_V',
            'kill_bound_mA',
            'released_min_V',
            'ic_ok',
        ],
        rows,
    )
    print('HPD ADC and nominal redriver thresholds passed', len(rows), 'cases')


def save(name, cols, rows):
    with (out / (name + '.csv')).open('w', newline='') as f:
        writer = csv.writer(f, lineterminator='\n')
        writer.writerow(cols)
        writer.writerows(rows)


def loss(segments, ports, f, load, corner, via=None):
    """Odd-mode ABCD cascade. Lengths in mm, GHz, pF, nH and ohms."""
    a, b, c, d = 1, 0, 0, 1

    def line(mm):
        nonlocal a, b, c, d
        gamma = mm * (0.01 * np.sqrt(f / 3) / 8.686 + 2j * np.pi * f * 0.006)
        x, y = np.cosh(gamma), np.sinh(gamma)
        a, b, c, d = a*x+b*y/50, a*y*50+b*x, c*x+d*y/50, c*y*50+d*x

    def lump(impedance, pf):
        nonlocal a, b, c, d
        z = impedance / 2
        y = 2j * np.pi * f * pf * 1e-3
        b, d = b+a*z, d+c*z
        a, c = a+b*y, c+d*y
        b, d = b+a*z, d+c*z

    for i, mm in enumerate(segments):
        if via is not None and i == len(ports):
            nh, pf, bottom = via
            line(mm - bottom - 2.7)
            lump(2j * np.pi * f * nh, pf)
            line(bottom)
            lump(2j * np.pi * f * nh, pf)
            line(2.7)
        else:
            line(mm)
        if i < len(ports):
            lump(((9.5, 10.5) if corner else (6.5, 8.2))[ports[i]], load)
    return 20 * np.log10(abs((a + b/50 + c*50 + d)/2))


def tmds():
    rows = []
    vias = []
    bottom = {}
    counts = {}
    for item in board.GetTracks():
        net = item.GetNetname()
        if net.startswith('MUX_') and net[-1] in 'PN':
            if item.Type() == pcbnew.PCB_VIA_T:
                counts[net] = counts.get(net, 0) + 1
            elif item.GetLayer() == pcbnew.B_Cu:
                bottom[net] = bottom.get(net, 0) + pcbnew.ToMM(item.GetLength())
    freq = np.linspace(0.01, 2.97, 297)
    for n in range(18):
        if n < 16:
            path = chain(n)
            ports = [((n >> i) & 1) ^ int(n < 8) for i in range(3)] + [int(n < 8)]
        else:
            path, ports = ['RD', 'OUT' + 'AB'[n-16]], [n-16]
        for lane in LANES:
            segs = [sum(length[p + '_' + lane + pol] for pol in 'PN') / 2 for p in path]
            if n < 16:
                for pol in 'PN':
                    name = 'MUX_' + lane + pol
                    require(counts.get(name) == 2, 'expected one bottom excursion for ' + name)
                    for nh, pf in ((0.6, 0.25), (1.2, 0.5), (1.6, 0.8)):
                        il = loss(segs, ports, freq, .85, True, (nh, pf, bottom[name]))
                        vias.append([n, lane, pol, nh, pf, round(bottom[name], 3),
                                     round(float(il[-1]), 3), round(float(max(il)), 3)])
            for cap in (0.5, 0.85, 1.0, 1.5):
                for corner in (False, True):
                    il = loss(segs, ports, freq, cap, corner)
                    rows.append([path[0] if n < 16 else path[1], lane, round(sum(segs), 3), cap, corner,
                                 *[round(x, 3) for x in (il[73], il[148], il[-1], max(il))]])
    save('vias', ['input', 'lane', 'pol', 'nH', 'pF', 'bottom_mm', 'dB_2970MHz', 'peak_dB'], vias)
    for nh in (.6, 1.2, 1.6):
        worst = max((r for r in vias if r[3] == nh), key=lambda r: r[-1])
        print('Worst via stress case (input, lane, polarity, nH, pF, B.Cu mm, 2.97 GHz dB, peak dB)', worst)
    save('tmds', ['path', 'lane', 'mm', 'shunt_pF', 'max_R', 'dB_740MHz', 'dB_1490MHz',
                  'dB_2970MHz', 'peak_dB_to_2970MHz'], rows)
    for cap in (0.5, 0.85, 1.0, 1.5):
        for corner in (False, True):
            group = [r for r in rows if r[3:5] == [cap, corner]]
            before = [r for r in group if r[0].startswith('IN')]
            after = [r for r in group if r[0].startswith('OUT')]
            print('%.2f pF max_R=%s pre 2.97 GHz %.2f..%.2f dB, worst in band %.2f dB, post %.2f dB' %
                  (cap, corner, min(r[-2] for r in before), max(r[-2] for r in before),
                   max(r[-1] for r in before), max(r[-2] for r in after)))


if __name__ == '__main__':
    topology()
    reference_planes()
    power_paths()
    hpd()
    ddc()
    tmds()
