"""Replay the reviewed pilot copper edits on a scratch copy of a66c5b01c2af."""

import csv
from collections import defaultdict
from pathlib import Path
import sys
import pcbnew as p
from pcbbase import Pcb, read_netlist

ROUTES = Path(__file__).with_name("pilot_routes.csv")


def record(t):
    via = t.Type() == p.PCB_VIA_T
    return tuple(
        map(
            str,
            (
                t.GetNetname(),
                "via" if via else t.GetLayerName(),
                *t.GetStart(),
                *t.GetEnd(),
                t.GetWidth(p.F_Cu) if via else t.GetWidth(),
                t.GetDrillValue() if via else 0,
                int(t.IsLocked()),
            ),
        )
    )


def replay(pcb):
    b = pcb.b
    items = defaultdict(list)
    for t in b.GetTracks():
        items[record(t)].append(t)
    with ROUTES.open() as f:
        rows = csv.reader(f)
        next(rows)
        for action, *row in rows:
            if action == "remove":
                if not items[tuple(row)]:
                    raise ValueError(f"Wrong starting copper: {row}")
                b.Delete(items[tuple(row)].pop())
                continue
            if action != "add":
                raise ValueError(action)
            net, layer, *values = row
            x, y, u, v, width, drill, locked = map(int, values)
            if layer == "via":
                t = p.PCB_VIA(b)
                t.SetLayerPair(p.F_Cu, p.B_Cu)
                t.SetPosition(p.VECTOR2I(x, y))
                t.SetDrill(drill)
            else:
                t = p.PCB_TRACK(b)
                t.SetLayer(b.GetLayerID(layer))
                t.SetStart(p.VECTOR2I(x, y))
                t.SetEnd(p.VECTOR2I(u, v))
            t.SetWidth(width)
            t.SetLocked(bool(locked))
            t.SetNet(pcb.netmap[net])
            b.Add(t)
            if record(t) != tuple(row):
                raise ValueError(row)


def prepare(path, sch):
    cs, ns = read_netlist(sch, str(Path(path).with_suffix(".net")))
    pcb = Pcb.load(path)
    b = pcb.b
    for ref in ("Q4", "Q5", "R85", "R86"):
        b.Delete(pcb.fps.pop(ref))
    parts = {
        "U30": (72.7, 68.1, 180),
        "C200": (71.55, 65.25, 0),
        "R85": (74.7, 60.5, 90),
        "R86": (75.5, 66.6, 90),
    }
    pcb.comps = {c["ref"]: c for c in cs if c["ref"] in parts}
    pcb.sheetfiles = {"Core": "core.kicad_sch"}
    pcb.nets = {}
    pcb._build()
    for ref, pos in parts.items():
        fp = pcb.fps[ref]
        pcb.put(ref, *pos)
        fp.Reference().SetVisible(False)
        fp.Value().SetVisible(False)
        for net, nodes in ns:
            for r, num in nodes:
                if r == ref:
                    fp.FindPadByNumber(num).SetNet(pcb.netmap[net])

    f = pcb.fps["R82"]
    if f.GetValue() != "10k":
        raise ValueError("Expected the pre-pilot 10k R82")
    f.SetValue("4k7")
    f.SetField("LCSC", "C25900")
    f.SetField("MPN", "0402WGF4701TCE")
    replay(pcb)
    for z in b.Zones():
        if z.GetZoneName() == "GND pour":
            z.SetPadConnection(p.ZONE_CONNECTION_NONE)
    p.ZONE_FILLER(b).Fill(b.Zones())
    pcb.save()


if __name__ == "__main__":
    prepare(*sys.argv[1:])
