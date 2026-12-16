# HDMI-MUX16 firmware pin map

Source of truth: `gen/main_sch.py` (MCU sheet). MCU: STM32G071CBT6 (LQFP-48), 3.3 V, no crystal (HSI16).

## MCU pins

| Pin | Port | Net | Dir | Function | Board default |
| --- | --- | --- | --- | --- | --- |
| 1 | PC13 | EXP_INT_R | in | INT# of the right TCA9535 (0x21), open drain, active low | 10k pull-up |
| 2 | PC14 | BTN_NEXT | in | Button NEXT (SW1) to GND, active low | 10k pull-up |
| 3 | PC15 | BTN_OUT | in | Button OUT (SW2) to GND, active low | 10k pull-up |
| 8 | PF0 | SPARE0 | — | J6 pin 1, DNP | — |
| 9 | PF1 | SPARE1 | — | J6 pin 2, DNP | — |
| 10 | PF2 | NRST | — | Reset: SW3, SWD headers, FT231XS CBUS0 through Q2 | 10k pull-up, 100n |
| 11 | PA0 | SEL_L0 | out | Left tree level 1 (M1L0..3 SEL) | 10k pull-up |
| 12 | PA1 | SEL_L1 | out | Left tree level 2 (M2L0..1 SEL) | 10k pull-up |
| 13 | PA2 | SEL_L2 | out | Left tree level 3 (M3L SEL) | 10k pull-up |
| 14 | PA3 | SEL_R0 | out | Right tree level 1 | 10k pull-down |
| 15 | PA4 | SEL_R1 | out | Right tree level 2 | 10k pull-down |
| 16 | PA5 | SEL_R2 | out | Right tree level 3 | 10k pull-down |
| 17 | PA6 | SEL_F | out | L4 final mux: high = left half (IN 0-7), low = right half | 10k pull-up |
| 18 | PA7 | MUX_EN | out | EN of all 15 tree/L4 TS3DV642, high = enabled | 1k pull-down (tree isolated) |
| 19 | PB0 | DMX_EN | out | EN of the output demux, high = enabled | 10k pull-up |
| 20 | PB1 | HPD_KILL | out | High = Q3 pulls the HPD seen by the source low | 10k pull-up (killed) |
| 21 | PB2 | TDP_EN | out | TDP0604 EN, low = reset / power down | 10k pull-down |
| 22 | PB10 | OUT_HPD_A | analog | ADC_IN11, 82k/82k divider | 82k pull-down |
| 23 | PB11 | OUT_HPD_B | analog | ADC_IN15, 82k/82k divider | 82k pull-down |
| 24 | PB12 | LED_LATCH | out | 74HC595 RCLK (latch, rising edge) | — |
| 25 | PB13 | LED_SCK | out | 74HC595 SRCLK, SPI2_SCK (AF0) | — |
| 26 | PB14 | LED_OE | out | 74HC595 OE#, low = outputs on | 10k pull-up (LEDs off) |
| 27 | PB15 | LED_DAT | out | 74HC595 chain SER, SPI2_MOSI (AF0) | — |
| 28 | PA8 | SEL_OUT | out | Output demux: low = OUT-A (monitor), high = OUT-B (capture) | 10k pull-down |
| 29 | PA9 | USART1_TX | out | To FT231XS RXD, USART1_TX (AF1) | — |
| 30 | PC6 | LED_STATUS | out | White status LED D5, high = on | — |
| 31 | PC7 | LED_OUTA | out | Green OUT-A LED D6, high = on | — |
| 32 | PA10 | USART1_RX | in | From FT231XS TXD, USART1_RX (AF1) | — |
| 33 | PA11 | SPARE2 | — | J6 | — |
| 34 | PA12 | SPARE3 | — | J6 | — |
| 35 | PA13 | SWDIO | — | SWD (J3, J4, J5) | — |
| 36 | PA14 | SWCLK | — | SWD. Shares BOOT0: leave the option bytes at boot from flash | — |
| 38 | PD0 | LED_OUTB | out | Green OUT-B LED D7, high = on | — |
| 39 | PD1 | OUT5V_FLT_A | in | TPS2553 FAULT# of OUT-A, open drain, active low | 10k pull-up |
| 41 | PD3 | OUT5V_FLT_B | in | TPS2553 FAULT# of OUT-B | 10k pull-up |
| 42 | PB3 | OUT5V_EN_A | out | +5 V to the OUT-A sink, high = on | 10k pull-up |
| 43 | PB4 | OUT5V_EN_B | out | +5 V to the OUT-B sink, high = on | 10k pull-up |
| 44 | PB5 | EXP_INT_L | in | INT# of the left TCA9535 (0x20) | 10k pull-up |
| 45 | PB6 | I2C1_SCL | od | I2C1_SCL (AF6), 3.3 V bus: TCA9535 x2, TDP0604 | 4k7 pull-up |
| 46 | PB7 | I2C1_SDA | od | I2C1_SDA (AF6) | 4k7 pull-up |

Unused: PA15 (37), PD2 (40), PB8 (47), PB9 (48). Configure as analog.

The pull defaults hold the board in a safe state from power-up until firmware runs: tree isolated,
redriver in reset, HPD to the source killed, IN 0 selected towards OUT-A, sink +5 V on, LEDs off.

PA8 (SEL_OUT) and PB15 (LED_DAT) carry the UCPD1 dead-battery pull-downs of the G0. Set
`SYSCFG_CFGR1.UCPD1_STROBE` early in boot; until then SEL_OUT is low anyway (OUT-A) and LED_DAT has no
effect while LED_OE is high.

## Input selection

Logical inputs: IN 0-7 on the left edge top to bottom, IN 8-15 on the right edge top to bottom.

| Input | SEL_F | Tree select lines (b2 b1 b0 = binary of n mod 8) |
| --- | --- | --- |
| IN 0-7 | 1 | SEL_L0 = NOT b0, SEL_L1 = NOT b1, SEL_L2 = NOT b2 |
| IN 8-15 | 0 | SEL_R0 = b0, SEL_R1 = b1, SEL_R2 = b2 |

The halves are 180° copies, so the left half selects its upper input with SEL high and the right half
with SEL low. The other half's select lines are don't care; keep them static to avoid glitches.

## Start-up, switching and loss of source power

1. Set MUX_EN and DMX_EN low and assert HPD_KILL. Keep the tree disconnected
   for at least 100 ms before reconnecting. Set all select bits while isolated.
2. Raise TDP_EN before accessing U16. Wait for I2C readiness with a bounded timeout.
   With PD_EN asserted, clear LANE_SWAP (0x0A bit 7). Set linear mode, path EQ and
   LV snooping. Keep DDCBUF_EN (0x10 bit 0) clear. Verify configuration and
   clear PD_EN (0x09 bit 0) last. Repeat after any reset of U16.
3. Check the selected OUT_HPD with DMX_EN low so the kill FET cannot load the sink.
   Use the [ADC acquisition settings](design-note.md#low-hpd-voltage) and [threshold helper](../fw/hpd.h).
   Require a fresh positive input +5 V reading and valid sink HPD. Release HPD_KILL,
   enable DMX_EN, wait 1 ms, then recheck both inputs before raising MUX_EN.
   Allow another 1 ms for the tree to settle. The source sees HPD upon connection.
4. On loss of source power, clear MUX_EN first, within 10 ms. Disable DMX_EN
   and assert HPD_KILL. Use the same disconnected state on failed configuration,
   stale sense data, sink loss or an explicit disconnect. Keep monitoring both
   senses while disconnected. Never let a manual HPD command bypass the power check.

Enable the IWDG before enabling MUX_EN in the pilot firmware.
Target at most 8 ms to watchdog expiry including LSI tolerance. Refresh
only after successful source-power checks and a healthy main loop. Test a
deliberate stall and verify MUX_EN falls within 10 ms including reset time.
There is no MCU firmware in this repository. A faulty controller that keeps
feeding the watchdog still requires an independent hardware interlock.

HPD_KILL alone leaves DDC and CEC connected. A firmware stall with MUX_EN high
can still expose an unpowered DUT until reset. See the [design limits](design-note.md#isolation-and-hpd).

## 74HC595 LED chain

LED_DAT → U6 (IN 0-3) → U7 (IN 4-7) → U28 (IN 8-11) → U29 (IN 12-15), shared SCK / LATCH / OE#.
Each input has a green "selected" and a yellow "+5 V present" LED; anodes at +3.3 V, so **0 = LED on**.

With SPI2 MSB first, send 4 bytes per update, U29's byte first and U6's byte last, then pulse
LED_LATCH. In the byte for inputs 4k..4k+3:

| Bit | 0 | 1 | 2 | 3 | 4 | 5 | 6 | 7 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| LED | IN 4k green | IN 4k yellow | IN 4k+1 green | IN 4k+1 yellow | IN 4k+2 green | IN 4k+2 yellow | IN 4k+3 green | IN 4k+3 yellow |

## I2C1 devices (3.3 V, 100/400 kHz)

| Address (7-bit) | Device | Use |
| --- | --- | --- |
| 0x20 | TCA9535 U5, left | Port 0 = IN0_5VS..IN7_5VS (+5 V present, input). Port 1 = EXP_L_P10..17 to J7 (DNP 2x5) |
| 0x21 | TCA9535 U27, right | Port 0 = IN8_5VS..IN15_5VS. Port 1 = EXP_R_P10..17 to J8 |
| 0x5C | TDP0604 U16 | MODE floating = I2C mode. Keep LANE_SWAP clear, configure linear mode and EQ |

The `INn_5VS` inputs come from a 100k/150k divider on the source's +5 V (3.0 V for 5 V present). A
TCA9535 change raises EXP_INT_L/R; read the port to clear it.

[TI page 38](https://www.ti.com/lit/ds/symlink/tdp0604.pdf#page=38) confirms register
0x19 controls data lane D2 EQ.

U16 uses normal lane order on both interfaces. Never set LANE_SWAP on rev B.
See [J9 bench configuration](main-bringup.md) for masked writes and checks.

## USB-UART (FT231XS)

USART1 at 115200 8N1 to the host through the FT231XS. EEPROM settings (program with FT_PROG or
`ftdi_eeprom` before the MCU is connected, a blank part drives CBUS0 as TXDEN):

- Product string `HDMI-MUX16`, serial unique per board.
- CBUS0 = GPIO: drives Q2, which pulls NRST low (host-controlled MCU reset).
- CBUS1 = RXLED#, CBUS2 = TXLED# (yellow LEDs D4, D3).
- DTR# and RTS# go to test pads TP6/TP7 only (not to BOOT0, see the spec).

## Debug headers

| Ref | Connector | Pins |
| --- | --- | --- |
| J3 | 10-pin 1.27 mm Cortex debug | 1 VTref, 2 SWDIO, 3/5/9 GND, 4 SWCLK, 10 NRST |
| J4 | JST-SH 3-pin (Raspberry Pi debug) | 1 SWCLK, 2 GND, 3 SWDIO |
| J5 | 1x6 2.54 mm, DNP | 1 +3V3, 2 SWDIO, 3 SWCLK, 4 NRST, 5 GND, 6 USART1_TX |
| J6 | 1x6 2.54 mm, DNP | 1-4 SPARE0-3, 5 +3V3, 6 GND |

J9 is the [rev B bench header](main-bringup.md#j9). Hold NRST low during external control.
