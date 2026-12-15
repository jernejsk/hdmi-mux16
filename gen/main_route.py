#!/usr/bin/env python3
"""Routing of everything but TMDS: GND via fan-out (called by the board scripts), then
gen/grouter.py for the rest.

python3 gen/main_route.py [--p0] [rounds]     (main board, or the Phase 0 board with --p0)

Run it again to continue: the tracks it made are kept and only the open nets are routed.
"""
import os
import sys
import time

import pcbnew

from place import init_grid, maze

GEN = os.path.dirname(os.path.abspath(__file__))


def _mm(v):
    return (pcbnew.ToMM(v.x), pcbnew.ToMM(v.y))


def connected(pad, items):
    bb = pad.GetBoundingBox()
    bb.Inflate(pcbnew.FromMM(0.05))
    return any(bb.Contains(pcbnew.VECTOR2I(*[pcbnew.FromMM(c) for c in q])) for q in items)


def gnd_fanout(pcb, w, h, net='GND', open_=0.0):
    """own via for every SMD pad of net that has no track or via yet (the router does not route to planes).
    open_: extra via clearance on top of the grid's (the grid keeps one owner per cell)"""
    g = init_grid(pcb, w, h, all_layers=True)
    ends, vias = [], []
    for t in pcb.b.GetTracks():
        if t.GetNetname() == net:
            ends += [_mm(t.GetPosition())] if t.Type() == pcbnew.PCB_VIA_T else [_mm(t.GetStart()), _mm(t.GetEnd())]
            if t.Type() == pcbnew.PCB_VIA_T:
                vias.append(_mm(t.GetPosition()))
    done, fail = 0, []
    for ref in sorted(pcb.fps):
        fp = pcb.fps[ref]
        if pcb.pos(ref) == (0.0, 0.0):
            continue
        pth = {p.GetNumber() for p in fp.Pads() if p.GetAttribute() == pcbnew.PAD_ATTRIB_PTH}
        for p in fp.Pads():
            if p.GetNetname() != net or p.GetAttribute() != pcbnew.PAD_ATTRIB_SMD or p.GetNumber() in pth \
                    or connected(p, ends):
                continue
            for win, no_cy in ((1.2, False), (2.5, True), (4.0, True), (4.0, False)):   # short first
                try:
                    _, pts = maze(pcb, g, ref, p.GetNumber(), win=win, skip=0.5, w=0.3, no_cy=no_cy, open_=open_,
                                  vias=vias)
                    ends.append(pts[-1])
                    vias.append(pts[-1])
                    done += 1
                    break
                except RuntimeError:
                    pass
            else:
                fail.append('%s.%s' % (ref, p.GetNumber()))
    return done, fail


def main():
    sys.path.insert(0, GEN)
    import grouter
    if '--p0' in sys.argv:
        from p0_pcb import HW, PRJ, W, H
    else:
        from main_pcb import HW, PRJ, W, H
        grouter.LAYERS = (pcbnew.F_Cu, pcbnew.B_Cu, pcbnew.In2_Cu)
    from project import write_project
    build = os.path.join(HW, 'build')
    os.makedirs(build, exist_ok=True)
    t0 = time.time()
    with open(os.path.join(build, 'route.log'), 'w') as f:
        def log(s):
            print(s, flush=True)
            f.write(s + '\n')
        args = [a for a in sys.argv[1:] if not a.startswith('--')]
        r = grouter.route(PRJ + '.kicad_pcb', W, H, build, log=log, rounds=int(args[0]) if args else 6)
        log('%.0f s, %d nets routed, open: %s' % (time.time() - t0, len(r.routed),
                                                   sorted({n for n, _ in r.failed}) or 'none'))
    write_project(HW, os.path.basename(PRJ))


if __name__ == '__main__':
    main()
