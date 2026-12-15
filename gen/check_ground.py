"""Verify ground continuity with both outer pours absent on a temporary PCB."""
from pathlib import Path
import json
import shutil
import subprocess
import tempfile

import pcbnew


def main():
    source = Path(__file__).resolve().parents[1] / 'hw/main/hdmi-mux16.kicad_pcb'
    board = pcbnew.LoadBoard(str(source))
    pours = [z for z in board.Zones() if z.GetZoneName() == 'GND pour' and z.GetNetname() == 'GND']
    if len(pours) != 2 or {z.GetLayer() for z in pours} != {pcbnew.F_Cu, pcbnew.B_Cu}:
        raise SystemExit('Expected both outer ground pours')
    for zone in pours:
        board.Delete(zone)
    with tempfile.TemporaryDirectory() as work:
        path = Path(work) / source.name
        board.Save(str(path))
        shutil.copyfile(source.with_suffix('.kicad_pro'), path.with_suffix('.kicad_pro'))
        report = path.with_suffix('.json')
        subprocess.run(['kicad-cli', 'pcb', 'drc', '--severity-error', '--format', 'json',
                        '-o', str(report), str(path)], check=True)
        data = json.loads(report.read_text())
        for issue in data['unconnected_items'] + data['violations']:
            print(issue['description'], [i['description'] for i in issue['items']])
        if data['unconnected_items'] or data['violations']:
            raise SystemExit('Check connectivity without outer ground pours')
    print('All connections retained with both outer ground pours removed.')


if __name__ == '__main__':
    main()
