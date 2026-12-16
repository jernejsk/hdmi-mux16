# HDMI-MUX16 design note (main rev B)

Companion to [spec.md](spec.md). Firmware view: [pinmap.md](pinmap.md).

Both boards are generated. For the main board, `gen/main_sch.py` writes the schematic, `gen/main_pcb.py` places the
parts and routes TMDS, `gen/main_route.py` routes everything else with a small grid router
(`gen/grouter.py`, search core in `gen/grt.c`) and `gen/main_finish.py` adds silkscreen, pours and stitching. The Phase 0 board has its own `p0_*`
scripts. See the README for the order.

The released main PCB also incorporates reused low-speed routes, manual cleanup
and rerouting. Start production exports from the committed board. Regenerating
placement and routing creates a new layout that needs to be qualified again.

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
| L1 F.Cu | TMDS except crossover, parts, GND pour kept 0.5 mm from TMDS |
| L2 In1 | Solid GND |
| L3 In2 | GND with low-speed and power traces away from the crossover, plus a +3V3 island in the control region (x 44-80, y 138-170) |
| L4 B.Cu | TMDS crossover, sideband, low speed, supply traces, GND pour |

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

The longest pre-redriver horizontal trace path is **133.63 mm**, exceeding the
130 mm goal by 3.63 mm. Each MUX conductor also traverses the 1.6 mm board twice.
The generator reports planar lengths, excluding via barrels and device packages.
Details are in `hw/main/build/tmds_lengths.txt` after generation.

| Segment | Target | Left half | Right half |
| --- | --- | --- | --- |
| Connector → M1 | ≤ 15 | 19.5 | 19.5 |
| M1 → M2 | ≤ 25 | 28.6 | 28.6 |
| M2 → M3 | ≤ 35 | 52.9 | 54.8 |
| M3 → L4 | ≤ 50 | 16.8 | 14.9 |
| L4 → TDP0604 | ≤ 15 | 15.9 | 15.9 |
| **Connector → TDP0604** | **≤ 130** | **133.63** | **133.63** |
| TDP0604 → demux | ≤ 15 | 15.5 | |
| Demux → output connector | ≤ 25 | 34.6 | |
| **TDP0604 → output** | TI ≤ 50.8 | **50.09** | |

Matching results:
- Intra-pair: ≤ 0.001 mm per segment. Bumps sit at the corner that creates the mismatch.
- Inter-pair before the TDP0604: 0.62 mm. Inter-pair end to end: 0.44 mm (OUT-A) and 0.46 mm (OUT-B).

### Physical lane routing

[TI TDP0604 Figure 8-1](https://www.ti.com/lit/ds/symlink/tdp0604.pdf#page=26)
shows that a physical input drives the corresponding physical output in either mode.
The swap bit changes the channel functions on both sides. Rev A applied the reversal
only to the input. That would deliver the source clock to sink D2. **Do not fabricate
rev A or set LANE_SWAP on rev B.**

- Rev B reverses the order of the eight traces between U15 and U16 with one
  excursion to B.Cu per conductor. At offset x from the center, each trace moves
  diagonally by d−x on F.Cu and d+x on B.Cu, giving equal planar length. Each
  pair terminates with the correct polarity. B.Cu references In2 GND here.
- The nominal bundle spacing does not apply to pad launches or the crossover.
  Return vias flank the crossover. The spec's 0.5 mm center distance is below
  the 0.55 mm drill spacing limit for two 0.3 mm holes. Three added inter-pair
  ground vias reduce the worst center distance from 3.38 to 1.079 mm.
  Verify the transition in the [pilot build](main-bringup.md).
- **Inter-pair fans:** small lane fans on the M2 → M3 diagonals take up the length difference of
  the L3 → L4 turn.
- **ESD:** flow-through TPD4E05U06 footprints sit inline at every connector. They are fitted on
  OUT-A/OUT-B and DNP on the inputs, because of the loss budget.

## Crossover plane check

The original 0.2 mm clearance and 0.2 mm minimum zone width merged antipads
across both via banks. Rev B now uses 0.155 mm clearance and 0.125 mm
minimum zone width on L2 and L3. The final pilot shifts the transition 0.31 mm
toward U15 and adds a locked GND via between each pair of lanes on the
row, 0.5025 mm toward U16. Check the three stitches at 0.18 mm copper
clearance to TMDS. Keep other GND copper at the usual clearance outside
pin fields. The outer pours clear pads to avoid incomplete thermal spokes.
Independent connections to inner ground must pass `gen/check_ground.py`.

[Filled-plane samples](qualification/webs.csv) check a 0.12 mm strip on a
10 µm grid across each inter-pair gap. Both planes have all three column
and all three row bridges. Check CAM artwork, then test on hardware.

## Layout rules and how they are enforced

- **Placement:** an occupancy grid (`gen/place.py`, 0.1 mm) keeps every courtyard ≥ 0.5 mm from
  TMDS copper.
- **Pin escapes:** sideband pins of the TMDS parts are escaped by script — a fan pattern, or a
  grid maze router where the fan does not fit. The escapes route to a via and then continue on L4.
- **Router** (`gen/grouter.py`): a 0.05 mm grid on L1, L4 and selected L3 areas with A* search, rip-up and reroute.
  Freerouting did not finish either board: after several passes, about 40 % of the connections were
  still open.
  - TMDS copper is fixed. Keep routed signals at least 0.5 mm from a TMDS track or via, DDC / HPD / CEC
    at least 1.0 mm away, on either layer. Other nets pay a cost for the band up to 1.5 mm.
  - A separate exception covers pads of TMDS parts that lie inside that zone: the rule is waived inside
    the 2 mm pin field, so their escapes can leave between the pairs.
  - The grid router excludes new vias within 1 mm of TMDS copper. Scripted launches,
    thermal vias and GND stitching are checked separately. L2 stays GND. L3 signal
    routing excludes x 58–70 mm, y 65–77 mm under the B.Cu crossover and the +3V3 island.
    Review the return paths of low-speed signals on B.Cu where they cross L3 tracks.
  - The parallel U1 supply trunk on L3 uses 0.6–1.5 mm widths.
  - Other tracks: 0.15 mm for signals, 0.2 mm for +3V3, 0.5 mm for the 5 V nets (0.8 / 0.4 mm vias).
    A connection that does not get out of a pin field at that width is routed narrower: +3V3 at
    0.15 mm, the 5 V nets at 0.3 or 0.2 mm.
  - Vias that end up connected on one layer only, and stubs that lead nowhere, are removed.
- **DRC custom rules** (`hw/main/hdmi-mux16.kicad_dru`): TMDS to other copper ≥ 0.5 mm, TMDS to
  DDC/HPD/CEC ≥ 1.0 mm, on both outer layers. KiCad cannot express the pin-field exemption, so `gen/drcfilter.py`
  checks track and via hits with `gen/tmdscheck.py` on both layers, keeps zone violations
  and handles the three return stitches above plus copper within 2 mm of a TMDS pad of a mux, the redriver, an ESD part or a
  connector (the pin field, where escapes must start between pairs). Both GND pours use 0.5 mm clearance.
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
| Segment length targets | per segment, total ≤ 130 mm | Segments not met, total 133.63 mm | Geometry and the sideband escape straights, see above |
| Demux → connector | ≤ 25 mm | 34.6 mm | Outputs 26 mm apart on the top edge. The TDP0604 → output total of 50.09 mm stays inside TI's 50.8 mm |
| Supply net class clearance | — | 0.15 mm | Needed to escape 0.5 mm pitch supply pins |
| Exposed-pad vias | tented, out of paste | 0.3/0.5 mm thermal vias in the EP, paste windows ≥ 0.1 mm clear | Project footprints `*_EPV`. Order with tented vias |
| Full bundle crossover | L1, nearby return vias | Two signal vias per conductor | Required to keep CLK and data on their physical channels. See above. |
| Inter-pair matching | ≤ 5 mm | 0.46 mm | Better than required |
| Reference designators | — | Hidden on silkscreen | Density. Labels name every connector, button and LED; refs remain on F.Fab |

## Parts

LCSC numbers for every fitted part are in `gen/parts.py` and the generated BOM.

| Function | Part | LCSC | Alternative / note |
| --- | --- | --- | --- |
| Mux, 16x | TS3DV642A0RUAR | C157482 | — (spec alternatives need a re-layout) |
| Redriver | TDP0604RNQR | C3824239 | TDP0604IRNQR C3824268. Recheck stock before ordering |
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

## Archived Phase 0

The checked-in Phase 0 files are rev A historical material and share the lane
mapping error. The main-board pilot replaces this build. The shared generator
has changed, so rerunning the old recipe does not reproduce those archived files.

## Isolation and HPD

The archived Phase 0 board retains its original resistor values. The following applies to the main board.

- Main R32 pulls MUX_EN down with 1 kΩ. Budgeting 10 µA per
  [TS3DV642](https://www.ti.com/lit/ds/symlink/ts3dv642.pdf) EN input gives
  0.15 V across 1 kΩ for 15 devices versus 1.5 V across 10 kΩ. Check below
  0.5 V during reset and rail ramps. The driver supplies about 3.3 mA when on.
- Main R82 is 4.7 kΩ. With a 110 kΩ HPD_IN pull-down and 2.4 V through
  4.7 kΩ the model gives 2.15 V released. Verify at least 2.0 V at U16.
  A stiff 5.3 V source can deliver up to 1.14 mA through R82 during kill.
  Isolate the demux before asserting kill and verify sink loading.
- U30 translates the parallel DDC taps to 3.3 V. R85/R86 bias its inputs
  low when disconnected. C200 bypasses its supply. See the [DDC limits](main-bringup.md#ddc-and-hpd).
- R88/R89 and R94/R95 each form an 82 kΩ / 82 kΩ divider.
  See the ADC requirements below. J6 pins 1 and 2 now use PF0 and PF1.

The tree has no independent source-power interlock. Reset isolates it, but a
running or stuck controller can hold it on after a DUT loses power. R7 remains
open until power-loss testing. A strict guarantee independent of firmware
requires hardware gating from the selected source's power-good signal.

### Low HPD voltage

[STM32G071 pin definitions](https://www.st.com/resource/en/datasheet/stm32g071cb.pdf#page=45)
confirm PB10 and PB11 support ADC_IN11 and ADC_IN15. Configure both as
analog inputs without pulls. A 5.3 V high produces at most 2.677 V from
divider tolerances alone. The nominal source impedance is 41 kΩ.
Even at +1% with a 4.7 kΩ source, it stays below 43 kΩ,
within [ST table 59](https://www.st.com/resource/en/datasheet/stm32g071cb.pdf#page=89).
Use calibrated 12-bit conversions with VDDA compensation and at least 20 µs
acquisition (160.5 cycles at 8 MHz). Discard the first conversion after
switching channels. Verify settling on the actual board.

Assert above 0.90 V and clear below 0.65 V at the ADC. Require a fresh high
before enabling a route. Treat an invalid or stale reading as disconnected.
The [DC sweep](qualification/hpd.csv) assumes ±1% resistors, ±1 µA input
leakage and ±25 mV measurement error. Verify these budgets on hardware,
including noise on the long sense traces and backfeed with power off.
These thresholds require firmware support. They do not change the
redriver's own HPD threshold.
