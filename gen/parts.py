"""Part database shared by both boards.

PARTS:  kind -> (symbol lib_id, footprint, ref prefix)
VALUES: (kind, value) -> (LCSC, MPN)
Basic/extended status and stock: python3 gen/jlcinfo.py <LCSC>...; fab.py re-checks all lines.
"""

L = 'hdmi-mux16'

PARTS = {
    # passives
    'R0402': ('Device:R_Small', 'Resistor_SMD:R_0402_1005Metric', 'R'),
    'C0402': ('Device:C_Small', 'Capacitor_SMD:C_0402_1005Metric', 'C'),
    'C0805': ('Device:C_Small', 'Capacitor_SMD:C_0805_2012Metric', 'C'),
    'LED0805': ('Device:LED_Small', 'LED_SMD:LED_0805_2012Metric', 'D'),
    'LED0603': ('Device:LED_Small', 'LED_SMD:LED_0603_1608Metric', 'D'),
    # semis
    'TS3DV642': (L + ':TS3DV642', 'Package_DFN_QFN:WQFN-42-1EP_3.5x9mm_P0.5mm_EP2.05x7.55mm', 'U'),
    'TDP0604': (L + ':TDP0604', 'Package_DFN_QFN:Texas_RNQ0040A_WQFN-40-1EP_6x4mm_P0.4mm_EP4.7x2.7mm', 'U'),
    'TPS2553': (L + ':TPS2553DBV', 'Package_TO_SOT_SMD:SOT-23-6', 'U'),
    'LDL1117': (L + ':LDL1117S33R', 'Package_TO_SOT_SMD:SOT-223-3_TabPin2', 'U'),
    'SRV05': (L + ':SRV05-4', 'Package_TO_SOT_SMD:SOT-23-6', 'D'),
    'TPD4E': (L + ':TPD4E05U06_FT', 'Package_SON:USON-10_2.5x1.0mm_P0.5mm', 'D'),
    'MCU': (L + ':STM32G071CBTx', 'Package_QFP:LQFP-48_7x7mm_P0.5mm', 'U'),
    'FT231XS': ('Interface_USB:FT231XS', 'Package_SO:SSOP-20_3.9x8.7mm_P0.635mm', 'U'),
    'TCA9535': ('Interface_Expansion:TCA9535PWR', 'Package_SO:TSSOP-24_4.4x7.8mm_P0.65mm', 'U'),
    '74HC595': ('74xx:74HC595', 'Package_SO:TSSOP-16_4.4x5mm_P0.65mm', 'U'),
    'USBLC6': ('Power_Protection:USBLC6-2SC6', 'Package_TO_SOT_SMD:SOT-23-6', 'U'),
    'SMBJ': ('Device:D_Zener', 'Diode_SMD:D_SMB', 'D'),
    'NFET': ('Transistor_FET:2N7002', 'Package_TO_SOT_SMD:SOT-23', 'Q'),
    'PFET_SO8': ('Transistor_FET:IRF7404', 'Package_SO:SOIC-8_3.9x4.9mm_P1.27mm', 'Q'),
    # connectors / electromechanical
    'HDMI': ('Connector:HDMI_A', L + ':HDMI_A_C2858275', 'J'),
    'USBC': ('Connector:USB_C_Receptacle_USB2.0_16P', 'Connector_USB:USB_C_Receptacle_HRO_TYPE-C-31-M-12', 'J'),
    'JACK': ('Connector:Barrel_Jack_Switch', L + ':DC-005_C16214', 'J'),
    'SWD10': ('Connector:Conn_ARM_JTAG_SWD_10', L + ':BH127VS-10P_C42462826', 'J'),
    'JSTSH3': ('Connector_Generic:Conn_01x03', 'Connector_JST:JST_SH_SM03B-SRSS-TB_1x03-1MP_P1.00mm_Horizontal', 'J'),
    'HDR1x6': ('Connector_Generic:Conn_01x06', 'Connector_PinHeader_2.54mm:PinHeader_1x06_P2.54mm_Vertical', 'J'),
    'HDR2x5': ('Connector_Generic:Conn_02x05_Odd_Even', 'Connector_PinHeader_2.54mm:PinHeader_2x05_P2.54mm_Vertical', 'J'),
    'HDR2x6': ('Connector_Generic:Conn_02x06_Odd_Even', 'Connector_PinHeader_2.54mm:PinHeader_2x06_P2.54mm_Vertical', 'J'),
    'HDR2x12': ('Connector_Generic:Conn_02x12_Odd_Even', 'Connector_PinHeader_2.54mm:PinHeader_2x12_P2.54mm_Vertical', 'J'),
    'BTN': ('Switch:SW_MEC_5G', L + ':TS-1187A_C318884', 'SW'),
    'TP': ('Connector:TestPoint', 'TestPoint:TestPoint_Pad_D1.0mm', 'TP'),
    'FID': ('Mechanical:Fiducial', 'Fiducial:Fiducial_1mm_Mask2mm', 'FID'),
    'FLAG': ('power:PWR_FLAG', '', '#FLG'),
    'HOLE': ('Mechanical:MountingHole_Pad', 'MountingHole:MountingHole_3.2mm_M3_Pad_Via', 'H'),
}

VALUES = {
    ('R0402', '0R'): ('C17168', '0402WGF0000TCE'),
    ('R0402', '22R'): ('C25092', '0402WGF220JTCE'),
    ('R0402', '150R'): ('C25082', '0402WGF1500TCE'),
    ('R0402', '330R'): ('C25104', '0402WGF3300TCE'),
    ('R0402', '470R'): ('C25117', '0402WGF4700TCE'),
    ('R0402', '1k'): ('C11702', '0402WGF1001TCE'),
    ('R0402', '2k2'): ('C25879', '0402WGF2201TCE'),
    ('R0402', '4k7'): ('C25900', '0402WGF4701TCE'),
    ('R0402', '5k1'): ('C25905', '0402WGF5101TCE'),
    ('R0402', '10k'): ('C25744', '0402WGF1002TCE'),
    ('R0402', '15k'): ('C25756', '0402WGF1502TCE'),
    ('R0402', '20k'): ('C25765', '0402WGF2002TCE'),
    ('R0402', '27k'): ('C25771', '0402WGF2702TCE'),
    ('R0402', '100k'): ('C25741', '0402WGF1003TCE'),
    ('R0402', '150k'): ('C25755', '0402WGF1503TCE'),
    ('R0402', '220k'): ('C25767', '0402WGF2203TCE'),
    ('C0402', '10n'): ('C15195', 'CL05B103KB5NNNC'),
    ('C0402', '100n'): ('C1525', 'CL05B104KO5NNNC'),
    ('C0402', '1u'): ('C52923', 'CL05A105KA5NQNC'),
    ('C0805', '4u7'): ('C1779', 'CL21A475KAQNNNE'),
    ('C0805', '10u'): ('C15850', 'CL21A106KAYNNNE'),
    ('C0805', '22u'): ('C45783', 'CL21A226MAQNNNE'),
    ('LED0805', 'green'): ('C2297', 'KT-0805G'),
    ('LED0805', 'yellow'): ('C2296', 'KT-0805Y'),
    ('LED0603', 'red'): ('C2286', 'KT-0603R'),
    ('LED0603', 'white'): ('C2290', 'KT-0603W'),
    ('TS3DV642', 'TS3DV642'): ('C157482', 'TS3DV642A0RUAR'),
    ('TDP0604', 'TDP0604'): ('C3824239', 'TDP0604RNQR'),
    ('TPS2553', 'TPS2553'): ('C55266', 'TPS2553DBVR'),
    ('LDL1117', 'LDL1117S33R'): ('C435835', 'LDL1117S33R'),
    ('SRV05', 'SRV05-4'): ('C85364', 'SRV05-4-P-T7'),
    ('TPD4E', 'TPD4E05U06'): ('C2827646', 'TPD4E05U06DQAR'),
    ('MCU', 'STM32G071CBT6'): ('C432212', 'STM32G071CBT6'),
    ('FT231XS', 'FT231XS'): ('C132160', 'FT231XS-R'),
    ('TCA9535', 'TCA9535PWR'): ('C130204', 'TCA9535PWR'),
    ('74HC595', '74HC595'): ('C5948', '74HC595PW,118'),
    ('USBLC6', 'USBLC6-2SC6'): ('C2827654', 'USBLC6-2SC6'),
    ('SMBJ', 'SMBJ5.0A'): ('C113974', 'SMBJ5.0A'),
    ('NFET', '2N7002'): ('C8545', '2N7002'),
    ('PFET_SO8', 'AO4407A'): ('C2841482', 'AO4407A'),
    ('HDMI', 'HDMI_A'): ('C2858275', 'HDMI 19PIN 043'),
    ('USBC', 'USB-C'): ('C165948', 'TYPE-C-31-M-12'),
    ('JACK', '5V 5.5/2.1'): ('C16214', 'DC-005 2.0'),
    ('SWD10', 'SWD'): ('C42462826', 'BH127VS-10P-H49'),
    ('JSTSH3', 'SWD-SH'): ('C160403', 'SM03B-SRSS-TB(LF)(SN)'),
    ('HDR1x6', 'SWD-2.54'): ('', ''),
    ('HDR1x6', 'SPARE'): ('', ''),
    ('HDR2x5', 'EXP'): ('', ''),
    ('HDR2x6', 'AUX'): ('', ''),
    ('HDR2x12', 'CTRL'): ('', ''),
    ('BTN', 'TS-1187A'): ('C318884', 'TS-1187A-B-A-B'),
    ('HOLE', 'M3'): ('', ''),
    ('TP', 'TP'): ('', ''),
    ('FLAG', 'PWR_FLAG'): ('', ''),
    ('FID', 'FID'): ('', ''),
}


def lcsc(kind, value):
    return VALUES[(kind, value)]
