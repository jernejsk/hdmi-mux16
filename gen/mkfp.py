#!/usr/bin/env python3
"""Project footprints (hw/lib/hdmi-mux16.pretty) from easyeda2kicad exports of the LCSC parts.

HDMI_A_C2858275  shell legs renumbered 20 -> SH (Connector:HDMI_A). Signal pads at local
                 y=-3.36 (pin 1 at x=+4.5), mouth at y=+7.9.
DC-005_C16214    pads renumbered to Connector:Barrel_Jack_Switch: rear contact = 1 (centre pin,
                 +5 V), middle contact = 2 (sleeve), side contact = 3 (switch). Mouth at x=-10.65.
BH127VS-10P      1.27 mm 2x5 SMD box header (Cortex debug, Connector:Conn_ARM_JTAG_SWD_10).
TS-1187A         5.1 mm tactile switch; pads 1-2 and 3-4 are joined inside (Switch:SW_MEC_5G).
Sources: ~/research/hdmi-mux16/easyeda{,2}/lib.pretty (run easyeda2kicad to recreate).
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
]


def main():
    os.makedirs(OUT, exist_ok=True)
    os.makedirs(OUT3D, exist_ok=True)
    for name, lib, src, model, renum, descr, smd in FPS:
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


if __name__ == '__main__':
    main()
