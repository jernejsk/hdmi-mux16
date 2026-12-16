#!/usr/bin/env python3
"""Post-route finishing of the main board: silkscreen, outer GND pours, 3V3 island on In2,
GND stitching vias, zone fill.

python3 gen/main_finish.py      (hw/main/hdmi-mux16.kicad_pcb in place; rerunnable)
"""
import math
import os
import sys

import numpy as np
import pcbnew

GEN = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, GEN)
from main_pcb import PRJ, H, W  # noqa: E402
from pcbbase import IN2, MM, Pcb  # noqa: E402
from place import CLR, HOLE_PITCH, R, VIA_D, Grid, _dilate, init_grid, is_tmds, net_owner, pad_rect  # noqa: E402
from project import write_project  # noqa: E402

REV, DATE = 'B', '2026-12'
STITCH = 5.0          # GND stitching pitch along TMDS and the board edge
TMDS_POUR = 0.5       # Outer pour clearance (spec: other copper >= 0.5 mm from a TMDS pair)
CTRL = (W / 2 - 18.0, 138.0, W / 2 + 18.0, 170.0)   # control region: +3V3 island on In2


def drop_dangling_stitches(pcb):
    """after the fill: remove stitching vias that reach GND copper on fewer than two layers"""
    zones = [z for z in pcb.b.Zones() if z.GetNetname() == 'GND' and not z.GetIsRuleArea()]
    ends = set()
    for t in pcb.b.GetTracks():
        if t.Type() != pcbnew.PCB_VIA_T:
            ends |= {(t.GetStart().x, t.GetStart().y), (t.GetEnd().x, t.GetEnd().y)}
    n = 0
    for v in list(pcb.b.GetTracks()):
        if v.Type() != pcbnew.PCB_VIA_T or v.GetNetname() != 'GND' or v.IsLocked() or \
                (v.GetPosition().x, v.GetPosition().y) in ends:
            continue
        lays = {lay for z in zones for lay in z.GetLayerSet().CuStack()
                if z.HitTestFilledArea(lay, v.GetPosition(), 0)}
        if len(lays) < 2:
            pcb.b.Delete(v)
            n += 1
    if n:
        pcbnew.ZONE_FILLER(pcb.b).Fill(pcb.b.Zones())
    return n


def clear_previous(pcb):
    for d in list(pcb.b.GetDrawings()):
        if d.GetLayer() in (pcbnew.F_SilkS, pcbnew.B_SilkS):
            pcb.b.Delete(d)
    for z in list(pcb.b.Zones()):
        if z.GetZoneName() in ('GND pour', '3V3 island'):
            pcb.b.Delete(z)
    ends = set()
    for t in pcb.b.GetTracks():
        if t.Type() != pcbnew.PCB_VIA_T:
            ends |= {(t.GetStart().x, t.GetStart().y), (t.GetEnd().x, t.GetEnd().y)}
    for t in list(pcb.b.GetTracks()):
        if t.Type() == pcbnew.PCB_VIA_T and t.GetNetname() == 'GND' and \
                (t.GetPosition().x, t.GetPosition().y) not in ends and not t.IsLocked():
            pcb.b.Delete(t)


# ---------------------------------------------------------------- silkscreen
class Silk:
    """free-spot search for text: away from pads, courtyards and other labels"""

    def __init__(self, pcb):
        self.pcb = pcb
        self.g = Grid(W, H)
        self.g.mark_border(W, H, 0.6)
        for ref, fp in pcb.fps.items():
            b = pcb.bbox(ref)               # courtyard less its 0.25 mm margin ~ body
            self.g.mark_cy(b[0] + 0.2, b[1] + 0.2, b[2] - 0.2, b[3] - 0.2)
            for p in fp.Pads():
                self.g.mark_cy(*pad_rect(p, 0.2))
        # vias are tented (fab notes), so labels may cross them
        self.miss = []

    def text(self, s, x, y, size=1.5, rot=0, layer=pcbnew.F_SilkS, radius=5.0, rots=None, free=True):
        t = pcbnew.PCB_TEXT(self.pcb.b)
        t.SetText(s)
        t.SetLayer(layer)
        t.SetTextSize(pcbnew.VECTOR2I(MM(size), MM(size)))
        t.SetTextThickness(MM(max(0.15, size * 0.15)))
        if layer == pcbnew.B_SilkS:
            t.SetMirrored(True)
        self.pcb.b.Add(t)
        if not free:
            t.SetTextAngleDegrees(rot)
            t.SetPosition(pcbnew.VECTOR2I(MM(x), MM(y)))
            return t
        n = int(radius / 0.2)
        offs = sorted(((i * 0.2, j * 0.2) for i in range(-n, n + 1) for j in range(-n, n + 1)
                       if i * i + j * j <= n * n), key=lambda o: o[0] ** 2 + o[1] ** 2)
        for dx, dy in offs:
            for r in rots or (rot,):
                t.SetTextAngleDegrees(r)
                t.SetPosition(pcbnew.VECTOR2I(MM(x + dx), MM(y + dy)))
                bb = t.GetBoundingBox()
                box = [pcbnew.ToMM(v) for v in (bb.GetLeft(), bb.GetTop(), bb.GetRight(), bb.GetBottom())]
                if self.g.rect_free(box[0] - 0.1, box[1] - 0.1, box[2] + 0.1, box[3] + 0.1):
                    self.g.mark_cy(*box)
                    return t
        self.miss.append(s)
        self.pcb.b.Delete(t)
        return None


def on(pcb, net, pin=None):
    for r, fp in pcb.fps.items():
        for p in fp.Pads():
            if p.GetNetname() == net and (pin is None or p.GetNumber() == pin):
                return r
    raise KeyError(net)


def by_value(pcb, value):
    return [r for r, fp in pcb.fps.items() if fp.GetValue() == value][0]


def silkscreen(pcb):
    for fp in pcb.fps.values():
        fp.Reference().SetVisible(False)
    sk = Silk(pcb)
    for ref, fp in sorted(pcb.fps.items()):
        if not fp.GetFPIDAsString().endswith('HDMI_A_C2858275'):
            continue
        net = {p.GetNumber(): p.GetNetname() for p in fp.Pads()}['1']
        x, y = pcb.pos(ref)
        if net.startswith('IN'):
            n = int(net[2:].split('_')[0])
            side = 1 if x < W / 2 else -1
            sk.text('IN%d' % n, x + side * 3.0, y + side * 10.4, 1.5, rots=(0, 90), radius=4)
        else:
            name = {'OUTA': 'OUT-A MONITOR', 'OUTB': 'OUT-B CAPTURE'}[net.split('_')[0]]
            side = -1 if x < W / 2 else 1
            sk.text(name, x + side * 17.0, 6.0, 1.5, radius=6)
        # order-number marker under the connector body (hidden once the receptacle is fitted)
        if ref == 'J104':
            sk.text('JLCJLCJLCJLC', x - 3.2, y, 0.8, rot=90, free=False)
    bottom = [('5V DC', by_value(pcb, '5V 5.5/2.1'), 1.5), ('USB', on(pcb, 'VBUS', 'A4'), 1.5),
              ('NEXT', on(pcb, 'BTN_NEXT', '1'), 1.2), ('OUT', on(pcb, 'BTN_OUT', '1'), 1.2),
              ('RESET', [r for r in pcb.fps if r.startswith('SW') and
                         pcb.fps[r].Pads()[0].GetNetname() == 'NRST'][0], 1.2),
              ('SWD', by_value(pcb, 'SWD'), 1.5), ('SWD SH', by_value(pcb, 'SWD-SH'), 1.5)]
    for s, ref, size in bottom:
        bb = pcb.bbox(ref)
        sk.text(s, (bb[0] + bb[2]) / 2, bb[1] - 1.2, size, radius=6)
    for s, net in (('PWR', 'PWR_LED_A'), ('STAT', 'LED_STATUS_A'), ('A', 'LED_OUTA_A'), ('B', 'LED_OUTB_A'),
                   ('TX', 'FT_TXLED_A'), ('RX', 'FT_RXLED_A')):
        ref = [r for r in pcb.fps if r.startswith('D') and
               any(p.GetNetname() == net for p in pcb.fps[r].Pads())][0]
        bb = pcb.bbox(ref)
        sk.text(s, (bb[0] + bb[2]) / 2, bb[1] - 0.8, 0.8, radius=4.5, rots=(0, 90))
    ref = by_value(pcb, 'SWD')                          # pin 1 of the Cortex debug header
    px, py = pcb.pad(ref, '1')
    if not sk.text('1', px, py - 2.3, 1.0, radius=1.0):
        sk.miss.append('pin 1 of ' + ref)
    x, y = pcb.pad('J9', '1')
    sk.text('J9 1', x, y - 2.6, 0.9, radius=3)
    # Back view, switch labels beside their physical pins.
    for i, label in enumerate(('GND', 'RST', 'SCL', 'SDA', 'TDP', 'KILL',
                               'MUX', 'DMX', 'OUT', 'GND', 'RD+', '3V3'), 1):
        px, py = pcb.pad('J9', str(i))
        sk.text(label, px + (3.4 if i % 2 == 0 else -3.4), py, 0.85,
                layer=pcbnew.B_SilkS, free=False)
    for i, label in enumerate(('HI', 'HO', 'G', 'C', 'D', 'G', 'C', 'D', 'G',
                                'C', 'D', 'G', 'C', 'D', 'G'), 22):
        px, py = pcb.pad('TP%d' % i, '1')
        sk.text(label, px, py, 0.7, radius=2.2)
    sk.text('HDMI-MUX16', W / 2, 126.0, 2.5, radius=8)
    sk.text('rev %s  %s' % (REV, DATE), W / 2, 129.5, 1.2, radius=8)
    sk.text('HDMI-MUX16 rev %s' % REV, W / 2, H / 2, 3.0, layer=pcbnew.B_SilkS, free=False)
    return sk.miss


# ---------------------------------------------------------------- copper
def pours(pcb):
    e = 0.3
    outline = ((e, e), (W - e, e), (W - e, H - e), (e, H - e))
    pcb.zone('GND', pcbnew.F_Cu, outline, clearance=TMDS_POUR, name='GND pour').SetPadConnection(pcbnew.ZONE_CONNECTION_NONE)
    pcb.zone('GND', pcbnew.B_Cu, outline, clearance=TMDS_POUR, name='GND pour').SetPadConnection(pcbnew.ZONE_CONNECTION_NONE)
    if CTRL:
        x0, y0, x1, y1 = CTRL
        pcb.zone('+3V3', IN2, ((x0, y0), (x1, y0), (x1, y1), (x0, y1)), prio=1, clearance=0.3, name='3V3 island')


def stitch(pcb):
    """GND vias on a 5 mm lattice wherever one fits, plus a ring 0.9 mm outside every TMDS bundle"""
    g = init_grid(pcb, W, H, border=1.0, all_layers=True)
    own = net_owner(g, 'GND')
    other = (g.ob != 0) & (g.ob != own)
    rv = int(math.ceil((VIA_D / 2 + CLR) / R))
    ok = ~(_dilate(other, rv) | _dilate(g.tm, int(math.ceil(VIA_D / 2 / R))) | _dilate(g.cy, rv))
    if CTRL:
        x0, y0, x1, y1 = CTRL
        ok[int(y0 / R):int(y1 / R), int(x0 / R):int(x1 / R)] = False      # leave the 3V3 island alone
    ring = _dilate(g.tm, int(round((VIA_D / 2 + 0.4) / R))) & ok
    placed = []
    old = [(pcbnew.ToMM(v.GetPosition().x), pcbnew.ToMM(v.GetPosition().y)) for v in pcb.b.GetTracks()
           if v.Type() == pcbnew.PCB_VIA_T and v.GetNetname() == 'GND']

    def take(mask, pitch, cands):
        n = 0
        for j, i in cands:
            if not mask[j, i]:
                continue
            x, y = float(i * R), float(j * R)
            if any((x - a) ** 2 + (y - b) ** 2 < pitch * pitch for a, b in placed) or \
                    any((x - a) ** 2 + (y - b) ** 2 < HOLE_PITCH ** 2 for a, b in old):
                continue
            placed.append((x, y))
            pcb.via('GND', x, y, VIA_D, 0.3, locked=False)
            n += 1
        return n

    js, is_ = np.nonzero(ring)
    order = np.lexsort((is_, js))
    n_ring = take(ring, STITCH * 0.8, zip(js[order], is_[order]))
    lat = []
    k = int(round(STITCH / R))
    for j in range(0, ok.shape[0], k):
        for i in range(0, ok.shape[1], k):
            # nearest free cell within 1 mm of the lattice point
            sl = ok[max(0, j - 10):j + 11, max(0, i - 10):i + 11]
            jj, ii = np.nonzero(sl)
            if len(jj):
                d = (jj + max(0, j - 10) - j) ** 2 + (ii + max(0, i - 10) - i) ** 2
                m = int(np.argmin(d))
                lat.append((jj[m] + max(0, j - 10), ii[m] + max(0, i - 10)))
    n_lat = take(ok, STITCH * 0.8, lat)
    return n_ring, n_lat


def main():
    path = sys.argv[1] if len(sys.argv) > 1 else PRJ + '.kicad_pcb'
    pcb = Pcb.load(path)
    clear_previous(pcb)
    miss = silkscreen(pcb)
    if miss:
        print('labels without room:', miss)
    print('stitching vias (TMDS ring, lattice):', stitch(pcb))
    pours(pcb)
    pcbnew.ZONE_FILLER(pcb.b).Fill(pcb.b.Zones())
    print('dangling stitching vias removed:', drop_dangling_stitches(pcb))
    pcb.b.Save(path)
    write_project(os.path.dirname(path), os.path.basename(path)[:-len('.kicad_pcb')])


if __name__ == '__main__':
    main()
