#!/usr/bin/env python3
"""Post-route finishing of the Phase 0 board: silkscreen, outer GND pours, GND stitching, zone fill.

python3 gen/p0_finish.py      (hw/phase0/hdmi-mux16-p0.kicad_pcb in place; rerunnable)
"""
import os
import sys

import pcbnew

GEN = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, GEN)
import main_finish as MF  # noqa: E402
from p0_pcb import PRJ, H, W  # noqa: E402
from p0_sch import CTRL, DIP  # noqa: E402
from pcbbase import Pcb  # noqa: E402
from project import write_project  # noqa: E402

MF.W, MF.H, MF.CTRL = W, H, None

SHORT = {'OUT5V_EN_A': '5VEN_A', 'OUT5V_EN_B': '5VEN_B', 'OUT5V_FLT_A': 'FLT_A', 'OUT5V_FLT_B': 'FLT_B',
         'OUT_HPD_A': 'HPD_A', 'OUT_HPD_B': 'HPD_B', 'IN2_5VS': 'IN2_5V', 'IN3_5VS': 'IN3_5V', 'I2C1_SCL': 'SCL',
         'I2C1_SDA': 'SDA'}
PROBE = {'IN2_SCL': 'SCL', 'IN2_SDA': 'SDA', 'IN3_SCL': 'SCL', 'IN3_SDA': 'SDA', 'IN3_HPD': 'HPD',
         'OUTA_SCL': 'SCL', 'OUTA_SDA': 'SDA', 'OUTA_HPD': 'HPD', 'OUTB_SCL': 'SCL', 'OUTB_SDA': 'SDA',
         'OUTB_HPD': 'HPD', 'RD_HPDIN': 'HPD_IN', 'MUX_HPD': 'HPD_OUT', 'GND': 'GND', '+5V': '5V', '+3V3': '3V3',
         '5V_IN': '5V_IN'}


def silkscreen(pcb):
    for fp in pcb.fps.values():
        fp.Reference().SetVisible(False)
    sk = MF.Silk(pcb)
    for ref, fp in sorted(pcb.fps.items()):
        if not fp.GetFPIDAsString().endswith('HDMI_A_C2858275'):
            continue
        net = {p.GetNumber(): p.GetNetname() for p in fp.Pads()}['1']
        x, y = pcb.pos(ref)
        if net.startswith('IN'):
            s = 'IN%s' % net[2:].split('_')[0]
            if not sk.text(s, x + 3.0, y + 10.4, 1.5, rots=(0, 90), radius=4):
                sk.miss.pop()
                sk.text(s, x + 3.0, y - 10.4, 1.5, rots=(0, 90), radius=4)
        elif net.startswith('OUTA'):
            sk.text('OUT-A MONITOR', x - 17.0, 6.0, 1.5, radius=6)
        else:
            sk.text('OUT-B\nCAPTURE', x - 12.0, 4.0, 1.0, radius=3)
        if ref == 'J102':
            sk.text('JLCJLCJLCJLC', x - 3.2, y, 0.8, rot=90, free=False)
    sk.text('HDMI-MUX16 PHASE 0', 14.0, 10.5, 1.5, radius=6)
    sk.text('rev %s  %s' % (MF.REV, MF.DATE), 14.0, 13.0, 1.0, radius=6)
    dip = [r for r in pcb.fps if r.startswith('SW')][0]
    legend = ['%s ON:' % dip] + ['%d %s' % (k + 1, lbl) for k, (_, _, lbl) in enumerate(DIP)] + ['all OFF = safe']
    sk.text('\n'.join(legend), 9.0, 22.0, 1.0, radius=8)
    hdr = [r for r in pcb.fps if pcb.fps[r].GetValue() == 'CTRL' and r.startswith('J')][0]
    pins = list(CTRL) + ['GND'] * (24 - len(CTRL))
    rows = ['%-2d %-7s %2d %s' % (2 * k + 1, SHORT.get(pins[2 * k], pins[2 * k]), 2 * k + 2,
                                  SHORT.get(pins[2 * k + 1], pins[2 * k + 1])) for k in range(12)]
    sk.text('%s CTRL\n' % hdr + '\n'.join(rows), 12.0, 38.0, 0.8, radius=10)
    bb = pcb.bbox(hdr)
    sk.text('CTRL', (bb[0] + bb[2]) / 2, bb[1] - 1.0, 1.2, radius=4)
    for s, ref, size in (('5V DC', MF.by_value(pcb, '5V 5.5/2.1'), 1.5), ('I2C', MF.by_value(pcb, 'I2C'), 1.0)):
        bb = pcb.bbox(ref)
        sk.text(s, (bb[0] + bb[2]) / 2, bb[1] - 1.2, size, radius=6, rots=(0, 90))
    led = [r for r in pcb.fps if r.startswith('D') and any(p.GetNetname() == 'PWR_LED_A' for p in pcb.fps[r].Pads())][0]
    bb = pcb.bbox(led)
    sk.text('PWR', (bb[0] + bb[2]) / 2, bb[1] - 0.8, 0.8, radius=5, rots=(0, 90))
    for ref, fp in sorted(pcb.fps.items()):
        if not ref.startswith('TP'):
            continue
        net = fp.Pads()[0].GetNetname()
        x, y = pcb.pos(ref)
        sk.text(PROBE.get(net, net), x, y - 1.4, 0.7, radius=4, rots=(0, 90))
    sk.text('HDMI-MUX16 Phase 0 rev %s' % MF.REV, W / 2, H / 2, 3.0, layer=pcbnew.B_SilkS, free=False)
    return sk.miss


def main():
    path = sys.argv[1] if len(sys.argv) > 1 else PRJ + '.kicad_pcb'
    pcb = Pcb.load(path)
    MF.clear_previous(pcb)
    miss = silkscreen(pcb)
    if miss:
        print('labels without room:', miss)
    print('stitching vias (TMDS ring, lattice):', MF.stitch(pcb))
    MF.pours(pcb)
    pcbnew.ZONE_FILLER(pcb.b).Fill(pcb.b.Zones())
    print('dangling stitching vias removed:', MF.drop_dangling_stitches(pcb))
    pcb.b.Save(path)
    write_project(os.path.dirname(path), os.path.basename(path)[:-len('.kicad_pcb')])


if __name__ == '__main__':
    main()
