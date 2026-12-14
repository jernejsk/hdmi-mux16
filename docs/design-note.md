# HDMI-MUX16 design note (rev A)

Companion to [spec.md](spec.md). Firmware view: [pinmap.md](pinmap.md).

Both boards are generated. For the main board, `gen/main_sch.py` writes the schematic, `gen/main_pcb.py` places the
parts and routes TMDS, `gen/main_route.py` routes everything else with a small grid router
(`gen/grouter.py`, search core in `gen/grt.c`) and `gen/main_finish.py` adds silkscreen, pours and stitching. The Phase 0 board has its own `p0_*`
scripts. See the README for the order.

## Board

- 128 × 180.5 mm, 4 layers, 1.6 mm, ENIG, all parts on top. 4 mm wider than the first layout:
  the sideband escapes of the tree muxes, L4 and the demux need 1.0 mm from TMDS tracks outside the
  2 mm pin field, which takes longer straights out of the mux pads (tree S, L3 → L4, L4 → TDP0604,
  TDP0604 → demux).
- 16 inputs on the left/right edges at 21 mm pitch, receptacle mouths flush with the edge.
  OUT-A and OUT-B on the top edge, 26 mm apart.
- Bottom edge, left to right: barrel jack, USB-C, NEXT, OUT, mid hole, 10-pin Cortex debug,
  RESET, JST-SH debug. Status LEDs (PWR, STAT, A, B) sit above the debug header.
- Ten M3 holes (3.2 mm plated), 6 mm keep-out: corners, middle of the top and bottom edges, and
  four bench-rail holes at x = 17.5 / 110.5 near both ends. The rail holes are 93 mm apart across the
  column, the UART hub's hole spacing with the hub turned so its header rows face the SBC rows, so
  both boards mount on the same two rails. The hub's full 139 × 93 pattern does not fit: between the
  board ends the TMDS lanes and tree muxes fill x = 17.5 / 110.5. Three global fiducials, plus two local ones beside the TDP0604.

## Stackup and pair geometry

JLCPCB JLC04161H-3313: L1-L2 prepreg 3313, 0.1 mm, Dk 4.1. Outer copper 1 oz, inner 0.5 oz.

| Layer | Use |
| --- | --- |
| L1 F.Cu | All TMDS, parts, GND pour kept 0.5 mm from TMDS |
| L2 In1 | Solid GND |
| L3 In2 | GND, with a +3V3 island in the control region (x 44-80, y 138-170) |
| L4 B.Cu | Sideband, low speed, supply traces, GND pour |

| Net class | Width / gap | Notes |
| --- | --- | --- |
| TMDS | 0.15 / 0.35 mm | Edge-coupled coated microstrip over L2. JLCPCB calculator: 101.2 Ω differential |
| USB | 0.2 / 0.2 mm | Full speed only, impedance uncritical |
| Default | 0.15 mm, 0.15 mm clearance | Vias 0.5 / 0.3 mm |
| Power (+3V3, GND) | 0.2 mm | 0.15 mm where a 0.2 mm track does not get out of a 0.4 mm pitch pin field |
| Supply (+5 V rails, VBUS) | 0.5 mm | Vias 0.8 / 0.4 mm; 0.3 or 0.2 mm where 0.5 mm does not get out of a pin field |

Pairs in bundles run at a 1.2 mm pitch, which leaves 0.55 mm between pairs (spec: ≥ 0.45 mm).

## TMDS path

Chain per input: connector → M1 → M2 → M3 → L4 → TDP0604 → demux → OUT-A or OUT-B. All 15 tree
devices and the demux are TS3DV642. The right half is the left half rotated by 180° about the
board centre, so every input sees the same path.

Every lane of every input has the same length. Pre-TDP worst case is 131.73 mm, 1.73 mm over the
130 mm target (deviation). The longer straights out of the mux pads that keep sideband escapes 1.0 mm
from TMDS cost about 3 mm (the layout without them was 128.71 mm). At roughly 0.1 dB/cm that is about
0.02 dB at 3 GHz, small against the 12 dB TDP0604 equaliser; Phase 0 carries the same path and
measures it. The longest-lane segment lengths below are from `hw/main/build/tmds_lengths.txt`.

| Segment | Target | Left half | Right half |
| --- | --- | --- | --- |
| Connector → M1 | ≤ 15 | 19.5 | 19.5 |
| M1 → M2 | ≤ 25 | 28.6 | 28.6 |
| M2 → M3 | ≤ 35 | 53.3 | 55.2 |
| M3 → L4 | ≤ 50 | 16.8 | 14.9 |
| L4 → TDP0604 | ≤ 15 | 13.6 | 13.6 |
| **Connector → TDP0604** | **≤ 130** | **131.73** | **131.73** |
| TDP0604 → demux | ≤ 15 | 14.8 | |
| Demux → output connector | ≤ 25 | 34.6 | |
| **TDP0604 → output** | TI ≤ 50.8 | **49.34** | |

Matching results:
- Intra-pair: ≤ 0.001 mm per segment. Bumps sit at the corner that creates the mismatch.
- Inter-pair before the TDP0604: 0.25 mm. Inter-pair end to end: 0.07 mm (OUT-A) and 0.09 mm (OUT-B).

The individual segments miss their targets because of the geometry. With 21 mm connector pitch, an
M1 cannot sit closer to both of its connectors. M3 has to reach the centre column, so the long run
lands in M2 → M3 and the short one in M3 → L4. Only the total limits loss, and the total is met.

Other TMDS details:
- **L4 → TDP0604:** inputs are lane-swapped (TDP0604 LANE_SWAP), so the bundle needs no lane
  crossings. Each lane swaps P/N once with a symmetric two-via crossover on L4. Nets are unchanged.
  GND vias sit next to every signal via.
- **Inter-pair fans:** small lane fans on the M2 → M3 diagonals take up the length difference of
  the L3 → L4 turn.
- **ESD:** flow-through TPD4E05U06 footprints sit inline at every connector. They are fitted on
  OUT-A/OUT-B and DNP on the inputs, because of the loss budget.

## Layout rules and how they are enforced

- **Placement:** an occupancy grid (`gen/place.py`, 0.1 mm) keeps every courtyard ≥ 0.5 mm from
  TMDS copper.
- **Pin escapes:** sideband pins of the TMDS parts are escaped by script — a fan pattern, or a
  grid maze router where the fan does not fit. The escapes route to a via and then continue on L4.
- **Router** (`gen/grouter.py`): a 0.05 mm grid on L1 and L4 with A* search, rip-up and reroute.
  Freerouting did not finish either board: after several passes, about 40 % of the connections were
  still open.
  - TMDS copper is fixed. Nothing comes within 0.5 mm of a TMDS track or via, DDC / HPD / CEC
    not within 1.0 mm, on either layer. Other nets pay a cost for the band up to 1.5 mm.
  - The only exception is pads of TMDS parts that lie inside that zone: the rule is waived inside
    the 2 mm pin field, so their escapes can leave between the pairs.
  - No vias within 1 mm of TMDS copper, so In1 and In2 stay whole under the pairs. No vias in
    pads.
  - Tracks: 0.15 mm for signals, 0.2 mm for +3V3, 0.5 mm for the 5 V nets (0.8 / 0.4 mm vias).
    A connection that does not get out of a pin field at that width is routed narrower: +3V3 at
    0.15 mm, the 5 V nets at 0.3 or 0.2 mm.
  - Vias that end up connected on one layer only, and stubs that lead nowhere, are removed.
- **DRC custom rules** (`hw/main/hdmi-mux16.kicad_dru`): TMDS to other copper ≥ 0.5 mm, TMDS to
  DDC/HPD/CEC ≥ 1.0 mm, on L1. KiCad cannot express the pin-field exemption, so `gen/drcfilter.py`
  hands these hits to `gen/tmdscheck.py`, which measures every TMDS track sample against other L1
  copper and exempts only copper within 2 mm of a TMDS pad of a mux, the redriver, an ESD part or a
  connector (the pin field, where escapes must start between pairs). Both boards: 0 items.
- **GND stitching:**
  - A ring of vias 0.75-1.15 mm outside the TMDS copper, at roughly 4-5 mm spacing, along both
    sides of every bundle.
  - A 5 mm lattice wherever a via fits.
  - The HDMI shell legs are plated through, so they join all four GND layers directly.
- **GND pads:** every GND SMD pad has its own via to the planes, placed before the router runs. The
  router leaves GND alone. GND vias keep 0.6 mm between centres (0.3 mm drill, 0.25 mm hole to
  hole).

## Deviations from the spec

| Item | Spec | Here | Reason |
| --- | --- | --- | --- |
| Port expander | TCA9555 | TCA9535 | Same register map, no internal pull-ups. The 100k/150k sense dividers set the idle level, so pull-ups would only bias them |
| Segment length targets | per segment, total ≤ 130 mm | Segments not met, total 131.73 mm | Geometry and the sideband escape straights, see above |
| Demux → connector | ≤ 25 mm | 34.6 mm | Outputs 26 mm apart on the top edge. The TDP0604 → output total of 49.3 mm stays inside TI's 50.8 mm |
| Supply net class clearance | — | 0.15 mm | Needed to escape 0.5 mm pitch supply pins |
| Exposed-pad vias | tented, out of paste | 0.3/0.5 mm thermal vias in the EP, paste windows ≥ 0.1 mm clear | Project footprints `*_EPV`. Order with tented vias |
| P/N crossover at L4 → TDP0604 | stay on L1 | One L4 excursion per conductor | LANE_SWAP leaves each lane's P/N reversed. One transition per segment with GND vias beside each signal via, as rule 2 allows |
| Inter-pair matching | ≤ 5 mm | 0.09 mm | Better than required |
| Reference designators | — | Hidden on silkscreen | Density. Labels name every connector, button and LED; refs remain on F.Fab |

## Parts

LCSC numbers for every fitted part are in `gen/parts.py` and the generated BOM.

| Function | Part | LCSC | Alternative / note |
| --- | --- | --- | --- |
| Mux, 16x | TS3DV642A0RUAR | C157482 | — (spec alternatives need a re-layout) |
| Redriver | TDP0604RNQR | C3824239 | TDP0604IRNQR C3824268. Low stock: buy ahead and consign |
| MCU | STM32G071CBT6 | C432212 | Spec allows another LQFP-48 STM32G0 from the JLCPCB library |
| USB-UART | FT231XS-R | C132160 | — |
| Expander, 2x | TCA9535PWR | C130204 | TCA9555PWR (fits, adds pull-ups) |
| LED shift register, 4x | 74HC595PW | C5948 | Any TSSOP-16 '595 |
| Sink 5 V switch, 2x | TPS2553DBVR | C55266 | — |
| 3V3 LDO | LDL1117S33R | C435835 | AMS1117-3.3 (higher dropout) |
| Reverse-polarity FET | AO4407A | C2841482 | — |
| TVS 5 V | SMBJ5.0A | C113974 | — |
| Sideband ESD, 18x | SRV05-4 | C85364 | — |
| Output TMDS ESD, 4x | TPD4E05U06DQAR | C2827646 | — |
| HDMI receptacle, 18x | C2858275 | C2858275 | THT shell legs |
| USB-C | TYPE-C-31-M-12 | C165948 | — |

## Phase 0 test board

Generated by `gen/p0_sch.py`, `gen/p0_pcb.py`, `gen/main_route.py --p0` and `gen/p0_finish.py`
into `hw/phase0/`; fab files in `fab/phase0/`.

- Standard PCBA at JLCPCB, as on the main board: the TDP0604 (0.4 mm pitch WQFN) is not offered on
  Economic. It adds a $25 setup fee and 5 mm edge rails (110 × 100 mm fabricated).
- 100 × 100 mm, same stackup, net classes and rules as the main board. Four M3 corner holes,
  93 × 93 mm: the bench-rail spacing, as on the UART hub and the main board.
- **Same copper as the main board.** The TMDS parts sit at their main board coordinates, and the
  main board routing code lays the path: IN2 / IN3 (J102 / J103) → M1L1 → M2L0 → M3L → L4 →
  TDP0604 → demux → OUT-A / OUT-B. Net names match the main board.
- **Lengths:** pre-TDP 128.71 mm, the same as every main board input (19.5 / 27.5 / 52.1 / 15.8 /
  13.8 mm). TDP0604 → output is ≤ 50.09 mm against 49.34 mm on the main board. The TDP0604 → demux
  bundle opens two more gaps, for the vias of the EQ0 (pin 35) and TXSWG (pin 38) strap pins, and
  closes them again before the demux. TI's limit is 50.8 mm.
- **Unselected ports:**

  | Port | Phase 0 |
  | --- | --- |
  | M1L1 | Its other input is real (IN2 / IN3 are neighbours) |
  | M2L0 port B | Real bundle (27.5 mm) from a fitted dummy M1L0 with open ports |
  | M3L port A | Open: that branch lies outside the cut-out |
  | L4 port A | Real bundle (17.7 mm) from a fitted dummy M3R with open ports |

  Decided with the owner: keep both dummies (spec asks for real unselected branches; two parts
  already on the BOM). No M3L port A branch: the 52.1 mm M2L1 leg would need a bigger board or
  copper off the main board coordinates, and its effect sits behind the off-port isolation. The
  open port makes Phase 0 slightly optimistic, so pick the EQ from the middle of the passing range
  and trim it over I2C on the main board.

- **Sideband, power, outputs:** the main board's input sense dividers, HPD pull-downs, sideband
  ESD, core sheet (HPD kill, DDC snoop FETs), output sheet (TPS2553, ESD fitted) and power entry.
  The input +5 V sense goes to the CTRL header.
- **Control:** no MCU. Every switch of SW1 OFF gives the main board's no-firmware state: tree off,
  redriver off, HPD killed, IN2, OUT-A, demux on, sink +5 V on.

  | SW1 | Line | ON |
  | --- | --- | --- |
  | 1 | MUX_EN | tree enabled |
  | 2 | TDP_EN | redriver enabled |
  | 3 | HPD_KILL | HPD released |
  | 4 | SEL_L0 | IN3 instead of IN2 |
  | 5 | SEL_OUT | OUT-B instead of OUT-A |
  | 6 | DMX_EN | demux off |
  | 7, 8 | OUT5V_EN_A / B | sink +5 V off |

  SEL_L1 (low), SEL_L2 (high) and SEL_F (high) are fixed by 10k straps. The DNP footprint beside
  each one is the other level.
- **CTRL header** J2 (2.54 mm 2 × 12, DNP): all control lines, OUT5V_FLT_A/B, OUT_HPD_A/B, IN2/IN3
  +5 V sense, I2C, +3V3 and GND. The pinout is printed on the silkscreen. An external controller
  needs every SW1 switch OFF.
- **I2C:** J3 is a JST-SH 4-pin with the Qwiic / STEMMA QT pinout (GND, 3V3, SDA, SCL). It is wired
  to the TDP0604 (0x5C in I2C mode, MODE floating). 4k7 pull-ups are on the board.
- **TDP0604 straps:** MODE, EQ0, EQ1, TXSWG and TXPRE each have DNP 0402 footprints to +3V3 and to
  GND. Fit 1k or 20k per the datasheet's level table to run the redriver in pin-strap mode. The
  other strap pins (CTLEMAP_SEL, LINEAR_EN, HPDOUT_SEL, AC_EN) float as on the main board: their
  footprints did not leave room for the pin escapes, and I2C sets the same functions.
- **Probe points:** SCL, SDA and HPD at IN2, IN3, OUT-A and OUT-B, plus the redriver's HPD_IN and
  HPD_OUT. GND probe points sit next to each group for scope ground springs.

## Open items before ordering

- Re-check stock and price of every BOM line in the JLCPCB library.
- Verify CPL rotations in the JLCPCB placement preview, especially the WQFN, the connectors and
  the LEDs.
- Run the JLCPCB impedance calculator once more on the ordered stackup.
- Phase 0 board: build and measure before ordering the full board (spec, Phase 0).

## Isolation and HPD

The resistor changes use the existing copper and footprints on both boards.

- Main R32 and Phase 0 R36 pull MUX_EN down with 1 kΩ. Budgeting 10 µA per
  [TS3DV642](https://www.ti.com/lit/ds/symlink/ts3dv642.pdf) EN input gives
  0.15 V across 1 kΩ for 15 devices versus 1.5 V across 10 kΩ. Check below
  0.5 V during reset and rail ramps. The driver supplies about 3.3 mA when on.
- Main R82 and Phase 0 R9 limit kill current to about 0.5 mA at 5 V.
  With the [TDP0604](https://www.ti.com/lit/ds/symlink/tdp0604.pdf) minimum
  110 kΩ HPD_IN pull-down, 10 kΩ series gives 2.2 V from a stiff 2.4 V source.
  Verify at least 2.0 V at the IC when released. Keep LV snoop pull-ups DNP
  because the device includes pull-ups to VIO.
- Main R88/R89 and R94/R95, Phase 0 R25/R26 and R31/R32 use 5.1 kΩ over
  15 kΩ. A loaded 3.3 V HPD gives 2.46 V nominal. At 5.3 V the upper
  1% tolerance corner gives 3.98 V. Use [STM32G071](https://www.st.com/resource/en/datasheet/stm32g071cb.pdf)
  PF0/PF1 as FT digital inputs without internal pulls or HSE. Check HPD with
  the board off as well, since the absolute limit at VDD = 0 is 4 V.
  A 2.4 V high gives only 1.79 V. Sinks with weak or low HPD require a
  buffered receiver if they fail the GPIO threshold. Do not qualify those
  sinks on the divider alone.

The tree has no independent source-power interlock. Reset isolates it, but a
running or stuck controller can hold it on after a DUT loses power. R7 remains
open until power-loss testing. A strict guarantee independent of firmware
requires hardware gating from the selected source's power-good signal.
