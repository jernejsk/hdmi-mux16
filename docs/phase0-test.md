> **Archived rev A. Do not order.** The lane assignment is incorrect. Use main rev B and docs/main-bringup.md.

# Phase 0 bring-up and exit tests

Board: `hw/phase0/` (see the design note, "Phase 0 test board"). Exit criteria: spec, "Phase 0 test
board". SW1 positions are numbered as on the silkscreen legend; "safe" = every switch OFF.

## Bring-up

1. Fit nothing extra. All SW1 switches OFF. Apply 5 V at the barrel jack.
   - PWR LED on.
   - +5V and 3V3 probe points read 5 V and 3.3 V.
   - Supply current is a few mA: the PWR LED plus quiescent current, with the redriver in reset and
     the tree disabled.
2. Plug a monitor into OUT-A. Measure at OUT-A pin 18: 5 V. Turn SW1-7 ON and the 5 V goes away.
   Turn it back OFF.
3. Turn SW1-6 ON to isolate the demux. Turn SW1-2 ON, then access the
   redriver at 7-bit address 0x5C via J3. Follow the [initialization sequence](pinmap.md#start-up-switching-and-loss-of-source-power).
4. With SW1-1 OFF, set SW1-4 OFF for IN2 or ON for IN3. Verify source +5 V and
   sink HPD before connecting. Turn SW1-3 ON, SW1-6 OFF and finally SW1-1 ON.
   Check source HPD and read EDID. Disconnect the tree before removing DUT power.
5. For a sink change, turn SW1-1 OFF, SW1-6 ON and SW1-3 OFF. Wait at least
   100 ms, change SW1-5, update EQ and repeat step 4.

## Exit tests

| Test (spec) | Setup | Record |
| --- | --- | --- |
| 4K60 RGB 8-bit, 10 min | DUT on IN3 (SW1-4 ON), monitor on OUT-A | SCDC character error counters, read by the source |
| EQ either side | Same, step the EQ register down and up until errors appear | Passing EQ range; choose the middle |
| 4K60 into ROCK 5B+ via OUT-B | SW1-5 ON | Capture stable, SCDC errors at the source |
| 1080p60, 4K30 | Same path | Errors |
| Sink switch at 4K60 | Use step 5 starting from a streaming link | DUT re-reads EDID, scrambling resumes, recovery < 3 s |
| Isolation | DUT off, SW1-1 OFF, SW1-6 ON, SW1-3 OFF, both sinks powered | DUT pins: TMDS, DDC, HPD, +5 V < 0.3 V. Repeat with SW1-6 OFF to test reset defaults |
| DDC rise time | Scope on the SCL / SDA probes at IN3 and OUT-A / OUT-B, EDID read at 100 kHz | Rise time ≤ 1 µs. If not, fit the 10 kΩ DNP pull-ups on the output |

## Additional checks

- With no DUT attached, select IN3 and enable the tree with HPD killed.
  Check for termination at J103 with the redriver enabled and again in reset.
  A disconnected tree would mask the redriver impedance. Record open-circuit
  DDC voltages with both sinks powered. Do not connect a powered-off DUT here.
- Use a dummy load to test loss of source +5 V while routed. Record peak and
  duration of reverse current until isolation. Repeat on the main board with
  firmware running and stalled. Treat any back-powering as an R7 failure.
- Measure HPD at the connector, CTRL and RD_HPDIN with each sink, demux on/off
  and kill asserted/released. Check both LV snoop lines during SCDC traffic.

- **Neighbour leakage:** a second DUT on IN2 driving TMDS with HPD low (forced output) while IN3
  runs 4K60. The SCDC counters must not move.
- **Pin-strap mode:** fit the MODE / EQ strap footprints to compare the strapped EQ levels with
  I2C control.

## Using an external controller

Turn every SW1 switch OFF and drive the lines through J2 (CTRL). The pinout is printed on the
silkscreen. Use 5 V tolerant HPD inputs and a MUX_EN driver capable of sourcing 3.3 mA. Every line keeps its pull resistor, so an undriven line falls back to the safe state.
