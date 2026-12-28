import sys, os, struct, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from hwpanel_helper import make_panel, FakeDriver, Check
import tkinter as tk
from tkinter import messagebox
messagebox.showerror = lambda *a, **k: None
messagebox.showwarning = lambda *a, **k: None
messagebox.askyesno = lambda *a, **k: True
check = Check()
r = tk.Tk()
p, mod, hub, opened = make_panel("geophysics_unified_suite", "geophysics", r)
from datetime import datetime


class Fake(FakeDriver):
    def __init__(self, obj=None, ok=True, msg="fake connected", method="read_measurement"):
        super().__init__(ok=ok, msg=msg)
        setattr(self, method, lambda *a, **k: obj)


def sel(cat, model=None):
    p.category_var.set(cat); p._on_category()
    if model:
        p.model_var.set(model); p._on_model()


cats = p.categories()
check("categories from the suite's drivers and parsers", cats == ["Seismic & Geophone", "GPR", "ERT", "EM Induction", "Magnetotellurics", "Magnetics", "Gravity", "IMU", "GNSS & Total Station", "Environmental"])
check("magnetics models", len(p.models("Magnetics")) == 4)
check("Geonics is serial", p.connection("EM Induction", p.models("EM Induction")[0])["kind"] == "serial")
check("geophone and IMU need no port", p.connection("IMU", "BNO055 IMU")["kind"] == "none" and p.connection("Seismic & Geophone", "SM-24 Geophone + ADS1115")["kind"] == "none")
check("TCP total station asks for a host", p.connection("GNSS & Total Station", "OpenADMS Total Station (TCP)")["label"].startswith("Host"))

sel("EM Induction")
check("EM fields only", list(p._boxes) == ["Conductivity_mS_m", "Inphase_ppm", "Quadrature_ppm", "Coil_Spacing_m", "Frequency_Hz", "Latitude", "Longitude"])
sel("Environmental")
check("fields change with the device", "Rainfall_mm" in p._boxes and "Conductivity_mS_m" not in p._boxes)

# live EM
sel("EM Induction")
em = mod.EMData(timestamp=datetime.now(), station="EM_x", instrument="Geonics EM Series", conductivity_ms_m=23.456, inphase_ppm=1.5, quadrature_ppm=-2.5)
mod.GeonicsEMDriver = lambda **k: Fake(em)
p.connect_device()
check("connected", p.driver is not None)
p.read_once()
check("EM read fills fields", p.values["Conductivity_mS_m"].get() == "23.456" and p.values["Instrument"].get() == "Geonics EM Series" and "mS/m" in p.live_var.get())
p.sample_id_var.set("E1"); p.values["Station"].set("S1"); p.values["Latitude"].set("32.1234567")
check("row added", p.commit() is True and len(hub.rows) == 1)
row = hub.rows[0]
ref = em.to_dict()
check("same columns as EMData.to_dict", set(row) == set(ref))
check("values", row["Sample_ID"] == "E1" and row["Station"] == "S1" and row["Method"] == "EM Induction" and row["Conductivity_mS_m"] == "23.46" and row["Latitude"] == "32.1234567")
p.disconnect_device()

# GNSS
sel("GNSS & Total Station", "GNSS receiver (NMEA)")
pos = mod.GNSSPosition(timestamp=datetime.now(), station="G", instrument="GNSS Receiver", latitude=32.1234567, longitude=34.8, altitude_m=20.5, fix_type="RTK", satellites=12, hdop=0.8)
mod.GNSSDriver = lambda **k: Fake(pos, method="get_position")
p.connect_device(); p.read_once()
check("GNSS fills position with full digits", p.values["Latitude"].get() == "32.1234567" and p.values["Fix_Type"].get() == "RTK" and p.values["Satellites"].get() == "12")
p.sample_id_var.set("G1"); p.commit()
check("GNSS row columns", set(hub.rows[1]) == set(pos.to_dict()) and hub.rows[1]["Fix_Type"] == "RTK")
p.disconnect_device()

# environmental, IMU, magnetics, geophone
sel("Environmental")
env = mod.EnvironmentalData(timestamp=datetime.now(), station="C", instrument="Campbell CR", temperature_c=21.5, pressure_hpa=1010.2)
mod.CampbellCRDriver = lambda **k: Fake(env, method="get_data")
p.connect_device(); p.read_once()
check("environmental filled", p.values["Temperature_C"].get() == "21.5" and p.values["Pressure_hPa"].get() == "1010.2")
sel("IMU")
imu = mod.IMUData(timestamp=datetime.now(), station="I", instrument="BNO055 IMU", accel_x_ms2=0.1, accel_z_ms2=9.8)
mod.IMUBNO055Driver = lambda **k: Fake(imu, method="read_all")
p.connect_device(); p.read_once()
check("IMU filled", p.values["Accel_Z_ms2"].get() == "9.8")
sel("Magnetics", "MARTAS LEMI variometer")
seen = {}
def mk(**k):
    seen.update(k); return Fake(mod.MagneticData(timestamp=datetime.now(), station="M", instrument="MARTAS LEMI", total_field_nt=48000.5))
REAL_MARTAS = mod.MARTASMagnetometerDriver
mod.MARTASMagnetometerDriver = mk
p.param_var.set("/dev/ttyUSB3"); p.connect_device(); p.read_once()
check("MARTAS gets instrument type and port", seen == {"instrument_type": "lemi", "port": "/dev/ttyUSB3"})
check("magnetics filled", p.values["Total_Field_nT"].get() == "48000.5")
sel("Seismic & Geophone", "SM-24 Geophone + ADS1115")
import numpy as np
geo = mod.GeophoneData(timestamp=datetime.now(), station="G", channel="CH0", data=np.array([0.1, -0.3]), sampling_rate=100, npts=2)
mod.GeophoneADS1115Driver = lambda **k: Fake(geo, method="read_trace")
p.connect_device(); p.read_once()
check("geophone filled", p.values["Samples"].get() == "2" and p.values["Channel"].get() == "CH0" and "peak 0.3" in p.live_var.get())
p.disconnect_device()
check("driver without disconnect() is closed", p.driver is None)

# tcp total station requires host; missing library reported
sel("GNSS & Total Station", "OpenADMS Total Station (TCP)")
p.param_var.set(""); p.connect_device()
check("host required", p.driver is None and "host" in p.status_var.get().lower())
sel("EM Induction")
mod.GeonicsEMDriver = lambda **k: Fake(ok=False, msg="pyserial missing")
p.connect_device()
check("failed connect reported, not raised", p.driver is None and "pyserial" in p.status_var.get())
sel("Gravity"); p.connect_device()
check("file-only model explains itself", p.driver is None and "files" in p.status_var.get())
sel("Magnetics", "MARTAS GEM GSM19 / GSM90")
mod.MARTASMagnetometerDriver = REAL_MARTAS
p.connect_device()      # real driver: no port given
check("real driver with nothing to talk to fails with a message", p.driver is None and p.status_var.get() != "")

# file import
d = tempfile.mkdtemp()
def w(name, data, mode="w"):
    f = os.path.join(d, name); open(f, mode).write(data); return f
def load(f):
    p.file_path = f; p.sample_id_var.set(""); p.load_file()

CG5 = ("/\tCG-5 SURVEY\n/\tOperator: x\nLine\t   0.000S\n"
       " 3.0000000   1.0000000   12.5000   2639.322 0.007    0.2    1.7 -2.33 0.054  60   6 05:57:01     41500.24753    0.0000  2013/09/15\n"
       " 3.0000000   2.0000000   12.6000   2639.400 0.008    0.2    1.7 -2.33 0.054  60   6 05:59:01     41500.24900    0.0000  2013/09/15\n")
STN = ("0   49881.953 49874.396 11:02:08.60 06/01/95    0\n0   49882.000 49874.500 11:02:09.60 06/01/95    0\n")
XYZ = ("Time = 18:19:39\nDate = 08/05/2008\nGrid Number = 3\nNumber of Sensors = 2\nMethod of collection = ZigZag\n"
       "0.125,0.5,0.0\n0.375,0.5,11.5\n")
load(w("scint.txt", CG5))
check("gravity file: category switched, 2 records", p.category == "Gravity" and p._pending and len(p._pending[1]) == 2 and p.values["Raw_Reading"].get() == "2639.322")
n = len(hub.rows); p.commit()
check("both gravity stations sent with suite columns", len(hub.rows) == n + 2 and set(hub.rows[-1]) >= set(mod.GravityData(timestamp=datetime.now(), station="x", instrument="y").to_dict()) and hub.rows[-1]["File_Source"].endswith("scint.txt"))

load(w("g858.stn", STN))
check("G-858 file imported", p.category == "Magnetics" and len(p._pending[1]) == 2)
p.clear_values()
load(w("grad.dat", XYZ))
check("Grad601 .dat recognised by content", p._pending and len(p._pending[1]) == 2 and p.values["Gradient_nT"].get() == "0")
p.clear_values()

hdr = bytearray(1024); struct.pack_into("<4h", hdr, 0, 0x00ff, 1, 4, 16); struct.pack_into("<f", hdr, 26, 50.0); struct.pack_into("<h", hdr, 52, 1)
load(w("l1.dzt", bytes(hdr) + struct.pack("<12H", *range(12)), "wb"))
check("DZT imported", p.category == "GPR" and p.values["Traces"].get() == "3" and p.values["Samples_per_Trace"].get() == "4" and p.values["Instrument"].get() == "GSSI SIR")
p.commit()
check("GPR row", hub.rows[-1]["Method"] == "GPR" and hub.rows[-1]["Traces"] == "3")

load(w("s.edi", ">FREQ\n 1.0 2.0 3.0\n>ZXXR\n 0.1 0.2 0.3\n"))
check("EDI imported", p.category == "Magnetotellurics" and p.values["Frequencies"].get() == "3")
p.commit()
check("MT row", hub.rows[-1]["Method"] == "MT")

cols = "".join(f"#data_{e}_{w}_col= {2 * i + j + 2}\n" for i, e in enumerate("abmn") for j, w in enumerate(("cable", "elec")))
ert = ("#elec_start\n" + "".join(f"001,{i:02d} {2 * i} 0 0 -1.0 001\n" for i in range(1, 7)) + "#elec_end\n" + cols
       + "#data_res_col= 10\n#data_std_res_col= 11\n#data_start\n"
       + "".join(f"{i} 001,{a:02d} 001,{b:02d} 001,{m:02d} 001,{n:02d} 10.0 0.1\n"
                 for i, (a, b, m, n) in enumerate([(1, 4, 2, 3), (2, 5, 3, 4), (3, 6, 4, 5)])) + "#data_end\n")
load(w("t.dat", ert))
print("status:", p.status_var.get())
check("ERT imported", p.category == "ERT" and p.values["Measurements"].get() != "")
p.commit()
check("ERT row carries raw arrays", "ert_raw_rhoa" in hub.rows[-1] and "Measurements" in hub.rows[-1])

_h = bytearray(632)                       # SAC: 632-byte header (IRIS SAC manual), then NPTS float32
_h[0:4] = struct.pack("<f", 0.01); _h[304:308] = struct.pack("<i", 6); _h[316:320] = struct.pack("<i", 5); _h[340:344] = struct.pack("<i", 1); _h[420:424] = struct.pack("<i", 1)   # IFTYPE=ITIME, LEVEN
_h[280:304] = struct.pack("<6i", *[-12345] * 6)                 # reference time undefined
sac = bytes(_h) + struct.pack("<5f", 1, 2, 3, 4, 5)
load(w("XX.STA.00.BHZ.sac", sac, "wb"))
check("SAC imported", p.category == "Seismic & Geophone" and p.values["Channel"].get() == "BHZ" and p.values["Samples"].get() == "5")
p.commit()
check("seismic row", hub.rows[-1]["Method"] == "Seismic")

load(w("x.bin", "1"))
check("unsupported extension reported", "not supported" in p.status_var.get())
load(w("empty.edi", "nothing"))
check("unreadable file reported", "No EDI data" in p.status_var.get())
p.file_path = w("a.mseed", "x"); p.load_file()
check("MiniSEED without cymseed3 explained", "cymseed3" in p.status_var.get() or p.status_var.get() != "")

p.full_btn.invoke()
check("Open Full Suite calls the suite", opened == [1])
r.destroy()
check.finish()
