# HDMI-MUX16 rev B pilot

Build the main board directly. Use only a **matched rev B** BOM, CPL and Gerber zip.
The old channel reversal in rev A prevents correct operation. Start with one assembled
unit on the bench and leave the other DUTs unplugged until isolation is established.

## Release checks

The 2026-12-17 checks used the routed KiCad 10 board. Run the validation commands
in the [README](../README.md) again after any changes.

- ERC, schematic parity and manufacturing DRC passed at error severity.
  There are zero open connections. The 59 warnings cover 41 connector silk
  edge clips and 18 silk overlaps with exposed copper. No thermal-relief
  warnings remain. A raw KiCad check also reports 499 custom
  TMDS spacing hits. KiCad cannot express the 2 mm launch exception in these
  rules or the three close GND stitches. The separate spacing test found zero remaining violations.
  A second DRC with only the base manufacturing rules checks the launches too.
- Outer GND fills clear pads and connect through stitches. Check ground
  connectivity again with both outer pours removed. Inspect shell solder
  joints and connector orientation at assembly.
- L2 references top-layer TMDS. Nineteen nets use parts of L3 for routing.
  L3 under the bottom crossover is reserved for GND. All 16 signal vias
  have a return within 1.08 mm. Six are within 0.71 mm. Confirm the
  [transition](crossover.md) on hardware.
- JLCPCB reported sufficient inventory for two units across 44 BOM lines
  on 2026-12-17. C3824239 was the only low-stock line at 15 pieces.
  Inventory is unreserved. Recheck before ordering.

## Assembly

Use the stackup and impedance order in [fab notes](../fab/main/fab-notes.md).
The TMDS crossover uses both outer layers. Inspect U15, U16 and U17 orientation and
all exposed pads in the assembler preview. Verify HDMI shell soldering, the connector
mouths at the edges and cable fit at 21 mm pitch. Recheck parts availability before order.

- Fit R139, R140 and R141 (0 Ω). R139 supplies U16 including VIO. With power removed,
  lift R139 and insert a low-burden ammeter between J9 pins 12 and 11 if measuring current.
  Restore the link after the test. Never feed an external rail while the link is fitted.
- Lift R140 and R141 together to isolate the SCL and SDA snoop branches for fault
  localization. The DUT-to-sink bus remains intact. Use a forced clock ratio for this test.
- Leave R142/R143 (EQ0 high/low), R144/R145 (EQ1 high/low) and the MODE footprint
  unpopulated. EQ is programmed by I²C. EQ0 changes the address in I²C mode.
  The straps are rework options. Never fit both resistors of a pair.
- J9 is a hand-fit 2×6, 2.54 mm header. Pin 1 has a square pad. The rear legend
  follows the physical pins. Do not populate the input TMDS ESD or the optional
  DDC pull-ups in the first assembly.

## J9

Viewed from the component side, HDMI outputs at the top.

| Odd pin | Function | Even pin | Function |
| --- | --- | --- | --- |
| 1 | GND | 2 | NRST, short to 1 for bench control |
| 3 | I2C1_SCL | 4 | I2C1_SDA |
| 5 | TDP_EN | 6 | HPD_KILL, high clamps HPD |
| 7 | MUX_EN, 1 kΩ down | 8 | DMX_EN, 10 kΩ up |
| 9 | SEL_OUT, low A, high B | 10 | GND |
| 11 | RD_VCC after R139 | 12 | Board 3V3 |

Use a 3.3 V controller with open-drain I²C at 100 kHz. Share ground, leave its power
pin disconnected and disable extra pull-ups. Hold NRST low before driving any control.
The MUX_EN driver must source at least 3.3 mA plus input leakage. External control with
the MCU held in reset selects IN0 by default. The other input selections require the MCU
or additional wiring. Never leave the tree enabled while removing DUT power.

## Probe map

Coordinates are approximate millimeters from the upper left, viewed from the top.
The small C, D and G legends identify clock, data and ground. Use short ground springs.

| Group | SCL or HPD_IN | SDA or HPD_OUT | GND |
| --- | --- | --- | --- |
| U16 HPD | TP22 HI (74,58) | TP23 HO (74,55) | TP24 |
| DDC between tree and demux | TP25 (74,73) | TP26 (74,76) | TP27 |
| IN3 | TP28 (23,78) | TP29 (23,80) | TP30 |
| OUT-A | TP31 (55,17) | TP32 (63,17) | TP33 |
| OUT-B | TP34 (81,17) | TP35 (80,20) | TP36 |

TP19 is MUX_EN, TP20 selects the half, TP21 is HPD_KILL. TP17/18 are the
management bus. Probe the inputs of U30 at R85/R86 and compare
with its outputs at pins 6 (SCL) and 4 (SDA). Use low-capacitance probes.

## First link without MCU firmware

1. Check for shorts. Power from a current-limited 5 V center-positive supply.
   Confirm +5V, +3V3, RD_VCC and ground. With the MCU held in reset expect MUX_EN
   below 0.5 V, TDP_EN low, HPD_KILL high and no HPD at any DUT. Verify 4.8–5.3 V
   at both outputs under 55 mA load. Measure U16 at its bypass capacitors relative to local
   ground again under active load. Require 3.135–3.465 V throughout the test,
   including ripple. See the [power estimate](#power).
2. Keep J9 pin 7 low, pin 8 low and pin 6 high. Set pin 9 low. Connect a known
   monitor and a powered IN0 source with short cables. Check IN0 pin 18 and OUT-A
   pin 19. Raise J9 pin 5 and wait for U16 to respond at 7-bit address 0x5C.
3. On a Linux controller with i2c-tools, preview the register plan with
   `python3 bench/redriver.py --eq 7`. Apply it with e.g.
   `python3 bench/redriver.py --bus 1 --eq 7` using the actual J9 bus number.
   The utility requires revision ID 0x03. Verify the chip if it differs.
   Keep the tree disconnected on any failure. The starting EQ code is provisional.
4. Release the kill by pulling pin 6 low, raise pin 8, wait 1 ms and check TP22
   above 2 V. Check source power again, then raise pin 7. Confirm HPD, read EDID
   and compare with the direct connection. Start at 1080p60, then 4K30, then
   4K60 RGB 8-bit. Ensure that the source has not fallen back to 4:2:0.
5. For each change, lower pin 7 first, lower pin 8, assert kill and wait at least
   100 ms. Repeat configuration and reconnect. Test B with pin 9 high. Disconnect
   all external drivers before releasing NRST. Use [the pin map](pinmap.md) for
   MCU-controlled operation. The utility cannot sequence these GPIOs by itself.

## Release tests

- Compare EDID and SCDC reads against direct cables. Measure 30–70% rise time
  at both ends, target ≤1 µs. Probe LV SCL/SDA high and low levels during ACKs.
  On the management bus, read U16 register 0x20 bit 1. Expect 1 at 5.94 Gbit/s
  and 0 at 2.97 Gbit/s. If automatic rate selection fails, compare with
  `--ratio 40` and `--ratio 10` respectively after disconnecting. A forced
  setting is a diagnostic only. Check automatic operation again after rework.
- Sweep EQ codes 0–15 on both outputs. Read SCDC counters and valid bits with
  checksum, reject invalid samples. Choose the middle of a contiguous passing
  range. Repeat with all sources operating, including the neighbor of the selected
  input. Verify zero errors for 10 minutes per input/output at 594 MHz, and one
  minute each at 148.5 and 297 MHz. Compare hotplug, audio and sink changes.
- Test power loss first with a dummy load and a breakout. Record reverse current
  and voltages on +5 V, TMDS, DDC, CEC and HPD with both sinks powered. Test
  board unpowered, reset, selected, deselected and stalled MCU. Require <0.3 V
  at the unpowered DUT per spec and isolation within 10 ms after power loss.
  A stalled MCU holding MUX_EN high can defeat isolation. Keep unattended power
  cycling disabled until verified. Verify the IWDG timeout target in [the pin map](pinmap.md). A firmware-independent guarantee requires an
  interlock. HPD kill by itself leaves DDC and CEC connected.
- Confirm reset and ROM flashing, verify temperature after one hour at 4K60,
  then repeat the matrix with production cable lengths. Keep the first build
  at pilot status if any condition fails.

## What the simulations establish

The [rev B data](qualification/) includes the DDC and HPD sweeps, TMDS loss estimates,
via sensitivity, L3 lengths and ground-via distances. These are models and PCB
geometry measurements. No assembled hardware was used.

Reproduce with `python3 gen/qualify.py` from the repository root using KiCad Python,
NumPy and ngspice. CSV sweeps and the individual SPICE decks go into
`hw/main/build/qualification/`. The physical path check traces the selected
mux ports, HDMI polarity, U16 physical pins, link resistors, planar length matching
and crossover via counts across the 32 combinations. It complements KiCad connectivity.

### Power

[Single-route resistance estimates](qualification/power.csv) use the routed
copper, 35 µm outer and 17.5 µm inner thickness, 20 µm via plating and nominal
20 °C copper resistivity. Each traversed segment contributes its full resistance.
The model uses one path per destination, ignores parallel pours and assumes all
of the listed current traverses the path. It excludes device drops, connectors,
the ground return, regulator tolerance and transient response.

- At 210 mA from U1 to R139 and 150 mA from R139 to U16, the copper estimate
  is 28.5 + 16.3 mV. The added L3 feed reduces the U1–R139 single-path
  estimate from 524 to 136 mΩ. A nominal 3.3 V rail gives **3.255 V**,
  120 mV above [TI's DC-coupled minimum](https://www.ti.com/lit/ds/symlink/tdp0604.pdf#page=6).
  With U1 at −1.2%, this gives 3.216 V before ripple and return losses.
  Those are stress loads from the design budget. Actual current divides among
  the loads. Measure U1 and U16 with all LEDs active, both sinks loaded and
  4K60 running, cold and after warm-up. If low, check R139 and the rail drop
  before adjusting EQ. A bench bypass from U1 output to the supply side of
  R139 can distinguish distribution loss from regulator droop.
- The 5 V route to output B gives about 28 mV copper drop at the specified
  loads before Q1, U19 and return losses. Verify the 4.8 V minimum at the jack.

### TMDS

See the [coupled crossover and eye analysis](crossover.md) for the updated
pre-redriver model with TI input termination data.

The [TS3DV642 data sheet](https://www.ti.com/lit/ds/symlink/ts3dv642.pdf#page=9)
provides typical single-switch S21 plots. Each curve is roughly 1.5 dB down near
3 GHz. Four switches plus 133.6 mm at an assumed 0.1 dB/cm give a rough
matched-channel estimate of 7.3 dB before any cable or launch losses.

A separate ABCD model sweeps 10 MHz to 2.97 GHz. It uses 50 Ω odd-mode lines
at 6 ps/mm, attenuation proportional to √frequency, actual routed planar lengths
and each path's A/B selection. Switches use 6.5/8.2 Ω typical or 9.5/10.5 Ω
high resistance, with a lumped shunt capacitance in the middle. These are
sensitivity cases. The 0.5 pF switch figure at 1 GHz does not characterize
a mounted switch including pads, package, off-branch and adjacent geometry.

| Effective capacitance per switch | Pre-redriver loss, typical R | Worst path at high R |
| --- | --- | --- |
| 0.50 pF | 4.44–5.25 dB | 6.05 dB |
| 0.85 pF | 6.81–8.55 dB | 9.20 dB |
| 1.00 pF | 8.07–10.54 dB | 11.14 dB |
| 1.50 pF | 12.82–17.07 dB | 17.70 dB |

At 0.85 pF and high R, adding two illustrative via models per conductor
(0.6 nH/0.25 pF, 1.2 nH/0.5 pF or 1.6 nH/0.8 pF) with actual B.Cu lengths
gives 9.14–9.26 dB maximum loss across the sweep. The output segment alone is
about 2.1 dB at that capacitance and high R before connector, ESD and cable loss.

The [TDP0604](https://www.ti.com/lit/ds/symlink/tdp0604.pdf#page=54) specifies
up to 12 dB at 3 GHz. The 1 pF case approaches this even before the input cable.
Equalization is frequency dependent. Subtracting these numbers from 12 dB
does not establish an eye margin. The model omits multi-conductor coupling,
return-path discontinuities, cable S-parameters, transmitter jitter and the active
response of the redriver. Verify with SCDC on IN0 first, then all paths.

### DDC and HPD

The [120 ngspice cases](qualification/ddc.csv) release a 100 or 150 Ω
ACK through five 6 or 9.5 Ω switches. The distributed 150–900 pF includes
cabling. The 5 V pull-ups are 1.5 or 2 kΩ at the source and 47 kΩ at the
sink. U30 adds an estimated 8 pF and a 220 kΩ bias on each tap. Its simplified
50 Ω output drives 15 pF and a 10 kΩ pull-up to 3.3 V. Check the input low
separately against the [Schmitt threshold](https://www.ti.com/lit/ds/symlink/sn74lvc2g17.pdf#page=5)
and U16 low against [0.1 × VIO](https://www.ti.com/lit/ds/symlink/tdp0604.pdf#page=9).

| Extra output pull-up | Max ACK current | Max U30 input low | Rises over 1 µs |
| --- | --- | --- | --- |
| None (as built) | 3.16 mA | 0.483 V | 12/40 |
| 10 kΩ | 3.59 mA | 0.544 V | 4/40 |
| 4.7 kΩ | 4.08 mA | 0.610 V | 4/40 |

All simulated snoop levels pass. Both bus ends rise from 1.5 to 3.5 V
within 0.841 µs through 500 pF as built. Start there. Leave extra pull-ups
unfitted. Above 500 pF shorten the cables first. Measure actual ACK lows at
both ends and check SCDC writes and clock ratio changes on every route.
The ideal buffer model omits propagation delay, hysteresis and noise.
Keep DDCBUF_EN clear so U16 only listens.

Test both ADC inputs using the [HPD thresholds](design-note.md#low-hpd-voltage).
Apply 0, 0.8, 2.4, 3.3 and 5.3 V through 1 kΩ and 4.7 kΩ. Start with
DMX_EN low. Confirm low and high readings, then select the port and release
HPD_KILL. A 2.4 V source through 4.7 kΩ gives about 1.12 V at the ADC
and 2.15 V at U16 with the nominal model. Probe U16 directly because
its remaining margin is small. Check both channels with the other port
toggling and verify no backfeed with the board unpowered.
