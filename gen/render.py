#!/usr/bin/env python3
"""Render a board region to PNG for review.

python3 gen/render.py <board.kicad_pcb> <out.png> [x0 y0 x1 y1 (mm)] [--layers L,L] [--dpi N]
"""
import argparse
import os
import subprocess
import tempfile

ap = argparse.ArgumentParser()
ap.add_argument('pcb')
ap.add_argument('png')
ap.add_argument('box', nargs='*', type=float)
ap.add_argument('--layers', default='F.Cu,B.Cu,Edge.Cuts,F.Fab')
ap.add_argument('--dpi', type=int, default=0)
a = ap.parse_args()

with tempfile.TemporaryDirectory() as td:
    pdf = os.path.join(td, 'b.pdf')
    subprocess.run(['kicad-cli', 'pcb', 'export', 'pdf', '--mode-single', '-l', a.layers, '--scale', '1',
                    '--bg-color', '#101010', '--erd', '--ev', '-o', pdf, a.pcb],
                   check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    dpi = a.dpi
    args = ['pdftoppm', '-png', '-singlefile']
    if a.box:
        x0, y0, x1, y1 = a.box
        dpi = dpi or int(min(400, 1600 / max(x1 - x0, y1 - y0) * 25.4))
        # --mode-single at scale 1 plots board coordinates from the page origin
        px = lambda v: int(v / 25.4 * dpi)  # noqa: E731
        args += ['-r', str(dpi), '-x', str(px(x0)), '-y', str(px(y0)), '-W', str(px(x1 - x0)),
                 '-H', str(px(y1 - y0))]
    else:
        args += ['-r', str(dpi or 60)]
    subprocess.run(args + [pdf, a.png[:-4]], check=True)
print(a.png)
