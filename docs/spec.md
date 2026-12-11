# HDMI-MUX16 design specification

Dec 11, 2026 · @Jernej

## Purpose and scope

HDMI-MUX16 is a 16-input, 2-output passive HDMI 2.0 switch for an SBC test bench: it routes any one of 16 HDMI sources to either a real monitor or an HDMI capture input, at up to 594 MHz TMDS character rate (5.94 Gbit/s per lane, 4K60 8-bit RGB), with DDC, HPD and CEC passed straight through so the selected source always talks to the real sink.

The board must be manufacturable and assembled by JLCPCB (fabrication + PCBA) using parts from the JLCPCB/LCSC library wherever possible. It is controlled from a Linux host over USB-C (USB-to-UART bridge, ASCII command protocol).

**Context: the bench.** The bench is a flat layout with 8 SBCs on the left and 8 on the right. Every adapter board on the bench (UART hub, power relay board) follows the same left/right 8 + 8 arrangement, so HDMI-MUX16 sits in the central column between the two SBC rows. One slot is used by a main controller board (Radxa ROCK 5B+, RK3588) whose HDMI input captures OUT-B; it also hosts the UART hub and this board over USB. The power relay board is Ethernet controlled and powers the main board first, so the whole bench can be brought up remotely.

**Why passive switching.** Commercial HDMI switches emulate or cache EDID. The bench is used for Linux kernel display-driver development, which needs the real sink's EDID, real hotplug events, and direct DDC access (SCDC, DDC/CI). A passive mux tree followed by a linear redriver gives exactly that: unselected inputs see HPD low, the selected input's DDC, HPD and CEC reach the real sink, and the redriver keeps the sinks' TMDS terminations away from the DUTs.

**Out of scope:** EDID emulation or storage, HDCP handling, scaling, audio extraction, ARC/eARC/HEAC, HDMI 2.1 (FRL), Ethernet control, PoE, multi-output (matrix) routing.

## Requirements

The hard requirements are 16 inputs, 2 outputs, 594 MHz TMDS, sink-provided EDID, no back-powering of DUTs, USB-C UART control, and JLCPCB manufacturability.

| ID | Requirement | Value / acceptance |
| --- | --- | --- |
| R1 | HDMI inputs | 16 × HDMI Type A receptacle, 8 on the left edge, 8 on the right edge |
| R2 | HDMI outputs | 2 × HDMI Type A receptacle on the top edge: OUT-A (monitor, default), OUT-B (capture, ROCK 5B+) |
| R3 | Max TMDS rate | 594 MHz character rate, 5.94 Gbit/s per lane, HDMI 2.0 with scrambling; must also pass HDMI 1.4 rates (25–340 MHz) |
| R4 | EDID | Always provided live by the selected sink. No EDID storage, emulation or caching on the board |
| R5 | Sideband passthrough | DDC (SCL/SDA), HPD, CEC switched together with TMDS to the selected input and selected output |
| R6 | Unselected inputs | HPD held low (DUT sees no sink); TMDS, DDC, CEC isolated |
| R7 | Back-powering | A powered-off DUT must never be powered through its HDMI port, selected or not, via TMDS, DDC, HPD or +5 V, with or without firmware running (see Sideband) |
| R8 | Control interface | USB-C receptacle, USB 2.0 FS, USB-to-UART bridge, ASCII line protocol, unique USB serial number per board |
| R9 | Safe default | With no firmware running (blank MCU, MCU in reset, flashing), the board is safe-off: HPD low on every input, redriver powered down, no DUT terminated or back-powered |
| R10 | Firmware update | (a) SWD on an easy-to-connect debug header; (b) MCU ROM UART bootloader over the same USB-C link, no debugger needed |
| R11 | Power | Bench 5 V through a DC barrel jack 5.5 / 2.1 mm only; USB VBUS is used for sensing, not for power |
| R12 | Status sensing | Per input +5 V present (16), per output HPD present (2), readable by firmware |
| R13 | Manual control | 2 push buttons (next input, toggle output), status LEDs, and per input a green "selected" and a yellow "+5 V present" LED |
| R14 | Manufacturing | JLCPCB 4-layer, controlled impedance, ENIG, JLCPCB PCBA (Economic preferred, Standard allowed), parts from the JLCPCB library |
| R15 | Cost target | ≤ USD 80 per assembled board in a 2-board order, excluding shipping and VAT |
| R16 | Validation | Every input → both outputs at 4K60 with zero SCDC character errors over 10 minutes (see Validation) |

## Architecture

The board is two identical 8:1 passive mux trees joined by a final 2:1 mux, followed by one redriver and a 1:2 demux to the monitor or the capture input, with an MCU behind a USB-C UART bridge driving every select line.

&#91;embedded content: HDMI-MUX16 architecture · 16 inputs, 2 outputs, USB-C UART control\]

Power comes from the bench 5 V barrel jack only. The MCU reads each input's +5 V through two I2C expanders (one per side, next to that side's connectors) and each output's HPD directly. Without firmware the HPD kill line holds the redriver in power-down, so the board is safe-off.

## High-speed TMDS path

Every input passes through exactly four passive 2:1 muxes, one redriver and one 1:2 demux before reaching a sink; this fixed, identical path for all 16 inputs is the core of the design.

### Mux tree

- **Part:** TI TS3DV642A0RUAR, 12-channel 2:1 / 1:2 passive mux for HDMI 2.0, 6 Gbit/s, WQFN-42 3.5 × 9 mm, 0.5 mm pitch, 3.3 V supply. LCSC/JLCPCB part C157482. Each device switches 4 TMDS pairs plus SCL, SDA, HPD and CEC.
- **Count:** 15 in the tree + 1 output demux = 16 devices.
- **Tree structure:** two identical 8:1 halves (left, right), each 4 + 2 + 1 devices (levels L1, L2, L3), then one final 2:1 device (L4) combining the halves.
- **Insertion loss budget:** about 1.6 dB at 3 GHz per device (datasheet, TS3DV642-Q1 figures), so 4 levels ≈ 6.4 dB before PCB traces. This is why the redriver exists and why trace length per level must be minimised.
- **Select lines:** each half gets its own 3 select lines (SEL\_L0..2, SEL\_R0..2): all L1 devices in a half share bit 0, L2 bit 1, L3 bit 2. The final device uses SEL\_F. Separate lines per half let firmware correct for the right half being a 180°-rotated copy (physical position k = logical input 7 − k, which is the bitwise inverse of k for 3 bits).
- **Device select pins:** the TS3DV642 has separate select inputs for the high-speed and sideband channels (see datasheet SEL1/SEL2 truth table). Tie them so TMDS and sideband always switch together. Designer must confirm the truth table and the power-down (enable) pin polarity from the current datasheet.
- **Enable:** route the power-down/enable pins of all 15 tree devices to one net (MUX\_EN) and the demux enable to DMX\_EN, both driven by the MCU with a pull resistor to the enabled state (the safe-off state is produced by HPD\_KILL and the redriver, not by the mux enables).
- **Unused channels:** none expected. If a device has a spare channel, terminate per datasheet.

### Redriver

- **Part:** TI TDP0604, 6 Gbit/s HDMI 2.0 hybrid redriver, WQFN-40 4 × 6 mm, 0.4 mm pitch, single 3.3 V supply. Industrial TDP0604IRNQR (LCSC C3824268) or commercial TDP0604RNQR (C3824239).
- **Mandatory.** It is required for two reasons: it compensates the mux-tree loss, and it isolates the DUTs from the sinks. The sinks always receive +5 V from this board, so they keep their 50 Ω-to-3.3 V TMDS terminations and HPD active; without a redriver those terminations would reach a selected but unpowered DUT and back-power it through its TMDS pins.
- **Mode:** linear redriver (TI's recommendation for HDMI sink applications; strap LINEAR\_EN per datasheet). Linear mode keeps the output a linear function of the DUT's signal, so a marginal DUT transmitter stays visible in the sink's SCDC error counters.
- **Inputs:** DC-coupled, straight from the L4 mux. The TDP0604 inputs are internally biased to 3.3 V through about 50 Ω per line, i.e. it presents a normal HDMI sink termination to the DUT. No AC-coupling capacitors.
- **Equaliser:** programmable up to 12 dB at 3 GHz. Strap a default chosen on the Phase 0 board for the worst-case path, and wire the TDP0604 I2C interface to the MCU bus (MODE pin set for I2C control per datasheet) so firmware can tune it.
- **Power-down = isolation:** the TDP0604 powers down when HPD\_IN is low (0.55 mW). The designer must confirm in the datasheet that its main-link inputs are high-impedance (terminations off) in this state; Phase 0 measures it. If they are not, add the mitigation listed under Risks before layout.
- **HPD path:** sink HPD → output demux → HPD\_KILL FET → TDP0604 HPD\_IN; TDP0604 HPD\_OUT (level shifter set to 3.3 V) → L4 mux HPD channel → tree → selected DUT. HPD\_KILL defaults to killed, so without firmware HPD is low on every input and the redriver is powered down.
- **DDC:** DDC passes straight through from the L4 mux to the output demux. Connect the TDP0604 DDC snoop pins as the datasheet requires for sink-side HDMI 2.0 operation (TMDS bit-clock-ratio detection); do not insert its DDC buffer in the path unless the datasheet requires it. Designer confirms the snoop pins' 5 V tolerance.
- **Stock risk:** LCSC listed only 16 TDP0604IRNQR and no TDP0604RNQR when checked. Buy ahead and consign to JLCPCB.

**No retimer.** Do not substitute a retimer (e.g. SN65DP159) or a limiting redriver. Both regenerate the signal, so they would hide a marginal DUT transmitter, and the sink's SCDC error counters would only describe the hop from the redriver to the sink. The TDP0604 in linear mode is the intended part.

### Output demux

- **Part:** one more TS3DV642 used as 1:2 demux, after the TDP0604 output (TMDS DC-coupled at this point; the passive switch is transparent to it).
- **Port A → OUT-A (monitor), port B → OUT-B (ROCK 5B+ HDMI input).** Select line SEL\_OUT pulled to OUT-A.
- DDC, HPD and CEC are switched with the TMDS lanes, so the DUT always sees the EDID and HPD of the sink actually connected.

### Alternatives (only if TS3DV642 is unavailable)

TI HD3SS215 (6 Gbit/s, DDC/HPD switching, 8 × 8 mm VQFN-56, roughly 2–3× the price) or Diodes PI3WVR13412 (6 Gbit/s, DDC/HPD mux, 9 × 3.5 mm). Any substitute must switch DDC, HPD and handle 5 V on DDC/HPD.

## Sideband: DDC, HPD, CEC, +5 V

The sideband rules exist to keep EDID live from the real sink and to make sure a powered-off DUT is never back-powered through HDMI; follow them exactly.

### Input side (16 ports, HDMI source = DUT)

| HDMI pin | Signal | Connection on each input |
| --- | --- | --- |
| 1–12 | TMDS D2, D1, D0, CLK + shields | Pairs to L1 mux; shields to GND |
| 13 | CEC | To L1 mux CEC channel |
| 14 | Utility / HEAC+ | No connect |
| 15, 16 | SCL, SDA | To L1 mux DDC channels. **No pull-ups on the input side** (the DUT provides its own source-side pull-ups) |
| 17 | DDC/CEC GND | GND |
| 18 | +5 V from DUT | **Sense only:** divider 100 kΩ / 150 kΩ (or similar, ≥ 100 kΩ total) to a GPIO expander input. Never connected to any board rail, never to another input |
| 19 | HPD | To L1 mux HPD channel + 100 kΩ pull-down to GND at the connector (keeps HPD low when not selected) |

### Output side (OUT-A, OUT-B, HDMI sink = monitor / ROCK 5B+)

| HDMI pin | Signal | Connection on each output |
| --- | --- | --- |
| 1–12 | TMDS | From demux port A / B, through flow-through ESD (see ESD) |
| 13 | CEC | From demux CEC; optional 27 kΩ pull-up to 3.3 V DNP footprint |
| 15, 16 | SCL, SDA | From demux DDC. **No board pull-ups by default:** the DUT's own 1.5–2 kΩ source pull-ups pass through the mux and the sink has its own 47 kΩ. DNP 10 kΩ footprints to 5V\_OUTx, only if Phase 0 shows slow rise times |
| 18 | +5 V to sink | From 5V\_SYS through a per-output current-limited load switch with reverse-current blocking and an enable pin driven by the MCU (OUT5V\_EN\_x, pulled on). Must supply ≥ 55 mA at 4.8–5.3 V |
| 19 | HPD | From demux HPD; also to an MCU input through a divider (100 kΩ / 150 kΩ) for OUT\_HPD\_A / OUT\_HPD\_B sensing |

### Rules

1. Input +5 V pins are never tied together, never tied to a board rail, and only loaded by ≥ 100 kΩ sense dividers.
2. No DDC pull-ups to any board rail on the input side of the mux tree; none on the output side either unless Phase 0 requires the 10 kΩ DNP option (two parallel 2 kΩ pull-ups would exceed the current an EDID EEPROM is specified to sink).
3. TMDS isolation: the TDP0604 sits between every DUT and every sink. A DUT only ever sees the TDP0604 input terminations, which are off whenever HPD\_IN is low.
4. HPD kill: an N-MOSFET (e.g. 2N7002 or a JLCPCB basic small-signal FET) pulls the TDP0604 HPD\_IN low, gated by MCU line HPD\_KILL, **pulled to killed** (gate pulled high). One FET gives three functions: HPD low towards every DUT, redriver power-down (terminations off), and the forced-replug pulse.
5. Firmware releases HPD\_KILL only while the selected input's +5 V sense is present, and kills it again within 10 ms when that +5 V disappears.
6. OUT5V\_EN\_A/B let firmware remove +5 V from a sink (monitor sees no source, may go to standby or reset its HDMI state).
7. DDC level: DDC and HPD on the input side of the redriver are 5 V signals (HPD towards DUTs is 3.3 V from the TDP0604). The TS3DV642 sideband channels must pass 5 V; the designer checks in the datasheet whether they pass 5 V fully or clamp near 3.3 V minus a threshold, and Phase 0 measures DDC rise times with a scope.

### ESD

- Low-capacitance TVS on sideband lines (SCL, SDA, HPD, CEC, +5 V) of all 18 HDMI ports, chosen from the JLCPCB library.
- TMDS on OUT-A and OUT-B: flow-through low-capacitance ESD arrays made for HDMI 2.0, TPD4E05U06 class (e.g. LCSC C2827646), two per output, **populated** (monitor cables are re-plugged most often).
- TMDS on inputs: the same footprints, DNP by default to protect the loss budget.

## Controller

An STM32G0 MCU behind an FTDI USB-to-UART bridge drives all select, enable and HPD-kill lines and reads the 16 + 2 sense inputs; every control line has a pull resistor that puts the board in the safe-off state when no firmware runs.

### Parts

| Function | Part (preferred) | Qty | Notes |
| --- | --- | --- | --- |
| MCU | STM32G071CBT6, LQFP-48, 128 KB flash | 1 | Internal HSI16 oscillator, no crystal. ROM bootloader on USART1. Equivalent STM32G0 in LQFP-48 acceptable if in the JLCPCB library |
| USB-UART | FTDI FT231XS (SSOP-20) | 1 | Stays enumerated when the MCU hangs; CBUS GPIO for MCU reset; unique factory serial number for stable udev names. Alternative: WCH CH343P (then reset must use a dedicated GPIO-capable line, not RTS/DTR) |
| GPIO expander | TI TCA9555PWR (or NXP PCA9555), I2C, 16 I/O | 2 | One per side, placed near that side's connectors: 8 inputs for +5 V sense, 8 spare I/O to a test header |
| LED driver | 74HC595 (TSSOP-16 or SOIC-16) | 4 | Two per side, near that side's connectors, one daisy chain: green "selected" + yellow "+5 V present" per input |
| USB connector | USB-C receptacle, 16-pin USB 2.0, SMD with THT shell pegs | 1 | CC1/CC2 5.1 kΩ to GND (UFP) |
| USB ESD | USBLC6-2SC6 | 1 | On D+/D− and VBUS |

### USB-UART bridge

- FT231XS in **self-powered** configuration per the FTDI datasheet: VCC from the board 3.3 V rail, VCCIO 3.3 V, VBUS sensed through a divider on RESET# (so the bridge resets cleanly when USB is unplugged and the MCU never back-powers it through TXD/RXD). VBUS powers nothing else.
- TXD → MCU USART1 RX (PA10), RXD ← MCU USART1 TX (PA9). 115200 8N1 default.
- **MCU reset from the host:** CBUS0, configured as GPIO in the FTDI EEPROM, drives NRST through an N-FET (open drain). Linux `ftdi_sio` exposes it as a gpiochip, so `gpioset` resets the MCU. Do **not** use RTS# or DTR# for reset: Linux asserts both when the tty is opened, which would reset the MCU (and drop the HDMI path) every time a terminal or the daemon opens the port. RTS#, DTR# go to test pads only.
- Program the FTDI EEPROM product string to `HDMI-MUX16` so `/dev/serial/by-id/usb-FTDI_HDMI-MUX16_<serial>-if00-port0` is stable.
- TX/RX activity LEDs on CBUS2/CBUS3 (optional, DNP-able).

### MCU pin assignment (to be finalised by the designer)

| Net | Dir | Default pull | Function |
| --- | --- | --- | --- |
| USART1\_TX / USART1\_RX (PA9 / PA10) | — | — | To FT231XS; also ROM bootloader port |
| SWDIO (PA13), SWCLK (PA14-BOOT0) | — | — | Debug headers |
| NRST | in | 10 k up + 100 nF | Debug header, FTDI CBUS0 reset FET, reset button |
| SEL\_L0, SEL\_L1, SEL\_L2 | out | down | Left half L1/L2/L3 selects |
| SEL\_R0, SEL\_R1, SEL\_R2 | out | down | Right half L1/L2/L3 selects |
| SEL\_F | out | down | Final L4 mux: left / right half |
| SEL\_OUT | out | to OUT-A | Output demux |
| MUX\_EN | out | to enabled | Enable of all 15 tree muxes |
| DMX\_EN | out | to enabled | Enable of the output demux |
| HPD\_KILL | out | **to killed** | HPD kill FET gate: HPD low to all inputs + TDP0604 power-down |
| OUT5V\_EN\_A, OUT5V\_EN\_B | out | to on | Sink +5 V load switch enables |
| OUT5V\_FLT\_A, OUT5V\_FLT\_B | in | up | Load switch fault flags |
| I2C1\_SCL / I2C1\_SDA | od | 4.7 k up to 3.3 V | 2 × TCA9555, TDP0604 configuration |
| EXP\_INT\_L, EXP\_INT\_R | in | 10 k up | TCA9555 interrupts |
| OUT\_HPD\_A, OUT\_HPD\_B | in | divider | Output HPD sense (5 V → 3.3 V divider) |
| LED\_SCK, LED\_DAT, LED\_LATCH, LED\_OE | out | LED\_OE up (off) | 74HC595 chain (crosses to both sides) |
| LED\_STATUS, LED\_OUTA, LED\_OUTB | out | — | Status LEDs |
| BTN\_NEXT, BTN\_OUT | in | up | Push buttons to GND |
| SPARE0..3 | — | — | To a 2.54 mm test header |

### Safe defaults (R9)

- With no firmware running: HPD\_KILL holds the TDP0604 HPD\_IN low, so every input sees HPD low and the redriver is powered down with its input terminations off. No DUT is terminated or back-powered, and no picture is passed.
- Select lines default to IN 0 (top left) → OUT-A and MUX\_EN/DMX\_EN to enabled, so firmware only has to release HPD\_KILL to show IN 0.
- OUT5V\_EN pulled on, LED\_OE pulled off. Pull resistor values 10 kΩ unless a datasheet requires otherwise (the TI reference design uses 10 kΩ on TS3DV642 SEL pins).

### Sensing and LEDs

- 16 × input +5 V: divider (≥ 100 kΩ total, output ≤ 3.3 V at 5.3 V in) to the TCA9555 on the same side, 100 nF filter cap optional. TCA9555s at 3.3 V, I2C addresses set by A0–A2 straps (two different addresses, both clear of the TDP0604 address).
- Per side, the TCA9555 and the two 74HC595s sit at the outer edge next to the connectors, so the long sense and LED traces stay outside the TMDS areas; only I2C (2 wires + INT) and the shift-register chain (4 wires) cross the board.
- 2 × output HPD: divider to MCU GPIO.
- MCU internal temperature and VREFINT for diagnostics (no extra parts).

## Debug and firmware flashing

Firmware can be flashed three ways: over the USB-C control port with no extra hardware, over SWD with a standard keyed 10-pin header, or over SWD with a 3-pin JST-SH cable from a Raspberry Pi Debug Probe.

### Path 1: ROM UART bootloader over USB-C (no debugger)

- The STM32G0 system bootloader runs on USART1 (PA9/PA10), the same UART that is wired to the FT231XS, so `stm32flash` can program the MCU through the normal control port. Designer must confirm the USART1 pins for STM32G071 in ST AN2606.
- Entry methods, in order of preference:
  1. **Blank flash:** a factory-new STM32G0 boots the system bootloader automatically when main flash is empty, so the very first flash needs no debugger.
  2. **Firmware command:** `boot` sets a RAM flag and resets; startup code jumps to system memory. This is the normal update path.
  3. **Reset line:** FT231XS CBUS0, configured as GPIO in the FTDI EEPROM, drives NRST through an N-FET, so the host resets the MCU with `gpioset` without touching the tty. RTS/DTR are not used, because Linux asserts them on every port open.
- Do **not** wire DTR to the BOOT0 function: on STM32G0 BOOT0 shares pin PA14 with SWCLK, and boot source selection depends on the nBOOT\_SEL / nBOOT0 option bytes. Leave PA14 to SWD. Route DTR# to a test pad only.
- Example: `stm32flash -b 115200 -w hdmi-mux16.bin -v -g 0x08000000 /dev/serial/by-id/usb-FTDI_HDMI-MUX16_<serial>-if00-port0`.

### Path 2: SWD, 10-pin Cortex Debug header (primary debug connector)

- 2 × 5, 1.27 mm pitch, **shrouded and keyed** (Samtec FTSH-105-01-L-DV-K footprint compatible; any shrouded 1.27 mm 2 × 5 box header from the JLCPCB library).
- Standard ARM Cortex Debug pinout: 1 VTref (3.3 V), 2 SWDIO, 3 GND, 4 SWCLK, 5 GND, 6 SWO (NC, no SWO on G0 by default), 7 key, 8 NC, 9 GND detect, 10 NRST.
- Plugs directly into ST-LINK V3MINIE / V3SET, SEGGER J-Link (with 9-pin/19-pin Cortex adapter), and most CMSIS-DAP probes.
- Place on the bottom edge, top side, with clear access: no tall parts within 5 mm, pin 1 marked on silkscreen.
- Example: `openocd -f interface/stlink.cfg -f target/stm32g0x.cfg -c "program hdmi-mux16.elf verify reset exit"`.

### Path 3: SWD, 3-pin JST-SH (Raspberry Pi Debug Connector)

- JST SH 1.0 mm, 3-pin, right-angle or vertical, Raspberry Pi Debug Connector pinout: 1 SWCLK, 2 GND, 3 SWDIO.
- Works with the Raspberry Pi Debug Probe's SWD cable out of the box (OpenOCD `interface/cmsis-dap.cfg`).
- Reset in this path is by the FTDI CBUS0 reset GPIO or the reset button (NRST is not on this connector).

### Extras

- Reset push button (SMD tactile) on NRST, near the debug header.
- Test pads (1 mm, top side) on 3.3 V, GND, NRST, SWDIO, SWCLK, USART1 TX/RX, DTR#, RTS#, CBUS0, I2C SCL/SDA, MUX\_EN, SEL\_F, HPD\_KILL.
- A 2.54 mm 1 × 6 through-hole header footprint (DNP) with 3.3 V, SWDIO, SWCLK, NRST, GND, USART1 TX for clips or cheap ST-LINK V2 clones with Dupont wires.

## Power

The board runs only from the bench 5 V supply through a DC barrel jack; USB VBUS is sensed but powers nothing, because when the bench supply is off every DUT is off too. Total draw is under 0.5 A at 5 V.

### Inputs and rails

| Rail | Source | Load | Notes |
| --- | --- | --- | --- |
| 5V\_IN | DC barrel jack 5.5 / 2.1 mm, center positive | — | Reverse-polarity P-FET, SMBJ5.0A TVS, 22 µF + 100 nF |
| 5V\_SYS | 5V\_IN after the reverse-polarity FET | All loads | Low-R DS(on) FET (≤ 30 mΩ) so the sinks' +5 V stays ≥ 4.8 V. **No diode in series** |
| VBUS | USB-C | FT231XS RESET# sense divider only | USBLC6-2SC6, ≤ 10 µF |
| 5V\_OUTA, 5V\_OUTB | 5V\_SYS through a current-limited load switch each | Sink +5 V pin | Current limit 150–500 mA, reverse-current blocking, enable (OUT5V\_EN\_x) and fault flag to MCU; ≤ 0.1 V drop at 55 mA |
| 3V3 | LDO from 5V\_SYS, ≥ 500 mA | MCU, FT231XS, 2 × TCA9555, 4 × 74HC595, 16 × TS3DV642, TDP0604, LEDs | Dropout ≤ 0.6 V at 300 mA |

### Budget (estimate, designer to verify against datasheets)

| Load | Rail | Typ. current |
| --- | --- | --- |
| TDP0604 active (from datasheet, verify) | 3V3 | ≤ 150 mA |
| 16 × TS3DV642 | 3V3 | < 1 mA total |
| MCU, FT231XS, 2 × TCA9555, 4 × 74HC595 | 3V3 | ≈ 30 mA |
| LEDs (≤ 20 on at once, 1–2 mA each) | 3V3 | ≈ 30 mA |
| Sink +5 V (2 outputs, ≤ 55 mA each by spec) | 5V\_OUTx | ≤ 110 mA |
| **Total from 5 V** |  | **< 350 mA typ., design for 1 A** |

### Rules

- All 16 TS3DV642 and the TDP0604 are powered whenever 5V\_SYS is present. When the board is unpowered, the muxes go high-impedance (TS3DV642 power-down behaviour with IOFF protection), so no DUT sees a load; confirm the TDP0604 inputs also present no low-impedance path when unpowered.
- One decoupling capacitor (100 nF 0201/0402) per TS3DV642 VCC pin as close as possible, plus 1 µF per two devices; TDP0604 decoupling per the TI EVM.
- No switching regulators on the board.
- Power LED on 3V3 (1 mA).

## Connectors, mechanical and numbering

The board is a single-sided-assembly 4-layer PCB of about 185 × 120 mm, with 8 inputs on each long edge, the two outputs on the top edge and all control, power and debug connectors on the bottom edge.

### Board zones

| Zone | Contents |
| --- | --- |
| Left edge | IN 0 … IN 7, top to bottom, receptacles facing left |
| Right edge | IN 8 … IN 15, top to bottom, receptacles facing right |
| Left inner column | Left 8:1 tree (4 + 2 + 1 TS3DV642), one L1 device directly behind each connector pair; that side's TCA9555 and two 74HC595 at the outer edge next to the connectors |
| Right inner column | Right 8:1 tree, a 180°-rotated copy of the left layout including its TCA9555 and 74HC595s |
| Centre column, upper | L4 final mux, TDP0604, output demux, HPD kill FET, output load switches, output TMDS ESD |
| Top edge | OUT-A (silkscreen "OUT-A MONITOR") and OUT-B ("OUT-B CAPTURE"), ≥ 25 mm apart |
| Centre column, lower | MCU, FT231XS, 3V3 LDO, reverse-polarity FET |
| Bottom edge | Barrel jack 5.5 / 2.1 mm, USB-C, 10-pin Cortex debug header, JST-SH 3-pin debug, buttons NEXT / OUT / RESET, status LEDs |

### Dimensions and placement

- Input connector pitch ≥ 21 mm along each edge: receptacles are about 15 mm wide, but many HDMI plug overmolds are 20–22 mm wide. 8 × 21 mm = 168 mm, so the board is about 185 mm tall. Final width is set by the tree layout (target ≤ 130 mm).
- Receptacle front flush with the board edge (or the connector's specified overhang), mouths fully outside the board outline.
- All components on the **top side only** (Economic PCBA is single-sided). Bottom side: test pads and silkscreen only.
- Mounting: 4 × M3 plated holes (3.2 mm) at the corners plus 2 at the middle of the top and bottom edges, 6 mm copper/component keep-out. Hole pattern to match the other bench adapters (open question).
- Clearance for HDMI plugs and cable bends of about 5–8 cm beyond the left, right and top edges is provided by the bench, not the board.

### HDMI receptacle

- Type A, 19-pin, female, right-angle, SMD signal pins **with through-hole shell legs** (mechanical retention for repeated plugging), from the JLCPCB library. Example LCSC candidates to evaluate: C2858275, C5184845, C2902698, C720616 (verify shell legs, height and footprint before choosing).
- Same part for all 18 ports.
- The THT shell legs are hand-soldered by JLCPCB (manual assembly fee), so keep THT parts to the HDMI shells, barrel jack and USB-C shell pegs.

### Numbering and silkscreen

- Logical input numbers: **IN 0–7 = left edge top to bottom, IN 8–15 = right edge top to bottom.** The same numbering is used on the UART hub and power relay boards, so `sel 5` means the same SBC everywhere.
- Large silkscreen labels (≥ 1.5 mm text) next to every connector; two LEDs beside each input connector: green "selected" and yellow "+5 V present".
- Board name `HDMI-MUX16`, revision, date and a pin-1 mark on every IC on the top silkscreen. Place the JLCPCB order-number marker (or specify a position) where a connector covers it.

## PCB stackup and layout rules

All TMDS pairs run as 100 Ω differential microstrip on the top layer over a solid ground plane, point to point with no stubs, using a standard JLCPCB 4-layer impedance-controlled stackup.

### Stackup (JLCPCB standard)

- 4 layers, 1.6 mm, FR-4, 1 oz outer / 0.5 oz inner copper, ENIG finish, green or black mask, white silkscreen.
- Use a JLCPCB standard 4-layer controlled-impedance stackup with **thin outer prepreg** (the 3313 or 2116 option, about 0.1 mm), not the 7628 option: thinner dielectric gives narrower, tightly coupled pairs that fit the WQFN pads. Compute width/gap with the JLCPCB impedance calculator for the chosen stackup and put the stackup name and values in the fab notes.
- Layers: L1 signal (all TMDS, components), L2 solid GND (no splits anywhere under TMDS), L3 GND with 3V3 / 5V pours only in the control region, L4 sideband and low-speed signals.
- Impedance: 100 Ω ± 10 % differential on all TMDS pairs (HDMI allows ± 15 %). Order JLCPCB impedance control on the fab order.

### TMDS routing

1. Point to point between pads only: no stubs, no test points, no vias to unused pads, no T-junctions. Unpopulated bypass footprints are only allowed if their stub is under 1 mm.
2. Stay on L1. If a layer change is unavoidable, at most one transition per segment, to L4 and back, with a GND stitching via within 0.5 mm of each signal via.
3. **Never swap P/N within a pair and never reassign lanes between connector and sink.** Inside the tree, any TS3DV642 channel may carry any lane (the datasheet allows channel assignment in any order) as long as the next level maps it back consistently: use this to avoid crossings.
4. Intra-pair length mismatch ≤ 0.15 mm per segment (pad to pad), compensated within 5 mm of where the mismatch arises with small bumps, not long serpentines.
5. Inter-pair mismatch (the 4 pairs of one input, connector to output connector) ≤ 5 mm.
6. Spacing: pair to pair ≥ 3 × trace width or ≥ 0.4 mm, whichever is larger; pair to any other signal ≥ 0.5 mm.
7. Segment length targets (pad to pad): connector → L1 ≤ 15 mm, L1 → L2 ≤ 25 mm, L2 → L3 ≤ 35 mm, L3 → L4 ≤ 50 mm, L4 → TDP0604 ≤ 15 mm, TDP0604 → demux ≤ 15 mm, demux → output connector ≤ 25 mm. Worst-case input connector → TDP0604 ≤ 130 mm. Report the actual worst case.
8. Each half's L3 output reaches the board's vertical centre line, so the 180°-rotated right half meets L4 symmetrically.
9. No AC-coupling capacitors: the TDP0604 input is DC-coupled, so route the L4 mux straight to it. On OUT-A/OUT-B, place the TMDS ESD arrays in line (flow-through) right at the connector.
10. GND stitching vias every 5 mm along both sides of TMDS corridors and around the board perimeter; GND vias beside every connector shell leg.

### Sideband and low-speed

- DDC, HPD, CEC and +5 V sense on L4 (or L1 away from pairs), ≥ 1 mm from TMDS, never crossing a TMDS pair on an adjacent layer over a plane gap.
- No switching regulators on the board (LDOs only). Keep the MCU, FT231XS and their traces out of the TMDS corridors. The only low-speed nets that cross a TMDS area are I2C with the two expander INT lines and the 4-wire 74HC595 chain: route them on L4, crossing TMDS pairs at right angles over solid L2 ground.

### JLCPCB DFM limits to respect

- Trace/space ≥ 0.1 mm (≥ 0.09 mm allowed but avoid), vias 0.3 mm drill / 0.45–0.5 mm pad (smaller drills cost extra), no blind/buried vias, no via-in-pad (costs extra on 4 layers): exposed-pad thermal vias tented on L4 and kept out of paste apertures.
- Solder-mask dams between 0.5 mm and 0.4 mm pitch pads (JLCPCB LDI mask supports this).
- Three global fiducials plus two local fiducials beside the TDP0604 (0.4 mm pitch).
- Single board, no panel (or JLCPCB-made panel if they require it for the size); board edge ≥ 0.3 mm from copper except connector shells.

## Firmware and command protocol

Firmware exposes a line-based ASCII protocol on the USB-C serial port (115200 8N1), maps logical input numbers to the physical tree, and handles sink selection, HPD control, auto-disconnect and status reporting; hardware design only has to make these functions possible.

### Protocol

- Commands end with `\n` (accept `\r\n`), case-insensitive, max 64 characters. Every command gets exactly one reply line: `OK [data]` or `ERR <code> <text>`.
- Asynchronous events (only after `events on`) are lines starting with ` EVT  `, never interleaved inside a reply.
- `status json` returns one line of JSON for scripts; plain `status` is human readable.

| Command | Reply / effect |
| --- | --- |
| `help` | List of commands |
| `ver` | Firmware version, git hash, build date, board revision |
| `id` | MCU 96-bit UID |
| `sel <0..15>` | Select logical input; path enabled |
| `sel off` | Disconnect all inputs (MUX\_EN low) |
| `sel ?` | Current input or `off` |
| `next` / `prev` | Next / previous input with +5 V present (wraps) |
| `sink mon` / `sink rx` | Route to OUT-A (monitor) / OUT-B (capture) |
| `sink auto` | OUT-B while OUT-B HPD is high, else OUT-A |
| `sink ?` | Current sink and mode; sink5v \<A\|B> on\|off switches a sink's +5 V (OUT5V\_EN) |
| `hpd pulse <ms>` | Drive HPD\_KILL for 1–5000 ms (default 200): forced replug on the selected input |
| `hpd low` / `hpd high` | Hold HPD low / release |
| `status [json]` | Selected input, sink, mode, MUX\_EN, per-input +5 V (16 bits), OUT-A/B HPD, 5 V fault flags, TDP0604 state, uptime |
| `scan` | Bitmap of inputs with +5 V present |
| `autooff on/off` | Auto-disconnect when the selected input loses +5 V (default on; off only for debugging a DUT that does not drive its +5 V pin) |
| `redriver ...` | Read/write TDP0604 registers over I2C (`redriver rd <reg>`, `redriver wr <reg> <val>`) for EQ tuning |
| `events on/off` | Enable `EVT input <n> 5v up/down`, `EVT sink <A/B> hpd up/down`, `EVT sel <n>`, `EVT fault <A/B>` |
| \`cfg default \<n | off> \<mon |
| `cfg save` / `cfg reset` | Persist / restore factory settings |
| `boot` | Jump to the STM32 ROM bootloader for flashing (see Debug and flashing) |
| `reset` | MCU software reset (the board is safe-off during reset) |

### Behaviour

- **Logical → physical map:** IN 0–7 left top to bottom, IN 8–15 right top to bottom. The right half is a rotated copy, so its 3-bit select value is inverted (physical k = 7 − logical k). The map is a const table in firmware so a layout change only touches one table.
- **Switching sequence:** HPD\_KILL on → wait 100 ms (configurable) → change SEL lines → wait 1 ms → HPD\_KILL off. The DUT that loses the sink and the DUT that gains it both see a clean HPD low pulse on every switch.
- **Auto-disconnect:** if the selected input's +5 V goes low, assert HPD\_KILL within 10 ms (redriver powers down, its terminations go off) (and report `EVT`); restore when +5 V returns.
- **Sink auto mode:** follow OUT-B HPD with 500 ms debounce (the ROCK 5B+ receiver driver holds HPD low until an EDID is loaded).
- **Buttons:** NEXT short press = next input with +5 V; long press (> 1 s) = `sel off`. OUT short press = toggle sink; long press = `sink auto`.
- **LEDs:** green per-input LED on for the selected input, slow blink when selected but +5 V missing; yellow per-input LED follows that input's +5 V sense (driven by the MCU through the 74HC595 chain, never powered from the DUT's +5 V). LED\_OUTA / LED\_OUTB show the active sink. LED\_STATUS: 1 Hz heartbeat, fast blink on error.
- **Boot:** apply the stored default within 100 ms of reset; until then the hardware pull defaults keep the board safe-off (HPD\_KILL asserted); HPD\_KILL is released only for an input whose +5 V is present.
- **Robustness:** independent watchdog (IWDG) enabled; UART parser never blocks; I2C bus recovery (9 clocks) on error.

### Host side (informative)

- Stable device path: `/dev/serial/by-id/usb-FTDI_HDMI-MUX16_<serial>-if00-port0`.
- Intended for a small daemon or labgrid exporter on the ROCK 5B+ that ties power channel N, UART channel N and HDMI input N together under one board index.

## BOM and JLCPCB manufacturing

The board is designed for JLCPCB 4-layer fabrication and JLCPCB PCBA with every part taken from the JLCPCB/LCSC library; two assembled boards should cost about USD 120–160 including the fixed assembly fees, PCB and shipping.

### Key parts

Prices are LCSC list prices seen in December 2026 at the noted quantity; stock changes daily, so the designer must re-check every line in the JLCPCB parts library before release.

| Part | LCSC # | Qty / board | Unit price (USD) | Notes |
| --- | --- | --- | --- | --- |
| TS3DV642A0RUAR mux | C157482 | 16 | 0.82 @10+, 0.72 @30+ | 7,560 in stock when checked; Extended part |
| TDP0604IRNQR / TDP0604RNQR linear redriver | C3824268 / C3824239 | 1 | ≈ 5.9 (IRNQR) | Only 16 IRNQR in stock, RNQR out of stock when checked: buy ahead and consign |
| STM32G071CBT6 | verify | 1 | ≈ 1–2 | Or equivalent STM32G0 LQFP-48 |
| FT231XS | verify | 1 | ≈ 2–3 | CBUS0 as reset GPIO |
| TCA9555PWR | verify | 2 | < 1 | One per side |
| 74HC595 | verify | 4 | < 0.2 | Two per side; often a Basic part |
| TPD4E05U06-class flow-through TMDS ESD | e.g. C2827646 | 4 (+ 32 DNP) | ≈ 0.07 | Populated on OUT-A/OUT-B, DNP on inputs |
| HDMI Type A receptacle, R/A, THT shell legs | evaluate C2858275, C5184845, C2902698, C720616 | 18 | 0.09–0.30 | Same part on all ports |
| USB-C 16-pin receptacle | verify | 1 | < 0.5 |  |
| Current-limited load switch with enable and reverse blocking | verify | 2 | < 1 | Sink +5 V |
| Reverse-polarity P-FET (≤ 30 mΩ), SMBJ5.0A TVS | verify | 1 + 1 | < 0.3 | 5V\_IN |
| 3V3 LDO ≥ 500 mA | verify | 1 | < 0.5 | Prefer a Basic part |
| DC barrel jack 5.5 / 2.1 mm | verify | 1 | < 0.3 | THT |
| 2 × 5 1.27 mm shrouded header, JST-SH 3-pin | verify | 1 + 1 | < 0.5 |  |
| ESD: USBLC6-2SC6 + sideband TVS arrays | verify | as needed | < 0.3 each |  |
| Passives, LEDs (16 green, 16 yellow, status), buttons, FETs | Basic library | ≈ 180 | — | 0402 preferred |

### JLCPCB order settings

- PCB: 4 layers, 1.6 mm, chosen impedance stackup, impedance control on, ENIG, 1 oz outer, 5 pieces, no panel unless JLCPCB requires one.
- PCBA: **Economic** if every part qualifies (single-sided, the board size and all parts accepted); otherwise **Standard** single-sided. Quantity 2 for the first build.
- THT parts (HDMI shell legs, barrel jack, USB-C shell pegs) are hand-soldered by JLCPCB; keep their count to the minimum.
- Deliver Gerbers, drill, BOM and CPL in JLCPCB format (KiCad JLCPCB plugin or equivalent), with LCSC part numbers in the BOM and rotations checked in the JLCPCB placement preview.

### Cost estimate (2 boards)

| Item | USD |
| --- | --- |
| Parts (≈ 21–27 per board with redriver) | 45–55 |
| PCBA fixed fees: setup 8.18, stencil 1.50, extended-part feeders 3.07 each (≈ 6–8 types), placement 0.0016 per joint | 30–40 |
| PCB, 5 pieces, about 185 × 120 mm, 4 layers | 20–35 |
| Shipping to Slovenia | 15–25 |
| **Total before VAT** | **≈ 110–155** |

Keep the order below EUR 150 to stay inside JLCPCB's IOSS VAT collection; a EUR 3 temporary EU customs duty per item line applies since July 2026.

## Phase 0 test board

Before the full board, build a small board that reproduces the worst-case path of one input, to prove the 594 MHz link, pick the TDP0604 equaliser setting, and confirm that the redriver isolates an unpowered DUT, for about USD 30–50.

### Contents

- 1 × HDMI input → 4 × TS3DV642 in series (select pins strapped to one port; the other port of each device laid out as the real unselected branch, stub-free, as in the full tree) → TDP0604 in linear mode → TS3DV642 demux → 2 × HDMI outputs.
- Trace lengths between the four muxes equal to the full board's worst-case targets (25, 35, 50 mm), meandered if needed.
- TDP0604 equaliser: I2C header for an external controller plus strap footprints, so every EQ setting can be tried.
- HPD kill FET on TDP0604 HPD\_IN (jumper or switch), output +5 V load switches with enable jumpers, DDC pull-up DNP footprints, output TMDS ESD populated: the same sideband and power design as the full board.
- Control by DIP switches or solder jumpers plus a 2.54 mm header for an external MCU board; no MCU on Phase 0.
- Powered from a 5.5 / 2.1 mm barrel jack (5 V).

### Exit criteria

| Test | Pass |
| --- | --- |
| 4K60 RGB 8-bit (594 MHz) to a real 4K monitor, 10 min, at the chosen EQ setting | Zero SCDC character errors |
| Same, at the EQ settings either side of the chosen one | Recorded; the chosen setting sits in the middle of the passing range |
| 4K60 into the ROCK 5B+ HDMI input via OUT-B | Stable capture, zero SCDC errors as reported by the source |
| 1080p60 and 4K30 (148.5 / 297 MHz) | Zero errors |
| Sink switch OUT-A ↔ OUT-B while running 4K60 | DUT re-reads EDID, re-enables scrambling, link recovers in < 3 s |
| TDP0604 powered down (HPD\_IN low), DUT off, both sinks powered | DUT TMDS, DDC, HPD and +5 V pins < 0.3 V; TDP0604 input impedance high (no 50 Ω to 3.3 V) |
| DDC rise time at the DUT connector and at the sink connector, scope at 100 kHz | Meets I2C standard mode (≤ 1 µs); decide whether the 10 kΩ DNP pull-ups are needed |

## Validation and test plan

The board passes when all 16 inputs reach both sinks at 4K60 with zero SCDC character errors, EDID always comes from the connected sink, and no powered-off DUT is ever back-powered.

### Link-quality method

- HDMI 2.0 sinks keep per-lane character error counters in SCDC (DDC address 0x54): status flags at offset 0x40 (clock detected, channel 0/1/2 locked), scrambler status at 0x21, character error detection at 0x50–0x56 (lane 0/1/2 counters with valid bits, plus checksum).
- Because DDC passes through the board, the DUT itself reads them, e.g. `i2ctransfer -y <ddc-bus> w1@0x54 0x50 r7`, where `<ddc-bus>` is the i2c adapter of the DUT's HDMI controller. Note that reading clears or updates the counters per HDMI 2.0 rules: sample once, wait the test time, sample again.
- Bench measurement of the eye is not required (no high-speed scope available); SCDC counters are the pass/fail criterion.

### Tests

| # | Test | Pass criterion |
| --- | --- | --- |
| 1 | Rails: 5V\_SYS, 3V3, 5V\_OUTA/B from the barrel jack; USB VBUS alone powers nothing | Within datasheet limits; 5V\_OUTx ≥ 4.8 V at 55 mA |
| 2 | Firmware flash via ROM UART bootloader (blank and `boot`), 10-pin SWD, JST-SH SWD | All three work |
| 3 | USB enumeration | Stable `/dev/serial/by-id/...HDMI-MUX16...` name, unique serial; opening the tty does not reset the MCU, gpioset on CBUS0 does |
| 4 | Safe-off: MCU blank or held in reset | HPD < 0.4 V on every input, TDP0604 in power-down, no termination seen at any DUT |
| 5 | EDID path, 16 inputs × 2 sinks | `edid-decode` on the DUT shows the EDID of the connected sink (monitor / ROCK 5B+ loaded EDID) |
| 6 | Isolation | Unselected input: HPD < 0.4 V, no ACK on DDC 0x50 |
| 7 | Link matrix: 16 inputs × 2 sinks × {1080p60, 4K30, 4K60} | Zero SCDC character errors: 4K60 over 10 min, others over 1 min (automate with the host daemon) |
| 8 | Switching | `sel` and `sink` changes recover the picture in < 3 s; DUT sees HPD low pulse ≥ 100 ms |
| 9 | `hpd pulse 500` | DUT logs a disconnect/connect and re-reads EDID |
| 10 | Back-powering: DUT off, every selection state, both sinks connected and powered | DUT HDMI +5 V, SCL, SDA, HPD and TMDS pins < 0.3 V; firmware reports input as absent and auto-disconnects |
| 11 | Board unpowered, DUTs and sinks connected | No DUT-to-DUT or DUT-to-sink conduction (> 1 MΩ between inputs' pins) |
| 12 | `sink auto` with ROCK 5B+ reboot | Falls back to OUT-A while OUT-B HPD is low, returns to OUT-B after the EDID is loaded |
| 13 | CEC | A CEC ping from the DUT reaches the monitor (optional) |
| 14 | Thermal, 1 h at 4K60 | TDP0604 case temperature within datasheet limit (expect < 60 °C at 25 °C ambient) |
| 15 | Mechanical | 50 plug cycles on one input and one output without pad lift or shell movement |

### Production test (each built board)

Tests 1, 2, 3, 4, 6 on all inputs, and test 7 at 4K60 for 1 minute per input and sink.

## Deliverables, open questions and risks

The designer delivers a KiCad project and JLCPCB-ready manufacturing files for Phase 0 first, then the full board, and resolves the open questions below with the owner before layout.

### Deliverables

1. KiCad 8 (or newer) project: schematic, PCB, custom footprints and 3D models for connectors.
2. JLCPCB files: Gerbers, drill, BOM with LCSC part numbers, CPL with verified rotations, fab notes (stackup name, impedance table, ENIG).
3. A design note listing: stackup and computed pair geometry, worst-case TMDS path length per segment, chosen part numbers and alternatives, deviations from this spec with reasons.
4. Pin map table (MCU, TCA9555, 74HC595 outputs → LEDs, logical input → physical connector → select bits) for the firmware.
5. Phase 0 board files (same format) delivered and ordered before the full board.

### Open questions for the owner

- [ ] Mounting-hole pattern and board size limits to match the other bench adapters.

### Owner decisions

- Bench power: DC barrel jack 5.5 / 2.1 mm, center positive, only; USB VBUS does not power the board.
- Per-input LEDs: green "selected" and yellow "+5 V present", driven by the MCU (4 × 74HC595, two per side).
- Control: USB-C only. No board-to-board link to the other adapters.
- Redriver: TDP0604 in linear mode, mandatory (loss compensation and TMDS isolation). No retimer, no limiting redriver.
- No firmware = safe-off (HPD low everywhere, redriver powered down), not a dumb switch.
- CEC passes through to the selected DUT (all 12 mux channels used: TMDS, DDC, HPD, CEC).

### Risks

| Risk | Mitigation |
| --- | --- |
| Four passive levels plus traces exceed the 6 Gbit/s loss budget | TDP0604 equaliser (up to 12 dB at 3 GHz), short segments, thin-prepreg stackup; Phase 0 measures the real path |
| TDP0604 stock at LCSC is very low | Buy in advance and consign to JLCPCB |
| TDP0604 inputs are not high-impedance in power-down or when unpowered | Measured on Phase 0. If they are not: switch the sinks' +5 V off (OUT5V\_EN) whenever the selected input is absent, and add a per-board option to cut the TDP0604 supply with a load switch |
| TDP0604 DDC snoop pins not 5 V tolerant, or snoop not needed in linear mode | Confirm in the datasheet; Phase 0 test: switch sinks at 4K60 |
| TS3DV642 sideband channels clamp 5 V DDC near 3.3 V | Datasheet check; DDC rise times measured on Phase 0; 10 kΩ DNP pull-ups as fallback |
| A DUT is back-powered through HDMI and does not reset on power cycle | TDP0604 isolation, safe-off default, sense-only +5 V, auto-disconnect; tests 4 and 10 |
| A DUT drives TMDS even with HPD low (forced output) and leaks into the selected path | Off-isolation of the unselected mux port (about −23 dB at 1.7 GHz per device); expected harmless, watch SCDC counters with such a DUT on a neighbouring input |
| HDMI plugs too wide for the pitch | ≥ 21 mm pitch; check the owner's cables before layout |
| A JLCPCB part goes out of stock between design and order | One alternative per active part in the BOM; check stock right before ordering |
| ROCK 5B+ receiver keeps HPD low during boot | sink auto fallback to OUT-A |
