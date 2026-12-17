"""Finite-window voltage transfer at 2.97 GHz. No incident-wave de-embedding."""

import csv
from pathlib import Path
import sys
import numpy as np


def connectivity(path):
    """Independently rasterize PEC edges at their midpoints on both outer layers."""
    import xml.etree.ElementTree as ET
    from collections import defaultdict

    root = ET.parse(path)
    axes = [np.fromstring(root.findtext(".//" + k + "Lines"), sep=",") for k in "XY"]
    graph = defaultdict(set)

    def join(a, b):
        graph[a].add(b)
        graph[b].add(a)

    def vertex(node):
        return np.array([float(node.get(k)) for k in "XY"])

    def grid(pt):
        return tuple(int(np.argmin(abs(a - x))) for a, x in zip(axes, pt))

    for obj in root.findall(".//Metal/Primitives/*"):
        if obj.tag == "Box":
            continue
        if obj.tag == "Cylinder":
            center = vertex(obj[0])
            r = float(obj.get("Radius"))
            if r < 0.2:
                i, j = grid(center)
                join((i, j, 0), (i, j, 1))
                continue
            low, high = center - r, center + r
            layer = int(float(obj[0].get("Z")) > 1)
        else:
            corners = np.array([[float(n.get(k)) for k in ("X1", "X2")] for n in obj])
            low, high = corners.min(axis=0), corners.max(axis=0)
            layer = int(float(obj.get("Elevation")) > 1)
        i, j = grid(low)
        u, v = grid(high)
        x, y = np.meshgrid(np.arange(i, u + 1), np.arange(j, v + 1))
        for dx, dy in ((0, 1), (1, 0)):
            pts = np.stack(
                [(a[index] + a[index + d]) / 2 for a, index, d in zip(axes, (x, y), (dx, dy))], axis=-1
            )
            if obj.tag == "Cylinder":
                mask = np.sum((pts - center) ** 2, axis=-1) <= r * r
            else:
                mask = np.ones(x.shape, dtype=bool)
                for a, b in zip(corners, np.roll(corners, -1, axis=0)):
                    mask &= (b[0] - a[0]) * (pts[..., 1] - a[1]) - (b[1] - a[1]) * (
                        pts[..., 0] - a[0]
                    ) <= 1e-12
            for m, n in zip(x[mask], y[mask]):
                join((m, n, layer), (m + dx, n + dy, layer))
    ports = {e.get("Name"): (*grid(vertex(e.find(".//P1"))), 1) for e in root.findall(".//ProbeBox")}
    for k in range(8):
        stack = [ports["in" + str(k)]]
        seen = set()
        while stack:
            a = stack.pop()
            if a not in seen:
                seen.add(a)
                stack.extend(graph[a] - seen)
        found = {name for name, pt in ports.items() if pt in seen}
        if found != {"in" + str(k), "out" + str(k)}:
            raise ValueError(f"{path}: wrong port connectivity {found}")


def transfer(path, index):
    traces = np.array(
        [np.loadtxt(path / (side + str(k)), comments="%") for side in ("in", "out") for k in range(8)]
    )
    t = traces[0, :, 0]
    assert np.allclose(traces[:, :, 0], t, rtol=0, atol=1e-16)
    u = traces[:, :, 1]
    if not np.isfinite(u).all() or u.max() <= 0 or np.max(abs(u[:, -10:])) > 0.01 * np.max(abs(u)):
        raise ValueError(f"Check excitation or decay in {path}")

    def values(end):
        v = (u[:, t <= end] @ np.exp(-2j * np.pi * 2.97e9 * t[t <= end])).reshape(2, 4, 2)
        d = v[:, :, 0] - v[:, :, 1]
        y = d[1] / d[0, index]
        db = lambda x: 20 * np.log10(abs(x))
        return db(y[index]), db(np.max(abs(np.delete(y, index)))), db(v[1, index].sum() / d[0, index])

    if t[-1] < 0.9e-9:
        raise ValueError("Insufficient time record")
    result = values(0.9e-9)
    return [*result, abs(result[0] - values(0.7e-9)[0])]


if __name__ == "__main__":
    w = csv.writer(sys.stdout, lineterminator="\n")
    w.writerow(
        ["mesh_mm", "revision", "drive", "through_dB", "worst_coupling_dB", "imbalance_dB", "window_delta_dB"]
    )
    for step in (".075", ".05"):
        for revision in ("before", "after"):
            for i, lane in enumerate(("D0", "D1", "D2", "CK")):
                path = Path(sys.argv[1]) / f"em-{revision}-{step}-{i}"
                connectivity(path / "line.xml")
                w.writerow([step, revision, lane, *[round(x, 4) for x in transfer(path, i)]])
