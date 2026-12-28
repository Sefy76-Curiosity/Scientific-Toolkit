"""molbio: fake-port checks of the molecular biology suite drivers (no hardware).

Every expected byte string below comes from the manufacturer document named next to it (the same document is
cited above the driver in plugins/hardware/molecular_biology_unified_suite.py). Nothing here was run on a real device.
Run: /tmp/tkenv/bin/python tests/test_hw_molbio.py   (exit status 1 on any failure)
"""
import asyncio
import math
import os
import struct
import sys
import types

sys.path.insert(0, os.path.dirname(__file__)); sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
from hwpanel_helper import load_suite

mod = load_suite("molecular_biology_unified_suite")
bad = []


def check(name, cond):
    print(("OK   " if cond else "FAIL ") + name)
    if not cond:
        bad.append(name)


# ---------------------------------------------------------------------------------------------------- fake port
class FakeSerial:
    """pyserial-like object. `script(bytes) -> bytes` gives the reply to everything written since the last reply."""
    instances = []
    script = None
    baud_ok = None          # if set, only this baud rate answers

    def __init__(self, port=None, baudrate=9600, **kw):
        self.port, self.baudrate, self.kw = port, baudrate, kw
        self.written = []
        self.rx = bytearray()
        self.is_open = True
        self.timeout = kw.get('timeout')
        FakeSerial.instances.append(self)

    def write(self, data):
        assert isinstance(data, (bytes, bytearray)), "pyserial needs bytes"
        self.written.append(bytes(data))
        if FakeSerial.baud_ok is None or FakeSerial.baud_ok == self.baudrate:
            self.rx += FakeSerial.script(bytes(data))
        return len(data)

    def read_until(self, expected=b'\n', size=None):
        i = self.rx.find(expected)
        if i < 0:                                   # timeout: partial data, like pyserial
            out, self.rx = bytes(self.rx), bytearray()
            return out
        out, self.rx = bytes(self.rx[:i + len(expected)]), self.rx[i + len(expected):]
        return out

    def readline(self):
        return self.read_until(b'\n')

    def read(self, n=1):
        out, self.rx = bytes(self.rx[:n]), self.rx[n:]
        return out

    def reset_input_buffer(self):
        self.rx = bytearray()

    def close(self):
        self.is_open = False


def use_serial(script, baud_ok=None):
    FakeSerial.instances = []
    FakeSerial.script = staticmethod(script)
    FakeSerial.baud_ok = baud_ok
    mod.serial = types.SimpleNamespace(Serial=FakeSerial)
    mod.DEPS['pyserial'] = True


def table(d, default=b''):
    """script from {command bytes: reply bytes}."""
    return lambda cmd: d.get(cmd, default)


def sent(drv_or_none=None):
    return FakeSerial.instances[-1].written


# =============================================================================================== ASI (MS-2000)
# Source: https://asiimaging.com/docs/all_serial_commands (VERSION, WHO, UM, WHERE, MOVE, MOVREL, SPEED, HALT, STATUS)
asi_replies = {b"VERSION\r": b":A Version: USB-9.2m\r\n", b"WHO\r": b":A ASI-MS2000-XYFR-Z1R-USB\r\n",
               b"UM X?\r": b":A X=10000.000000\r\n", b"UM Y?\r": b":A Y=10000.000000\r\n",
               b"UM Z?\r": b":A Z=10000.000000\r\n"}
use_serial(table(asi_replies))
a = mod.ASIStageDriver(port="COM_X")
ok, msg = a.connect()
check("asi connect ok with valid VERSION reply", ok and a.connected and a.baudrate == 9600)
check("asi connect writes VERSION\\r first", sent()[0] == b"VERSION\r")
check("asi firmware/model from replies (not invented)", a.firmware == "Version: USB-9.2m" and a.model == "ASI-MS2000-XYFR-Z1R-USB")
check("asi units from UM (10000/mm = 10 units/um)", abs(a.units_per_um['X'] - 10.0) < 1e-9)

# no answer at 9600 but answers at 115200 -> found by baud scan
use_serial(table(asi_replies), baud_ok=115200)
a2 = mod.ASIStageDriver(port="COM_X")
ok, _ = a2.connect()
check("asi baud scan finds 115200", ok and a2.baudrate == 115200)
# nothing answers: must NOT report connected
use_serial(table({}))
a3 = mod.ASIStageDriver(port="COM_X")
ok, msg = a3.connect()
check("asi no reply -> connect fails, not connected", (not ok) and not a3.connected)
check("asi no reply -> position is None", a3.get_position() is None)

use_serial(table({**asi_replies, b"WHERE X\r": b":A 1234.5\r\n", b"WHERE Y\r": b":A 0\r\n", b"WHERE Z\r": b":A -50\r\n",
                  b"MOVE X=1000.0\r": b":A\r\n", b"MOVREL Y=-500.0\r": b":A\r\n", b"HALT\r": b":A\r\n",
                  b"SPEED X=0.100000\r": b":A\r\n", b"HOME X Y Z\r": b":A\r\n", b"/\r": b"N\r\n",
                  b"MOVE Z=5.0\r": b":N-4\r\n"}))
a = mod.ASIStageDriver(port="COM_X"); a.connect()
check("asi WHERE example :A 1234.5 -> 123.45 um", abs(a.get_position('X') - 123.45) < 1e-9)
check("asi all-axis position", a.get_position() == {'X': 123.45, 'Y': 0.0, 'Z': -5.0})
check("asi MOVE X=1000.0 for 100 um", a.move_absolute('X', 100) and sent()[-1] == b"MOVE X=1000.0\r")
check("asi MOVREL Y=-500.0 for -50 um", a.move_relative('Y', -50) and sent()[-1] == b"MOVREL Y=-500.0\r")
check("asi SPEED in mm/s from um/s", a.set_speed('X', 100) and sent()[-1] == b"SPEED X=0.100000\r")
check("asi HALT", a.stop() and sent()[-1] == b"HALT\r")
check("asi HOME X Y Z", a.home() and sent()[-1] == b"HOME X Y Z\r")
check("asi STATUS '/' N = idle", a.wait_for_stop(1))
check("asi error reply :N-4 -> False with message", (not a.move_absolute('Z', 0.5)) and ":N-4" in a.last_error)
a.serial.rx = bytearray()
# a reply to WHERE that is not a number must not become 0
use_serial(table({**asi_replies, b"WHERE X\r": b":A abc\r\n"}))
a = mod.ASIStageDriver(port="COM_X"); a.connect()
check("asi garbage WHERE reply -> None (not 0)", a.get_position('X') is None and a.get_position() is None)
use_serial(table({**asi_replies, b"WHERE X\r": b":N-1\r\n"}))
a = mod.ASIStageDriver(port="COM_X"); a.connect()
check("asi error reply to WHERE -> None", a.get_position('X') is None)

# =============================================================================================== PRIOR ProScan III
# Source: ProScan III manual V1.16 section 4 (VERSION, DATE, RES, P, G, GR, GZ, I, K, $, SMS)
pr_replies = {b"VERSION\r": b"100\r", b"DATE\r": b"Prior Scientific Instruments ProScan H31XYZEF controller\r",
              b"RES,X\r": b"1.0\r", b"RES,Y\r": b"1.0\r", b"RES,Z\r": b"0.1\r"}
use_serial(table(pr_replies))
p = mod.PriorStageDriver(port="COM_P")
ok, msg = p.connect()
check("prior connect with VERSION 100", ok and p.firmware == "100" and p.model == "ProScan III")
check("prior connect bytes", sent()[:2] == [b"VERSION\r", b"DATE\r"] and b"RES,Z\r" in sent())
check("prior resolutions read from controller", p.res_um == {'X': 1.0, 'Y': 1.0, 'Z': 0.1})
use_serial(table({**pr_replies, b"P\r": b"1000,2000,3000\r", b"G,100,200\r": b"R\r", b"GZ,500\r": b"R\r",
                  b"GR,-50,0\r": b"R\r", b"GR,0,0,100\r": b"R\r", b"I\r": b"R\r", b"K\r": b"R\r", b"$\r": b"0\r",
                  b"SMS,150,u\r": b"0\r", b"M\r": b"R\r"}))
p = mod.PriorStageDriver(port="COM_P"); p.connect()
check("prior P reply -> um with Z scaled by RES,Z", p.get_position() == (1000.0, 2000.0, 300.0))
check("prior G,100,200", p.move_xy(100, 200) and sent()[-1] == b"G,100,200\r")
check("prior GZ for 50 um at 0.1 um/unit = 500", p.move_z(50) and sent()[-1] == b"GZ,500\r")
check("prior GR relative XY", p.move_relative(-50, 0) and sent()[-1] == b"GR,-50,0\r")
check("prior GR relative Z", p.move_relative(0, 0, 10) and sent()[-1] == b"GR,0,0,100\r")
check("prior I stop / K emergency stop", p.stop() and sent()[-1] == b"I\r" and p.emergency_stop() and sent()[-1] == b"K\r")
check("prior SMS,n,u speed", p.set_speed(150) and sent()[-1] == b"SMS,150,u\r")
check("prior $ 0 = idle", p.wait_for_stop(1))
check("prior home is refused (H = joystick off, never sent)", (not p.home()) and b"H\r" not in sent())
use_serial(table({**pr_replies, b"P\r": b"E,4\r"}))
p = mod.PriorStageDriver(port="COM_P"); p.connect()
check("prior E,4 reply to P -> None not (0,0,0)", p.get_position() is None)
use_serial(table({**pr_replies}))
p = mod.PriorStageDriver(port="COM_P"); p.connect()
check("prior no reply to P -> None", p.get_position() is None)
check("prior move without end-of-move R -> False", not p.move_xy(1, 1))
use_serial(table({}))
p = mod.PriorStageDriver(port="COM_P")
ok, msg = p.connect()
check("prior no reply -> connect fails", (not ok) and not p.connected)

# Prior filter wheel / shutter (manual 4.5 / 4.6)
use_serial(table({b"VERSION\r": b"100\r", b"8,1\r": b"1\r", b"7,1,4\r": b"R\r", b"7,1,F\r": b"4\r",
                  b"8,1,0\r": b"R\r", b"8,1,1\r": b"R\r"}))
pf = mod.PriorFilterWheelDriver(port="COM_P")
ok, _ = pf.connect()
check("prior wheel connect needs VERSION reply", ok and pf.has_shutter)
check("prior wheel 7,1,4", pf.set_filter(4) and sent()[-1] == b"7,1,4\r")
check("prior wheel position 7,1,F", pf.get_filter() == 4)
check("prior shutter open 8,1,0 / close 8,1,1", pf.shutter_open() and sent()[-1] == b"8,1,0\r" and pf.shutter_close() and sent()[-1] == b"8,1,1\r")
use_serial(table({b"VERSION\r": b"100\r", b"7,1,F\r": b"E,17\r"}))
pf = mod.PriorFilterWheelDriver(port="COM_P"); pf.connect()
check("prior wheel E,17 -> None, not 0", pf.get_filter() is None)
use_serial(table({}))
pf = mod.PriorFilterWheelDriver(port="COM_P")
check("prior wheel connect without reply fails", not pf.connect()[0])

# =============================================================================================== CoolLED
# Source: CoolLED DOC-038 Iss 1 (CSS?, CSS..., CSN, CSF, LAMS, XVER), 57600 baud, CR / CRLF
cl_css = b"CSSAXF050BSF050CSF050\r\n"
use_serial(table({b"CSS?\r": cl_css, b"XVER\r": b"XFW_VER=2.2.9\r\nXHW_VER=1\r\n"}))
c = mod.CoolLEDDriver(port="COM_C")
ok, msg = c.connect()
check("coolled connect from CSS? reply, 57600 baud", ok and c.channels == 3 and FakeSerial.instances[-1].baudrate == 57600)
check("coolled firmware from XVER", c.firmware == "2.2.9")
check("coolled intensities from CSS?", c.get_intensity(1) == 50.0 and c.get_intensity(2) == 50.0)
use_serial(table({b"CSS?\r": cl_css, b"CSSBSF075\r": b"CSSAXF050BSF075CSF050\r\n",
                  b"CSN\r": b"CB075N\r\nCSSAXF050BSN075CSF050\r\n", b"CSF\r": b"CSSAXF050BSF075CSF050\r\n",
                  b"LAMS\r": b"LAM:A:1UV\r\nLAM:B:2B\r\nLAM:C:3GR\r\nLAM:D:----\r\n"}))
c = mod.CoolLEDDriver(port="COM_C"); c.connect()
check("coolled set channel 2 to 75 keeps selected/off state: CSSBSF075", c.set_intensity(2, 75) and sent()[-1] == b"CSSBSF075\r")
check("coolled CSN / CSF", c.shutter_open() and sent()[-1] == b"CSN\r" and c.shutter_close() and sent()[-1] == b"CSF\r")
check("coolled LAMS", c.get_wavelengths() == {'A': '1UV', 'B': '2B', 'C': '3GR', 'D': '----'})
check("coolled channel out of range refused, nothing written", (not c.set_intensity(4, 10)) and sent()[-1] != b"CSSDSF010\r")
check("coolled temperature/hours are NaN (no documented command)", math.isnan(c.get_temperature()) and math.isnan(c.get_hours()))
use_serial(table({b"CSS?\r": cl_css, b"CSSBSF075\r": b"CSSAXF050BSF020CSF050\r\n"}))
c = mod.CoolLEDDriver(port="COM_C"); c.connect()
check("coolled unconfirmed echo -> False", not c.set_intensity(2, 75))
use_serial(table({}))
c = mod.CoolLEDDriver(port="COM_C")
ok, msg = c.connect()
check("coolled no reply -> connect fails", (not ok) and not c.connected)
use_serial(table({b"CSS?\r": cl_css}))
c = mod.CoolLEDDriver(port="COM_C"); c.connect()
before = list(sent())
use_serial(table({b"CSS?\r": b""}))
c2 = mod.CoolLEDDriver(port="COM_C"); c2.connected = True; c2.channels = 3; c2.serial = FakeSerial("x")
check("coolled failed state read -> intensity not written, getter NaN", (not c2.set_intensity(1, 10))
      and all(w == b"CSS?\r" for w in c2.serial.written) and math.isnan(c2.get_intensity(1)))

# Source: CoolLED DOC-072 Rev 02 (pE-400): CR LF, XMODEL, TEMP:<ch>?, USAGES
use_serial(table({b"XMODEL\r\n": b"XMODEL=PE-400MAX\r\n", b"CSS?\r\n": b"CSSASN001BXF080CSF050DXF030\r\n",
                  b"CSN\r\n": b"CSSASN001BXF080CSN050DXF030\r\n", b"TEMP:A?\r\n": b"TEMP:A=25\r\n",
                  b"TEMP:B?\r\n": b"TEMP:B=31\r\n", b"TEMP:C?\r\n": b"TEMP:C=28\r\n",
                  b"TEMP:D?\r\n": b"TEMP:D=26\r\n",
                  b"USAGES\r\n": b"SYSTEM USAGE:3.7HR,LAM USAGE:A=0.1HR,LAM USAGE:B=0.1HR\r\n"}))
c = mod.CoolLEDDriver(port="COM_C"); ok, msg = c.connect()
check("pE-400 recognised from XMODEL", ok and c.model == "pE-400max" and c.channels == 4)
check("pE-400 commands end CR LF", c.shutter_open() and sent()[-1] == b"CSN\r\n")
check("pE-400 temperature (hottest channel) and hours", c.get_temperature() == 31.0 and c.get_hours() == 3.7)

# =============================================================================================== SUTTER MP-285 / MPC-200
# Sources: MP-285 System Reference Manual Rev 4.09 ch.8 ; MPC-200 External Control Quick Reference Rev 3.11b
def status_block(div, mul, xspeed=1000, ver=302):
    b = bytearray(33)
    struct.pack_into('<HHHH', b, 24, div, mul, xspeed, ver)
    b[32] = 13
    return bytes(b)


mp = {b"s\r": status_block(25, 4), b"a\r": b"\r", b"c\r": struct.pack('<iii', 1000, -2000, 3000) + b"\r"}
use_serial(table(mp))
m = mod.SutterMicromanipulatorDriver(port="COM_S")
ok, msg = m.connect()
check("mp285 connect: 's' then 'a' (absolute mode), 9600 baud", ok and sent()[:2] == [b"s\r", b"a\r"]
      and FakeSerial.instances[-1].baudrate == 9600)
check("mp285 STEP_DIV=25 STEP_MUL=4 -> 0.04 um/microstep", abs(m.um_per_ustep - 0.04) < 1e-12 and m.firmware == "3.02")
check("mp285 'c' reply decoded (signed LE int32) -> um", m.get_position() == (40.0, -80.0, 120.0))
tgt = b"m" + struct.pack('<iii', 2500, -2000, 3000) + b"\r"
use_serial(table({**mp, tgt: b"\r"}))
m = mod.SutterMicromanipulatorDriver(port="COM_S"); m.connect()
check("mp285 move X to 100 um keeps Y,Z: m + 3 x int32 + CR", m.move_absolute(100, None, None) and sent()[-1] == tgt)
tgt2 = b"m" + struct.pack('<iii', 1000 + 250, -2000, 3000 + 25) + b"\r"
use_serial(table({**mp, tgt2: b"\r"}))
m = mod.SutterMicromanipulatorDriver(port="COM_S"); m.connect()
check("mp285 relative move = read c, add, absolute m", m.move_relative(10, 0, 1) and sent()[-1] == tgt2)
# 285A: STEP_DIV == STEP_MUL == 400 -> 0.04
use_serial(table({**mp, b"s\r": status_block(400, 400)}))
m = mod.SutterMicromanipulatorDriver(port="COM_S"); m.connect()
check("mp285A STEP_MUL/10000 = 0.04", abs(m.um_per_ustep - 0.04) < 1e-12)
use_serial(table({**mp, b"s\r": status_block(7, 9)}))
check("mp285 unrecognised conversion -> connect fails", not mod.SutterMicromanipulatorDriver(port="COM_S").connect()[0])
# failed position read: nothing is sent, never treated as 0,0,0
use_serial(table({**mp, b"c\r": b"\x00\x01"}))
m = mod.SutterMicromanipulatorDriver(port="COM_S"); m.connect()
n = len(sent())
check("mp285 short 'c' reply -> None", m.get_position() is None)
check("mp285 failed read blocks relative move (no 'm' sent)", (not m.move_relative(10, 0, 0))
      and not any(w.startswith(b"m") for w in sent()[n:]) and "blocked" in m.last_error)
check("mp285 failed read blocks partial absolute move", (not m.move_absolute(5, None, None)) and not any(w.startswith(b"m") for w in sent()[n:]))
check("mp285 out-of-range target refused", not mod.SutterMicromanipulatorDriver.move_absolute(m, 1e6, 0, 0))
use_serial(table({}))
check("mp285 no reply -> connect fails", not mod.SutterMicromanipulatorDriver(port="COM_S").connect()[0])
use_serial(table({**mp, b"\x03": b"=\r"}))
m = mod.SutterMicromanipulatorDriver(port="COM_S"); m.connect()
check("mp285 ^C interrupt", m.stop() and sent()[-1] == b"\x03")
use_serial(table({**mp, b"V" + struct.pack('<H', 0x8000 + 500) + b"\r": b"\r"}))
m = mod.SutterMicromanipulatorDriver(port="COM_S"); m.connect()
check("mp285 V command: resolution bit 15 + velocity", m.set_velocity(500, fine=True) and sent()[-1] == b"V" + struct.pack('<H', 0x8000 + 500) + b"\r")

mpc = {b"K": bytes([1, 0x15, 0x03, 13]), b"C": bytes([1]) + struct.pack('<III', 16, 32, 48) + b"\r"}
use_serial(table(mpc))
m = mod.SutterMicromanipulatorDriver(port="COM_S", variant="MPC-200")
ok, msg = m.connect()
check("mpc200 connect: 'K' (no terminator), 128000 baud, fw 3.15", ok and sent()[0] == b"K"
      and FakeSerial.instances[-1].baudrate == 128000 and m.firmware == "3.15")
check("mpc200 'C' reply -> 16/32/48 usteps x 0.0625 um", m.get_position() == (1.0, 2.0, 3.0))
sdata = b"S" + bytes([0])
use_serial(table({**mpc, struct.pack('<III', 32, 32, 48): b"\r"}))
m = mod.SutterMicromanipulatorDriver(port="COM_S", variant="MPC-200"); m.connect()
check("mpc200 absolute move: 'S' + velocity byte, then 3 x uint32", m.move_absolute(2.0, None, None)
      and FakeSerial.instances[-1].written[-2:] == [b"S\x00", struct.pack('<III', 32, 32, 48)])
check("mpc200 negative target refused (unsigned range)", not m.move_absolute(-5, 0, 0))
use_serial(table({}))
check("mpc200 no reply -> connect fails", not mod.SutterMicromanipulatorDriver(port="COM_S", variant="MPC-200").connect()[0])

# Masterflex, Agrowtek, VSpin, Brooks, Marzhauser, Sutter and Ludl: rebuilt from published sources in round 2,
# their checks are in tests/test_hw2_auto.py.

# =============================================================================================== PyLabRobot: awaited calls
class FakeLH:
    """Records calls only when they are awaited, like a coroutine really run by the event loop."""
    setup_finished = True

    def __init__(self): self.calls = []
    async def aspirate(self, resources, vols, use_channels=None, **kw): self.calls.append(("aspirate", resources, vols, use_channels))
    async def dispense(self, resources, vols, use_channels=None, **kw): self.calls.append(("dispense", resources, vols, use_channels))
    async def pick_up_tips(self, tip_spots, use_channels=None, **kw): self.calls.append(("pick_up_tips", tip_spots, use_channels))
    async def drop_tips(self, tip_spots, use_channels=None, **kw): self.calls.append(("drop_tips", tip_spots, use_channels))
    async def stop(self): self.calls.append(("stop",))


h = mod.HamiltonDriver(simulate=True)
h.lh, h._runner, h.connected = FakeLH(), mod._AsyncRunner(), True
well, tip = object(), object()
check("hamilton aspirate awaits lh.aspirate([well],[vol], use_channels=[0])", h.aspirate(1, 50.0, well) and h.lh.calls[-1] == ("aspirate", [well], [50.0], [0]))
check("hamilton dispense awaited", h.dispense(2, 20.0, well) and h.lh.calls[-1] == ("dispense", [well], [20.0], [1]))
check("hamilton pick_up_tips / drop_tips awaited", h.pick_up_tips(1, tip) and h.drop_tips(1, tip) and [c[0] for c in h.lh.calls[-2:]] == ["pick_up_tips", "drop_tips"])
n = len(h.lh.calls)
check("hamilton text position 'A1' -> False with message, nothing sent", (not h.aspirate(1, 5, "A1")) and len(h.lh.calls) == n and "text" in h.last_error)
check("hamilton home / move_channel report not implemented (LiquidHandler has neither)", (not h.home()) and (not h.move_channel(1, None)) and "not" in h.last_error)


class RaisingLH(FakeLH):
    async def aspirate(self, *a, **k): raise RuntimeError("no tip")


h.lh = RaisingLH()
check("hamilton error inside the robot call -> False with its message", (not h.aspirate(1, 5, well)) and "no tip" in h.last_error)
h.disconnect()
check("hamilton disconnect clears state", not h.connected and h.lh is None)

t = mod.TecanDriver(simulate=True)
t.lh, t._runner, t.connected = FakeLH(), mod._AsyncRunner(), True
check("tecan aspirate awaited with a resource", t.aspirate(30.0, well) and t.lh.calls[-1] == ("aspirate", [well], [30.0], [0]))
check("tecan dispense awaited", t.dispense(30.0, well) and t.lh.calls[-1][0] == "dispense")
check("tecan text well -> False, nothing sent", (not t.aspirate(10.0, "A1")) and len(t.lh.calls) == 2)
check("tecan invented S/A/D/W/H commands are gone", (not t.wash()) and (not t.home()) and (not t.set_speed(5)) and t.execute_gemini_command("W") == "")
t.disconnect()

# real PyLabRobot, simulation backends (only if the library is importable)
plr_path = os.environ.get("PLR_PATH", "/tmp/molbio_plr")
if not mod.HAS_PYLABROBOT and os.path.isdir(plr_path):
    sys.path.insert(0, plr_path)
    import importlib
    import warnings
    warnings.simplefilter("ignore")
    mod2 = None
    try:
        import pylabrobot  # noqa: F401
        mod2 = load_suite("molecular_biology_unified_suite")
    except Exception as e:
        print("note: PyLabRobot source not importable here:", e)
else:
    mod2 = mod if mod.HAS_PYLABROBOT else None
if mod2 is not None and mod2.HAS_PYLABROBOT:
    hh = mod2.HamiltonDriver(simulate=True, model_name="Hamilton Microlab STARlet")
    ok, msg = hh.connect()
    check("real PyLabRobot: Hamilton simulation connects through lh.setup()", ok and hh.lh.setup_finished and "simulation" in msg)
    check("real PyLabRobot: setup() true only after lh.setup", hh.setup())
    hh.disconnect()
    check("real PyLabRobot: Hamilton disconnect awaits lh.stop()", not hh.connected)
    ok, msg = mod2.HamiltonDriver(simulate=False, model_name="").connect()
    check("hamilton real connect without a model is refused (deck must match the instrument)", (not ok) and "model" in msg)
    tt = mod2.TecanDriver(simulate=True)
    ok, msg = tt.connect()
    check("real PyLabRobot: Tecan simulation connects", ok and tt.lh.setup_finished)
    tt.disconnect()
    ok, msg = mod2.TecanDriver(simulate=False).connect()
    check("tecan real connect without EVO100/150/200 is refused", (not ok) and "EVO" in msg)
else:
    check("PyLabRobot source not available -> real-library checks skipped (set PLR_PATH)", True)

# =============================================================================================== Opentrons
class FakeResp:
    status_code = 200

    def json(self): return {"name": "OT2", "robot_model": "OT-2 Standard", "api_version": "8.0", "robot_serial": "OT2CEP1"}


# the real-robot HTTP driver is checked in tests/test_hw2_auto.py
if not mod.HAS_OPENTRONS:
    ok, msg = mod.OpentronsDriver(simulate=True).connect()
    check("opentrons simulate without the SDK -> False, not connected", (not ok))

# =============================================================================================== plugin handlers
import tkinter  # noqa: F401  (module imports it)
logs, statuses, warns = [], [], []
mod.messagebox.showwarning = lambda *a, **k: warns.append(a)
mod.messagebox.showerror = lambda *a, **k: warns.append(a)


class Immediate:
    def __init__(self, target=None, args=(), kwargs=None, daemon=None):
        self.t = target

    def start(self): self.t()


_RealThread = mod.threading.Thread


def _thread_factory(target=None, args=(), kwargs=None, daemon=None, name=None):
    if name:                                   # the PyLabRobot event-loop thread stays real
        return _RealThread(target=target, args=args, kwargs=kwargs or {}, daemon=daemon, name=name)
    return Immediate(target, args, kwargs, daemon)


mod.threading.Thread = _thread_factory


class Var:
    def __init__(self, v=""): self.v = v
    def get(self): return self.v
    def set(self, v): self.v = v


def make_plugin():
    pl = mod.MolecularBiologyUnifiedSuitePlugin.__new__(mod.MolecularBiologyUnifiedSuitePlugin)
    pl.measurements = []
    pl.ui_queue = types.SimpleNamespace(schedule=lambda f, *a, **k: f(*a, **k))
    pl._add_to_log = lambda m: logs.append(m)
    pl._update_status = lambda m, c=None: statuses.append(m)
    pl.protocol_name_var = Var("T")
    pl.tip_var = Var(True)
    pl.x_pos_var, pl.y_pos_var, pl.z_pos_var = Var("100"), Var("200"), Var("0")
    for n in ("asi_stage", "prior_stage", "marzhauser", "mmcore", "sutter_mp", "sutter_filter", "agilent_vspin",
              "masterflex", "agrowtek", "hamilton", "tecan", "opentrons", "cooled_led", "prior_filter", "ludl_filter"):
        setattr(pl, n, None)
    return pl


# jog is blocked when the position cannot be read (ASI, Prior, Micro-Manager, Märzhäuser)
use_serial(table(asi_replies))                 # no WHERE reply
pl = make_plugin()
pl.asi_stage = mod.ASIStageDriver(port="COM_X"); pl.asi_stage.connect()
pl.current_device, pl.device_type = pl.asi_stage, "asi"
pl._stage_jog('X', 100)
check("plugin jog (asi): unreadable position -> relative move blocked, no MOVREL written",
      not any(w.startswith(b"MOVREL") for w in sent()) and "blocked" in logs[-1] and pl.measurements[-1].success is False)
pl = make_plugin()
use_serial(table({**pr_replies}))
pl.prior_stage = mod.PriorStageDriver(port="COM_P"); pl.prior_stage.connect()
pl.current_device, pl.device_type = pl.prior_stage, "prior_stage"
pl._stage_jog('X', 100)
check("plugin jog (prior): unreadable position -> no GR / G sent", not any(w.startswith((b"GR", b"G,")) for w in sent()) and "blocked" in logs[-1])


class FakeMM:
    model = "mm"
    last_error = "no stage"
    def get_xy_position(self): return None
    def get_z_position(self): return None
    def set_xy_position(self, *a): raise AssertionError("moved after failed read")
    def set_z_position(self, *a): raise AssertionError("moved after failed read")


pl = make_plugin(); pl.mmcore = FakeMM(); pl.current_device, pl.device_type = pl.mmcore, "mmcore"
pl._stage_jog('Z', 10)
check("plugin jog (mmcore): read None -> blocked, no move", "blocked" in logs[-1])
pl = make_plugin()
use_serial(table({b"?version\r": b"TANGO\r", b"?det\r": b"3\r", b"?pos\r": b"garbage\r"}))
pl.marzhauser = mod.MarzhauserStageDriver(port="COM_M"); pl.marzhauser.connect()
pl.current_device, pl.device_type = pl.marzhauser, "marzhauser"
pl._stage_jog('X', 10)
check("plugin jog (marzhauser): unreadable position -> no move written", not any(w.startswith((b"!mo")) for w in sent()))

# jog with a good read goes through, relative via the controller (ASI MOVREL), success logged
use_serial(table({**asi_replies, b"WHERE X\r": b":A 0\r\n", b"WHERE Y\r": b":A 0\r\n", b"WHERE Z\r": b":A 0\r\n",
                  b"MOVREL X=1000.0\r": b":A\r\n"}))
pl = make_plugin()
pl.asi_stage = mod.ASIStageDriver(port="COM_X"); pl.asi_stage.connect()
pl.current_device, pl.device_type = pl.asi_stage, "asi"
pl._stage_jog('X', 100)
check("plugin jog (asi) with readable position sends MOVREL X=1000.0 and records success",
      sent().count(b"MOVREL X=1000.0\r") == 1 and pl.measurements[0].success is True)
# a failed move is logged as failed, not as success
use_serial(table({**asi_replies, b"WHERE X\r": b":A 0\r\n", b"WHERE Y\r": b":A 0\r\n", b"WHERE Z\r": b":A 0\r\n"}))
pl = make_plugin()
pl.asi_stage = mod.ASIStageDriver(port="COM_X"); pl.asi_stage.connect()
pl.current_device, pl.device_type = pl.asi_stage, "asi"
pl._stage_move_absolute()
check("plugin move_absolute: controller silent -> logged FAILED, row Success false", "FAILED" in logs[-1] and pl.measurements[-1].success is False)

# liquid handler: text positions fail, are not logged as success
h = mod.HamiltonDriver(simulate=True); h.lh, h._runner, h.connected = FakeLH(), mod._AsyncRunner(), True
pl = make_plugin(); pl.hamilton = h; pl.current_device, pl.device_type = h, "hamilton"
pl.volume_var, pl.source_var, pl.dest_var = Var("50"), Var("A1"), Var("B1")
pl._liquid_command('aspirate')
check("plugin liquid aspirate 'A1' on Hamilton: FAILED logged, nothing sent to lh", "FAILED" in logs[-1] and h.lh.calls == [] and pl.measurements[-1].success is False)
pl._quick_transfer(10)
check("plugin quick transfer does not dispense after a failed aspirate", h.lh.calls == [])
h.disconnect()

# protocol run sends nothing and says so
pl = make_plugin()
pl.sequence_listbox = types.SimpleNamespace(get=lambda a, b: ("step 1", "step 2"))
statuses.clear(); warns.clear()
pl._run_protocol()
check("protocol run: says NOT run, no 'Protocol complete'", statuses and "NOT run" in statuses[-1] and "complete" not in statuses[-1].lower())

# CoolLED through the plugin
use_serial(table({b"CSS?\r": cl_css, b"CSSBSF075\r": b"CSSAXF050BSF075CSF050\r\n"}))
pl = make_plugin(); pl.cooled_led = mod.CoolLEDDriver(port="COM_C"); pl.cooled_led.connect()
pl.current_device, pl.device_type = pl.cooled_led, "cooled"
pl.led_channel_var, pl.led_intensity_var = Var("2"), Var("75")
pl._imaging_set_led()
check("plugin LED set: confirmed by the device echo", pl.measurements[-1].success is True and sent()[-1] == b"CSSBSF075\r")

print("\n%d failed" % len(bad) if bad else "\nALL OK")
sys.exit(1 if bad else 0)
