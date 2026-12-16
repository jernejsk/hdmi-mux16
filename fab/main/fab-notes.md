# HDMI-MUX16 main board rev B: fabrication notes

## PCB

- 4 layers, 1.6 mm, FR-4 TG155, 128.0 x 180.5 mm, single board (no panel unless JLCPCB requires one).
- Stackup **JLC04161H-3313** (L1-L2 and L3-L4 prepreg 3313, 0.1 mm), outer copper 1 oz, inner 0.5 oz.
- **Impedance control: yes.** 100 ohm differential, coated microstrip on L1 over L2 and L4 over L3:
  nominal 0.15 mm trace, 0.35 mm gap (TMDS). Preserve the designed launch and crossover geometry.
- Surface finish ENIG, green solder mask, white silkscreen.
- Vias: 0.3 mm drill / 0.5 mm pad (signal), 0.4 / 0.8 mm (supply). **Vias tented** (silkscreen crosses
  some via pads). The exposed pads of the TS3DV642 and TDP0604 carry plain 0.3 mm thermal vias:
  tented, no via-in-pad filling (the paste windows are kept clear of them).
- Minimum routed trace width / clearance 0.15 / 0.15 mm, minimum drill 0.3 mm, copper to edge >= 0.3 mm except the
  connector shells and mouths, which reach the edge.
- Mounting holes: 10 x 3.2 mm plated.

## Assembly (PCBA)

- **Standard PCBA** (not Economic): the TDP0604 (WQFN-40, 0.4 mm pitch) is Standard-only. JLCPCB adds
  5 mm edge rails on the short sides for it.
- Top side only. BOM: `bom_jlc.csv`, placement: `cpl_jlc.csv` (rotations matched to JLCPCB's footprints).
- Hand-soldered THT: 18 HDMI receptacle shell legs (4 each), barrel jack, USB-C shell pegs.
- DNP (footprints only, not in the BOM): input TMDS ESD, debug/expansion headers J5-J9, EQ straps, DDC/CEC pull-ups.
- Check U30 pin 1 in the preview (C50714, 180° library correction). Fit C200, R85/R86 and 4.7 kΩ R82.
- Confirm U16 availability before ordering. Check R88, R89, R94 and R95 are all 82 kΩ (C4142).
  Verify the symmetric 0402 placement in the assembler preview.
- Keep the 0.125 mm inner GND webs and 0.155 mm plane clearances. Review antipads before CAM edits.
- Fit R139–R141. Follow [the pilot procedure](../../docs/main-bringup.md) before connecting multiple DUTs.

## Files

- `hdmi-mux16-gerbers.zip`: gerbers (F.Cu, In1.Cu, In2.Cu, B.Cu, masks, paste, silkscreen, Edge.Cuts) + Excellon drill.
- `bom_jlc.csv`, `cpl_jlc.csv`, `hdmi-mux16-schematic.pdf`, `render-top.png`, `render-bottom.png`.
