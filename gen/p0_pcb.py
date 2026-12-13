#!/usr/bin/env python3
"""HDMI-MUX16 Phase 0 board: the main board's worst-case path, cut out at the same coordinates.

python3 gen/p0_pcb.py     (rebuilds hw/phase0/hdmi-mux16-p0.kicad_pcb from the schematic)
Run gen/main_pcb.py first: the inter-pair compensation (hw/main/build/fans.json) is the main board's.
"""
import json
import os
import sys

GEN = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, GEN)
import main_pcb as MP  # noqa: E402
from pcbbase import IN1, IN2, read_netlist  # noqa: E402
from project import write_project  # noqa: E402

HW = os.path.normpath(os.path.join(GEN, '..', 'hw', 'phase0'))
NAME = 'hdmi-mux16-p0'
PRJ = os.path.join(HW, NAME)
SHEETS = {'Power': 'power.kicad_sch', 'Inputs': 'in.kicad_sch', 'Tree': 'tree.kicad_sch', 'Core': 'core.kicad_sch',
          'Outputs': 'out.kicad_sch', 'Control': 'ctrl.kicad_sch'}
W, H = 100.0, 100.0                  # corner holes 93 x 93: bench rails (UART hub hole spacing)


def place_path(pcb):
    for k in (2, 3):
        pcb.put('J%d' % (100 + k), MP.CONN_X, MP.cy(k), 270)
    for j in (0, 1):
        pcb.put(pcb.mux('M1L%d' % j), MP.X1, MP.y1(j), 180)
    pcb.put(pcb.mux('M2L0'), MP.X2, MP.y2(0), 180)
    pcb.put(pcb.mux('M3L'), MP.X3, MP.Y3, 180)
    pcb.put(pcb.mux('M3R'), *MP.r180(MP.X3, MP.Y3), 0)
    pcb.put(pcb.mux('MUX'), MP.W / 2, MP.Y4, 270)
    pcb.put(pcb.ref('RD_D2P', '40'), MP.W / 2 + 0.2, MP.YT, 0)
    pcb.put(pcb.mux('RD'), MP.W / 2, MP.YD, 90)
    MP.place_outputs(pcb)


def build(comps, nets):
    fans = {int(k): v for k, v in json.load(open(os.path.join(MP.HW, 'build', 'fans.json'))).items()}
    pcb = MP.Main(PRJ + '.kicad_pcb', comps, nets, SHEETS)
    place_path(pcb)
    pcb.outline(W, H)
    rep = {}
    MP.route_conn_l1(pcb, 1, True, rep, both=False)
    MP.route_conn_l1(pcb, 1, False, rep, both=False)
    for src in ('M1L0', 'M1L1'):
        MP.route_tree_s(pcb, src, rep, halves=(0,))
    MP.route_tree_s(pcb, 'M2L0', rep, fans, halves=(0,))
    MP.route_l3_l4(pcb, rep)
    MP.route_l4_tdp(pcb, rep)
    MP.route_tdp_demux(pcb, rep, strap_gaps=True)
    MP.route_outputs(pcb, rep)
    return pcb, rep


def length_report(rep, out=None):
    lines = []
    seg = lambda p, l: (rep['%s_%sP' % (p, l)] + rep['%s_%sN' % (p, l)]) / 2  # noqa: E731
    for n in (2, 3):
        chain = ['IN%d' % n, 'M1L1', 'M2L0', 'M3L', 'MUX']
        tot = {l: sum(seg(p, l) for p in chain) for l in MP.LANES}
        lm = max(tot, key=tot.get)
        lines.append('IN%d pre-TDP %.2f (%s) skew %.2f | %s' % (n, tot[lm], lm, max(tot.values()) - min(tot.values()),
                                                              ' '.join('%.1f' % seg(p, lm) for p in chain)))
    for o in ('OUTA', 'OUTB'):
        post = {l: seg('RD', l) + seg(o, l) for l in MP.LANES}
        lines.append('%s post-TDP %s' % (o, ' '.join('%s %.2f' % kv for kv in post.items())))
    lines.append('dummy branches: M1L0 -> M2L0 %.1f, M3R -> L4 %.1f' % (
        max(seg('M1L0', l) for l in MP.LANES), max(seg('M3R', l) for l in MP.LANES)))
    txt = '\n'.join(lines)
    if out:
        open(out, 'w').write(txt + '\n')
    return txt


def main():
    os.makedirs(os.path.join(HW, 'build'), exist_ok=True)
    comps, nets = read_netlist(PRJ + '.kicad_sch', os.path.join(HW, 'build', 'netlist.net'))
    pcb, rep = build(comps, nets)
    if '--tmds' not in sys.argv:
        from p0_place import place_all
        from main_route import gnd_fanout
        _, fail = place_all(pcb, W, H)
        if fail:
            print('not placed or escaped:', ' '.join(map(str, fail)))
        n, fail = gnd_fanout(pcb, W, H, open_=0.1)
        print('GND fan-out vias', n, 'failed', fail)
    e = 0.3
    for lay in (IN1, IN2):
        pcb.zone('GND', lay, ((e, e), (W - e, e), (W - e, H - e), (e, H - e)), clearance=0.2, name='GND plane')
    pcb.save()
    write_project(HW, NAME)
    print(length_report(rep, os.path.join(HW, 'build', 'tmds_lengths.txt')))


if __name__ == '__main__':
    main()
