"""Generate and run a four-pair openEMS coupon extracted from the KiCad crossover."""

import argparse
import math
from pathlib import Path
import subprocess
import xml.etree.ElementTree as ET

import numpy as np
import pcbnew as p

NETS = ["MUX_" + lane + pol for lane in ("D0", "D1", "D2", "CK") for pol in "PN"]


def tag(parent, kind, **attrs):
    return ET.SubElement(parent, kind, {k: str(v) for k, v in attrs.items()})


def point(parent, kind, x, y, z):
    return tag(parent, kind, X=x, Y=y, Z=z)


def box(obj, priority, a, b):
    shape = tag(obj, "Box", Priority=priority)
    point(shape, "P1", *a)
    point(shape, "P2", *b)


def cylinder(obj, priority, x, y, a, b, r):
    shape = tag(obj, "Cylinder", Priority=priority, Radius=r)
    point(shape, "P1", x, y, a)
    point(shape, "P2", x, y, b)


def build(board, step, drive, steps):
    root = ET.Element("openEMS")
    fd = tag(root, "FDTD", NumberOfTimesteps=steps, endCriteria="1e-5", OverSampling=8, TimeStepFactor=0.8)
    tag(fd, "Excitation", Type=0, f0=0, fc=12e9)
    tag(
        fd, "BoundaryCond", **{k + s: ("PML_8" if k != "z" else "PEC") for k in "xyz" for s in ("min", "max")}
    )
    cs = tag(root, "ContinuousStructure", CoordSystem=0)
    grid = tag(cs, "RectilinearGrid", DeltaUnit=0.001, CoordSystem=0)
    for k, start, end in [("X", 59, 69), ("Y", 63, 79)]:
        tag(grid, k + "Lines").text = ",".join(f"{v:.6f}" for v in np.arange(start, end + 0.01, step))
    tag(grid, "ZLines").text = (
        "-1,-0.7,-0.45,-0.25,-0.10,0,0.05,0.10,0.18,0.30,0.50,0.8,1.10,1.30,1.42,1.50,1.55,1.60,1.70,1.85,2.05,2.30,2.60"
    )
    props = tag(cs, "Properties")

    def prop(kind, name, **attrs):
        obj = tag(props, kind, Name=name, **attrs)
        if kind == "Material":
            tag(obj, "Property", Epsilon=4.2, Kappa=0.012)
        return tag(obj, "Primitives")

    fr = prop("Material", "FR4")
    metal = prop("Metal", "Cu")
    box(fr, 1, (59, 63, 0), (69, 79, 1.6))
    for z in (0.1, 1.5):
        box(metal, 2, (59, 63, z), (69, 79, z))

    def xy(q):
        return (q.x / 1e6, q.y / 1e6)

    ends = {n: [] for n in NETS}
    for t in board.GetTracks():
        n = t.GetNetname()
        x, y = xy(t.GetStart())
        if t.Type() == p.PCB_VIA_T:
            if not (59.6 < x < 68.7 and 64.9 < y < 74.1):
                continue
            if n not in NETS and n != "GND":
                # Include clearance holes for nearby sideband escapes.
                cylinder(fr, 3, x, y, 0, 1.6, 0.405)
                continue
            if n != "GND":
                cylinder(fr, 3, x, y, 0, 1.6, 0.405)
            cylinder(metal, 4, x, y, 0, 1.6, 0.15)
            for z in (0, 1.6):
                cylinder(metal, 5, x, y, z - 0.01, z + 0.01, 0.25)
        elif n in NETS:
            u, v = xy(t.GetEnd())
            z = 1.6 if t.GetLayer() == p.F_Cu else 0
            if z:
                ends[n].extend([(x, y), (u, v)])
            dx, dy = u - x, v - y
            # PEC strips, half-width extension at the bends.
            h = 0.075 / math.hypot(dx, dy)
            a, b = dx * h, dy * h
            poly = tag(metal, "Polygon", Priority=5, Elevation=z, NormDir=2)
            for i, j in [
                (x - a - b, y - b + a),
                (u + a - b, v + b + a),
                (u + a + b, v + b - a),
                (x - a + b, y - b - a),
            ]:
                tag(poly, "Vertex", X1=i, X2=j)
    for i, n in enumerate(NETS):
        for name, (x, y) in [
            ("in", max(ends[n], key=lambda q: q[1])),
            ("out", min(ends[n], key=lambda q: q[1])),
        ]:
            key = name + str(i)
            x, y = round(59 + round((x - 59) / step) * step, 6), round(63 + round((y - 63) / step) * step, 6)
            lo, hi = (x, y, 1.5), (x, y, 1.6)
            box(prop("LumpedElement", "R" + key, Direction=2, R=50, Caps=1), 8, lo, hi)
            if name == "in" and i // 2 == drive:
                box(
                    prop("Excitation", "src" + key, Type=0, Excite="0,0," + str((-1) ** i * 10000)), 9, lo, hi
                )
            box(prop("ProbeBox", key, Type=0, Weight=1), 10, lo, hi)
    return ET.ElementTree(root)


if __name__ == "__main__":
    a = argparse.ArgumentParser()
    a.add_argument("pcb")
    a.add_argument("work", type=Path)
    a.add_argument("--solver", default="openEMS")
    a.add_argument("--step", type=float, default=0.1)
    a.add_argument("--steps", type=int, default=15000)
    a.add_argument("--pair", type=int, default=0, choices=range(4))
    args = a.parse_args()
    args.work.mkdir(exist_ok=True, parents=True)
    tree = build(p.LoadBoard(args.pcb), args.step, args.pair, args.steps)
    tree.write(args.work / "line.xml")
    subprocess.run([args.solver, "line.xml", "--numThreads=4"], cwd=args.work, check=True)
