# HDMI-MUX16 rev B

[![Component side with HDMI inputs on both edges](assembly.png)](assembly.png)

[![View from the two HDMI outputs](outputs.png)](outputs.png)

[![Power, USB-C and controls](controls.png)](controls.png)

[![Underside showing copper routing and connector pins](underside.png)](underside.png)

These views predate the U16 supply, ground and DDC updates. See the [pilot top view](../../fab/main/render-top.png) for U30 and C200.
Use the [fabrication plots](../../fab/main/gerbers/) to inspect current copper.

These 1904 × 1432 perspective views use the routed rev B PCB. The sixteen
TS3DV642 packages use simplified 3.5 × 9 mm bodies. USB-C uses the C165948
EasyEDA model. Use component drawings for mechanical clearance checks.

Regenerate with KiCad 10, the KiCad 3D libraries and the C165948 VRML model
exported by easyeda2kicad. The script substitutes models on a temporary PCB
copy and writes the four PNGs to this folder.

```sh
python3 gen/render_views.py /path/to/USB-C_SMD-TYPE-C-31-M-12_1.wrl
```
