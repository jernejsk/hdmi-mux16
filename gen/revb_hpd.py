"""Update the reviewed 68bb667e522a PCB in a scratch directory."""

import subprocess
import sys
from pathlib import Path
import pcbnew as p
import grouter
from main_pcb import W, H


class FixedRouter(grouter.Router):
    def adopt(self):
        self.kept = {}  # Only route the four removed nets.


def update(src, dst):
    b = p.LoadBoard(src)
    nets = b.GetNetsByName()
    signals = ["OUT_HPD_A", "OUT_HPD_B", "SPARE0", "SPARE1"]
    if b.FindFootprintByReference("U4").FindPadByNumber("8").GetNetname() != signals[0]:
        raise ValueError("Expected the pre-ADC routed rev B board")
    # Preserve the long runs. Cut A near U4 and exchange B and SPARE1
    # where they pass each other around (80,142) mm.
    for t in list(b.GetTracks()):
        if t.GetNetname() in signals:
            if t.GetNetname() == signals[0] and not (
                min(t.GetStart().x, t.GetEnd().x) > 57000000
                and 148000000 < min(t.GetStart().y, t.GetEnd().y) < 157000000
            ):
                continue
            if t.GetNetname() == signals[1]:
                if t.GetStart().x == 80250000 and t.GetEnd().x == 78500000:
                    b.Delete(t)
                elif (
                    max(t.GetStart().x, t.GetEnd().x) <= 78500000
                    and min(t.GetStart().y, t.GetEnd().y) >= 120000000
                ):
                    t.SetNet(nets["SPARE1"])
                continue
            if (
                t.GetNetname() == signals[3]
                and min(t.GetStart().y, t.GetEnd().y) >= 145950000
            ):
                t.SetNet(nets["OUT_HPD_B"])
                continue
            if (
                t.GetNetname() == signals[2]
                and max(t.GetStart().y, t.GetEnd().y) <= 142550000
            ):
                continue
            if (
                t.GetNetname() == signals[3]
                and max(t.GetStart().y, t.GetEnd().y) <= 136750000
            ):
                continue
            if (
                t.GetNetname() == signals[0]
                and max(t.GetStart().y, t.GetEnd().y) <= 149400000
            ):
                t.SetNet(nets[signals[2]])
                continue
            b.Delete(t)
            continue
        if t.GetNetname() not in ("RD_MODE", "MUX_HPD"):
            continue
        if (
            t.GetLayer() == p.F_Cu
            and t.Type() != p.PCB_VIA_T
            and abs(t.GetStart().y - 66167500) < 5
            and abs(t.GetEnd().y - 66412500) < 5
        ):
            b.Delete(t)
            continue
        for get, put in ((t.GetStart, t.SetStart), (t.GetEnd, t.SetEnd)):
            q = get()
            if min(abs(q.y - y) for y in (66412500, 66167500)) < 5 and q.x in (
                62300000,
                65699999,
            ):
                q.y = 66065000
                if t.Type() == p.PCB_VIA_T:
                    t.SetPosition(q)
                    break
                put(q)
    for pin, net in zip(("22", "23", "8", "9"), signals):
        b.FindFootprintByReference("U4").FindPadByNumber(pin).SetNet(nets[net])
    for ref in ("R88", "R89", "R94", "R95"):
        f = b.FindFootprintByReference(ref)
        f.SetValue("82k")
        f.SetField("LCSC", "C4142")
        f.SetField("MPN", "0402WGF8202TCE")
    b.Save(dst)
    grouter.LAYERS = (p.F_Cu, p.B_Cu, p.In2_Cu)
    r = FixedRouter(dst, W, H, str(Path(dst).parent))
    r.run(signals, 2)
    if r.failed:
        raise ValueError(f"Unrouted nets {r.failed}")
    r.emit()

    # Remove unused single-layer vias left by the four route cuts.
    r.prune()
    r.save()
    # Isolate KiCad SWIG objects after the router removes tracks.
    subprocess.run([sys.executable, __file__, "--finish", dst], check=True)


def trim_spare(b):
    # The return to J6 now turns on B.Cu before the old via. Remove the
    # unused via and the four short segments on its front side.
    removed = 0
    for t in list(b.GetTracks()):
        if t.GetNetname() != "SPARE0":
            continue
        a = t.GetStart()
        if (
            t.GetLayer() == p.F_Cu
            and 47000000 <= a.x <= 47600000
            and 141350000 <= a.y <= 142300000
        ):
            b.Delete(t)
            removed += 1
        elif t.GetLayer() == p.B_Cu and (a.x, a.y) == (47550000, 141300000):
            t.SetStart(p.VECTOR2I(47500000, 141350000))
    if removed != 5:
        raise ValueError("Check SPARE0 via and stub")


def finish(path):
    b = p.LoadBoard(path)
    # Translate two 45 degree bends by 180 um without changing their
    # length. Offset both sideband vias by 75 um toward the center.
    for t in b.GetTracks():
        n = t.GetNetname()
        if n not in ("RD_MODE", "MUX_HPD", "MUX_D2N", "MUX_CKP"):
            continue
        for get, put in ((t.GetStart, t.SetStart), (t.GetEnd, t.SetEnd)):
            q = get()
            if (
                n in ("MUX_D2N", "MUX_CKP")
                and t.GetLayer() == p.F_Cu
                and min(abs(q.y - y) for y in (65469606, 66219606)) < 5
            ):
                q.y -= 180000
                put(q)
            if n in ("RD_MODE", "MUX_HPD") and q.y == 66065000:
                q.x += 75000 if n == "MUX_HPD" else -75000
                if t.Type() == p.PCB_VIA_T:
                    t.SetPosition(q)
                    break
                put(q)
    trim_spare(b)
    p.ZONE_FILLER(b).Fill(b.Zones())
    b.Save(path)


if __name__ == "__main__":
    if sys.argv[1] == "--finish":
        finish(sys.argv[2])
    else:
        update(*sys.argv[1:])
