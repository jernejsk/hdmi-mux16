"""KiCad project files (.kicad_pro, sym-lib-table, fp-lib-table) for hw/<board>/.

Stackup JLC04161H-3313: L1-L2 prepreg 3313 (0.1 mm, Dk 4.1). TMDS 100 ohm edge-coupled
coated microstrip: W 0.15 mm, S 0.35 mm (JLC calculator: 101.2 ohm).
"""
import json
import os

TMDS_W, TMDS_S = 0.15, 0.35
USB_W, USB_S = 0.2, 0.2
TMDS_PATTERNS = ['*_%s%s' % (l, p) for l in ('D2', 'D1', 'D0', 'CK') for p in 'PN']


def _cls(name, clearance, track, prio, via=(0.5, 0.3), dp=(TMDS_W, TMDS_S)):
    return dict(name=name, clearance=clearance, track_width=track, via_diameter=via[0], via_drill=via[1],
                diff_pair_width=dp[0], diff_pair_gap=dp[1], diff_pair_via_gap=0.25, microvia_diameter=0.3,
                microvia_drill=0.1, bus_width=12, line_style=0, wire_width=6,
                pcb_color='rgba(0, 0, 0, 0.000)', schematic_color='rgba(0, 0, 0, 0.000)', priority=prio)


# Spec: other copper >= 0.5 mm from a TMDS pair, sideband >= 1 mm (on the TMDS layer). Tracks and vias are
# checked: pads keep their distance through placement, and escapes inside the pin field of the TMDS parts
# are listed as exceptions by gen/drcfilter.py.
DRU = """(version 1)
(rule "TMDS to other copper"
  (condition "A.NetClass == 'TMDS' && (A.Type == 'Track' || A.Type == 'Via') && B.NetClass != 'TMDS' && B.Type != 'Pad'")
  (constraint clearance (min 0.5mm)))
(rule "TMDS to sideband"
  (condition "A.NetClass == 'TMDS' && (A.Type == 'Track' || A.Type == 'Via') && B.Type != 'Pad' && (B.NetName == '*_SCL' || B.NetName == '*_SDA' || B.NetName == '*HPD*' || B.NetName == '*_CEC' || B.NetName == '*SCL' || B.NetName == '*SDA')")
  (constraint clearance (min 1.0mm)))
"""


# Apply these only on the two outer layers. Ground planes are the references.
rules = DRU.split('\n', 1)[1]
DRU = '(version 1)\n' + ''.join(
    rules.replace('  (condition', f'  (layer {layer})\n  (condition').replace(
        'copper"', f'copper {layer}"').replace('sideband"', f'sideband {layer}"')
    for layer in ('F.Cu', 'B.Cu'))


def write_project(hwdir, name):
    pro = {
        'board': {
            'design_settings': {
                'defaults': {'board_outline_line_width': 0.1, 'copper_line_width': 0.2,
                             'silk_line_width': 0.15, 'silk_text_size_h': 1.0, 'silk_text_size_v': 1.0,
                             'silk_text_thickness': 0.15},
                'rules': {'min_clearance': 0.1, 'min_track_width': 0.1, 'min_via_diameter': 0.5,
                          'min_via_annular_width': 0.1, 'min_through_hole_diameter': 0.3,
                          'min_hole_to_hole': 0.25, 'min_hole_clearance': 0.25,
                          'min_copper_edge_clearance': 0.3, 'min_silk_clearance': 0.0,
                          'min_text_height': 0.6, 'min_text_thickness': 0.1,
                          'solder_mask_to_copper_clearance': 0.0, 'max_error': 0.005},
                # every GND SMD pad has its own via, a single thermal spoke to the outer pour is enough
                'rule_severities': {'starved_thermal': 'warning'},
                'track_widths': [0.0, 0.15, 0.2, 0.3, 0.5, 0.8],
                'via_dimensions': [{'diameter': 0.0, 'drill': 0.0}, {'diameter': 0.5, 'drill': 0.3},
                                   {'diameter': 0.8, 'drill': 0.4}],
                'diff_pair_dimensions': [{'gap': 0.0, 'via_gap': 0.0, 'width': 0.0},
                                         {'gap': TMDS_S, 'via_gap': 0.25, 'width': TMDS_W},
                                         {'gap': USB_S, 'via_gap': 0.25, 'width': USB_W}],
            },
        },
        'meta': {'filename': name + '.kicad_pro', 'version': 3},
        'net_settings': {
            'classes': [
                _cls('Default', 0.15, 0.15, 2147483647),
                _cls('TMDS', 0.15, TMDS_W, 0),
                _cls('USB', 0.15, USB_W, 1, dp=(USB_W, USB_S)),
                _cls('Power', 0.15, 0.15, 2),
                _cls('Supply', 0.15, 0.2, 3, via=(0.8, 0.4)),
            ],
            'meta': {'version': 4},
            'net_colors': None,
            'netclass_assignments': None,
            'netclass_patterns': [{'netclass': 'TMDS', 'pattern': p} for p in TMDS_PATTERNS] +
                                 [{'netclass': 'USB', 'pattern': p} for p in ('USB_DP', 'USB_DM', 'FT_DP', 'FT_DM')] +
                                 [{'netclass': 'Power', 'pattern': p} for p in ('GND', '+3V3', 'RD_VCC')] +
                                 [{'netclass': 'Supply', 'pattern': p}
                                  for p in ('+5V', '5V_IN', '5V_OUT*', 'VBUS', 'PFET_G')],
        },
        'schematic': {'legacy_lib_dir': '', 'legacy_lib_list': []},
        'sheets': [],
        'text_variables': {},
    }
    with open(os.path.join(hwdir, name + '.kicad_pro'), 'w') as f:
        json.dump(pro, f, indent=2)
    with open(os.path.join(hwdir, name + '.kicad_dru'), 'w') as f:
        f.write(DRU)
    with open(os.path.join(hwdir, 'sym-lib-table'), 'w') as f:
        f.write('(sym_lib_table\n\t(version 7)\n\t(lib (name "hdmi-mux16")(type "KiCad")'
                '(uri "${KIPRJMOD}/../lib/hdmi-mux16.kicad_sym")(options "")(descr "HDMI-MUX16 symbols (gen/symlib.py)"))\n)\n')
    with open(os.path.join(hwdir, 'fp-lib-table'), 'w') as f:
        f.write('(fp_lib_table\n\t(version 7)\n\t(lib (name "hdmi-mux16")(type "KiCad")'
                '(uri "${KIPRJMOD}/../lib/hdmi-mux16.pretty")(options "")(descr "HDMI-MUX16 footprints (gen/mkfp.py)"))\n)\n')
