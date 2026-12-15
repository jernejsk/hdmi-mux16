"""Render rev B on a disposable board copy using KiCad 10 and the C165948 EasyEDA VRML model."""
import argparse
import math
from pathlib import Path
import re
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
VIEWS = {
    'assembly': ('312,0,45', '.95'),
    'outputs': ('305,0,222', '.97'),
    'underside': ('313,180,48', '.93'),
    'controls': ('317,0,20', '2.25'),
}


def switch_model(path):
    """Illustrative 3.5 x 9 mm WQFN with 0.5 mm pitch and a pin-one dot."""
    shapes = ['#VRML V2.0 utf8']

    def mesh(rings, color):
        n = len(rings[0])
        end = n * (len(rings)-1)
        faces = [list(reversed(range(n))), list(range(end, end+n))]
        for k in range(0, end, n):
            for i in range(n):
                a, b = k+i, k+(i+1) % n
                faces.append([a, b, b+n, a+n])
        # KiCad's VRML unit is 0.1 inch.
        points = ', '.join(' '.join(f'{v/2.54:.6f}' for v in p) for ring in rings for p in ring)
        indices = ','.join(' '.join(map(str, face)) + ' -1' for face in faces)
        shapes.append('Shape { appearance Appearance { material Material { diffuseColor ' +
                      color + ' specularColor 0.22 0.22 0.22 shininess 0.35 } } geometry '
                      'IndexedFaceSet { solid FALSE coord Coordinate { point [ ' + points +
                      ' ] } coordIndex [ ' + indices + ' ] } }')

    def rect(x, y, z, w, h):
        return [(x+i*w/2, y+j*h/2, z) for i, j in [(-1, -1), (1, -1), (1, 1), (-1, 1)]]

    mesh([rect(0, 0, z, 3.5-t, 9-t) for z, t in [(.06, .08), (.20, 0), (.71, .03), (.8, .19)]],
         '.105 .112 .12')
    for sign in (-1, 1):
        for j in range(17):
            mesh([rect(sign*1.56, 4-.5*j, z, .4, .24) for z in (0, .18)], '.68 .69 .71')
        for j in range(4):
            mesh([rect(.75-.5*j, sign*4.31, z, .24, .4) for z in (0, .18)], '.68 .69 .71')
    mesh([[(-1.09+.22*math.cos(j*math.pi/12), 3.84+.22*math.sin(j*math.pi/12), z)
           for j in range(24)] for z in (.8, .805)], '.61 .62 .63')
    path.write_text('\n'.join(shapes) + '\n')


def prepare(work, usb):
    model = work / 'switch.wrl'
    switch_model(model)
    text = (ROOT / 'hw/main/hdmi-mux16.kicad_pcb').read_text()
    text = text.replace('${KIPRJMOD}/../lib', (ROOT / 'hw/lib').as_posix())
    text, switches = re.subn(r'\$\{KICAD10_3DMODEL_DIR\}/Package_DFN_QFN.3dshapes/WQFN-42[^"]+',
                             model.as_posix(), text)
    # The C165948 footprint origin is 1.575 mm north of the HRO footprint origin.
    text, count = re.subn(r'\(model "[^"]+HRO_TYPE-C-31-M-12.step".*?\n\t\t\)',
                          f'(model "{usb.as_posix()}" (offset (xyz 0 1.575 0))'
                          '(scale (xyz 1 1 1))(rotate (xyz 0 0 180)))', text, flags=re.S)
    if switches != 16 or count != 1:
        raise ValueError('Check rev B model names and placement offsets')
    board = work / 'pilot.kicad_pcb'
    board.write_text(text)
    return board


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('usb', type=Path, help='USB-C_SMD-TYPE-C-31-M-12_1.wrl')
    args = parser.parse_args()
    if not args.usb.is_file():
        parser.error('Missing C165948 VRML model')
    out = ROOT / 'docs/renders'
    out.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory() as work:
        board = prepare(Path(work), args.usb.resolve())
        for name, (angles, zoom) in VIEWS.items():
            detail = name == 'controls'
            camera = ['--pivot', '0,-7.0,0'] if detail else ['--pan', '0,1.4,0']
            subprocess.run(['kicad-cli', 'pcb', 'render', '--rotate', angles, '--quality', 'high',
                            '--width', '1920', '--height', '1440', *camera, '--floor',
                            '--background', 'opaque', '--perspective', '--zoom', zoom,
                            '--light-top', '0.42' if detail else '0.5', '--light-side', '0.18',
                            '--light-camera', '0.09', '-o', out / (name+'.png'), board], check=True)


if __name__ == '__main__':
    main()
