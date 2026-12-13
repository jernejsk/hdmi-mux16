#!/usr/bin/env python3
"""Project footprints (hw/lib/hdmi-mux16.pretty) from easyeda2kicad exports of the LCSC parts.

HDMI_A_C2858275  shell legs renumbered 20 -> SH (Connector:HDMI_A). Signal pads at local
                 y=-3.36 (pin 1 at x=+4.5), mouth at y=+7.9.
DC-005_C16214    pads renumbered to Connector:Barrel_Jack_Switch: rear contact = 1 (centre pin,
                 +5 V), middle contact = 2 (sleeve), side contact = 3 (switch). Mouth at x=-10.65.
BH127VS-10P      1.27 mm 2x5 SMD box header (Cortex debug, Connector:Conn_ARM_JTAG_SWD_10).
TS-1187A         5.1 mm tactile switch; pads 1-2 and 3-4 are joined inside (Switch:SW_MEC_5G).
SW_DIP_x08       8-way DIP switch (Phase 0), pads match Switch:SW_DIP_x08.
*_EPV            KiCad WQFN footprints with exposed-pad thermal vias at 0.3 mm drill (JLCPCB standard)
                 and paste windows kept 0.1 mm or more clear of the vias.
Courtyards of the jack, switch and box header are grown to a rectangle around all pads (the sources
left pads outside or had none). The HDMI courtyard stays the body outline: its shell legs stick out
0.6 mm on the sides, where the LEDs between the connectors sit 0.4 mm away from them.
Sources: ~/research/hdmi-mux16/easyeda{,2,3}/lib.pretty (run easyeda2kicad to recreate).
"""
import os
import shutil

import pcbnew

GEN = os.path.dirname(os.path.abspath(__file__))
LIB = os.path.normpath(os.path.join(GEN, '..', 'hw', 'lib'))
OUT = os.path.join(LIB, 'hdmi-mux16.pretty')
OUT3D = os.path.join(LIB, 'hdmi-mux16.3dshapes')
SRC = os.path.expanduser('~/research/hdmi-mux16')

FPS = [
    # name, src lib, src footprint, src 3D (wrl), pad renumbering, description, smd
    ('HDMI_A_C2858275', 'easyeda', 'HDMI-SMD_HDMI-19PIN-043', 'HDMI-SMD_HDMI-9PIN-043',
     {'20': 'SH'}, 'HDMI type A receptacle, SMD signal pads, THT shell (LCSC C2858275)', False),
    ('DC-005_C16214', 'easyeda2', 'DC-IN-TH_DC-005-5.5-2.0', 'DC-IN-TH_DC-5520-1',
     {'4': '1', '3': '2', '2': '3'}, 'DC-005 barrel jack 5.5x2.0 mm, THT (LCSC C16214)', False),
    ('BH127VS-10P_C42462826', 'easyeda2', 'IDC-SMD_10P-P1.27_BH127VS-10P-H49', None,
     {}, '2x5 1.27 mm SMD box header, Cortex debug (LCSC C42462826)', True),
    ('TS-1187A_C318884', 'easyeda2', 'SW-SMD_4P-L5.1-W5.1-P3.70-LS6.5-TL_H1.5',
     'SW-SMD_4P-L5.1-W5.1-P3.70-LS6.5-TL_H1.5', {}, '5.1x5.1 mm SMD tactile switch (LCSC C318884)', True),
    ('SW_DIP_x08_C7529406', 'easyeda3', 'SW-SMD_16P-L20.2-W6.0-P2.54-LS9.8', 'SW-SMD_16P-L20.2-W6.0-H3.8-P2.54-LS9.8',
     {}, '8-way SMD DIP switch, 2.54 mm, switch n = pads n / 17-n (LCSC C7529406)', True),
]


STD = '/usr/share/kicad/footprints/Package_DFN_QFN.pretty'
EP_FPS = [
    # name, KiCad footprint, EP number, via centres, paste windows (x, y, w, h)
    ('WQFN-42-1EP_3.5x9mm_P0.5mm_EP2.05x7.55mm_EPV', 'WQFN-42-1EP_3.5x9mm_P0.5mm_EP2.05x7.55mm', '43',
     [(0, y) for y in (-3.0, -1.0, 1.0, 3.0)], [(0, y, 1.7, 1.2) for y in (-2.0, 0.0, 2.0)]),
    ('Texas_RNQ0040A_WQFN-40-1EP_6x4mm_P0.4mm_EP4.7x2.7mm_EPV', 'Texas_RNQ0040A_WQFN-40-1EP_6x4mm_P0.4mm_EP4.7x2.7mm',
     '41', [(x, y) for x in (-1.6, 0.0, 1.6) for y in (-0.7, 0.7)],
     [(sx * 0.8, 0, 0.9, 2.3) for sx in (-1, 1)] + [(sx * 2.15, 0, 0.4, 2.3) for sx in (-1, 1)]),
]


def ep_vias(name, src, ep, vias, paste):
    """KiCad footprint src with its paste-only pads replaced by paste windows and EP via pads added."""
    from sexp import Sym, dump, find1, parse
    n = parse(open(os.path.join(STD, src + '.kicad_mod')).read())
    n[1] = name
    out = []
    for e in n:
        if isinstance(e, list) and e and e[0] == 'pad':
            lay = find1(e, 'layers')
            if e[1] == '' and lay[1:] == ['F.Paste']:
                continue
            if e[1] == ep and e[2] == 'smd':
                e[e.index(lay)] = [Sym('layers')] + [x for x in lay[1:] if x != 'F.Paste']
        elif isinstance(e, list) and e and e[0] == 'property' and e[1] == 'Value':
            e[2] = name
        elif isinstance(e, list) and e and e[0] == 'descr':
            e[1] += ', exposed-pad vias 0.3/0.5 mm, paste windows clear of the vias'
        out.append(e)
    for x, y in vias:
        out.append([Sym('pad'), ep, Sym('thru_hole'), Sym('circle'), [Sym('at'), x, y], [Sym('size'), 0.5, 0.5],
                    [Sym('drill'), 0.3], [Sym('layers'), '*.Cu'], [Sym('remove_unused_layers'), Sym('no')]])
    for x, y, w, h in paste:
        out.append([Sym('pad'), '', Sym('smd'), Sym('rect'), [Sym('at'), x, y], [Sym('size'), w, h],
                    [Sym('layers'), 'F.Paste']])
    path = os.path.join(OUT, name + '.kicad_mod')
    open(path, 'w').write(dump(out) + '\n')
    print('wrote', path)


def fix_courtyard(path, margin=0.25):
    """grow the F.CrtYd outline of a saved footprint to a rectangle around every pad"""
    from sexp import Sym, dump, find1, parse
    n = parse(open(path).read())
    crt, xs, ys, body = [], [], [], ([], [])

    def pts(e):
        for k in ('start', 'end', 'center', 'mid'):
            if find1(e, k):
                yield float(find1(e, k)[1]), float(find1(e, k)[2])
        if find1(e, 'pts'):
            for q in find1(e, 'pts')[1:]:
                yield float(q[1]), float(q[2])

    for e in n:
        if isinstance(e, list) and e and e[0] in ('fp_line', 'fp_rect', 'fp_poly', 'fp_arc', 'fp_circle'):
            lay = find1(e, 'layer')[1]
            dst = (xs, ys) if lay == 'F.CrtYd' else body if lay in ('F.Fab', 'F.SilkS') else None
            if dst is None:
                continue
            if lay == 'F.CrtYd':
                crt.append(e)
            for x, y in pts(e):
                dst[0].append(x)
                dst[1].append(y)
    old = (min(xs), min(ys), max(xs), max(ys)) if xs else None
    if not xs:
        xs += [min(body[0]) - margin, max(body[0]) + margin]
        ys += [min(body[1]) - margin, max(body[1]) + margin]
    for e in n:
        if isinstance(e, list) and e and e[0] == 'pad':
            at, size = find1(e, 'at'), find1(e, 'size')
            w, h = float(size[1]) / 2 + margin, float(size[2]) / 2 + margin
            if len(at) > 3 and round(float(at[3])) % 180 == 90:
                w, h = h, w
            xs += [float(at[1]) - w, float(at[1]) + w]
            ys += [float(at[2]) - h, float(at[2]) + h]
    new = (min(xs), min(ys), max(xs), max(ys))
    if new == old:
        return
    n = [e for e in n if not any(e is c for c in crt)]
    n.append([Sym('fp_rect'), [Sym('start'), round(new[0], 3), round(new[1], 3)],
              [Sym('end'), round(new[2], 3), round(new[3], 3)],
              [Sym('stroke'), [Sym('width'), 0.05], [Sym('type'), Sym('solid')]], [Sym('fill'), Sym('no')],
              [Sym('layer'), 'F.CrtYd']])
    open(path, 'w').write(dump(n) + '\n')
    print('courtyard', os.path.basename(path), old and [round(v, 2) for v in old], '->', [round(v, 2) for v in new])


def main(only_ep=False):
    os.makedirs(OUT, exist_ok=True)
    os.makedirs(OUT3D, exist_ok=True)
    for name, lib, src, model, renum, descr, smd in ([] if only_ep else FPS):
        fp = pcbnew.FootprintLoad(os.path.join(SRC, lib, 'lib.pretty'), src)
        fp.SetFPID(pcbnew.LIB_ID('hdmi-mux16', name))
        fp.SetLibDescription(descr)
        fp.SetAttributes(pcbnew.FP_SMD if smd else pcbnew.FP_THROUGH_HOLE)
        for p in fp.Pads():
            p.SetNumber(renum.get(p.GetNumber(), p.GetNumber()))
        fp.Models().clear()
        if model:
            shutil.copy(os.path.join(SRC, lib, 'lib.3dshapes', model + '.wrl'), os.path.join(OUT3D, name + '.wrl'))
            m = pcbnew.FP_3DMODEL()
            m.m_Filename = '${KIPRJMOD}/../lib/hdmi-mux16.3dshapes/' + name + '.wrl'
            old = pcbnew.FootprintLoad(os.path.join(SRC, lib, 'lib.pretty'), src).Models()
            if len(old):
                m.m_Offset, m.m_Scale, m.m_Rotation = old[0].m_Offset, old[0].m_Scale, old[0].m_Rotation
            fp.Models().push_back(m)
        fp.Reference().SetText('REF**')
        fp.Value().SetText(name)
        path = os.path.join(OUT, name + '.kicad_mod')
        if os.path.exists(path):
            os.remove(path)
        pcbnew.PCB_IO_MGR.FindPlugin(pcbnew.PCB_IO_MGR.KICAD_SEXP).FootprintSave(OUT, fp)
        print('wrote', path, sorted({p.GetNumber() for p in fp.Pads()}, key=lambda s: (len(s), s)))
        if not name.startswith('HDMI'):
            fix_courtyard(path)
    for args in EP_FPS:
        ep_vias(*args)


if __name__ == '__main__':
    import sys
    main('--ep' in sys.argv)
