# HDMI-MUX16 main board rev A: fabrication notes

## PCB

- 4 layers, 1.6 mm, FR-4 TG155, 128.0 x 180.5 mm, single board (no panel unless JLCPCB requires one).
- Stackup **JLC04161H-3313** (L1-L2 and L3-L4 prepreg 3313, 0.1 mm), outer copper 1 oz, inner 0.5 oz.
- **Impedance control: yes.** 100 ohm differential, edge-coupled coated microstrip on L1 over L2:
  trace 0.15 mm, gap 0.35 mm (all nets of class TMDS, layer F.Cu). JLCPCB calculator: 101.2 ohm.
- Surface finish ENIG, green solder mask, white silkscreen.
- Vias: 0.3 mm drill / 0.5 mm pad (signal), 0.4 / 0.8 mm (supply). **Vias tented** (silkscreen crosses
  some via pads). The exposed pads of the TS3DV642 and TDP0604 carry plain 0.3 mm thermal vias:
  tented, no via-in-pad filling (the paste windows are kept clear of them).
- Minimum trace/space 0.15 / 0.15 mm, minimum drill 0.3 mm, copper to edge >= 0.3 mm except the
  connector shells and mouths, which reach the edge.
- Mounting holes: 10 x 3.2 mm plated.

## Assembly (PCBA)

- **Standard PCBA** (not Economic): the TDP0604 (WQFN-40, 0.4 mm pitch) is Standard-only. JLCPCB adds
  5 mm edge rails on the short sides for it.
- Top side only. BOM: `bom_jlc.csv`, placement: `cpl_jlc.csv` (rotations matched to JLCPCB's footprints).
- Hand-soldered THT: 18 HDMI receptacle shell legs (4 each), barrel jack, USB-C shell pegs.
- DNP (footprints only, not in the BOM): input TMDS ESD, debug/expansion headers J5-J8, DDC/CEC pull-ups.
- TDP0604 (U16) stock at LCSC is low: buy ahead and consign if JLCPCB has none.

## Files

- `hdmi-mux16-gerbers.zip`: gerbers (F.Cu, In1.Cu, In2.Cu, B.Cu, masks, paste, silkscreen, Edge.Cuts) + Excellon drill.
- `bom_jlc.csv`, `cpl_jlc.csv`, `hdmi-mux16-schematic.pdf`, `render-top.png`, `render-bottom.png`.
