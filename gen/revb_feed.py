"""Apply the rev B supply and plane changes to the reviewed routed PCB."""
import sys
import pcbnew
from pcbbase import Pcb, MM

# L3, from the via north of R139 back to U1. Each tuple ends a segment.
START = (52.15, 52.65)
TRUNK = [
    (49.8, 52.65, 1.5), (41.2, 61.25, 1.0), (41.2, 64, 1.4),
    (40.6, 64.6, 1.4), (42.05, 66.05, 1.2), (42.05, 67.75, 1.2),
    (48, 73.7, 1.3), (48, 128.8, 1.5), (54.95, 135.75, .9),
    (54.95, 143.25, 1.2), (52.8, 145.4, .85), (52.8, 150.85, .8),
    (58.1, 156.15, .6), (58.1, 157.75, 1.5), (57.75, 158.1, 1.4),
    (58.7, 159.05, 1.1), (58.7, 161.8, 1.1), (60.1, 163.2, 1.5),
]


def apply(pcb):
    vias = {(t.GetPosition().x, t.GetPosition().y) for t in pcb.b.GetTracks()
            if t.Type() == pcbnew.PCB_VIA_T and t.GetNetname() == '+3V3'}
    for x, y in (START, TRUNK[-1][:2]):
        if not any(abs(a-MM(x)) < 5 and abs(b-MM(y)) < 5 for a, b in vias):
            raise ValueError('Feed via missing. Use the reviewed rev B routing.')
    if any(t.GetLayer() == pcbnew.In2_Cu and t.GetNetname() == '+3V3'
           and t.GetWidth() >= MM(.6) for t in pcb.b.GetTracks()):
        raise ValueError('Existing wide feed. Check the routing before applying this patch.')
    prev = START
    for x, y, width in TRUNK:
        pcb.track('+3V3', [prev, (x, y)], pcbnew.In2_Cu, width)
        prev = (x, y)
    # Move the power escape toward U16 so its antipad clears the via row.
    # Shift the four return vias just enough to meet 0.5 mm edge clearance.
    changed = 0
    for t in pcb.b.GetTracks():
        if not t.IsLocked():
            continue
        if t.GetNetname() == 'RD_VCC':
            for get, put in [(t.GetStart, t.SetStart), (t.GetEnd, t.SetEnd)]:
                q = get()
                if q.x == MM(64) and abs(q.y-MM(66.4125)) < 5:
                    dest = pcbnew.VECTOR2I(MM(64), MM(66.065))
                    if t.Type() == pcbnew.PCB_VIA_T:
                        t.SetPosition(dest)
                    else:
                        put(dest)
                    changed += 1
                    break
        if t.GetNetname() == 'GND' and t.Type() == pcbnew.PCB_VIA_T:
            q = t.GetPosition()
            if abs(q.x-MM(68.34)) < 5 and MM(67.8) < q.y < MM(73):
                t.SetPosition(pcbnew.VECTOR2I(MM(68.43), q.y))
                changed += 1
    if changed != 7:
        raise ValueError('Mismatch in crossover launch geometry')
    for z in pcb.b.Zones():
        if z.GetZoneName() == 'GND plane':
            z.SetLocalClearance(MM(.155))
            z.SetMinThickness(MM(.125))
        elif z.GetZoneName() == 'GND pour':
            z.SetLocalClearance(MM(.5))
    pcbnew.ZONE_FILLER(pcb.b).Fill(pcb.b.Zones())
    pcb.save()


if __name__ == '__main__':
    apply(Pcb.load(sys.argv[1]))
