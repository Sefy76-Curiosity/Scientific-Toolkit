# server_mode.py - Server Mode: use the toolkit's Data Table from a web browser

PLUGIN_INFO = {
    "id": "server_mode",
    "name": "Server Mode (Web Access)",
    "field": "General",
    "category": "console",
    "icon": "🌐",
    "version": "2.1.0",
    "description": "Start a small web server: use the Data Table from any browser, and collect field data on a phone or tablet "
                   "(works offline, sends records and photos back when connected). Local, network or ngrok tunnel. "
                   "A password is always required.",
    "requires": ["fastapi", "uvicorn", "pyngrok", "segno"]
}

import asyncio
import csv
import gc
import io
import json
import os
import concurrent.futures
import hashlib
import queue
import re
import secrets
import socket
import shutil
import stat
import urllib.request
import urllib.parse
import tarfile
import platform
import subprocess
import sys
import tempfile
import threading
import types
import time
import webbrowser
from pathlib import Path
import tkinter as tk
from tkinter import ttk, messagebox

import uvicorn
from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.responses import HTMLResponse, Response

try:
    import segno                       # only for the QR code in the window
except ImportError:
    segno = None

try:
    from pyngrok import ngrok
    HAS_NGROK = True
except ImportError:
    HAS_NGROK = False

TOKEN_LIFETIME_S = 3600          # a login lasts one hour
MAX_FAILS, FAIL_WINDOW_S = 5, 60  # 5 wrong passwords per minute and address, then wait
MAX_PAGE = 500
URL_HINT = "Press 'Start server' to get the address"
MAX_IMPORT_BYTES = 50 * 1024 * 1024


def lan_ip():
    """This computer's address on the local network (not 127.0.x.x), or 127.0.0.1 when it has none."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("10.255.255.255", 1))          # no packet is sent; the OS just picks the outgoing interface
        return s.getsockname()[0]
    except Exception:
        return "127.0.0.1"
    finally:
        s.close()


NGROK_SIGNUP_URL = "https://dashboard.ngrok.com/signup"
NGROK_TOKEN_URL = "https://dashboard.ngrok.com/get-started/your-authtoken"
NGROK_DOMAINS_URL = "https://dashboard.ngrok.com/domains"
DOMAIN_RE = re.compile(r"^(?=.{4,100}$)[a-z0-9]([a-z0-9-]*[a-z0-9])?(\.[a-z0-9]([a-z0-9-]*[a-z0-9])?)*\.(ngrok-free\.(app|dev)|ngrok\.(app|dev|io))$")


def clean_domain(text):
    """The fixed ngrok address the person typed, as a bare host name; '' for none, None when it is not an ngrok address."""
    t = (text or "").strip().lower()
    for pre in ("https://", "http://"):
        if t.startswith(pre):
            t = t[len(pre):]
    t = t.split("/")[0].strip()
    if not t:
        return ""
    return t if DOMAIN_RE.match(t) else None


def ngrok_config_paths():
    """Places where an ngrok account token may already be saved on this computer."""
    paths = []
    try:
        from pyngrok import conf
        paths.append(Path(conf.get_default().config_path))
    except Exception:
        pass
    home = Path.home()
    paths += [home / ".config" / "ngrok" / "ngrok.yml", home / "Library" / "Application Support" / "ngrok" / "ngrok.yml",
              home / ".ngrok2" / "ngrok.yml"]
    if os.environ.get("LOCALAPPDATA"):
        paths.append(Path(os.environ["LOCALAPPDATA"]) / "ngrok" / "ngrok.yml")
    return paths


def ngrok_token_saved():
    """True when ngrok already has an account token here (config file or NGROK_AUTHTOKEN)."""
    if os.environ.get("NGROK_AUTHTOKEN", "").strip():
        return True
    for f in ngrok_config_paths():
        try:
            if re.search(r"^\s*authtoken\s*:\s*\S+", f.read_text(encoding="utf-8", errors="ignore"), re.M):
                return True
        except OSError:
            pass
    return False


def ngrok_friendly_error(err):
    err = str(err)
    if "ERR_NGROK_4018" in err or "authentication failed" in err.lower() or "authtoken" in err.lower():
        return ("ngrok did not accept the account token (or none was given).\n\n"
                "ngrok needs a free account:\n1. Create the account (link in the Server Mode window)\n"
                "2. Copy your authtoken from the ngrok dashboard\n3. Paste it in the 'ngrok authtoken' box and press Start tunnel")
    if "ERR_NGROK_320" in err or "ERR_NGROK_314" in err or ("domain" in err.lower() and ("not found" in err.lower() or "reserved" in err.lower() or "not allowed" in err.lower())):
        return ("ngrok does not know that fixed address for this account.\n\n"
                "Copy it exactly from dashboard.ngrok.com/domains (the one shown there for your account), and make sure the authtoken "
                "belongs to the same account. Or clear the 'Fixed address' box to use a temporary address.")
    if "schemes" in err or "invalid endpoint configuration" in err:
        return ("The ngrok program on this computer is older than the tunnel library expects.\n\n"
                "Update it, then press Start tunnel again:\n   pip install --upgrade pyngrok\n"
                "and delete the old ngrok program so a current one is downloaded (ngrok.exe or ngrok, in the 'bin' folder of the pyngrok package, or ~/.ngrok2 / ~/.config/ngrok).")
    return "Could not start the tunnel:\n\n" + err.strip()[:500]


CF_RE = re.compile(r"https://[a-z0-9-]+\.trycloudflare\.com")
CF_BASE = "https://github.com/cloudflare/cloudflared/releases/latest/download/"


def cloudflared_asset():
    """File name of the official cloudflared download for this computer, or None."""
    m = platform.machine().lower()
    arch = "arm64" if m in ("arm64", "aarch64") else "arm" if m.startswith("arm") else "amd64" if m in ("x86_64", "amd64") else None
    if arch is None:
        return None
    if sys.platform.startswith("win"):
        return "cloudflared-windows-amd64.exe" if arch == "amd64" else None
    if sys.platform == "darwin":
        return f"cloudflared-darwin-{arch}.tgz" if arch in ("amd64", "arm64") else None
    return f"cloudflared-linux-{arch}"


def candidate_ips():
    """Every network address of this computer a phone might have to use (the first is the one the window shows)."""
    ips = [lan_ip()]
    try:
        ips += socket.gethostbyname_ex(socket.gethostname())[2]
    except OSError:
        pass
    if shutil.which("ip"):
        try:
            out = subprocess.run(["ip", "-4", "-o", "addr", "show"], capture_output=True, text=True, timeout=3).stdout
            ips += re.findall(r"inet (\d+\.\d+\.\d+\.\d+)", out)
        except Exception:
            pass
    seen = []
    for ip in ips:
        if ip and not ip.startswith(("127.", "169.254.")) and ip not in seen:
            seen.append(ip)
    return seen


def firewall_help(port):
    """What to do about a firewall that blocks the phone, for this operating system."""
    if sys.platform.startswith("win"):
        return ("Windows: when Windows Defender Firewall asks whether to allow Python, tick 'Private networks' and Allow.\n"
                "If you pressed Cancel earlier: Windows Security > Firewall > Allow an app, and allow Python on Private.")
    if sys.platform == "darwin":
        return ("Mac: when macOS asks 'Do you want the application Python to accept incoming network connections?', press Allow.\n"
                "Otherwise: System Settings > Network > Firewall > Options, and allow Python.")
    lines = []
    if shutil.which("ufw"):
        lines.append(f"This computer has ufw. In a terminal:   sudo ufw allow {port}/tcp")
    if shutil.which("firewall-cmd"):
        lines.append(f"This computer has firewalld. In a terminal:   sudo firewall-cmd --add-port={port}/tcp\n"
                     "(that lasts until the next restart; add --permanent to keep it)")
    if not lines:
        lines.append(f"If a firewall is on, it must allow TCP port {port} (for example: sudo iptables -I INPUT -p tcp --dport {port} -j ACCEPT).")
    return "\n".join(lines)


def port_is_free(port, host="127.0.0.1"):
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        if os.name == "posix":                      # a port just released is usable again (as the server itself does)
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        s.bind((host, port))
        return True
    except OSError:
        return False
    finally:
        s.close()


def next_free_port(start):
    for p in range(start, start + 50):
        if port_is_free(p, "0.0.0.0"):
            return p
    return None


INDEX_HTML = r"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<meta name="theme-color" content="#2b2b2b">
<link rel="manifest" href="/manifest.webmanifest">
<link rel="icon" href="/icon-192.png">
<link rel="apple-touch-icon" href="/icon-192.png">
<title>Scientific Toolkit</title>
<style>
*{box-sizing:border-box}
html{color-scheme:dark}
:root{--bg:#222;--panel:#2d2d2d;--bar:#3a3a3a;--line:#4a4a4a;--text:#e9ecef;--muted:#a3abb3;--pri:#375a7f;--pri2:#4a7ab0;--bad:#e74c3c;--ok:#00bc8c;--warn:#f39c12}
html,body{height:100%}
body{font:15px system-ui,sans-serif;margin:0;background:var(--bg);color:var(--text);display:flex;flex-direction:column;-webkit-text-size-adjust:100%}
header{display:flex;gap:8px;align-items:center;padding:6px 10px;padding-top:max(6px,env(safe-area-inset-top));background:#2b2b2b;border-bottom:1px solid var(--line)}
header img{width:24px;height:24px;border-radius:5px}
header h1{font-size:16px;margin:0;flex:1;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
button,select,input,textarea,.btn{font:inherit;color:var(--text);background:var(--bar);border:1px solid var(--line);border-radius:6px;padding:7px 11px;min-height:40px}
button,.btn{cursor:pointer;display:inline-flex;align-items:center;justify-content:center;gap:6px}
button:hover,.btn:hover{background:#4a4a4a}
button:active,.btn:active{background:#555}
button:disabled{opacity:.45;cursor:default}
button.primary{background:var(--pri);border-color:var(--pri2);font-weight:600}
button.primary:hover{background:var(--pri2)}
input,textarea,select{width:100%}
input[type=checkbox]{width:auto;min-height:0;padding:0}
textarea{resize:vertical}
.pill{font-size:12px;padding:2px 9px;border-radius:99px;border:1px solid var(--line);white-space:nowrap}
.pill.ok{color:var(--ok);border-color:#0a7a5c}.pill.warn{color:var(--warn);border-color:#8a5d0a}
#panes{--l:minmax(230px,300px);--r:minmax(230px,320px);flex:1;min-height:0;display:grid;gap:4px;padding:4px;grid-template-columns:var(--l) minmax(0,1fr) var(--r);transition:grid-template-columns .2s}
.pane{background:var(--panel);border:1px solid var(--line);border-radius:6px;min-height:0;min-width:0;display:flex;flex-direction:column;overflow:hidden}
.pane>.scroll{overflow:auto;flex:1;min-height:0;padding:8px}
.title{padding:7px 10px;background:var(--bar);font-weight:600;border-bottom:1px solid var(--line)}
.sec>.bar{width:100%;justify-content:flex-start;border-radius:0;border-width:0 0 1px 0;background:var(--bar);font-weight:600}
.sec>.bar::after{content:"\25B8";margin-left:auto;color:var(--muted)}
.sec.open>.bar::after{content:"\25BE"}
.sec .body{padding:8px;border-bottom:1px solid var(--line)}
.sec .body[hidden]{display:none}
.row{display:flex;gap:6px;align-items:center;flex-wrap:wrap;margin:6px 0}
.row>input,.row>select{flex:1;min-width:110px;width:auto}
.stack>*{width:100%;margin-bottom:6px}
.grid{display:grid;grid-template-columns:1fr;gap:8px}
.fld label{display:flex;justify-content:space-between;align-items:center;font-size:12px;color:var(--muted);margin-bottom:2px}
.fld .x{min-height:22px;padding:0 7px;font-size:15px;line-height:1}
.chk{display:flex;gap:8px;align-items:center;margin:6px 0;font-size:13px}
.small{font-size:12px;color:var(--muted)}
.msg{min-height:1.2em;margin:4px 0;color:var(--ok);font-size:13px;overflow-wrap:anywhere}.msg.bad{color:var(--bad)}
.savebar{position:sticky;bottom:0;background:var(--panel);padding:6px 0;margin:0}
#thumbs{display:flex;gap:6px;flex-wrap:wrap}
#thumbs div{position:relative}#thumbs img{height:70px;border-radius:6px;display:block}
#thumbs button{position:absolute;top:2px;right:2px;min-height:22px;padding:0 7px}
.item{display:flex;gap:8px;align-items:center;padding:7px;border:1px solid var(--line);border-radius:6px;margin-bottom:6px;background:#262626}
.item .t{flex:1;min-width:0;overflow-wrap:anywhere}
.item button{min-height:40px}
.tools{display:flex;gap:6px;align-items:center;padding:6px 8px;border-bottom:1px solid var(--line);flex-wrap:wrap}
.tools input{flex:1;min-width:80px;width:auto}.tools button{white-space:nowrap}
.tablewrap{overflow:auto;flex:1;min-height:0}
table{border-collapse:collapse;width:max-content;min-width:100%}
th,td{border-bottom:1px solid #3a3a3a;padding:0 9px;height:34px;box-sizing:border-box;text-align:left;white-space:nowrap}
.tablewrap{overflow-x:scroll;overflow-y:auto}
.note{height:26px;padding:4px 10px;overflow:hidden;white-space:nowrap;text-overflow:ellipsis;margin:0;display:block}
#st-cls{display:flex;gap:4px;align-items:center;flex-wrap:wrap}#st-cls .chip{font-size:11px}
th{position:sticky;top:0;background:var(--bar);cursor:pointer;user-select:none;z-index:1}
tbody tr{cursor:pointer}tbody tr:hover td,tbody tr.hov td{filter:brightness(1.25)}tbody tr.sel{background:#2e4258}tbody tr.sel td{box-shadow:inset 0 2px #7db3ff,inset 0 -2px #7db3ff}
.pager{display:flex;gap:8px;align-items:center;padding:6px 8px;border-top:1px solid var(--line)}
.pager button{min-height:40px;min-width:48px}
.chip{display:inline-block;padding:1px 8px;border-radius:99px;font-size:12px;color:#fff}
.seg{display:flex}.seg button{flex:1 1 auto;border-radius:0}.seg button:first-child{border-radius:6px 0 0 6px}.seg button:last-child{border-radius:0 6px 6px 0}
.seg{flex:1}.seg button{padding:7px 6px;white-space:nowrap}.seg button.on{background:#444;box-shadow:inset 0 -3px var(--pri2)}.seg button.run{background:var(--pri);border-color:var(--pri2);font-weight:600}
footer{display:flex;gap:14px;align-items:center;padding:4px 10px;background:#2b2b2b;border-top:1px solid var(--line);font-size:12px;color:var(--muted);flex-wrap:wrap}
nav{display:none;background:#2b2b2b;border-top:1px solid var(--line);padding-bottom:env(safe-area-inset-bottom)}
nav button{flex:1;border:0;border-radius:0;background:transparent;min-height:52px;font-size:14px}
nav button.on{color:#7db3ff;box-shadow:inset 0 3px #7db3ff}
nav b{background:var(--pri2);border-radius:99px;padding:0 7px;font-size:12px;color:#fff}
.overlay{position:fixed;inset:0;background:rgba(0,0,0,.7);display:flex;align-items:center;justify-content:center;z-index:10;padding:14px}
.overlay[hidden]{display:none}
.card{width:100%;max-width:360px;padding:18px;background:var(--panel);border:1px solid var(--line);border-radius:10px;max-height:92vh;overflow:auto}
.card.wide{max-width:760px}
.dhead{display:flex;align-items:center;gap:10px;margin-bottom:10px}.dhead h3{margin:0;flex:1;font-size:19px;overflow-wrap:anywhere}
.dhead button{min-height:40px;min-width:40px;font-size:20px;line-height:1;padding:0}
.dcls{background:#262626;border:1px solid var(--line);border-radius:8px;padding:10px;margin-bottom:12px}
.dcls h4{margin:0 0 8px;font-size:12px;letter-spacing:.06em;text-transform:uppercase;color:var(--muted);font-weight:600}
.dbest{display:flex;gap:10px;align-items:center;flex-wrap:wrap}.dbest .chip{font-size:15px;padding:4px 12px}
.filelink{margin:4px 0}.filelink button{max-width:100%;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.drow{display:flex;flex-wrap:wrap;gap:4px 8px;align-items:center;padding:5px 0;border-top:1px solid #333;font-size:13px}.drow .s{flex:1 1 220px;min-width:0;overflow-wrap:break-word;color:var(--muted)}.drow .small{margin-left:auto}
.dcls details{margin-top:8px}.dcls summary{cursor:pointer;color:var(--muted);font-size:13px;padding:4px 0}
.photos{display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:10px;margin-bottom:12px}
.photos figure{margin:0;background:#262626;border:1px solid var(--line);border-radius:8px;overflow:hidden}
.photos img{width:100%;display:block;max-height:300px;object-fit:contain;background:#1b1b1b}
.photos figcaption{padding:4px 8px;font-size:12px;color:var(--muted)}
.dgrid{display:grid;grid-template-columns:repeat(auto-fill,minmax(180px,1fr));gap:8px}
.dgrid>div{background:#262626;border:1px solid #363636;border-radius:6px;padding:6px 9px;min-width:0}
.dgrid>div.long{grid-column:1/-1}
.dgrid input,.dgrid textarea{width:100%;box-sizing:border-box;margin-top:2px}.dgrid textarea{min-height:70px;resize:vertical}
.dgrid>div.lock span{color:var(--muted)}.dgrid>div.chg{border-color:var(--pri2)}
[hidden]{display:none!important}
.dfoot{display:flex;gap:8px;align-items:center;flex-wrap:wrap;position:sticky;bottom:-18px;background:var(--panel);padding:10px 0 2px;margin-top:10px}
.dwarn{background:#4a3b12;border:1px solid #8a6d1c;border-radius:6px;padding:7px 10px;margin-bottom:10px;font-size:13px}
.toast{position:fixed;left:50%;bottom:54px;transform:translateX(-50%);background:#33445a;border:1px solid #4d6584;border-radius:8px;padding:9px 14px;z-index:20;max-width:92vw;font-size:14px;box-shadow:0 4px 18px #0008}
.cfl{border:1px solid var(--line);border-radius:8px;padding:8px;margin-bottom:8px;background:#262626}.cfl b{display:block;margin-bottom:6px}
.cfl .opts{display:grid;grid-template-columns:1fr 1fr;gap:8px}.cfl button{text-align:left;white-space:normal;overflow-wrap:anywhere;min-height:44px}
.cfl button.on{outline:2px solid var(--pri2);background:#2e4258}.cfl small{display:block;color:var(--muted)}
.dgrid small{display:block;color:var(--muted);font-size:11px;margin-bottom:1px}.dgrid span{overflow-wrap:anywhere}
#av{flex:1;min-height:0;overflow:auto;padding:8px;display:flex;flex-direction:column;gap:8px}
#avchips{display:flex;flex-wrap:wrap;gap:6px}#avchips button{min-height:36px}#avchips button.on{background:#444;box-shadow:inset 0 -3px var(--pri2)}
.tlr pre{white-space:pre-wrap;overflow-wrap:anywhere;background:#262626;border:1px solid var(--line);border-radius:6px;padding:8px;font-size:12px;margin:6px 0}
.tlr .tw{overflow:auto;max-height:65vh;border:1px solid var(--line);border-radius:6px;margin:6px 0}.tlr table{border-collapse:collapse;font-size:12px;width:100%}
.tlr th,.tlr td{padding:4px 8px;border-bottom:1px solid #333;text-align:left;white-space:nowrap}.tlr th{position:sticky;top:0;background:#2a2a2a}
.mx{display:flex;flex-direction:column;gap:8px}.mx .mxd{width:100%;min-width:0;display:flex;flex-direction:column;gap:6px}
.mx .mxp{width:100%;min-width:0;max-height:40vh;overflow:auto}.mxbar{display:flex;gap:6px;flex-wrap:wrap;align-items:center}
.mxs{overflow:auto;background:#fff;border-radius:6px;max-height:70vh;min-height:200px}.mxs svg{display:block;margin:0 auto}.mxs g.nd{cursor:pointer}
.tlp{display:flex;flex-wrap:wrap;gap:8px;align-items:end}.tlp .fld{flex:1 1 140px;min-width:0}.tlp select{width:100%}
#p-center.an>:not(.title):not(#av){display:none}
.cv{margin:-8px 0 -8px auto;display:flex}.cv button{min-height:28px;padding:0 10px;font-size:13px;border-radius:0}.cv button:first-child{border-radius:6px 0 0 6px}.cv button:last-child{border-radius:0 6px 6px 0}.cv button.on{background:#444;box-shadow:inset 0 -3px var(--pri2)}
.hwf{border-bottom:1px solid var(--line)}.hwf>summary{cursor:pointer;padding:9px 4px;font-weight:600;min-height:40px;display:flex;align-items:center;gap:6px}
.hwd{display:block;width:100%;text-align:left;margin:0 0 6px;white-space:normal;overflow-wrap:anywhere;min-height:44px}.hwd small{display:block;color:var(--muted);font-weight:400;margin-top:2px}
#hwb ol{padding-left:22px;margin:6px 0}#hwb li{margin:4px 0}#hwb details summary{cursor:pointer;color:var(--muted);padding:4px 0}
.hwlive{background:#262626;border:1px solid var(--line);border-radius:6px;padding:8px 10px;margin:8px 0;overflow-wrap:anywhere;font-variant-numeric:tabular-nums}
.hwrow{display:flex;flex-wrap:wrap;gap:6px 8px;align-items:center;padding:6px 0;border-top:1px solid #333}.hwrow .hwval{flex:1 1 150px;min-width:0;display:flex;flex-direction:column;overflow-wrap:anywhere}.hwrow select{flex:1 1 140px;width:auto}
.hwvid{width:100%;max-height:50vh;background:#000;border-radius:6px;margin-top:8px}.hwvid:not([srcObject]){min-height:0}
/* the phone layout is a class, so the person can switch it with the button in the header (the script sets it) */
html.ph #panes{grid-template-columns:1fr}
html.ph .pane{display:none}html.ph .pane.on{display:flex}
html.ph nav{display:flex}
html.ph footer{padding:3px 10px}
html.ph #st-cls{display:none}          /* the long result summary is for bigger screens: the list shows each row's result */
.iconbtn{min-height:40px;min-width:40px;padding:2px 8px;font-size:18px;line-height:1}
@media(min-width:760px){.tools{flex-wrap:nowrap}.tools input{min-width:60px}.tools button{padding:7px 8px;white-space:nowrap}}
@media(min-width:760px) and (max-width:1050px){#tot{display:none}#panes{--l:minmax(210px,250px);--r:minmax(210px,250px)}}
/* a touch screen (phone in desktop view, tablet): the table is the part used most, so the two side panels take only what their buttons need */
/* a side panel can be folded to a thin rail, so the table gets the room; the choice is remembered */
.title{display:flex;align-items:center;gap:6px}.title span{flex:1;min-width:0}
.fold{min-height:28px;min-width:28px;padding:0 6px;line-height:1;font-size:16px;margin:-8px 0}
html.ph .fold{display:none}
html:not(.ph) #panes.fl{--l:40px}html:not(.ph) #panes.fr{--r:40px}
html:not(.ph) #panes.fl #p-left>:not(.title),html:not(.ph) #panes.fr #p-right>:not(.title){display:none}
html:not(.ph) #panes.fl #p-left>.title,html:not(.ph) #panes.fr #p-right>.title{flex-direction:column;padding:6px 0;border-bottom:0;height:100%}
html:not(.ph) #panes.fl #p-left>.title span,html:not(.ph) #panes.fr #p-right>.title span{flex:0 0 auto;writing-mode:vertical-rl;margin-top:6px;color:var(--muted)}
@media(pointer:coarse) and (min-width:760px){#panes{--l:minmax(212px,225px);--r:minmax(236px,250px)}}
@media(max-height:520px) and (orientation:landscape){     /* a phone on its side: give the rows the room */
 header{padding-top:2px;padding-bottom:2px}header img{height:22px;width:22px}header h1{font-size:15px}
 button,select,input,textarea,.btn,.tools button,.pager button{min-height:30px;padding:3px 9px}.item button{min-height:30px}
 .title{padding:3px 10px;font-size:13px}
 .note{height:14px;padding:0 10px;font-size:11px;line-height:14px}
 th,td{height:28px}
 footer{padding:1px 10px;font-size:11px}#st-cls{display:none}
}
</style></head><body>
<header><img src="/icon-192.png" alt=""><h1>Scientific Toolkit</h1><button id="view" class="iconbtn" aria-label="Switch between phone and desktop view"></button><span id="net" class="pill"></span><button id="acct">Sign in</button></header>
<div id="panes">
 <section class="pane on" id="p-left">
  <div class="title"><button type="button" class="fold" id="foldl" aria-label="Fold the Add data panel"></button><span>Add data</span></div>
  <div class="scroll" style="padding:0">
   <div class="sec" data-sec="import"><button class="bar">&#128194; Data Import</button><div class="body" hidden>
    <div class="stack">
     <label class="btn">Import files&hellip;<input id="file" type="file" multiple hidden></label>
     <button id="csv">Download the table as CSV</button>
     <button id="offsave">Update the copy on this device now</button></div>
    <div id="result" class="msg"></div>
    <p class="small">Import any file the Toolkit can read (CSV, Excel, ODS, JSON, XML, GPX, text, ...). Without a connection the file waits on this device and is imported when you send. The device copy of the table updates itself while you are online and lets you look at and edit it without a connection; signing out deletes it.</p></div></div>
   <div class="sec open" data-sec="manual"><button class="bar">&#9999;&#65039; Manual Entry</button><div class="body">
    <div class="row"><button id="loc">&#128205; Use my location</button><span id="locmsg" class="small"></span></div>
    <div id="form" class="grid"></div>
    <div class="row"><input id="newf" placeholder="New field name" maxlength="60" autocapitalize="off"><button id="addf">Add field</button></div>
    <div class="row"><button id="tcols">Use the table's columns</button></div>
    <div class="row">
     <label class="btn">&#128247; Take photo<input id="cam" type="file" accept="image/*" capture="environment" hidden></label>
     <label class="btn">Choose photos<input id="gal" type="file" accept="image/*" multiple hidden></label></div>
    <div id="thumbs"></div>
    <div class="row"><label class="btn">&#128206; Attach files<input id="attf" type="file" multiple hidden></label></div>
    <div id="atts" class="small"></div>
    <label class="chk"><input type="checkbox" id="keep"> Keep the values for the next record (Sample_ID counts up)</label>
    <div id="smsg" class="msg"></div>
    <div class="row savebar"><button id="save" class="primary" style="flex:1">&#10133; Save record</button><button id="clear">Clear</button></div>
    <p id="offl" class="small"></p><button id="install" hidden>Install this app</button><p id="inmsg" class="small"></p></div></div>
   <div class="sec" data-sec="hardware"><button class="bar">&#128268; Hardware</button><div class="body" hidden>
    <div id="hwtree"></div></div></div>
   <div class="sec" data-sec="tools" id="toolsec" hidden><button class="bar">&#129514; Analysis</button><div class="body" hidden>
    <div id="toollist"></div></div></div>
   <div class="sec" data-sec="queue"><button class="bar">&#128229; Waiting to send <span id="qn2" class="pill" style="margin-left:6px">0</span></button><div class="body" hidden>
    <div class="row"><button id="syncbtn" class="primary">Send to the Toolkit</button></div>
    <div id="syncmsg" class="msg"></div>
    <div id="qlist"></div>
    <div class="row"><button id="bkup">Save a backup file</button><label class="btn">Restore a backup&hellip;<input id="rest" type="file" accept=".json,application/json" hidden></label></div>
    <p class="small">Records, edits and files wait here, on this device, until they are sent. A backup file keeps them safe if the browser data is cleared or you change phone.</p>
    <p id="stor" class="small"></p></div></div>
  </div></section>

 <section class="pane" id="p-center">
  <div class="title"><span id="ctitle">Data Table</span><div class="cv" id="cv" hidden><button type="button" id="cvt" class="on">Table</button><button type="button" id="cva">Analysis</button></div></div>
  <div class="tools"><input id="q" type="search" placeholder="Search&hellip;" title="Search the table"><button id="selpage" title="Tick every row on this page">Page</button><button id="selnone" title="Clear the ticked rows">Clear</button></div>
  <div id="tnote" class="note small"></div>
  <div class="tablewrap" id="tw-c"><table id="t"></table></div>
  <div id="av" hidden><div id="avchips"></div><div class="tlp" id="avp"></div><div class="tlr" id="avout"></div></div>
  <div class="pager"><button id="prev">&laquo;</button><span id="pg"></span><button id="next">&raquo;</button><span class="small" id="tot" style="margin-left:auto"></span></div>
 </section>

 <section class="pane" id="p-right">
  <div class="title"><span>Classification</span><button type="button" class="fold" id="foldr" aria-label="Fold the Classification panel"></button></div>
  <div class="tools"><select id="scheme" aria-label="Classification scheme"></select></div>
  <div id="rnote" class="note msg"></div>
  <div class="tablewrap" id="tw-r"><table id="hud"></table></div>
  <div class="pager"><div class="seg"><button id="t-all" class="on">All</button><button id="t-sel">Selected (0)</button><button id="run" class="run">&#9654; Run</button></div></div>
 </section>
</div>
<footer><span id="st-total">Total: 0 rows</span><span id="st-sel">Selected: 0</span><span id="st-q">Waiting to send: 0</span><span id="st-cls"></span><span id="st-user" style="margin-left:auto"></span></footer>
<nav id="tabs"><button data-pane="left">Add data <b id="qn">0</b></button><button data-pane="center">Table</button><button data-pane="right">Classify</button></nav>

<div id="login" class="overlay" hidden><div class="card"><h2 style="margin-top:0">Sign in</h2>
 <div class="small">The password shown in the Toolkit's Server Mode window.</div>
 <input id="pw" type="password" placeholder="Password" autocomplete="current-password" style="margin:8px 0">
 <button id="go" class="primary" style="width:100%">Sign in</button>
 <button id="cancel" style="width:100%;margin-top:8px">Not now</button><div id="msg" class="msg bad"></div></div></div>
<div id="detail" class="overlay" hidden><div class="card wide"><div class="dhead"><h3 id="dtitle"></h3><button id="dedit" title="Edit this row" hidden>&#9998; Edit</button><button id="dclose" aria-label="Close">&times;</button></div>
 <div id="dwarn" class="dwarn" hidden></div><div id="dcls" class="dcls" hidden></div><div id="dphotos" class="photos"></div><div id="dbody" class="dgrid"></div>
 <div id="dfoot" class="dfoot" hidden><button id="dsave" class="primary">Save changes</button><button id="dcancel">Cancel</button><span id="dmsg" class="small"></span></div></div></div>
<div id="conf" class="overlay" hidden><div class="card wide"><div class="dhead"><h3>Changed on the PC meanwhile</h3></div>
 <p class="small">These cells were changed on the PC (or another device) after you started your edit. Choose which value to keep for each.</p>
 <div id="cbody"></div><div class="dfoot"><button id="capply" class="primary">Apply my choices</button><button id="claterb">Decide later</button></div></div></div>
<div id="hw" class="overlay" hidden><div class="card wide"><div class="dhead"><h3 id="hwt"></h3><button id="hwx" aria-label="Close">&times;</button></div>
 <div id="hwb"></div></div></div>
<div id="toast" class="toast" hidden></div>
<script>
"use strict";
const $=id=>document.getElementById(id);
const el=(t,p={},...k)=>{const e=document.createElement(t);Object.assign(e,p);e.append(...k);return e};
const JSONH={"Content-Type":"application/json"};
const DEFAULT_FIELDS=["Sample_ID","Latitude","Longitude","Notes"];
let token=null,actor="";try{token=sessionStorage.getItem("tk");actor=sessionStorage.getItem("ta")||""}catch(e){}
let fields=loadFields(),photos=[],attachments=[],editCid=null,editOrig=null,gps=null,syncing=false,waiters=[],dbOK=true;
let page=0,size=50,sortCol="",sortDesc=false,rev=null,copy=null,deferred=null,pane="left";
let cur={cols:[],rows:[],indices:[],total:0,all:0},sel=new Set(),runs={},active=null,target="all",busy=false;

/* ---------- local storage on this device (IndexedDB) ---------- */
const dbp=new Promise((res,rej)=>{
  if(!window.indexedDB){rej(new Error("no IndexedDB"));return}
  const r=indexedDB.open("tk_field",1);
  r.onupgradeneeded=()=>{const d=r.result;d.createObjectStore("queue",{keyPath:"cid"});d.createObjectStore("photos",{keyPath:"pid"});d.createObjectStore("kv")};
  r.onsuccess=()=>res(r.result);r.onerror=()=>rej(r.error);
});
dbp.catch(()=>{dbOK=false});
function tx(stores,mode,fn){return dbp.then(d=>new Promise((res,rej)=>{
  const t=d.transaction(stores,mode);let out;
  try{out=fn(t)}catch(e){rej(e);return}
  t.oncomplete=()=>res(out instanceof IDBRequest?out.result:out);t.onerror=()=>rej(t.error);t.onabort=()=>rej(t.error);
}))}
const kvGet=k=>tx("kv","readonly",t=>t.objectStore("kv").get(k));
const kvSet=(k,v)=>tx("kv","readwrite",t=>t.objectStore("kv").put(v,k));
const kvDel=k=>tx("kv","readwrite",t=>t.objectStore("kv").delete(k));
const qAll=()=>tx("queue","readonly",t=>t.objectStore("queue").getAll());
async function queue(){let q=[];try{q=await qAll()}catch(e){}
  $("qn").textContent=q.length;$("qn2").textContent=q.length;$("st-q").textContent="Waiting to send: "+q.length;return q}
const uid=()=>(window.crypto&&crypto.randomUUID)?crypto.randomUUID():Date.now().toString(36)+Math.random().toString(36).slice(2,12);
function say(id,text,bad){const e=$(id);e.textContent=text;e.classList.toggle("bad",!!bad)}

/* ---------- connection, sign-in ---------- */
let reach=true;      // can this page reach the Toolkit right now? (the phone can have a connection while the server or tunnel is stopped)
function net(){const on=navigator.onLine&&reach;$("net").textContent=on?"Online":"Offline";$("net").className="pill "+(on?"ok":"warn");
  $("net").title=on?"":navigator.onLine?"This device has a connection, but the Toolkit cannot be reached (its server or tunnel is stopped).":"This device has no connection."}
async function probe(){
  if(!navigator.onLine)return;
  let ok=false;const c=new AbortController(),t=setTimeout(()=>c.abort(),2500);
  try{ok=(await fetch("/api/status",{cache:"no-store",signal:c.signal,headers:{"ngrok-skip-browser-warning":"1"}})).ok}catch(e){}
  clearTimeout(t);
  if(ok!==reach){reach=ok;net();if(ok){refreshAll();if(token&&(await queue()).length)sync()}}
}
function setToken(t){token=t;try{t?sessionStorage.setItem("tk",t):sessionStorage.removeItem("tk")}catch(e){}
  $("acct").textContent=t?"Sign out":"Sign in";$("st-user").textContent=t?"Signed in":"Not signed in"}
async function api(path,opt={}){
  opt.headers=Object.assign({"Authorization":"Bearer "+token,"ngrok-skip-browser-warning":"1"},opt.headers||{});   // the header skips ngrok's free-plan warning page
  const r=await fetch(path,opt);
  if(r.status===401){setToken(null);const e=new Error("Signed out");e.auth=true;throw e}
  if((r.headers.get("content-type")||"").includes("text/html")){       // a tunnel or proxy page, not the Toolkit
    let title="";try{title=((await r.text()).match(/<title>([^<]{0,80})/i)||[])[1]||""}catch(e){}
    throw new Error(`The Toolkit answered with a web page instead of data (HTTP ${r.status}${title?": "+title.trim():""}). This is usually the tunnel's warning or error page, or the tunnel is down. Reload the page and try again.`)}
  if(!r.ok){let m=r.statusText;try{m=(await r.json()).detail||m}catch(e){}throw new Error(m)}
  return r;
}
function ask(){if(token)return Promise.resolve(true);$("login").hidden=false;$("pw").focus();return new Promise(r=>waiters.push(r))}
function settle(ok){$("login").hidden=true;const w=waiters;waiters=[];w.forEach(f=>f(ok))}
async function login(){
  say("msg","");
  try{
    const r=await fetch("/api/login",{method:"POST",headers:Object.assign({"ngrok-skip-browser-warning":"1"},JSONH),body:JSON.stringify({password:$("pw").value})});
    if(!r.ok){let m="Wrong password";try{m=(await r.json()).detail||m}catch(e){}say("msg",m,1);return}
    const lj=await r.json();actor=lj.actor||"";try{sessionStorage.setItem("ta",actor)}catch(e){}setToken(lj.token);$("pw").value="";settle(true);refreshAll();
    if((await queue()).length)sync();
  }catch(e){say("msg","Cannot reach the Toolkit from here.",1)}
}
async function logout(){setToken(null);copy=null;runs={};active=null;sel.clear();try{await kvDel("table");await kvDel("lastrun")}catch(e){}cur={cols:[],rows:[],indices:[],total:0,all:0};
  $("t").textContent="";$("hud").textContent="";$("st-cls").textContent="";counts();refreshAll()}
$("go").onclick=login;$("pw").onkeydown=e=>{if(e.key==="Enter")login()};$("cancel").onclick=()=>settle(false);
$("acct").onclick=()=>token?logout():ask();

/* ---------- panes ---------- */
function showPane(n){
  pane=n;for(const s of["left","center","right"])$("p-"+s).classList.toggle("on",s===n);
  document.querySelectorAll("#tabs button").forEach(b=>b.classList.toggle("on",b.dataset.pane===n));
  try{localStorage.setItem("tk_pane",n)}catch(e){}
  if(n==="left")renderQueue();
}
document.querySelectorAll("#tabs button").forEach(b=>b.onclick=()=>showPane(b.dataset.pane));
document.querySelectorAll(".sec>.bar").forEach(b=>b.onclick=()=>{
  const sec=b.parentElement,open=!sec.classList.contains("open");
  document.querySelectorAll(".sec").forEach(s=>{s.classList.remove("open");s.querySelector(".body").hidden=true});
  if(open){sec.classList.add("open");sec.querySelector(".body").hidden=false}
  if(open&&sec.dataset.sec==="queue")renderQueue();
});
function openSec(n){document.querySelector(`.sec[data-sec=${n}] .bar`).click()}

/* ---------- Manual entry ---------- */
function loadFields(){try{const f=JSON.parse(localStorage.getItem("tk_fields"));if(Array.isArray(f)&&f.length)return f.filter(x=>typeof x==="string"&&x)}catch(e){}return DEFAULT_FIELDS.slice()}
function saveFields(){try{localStorage.setItem("tk_fields",JSON.stringify(fields))}catch(e){}}
function renderForm(){
  const old={};document.querySelectorAll("#form [data-f]").forEach(i=>old[i.dataset.f]=i.value);
  const box=$("form");box.textContent="";
  for(const f of fields){
    const multi=/note|comment|remark/i.test(f);
    const inp=el(multi?"textarea":"input",{value:old[f]||"",autocomplete:"off"});inp.dataset.f=f;
    if(multi)inp.rows=2;else{inp.type="text";inp.autocapitalize="off";if(/^(latitude|longitude)$/i.test(f))inp.inputMode="decimal"}
    const rm=el("button",{type:"button",className:"x",textContent:"\u00d7",title:"Remove this field",onclick:()=>{fields=fields.filter(x=>x!==f);saveFields();renderForm()}});
    box.append(el("div",{className:"fld"},el("label",{},f,rm),inp));
  }
}
function values(){const v={};document.querySelectorAll("#form [data-f]").forEach(i=>{const s=i.value.trim();if(s)v[i.dataset.f]=s});return v}
$("addf").onclick=()=>{const n=$("newf").value.trim();if(n&&!fields.includes(n)){fields.push(n);saveFields();renderForm()}$("newf").value=""};
$("tcols").onclick=async()=>{
  if(!navigator.onLine){say("smsg","Offline: the table's columns can only be fetched online.",1);return}
  if(!await ask())return;
  try{const d=await (await api("/api/info")).json();
    const cols=d.columns.filter(c=>c&&!c.startsWith("_")&&c!=="Photo"&&c!=="Collected_at").slice(0,40);
    if(cols.length){fields=cols;saveFields();renderForm();say("smsg","Fields now match the Data Table.")}else say("smsg","The table has no columns yet.",1)
  }catch(e){say("smsg",e.message,1)}
};
function ensureField(n){if(!fields.includes(n)){fields.push(n);saveFields();renderForm()}}
$("loc").onclick=()=>{
  if(!window.isSecureContext||!navigator.geolocation){say("locmsg","Location needs a secure (https) address: open the ngrok address.");return}
  $("loc").disabled=true;say("locmsg","Locating...");
  navigator.geolocation.getCurrentPosition(p=>{
    ensureField("Latitude");ensureField("Longitude");gps=Math.round(p.coords.accuracy);
    document.querySelector('#form [data-f="Latitude"]').value=p.coords.latitude.toFixed(6);
    document.querySelector('#form [data-f="Longitude"]').value=p.coords.longitude.toFixed(6);
    say("locmsg","\u00b1"+gps+" m");$("loc").disabled=false;
  },e=>{say("locmsg",e.code===1?"Location is blocked for this site.":"No location fix.");$("loc").disabled=false},{enableHighAccuracy:true,timeout:20000,maximumAge:0});
};
/* ---------- Hardware: only devices whose maker (or the browser's maker) documents a way to reach a phone ---------- */
const HWF=["Zooarchaeology","Archaeology & Archaeometry","Geophysics","Physical Properties","Solution Chemistry","Meteorology & Environmental Science","Any field"];
const HWI={"Zooarchaeology":"\u{1F9B4}","Archaeology & Archaeometry":"\u{1F3FA}","Geophysics":"\u{1F30D}","Physical Properties":"\u{1F9F2}","Solution Chemistry":"\u{1F30A}","Meteorology & Environmental Science":"\u{1F326}\uFE0F","Any field":"\u{1F3F7}\uFE0F"};
const HW_ISSUES="https://github.com/Sefy76-Curiosity/Scientific-Toolkit/issues/new?title=";
const HW=[
 {id:"emlid",kind:"gnss",name:"Emlid Reach GNSS receivers (RS2, RS3, RS4)",maker:"Emlid",how:"Bluetooth serial: the receiver sends its position as NMEA text",
  fields:["Archaeology & Archaeometry","Zooarchaeology","Geophysics"],
  about:"Reads the receiver's own position stream and puts latitude, longitude and elevation in the form. Emlid documents NMEA output over Bluetooth to Android apps; this page reads the same stream through the browser's Web Serial support.",
  setup:["Pair the receiver in Android's Bluetooth settings first.","In the Emlid Flow app: Settings, Position streaming, Bluetooth, format NMEA (the GGA message is the one used here).","Press Connect below and choose the receiver from the list."],
  note:"Chrome documents Web Serial over Bluetooth for desktop (Chrome 117). Whether Chrome on your phone lists the receiver is the part we most need testers to confirm.",
  src:[["Emlid: Reach RS3, position over Bluetooth on Android","https://docs.emlid.com/reachrs3/integration/mock-location/"],["Emlid: Reach RS2","https://docs.emlid.com/reachrs2/integration/mock-location/"],["Emlid: Reach RS4","https://docs.emlid.com/reachrs4/integration/mock-location/"],["Emlid: NMEA messages of the RS3","https://docs.emlid.com/reachrs3/specifications/nmea-format/"],["Chrome: serial over Bluetooth","https://developer.chrome.com/blog/serial-over-bluetooth"],["Browser support for Web Serial","https://caniuse.com/web-serial"]]},
 {id:"disto",kind:"wedge",name:"Leica DISTO laser distance meters (keyboard mode: X3, X4, X6, D5, D810, S910)",maker:"Leica Geosystems",how:"Bluetooth keyboard: it types the distance where the cursor is",
  fields:["Archaeology & Archaeometry","Geophysics"],
  about:"In keyboard mode the DISTO sends each measurement as typed text, so no driver is needed. Tap the box below, take a distance, and send it to a form field.",
  setup:["Switch the DISTO's Bluetooth keyboard mode on (see Leica's guide) and pair it in Android's Bluetooth settings.","Tap the box below, then measure.","Press Use to send the number to the field you choose."],
  src:[["Leica: keyboard mode of the DISTO X3, D5 and X6","https://data.leica-geosystems.com/jp/measurement-tools/disto/disto-documentation"],["Leica: keyboard mode on Android (videos for D810/S910 and X3/X4)","https://leica-geosystems.com/sv-se/products/disto-and-leica-lino/learning-centre-for-disto-and-leica-lino"],["Leica: Bluetooth Smart on Android (keypad mode explained)","https://shop.leica-geosystems.com/sites/default/files/2019-02/leica_disto_bluetooth_and_apps_getting_started_on_android_en.pdf"]]},
 {id:"igaging",kind:"wedge",name:"iGaging Bluetooth calipers (100-700-B04, B06, B08, B12)",maker:"iGaging",how:"Bluetooth keyboard: it types the reading where the cursor is",
  fields:["Zooarchaeology","Archaeology & Archaeometry","Physical Properties"],
  about:"These calipers pair as a \u201CBluetooth Keyboard\u201D and type the displayed value when you press the Data button. For bone measurements, send each reading to the column you are filling (GL, Bp, SD, Bd, ...).",
  setup:["Turn Bluetooth discovery on in the phone. Hold the caliper's Data button about 5 seconds until the phone finds \u201CBluetooth Keyboard\u201D, then pair.","Tap the box below, then press Data on the caliper.","Press Use to send the number to the field you choose."],
  note:"iGaging's manual speaks of \u201Cyour device\u201D without naming Android; keyboard pairing is standard Bluetooth, so we expect it to work, and testers will tell us.",
  src:[["iGaging manual for the 100-700-B04/B06/B08/B12 (copy on manuals.plus)","https://manuals.plus/igaging/100-700-b04-digital-caliper-with-wireless-output-manual"]]},
 {id:"vernier",kind:"godirect",name:"Vernier Go Direct sensors (pH, flat pH, conductivity, optical dissolved oxygen, turbidity, temperature)",maker:"Vernier Science Education",how:"Bluetooth Low Energy, through Vernier's own open-source library",
  fields:["Solution Chemistry","Meteorology & Environmental Science"],
  about:"Connects to a Go Direct sensor with Vernier's official godirect-js library (bundled, so it works without internet once the page is saved) and lets you send any live reading to a form field. Vernier's spectrometers are not supported by that library. Vernier states these products are designed for educational use.",
  setup:["Switch the sensor on (its LED blinks).","Press Connect below and choose it in the list.","Press Use next to a reading to send it to a form field."],
  src:[["Vernier: godirect-js library (BSD-3)","https://github.com/VernierST/godirect-js"],["Vernier: JavaScript examples work on Android with Chrome","https://www.vernier.com/til/?p=10580"],["Vernier: Go Direct pH Sensor","https://www.vernier.com/gdx-ph"],["Vernier: Go Direct Conductivity Probe","https://vernier.com/products/sensors/conductivity-probes/gdx-con"],["Vernier: Go Direct Optical Dissolved Oxygen Probe","https://www.vernier.com/gdx-odo/"],["Vernier: water-quality sensors incl. turbidity","https://www.vernier.com/water-quality/"],["Vernier: Go Direct Temperature Probe in the biology set","https://www.vernier.com/blog/complete-biology-solution-using-go-direct-sensors/"]]},
 {id:"nfc",kind:"nfc",name:"NFC tags on samples, bags and boxes",maker:"any NFC tag that holds NDEF data",how:"Touch the phone to the tag",fields:["Any field"],
  about:"Read a Sample_ID (or any text) from a tag straight into a form field, or write the current Sample_ID onto a blank tag to label a bag or box.",
  setup:["Press Read, then hold the back of the phone against the tag.","To label a bag: type the text, press Write, then touch a blank tag."],
  src:[["Chrome: Web NFC (launched in Chrome 89 for Android)","https://developer.chrome.com/docs/capabilities/nfc"]]},
 {id:"barcode",kind:"barcode",name:"Phone camera: barcode and QR labels",maker:"the phone's camera",how:"Point the camera at a label",fields:["Any field"],
  about:"Reads a barcode or QR label on a sample bag or box into a form field using the browser's built-in detector. On Android this needs Google Play services.",
  setup:["Press Scan, allow the camera, and hold the label in view."],
  src:[["Chrome: Shape Detection API, barcode detection (Chrome 83, Android needs Google Play services)","https://developer.chrome.com/docs/capabilities/shape-detection"]]}
];
const hwS={};      // live state per device (connections stay open while the page is open)
let hwStop=[];     // things to stop when the card closes (camera, NFC scan)
function hwStopAll(){for(const f of hwStop.splice(0)){try{f()}catch(e){}}}
function hwSupport(d){
  const nav=navigator,has={gnss:["serial" in nav,"Web Serial"],godirect:["bluetooth" in nav,"Web Bluetooth"],nfc:["NDEFReader" in window,"Web NFC"],
    barcode:["BarcodeDetector" in window&&!!(nav.mediaDevices&&nav.mediaDevices.getUserMedia),"barcode detection"],wedge:[true,""]}[d.kind];
  if(d.kind!=="wedge"&&!window.isSecureContext)return{ok:false,why:"Open the https address (the ngrok one): browsers allow this only on a secure address."};
  if(!has[0])return{ok:false,why:"This browser has no "+has[1]+". On Android use Chrome or Edge; iPhone and iPad browsers do not offer it."};
  return{ok:true}}
function tsel(def){const s=el("select",{});const n=fields.slice();if(def&&!n.includes(def))n.push(def);for(const x of n)s.append(el("option",{value:x,textContent:x}));if(def)s.value=def;return s}
function closeHw(){$("hw").hidden=true;hwStopAll()}
function deliver(col,val,from){
  ensureField(col);
  const i=[...document.querySelectorAll("#form [data-f]")].find(x=>x.dataset.f===col);
  if(i){i.value=String(val);i.dispatchEvent(new Event("input",{bubbles:true}))}
  closeHw();showPane("left");
  if(!document.querySelector('.sec[data-sec="manual"]').classList.contains("open"))openSec("manual");
  toast((from||"Reading")+" \u2192 "+col+": "+val);
}
function nmeaOK(l){const i=l.indexOf("*");if(l[0]!=="$"||i<0)return false;let c=0;for(let k=1;k<i;k++)c^=l.charCodeAt(k);return c===parseInt(l.slice(i+1,i+3),16)}
function parseGGA(l){
  if(!nmeaOK(l))return null;const p=l.slice(1,l.indexOf("*")).split(",");
  if(!/^..GGA$/.test(p[0]))return null;const q=+p[6];if(!(q>0))return null;
  const dm=(v,h,deg)=>{if(!v)return NaN;const x=+v.slice(0,deg)+ +v.slice(deg)/60;return h==="S"||h==="W"?-x:x};
  const lat=dm(p[2],p[3],2),lon=dm(p[4],p[5],3);if(!isFinite(lat)||!isFinite(lon))return null;
  return{lat,lon,alt:p[9]===""?null:+p[9],q,sats:+p[7]||0,hdop:p[8]===""?null:+p[8]}}
const FIXQ={1:"GPS",2:"DGPS",3:"PPS",4:"RTK fixed",5:"RTK float",6:"estimated",7:"manual",8:"simulated"};
function loadGdx(){return window.godirect?Promise.resolve():new Promise((ok,no)=>{const s=document.createElement("script");s.src="/vendor/godirect.js";s.onload=ok;
  s.onerror=()=>no(new Error("The sensor library is not available (not installed, or this page was never opened online)."));document.head.append(s)})}
const rnd=(v,n)=>{const f=Math.pow(10,n);return Math.round(v*f)/f};
const DRV={
 wedge(d,b){
  const t=tsel(null),inp=el("input",{placeholder:"Tap here, then take the measurement",autocomplete:"off"}),out=el("div",{className:"msg"});
  const use=()=>{const raw=inp.value.trim(),m=raw.match(/[-+]?\d+(?:[.,]\d+)?/);if(!raw){out.textContent="Nothing received yet.";out.classList.add("bad");return}
    deliver(t.value,m?m[0].replace(",","."):raw,d.maker)};
  inp.onkeydown=e=>{if(e.key==="Enter"){e.preventDefault();use()}};
  b.append(el("div",{className:"fld"},el("label",{},"Send the reading to"),t),el("div",{className:"fld"},el("label",{},"Reading from the device"),inp),out,
    el("div",{className:"row"},el("button",{type:"button",className:"primary",textContent:"Use",onclick:use})))},
 gnss(d,b){
  const st=hwS[d.id]||(hwS[d.id]={}),baud=el("select",{});
  for(const x of[9600,4800,38400,115200])baud.append(el("option",{value:x,textContent:x+" baud"}));
  const tl=tsel("Latitude"),tn=tsel("Longitude"),ta=tsel("Elevation_m"),extra=el("input",{type:"checkbox"}),live=el("div",{className:"hwlive"}),msg=el("div",{className:"msg"});
  const btn=el("button",{type:"button",className:"primary"}),use=el("button",{type:"button",textContent:"Put the position in the form"});
  const paint=()=>{btn.textContent=st.run?"Disconnect":"Connect to the receiver";use.disabled=!st.fix;
    const f=st.fix;live.textContent=f?"Lat "+f.lat.toFixed(7)+"  Lon "+f.lon.toFixed(7)+"  Elev "+(f.alt===null?"-":f.alt)+" m  \u2022 "+(FIXQ[f.q]||("fix "+f.q))+", "+f.sats+" satellites"+(f.hdop===null?"":", HDOP "+f.hdop):(st.run?"Connected. Waiting for a position (GGA message)\u2026":"Not connected.")};
  st.onfix=paint;st.onstate=paint;
  btn.onclick=async()=>{
    if(st.run){st.run=false;try{await st.reader.cancel()}catch(e){}return}
    msg.textContent="";msg.classList.remove("bad");
    try{const port=await navigator.serial.requestPort();await port.open({baudRate:+baud.value});st.port=port;st.run=true;st.fix=null;paint();
      (async()=>{const dec=new TextDecoder();let buf="",rd;
        try{rd=st.reader=port.readable.getReader();
          while(st.run){const r=await rd.read();if(r.done)break;buf+=dec.decode(r.value,{stream:true});let n;
            while((n=buf.indexOf("\n"))>=0){const f=parseGGA(buf.slice(0,n).trim());buf=buf.slice(n+1);if(f){st.fix=f;st.onfix&&st.onfix()}}
            if(buf.length>4000)buf=""}}
        catch(e){st.err=e.message}
        finally{try{rd&&rd.releaseLock()}catch(e){}try{await port.close()}catch(e){}st.run=false;st.port=null;st.onstate&&st.onstate()}})();
    }catch(e){if(e.name!=="NotFoundError"){msg.textContent=e.message;msg.classList.add("bad")}}};
  use.onclick=()=>{const f=st.fix;if(!f)return;
    ensureField(tl.value);ensureField(tn.value);if(f.alt!==null)ensureField(ta.value);
    const put=(c,v)=>{const i=[...document.querySelectorAll("#form [data-f]")].find(x=>x.dataset.f===c);if(i){i.value=String(v);i.dispatchEvent(new Event("input",{bubbles:true}))}};
    put(tl.value,f.lat.toFixed(7));put(tn.value,f.lon.toFixed(7));if(f.alt!==null)put(ta.value,f.alt);
    if(extra.checked){for(const[c,v]of[["GNSS_fix",FIXQ[f.q]||f.q],["GNSS_satellites",f.sats],["GNSS_HDOP",f.hdop===null?"":f.hdop]]){if(v!==""){ensureField(c);put(c,v)}}}
    closeHw();showPane("left");if(!document.querySelector('.sec[data-sec="manual"]').classList.contains("open"))openSec("manual");toast("Position put in the form.")};
  b.append(el("div",{className:"fld"},el("label",{},"Speed (matters only for a USB cable)"),baud),btn,msg,live,
    el("div",{className:"fld"},el("label",{},"Latitude goes to"),tl),el("div",{className:"fld"},el("label",{},"Longitude goes to"),tn),el("div",{className:"fld"},el("label",{},"Elevation goes to"),ta),
    el("label",{className:"chk"},extra,"Also record the fix type, satellites and HDOP (columns GNSS_fix, GNSS_satellites, GNSS_HDOP)"),use);paint()},
 godirect(d,b){
  const st=hwS[d.id]||(hwS[d.id]={vals:{}}),list=el("div",{}),msg=el("div",{className:"msg"}),btn=el("button",{type:"button",className:"primary"});
  const paint=()=>{btn.textContent=st.dev?"Disconnect":"Connect to a sensor";list.textContent="";
    if(!st.dev){list.append(el("p",{className:"small",textContent:"Not connected."}));return}
    list.append(el("p",{className:"small",textContent:(st.dev.name||"Go Direct sensor")+" \u2014 connected"}));
    for(const s of st.dev.sensors.filter(x=>x.enabled)){
      const nm=s.name+(s.unit?" ("+s.unit+")":""),v=st.vals[s.name],t=tsel(nm);
      list.append(el("div",{className:"hwrow"},el("div",{className:"hwval"},el("b",{textContent:s.name}),el("span",{textContent:v===undefined?"waiting\u2026":rnd(v,4)+(s.unit?" "+s.unit:"")})),t,
        el("button",{type:"button",textContent:"Use",disabled:v===undefined,onclick:()=>deliver(t.value,rnd(v,4),"Vernier "+s.name)})))}};
  st.upd=paint;
  btn.onclick=async()=>{msg.textContent="";msg.classList.remove("bad");
    if(st.dev){try{await st.dev.close()}catch(e){}st.dev=null;paint();return}
    try{await loadGdx();const dev=await window.godirect.selectDevice(true);st.dev=dev;st.vals={};
      if(!dev.sensors.some(x=>x.enabled)){dev.enableDefaultSensors();dev.start()}
      for(const s of dev.sensors.filter(x=>x.enabled))s.on("value-changed",x=>{st.vals[s.name]=x.value;st.upd&&st.upd()});paint()
    }catch(e){if(e.name!=="NotFoundError"){msg.textContent=e.message;msg.classList.add("bad")}}};
  b.append(btn,msg,list);paint()},
 nfc(d,b){
  const t=tsel("Sample_ID"),msg=el("div",{className:"msg"}),w=el("input",{placeholder:"Text to write on a tag",value:(document.querySelector('#form [data-f="Sample_ID"]')||{}).value||""});
  const rd=el("button",{type:"button",className:"primary",textContent:"Read a tag",onclick:async()=>{
    msg.textContent="Hold the back of the phone against the tag\u2026";msg.classList.remove("bad");
    try{const ac=new AbortController();hwStop.push(()=>ac.abort());const r=new NDEFReader();await r.scan({signal:ac.signal});
      r.onreadingerror=()=>{msg.textContent="Could not read this tag. Try another one.";msg.classList.add("bad")};
      r.onreading=e=>{for(const rec of e.message.records){if(rec.data){const s=new TextDecoder(rec.encoding||"utf-8").decode(rec.data).trim();if(s){deliver(t.value,s,"NFC tag");return}}}
        msg.textContent="The tag holds no text.";msg.classList.add("bad")}
    }catch(e){msg.textContent=e.message;msg.classList.add("bad")}}});
  const wr=el("button",{type:"button",textContent:"Write to a tag",onclick:async()=>{
    const s=w.value.trim();if(!s){msg.textContent="Type the text first.";msg.classList.add("bad");return}
    msg.textContent="Touch a blank tag with the back of the phone\u2026";msg.classList.remove("bad");
    try{await new NDEFReader().write({records:[{recordType:"text",data:s}]});msg.textContent="Written."}catch(e){msg.textContent=e.message;msg.classList.add("bad")}}});
  b.append(el("div",{className:"fld"},el("label",{},"A tag's text goes to"),t),rd,msg,el("div",{className:"fld"},el("label",{},"Write on a tag"),w),wr)},
 barcode(d,b){
  const t=tsel("Sample_ID"),msg=el("div",{className:"msg"}),vid=el("video",{playsInline:true,muted:true,className:"hwvid"});
  const go=el("button",{type:"button",className:"primary",textContent:"Scan",onclick:async()=>{
    msg.textContent="";msg.classList.remove("bad");
    try{const det=new BarcodeDetector(),stream=await navigator.mediaDevices.getUserMedia({video:{facingMode:"environment"}});
      vid.srcObject=stream;await vid.play();let busy=false;
      const tick=setInterval(async()=>{if(busy)return;busy=true;try{const r=await det.detect(vid);if(r.length&&r[0].rawValue){clearInterval(tick);deliver(t.value,r[0].rawValue,"Label")}}catch(e){}busy=false},250);
      hwStop.push(()=>{clearInterval(tick);stream.getTracks().forEach(x=>x.stop());vid.srcObject=null});msg.textContent="Hold the label in view\u2026"
    }catch(e){msg.textContent=e.message;msg.classList.add("bad")}}});
  b.append(el("div",{className:"fld"},el("label",{},"The label's text goes to"),t),go,msg,vid)}
};
function openHw(d){
  hwStopAll();$("hwt").textContent=d.name;const b=$("hwb");b.textContent="";
  b.append(el("p",{className:"small",textContent:d.maker+" \u2014 "+d.how}),el("p",{textContent:d.about}));
  if(d.note)b.append(el("p",{className:"small",textContent:d.note}));
  b.append(el("div",{className:"dwarn",textContent:"Not yet tested on real hardware by the Toolkit's author. If you try it, please report what happened (link at the bottom)."}));
  if(d.setup){const ol=el("ol",{});for(const s of d.setup)ol.append(el("li",{textContent:s}));b.append(ol)}
  const sup=hwSupport(d);
  if(!sup.ok)b.append(el("div",{className:"msg bad",textContent:sup.why}));else DRV[d.kind](d,b);
  const sr=el("details",{},el("summary",{textContent:"Sources"}));
  for(const[n,u]of d.src)sr.append(el("div",{className:"small"},el("a",{href:u,target:"_blank",rel:"noopener noreferrer",textContent:n,style:"color:#7db3ff"})));
  b.append(sr,el("p",{className:"small"},el("a",{href:HW_ISSUES+encodeURIComponent("Hardware test: "+d.name),target:"_blank",rel:"noopener noreferrer",style:"color:#7db3ff",textContent:"Report how it worked for you"})));
  $("hw").hidden=false}
function renderHw(){
  const box=$("hwtree");box.textContent="";
  for(const f of HWF){const ds=HW.filter(d=>d.fields.includes(f));if(!ds.length)continue;
    const det=el("details",{className:"hwf"},el("summary",{},(HWI[f]||"")+" "+f+" ",el("span",{className:"pill",textContent:String(ds.length)})));
    for(const d of ds)det.append(el("button",{type:"button",className:"hwd",onclick:()=>openHw(d)},el("b",{textContent:d.name}),el("small",{textContent:d.how})));
    box.append(det)}}
$("hwx").onclick=closeHw;renderHw();
/* ---------- analysis tools (run on the Toolkit computer; shown in the centre in place of the table) ---------- */
let TOOLS=[],curTool=null,curPlugin=null;const ATI={"Zooarchaeology":"\u{1F9B4}","Archaeology":"\u{1F3FA}","Solution Chemistry & Water Quality":"\u{1F4A7}"};
const SVGNS="http://www.w3.org/2000/svg";
function svgEl(n,a={},...k){const e=document.createElementNS(SVGNS,n);for(const[x,y]of Object.entries(a))e.setAttribute(x,y);e.append(...k);return e}
function centerView(v){
  const an=v==="analysis";$("p-center").classList.toggle("an",an);$("av").hidden=!an;
  $("cvt").classList.toggle("on",!an);$("cva").classList.toggle("on",an);$("ctitle").textContent=an?(curPlugin?curPlugin+(curTool?" \u203A "+curTool.name:""):"Analysis"):"Data Table";
  try{sessionStorage.setItem("tk_cview",v)}catch(e){}}
$("cvt").onclick=()=>centerView("table");$("cva").onclick=()=>{if(!curPlugin&&TOOLS.length){const t=TOOLS.find(t=>t.available)||TOOLS[0];openPlugin(t.plugin)}else centerView("analysis")};
function drawMatrix(b,box){
  const w=64,h=28,gx=14,gy=34,pad=16,mw=b.width*w+(b.width-1)*gx,W=Math.max(pad*2+mw,210),x0=(W-mw)/2,H=pad*2+b.ranks*h+(b.ranks-1)*gy;
  const col=Object.fromEntries(b.phases.map(p=>[p.name,p.color])),byId=Object.fromEntries(b.nodes.map(n=>[n.id,n]));
  const up={},down={};for(const[a,c]of b.edges){(down[a]=down[a]||[]).push(c);(up[c]=up[c]||[]).push(a)}
  const cx=n=>x0+n.pos*(w+gx)+w/2,cy=n=>pad+(n.rank-1)*(h+gy)+h/2;
  const svg=svgEl("svg",{xmlns:SVGNS,viewBox:`0 0 ${W} ${H}`,"font-family":"sans-serif","font-size":"10"});
  svg.append(svgEl("rect",{width:"100%",height:"100%",fill:"#fff"}));
  const lines=b.edges.map(([a,c,k])=>{const A=byId[a],C=byId[c],l=svgEl("line",{x1:cx(A),y1:cy(A)+h/2,x2:cx(C),y2:cy(C)-h/2,stroke:"#555"});if(k==="cuts")l.setAttribute("stroke-dasharray","4,3");l.dataset.a=a;l.dataset.c=c;svg.append(l);return l});
  const gs={};
  for(const n of b.nodes){
    const g=svgEl("g",{class:"nd",tabindex:"0",role:"button","aria-label":"Locus "+n.label});
    const sh=n.cut?svgEl("ellipse",{cx:cx(n),cy:cy(n),rx:w/2,ry:h/2}):svgEl("rect",{x:cx(n)-w/2,y:cy(n)-h/2,width:w,height:h});
    sh.setAttribute("fill",col[n.phase]||"#999");sh.setAttribute("stroke","#222");
    const t=svgEl("text",{x:cx(n),y:cy(n)+3.5,"text-anchor":"middle",fill:"#000"});t.textContent=n.label.length>11?n.label.slice(0,10)+"\u2026":n.label;
    const ti=svgEl("title");ti.textContent=n.label;g.append(sh,t,ti);svg.append(g);gs[n.id]=g}
  let z=1,sel=null;const sc=el("div",{className:"mxs"}),pan=el("div",{className:"mxp"});
  const apply=()=>{svg.setAttribute("width",W*z);svg.setAttribute("height",H*z)};
  const fit=()=>{const aw=(sc.clientWidth||W)-4,ah=Math.min(innerHeight*0.58,2000);z=Math.max(0.4,Math.min(aw/W,ah/H,2.4));apply()};
  const chain=(id,m)=>{const s=new Set();const go=x=>{for(const y of (m[x]||[]))if(!s.has(y)){s.add(y);go(y)}};go(id);return s};
  function pick(id){
    sel=id;const U=chain(id,up),D=chain(id,down),on=new Set([id,...U,...D]);
    for(const n of b.nodes){gs[n.id].style.opacity=on.has(n.id)?1:0.22;gs[n.id].firstChild.setAttribute("stroke-width",n.id===id?3:1)}
    lines.forEach(l=>l.style.opacity=(on.has(l.dataset.a)&&on.has(l.dataset.c))?1:0.15);
    const n=byId[id];pan.textContent="";pan.append(el("h4",{textContent:"Locus "+n.label,style:"margin:0 0 4px"}),
      el("p",{className:"small",textContent:"Later than: "+([...D].map(x=>byId[x].label).join(", ")||"nothing recorded")+" \u2014 Earlier than: "+([...U].map(x=>byId[x].label).join(", ")||"nothing recorded")}));
    const pre=el("pre",{textContent:"Loading the context sheet\u2026"});pan.append(pre);
    api("/api/tools/run",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({tool:"exc_context",params:{locus:n.members[0]}})}).then(r=>r.json()).then(r=>{if(sel===id)pre.textContent=r.blocks[0].text}).catch(e=>{if(sel===id)pre.textContent=e.message})}
  for(const n of b.nodes){gs[n.id].onclick=()=>pick(n.id);gs[n.id].onkeydown=e=>{if(e.key==="Enter"||e.key===" "){e.preventDefault();pick(n.id)}}}
  sc.append(svg);
  const bar=el("div",{className:"mxbar"},
    el("button",{type:"button",textContent:"+",title:"Zoom in",onclick:()=>{z=Math.min(z*1.25,5);apply()}}),
    el("button",{type:"button",textContent:"\u2212",title:"Zoom out",onclick:()=>{z=Math.max(z/1.25,0.25);apply()}}),
    el("button",{type:"button",textContent:"Fit",title:"Fit the window",onclick:fit}),
    el("button",{type:"button",textContent:"Show all",title:"Clear the highlight",onclick:()=>{sel=null;for(const n of b.nodes){gs[n.id].style.opacity=1;gs[n.id].firstChild.setAttribute("stroke-width",1)}lines.forEach(l=>l.style.opacity=1);pan.textContent="";pan.append(el("p",{className:"small",textContent:"Tap a locus to see what is above and below it, and its context sheet."}))}}),
    el("button",{type:"button",textContent:"Save picture",title:"Save the matrix as an SVG picture",onclick:()=>{const c=svg.cloneNode(true);c.setAttribute("width",W);c.setAttribute("height",H);c.querySelectorAll("[style]").forEach(e=>e.removeAttribute("style"));
      const key=svgEl("g");let y=H+8;const full=svgEl("svg",{xmlns:SVGNS,width:W,height:H+16+14*(b.phases.length+1),viewBox:`0 0 ${W} ${H+16+14*(b.phases.length+1)}`,"font-family":"sans-serif","font-size":"10"});
      full.append(svgEl("rect",{width:"100%",height:"100%",fill:"#fff"}),...c.childNodes);
      const t0=svgEl("text",{x:pad,y:y+4,fill:"#555"});t0.textContent="Rectangle = deposit, oval = cut, dashed = cuts";full.append(t0);
      b.phases.forEach((p,i)=>{const yy=y+16+i*14;full.append(svgEl("rect",{x:pad,y:yy-9,width:10,height:10,fill:p.color,stroke:"#222"}));const tt=svgEl("text",{x:pad+16,y:yy});tt.textContent="phase "+(p.name||"(none)");full.append(tt)});
      saveBlob(new Blob([new XMLSerializer().serializeToString(full)],{type:"image/svg+xml"}),"harris_matrix.svg")}}));
  const key=el("p",{className:"small",textContent:"Rectangle = deposit, oval = cut, dashed line = cuts. Colour = phase: "+b.phases.map(p=>(p.name||"(none)")).join(", ")+"."});
  const left=el("div",{className:"mxd"},bar,sc,key);pan.append(el("p",{className:"small",textContent:"Tap a locus to see what is above and below it, and its context sheet."}));
  box.append(el("div",{className:"mx"},left,pan));requestAnimationFrame(fit);window.addEventListener("resize",fit,{once:true})}
function tlShow(box,res){
  box.textContent="";
  for(const b of res.blocks){
    if(b.type==="text")box.append(el("pre",{textContent:b.text}));
    else if(b.type==="note")box.append(el("p",{className:"small",textContent:b.text}));
    else if(b.type==="matrix")drawMatrix(b,box);
    else if(b.type==="table"){
      const t=el("table",{}),h=el("tr",{});for(const c of b.columns)h.append(el("th",{textContent:c}));t.append(el("thead",{},h));
      const tb=el("tbody",{});for(const r of b.rows){const tr=el("tr",{});for(const c of r)tr.append(el("td",{textContent:c}));tb.append(tr)}
      t.append(tb);if(b.note)box.append(el("p",{className:"small",textContent:b.note}));
      box.append(el("div",{className:"tw"},t))}}
}
let tlSeq=0;
async function tlRun(t,vals,out,btn){
  const my=++tlSeq;if(btn)btn.disabled=true;out.textContent="";out.append(el("p",{className:"small",textContent:"Running on the Toolkit computer\u2026"}));
  try{const r=await api("/api/tools/run",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({tool:t.id,params:vals()})});const j=await r.json();if(my!==tlSeq)return;tlShow(out,j)}
  catch(e){if(my!==tlSeq)return;out.textContent="";out.append(el("div",{className:"msg bad",textContent:e.message}))}
  if(btn)btn.disabled=false}
function showChips(plugin){
  const chips=$("avchips");chips.textContent="";
  for(const t of TOOLS.filter(x=>x.plugin===plugin)){const b=el("button",{type:"button",disabled:!t.available,title:t.available?t.about:t.why,textContent:t.name,onclick:()=>openTool(t)});b.dataset.id=t.id;chips.append(b)}}
async function openPlugin(name,again){
  if(!again&&!TOOLS.some(t=>t.plugin===name&&t.available)){await loadTools();return openPlugin(name,true)}   // the answer may be out of date: ask once more
  curPlugin=name;curTool=null;showChips(name);centerView("analysis");
  if(document.documentElement.classList.contains("ph")&&pane!=="center")showPane("center");
  const first=TOOLS.find(t=>t.plugin===name&&t.available);
  $("avp").textContent="";$("avout").textContent="";
  if(first)openTool(first);else $("avout").append(el("div",{className:"msg bad",textContent:(TOOLS.find(t=>t.plugin===name)||{}).why||"Nothing here can run on this table."}))}
function openTool(t){
  curTool=t;curPlugin=t.plugin;if($("avchips").dataset.p!==t.plugin){showChips(t.plugin);$("avchips").dataset.p=t.plugin}
  centerView("analysis");
  if(document.documentElement.classList.contains("ph")&&pane!=="center")showPane("center");
  document.querySelectorAll("#avchips button").forEach(b=>b.classList.toggle("on",b.dataset.id===t.id));
  const row=$("avp");row.textContent="";const out=$("avout");out.textContent="";
  row.append(el("p",{className:"small",style:"flex:1 1 100%;margin:0",textContent:t.about}));
  const sel={};
  for(const p of t.params){const s=el("select",{});for(const c of p.choices)s.append(el("option",{value:c,textContent:c}));if(p.default!=null)s.value=p.default;sel[p.name]=s;row.append(el("div",{className:"fld"},el("label",{textContent:p.label}),s))}
  const runIt=()=>tlRun(t,()=>Object.fromEntries(Object.entries(sel).map(([k,v])=>[k,v.value])),out,null);
  for(const k in sel)sel[k].onchange=runIt;
  runIt()}
function renderTools(list){
  TOOLS=list;const box=$("toollist");box.textContent="";$("toolsec").hidden=!list.length;$("cv").hidden=!list.length;
  const fields=[...new Set(list.map(t=>t.field))].sort();
  for(const f of fields){
    const plugins=[...new Set(list.filter(t=>t.field===f).map(t=>t.plugin))].sort();
    const det=el("details",{className:"hwf"},el("summary",{},(ATI[f]||"")+" "+f+" ",el("span",{className:"pill",textContent:String(plugins.length)})));
    for(const pl of plugins){
      const ts=list.filter(t=>t.plugin===pl),ok=ts.filter(t=>t.available).length;
      det.append(el("button",{type:"button",className:"hwd",onclick:()=>openPlugin(pl)},el("b",{textContent:pl}),
        el("small",{textContent:ok?ok+" of "+ts.length+" tools can run on this table":ts[0].why})))}
    box.append(det)}
  if(curPlugin&&!list.some(t=>t.plugin===curPlugin)){curPlugin=null;curTool=null;$("avchips").textContent=""}
  else if(curPlugin){showChips(curPlugin);if(curTool)document.querySelectorAll("#avchips button").forEach(b=>b.classList.toggle("on",b.dataset.id===curTool.id))}
  if(!list.length&&$("p-center").classList.contains("an"))centerView("table")}
let tlP=null,tlAgain=false;
function loadTools(){if(tlP){tlAgain=true;return tlP}
  tlP=(async()=>{try{await loadToolsNow()}finally{tlP=null;if(tlAgain){tlAgain=false;loadTools()}}})();return tlP}
async function loadToolsNow(){
  if(!token||!navigator.onLine){$("toolsec").hidden=true;$("cv").hidden=true;if($("p-center").classList.contains("an"))centerView("table");return}
  try{renderTools(await (await api("/api/tools")).json())}catch(e){$("toolsec").hidden=true;$("cv").hidden=true;if($("p-center").classList.contains("an"))centerView("table")}}
async function shrink(file){
  let bmp;
  try{bmp=await createImageBitmap(file,{imageOrientation:"from-image"})}
  catch(e){bmp=await new Promise((ok,no)=>{const i=new Image();i.onload=()=>ok(i);i.onerror=()=>no(new Error("Could not read the picture"));i.src=URL.createObjectURL(file)})}
  const w=bmp.width||bmp.naturalWidth,h=bmp.height||bmp.naturalHeight,s=Math.min(1,1600/Math.max(w,h));
  const c=document.createElement("canvas");c.width=Math.max(1,Math.round(w*s));c.height=Math.max(1,Math.round(h*s));
  c.getContext("2d").drawImage(bmp,0,0,c.width,c.height);
  return new Promise((ok,no)=>c.toBlob(b=>b?ok(b):no(new Error("Could not process the picture")),"image/jpeg",0.85));
}
function thumbs(){const b=$("thumbs");b.textContent="";photos.forEach((p,i)=>b.append(el("div",{},el("img",{src:p.url}),el("button",{type:"button",textContent:"\u00d7",onclick:()=>{URL.revokeObjectURL(p.url);photos.splice(i,1);thumbs()}}))))}
async function addPhotos(files){
  for(const f of files){if(photos.length>=10){say("smsg","At most 10 photos per record.",1);break}
    try{const blob=await shrink(f);photos.push({blob,url:URL.createObjectURL(blob)})}catch(e){say("smsg",e.message,1)}}
  thumbs();
}
$("cam").onchange=async e=>{await addPhotos([...e.target.files]);e.target.value=""};
$("gal").onchange=async e=>{await addPhotos([...e.target.files]);e.target.value=""};
function clearForm(keep){
  document.querySelectorAll("#form [data-f]").forEach(i=>{
    if(!keep)i.value="";else if(i.dataset.f==="Sample_ID")i.value=i.value.replace(/(\d+)(\D*)$/,(m,d,r)=>String(+d+1).padStart(d.length,"0")+r);
  });
  photos.forEach(p=>URL.revokeObjectURL(p.url));photos=[];thumbs();attachments=[];renderAtts();editCid=null;editOrig=null;gps=null;say("locmsg","");
}
$("clear").onclick=()=>clearForm(false);
$("save").onclick=async()=>{
  if(!dbOK){say("smsg","This browser cannot keep data on the device (private window?).",1);return}
  const v=values();
  if(!Object.keys(v).length&&!photos.length&&!attachments.length){say("smsg","Nothing to save yet.",1);return}
  if(gps!==null)v.GPS_accuracy_m=String(gps);
  const now=new Date();v.Collected_at=editOrig&&editOrig.values.Collected_at||now.toISOString();
  const cid=editCid||uid(),rec={cid,created:v.Collected_at,values:v,photos:photos.map((p,i)=>cid+"-p"+i),
    attach:attachments.map((a,i)=>({id:cid+"-a"+i,name:a.name,size:a.blob.size}))};
  try{
    await tx(["queue","photos"],"readwrite",t=>{
      if(editOrig)blobIds(editOrig).forEach(b=>t.objectStore("photos").delete(b));           // a record that is edited again: its old pictures and files go
      t.objectStore("queue").put(rec);
      photos.forEach((p,i)=>t.objectStore("photos").put({pid:rec.photos[i],blob:p.blob}));
      attachments.forEach((a,i)=>t.objectStore("photos").put({pid:rec.attach[i].id,blob:a.blob}));});
  }catch(e){say("smsg","Could not save on this device: "+e.message,1);return}
  keepStorage();
  clearForm($("keep").checked&&!editCid);
  const n=(await queue()).length;say("smsg",`Saved on this device. ${n} waiting to be sent.`);renderQueue();
  if(token&&navigator.onLine)sync();
};

/* ---------- files attached to a record (any kind) ---------- */
const MAXFILE=50*1024*1024;
const blobIds=r=>[...(r.photos||[]),...(r.attach||[]).map(a=>a.id),...(r.blobId?[r.blobId]:[])];
const sizeText=n=>n>=1048576?(n/1048576).toFixed(1)+" MB":Math.max(1,Math.round(n/1024))+" KB";
function renderAtts(){
  const b=$("atts");b.textContent="";
  attachments.forEach((a,i)=>b.append(el("div",{className:"item"},el("div",{className:"t"},el("div",{textContent:"\u{1F4CE} "+a.name}),el("div",{className:"small",textContent:sizeText(a.blob.size)})),
    el("button",{type:"button",textContent:"\u00d7",onclick:()=>{attachments.splice(i,1);renderAtts()}}))));
}
$("attf").onchange=e=>{
  for(const f of e.target.files){
    if(attachments.length>=20){say("smsg","At most 20 files per record.",1);break}
    if(f.size>MAXFILE){say("smsg",f.name+" is larger than 50 MB: too big to attach.",1);continue}
    attachments.push({blob:f,name:f.name})}
  e.target.value="";renderAtts();
};
/* ask the browser to keep this data (waiting records must not be cleared when the phone is low on space) */
async function keepStorage(){try{if(navigator.storage&&navigator.storage.persist&&!(await navigator.storage.persisted()))await navigator.storage.persist()}catch(e){}storInfo()}
async function storInfo(){
  try{
    let t="";
    if(navigator.storage&&navigator.storage.persisted){t=(await navigator.storage.persisted())?"Storage on this device is protected from automatic clearing. ":"The browser may clear this storage if the phone runs low on space: keep a backup file of anything waiting. "}
    if(navigator.storage&&navigator.storage.estimate){const e=await navigator.storage.estimate();if(e&&e.usage!==undefined)t+="Used by this app: "+sizeText(e.usage)+"."}
    $("stor").textContent=t;
  }catch(e){}
}

/* ---------- Waiting to send ---------- */
async function renderQueue(){
  const q=await queue(),box=$("qlist");box.textContent="";
  storInfo();
  if(!q.length){box.append(el("p",{className:"small",textContent:"Nothing waiting."}));return}
  for(const r of q.slice().reverse()){
    const isEdit=r.kind==="edit",isFile=r.kind==="file";
    const title=isFile?"\u{1F4C4} "+r.name:isEdit?"\u270E "+r.sid+": "+Object.keys(r.values).join(", "):(r.values.Sample_ID||Object.values(r.values)[0]||r.cid);
    const del=el("button",{textContent:"Delete"});let armed=0;
    del.onclick=async()=>{
      if(!armed){armed=1;del.textContent="Sure?";setTimeout(()=>{armed=0;del.textContent="Delete"},3000);return}
      await tx(["queue","photos"],"readwrite",t=>{t.objectStore("queue").delete(r.cid);blobIds(r).forEach(p=>t.objectStore("photos").delete(p))});
      if(editCid===r.cid)clearForm(false);renderQueue();queue();
    };
    const sub=new Date(r.created).toLocaleString()+(isFile?"  \u00b7  "+sizeText(r.size)+", will be imported by the Toolkit":"")+(r.photos.length?"  \u00b7  "+r.photos.length+" photo(s)":"")+((r.attach||[]).length?"  \u00b7  "+r.attach.length+" file(s)":"")+(r.conflicts?"  \u00b7  \u26A0 changed on the PC meanwhile":"")+(r.error?"  \u00b7  "+r.error:"");
    const btns=[del];
    if(r.conflicts){const rb=el("button",{textContent:"Resolve",className:"primary"});rb.onclick=()=>openConflicts(r.cid);btns.unshift(rb)}
    if(!isEdit&&!isFile){const eb=el("button",{textContent:"Edit"});eb.onclick=()=>editQueued(r.cid);btns.unshift(eb)}
    if(r.error&&(isEdit||isFile)){const rt=el("button",{textContent:"Retry"});rt.onclick=async()=>{delete r.error;await tx("queue","readwrite",t=>t.objectStore("queue").put(r));sync()};btns.unshift(rt)}
    box.append(el("div",{className:"item"},el("div",{className:"t"},el("div",{textContent:title}),el("div",{className:"small",textContent:sub})),...btns));
  }
}
/* a record that is still waiting can be corrected before it is sent */
async function editQueued(cid){
  const r=(await queue()).find(x=>x.cid===cid);if(!r||r.kind)return;
  if(Object.keys(values()).length||photos.length||attachments.length){if(editCid!==cid){toast("The form has something in it. Save or clear it first.");return}}
  fields=fields.slice();for(const k of Object.keys(r.values))if(k!=="Collected_at"&&k!=="GPS_accuracy_m"&&!fields.includes(k))fields.push(k);
  saveFields();renderForm();
  document.querySelectorAll("#form [data-f]").forEach(i=>{i.value=r.values[i.dataset.f]||""});
  photos.forEach(p=>URL.revokeObjectURL(p.url));photos=[];attachments=[];
  for(const pid of r.photos){const p=await tx("photos","readonly",t=>t.objectStore("photos").get(pid));if(p)photos.push({blob:p.blob,url:URL.createObjectURL(p.blob)})}
  for(const a of r.attach||[]){const p=await tx("photos","readonly",t=>t.objectStore("photos").get(a.id));if(p)attachments.push({blob:p.blob,name:a.name})}
  thumbs();renderAtts();editCid=r.cid;editOrig=r;
  openSecOpen("manual");say("smsg","Editing a waiting record. Save replaces it; Clear leaves it as it was.");
  $("form").scrollIntoView({block:"start"});
}
function openSecOpen(n){const b=document.querySelector(`.sec[data-sec=${n}]`);if(!b.classList.contains("open"))b.querySelector(".bar").click()}

/* edits that clash with a change made on the PC: the person picks, cell by cell */
let confCid=null,picks={};
async function openConflicts(cid){
  const q=(await queue()).filter(r=>r.kind==="edit"&&r.conflicts);
  const rec=cid?q.find(r=>r.cid===cid):q[0];
  if(!rec){$("conf").hidden=true;return}
  confCid=rec.cid;picks={};const box=$("cbody");box.textContent="";
  box.append(el("p",{textContent:"Row "+rec.sid,style:"font-weight:600"}));
  for(const [col,c] of Object.entries(rec.conflicts)){
    picks[col]="theirs";
    const bt=el("button",{className:"on"},el("small",{textContent:"Keep the PC's"}),c.theirs===""?"(empty)":c.theirs);
    const bm=el("button",{},el("small",{textContent:"Keep mine"}),c.mine===""?"(empty)":c.mine);
    const pick=w=>{picks[col]=w;bt.classList.toggle("on",w==="theirs");bm.classList.toggle("on",w==="mine")};
    bt.onclick=()=>pick("theirs");bm.onclick=()=>pick("mine");
    box.append(el("div",{className:"cfl"},el("b",{textContent:col}),el("div",{className:"opts"},bt,bm)));
  }
  $("conf").hidden=false;
}
$("claterb").onclick=()=>{$("conf").hidden=true;renderQueue()};
$("capply").onclick=async()=>{
  const rec=(await queue()).find(r=>r.cid===confCid);$("conf").hidden=true;if(!rec)return;
  const nv={},nb={};
  for(const [col,c] of Object.entries(rec.conflicts))if(picks[col]==="mine"){nv[col]=c.mine;nb[col]=c.theirs}
  for(const col of Object.keys(rec.values))if(!rec.conflicts[col]){nv[col]=rec.values[col];nb[col]=rec.base[col]}   // cells that never clashed
  if(!Object.keys(nv).length){
    await tx("queue","readwrite",t=>t.objectStore("queue").delete(rec.cid));toast("Kept the PC's values.");await queue();renderQueue();try{await load()}catch(e){}
  }else{rec.values=nv;rec.base=nb;delete rec.conflicts;await tx("queue","readwrite",t=>t.objectStore("queue").put(rec));await sync()}
  const more=(await queue()).some(r=>r.conflicts);if(more)openConflicts();
};
async function sync(){
  if(syncing)return;
  const items=await queue();
  if(!items.length){say("syncmsg","Nothing waiting.");return}
  if(!navigator.onLine){say("syncmsg",`Offline. ${items.length} waiting; send them when you have a connection.`);return}
  if(!await ask()){say("syncmsg",`${items.length} still waiting (not signed in).`);return}
  syncing=true;$("syncbtn").disabled=true;let sent=0,conflicted=0,edited=false;const problems=[],notes=[];
  try{
    for(const rec of items){
      if(rec.kind==="edit"){
        if(rec.conflicts||rec.error)continue;            // waiting for the person
        say("syncmsg",`Sending ${sent+1} of ${items.length}...`);
        const r=await (await api("/api/edit",{method:"POST",headers:JSONH,body:JSON.stringify({edits:[{cid:rec.cid,sid:rec.sid,index:rec.index,base:rec.base,values:rec.values}]})})).json();
        const s=r.results[0];
        if(s.status==="applied"||s.status==="duplicate"){await tx("queue","readwrite",t=>t.objectStore("queue").delete(rec.cid));sent++;edited=true}
        else if(s.status==="conflict"){rec.conflicts=s.conflicts;await tx("queue","readwrite",t=>t.objectStore("queue").put(rec));conflicted++}
        else{rec.error=s.error||s.status;await tx("queue","readwrite",t=>t.objectStore("queue").put(rec));problems.push(rec.sid+": "+rec.error)}
        continue;
      }
      if(rec.kind==="file"){
        if(rec.error)continue;
        say("syncmsg",`Sending ${sent+1} of ${items.length}: ${rec.name}...`);
        const p=await tx("photos","readonly",t=>t.objectStore("photos").get(rec.blobId));
        if(!p){await tx("queue","readwrite",t=>t.objectStore("queue").delete(rec.cid));continue}
        const r=await sendImport(rec.cid,rec.name,p.blob);
        if(r.status==="imported"||r.status==="duplicate"||r.status==="started"){
          await tx(["queue","photos"],"readwrite",t=>{t.objectStore("queue").delete(rec.cid);t.objectStore("photos").delete(rec.blobId)});
          sent++;edited=true;notes.push(importText(r,rec.name));
        }else{rec.error=r.error||r.status;await tx("queue","readwrite",t=>t.objectStore("queue").put(rec));problems.push(rec.name+": "+rec.error)}
        continue;
      }
      say("syncmsg",`Sending ${sent+1} of ${items.length}...`);
      for(const a of rec.attach||[]){
        const p=await tx("photos","readonly",t=>t.objectStore("photos").get(a.id));
        if(p)await api("/api/attach/"+a.id+"?name="+encodeURIComponent(a.name),{method:"POST",headers:{"Content-Type":"application/octet-stream"},body:p.blob});
      }
      for(const pid of rec.photos){
        const p=await tx("photos","readonly",t=>t.objectStore("photos").get(pid));
        if(p)await api("/api/photo/"+pid,{method:"POST",headers:{"Content-Type":"image/jpeg"},body:p.blob});
      }
      const r=await (await api("/api/append",{method:"POST",headers:JSONH,body:JSON.stringify({rows:[{cid:rec.cid,values:rec.values,photos:rec.photos,attachments:(rec.attach||[]).map(a=>a.id)}]})})).json();
      const s=r.results[0];
      if(s.status==="added"||s.status==="duplicate"){
        await tx(["queue","photos"],"readwrite",t=>{t.objectStore("queue").delete(rec.cid);blobIds(rec).forEach(p=>t.objectStore("photos").delete(p))});
        if(editCid===rec.cid)clearForm(false);
        sent++;if(s.warning)problems.push((rec.values.Sample_ID||"record")+": "+s.warning);
      }else problems.push((rec.values.Sample_ID||"record")+": "+(s.error||s.status));
    }
  }catch(e){problems.push(e.auth?"Signed out. Sign in and press Send again.":e instanceof TypeError?"Lost the connection.":e.message)}
  finally{syncing=false;$("syncbtn").disabled=false}
  const left=(await queue()).length;
  say("syncmsg",`Sent ${sent}. ${left} still waiting.`+(notes.length?"  "+notes.join("  "):"")+(conflicted?`  ${conflicted} need your decision.`:"")+(problems.length?"  "+problems.join("  "):""),problems.length>0||conflicted>0);
  renderQueue();
  if(edited){try{await load()}catch(e){}lastCopy=0;autoCopy()}
  if(conflicted)openConflicts();
}
$("syncbtn").onclick=sync;

/* ---------- Data Table ---------- */
function hue(s){let h=0;for(const c of String(s))h=(h*31+c.charCodeAt(0))%360;return h}
let palette={};
function paint(label){const c=palette[label];return c?`background:${c[0]};color:${c[1]}`:`background:hsl(${hue(label)},45%,38%)`}
function chip(label){return el("span",{className:"chip",textContent:label||"?",style:paint(label)})}
function counts(){
  $("st-total").textContent=`Total: ${cur.all} rows`+(cur.total!==cur.all?` (${cur.total} match)`:"");
  $("st-sel").textContent="Selected: "+sel.size;$("t-sel").textContent=`Selected (${sel.size})`;
  $("tot").textContent=cur.total!==cur.all?`${cur.total} of ${cur.all} rows`:`${cur.all} rows`;
}
function drawTable(){
  const t=$("t");t.textContent="";const {cols,rows,indices}=cur;
  if(!cols.length){counts();$("pg").textContent="";return}
  const h=t.createTHead().insertRow();
  h.append(el("th",{textContent:"\u2610",title:"Select the rows of this page",onclick:selectPage}));
  for(const c of cols)h.append(el("th",{textContent:c+(sortCol===c?(sortDesc?" \u2193":" \u2191"):""),title:"Sort by this column",
    onclick:()=>{if(sortCol===c)sortDesc=!sortDesc;else{sortCol=c;sortDesc=false}page=0;load()}}));
  const b=t.createTBody();
  rows.forEach((r,k)=>{
    const i=indices[k],tr=b.insertRow();tr.classList.toggle("sel",sel.has(i));
    tr.dataset.i=i;hover(tr);
    const cb=el("input",{type:"checkbox",checked:sel.has(i)});
    cb.onclick=e=>{e.stopPropagation();cb.checked?sel.add(i):sel.delete(i);paintSel();counts()};
    tr.insertCell().append(cb);
    for(const c of cols)tr.insertCell().textContent=r[c]??"";
    tint(tr,i);tr.onclick=()=>detail(r,i);
  });
  $("pg").textContent=` page ${page+1} of ${Math.max(1,Math.ceil(cur.total/size))} `;
  counts();drawRight();
}
function tint(tr,i){const a=active&&runs[active],x=a&&a.map.get(i);if(x){const c=palette[x.classification||"UNCLASSIFIED"];if(c)tr.querySelectorAll("td").forEach(td=>{td.style.background=c[0];td.style.color=c[1]})}}
function rowsOf(i){return document.querySelectorAll(`#t tbody tr[data-i="${i}"],#hud tbody tr[data-i="${i}"]`)}
function hover(tr){tr.onmouseenter=()=>rowsOf(tr.dataset.i).forEach(r=>r.classList.add("hov"));tr.onmouseleave=()=>rowsOf(tr.dataset.i).forEach(r=>r.classList.remove("hov"))}
function paintSel(){document.querySelectorAll("#t tbody tr,#hud tbody tr").forEach(r=>{const on=sel.has(+r.dataset.i);r.classList.toggle("sel",on);const c=r.querySelector("input");if(c)c.checked=on})}
/* the right-hand list: one row for each row of the table page, same height, same order, scrolled together */
function drawRight(){
  const t=$("hud");t.textContent="";const {cols,rows,indices}=cur;if(!cols.length)return;
  const a=active&&runs[active],h=t.createTHead().insertRow();
  for(const c of["ID","Classification"])h.append(el("th",{textContent:c,style:"cursor:default"}));
  if(a)h.append(el("th",{textContent:"Conf",style:"cursor:default"}),el("th",{textContent:a.all?"\u{1F3AF}":"\u{1F6A9}",title:a.all?"Schemes that matched":"Flagged for review",style:"cursor:default"}));
  const b=t.createTBody();
  rows.forEach((r,k)=>{
    const i=indices[k],tr=b.insertRow();tr.dataset.i=i;tr.classList.toggle("sel",sel.has(i));hover(tr);
    tr.insertCell().textContent=r.Sample_ID??"";
    const x=a&&a.map.get(i);
    tr.insertCell().append(x?chip(x.classification):"");
    if(a){tr.insertCell().textContent=x&&x.confidence!=null?Number(x.confidence).toFixed(2):"";
      tr.insertCell().textContent=!x?"":a.all?(x.matches?"\u{1F3AF} "+x.matches:"0"):(x.flag?"\u{1F6A9}":"")}
    tint(tr,i);
    tr.onclick=()=>detail(r,i);
  });
}
{const c=$("tw-c"),r=$("tw-r");
 c.addEventListener("scroll",()=>{if(r.scrollTop!==c.scrollTop)r.scrollTop=c.scrollTop});
 r.addEventListener("scroll",()=>{if(c.scrollTop!==r.scrollTop)c.scrollTop=r.scrollTop})}
function summary(){
  const box=$("st-cls");box.textContent="";const a=active&&runs[active];if(!a)return;
  box.append(el("span",{textContent:a.name+": "+a.n+" rows classified:"}));
  const top=Object.entries(a.summary).sort((x,y)=>y[1]-x[1]);
  for(const [k,v] of top.slice(0,8)){const c=chip(k);c.append(" "+v);box.append(c)}
  if(top.length>8)box.append(el("span",{textContent:"+"+(top.length-8)+" more"}));
}
function selectPage(){const all=cur.indices.every(i=>sel.has(i));cur.indices.forEach(i=>all?sel.delete(i):sel.add(i));drawTable()}
$("selpage").onclick=selectPage;$("selnone").onclick=()=>{sel.clear();drawTable()};
function viewIdx(rows,q,sc,desc){   // same rules as the server, for the offline copy
  let idx=rows.map((_,i)=>i);q=(q||"").trim().toLowerCase();
  if(q)idx=idx.filter(i=>Object.values(rows[i]).some(v=>String(v).toLowerCase().includes(q)));
  if(sc){const full=[],empty=[];
    for(const i of idx){const v=rows[i][sc];if(v===undefined||v===null||String(v).trim()===""){empty.push(i);continue}
      const n=Number(v);full.push(Number.isFinite(n)&&String(v).trim()!==""?[0,n,"",i]:[1,0,String(v).toLowerCase(),i])}
    full.sort((a,b)=>a[0]-b[0]||(a[0]===0?a[1]-b[1]:(a[2]<b[2]?-1:a[2]>b[2]?1:0)));if(desc)full.reverse();
    idx=full.map(x=>x[3]).concat(empty)}
  return idx;
}
function showCopy(){
  if(!copy){cur={cols:[],rows:[],indices:[],total:0,all:0};$("t").textContent="";$("pg").textContent="";counts();
    say("tnote",navigator.onLine?"Sign in to see the Data Table.":"Offline, and no copy of the table is kept on this device yet. While online and signed in, open Data Import and keep a copy.");return}
  const idx=viewIdx(copy.rows,$("q").value,sortCol,sortDesc),part=idx.slice(page*size,(page+1)*size);
  cur={cols:copy.columns,rows:part.map(i=>copy.rows[i]),indices:part,total:idx.length,all:copy.rows.length};
  say("tnote","Copy on this device from "+new Date(copy.time).toLocaleString()+" (it updates itself while you are online)."+(active&&runs[active]&&runs[active].old?" Classification shown: your last run, "+new Date(runs[active].time).toLocaleString()+".":""));drawTable();if(active)summary();
}
async function load(){
  if(!token||!navigator.onLine){showCopy();return}
  const qs=new URLSearchParams({page,page_size:size,q:$("q").value.trim(),sort:sortCol,desc:sortDesc});
  const d=await (await api("/api/samples?"+qs)).json();
  cur={cols:d.columns,rows:d.samples,indices:d.indices,total:d.total,all:d.all,locked:d.locked||[]};
  say("tnote","");drawTable();
}
let tt=0,tlTimer=0,nRows=null;
function toolsSoon(){clearTimeout(tlTimer);tlTimer=setTimeout(()=>{loadTools()},1500)}   // after the table stops changing
function toast(msg){const t=$("toast");t.textContent=msg;t.hidden=false;clearTimeout(tt);tt=setTimeout(()=>t.hidden=true,7000)}
async function info(){
  const d=await (await api("/api/info"+(rev!==null?"?since="+rev:""))).json();
  if(rev!==null&&d.revision===rev&&nRows!==null&&d.rows!==nRows){await load();toolsSoon()}   // the row count moved without a revision change
  nRows=d.rows;
  const theirs=(d.changes||[]).filter(c=>c.by!==actor);
  if(rev!==null&&d.revision!==rev){
    await load();
    toolsSoon();                       // the tools' 'table is empty' / 'needs a locus column' answers depend on the table
    if(theirs.length){
      const who=[...new Set(theirs.map(c=>c.by==="pc"?"the PC":"another device"))].join(" and ");
      const rowsC=[...new Set(theirs.filter(c=>c.event==="update"&&c.sid).map(c=>c.sid))],added=theirs.filter(c=>c.event==="samples_added").reduce((n,c)=>n+(c.n||1),0);
      const bits=[];if(rowsC.length)bits.push((rowsC.length>3?rowsC.length+" rows":"row "+rowsC.join(", "))+" changed");if(added)bits.push(added+" added");
      toast("Updated by "+who+": "+(bits.join(", ")||"the table changed"));
      if(D&&!$("detail").hidden&&rowsC.includes(D.sid))rowChanged();
    }
  }
  rev=d.revision;autoCopy();
}
async function refreshAll(){
  try{copy=copy||await kvGet("table")||null}catch(e){}
  if(!token||!navigator.onLine){await restoreRun();showCopy();$("scheme").textContent="";say("rnote",token?"":"Sign in to classify.");$("toolsec").hidden=true;return}
  try{
    const s=await (await api("/api/schemes")).json();$("scheme").textContent="";
    if(s.length>1)$("scheme").append(el("option",{value:"__ALL__",textContent:"\u{1F501} Run All Schemes"}));
    for(const x of s)$("scheme").append(el("option",{value:x.id,textContent:x.name}));
    say("rnote","");await load();rev=(await (await api("/api/info")).json()).revision;autoCopy();loadTools();
  }catch(e){if(e.auth)showCopy();else say("tnote",e.message,1)}
}
$("prev").onclick=()=>{if(page>0){page--;load()}};
$("next").onclick=()=>{if((page+1)*size<cur.total){page++;load()}};
{let tm=null;$("q").oninput=()=>{clearTimeout(tm);tm=setTimeout(()=>{page=0;load()},250)}}

/* ---------- row detail with pictures ---------- */
let D=null;
const isImgVal=v=>/\.(jpe?g|png|gif|webp)$/i.test(String(v||"").trim());
function isImgCol(k,v){return k==="Photo"||(k!=="Files"&&isImgVal(v)&&!String(v).startsWith("field_photos")&&!String(v).startsWith("field_files"))}
function renderFields(editing){
  const b=$("dbody");b.textContent="";const r=D.r,locked=new Set(cur.locked||[]);
  const keys=editing?cur.cols.filter(k=>!(k==="Photo"||D.imgCols.includes(k))):Object.keys(r).filter(k=>k!=="Files"&&!D.imgCols.includes(k)&&r[k]!==""&&r[k]!==null&&r[k]!==undefined);
  for(const k of keys){
    const v=String(r[k]??""),lk=locked.has(k);
    const d=el("div",{className:(v.length>70?"long ":"")+(lk&&editing?"lock":"")},el("small",{textContent:k+(lk&&editing?"  \u{1F512} worked out by the Toolkit":"")}));
    if(editing&&!lk){
      const f=v.length>70||v.includes("\n")?el("textarea",{value:v}):el("input",{type:"text",value:v});
      f.dataset.col=k;f.dataset.orig=v;f.oninput=()=>d.classList.toggle("chg",f.value.trim()!==v);d.append(f);
    }else d.append(el("span",{textContent:v}));
    b.append(d);
  }
}
function setEditing(on){
  D.editing=on;renderFields(on);$("dfoot").hidden=!on;$("dedit").hidden=on||!canEdit();say("dmsg","");
  if(on){const f=$("dbody").querySelector("input,textarea");if(f&&matchMedia("(min-width:760px)").matches)f.focus()}
}
const canEdit=()=>D&&D.i!==undefined&&D.sid!==""&&(cur.cols||[]).length>0;
function rowChanged(){      // the PC (or another device) changed the row that is open
  const fresh=cur.rows[cur.indices.indexOf(D.i)];
  const w=$("dwarn");w.hidden=false;
  if(D.editing){w.textContent="This row was changed on the PC while you are editing. Saving checks every cell you changed and asks you if one of them differs.";return}
  if(fresh&&String(fresh.Sample_ID??"")===D.sid){D.r=fresh;renderFields(false);w.textContent="This row was just changed on the PC. The values below are the new ones."}
  else w.textContent="This row was changed on the PC. Close and open it again to see the new values."
}
$("dedit").onclick=()=>setEditing(true);
$("dcancel").onclick=()=>{$("dwarn").hidden=true;setEditing(false)};
$("dsave").onclick=async()=>{
  if(!dbOK){say("dmsg","This browser cannot keep data on the device.",1);return}
  const base={},values={};
  $("dbody").querySelectorAll("[data-col]").forEach(f=>{const n=f.value.trim();if(n!==f.dataset.orig){base[f.dataset.col]=f.dataset.orig;values[f.dataset.col]=n}});
  if(!Object.keys(values).length){setEditing(false);return}
  const rec={cid:uid(),kind:"edit",created:new Date().toISOString(),sid:D.sid,index:D.i,base,values,photos:[]};
  try{await tx("queue","readwrite",t=>t.objectStore("queue").put(rec))}catch(e){say("dmsg","Could not save on this device: "+e.message,1);return}
  Object.assign(D.r,values);               // show the change at once; the PC confirms it when it answers
  $("dwarn").hidden=true;setEditing(false);drawTable();await queue();
  if(token&&navigator.onLine)await sync();else toast("Saved on this device. It will be sent when you are online.");
};
async function detail(r,i){
  $("dtitle").textContent=r.Sample_ID||"Row";const ph=$("dphotos"),dc=$("dcls");
  ph.textContent="";dc.textContent="";dc.hidden=false;$("detail").hidden=false;$("dwarn").hidden=true;
  const imgCols=[];for(const [k,v] of Object.entries(r))if(v!==""&&v!==null&&v!==undefined&&isImgCol(k,v))imgCols.push(k);
  D={r,i,sid:String(r.Sample_ID??""),editing:false,imgCols};$("dfoot").hidden=true;$("dedit").hidden=!canEdit();renderFields(false);
  // classification of this row
  const a=active&&runs[active],x=a&&a.map.get(i);
  dc.append(el("h4",{textContent:"Classification"}));
  if(a&&!a.all&&x){
    const bx=el("div",{className:"dbest"},chip(x.classification));
    if(x.confidence!=null)bx.append(el("span",{className:"small",textContent:"confidence "+Number(x.confidence).toFixed(2)}));
    if(x.flag)bx.append(el("span",{textContent:"\u{1F6A9} flagged for review"}));
    bx.append(el("span",{className:"small",textContent:a.name}));dc.append(bx);
  }else if(i!==undefined&&token&&navigator.onLine&&(!a||a.all)){
    dc.append(el("div",{className:"small",textContent:"Checking every scheme..."}));
    try{
      const d=await (await api("/api/classify_row?index="+i)).json();Object.assign(palette,d.colors||{});dc.textContent="";dc.append(el("h4",{textContent:"Classification  all schemes"}));
      const bx=el("div",{className:"dbest"},chip(d.best||"UNCLASSIFIED"));
      if(d.best)bx.append(el("span",{className:"small",textContent:"confidence "+Number(d.confidence).toFixed(2)}));
      bx.append(el("span",{className:"small",textContent:"\u{1F3AF} "+d.matches+" scheme"+(d.matches===1?"":"s")+" matched"}));dc.append(bx);
      const line=f=>el("div",{className:"drow"},el("span",{className:"s",textContent:f.scheme}),chip(f.classification),el("span",{className:"small",textContent:f.confidence?Number(f.confidence).toFixed(2):""}));
      d.specific.forEach(f=>dc.append(line(f)));d.review.forEach(f=>dc.append(line(f)));
      if(d.other.length){const dt=el("details",{},el("summary",{textContent:`No result from ${d.other.length} other schemes`}));d.other.forEach(f=>dt.append(line(f)));dc.append(dt)}
    }catch(e){dc.textContent="";dc.hidden=true}
  }else if(!a&&!token){dc.hidden=true}
  else dc.append(el("div",{className:"small",textContent:"Not classified yet: choose a scheme and press Run."}));
  // pictures
  if(token&&navigator.onLine){
    const jobs=[];
    for(const c of imgCols){
      if(c==="Photo"){for(const part of String(r.Photo).split(";")){const name=part.trim().split("/").pop();if(/^[A-Za-z0-9_-]{8,64}\.(jpg|png)$/.test(name))jobs.push({cap:"Photo",url:"/api/photofile/"+name})}}
      else if(i!==undefined)jobs.push({cap:c.replace(/_/g," "),url:"/api/rowimage?index="+i+"&col="+encodeURIComponent(c)});
    }
    for(const part of String(r.Files||"").split(";")){
      const name=part.trim().split("/").pop();
      if(/^[A-Za-z0-9_-]{8,64}__[\w. -]{1,120}$/.test(name)){
        const shown=name.split("__").slice(1).join("__");
        ph.append(el("div",{className:"filelink"},el("button",{type:"button",textContent:"\u{1F4CE} "+shown,title:"Download",onclick:async()=>{try{saveBlob(await (await api("/api/attachfile/"+encodeURIComponent(name))).blob(),shown)}catch(e){toast("Could not get the file: "+e.message)}}})));
      }
    }
    for(const jb of jobs){
      try{const blob=await (await api(jb.url)).blob();ph.append(el("figure",{},el("img",{src:URL.createObjectURL(blob)}),el("figcaption",{textContent:jb.cap})))}
      catch(e){ph.append(el("figure",{},el("figcaption",{textContent:jb.cap+": picture not available ("+e.message+")"})))}
    }
  }
}
$("detail").onclick=e=>{if(e.target===$("detail"))$("dclose").click()};
$("dclose").onclick=()=>{if(D)D.editing=false;$("dfoot").hidden=true;$("dphotos").querySelectorAll("img").forEach(i=>URL.revokeObjectURL(i.src));$("detail").hidden=true};

/* ---------- Classification ---------- */
async function restoreRun(){          // offline: show the results of the last run, marked as old
  if(active||busy)return;
  try{const r=await kvGet("lastrun");if(!r||!Array.isArray(r.rows))return;
    Object.assign(palette,r.palette||{});runs={};runs[r.id]={name:r.name,all:r.all,n:r.n,summary:r.summary,map:new Map(r.rows),time:r.time,old:true};active=r.id}
  catch(e){}
}
$("t-all").onclick=()=>{target="all";$("t-all").classList.add("on");$("t-sel").classList.remove("on")};
$("t-sel").onclick=()=>{target="selected";$("t-sel").classList.add("on");$("t-all").classList.remove("on")};
$("run").onclick=async()=>{
  if(busy)return;
  if(!navigator.onLine){say("rnote","Classifying needs a connection to the Toolkit.",1);return}
  if(!await ask())return;
  if(target==="selected"&&!sel.size){say("rnote","Tick some rows in the table first, or choose All.",1);return}
  const id=$("scheme").value,all=id==="__ALL__",name=$("scheme").selectedOptions[0].textContent;
  busy=true;$("run").disabled=true;say("rnote",all?"Running all schemes...":"Classifying...");
  try{
    const body={scheme:id,target};if(target==="selected")body.indices=[...sel];
    let r=await (await api("/api/classify",{method:"POST",headers:JSONH,body:JSON.stringify(body)})).json();
    if(r.job){
      for(;;){
        await new Promise(ok=>setTimeout(ok,700));
        const j=await (await api("/api/classify_job/"+r.job)).json();
        if(j.state==="error")throw new Error(j.error||"The Toolkit could not finish");
        if(j.state==="done"){r=j.result;break}
        say("rnote",`Running all schemes... ${j.done} of ${j.total}`);
      }
    }
    Object.assign(palette,r.colors||{});
    runs={};runs[id]={name:all?"All schemes ("+r.schemes+")":name,all,n:r.results.length,summary:r.summary,
      map:new Map(r.results.map(x=>[x.index,{classification:x.classification,confidence:x.confidence,flag:x.flag_for_review,matches:x.matches}]))};
    active=id;drawTable();summary();
    kvSet("lastrun",{id,name:runs[id].name,all,n:runs[id].n,summary:r.summary,rows:[...runs[id].map],palette:Object.assign({},palette),time:Date.now()}).catch(()=>{});
    say("rnote",all?`${r.schemes} schemes run on ${r.results.length} rows`:`${r.results.length} rows classified`);
  }catch(e){say("rnote","Error: "+e.message,1)}
  finally{busy=false;$("run").disabled=false}
};

/* ---------- import, export, device copy ---------- */
async function sendImport(cid,name,blob){
  return await (await api("/api/import_file?name="+encodeURIComponent(name)+"&cid="+encodeURIComponent(cid),{method:"POST",headers:{"Content-Type":"application/octet-stream"},body:blob})).json();
}
function importText(r,name){
  if(r.status==="imported")return `${name}: ${r.added} rows added`+(r.merged?`, ${r.merged} merged`:"")+".";
  if(r.status==="duplicate")return `${name}: already imported.`;
  if(r.status==="started")return `${name}: ${r.note||"the Toolkit is still working on it."}`;
  return `${name}: ${r.error||r.status}`;
}
$("file").onchange=async e=>{
  const files=[...e.target.files];e.target.value="";
  for(const f of files){
    if(f.size>MAXFILE){say("result",f.name+" is larger than 50 MB: too big for this route.",1);continue}
    const cid=uid();
    if(navigator.onLine&&await ask()){
      try{say("result","Sending "+f.name+"...");const r=await sendImport(cid,f.name,f);say("result",importText(r,f.name),!["imported","duplicate","started"].includes(r.status));if(r.status==="imported")try{await load()}catch(x){}continue}
      catch(err){if(!(err instanceof TypeError)&&!err.auth){say("result","Import failed: "+err.message,1);continue}}     // no connection after all: keep it on the device
    }
    if(!dbOK){say("result","This browser cannot keep data on the device (private window?).",1);continue}
    try{await tx(["queue","photos"],"readwrite",t=>{t.objectStore("queue").put({cid,kind:"file",name:f.name,size:f.size,created:new Date().toISOString(),photos:[],blobId:cid+"-f"});t.objectStore("photos").put({pid:cid+"-f",blob:f})})}
    catch(err){say("result","Could not keep "+f.name+" on this device: "+err.message,1);continue}
    keepStorage();say("result",f.name+" is saved on this device. The Toolkit imports it when you send (Waiting to send).");
  }
  await queue();renderQueue();
};
function csvText(cols,rows){
  const q=v=>{v=String(v??"");return /[",\n\r]/.test(v)?'"'+v.replace(/"/g,'""')+'"':v};
  return "\ufeff"+[cols.map(q).join(","),...rows.map(r=>cols.map(c=>q(r[c])).join(","))].join("\r\n")+"\r\n";
}
function saveBlob(blob,name){const a=el("a",{href:URL.createObjectURL(blob),download:name});document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(a.href),2000)}
$("csv").onclick=async()=>{
  if(navigator.onLine&&await ask()){
    try{saveBlob(await (await api("/api/export.csv")).blob(),"samples.csv");return}
    catch(e){if(!(e instanceof TypeError)){say("result","Error: "+e.message,1);return}}
  }
  // no connection: the copy on this device, plus the new records that are waiting
  try{copy=copy||await kvGet("table")||null}catch(e){}
  const wait=(await queue()).filter(r=>!r.kind);
  if(!copy&&!wait.length){say("result","Nothing to save: no copy of the table is on this device and no record is waiting.",1);return}
  const cols=copy?copy.columns.slice():[],rows=copy?copy.rows.slice():[];
  for(const r of wait){for(const k of Object.keys(r.values))if(!cols.includes(k))cols.push(k);rows.push(r.values)}
  saveBlob(new Blob([csvText(cols,rows)],{type:"text/csv"}),"table-from-this-device.csv");
  say("result",`Saved ${rows.length} rows from this device`+(wait.length?` (${wait.length} waiting record${wait.length>1?"s":""} included)`:"")+(copy?`. The table copy is from ${new Date(copy.time).toLocaleString()}.`:"."));
};

/* the copy of the table on this device: kept up to date by itself while online */
let copying=false,lastCopy=0;
async function saveCopy(){
  let cols=[],rows=[],p=0,total=0;const r0=rev;
  for(;;){const d=await (await api(`/api/samples?page=${p}&page_size=500`)).json();cols=d.columns;total=d.total;rows=rows.concat(d.samples);
    if(rows.length>=d.total||rows.length>=COPYMAX||!d.samples.length)break;p++}
  copy={columns:cols,rows,time:Date.now(),rev:r0,total};await kvSet("table",copy);lastCopy=Date.now();return rows.length;
}
const COPYMAX=20000;
async function autoCopy(){
  if(copying||!token||!navigator.onLine||!dbOK||!reach)return;
  if(copy&&copy.rev===rev&&rev!==null)return;                 // nothing changed since the last copy
  if(Date.now()-lastCopy<60000&&copy)return;
  copying=true;try{await saveCopy()}catch(e){}finally{copying=false}
}
$("offsave").onclick=async()=>{
  if(!navigator.onLine){say("result","You are offline.",1);return}
  if(!await ask())return;
  if(copying){say("result","A copy is already being saved.");return}
  copying=true;
  try{say("result","Saving a copy on this device...");const n=await saveCopy();keepStorage();
    say("result",`Saved ${n} rows on this device`+(n>=COPYMAX?` (at most ${COPYMAX})`:"")+`. It updates itself while you are online. Signing out deletes it.`);
  }catch(e){say("result","Could not save: "+e.message,1)}
  finally{copying=false}
};

/* backup of everything that is waiting, as one file */
const toB64=blob=>new Promise((ok,no)=>{const r=new FileReader();r.onload=()=>ok(String(r.result).split(",")[1]||"");r.onerror=()=>no(r.error);r.readAsDataURL(blob)});
$("bkup").onclick=async()=>{
  const q=await queue();if(!q.length){say("syncmsg","Nothing is waiting, so there is nothing to back up.");return}
  say("syncmsg","Preparing the backup...");
  try{
    const blobs={};
    for(const r of q)for(const id of blobIds(r)){const p=await tx("photos","readonly",t=>t.objectStore("photos").get(id));if(p)blobs[id]={type:p.blob.type,data:await toB64(p.blob)}}
    const d=new Date(),pad=n=>String(n).padStart(2,"0"),stamp=`${d.getFullYear()}${pad(d.getMonth()+1)}${pad(d.getDate())}-${pad(d.getHours())}${pad(d.getMinutes())}`;
    saveBlob(new Blob([JSON.stringify({tk_backup:1,time:d.toISOString(),items:q,blobs})],{type:"application/json"}),"toolkit-waiting-"+stamp+".json");
    say("syncmsg",`Backup saved: ${q.length} item${q.length>1?"s":""}. Keep the file somewhere safe.`);
  }catch(e){say("syncmsg","Could not make the backup: "+e.message,1)}
};
$("rest").onchange=async e=>{
  const f=e.target.files[0];e.target.value="";if(!f)return;
  try{
    const d=JSON.parse(await f.text());
    if(!d||d.tk_backup!==1||!Array.isArray(d.items))throw new Error("This is not a backup made by this app");
    const have=new Set((await queue()).map(r=>r.cid));let n=0,skip=0;
    for(const r of d.items){
      if(!r||typeof r.cid!=="string"||!/^[A-Za-z0-9_-]{8,64}$/.test(r.cid)||typeof r.values!=="object"&&r.kind!=="file"){skip++;continue}
      if(have.has(r.cid)){skip++;continue}
      const ids=blobIds(r);const bl=ids.map(id=>{const b=(d.blobs||{})[id];if(!b)return null;const bin=atob(b.data),u=new Uint8Array(bin.length);for(let i=0;i<bin.length;i++)u[i]=bin.charCodeAt(i);return{pid:id,blob:new Blob([u],{type:b.type||"application/octet-stream"})}}).filter(Boolean);
      await tx(["queue","photos"],"readwrite",t=>{t.objectStore("queue").put(r);bl.forEach(x=>t.objectStore("photos").put(x))});n++;
    }
    await queue();renderQueue();say("syncmsg",`Restored ${n} item${n!==1?"s":""}`+(skip?`; ${skip} skipped (already waiting or not valid).`:"."));
  }catch(err){say("syncmsg","Could not restore: "+err.message,1)}
};
setInterval(()=>{probe();if(token&&navigator.onLine&&reach)info().catch(()=>{})},3000);

/* ---------- installable app, offline start-up ---------- */
/* the Install button shows only where installing can work */
const IOS=/iPhone|iPad|iPod/.test(navigator.userAgent)||(navigator.platform==="MacIntel"&&navigator.maxTouchPoints>1);
let STABLE=false;     // true when the Toolkit says this page is on the person's fixed address
function installUi(){
  const standalone=matchMedia("(display-mode: standalone)").matches||navigator.standalone;
  const can=!standalone&&window.isSecureContext&&STABLE&&(deferred||IOS);
  $("install").hidden=!can;
  if(!standalone&&window.isSecureContext&&!STABLE)say("inmsg","This address is temporary, so the app cannot be installed from it. Use the page in the browser. To install the app, set a fixed address in the Toolkit's Server console (ngrok section).");
  else say("inmsg","");
}
fetch("/api/status").then(r=>r.json()).then(d=>{STABLE=!!d.stable;installUi()}).catch(()=>{});
window.addEventListener("beforeinstallprompt",e=>{e.preventDefault();deferred=e;installUi()});
window.addEventListener("appinstalled",()=>{deferred=null;installUi();toast("Installed. Open it from your home screen or app list.")});
async function installDiag(){        // which part of "installable" is missing, in words
  const out=[];
  try{const m=await fetch("/manifest.webmanifest",{cache:"no-store"});const j=await m.json();
    if(!m.ok||!j.start_url)out.push("the app description could not be read")}catch(e){out.push("the app description could not be read (a tunnel warning page may be in the way)")}
  try{const r=await fetch("/icon-512.png",{cache:"no-store"});if(!r.ok||!/image\/png/.test(r.headers.get("content-type")||""))out.push("the app icon could not be loaded")}catch(e){out.push("the app icon could not be loaded")}
  try{const reg=await navigator.serviceWorker.getRegistration();if(!reg||!reg.active)out.push("the offline helper is not active yet; reload the page once")}catch(e){out.push("the offline helper is not available")}
  return out;
}
$("install").onclick=async()=>{
  if(deferred){
    const d=deferred;deferred=null;
    const late=setTimeout(async()=>{
      const bad=await installDiag();
      say("inmsg",(bad.length?"Found: "+bad.join("; ")+". ":"Nothing is missing on this page. ")+"If no window appeared, Chrome may already have this app installed (check chrome://apps), or it paused its offer: use the install icon at the right end of the address bar, or the menu (three dots), then Cast, save and share, then Install page as app.",bad.length>0)},1500);
    try{d.prompt();const c=await d.userChoice;clearTimeout(late);installUi();say("inmsg",c.outcome==="accepted"?"Installing...":"Not installed. Chrome may wait a while before offering again; the menu (three dots) still has Install.")}
    catch(e){clearTimeout(late);say("inmsg","The browser refused to show the install window: "+e.message,1)}
    return}
  if(IOS)say("inmsg","Tap the Share button in Safari, then Add to Home Screen.")
};
installUi();
async function setupOffline(){
  const o=$("offl");
  if(!window.isSecureContext||!("serviceWorker" in navigator)){
    o.textContent="Offline start-up and location need a secure (https) address, and this one is not. Open the Toolkit's ngrok address once to install the app. Until then, keep this page open while you are out of range.";return}
  try{await navigator.serviceWorker.register("/sw.js");await navigator.serviceWorker.ready;
    o.textContent="Offline start-up is ready: the app opens without a connection. Records are kept on this device until you send them."}
  catch(e){o.textContent="Offline start-up could not be set up: "+e.message}
}
window.addEventListener("online",()=>{net();refreshAll();if(token)sync()});window.addEventListener("offline",()=>{net();refreshAll()});

/* phone or desktop layout: follows the screen until the person presses the button in the header */
let viewMode=null;try{viewMode=localStorage.getItem("tk_view")}catch(e){}
const narrow=matchMedia("(max-width:759px)");
function applyView(){
  const ph=viewMode==="phone"?true:viewMode==="desktop"?false:narrow.matches;
  document.documentElement.classList.toggle("ph",ph);
  // a phone asked for the desktop layout gets a wider page, like the browser's own "Desktop site"
  document.querySelector('meta[name=viewport]').content=(viewMode==="desktop"&&screen.width<760)?"width=1100,viewport-fit=cover":"width=device-width,initial-scale=1,viewport-fit=cover";
  const b=$("view");b.textContent=ph?"\u{1F4F1}":"\u{1F5A5}\uFE0F";
  b.title=ph?"Showing the phone view. Tap for the desktop view.":"Showing the desktop view. Tap for the phone view.";
}
let fold={l:false,r:false};try{Object.assign(fold,JSON.parse(localStorage.getItem("tk_fold")||"{}"))}catch(e){}
function applyFold(){
  $("panes").classList.toggle("fl",!!fold.l);$("panes").classList.toggle("fr",!!fold.r);
  const set=(id,folded,openChar,shutChar,name)=>{const b=$(id);b.textContent=folded?shutChar:openChar;b.title=(folded?"Show the ":"Fold the ")+name+" panel";b.setAttribute("aria-expanded",String(!folded));b.setAttribute("aria-label",b.title)};
  set("foldl",fold.l,"\u2039","\u203A","Add data");set("foldr",fold.r,"\u203A","\u2039","Classification");
}
for(const[k,id]of[["l","foldl"],["r","foldr"]])$(id).onclick=()=>{fold[k]=!fold[k];try{localStorage.setItem("tk_fold",JSON.stringify(fold))}catch(e){}applyFold()};
applyFold();
$("view").onclick=()=>{viewMode=document.documentElement.classList.contains("ph")?"desktop":"phone";try{localStorage.setItem("tk_view",viewMode)}catch(e){}applyView()};
narrow.addEventListener("change",applyView);
applyView();
net();setToken(token);renderForm();queue();setupOffline();refreshAll();
{let t=null;try{t=localStorage.getItem("tk_pane")}catch(e){}
 showPane(t||(matchMedia("(pointer:coarse)").matches?"left":"center"))}
</script></body></html>
"""


SW_JS = r"""const V = "tk-field-__VER__";
const SHELL = ["/", "/manifest.webmanifest", "/icon-192.png"];
const OPTIONAL = ["/vendor/godirect.js"];
async function fetchShell(u) {                       // keep only OUR page, never e.g. a tunnel's warning page
  const r = await fetch(u, {cache: "no-store"});
  if (!r.ok || (u === "/" && r.headers.get("X-Toolkit-App") !== "field")) throw new Error("not the Toolkit: " + u);
  return r;
}
self.addEventListener("install", e => e.waitUntil((async () => {
  const c = await caches.open(V);
  for (const u of SHELL) await c.put(u, await fetchShell(u));
  for (const u of OPTIONAL) {                        // fine if a build lacks it; never cache a tunnel's HTML page in its place
    try { const r = await fetch(u, {cache: "no-store"}); if (r.ok && /javascript/.test(r.headers.get("content-type") || "")) await c.put(u, r); } catch (e) {}
  }
  await self.skipWaiting();
})()));
self.addEventListener("activate", e => e.waitUntil((async () => {
  for (const k of await caches.keys()) if (k !== V) await caches.delete(k);
  await self.clients.claim();
})()));
self.addEventListener("fetch", e => {
  const u = new URL(e.request.url);
  if (e.request.method !== "GET" || u.origin !== location.origin || u.pathname.startsWith("/api/")) return;   // data is never cached here
  if (e.request.mode === "navigate") {
    e.respondWith(fetchShell("/").then(async r => { (await caches.open(V)).put("/", r.clone()); return r; })
                  .catch(() => caches.match("/")));
    return;
  }
  e.respondWith(caches.match(e.request).then(m => m || fetch(e.request)));
});
"""


def _make_icon(n):
    """A plain PNG icon (ring and dot) made without any imaging library."""
    import zlib
    import struct
    bg, ring, dot = (30, 42, 58), (125, 179, 255), (255, 255, 255)
    c = n / 2.0
    r_out, r_in, r_dot = 0.34 * n, 0.25 * n, 0.11 * n
    rows = []
    for y in range(n):
        row = bytearray(b"\x00")
        for x in range(n):
            d = ((x + .5 - c) ** 2 + (y + .5 - c) ** 2) ** 0.5
            row += bytes(dot if d < r_dot else ring if r_in < d < r_out else bg)
        rows.append(bytes(row))

    def chunk(kind, data):
        body = kind + data
        return struct.pack(">I", len(data)) + body + struct.pack(">I", zlib.crc32(body) & 0xffffffff)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", n, n, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(b"".join(rows), 6)) + chunk(b"IEND", b""))


_ICONS = {}


def icon_png(n):
    if n not in _ICONS:
        _ICONS[n] = _make_icon(n)
    return _ICONS[n]


MANIFEST = {
    "id": "/", "name": "Scientific Toolkit - field and web access", "short_name": "Toolkit",
    "description": "Collect and view field data for the Scientific Toolkit, with or without a connection.",
    "lang": "en", "orientation": "any", "categories": ["science", "productivity"],
    "start_url": "/", "scope": "/", "display": "standalone",
    "background_color": "#1b1f27", "theme_color": "#1e2a3a",
    "icons": [{"src": "/icon-192.png", "sizes": "192x192", "type": "image/png", "purpose": "any"},
              {"src": "/icon-512.png", "sizes": "512x512", "type": "image/png", "purpose": "any"},
              {"src": "/icon-512.png", "sizes": "512x512", "type": "image/png", "purpose": "maskable"}],
}

ID_RE = re.compile(r"^[A-Za-z0-9_-]{8,64}$")
PHOTO_NAME_RE = re.compile(r"^[A-Za-z0-9_-]{8,64}\.(jpg|png)$")
MAX_PHOTO_BYTES = 15 * 1024 * 1024
MAX_APPEND_BYTES = 2 * 1024 * 1024
MAX_ATTACH_BYTES = 50 * 1024 * 1024                          # one attached file of any type
ATTACH_NAME_RE = re.compile(r"^[A-Za-z0-9_-]{8,64}__[\w. -]{1,120}$")
def safe_filename(name, default="file"):
    """A file name that is safe to keep on disk: letters, digits, space . _ - only; no folders."""
    n = Path(str(name or "").replace("\\", "/")).name
    n = re.sub(r"[^\w. -]", "_", n).strip(" .")[:100]
    return n or default


class ServerModePlugin:
    def __init__(self, main_app):
        self.app = main_app
        self.server_thread = None
        self.uvicorn_server = None
        self.ngrok_tunnel = None
        self._embedded = False
        self.jobs = {}
        self.cf_proc = None
        self.cf_url = None
        self._cf_starting = False
        self._hint_shown = False
        self.running = False
        self.port = 8000
        self.allow_lan = False
        self.password = ""
        self.tokens = {}                 # token -> expiry time
        self.fails = {}                  # client address -> [times of wrong passwords]
        self._tools_cache = None         # (revision, rows) -> the tool list last worked out
        self.revision = 0                # bumped whenever the Data Table changes; the web page polls it
        self.changes = []                # what changed lately: {rev, by, event, sid, n}; lets each device say what the others did
        self._actor = "pc"               # who is changing the table right now ("pc" or a device's id)
        self._ui_q = queue.Queue()       # work for the Tk thread (Tk must not be touched from the server thread)
        self._pump_on = False
        self._announced = False
        self._restart_pending = False
        self._ngrok_starting = False
        self._ngrok_saved = False
        self.window = None
        base = Path(getattr(main_app, "base_dir", None) or Path(__file__).resolve().parents[2])
        self.photo_dir = base / "field_photos"                      # pictures sent from phones
        self.attach_dir = base / "field_files"                      # any other files attached to records
        self.state_file = base / "config" / "server_mode_synced.json"   # which phone records were already added
        self.synced = None                                          # loaded on first use
        self.settings_file = base / "config" / "server_mode_settings.json"
        self.fixed_domain = ""                                      # the person's fixed ngrok address (not a secret)
        try:
            self.fixed_domain = clean_domain(json.loads(self.settings_file.read_text(encoding="utf-8")).get("fixed_domain", "")) or ""
        except Exception:
            pass
        try:
            main_app.data_hub.register_observer(self)
        except Exception:
            pass

    # the data hub calls this on every change of the table
    def on_data_changed(self, event=None, *args):
        self.revision += 1
        sid, n = "", 1
        try:
            rows = self.app.data_hub.get_all()
            if event == "update" and args and isinstance(args[0], int) and 0 <= args[0] < len(rows):
                sid = str(rows[args[0]].get("Sample_ID", ""))
            elif event == "samples_added" and args and isinstance(args[0], int) and 0 <= args[0] < len(rows):
                sid = str(rows[args[0]].get("Sample_ID", ""))
                n = args[1] if len(args) > 1 and isinstance(args[1], int) else 1
        except Exception:
            pass
        self.changes.append({"rev": self.revision, "by": self._actor, "event": str(event), "sid": sid, "n": n})
        del self.changes[:-200]

    # ------------------------------------------------------------------ Tk thread plumbing
    @staticmethod
    def _actor_id(token):
        return hashlib.sha1(token.encode("utf-8")).hexdigest()[:8]

    def _tk_root(self):
        return getattr(self.app, "root", None)

    def run_on_tk(self, fn):
        """Called from the server thread: run fn on the Tk thread."""
        self._ui_q.put(fn)

    def call_on_tk(self, fn):
        """Run fn on the Tk thread and give back a Future for its result."""
        fut = concurrent.futures.Future()

        def job():
            try:
                fut.set_result(fn())
            except Exception as e:
                fut.set_exception(e)
        self._ui_q.put(job)
        return fut

    # Python's cycle collector runs on whichever thread happens to allocate. A closed plugin window leaves Tk
    # Variables and images (e.g. a matplotlib toolbar's) in reference cycles, and freeing those on a server thread
    # crashes Tk. So while the server runs, automatic collection is off and the Tk thread does it (_pump).
    def _gc_to_tk(self):
        if self._tk_root() is not None:
            gc.disable()

    def _collect_on_tk(self):
        if gc.isenabled() or threading.current_thread() is not threading.main_thread():
            return
        due = [g for g, (n, limit) in enumerate(zip(gc.get_count(), gc.get_threshold())) if n > limit]
        if due:
            gc.collect(due[-1])

    def _pump(self):
        self._collect_on_tk()
        try:
            while True:
                self._ui_q.get_nowait()()
        except queue.Empty:
            pass
        except Exception as e:
            print(f"Server Mode: {e}")
        # the server announces itself / ends without Tk being touched from its thread
        if self.uvicorn_server is not None and not self._announced and getattr(self.uvicorn_server, "started", False):
            self._announced = True
            self._on_started()
        if self.server_thread is not None and not self.server_thread.is_alive():
            self.server_thread = None
            self._on_stopped()
        root = self._tk_root()
        if root is not None and (self.running or self.server_thread is not None or self._window_alive()):
            root.after(200, self._pump)
        else:
            self._pump_on = False

    def _ensure_pump(self):
        root = self._tk_root()
        if root is not None and not self._pump_on:
            self._pump_on = True
            root.after(200, self._pump)

    def _window_alive(self):
        try:
            return self.window is not None and bool(self.window.winfo_exists())
        except Exception:
            return False

    # ------------------------------------------------------------------ window
    def show_interface(self):
        if self._embedded:
            try:
                self.app.center.select_console("Server")      # switch to the Server console tab
                return
            except Exception:
                pass
        self.open_window()

    def create_tab(self, parent):
        """The Toolkit's console area asks for the screen here. The server and tunnels keep running when the
        user switches to another console: only this screen is rebuilt when they come back."""
        self._embedded = True
        host = ttk.Frame(parent)
        host.pack(fill=tk.BOTH, expand=True)
        cv = tk.Canvas(host, highlightthickness=0)
        try:
            from ui import theme_colors
            cv.configure(**theme_colors.bg_kw(host))
        except Exception:
            pass
        vs = ttk.Scrollbar(host, orient="vertical", command=cv.yview)
        cv.configure(yscrollcommand=vs.set)
        vs.pack(side=tk.RIGHT, fill=tk.Y)
        cv.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        inner = ttk.Frame(cv)
        wid = cv.create_window((0, 0), window=inner, anchor="nw")
        inner.bind("<Configure>", lambda e: cv.configure(scrollregion=cv.bbox("all")))
        def fit(e):
            cv.itemconfigure(wid, width=e.width)
            def walk(w):
                for c in w.winfo_children():
                    if isinstance(c, ttk.Label) and str(c.cget("wraplength")) not in ("0", ""):
                        c.configure(wraplength=max(200, e.width - 50))
                    walk(c)
            walk(inner)
        cv.bind("<Configure>", fit)

        def wheel(e):
            cv.yview_scroll(-1 if (getattr(e, "num", 0) == 4 or getattr(e, "delta", 0) > 0) else 1, "units")
        for ev in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
            cv.bind(ev, wheel)
            inner.bind(ev, wheel)
        self.window = inner
        self._build_ui()
        self._ensure_pump()
        if self.running:
            self._on_started()

    def open_window(self):
        if self._window_alive():
            self.window.deiconify()
            self.window.lift()
            return
        self.window = tk.Toplevel(self._tk_root())
        self.window.protocol("WM_DELETE_WINDOW", self._on_window_close)
        self.window.title("Server Mode")
        self.window.geometry("620x860")
        self.window.minsize(520, 600)
        self._build_ui()
        self._ensure_pump()
        if self.running:
            self._on_started()

    def _build_ui(self):
        self.status_var = tk.StringVar(value="Server stopped")
        main = ttk.Frame(self.window, padding=10)
        main.pack(fill=tk.BOTH, expand=True)

        sf = ttk.LabelFrame(main, text="Server status", padding=5)
        sf.pack(fill=tk.X, pady=5)
        self.status_label = ttk.Label(sf, textvariable=self.status_var, foreground="red")
        self.status_label.pack(anchor=tk.W)
        self.url_var = tk.StringVar(value=URL_HINT)
        url_row = ttk.Frame(sf)
        url_row.pack(fill=tk.X, pady=(4, 0))
        ttk.Label(sf, text="Address of the server (filled in when it runs):", foreground="#888888").pack(anchor=tk.W, before=url_row)
        ttk.Entry(url_row, textvariable=self.url_var, state="readonly").pack(side=tk.LEFT, fill=tk.X, expand=True)
        self.url_btns = [ttk.Button(url_row, text="Open", command=self._open_browser),
                         ttk.Button(url_row, text="Copy", command=self._copy_url),
                         ttk.Button(url_row, text="QR code for a phone", command=self._show_qr)]
        for b in self.url_btns:
            b.pack(side=tk.LEFT, padx=(3, 0))
            b.config(state=tk.NORMAL if self.running else tk.DISABLED)

        cf = ttk.Frame(main)
        cf.pack(fill=tk.X, pady=5)
        ttk.Label(cf, text="Port:").pack(side=tk.LEFT, padx=5)
        self.port_var = tk.StringVar(value=str(self.port))
        ttk.Entry(cf, textvariable=self.port_var, width=8).pack(side=tk.LEFT, padx=2)
        self.start_btn = ttk.Button(cf, text="Start server", command=self.start_server)
        self.start_btn.pack(side=tk.LEFT, padx=5)
        self.stop_btn = ttk.Button(cf, text="Stop server", command=self.stop_server, state=tk.DISABLED)
        self.stop_btn.pack(side=tk.LEFT, padx=2)

        self.lan_var = tk.BooleanVar(value=self.allow_lan)
        self.lan_var.trace_add("write", lambda *a: self._lan_toggled())
        ttk.Checkbutton(main, text="Allow other computers on my network (LAN)", variable=self.lan_var).pack(anchor=tk.W, pady=(8, 0))
        ttk.Label(main, foreground="#b08a00", wraplength=520, justify=tk.LEFT,
                  text="On a network the connection is not encrypted: use LAN access only on networks you trust. "
                       "Without it, only this computer can connect.").pack(anchor=tk.W)

        pf = ttk.Frame(main)
        pf.pack(fill=tk.X, pady=8)
        ttk.Label(pf, text="Password:").pack(side=tk.LEFT, padx=5)
        self.password_var = tk.StringVar(value=self.password or secrets.token_urlsafe(9))
        ttk.Entry(pf, textvariable=self.password_var, width=24).pack(side=tk.LEFT)
        ttk.Button(pf, text="New", command=lambda: self.password_var.set(secrets.token_urlsafe(9))).pack(side=tk.LEFT, padx=4)
        ttk.Label(main, text="A password is always required, also on this computer. Choose your own or use the generated one.",
                  wraplength=520, justify=tk.LEFT).pack(anchor=tk.W)

        cf = ttk.LabelFrame(main, text="From anywhere on the internet: free tunnel, no account (recommended)", padding=5)
        cf.pack(fill=tk.X, pady=(10, 0))
        ttk.Label(cf, wraplength=540, justify=tk.LEFT,
                  text="Uses Cloudflare's free quick tunnel. No account, no sign-up and no warning page on the phone. "
                       "The address changes every time you start it.").pack(anchor=tk.W)
        cb = ttk.Frame(cf)
        cb.pack(fill=tk.X, pady=3)
        self.cf_btn = ttk.Button(cb, text="Start free tunnel", command=self.start_cf, state=tk.DISABLED)
        self.cf_btn.pack(side=tk.LEFT, padx=3)
        self.cf_stop_btn = ttk.Button(cb, text="Stop tunnel", command=self.stop_cf, state=tk.DISABLED)
        self.cf_stop_btn.pack(side=tk.LEFT, padx=3)
        self.cf_url_var = tk.StringVar(value="Not running")
        ttk.Label(cf, textvariable=self.cf_url_var, foreground="#4a90d9", wraplength=540).pack(anchor=tk.W)

        nf = ttk.LabelFrame(main, text="Alternative: ngrok tunnel (needs a free account; the phone sees a warning page once)", padding=5)
        nf.pack(fill=tk.X, pady=10)
        self.ngrok_token_var = tk.StringVar()
        if HAS_NGROK:
            tf = ttk.Frame(nf)
            tf.pack(fill=tk.X)
            ttk.Label(tf, text="ngrok authtoken:").pack(side=tk.LEFT)
            ttk.Entry(tf, textvariable=self.ngrok_token_var, show="*", width=28).pack(side=tk.LEFT, padx=4)
            self.ngrok_state_var = tk.StringVar()
            ttk.Label(nf, textvariable=self.ngrok_state_var, wraplength=540, justify=tk.LEFT).pack(anchor=tk.W, pady=(4, 0))
            lk = ttk.Frame(nf)
            lk.pack(anchor=tk.W, pady=2)
            for text, url in (("1. Create a free ngrok account", NGROK_SIGNUP_URL), ("2. Copy your authtoken", NGROK_TOKEN_URL)):
                lb = ttk.Label(lk, text=text, foreground="#4a90d9", cursor="hand2", font=("TkDefaultFont", 10, "underline"))
                lb.pack(side=tk.LEFT, padx=(0, 16))
                lb.bind("<Button-1>", lambda e, u=url: webbrowser.open(u))
            ttk.Label(nf, text="The token you paste is used for this session only and is not saved.",
                      foreground="#888888").pack(anchor=tk.W)
            df = ttk.Frame(nf)
            df.pack(fill=tk.X, pady=(6, 0))
            ttk.Label(df, text="Fixed address (optional):").pack(side=tk.LEFT)
            self.ngrok_domain_var = tk.StringVar(value=self.fixed_domain)
            ttk.Entry(df, textvariable=self.ngrok_domain_var, width=38).pack(side=tk.LEFT, padx=4)
            lb = ttk.Label(df, text="Find mine", foreground="#4a90d9", cursor="hand2", font=("TkDefaultFont", 10, "underline"))
            lb.pack(side=tk.LEFT, padx=6)
            lb.bind("<Button-1>", lambda e: webbrowser.open(NGROK_DOMAINS_URL))
            ttk.Label(nf, text=("Your ngrok account has one free address that never changes (like your-name.ngrok-free.dev). "
                                "Paste it here and the phone app can be installed and keeps working after restarts. "
                                "Without it the address is new each time."),
                      foreground="#888888", wraplength=540, justify=tk.LEFT).pack(anchor=tk.W)
            self.ngrok_token_var.trace_add("write", lambda *a: self._update_ngrok_btn())
        else:
            ttk.Label(nf, text="Needs the pyngrok package (Tools > Check dependencies).", foreground="orange").pack(anchor=tk.W)
        br = ttk.Frame(nf)
        br.pack(fill=tk.X, pady=3)
        self.ngrok_btn = ttk.Button(br, text="Start tunnel", command=self.start_ngrok, state=tk.DISABLED)
        self.ngrok_btn.pack(side=tk.LEFT, padx=3)
        self._ngrok_saved = ngrok_token_saved() if HAS_NGROK else False
        self.ngrok_stop_btn = ttk.Button(br, text="Stop tunnel", command=self.stop_ngrok, state=tk.DISABLED)
        self.ngrok_stop_btn.pack(side=tk.LEFT, padx=3)
        self.ngrok_url_var = tk.StringVar(value="Not running")
        ttk.Label(nf, textvariable=self.ngrok_url_var, foreground="#4a90d9").pack(anchor=tk.W)

        pf2 = ttk.LabelFrame(main, text="Phone or tablet in the field", padding=5)
        pf2.pack(fill=tk.X, pady=4)
        ttk.Button(pf2, text="Phone cannot connect? Check", command=self._show_connect_help).pack(anchor=tk.E, side=tk.BOTTOM, pady=(4, 0))
        ttk.Label(pf2, wraplength=540, justify=tk.LEFT,
                  text="Open the address on the phone (scan the QR code), sign in, and use Collect to record samples, "
                       "GPS position and photos. Records are kept on the phone and sent here when it is online, "
                       "so you can start without a connection. Installing the app to the home screen, working "
                       "offline from a cold start, and GPS all need the https ngrok address above; the plain network "
                       "address works only while the phone is connected.").pack(anchor=tk.W)

        self._update_ngrok_btn()
        self._update_cf_btn()
        if self.cf_url:
            self.cf_url_var.set(self.cf_url + "   (anyone with this address and the password can sign in)")
        self.sessions_var = tk.StringVar(value="")
        ttk.Label(main, textvariable=self.sessions_var).pack(anchor=tk.W, pady=5)

    def _url(self):
        host = lan_ip() if self.allow_lan else "localhost"
        return f"http://{host}:{self.port}"

    def _open_browser(self):
        if self.url_var.get():
            webbrowser.open(self.url_var.get())

    def _show_connect_help(self):
        port = self.port if self.running else (int(self.port_var.get()) if self.port_var.get().isdigit() else self.port)
        ips = candidate_ips()
        win = tk.Toplevel(self.window)
        win.title("Phone cannot connect?")
        win.geometry("620x560")
        txt = tk.Text(win, wrap="word", height=26, padx=10, pady=10, relief="flat")
        try:
            style = ttk.Style(win)
            txt.configure(bg=style.lookup("TFrame", "background") or txt.cget("bg"), fg=style.lookup("TLabel", "foreground") or "black")
        except Exception:
            pass
        txt.pack(fill=tk.BOTH, expand=True)
        if not self.running:
            test = "The server is not running: press 'Start server' first."
        elif not self.allow_lan:
            test = "Server is running for THIS computer only. Tick 'Allow other computers on my network' (it restarts by itself)."
        else:
            res = []
            for ip in ips or ["(none found)"]:
                ok = False
                if ip[0].isdigit():
                    try:
                        socket.create_connection((ip, port), 2).close()
                        ok = True
                    except OSError:
                        pass
                res.append(f"   {'answers' if ok else 'does NOT answer'}:  http://{ip}:{port}")
            test = "Test from this computer (this cannot see a firewall or router that blocks the phone):\n" + "\n".join(res)
        txt.insert("1.0", f"""Work through these in order.

{test}

1. Same network. The phone must be on the SAME Wi-Fi as this computer. Turn mobile data off on the phone: with it on, some phones go around the Wi-Fi and time out. A guest network, and some routers ('AP isolation' or 'client isolation'), do not let devices talk to each other.

2. Firewall on this computer.
{firewall_help(port)}

3. Check from the phone's browser. Open  http://<address>:{port}/api/status  . If you see something like {{"version": ...}} the connection works and only the app page is left to look at. This computer's addresses:
   {chr(10).join('   http://' + ip + ':' + str(port) for ip in ips) or '   (none found: this computer is not on a network)'}
   The first one is what the window and the QR code use. If you have a VPN, a virtual machine or Docker, try the others.

4. Nothing works? Use the ngrok tunnel instead. It goes out over the internet, so neither the router nor the firewall matters, and it gives the https address that offline use and GPS need anyway.
""")
        txt.config(state="disabled")

    def _phone_url(self):
        """The address a phone should use: the tunnel's https address when it is running, else the network address."""
        if self.cf_url:
            return self.cf_url
        if self.ngrok_tunnel is not None:
            return self.ngrok_tunnel.public_url
        if self.running and self.allow_lan:
            return self._url()
        return None

    def _show_qr(self):
        url = self._phone_url()
        if url is None:
            if not self.running:
                text = "Start the server first (the 'Start server' button). The QR code is made from its address."
            elif self.lan_var.get() and not self.allow_lan:
                text = ("'Allow other computers on my network' was ticked after the server started.\n\n"
                        "Press 'Stop server', then 'Start server' again, and the QR code will work.")
            else:
                text = ("A phone can only reach this server through the network or the tunnel.\n\n"
                        "Tick 'Allow other computers on my network' (same Wi-Fi) and restart the server, "
                        "or start the ngrok tunnel.")
            messagebox.showinfo("QR code", text, parent=self.window)
            return
        if segno is None:
            if not messagebox.askyesno("QR code", "The QR code needs the small 'segno' package. Install it now?\n\n"
                                       f"(Or type this address on the phone:\n{url})", parent=self.window):
                return

            def done(ok, tail):
                global segno
                try:
                    import segno as _s
                    segno = _s
                except ImportError:
                    segno = None
                if segno is None:
                    messagebox.showerror("QR code", "Could not install segno:\n\n" + str(tail)[-400:], parent=self.window)
                elif self._window_alive():
                    self._show_qr()
            from features.dependency_installer import install_packages
            install_packages(self.window, ["segno"], done)
            return
        m = segno.make(url, error="m").matrix
        n, scale, quiet = len(m), 6, 4
        win = tk.Toplevel(self.window)
        win.title("Scan with the phone")
        size = (n + 2 * quiet) * scale
        cv = tk.Canvas(win, width=size, height=size, bg="white", highlightthickness=0)
        cv.pack(padx=14, pady=(14, 6))
        for y, row in enumerate(m):
            for x, v in enumerate(row):
                if v:
                    cv.create_rectangle((x + quiet) * scale, (y + quiet) * scale, (x + quiet + 1) * scale,
                                        (y + quiet + 1) * scale, fill="black", outline="black")
        ttk.Label(win, text=url, wraplength=size).pack(padx=14)
        ttk.Label(win, text="The password is not in the code: type it on the phone.", foreground="#888888").pack(pady=(2, 12))
        self._qr_matrix = m

    def _copy_url(self):
        try:
            self.window.clipboard_clear()
            self.window.clipboard_append(self.url_var.get())
        except Exception:
            pass

    # ------------------------------------------------------------------ start / stop
    def start_server(self):
        if self.running or self.server_thread is not None:
            return
        try:
            port = int(self.port_var.get())
            if not 1 <= port <= 65535:
                raise ValueError
        except ValueError:
            messagebox.showerror("Invalid port", "The port must be a number from 1 to 65535.", parent=self.window)
            return
        password = self.password_var.get().strip()
        if len(password) < 6:
            messagebox.showerror("Password too short", "Use at least 6 characters (the New button makes a strong one).",
                                 parent=self.window)
            return
        self.allow_lan = bool(self.lan_var.get())
        host = "0.0.0.0" if self.allow_lan else "127.0.0.1"
        if not port_is_free(port, host):
            free = next_free_port(port + 1)
            messagebox.showerror("Port in use",
                                 f"Port {port} is already used by another program."
                                 + (f"\nPort {free} is free; try that one." if free else ""), parent=self.window)
            if free:
                self.port_var.set(str(free))
            return
        self.port, self.password = port, password
        self.tokens.clear()
        self.fails.clear()
        self.start_btn.config(state=tk.DISABLED)
        self.stop_btn.config(state=tk.NORMAL)
        self.status_var.set("Starting server...")
        self._announced = False
        config = uvicorn.Config(self._create_app(), host=host, port=port, log_level="warning")
        self.uvicorn_server = uvicorn.Server(config)
        self.server_thread = threading.Thread(target=self._run_server, daemon=True)
        self.server_thread.start()
        self._ensure_pump()

    def _run_server(self):
        err = None
        try:
            self.uvicorn_server.run()
        except BaseException as e:          # uvicorn ends with SystemExit when it cannot bind
            err = e
        if err is not None and not isinstance(err, SystemExit):
            msg = f"The server stopped with an error: {err}"
            self.run_on_tk(lambda: messagebox.showerror("Server Mode", msg, parent=self.window if self._window_alive() else None))

    def _on_started(self):
        self.running = True
        if self._window_alive():
            self.url_var.set(self._url())
            for b in self.url_btns:
                b.config(state=tk.NORMAL)
            self.status_var.set("Server running")
            self.status_label.config(foreground="green")
            self.start_btn.config(state=tk.DISABLED)
            self.stop_btn.config(state=tk.NORMAL)
            if self.ngrok_tunnel is not None:
                self.ngrok_url_var.set(self.ngrok_tunnel.public_url + "   (anyone with this address and the password can sign in)")
                self.ngrok_stop_btn.config(state=tk.NORMAL)
            self._update_ngrok_btn()
            self._update_cf_btn()

    def _lan_toggled(self):
        """The network option only takes effect when the server binds, so a running server restarts itself."""
        if self.running and bool(self.lan_var.get()) != self.allow_lan and not self._restart_pending:
            self._restart_pending = True
            self.status_var.set("Restarting with the new network setting...")
            self.stop_server()

    def _on_stopped(self):
        gc.enable()
        self.running = False
        self.uvicorn_server = None
        self.stop_ngrok()
        self.stop_cf()
        if self._window_alive():
            self.url_var.set(URL_HINT)
            for b in self.url_btns:
                b.config(state=tk.DISABLED)
            self.status_var.set("Server stopped")
            self.status_label.config(foreground="red")
            self.start_btn.config(state=tk.NORMAL)
            if self._restart_pending:
                self._restart_pending = False
                self.window.after(300, self.start_server)
            self.stop_btn.config(state=tk.DISABLED)
            self._update_ngrok_btn()
            self.sessions_var.set("")

    def stop_server(self):
        if self.uvicorn_server is not None:
            self.uvicorn_server.should_exit = True          # the pump notices when the thread has ended
            if self._window_alive():
                self.status_var.set("Stopping...")

    def close(self):
        """Some Toolkit code calls close() when a plugin's window goes away: that must not end the server."""
        if self._window_alive():
            self._on_window_close()

    # ------------------------------------------------------------------ Cloudflare quick tunnel
    def _cf_exe(self):
        name = "cloudflared.exe" if sys.platform.startswith("win") else "cloudflared"
        mine = Path(self.state_file).parent / name
        if mine.is_file():
            return str(mine)
        return shutil.which("cloudflared")

    def _update_cf_btn(self):
        if not hasattr(self, "cf_btn") or not self._window_alive():
            return
        busy = self.cf_proc is not None or self._cf_starting
        self.cf_btn.config(state=tk.NORMAL if (self.running and not busy) else tk.DISABLED)
        self.cf_stop_btn.config(state=tk.NORMAL if self.cf_proc is not None else tk.DISABLED)

    def start_cf(self):
        if not self.running or self.cf_proc is not None or self._cf_starting:
            return
        exe = self._cf_exe()
        asset = cloudflared_asset()
        if exe is None:
            if asset is None:
                messagebox.showinfo("Free tunnel", "There is no cloudflared download for this kind of computer. Use the ngrok tunnel below instead.", parent=self.window)
                return
            if not messagebox.askyesno("Free tunnel",
                                       "The free tunnel uses a small helper program from Cloudflare (about 40 MB).\n\n"
                                       "The Toolkit can download and set it up for you now, and then start the tunnel. "
                                       "It is kept inside the Toolkit's own folder.\n\nSet it up now?",
                                       parent=self.window):
                return
        self._cf_starting = True
        self.cf_url_var.set("Downloading cloudflared..." if exe is None else "Starting tunnel...")
        self._update_cf_btn()
        port = self.port

        def work():
            try:
                path = exe
                if path is None:
                    path = self._cf_download(asset)
                    self.run_on_tk(lambda: self.cf_url_var.set("Starting tunnel...") if self._window_alive() else None)
                proc = subprocess.Popen([path, "tunnel", "--url", f"http://127.0.0.1:{port}", "--no-autoupdate"],
                                        stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True, errors="replace")
                self.cf_proc = proc
                found = threading.Event()
                tail = []

                def reader():
                    for line in proc.stderr:
                        tail.append(line)
                        del tail[:-15]
                        m = CF_RE.search(line)
                        if m and not found.is_set():
                            found.set()
                            self.run_on_tk(lambda u=m.group(0): self._cf_done(u, None))
                threading.Thread(target=reader, daemon=True).start()
                if not found.wait(45):
                    proc.terminate()
                    raise RuntimeError("No tunnel address came back within 45 seconds. Is this computer online?\n\n" + "".join(tail)[-400:])
            except Exception as e:
                msg = str(e)[:600]
                self.cf_proc = None
                self.run_on_tk(lambda: self._cf_done(None, msg))
        threading.Thread(target=work, daemon=True).start()

    def _cf_download(self, asset):
        dest_dir = Path(self.state_file).parent
        dest_dir.mkdir(parents=True, exist_ok=True)
        exe_name = "cloudflared.exe" if sys.platform.startswith("win") else "cloudflared"
        tmp = dest_dir / (asset + ".part")
        last = [-1]

        def hook(blocks, bsize, total):
            if total > 0:
                pct = min(100, int(blocks * bsize * 100 / total))
                if pct != last[0]:
                    last[0] = pct
                    self.run_on_tk(lambda: self.cf_url_var.set(f"Downloading the helper program... {pct}%") if self._window_alive() else None)
        urllib.request.urlretrieve(CF_BASE + asset, tmp, hook)
        final = dest_dir / exe_name
        if asset.endswith(".tgz"):
            with tarfile.open(tmp) as tf:
                member = next(m for m in tf.getmembers() if m.isfile() and os.path.basename(m.name) == "cloudflared")
                with tf.extractfile(member) as src, open(final, "wb") as out:
                    shutil.copyfileobj(src, out)
            tmp.unlink()
        else:
            os.replace(tmp, final)
        final.chmod(final.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
        return str(final)

    def _cf_done(self, url, err):
        self._cf_starting = False
        if err:
            if self.cf_proc is not None:
                try:
                    self.cf_proc.terminate()
                except Exception:
                    pass
                self.cf_proc = None
            if self._window_alive():
                self.cf_url_var.set("Not running")
                self._update_cf_btn()
                messagebox.showerror("Free tunnel", "Could not start the tunnel:\n\n" + err, parent=self.window)
            return
        self.cf_url = url
        if self._window_alive():
            self.cf_url_var.set(url + "   (anyone with this address and the password can sign in)")
            self._update_cf_btn()

    def stop_cf(self):
        proc, self.cf_proc = self.cf_proc, None
        self.cf_url = None
        if proc is not None:
            try:
                proc.terminate()
            except Exception:
                pass
        if self._window_alive():
            self.cf_url_var.set("Not running")
            self._update_cf_btn()

    def stop(self):
        """The Toolkit is closing: end the server and tunnels."""
        self.stop_cf()
        self.stop_ngrok()
        self.stop_server()

    def _on_window_close(self):
        """Closing the window only hides it while the server runs: the server carries on in the background."""
        if self.running or self.server_thread is not None:
            self.window.withdraw()
            if not self._hint_shown:
                self._hint_shown = True
                messagebox.showinfo("Server Mode", "The server keeps running in the background.\n\n"
                                    "Open Server Mode again from the menu to see its address or to stop it.", parent=self._tk_root())
        else:
            self.window.destroy()

    # ------------------------------------------------------------------ ngrok
    def _update_ngrok_btn(self):
        if not HAS_NGROK or not hasattr(self, "ngrok_btn"):
            return
        entered = bool(self.ngrok_token_var.get().strip())
        have = entered or self._ngrok_saved
        busy = self.ngrok_tunnel is not None or self._ngrok_starting
        self.ngrok_btn.config(state=tk.NORMAL if (self.running and have and not busy) else tk.DISABLED)
        if self._ngrok_saved:
            msg = "An ngrok account is already set up on this computer: no token needed."
        elif entered:
            msg = "Token entered." + ("" if self.running else " Start the server, then start the tunnel.")
        else:
            msg = ("No ngrok account is set up on this computer yet. Create a free account, copy its authtoken, "
                   "and paste it in the box above: 'Start tunnel' becomes available as soon as there is one.")
        self.ngrok_state_var.set(msg)

    def start_ngrok(self):
        if not HAS_NGROK or not self.running or self._ngrok_starting:
            return
        token = self.ngrok_token_var.get().strip()
        if not token and not self._ngrok_saved:
            return
        dom = clean_domain(self.ngrok_domain_var.get()) if hasattr(self, "ngrok_domain_var") else ""
        if dom is None:
            messagebox.showerror("ngrok", "That does not look like an ngrok address.\n\nIt ends in .ngrok-free.dev, .ngrok-free.app or similar. "
                                 "Copy it from dashboard.ngrok.com/domains, or leave the box empty.", parent=self.window)
            return
        if dom != self.fixed_domain:
            self.fixed_domain = dom
            self._save_settings()
        self._ngrok_starting = True
        self._update_ngrok_btn()
        self.ngrok_url_var.set("Starting tunnel...")
        port = self.port

        def work():
            try:
                from pyngrok import conf
                cfg = conf.PyngrokConfig(auth_token=token) if token else conf.get_default()   # a pasted token is not written to disk
                opts = {}
                if dom:
                    opts = {"url": "https://" + dom} if getattr(cfg, "config_version", "3") == "3" else {"domain": dom}
                tunnel = ngrok.connect(port, pyngrok_config=cfg, **opts)      # no bind_tls: pyngrok turns it into a 'schemes' field that older ngrok agents reject; v3 is https by default
                self.ngrok_tunnel = tunnel
                url = tunnel.public_url
                if url.startswith("http://"):
                    url = "https://" + url[7:]       # ngrok serves the same address over https
                self.run_on_tk(lambda: self._ngrok_done(url, None))
            except Exception as e:
                msg = ngrok_friendly_error(e)
                try:
                    ngrok.kill()                  # do not leave a half-started agent behind
                except Exception:
                    pass
                self.run_on_tk(lambda: self._ngrok_done(None, msg))
        threading.Thread(target=work, daemon=True).start()

    def _ngrok_done(self, url, err):
        self._ngrok_starting = False
        if not self._window_alive():
            return
        if err:
            self.ngrok_url_var.set("Not running")
            self._update_ngrok_btn()
            messagebox.showerror("ngrok", err, parent=self.window)
        else:
            self.ngrok_url_var.set(url + "   (anyone with this address and the password can sign in)")
            self.ngrok_stop_btn.config(state=tk.NORMAL)
            self._update_ngrok_btn()

    def stop_ngrok(self):
        t, self.ngrok_tunnel = self.ngrok_tunnel, None
        if t is not None and HAS_NGROK:
            def off():
                try:
                    ngrok.disconnect(t.public_url)
                    ngrok.kill()
                except Exception:
                    pass
            threading.Thread(target=off, daemon=True).start()
        if self._window_alive():
            self.ngrok_url_var.set("Not running")
            self._update_ngrok_btn()
            self.ngrok_stop_btn.config(state=tk.DISABLED)

    # ------------------------------------------------------------------ the web API
    def _rows(self):
        try:
            return list(self.app.data_hub.get_all())
        except Exception:
            return []

    @staticmethod
    def _columns(rows):
        return list(dict.fromkeys(k for r in rows for k in r))

    # -- records that phones send ----------------------------------------------------------
    def _save_settings(self):
        try:
            self.settings_file.parent.mkdir(parents=True, exist_ok=True)
            self.settings_file.write_text(json.dumps({"fixed_domain": self.fixed_domain}), encoding="utf-8")
        except Exception as e:
            print(f"Server Mode: could not save the settings: {e}")

    def _load_synced(self):
        if self.synced is None:
            self.synced = {}
            try:
                for cid in json.loads(self.state_file.read_text(encoding="utf-8")):
                    self.synced[str(cid)] = True
            except Exception:
                pass
        return self.synced

    def _save_synced(self):
        try:
            self.state_file.parent.mkdir(parents=True, exist_ok=True)
            keep = list(self.synced)[-20000:]
            self.state_file.write_text(json.dumps(keep), encoding="utf-8")
        except Exception as e:
            print(f"Server Mode: could not save the sync list: {e}")

    @staticmethod
    def _clean_values(values):
        """Keep text fields only: names up to 80 characters, values up to 5000, at most 100 fields."""
        out = {}
        if not isinstance(values, dict):
            return out
        for k, v in list(values.items())[:100]:
            if not isinstance(k, str) or not k.strip() or len(k) > 80 or k.startswith("_"):
                continue
            if v is None or isinstance(v, (dict, list)):
                continue
            v = str(v).strip()[:5000]
            if v:
                out[k.strip()] = v
        return out

    def _photo_files(self, pids):
        found = []
        for pid in pids:
            for ext in (".jpg", ".png"):
                f = self.photo_dir / (pid + ext)
                if f.is_file():
                    found.append(f)
                    break
            else:
                return None
        return found

    def _attach_files(self, aids):
        found = []
        for aid in aids:
            hits = sorted(self.attach_dir.glob(aid + "__*")) if self.attach_dir.is_dir() else []
            if not hits:
                return None
            found.append(hits[0])
        return found

    # cells the Toolkit works out itself, and picture links: not edited from a phone
    @staticmethod
    def locked_columns(columns):
        out = {"Photo", "Files"}
        try:
            from engines.stratigraphy import OUT_COLS
            out |= set(OUT_COLS)
        except Exception:
            out |= {"strat_group", "strat_level", "strat_levels_in_group", "strat_position", "strat_relations", "strat_check", "strat_note"}
        return [c for c in columns if c in out or str(c).startswith("_")]

    def _notify_pc(self, text):
        """Tell the person at the Toolkit that something arrived from a device."""
        try:
            self.app.center.set_status(text, "info")
        except Exception:
            pass

    def _find_row(self, hub, sid, index):
        rows = hub.get_all()
        if isinstance(index, int) and 0 <= index < len(rows) and str(rows[index].get("Sample_ID", "")) == sid:
            return index
        hits = [i for i, r in enumerate(rows) if str(r.get("Sample_ID", "")) == sid]
        return hits[0] if len(hits) == 1 else None

    def _apply_phone_edits(self, edits, actor):
        """Runs on the Tk thread. Each edit is {cid, sid, index, base:{col: value the phone saw}, values:{col: new}}.
        A cell whose value on the PC is no longer what the phone saw is a conflict: nothing of that edit is applied
        and the phone is told both values, so the person decides. Edits are applied as one undo step each."""
        done = self._load_synced()
        hub = self.app.data_hub
        locked = set(self.locked_columns(self._columns(hub.get_all())))
        results, applied = [], 0
        for e in edits:
            cid = e["cid"]
            if cid in done:
                results.append({"cid": cid, "status": "duplicate"})
                continue
            idx = self._find_row(hub, e["sid"], e.get("index"))
            if idx is None:
                results.append({"cid": cid, "status": "missing", "error": f"Row {e['sid']} is no longer in the table (deleted or renamed on the PC)"})
                continue
            row = hub.get_all()[idx]
            bad = [c for c in e["values"]
                   if c in locked or (self._points_outside(e["values"][c]) and e["values"][c] != e["base"].get(c))]
            if bad:
                results.append({"cid": cid, "status": "error", "error": "Not editable: " + ", ".join(bad)})
                continue
            conflicts = {}
            for col, new in e["values"].items():
                now = str(row.get(col, "") if row.get(col) is not None else "")
                if now != e["base"].get(col, "") and now != new:
                    conflicts[col] = {"theirs": now, "mine": new, "base": e["base"].get(col, "")}
            if conflicts:
                results.append({"cid": cid, "status": "conflict", "conflicts": conflicts})
                continue
            changes = {c: v for c, v in e["values"].items() if str(row.get(c, "") if row.get(c) is not None else "") != v}
            if changes:
                self._actor = actor
                try:
                    hub.update_row(idx, changes)
                finally:
                    self._actor = "pc"
                applied += 1
                self._notify_pc(f"A device edited {e['sid']}: " + ", ".join(list(changes)[:4]) + ("..." if len(changes) > 4 else ""))
            done[cid] = True
            results.append({"cid": cid, "status": "applied"})
        if applied:
            self._save_synced()
            center = getattr(self.app, "center", None)
            if center is not None and hasattr(center, "_refresh"):
                center._refresh()
        return results

    def _add_phone_rows(self, rows, actor="phone"):
        """Runs on the Tk thread. Adds each new record to the Data Table; records seen before are skipped."""
        done = self._load_synced()
        hub = self.app.data_hub
        existing = getattr(hub, "id_to_index", {})
        results, added = [], 0
        for r in rows:
            cid = r["cid"]
            if cid in done:
                results.append({"cid": cid, "status": "duplicate"})
                continue
            row = dict(r["values"])
            if r["photos"]:
                row["Photo"] = "; ".join(f"{self.photo_dir.name}/{f.name}" for f in r["photos"])
            if r.get("files"):
                row["Files"] = "; ".join(f"{self.attach_dir.name}/{f.name}" for f in r["files"])
            res = {"cid": cid, "status": "added"}
            sid = row.get("Sample_ID")
            if sid and sid in existing:
                res["warning"] = f"Sample_ID {sid} was already in the table"
            self._actor = actor
            try:
                hub.add_samples([row])
            finally:
                self._actor = "pc"
            done[cid] = True
            added += 1
            results.append(res)
        if added:
            self._notify_pc(f"{added} new record{'s' if added != 1 else ''} arrived from a device")
            self._save_synced()
            center = getattr(self.app, "center", None)
            if center is not None and hasattr(center, "_refresh"):
                center._refresh()
        return results

    # -- classification the way the Toolkit's own panel does it -----------------------------
    def _scheme_list(self):
        """Enabled schemes, sorted by name, with the Toolkit's icons: the same list as its scheme drop-down."""
        eng = getattr(self.app, "classification_engine", None)
        if eng is None:
            return []
        disabled = set()
        try:
            cfg = Path("config/disabled_schemes.json")
            if cfg.exists():
                d = json.loads(cfg.read_text(encoding="utf-8"))
                disabled = set(d) if isinstance(d, list) else set()
        except Exception:
            pass
        try:
            from engines.name_sort import name_sort_key
        except Exception:
            name_sort_key = lambda n: str(n).casefold()
        items = [x for x in eng.get_available_schemes() if x["id"] not in disabled]
        items.sort(key=lambda x: name_sort_key(x["name"]))
        return [{"id": x["id"], "name": f"{x.get('icon', chr(0x1F4CA))} {x['name']}"} for x in items]

    async def _prepare_strat(self, scheme_ids):
        """Schemes that need the stratigraphic sequence get it worked out first (one undo step), like the Run button."""
        right = getattr(self.app, "right", None)
        fn = getattr(right, "_ensure_strat_columns", None)
        if fn is None:
            return
        try:
            await asyncio.wrap_future(self.call_on_tk(lambda: fn(list(scheme_ids))))
        except Exception as e:
            print(f"Server Mode: stratigraphy step skipped: {e}")

    def _colors(self, labels):
        """{label: [background, text colour]} from the Toolkit's own colour rules."""
        try:
            from ui import row_style
        except Exception:
            return {}
        cm = getattr(self.app, "color_manager", None) or types.SimpleNamespace(colors={})
        out = {}
        for lab in set(str(x) for x in labels if x is not None):
            try:
                out[lab] = list(row_style.colors_for(cm, lab))
            except Exception:
                pass
        return out

    def _start_all_job(self, rows, positions, ids):
        jid = secrets.token_hex(8)
        self.jobs[jid] = {"state": "running", "done": 0, "total": len(ids)}
        for old in list(self.jobs)[:-5]:
            self.jobs.pop(old, None)
        names = {x["id"]: x["name"] for x in self._scheme_list()}
        eng = self.app.classification_engine

        def run():
            job = self.jobs[jid]
            try:
                from ui import row_style
                per_row = [[] for _ in rows]
                for n, sid in enumerate(ids):
                    for k, res in enumerate(eng.classify_all_samples(rows, sid)):
                        per_row[k].append((names.get(sid, sid), res.get("classification", "UNCLASSIFIED"), res.get("confidence", 0.0)))
                    job["done"] = n + 1
                out, summary = [], {}
                for k, lst in enumerate(per_row):
                    best, conf, matches = row_style.summarize_results(lst)
                    label = best or "UNCLASSIFIED"
                    summary[label] = summary.get(label, 0) + 1
                    out.append({"index": positions[k], "id": str(rows[k].get("Sample_ID", "")), "classification": label,
                                "confidence": conf if conf > 0 else None, "matches": matches})
                job["result"] = {"summary": summary, "results": out, "colors": self._colors(list(summary)), "schemes": len(ids)}
                job["state"] = "done"
            except Exception as e:
                job["state"] = "error"
                job["error"] = str(e)[:300]
        threading.Thread(target=run, daemon=True).start()
        return jid

    def _row_all_schemes(self, row):
        from ui import row_style
        eng = self.app.classification_engine
        found = []
        for x in self._scheme_list():
            try:
                res = eng.classify_all_samples([row], x["id"])[0]
            except Exception:
                continue
            found.append((x["name"], res.get("classification", "UNCLASSIFIED"), res.get("confidence", 0.0)))
        best, conf, matches = row_style.summarize_results(found)
        specific = sorted([f for f in found if row_style.is_specific_match(f[1])], key=lambda f: -float(f[2] or 0))
        review = [f for f in found if str(f[1]).strip().upper() == row_style.REVIEW_LABEL]
        other = [f for f in found if f not in specific and f not in review]
        fmt = lambda lst: [{"scheme": a, "classification": b, "confidence": c} for a, b, c in lst]
        labels = [f[1] for f in found]
        return {"best": best, "confidence": conf, "matches": matches, "specific": fmt(specific), "review": fmt(review),
                "other": fmt(other), "colors": self._colors(labels)}

    @staticmethod
    def _points_outside(value):
        """True for a picture path that leaves the Toolkit folder. A device must not type one into a cell,
        because /api/rowimage would then send that file."""
        v = str(value or "").strip()
        if not re.search(r"\.(jpe?g|png|gif|webp)$", v, re.I) or re.match(r"https?://", v, re.I):
            return False
        return v.startswith(("/", "\\", "~")) or bool(re.match(r"[A-Za-z]:", v)) or ".." in re.split(r"[\\/]", v)

    @staticmethod
    def _read_row_image(value):
        v = str(value or "").strip()
        if not re.search(r"\.(jpe?g|png|gif|webp)$", v, re.I):
            return None, None
        try:
            f = Path(v).expanduser()
            if not f.is_file() or f.stat().st_size > MAX_PHOTO_BYTES:
                return None, None
            data = f.read_bytes()
        except OSError:
            return None, None
        if data[:3] == b"\xff\xd8\xff":
            return data, "image/jpeg"
        if data[:8] == b"\x89PNG\r\n\x1a\n":
            return data, "image/png"
        if data[:6] in (b"GIF87a", b"GIF89a"):
            return data, "image/gif"
        if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
            return data, "image/webp"
        return None, None

    @staticmethod
    def _view(rows, q="", sort="", desc=False):
        """Row positions after an optional text search and sort. Numbers sort as numbers, empty cells go last."""
        idx = list(range(len(rows)))
        q = (q or "").strip().lower()
        if q:
            idx = [i for i in idx if any(q in str(v).lower() for v in rows[i].values())]
        if sort:
            full, empty = [], []
            for i in idx:
                v = rows[i].get(sort)
                if v is None or str(v).strip() == "":
                    empty.append(i)
                    continue
                try:
                    full.append((0, float(v), "", i))
                except (TypeError, ValueError):
                    full.append((1, 0.0, str(v).lower(), i))
            full.sort(key=lambda t: t[:3], reverse=bool(desc))
            idx = [t[3] for t in full] + empty
        return idx

    def _purge_tokens(self):
        now = time.time()
        for t in [t for t, exp in self.tokens.items() if exp < now]:
            del self.tokens[t]

    def _create_app(self):
        self._gc_to_tk()
        plugin = self
        api = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)       # no CORS: only the page we serve may call us

        def authed(authorization):
            plugin._purge_tokens()
            if not authorization or not authorization.startswith("Bearer "):
                raise HTTPException(401, "Sign in first")
            if authorization.split(" ", 1)[1] not in plugin.tokens:
                raise HTTPException(401, "Session expired")
            return plugin._actor_id(authorization.split(" ", 1)[1])

        @api.get("/", response_class=HTMLResponse)
        async def index():
            return HTMLResponse(INDEX_HTML, headers={"Cache-Control": "no-store", "X-Toolkit-App": "field"})

        # the installable app: these four files hold no data, so they are public (the phone needs them before sign-in)
        @api.get("/sw.js")
        async def service_worker():
            ver = PLUGIN_INFO["version"] + "-" + hashlib.sha1(INDEX_HTML.encode("utf-8")).hexdigest()[:8]
            return Response(SW_JS.replace("__VER__", ver), media_type="application/javascript",
                            headers={"Cache-Control": "no-cache", "Service-Worker-Allowed": "/"})

        @api.get("/vendor/godirect.js")
        async def vendor_godirect():
            """Vernier's official godirect-js (BSD-3), bundled so the Hardware section works without internet."""
            try:
                from engines.vendor_godirect import godirect_js
            except Exception:
                raise HTTPException(404, "Not installed")
            return Response(godirect_js(), media_type="application/javascript", headers={"Cache-Control": "public, max-age=86400"})

        @api.get("/manifest.webmanifest")
        async def manifest():
            return Response(json.dumps(MANIFEST), media_type="application/manifest+json")

        @api.get("/icon-{size}.png")
        async def icon(size: int):
            if size not in (192, 512):
                raise HTTPException(404, "No such icon")
            loop = asyncio.get_running_loop()
            png = await loop.run_in_executor(None, icon_png, size)
            return Response(png, media_type="image/png", headers={"Cache-Control": "public, max-age=86400"})

        @api.post("/api/login")
        async def login(request: Request, data: dict):
            who = request.client.host if request.client else "?"
            now = time.time()
            recent = [t for t in plugin.fails.get(who, []) if now - t < FAIL_WINDOW_S]
            if len(recent) >= MAX_FAILS:
                raise HTTPException(429, "Too many wrong passwords; wait a minute")
            given = str(data.get("password", ""))
            if secrets.compare_digest(given.encode("utf-8"), plugin.password.encode("utf-8")):
                plugin.fails.pop(who, None)
                token = secrets.token_urlsafe(32)
                plugin.tokens[token] = now + TOKEN_LIFETIME_S
                plugin.run_on_tk(lambda: plugin._set_sessions())
                return {"token": token, "actor": plugin._actor_id(token)}
            recent.append(now)
            plugin.fails[who] = recent
            raise HTTPException(401, "Wrong password")

        @api.get("/api/status")
        async def status(request: Request):
            host = (request.headers.get("host") or "").split(":")[0].lower()
            # 'stable': this page is being served on the person's fixed address, so installing the app is safe
            return {"version": PLUGIN_INFO["version"], "auth": True, "stable": bool(plugin.fixed_domain) and host == plugin.fixed_domain}

        @api.get("/api/info")
        async def info(since: int = -1, authorization: str = Header(None)):
            authed(authorization)
            rows = plugin._rows()
            out = {"rows": len(rows), "columns": plugin._columns(rows), "revision": plugin.revision}
            if since >= 0:
                out["changes"] = [c for c in plugin.changes if c["rev"] > since][-50:]
            return out

        @api.get("/api/samples")
        async def get_samples(page: int = 0, page_size: int = 50, q: str = "", sort: str = "", desc: bool = False,
                              authorization: str = Header(None)):
            """One page of the table. q = text to look for in any cell, sort = column name. `indices` gives each
            returned row's position in the whole table (what 'classify selected rows' needs)."""
            authed(authorization)
            page, page_size = max(0, page), max(1, min(page_size, MAX_PAGE))
            rows = plugin._rows()
            idx = plugin._view(rows, q, sort, desc)
            part = idx[page * page_size:(page + 1) * page_size]
            return {"samples": [rows[i] for i in part], "indices": part, "columns": plugin._columns(rows),
                    "total": len(idx), "all": len(rows), "page": page, "pageSize": page_size,
                    "locked": plugin.locked_columns(plugin._columns(rows))}

        @api.get("/api/photofile/{name}")
        async def photo_file(name: str, authorization: str = Header(None)):
            authed(authorization)
            if not PHOTO_NAME_RE.match(name):
                raise HTTPException(404, "No such picture")
            f = plugin.photo_dir / name
            if not f.is_file():
                raise HTTPException(404, "No such picture")
            data = await asyncio.get_running_loop().run_in_executor(None, f.read_bytes)
            return Response(data, media_type="image/png" if name.endswith(".png") else "image/jpeg",
                            headers={"Cache-Control": "private, max-age=3600"})

        @api.get("/api/schemes")
        async def get_schemes(authorization: str = Header(None)):
            authed(authorization)
            return plugin._scheme_list()

        @api.post("/api/classify")
        async def classify(data: dict, authorization: str = Header(None)):
            """One scheme, or scheme '__ALL__' (a background job: poll /api/classify_job/<id>)."""
            authed(authorization)
            eng = getattr(plugin.app, "classification_engine", None)
            if eng is None:
                raise HTTPException(503, "The classification engine is not available")
            scheme = data.get("scheme")
            indices = data.get("indices") or []
            selected = data.get("target") == "selected" and bool(indices)
            ids = [x["id"] for x in plugin._scheme_list()] if scheme == "__ALL__" else [scheme]
            if scheme != "__ALL__" and scheme not in ids and scheme not in [x["id"] for x in plugin._scheme_list()]:
                raise HTTPException(404, "No such scheme")
            await plugin._prepare_strat(ids)               # same first step as the Toolkit's own Run button
            all_rows = plugin._rows()
            positions = [i for i in indices if isinstance(i, int) and 0 <= i < len(all_rows)] if selected else list(range(len(all_rows)))
            rows = [all_rows[i] for i in positions]
            loop = asyncio.get_running_loop()
            if scheme == "__ALL__":
                return {"job": plugin._start_all_job(rows, positions, ids)}
            results = await loop.run_in_executor(None, eng.classify_all_samples, rows, scheme)   # not on the event loop
            summary = {}
            for r in results:
                label = str(r.get("classification", ""))
                summary[label] = summary.get(label, 0) + 1
            slim = [{"index": positions[k] if k < len(positions) else k, "id": str(rows[k].get("Sample_ID", "")) if k < len(rows) else "",
                     "classification": r.get("classification"), "confidence": r.get("confidence"),
                     "flag_for_review": r.get("flag_for_review", False)} for k, r in enumerate(results)]
            return {"summary": summary, "results": slim, "colors": plugin._colors(list(summary))}

        @api.get("/api/classify_job/{jid}")
        async def classify_job(jid: str, authorization: str = Header(None)):
            authed(authorization)
            job = plugin.jobs.get(jid)
            if job is None:
                raise HTTPException(404, "No such job")
            return {"state": job["state"], "done": job["done"], "total": job["total"], "error": job.get("error"),
                    "result": job.get("result")}

        tools_lock = asyncio.Lock()

        @api.get("/api/tools")
        async def get_tools(authorization: str = Header(None)):
            """Analysis tools that run without a window, and whether each can run on the table now."""
            authed(authorization)
            try:
                from engines import phone_tools
            except Exception:
                return []                      # this copy of the Toolkit does not have them: the page hides the section
            rows = plugin._rows()
            key = (plugin.revision, len(rows))
            async with tools_lock:                          # one answer at a time: three page requests used to run side by side and each took minutes
                if plugin._tools_cache and plugin._tools_cache[0] == key:
                    return plugin._tools_cache[1]
                out = await asyncio.get_running_loop().run_in_executor(None, phone_tools.describe, rows)
                plugin._tools_cache = (key, out)
                return out

        @api.post("/api/tools/run")
        async def run_tool(data: dict, authorization: str = Header(None)):
            authed(authorization)
            try:
                from engines import phone_tools
            except Exception:
                raise HTTPException(404, "Tools are not available in this copy of the Toolkit")
            tool, params = data.get("tool"), data.get("params") or {}
            if not isinstance(tool, str) or not isinstance(params, dict):
                raise HTTPException(400, "Bad request")
            rows = plugin._rows()
            try:
                return await asyncio.get_running_loop().run_in_executor(None, phone_tools.run, tool, rows, params)
            except phone_tools.ToolError as e:
                raise HTTPException(422, str(e))

        @api.get("/api/classify_row")
        async def classify_row(index: int, authorization: str = Header(None)):
            """Every scheme's result for one row (the Toolkit's 'All schemes' detail window)."""
            authed(authorization)
            rows = plugin._rows()
            if not 0 <= index < len(rows):
                raise HTTPException(404, "No such row")
            loop = asyncio.get_running_loop()
            return await loop.run_in_executor(None, plugin._row_all_schemes, rows[index])

        @api.get("/api/rowimage")
        async def row_image(index: int, col: str, authorization: str = Header(None)):
            """A picture that a cell of this row points to (a file on this computer). The path always comes from the
            table itself, never from the request, and only real picture files are sent."""
            authed(authorization)
            rows = plugin._rows()
            if not 0 <= index < len(rows):
                raise HTTPException(404, "No such row")
            data, mime = await asyncio.get_running_loop().run_in_executor(None, plugin._read_row_image, rows[index].get(col))
            if data is None:
                raise HTTPException(404, "Picture not found on the Toolkit computer")
            return Response(data, media_type=mime, headers={"Cache-Control": "private, max-age=3600"})

        @api.post("/api/photo/{pid}")
        async def put_photo(pid: str, request: Request, authorization: str = Header(None)):
            """Raw JPEG or PNG bytes; the name is chosen by the phone, so sending it again is harmless."""
            authed(authorization)
            if not ID_RE.match(pid):
                raise HTTPException(400, "Bad picture id")
            if int(request.headers.get("content-length") or 0) > MAX_PHOTO_BYTES:
                raise HTTPException(413, "Picture too large (limit 15 MB)")
            body = await request.body()
            if len(body) > MAX_PHOTO_BYTES:
                raise HTTPException(413, "Picture too large (limit 15 MB)")
            if body[:3] == b"\xff\xd8\xff":
                ext = ".jpg"
            elif body[:8] == b"\x89PNG\r\n\x1a\n":
                ext = ".png"
            else:
                raise HTTPException(400, "Only JPEG or PNG pictures are accepted")

            def write():
                plugin.photo_dir.mkdir(parents=True, exist_ok=True)
                (plugin.photo_dir / (pid + ext)).write_bytes(body)
            await asyncio.get_running_loop().run_in_executor(None, write)
            return {"status": "stored"}

        @api.post("/api/attach/{aid}")
        async def put_attachment(aid: str, request: Request, name: str = "file", authorization: str = Header(None)):
            """Raw bytes of any file (PDF, audio, sheet, ...), up to 50 MB. The id is chosen by the phone, so sending it again is harmless.
            It is stored under field_files/ with a cleaned name and never run or opened by the Toolkit."""
            authed(authorization)
            if not ID_RE.match(aid):
                raise HTTPException(400, "Bad file id")
            if int(request.headers.get("content-length") or 0) > MAX_ATTACH_BYTES:
                raise HTTPException(413, "File too large (limit 50 MB)")
            body = await request.body()
            if len(body) > MAX_ATTACH_BYTES:
                raise HTTPException(413, "File too large (limit 50 MB)")
            fname = safe_filename(name)

            def write():
                plugin.attach_dir.mkdir(parents=True, exist_ok=True)
                for old in plugin.attach_dir.glob(aid + "__*"):
                    old.unlink()
                (plugin.attach_dir / f"{aid}__{fname}").write_bytes(body)
            await asyncio.get_running_loop().run_in_executor(None, write)
            return {"status": "stored", "name": fname}

        @api.get("/api/attachfile/{name}")
        async def attach_file(name: str, authorization: str = Header(None)):
            authed(authorization)
            if not ATTACH_NAME_RE.match(name):
                raise HTTPException(404, "No such file")
            f = plugin.attach_dir / name
            if not f.is_file():
                raise HTTPException(404, "No such file")
            data = await asyncio.get_running_loop().run_in_executor(None, f.read_bytes)
            shown = name.split("__", 1)[1]
            return Response(data, media_type="application/octet-stream",
                            headers={"Content-Disposition": "attachment; filename*=UTF-8''" + urllib.parse.quote(shown),
                                     "X-Content-Type-Options": "nosniff", "Content-Security-Policy": "sandbox"})

        @api.post("/api/import_file")
        async def import_any_file(request: Request, name: str = "upload", cid: str = "", authorization: str = Header(None)):
            """Raw bytes of any file the Toolkit's own importer reads (CSV, TSV, Excel, ODS, JSON, XML, GPX, text, PDF tables, ...).
            It goes through the desktop importer like a file picked there; the desktop may ask its usual questions.
            With a cid the same file is never imported twice."""
            authed(authorization)
            if cid and not ID_RE.match(cid):
                raise HTTPException(400, "Bad file id")
            if int(request.headers.get("content-length") or 0) > MAX_IMPORT_BYTES:
                raise HTTPException(413, "File too large (limit 50 MB)")
            body = await request.body()
            if len(body) > MAX_IMPORT_BYTES:
                raise HTTPException(413, "File too large (limit 50 MB)")
            if not body:
                raise HTTPException(400, "The file is empty")
            fname = safe_filename(name, "upload")
            done = plugin._load_synced()
            if cid and cid in done:
                return {"status": "duplicate", "filename": fname}
            folder = Path(tempfile.mkdtemp(prefix="tk_web_"))
            tmp = folder / fname
            tmp.write_bytes(body)

            def clean():
                try:
                    tmp.unlink()
                    folder.rmdir()
                except OSError:
                    pass

            def do_import():                      # runs on the Tk thread
                left = getattr(plugin.app, "left", None)
                if left is None or not hasattr(left, "import_csv"):
                    clean()
                    return {"status": "error", "error": "The Toolkit cannot import files right now"}
                try:
                    if hasattr(left, "_can_import") and not left._can_import(str(tmp)):
                        msg = left._unsupported_message(str(tmp)) if hasattr(left, "_unsupported_message") else ""
                        return {"status": "unsupported", "error": str(msg or "The Toolkit cannot read this kind of file")[:400]}
                    left._last_import_result = None
                    left.import_csv(str(tmp), silent=True)
                    res = getattr(left, "_last_import_result", None)
                    center = getattr(plugin.app, "center", None)
                    if center is not None and hasattr(center, "_refresh"):
                        center._refresh()
                    if res is None:
                        return {"status": "nothing", "error": "Nothing was imported (cancelled on the desktop, or no data found)"}
                    return {"status": "imported", "added": int(getattr(res, "added", 0) or 0),
                            "merged": int(getattr(res, "merged", 0) or 0), "label": str(getattr(res, "label", ""))[:300]}
                finally:
                    clean()

            fut = plugin.call_on_tk(do_import)
            if cid:
                done[cid] = True                   # started: a retry must not run it twice
                plugin._save_synced()
            try:
                out = await asyncio.wait_for(asyncio.wrap_future(fut), 60)
            except asyncio.TimeoutError:           # the desktop is probably asking a question
                return {"status": "started", "filename": fname,
                        "note": "The Toolkit is still working on it, or is asking you something on the desktop."}
            if out["status"] in ("unsupported", "error", "nothing") and cid:
                done.pop(cid, None)                # let a retry or a different file try again
                plugin._save_synced()
            out["filename"] = fname
            return out

        @api.post("/api/append")
        async def append_rows(request: Request, data: dict, authorization: str = Header(None)):
            """Body {"rows": [{"cid": "<id made on the phone>", "values": {...}, "photos": ["<picture id>", ...]}]}.
            A record whose cid was already added is reported as 'duplicate' and not added again."""
            actor = authed(authorization)
            if int(request.headers.get("content-length") or 0) > MAX_APPEND_BYTES:
                raise HTTPException(413, "Too much data in one request")
            raw = data.get("rows")
            if not isinstance(raw, list) or not raw or len(raw) > 200:
                raise HTTPException(400, 'Send {"rows": [ ... ]} with 1 to 200 records')
            ready, results = [], []
            for item in raw:
                cid = item.get("cid") if isinstance(item, dict) else None
                if not isinstance(cid, str) or not ID_RE.match(cid):
                    results.append({"cid": str(cid)[:20], "status": "error", "error": "bad record id"})
                    continue
                values = plugin._clean_values(item.get("values"))
                if any(plugin._points_outside(v) for v in values.values()):
                    results.append({"cid": cid, "status": "error", "error": "file paths on the computer cannot be typed from a device"})
                    continue
                pids = item.get("photos") or []
                if not values and not pids and not item.get("attachments"):
                    results.append({"cid": cid, "status": "error", "error": "empty record"})
                    continue
                if (not isinstance(pids, list) or len(pids) > 10
                        or not all(isinstance(p, str) and ID_RE.match(p) for p in pids)):
                    results.append({"cid": cid, "status": "error", "error": "bad picture list"})
                    continue
                files = plugin._photo_files(pids) if pids else []
                if files is None:
                    results.append({"cid": cid, "status": "error", "error": "a picture has not arrived yet"})
                    continue
                aids = item.get("attachments") or []
                if (not isinstance(aids, list) or len(aids) > 20
                        or not all(isinstance(a, str) and ID_RE.match(a) for a in aids)):
                    results.append({"cid": cid, "status": "error", "error": "bad file list"})
                    continue
                afiles = plugin._attach_files(aids) if aids else []
                if afiles is None:
                    results.append({"cid": cid, "status": "error", "error": "an attached file has not arrived yet"})
                    continue
                ready.append({"cid": cid, "values": values, "photos": files, "files": afiles})
            if ready:
                try:
                    done = await asyncio.wait_for(asyncio.wrap_future(plugin.call_on_tk(lambda: plugin._add_phone_rows(ready, actor))), 30)
                except asyncio.TimeoutError:
                    raise HTTPException(503, "The Toolkit window did not answer in time; try again")
                results.extend(done)
            return {"results": results}

        @api.post("/api/edit")
        async def edit_rows(request: Request, data: dict, authorization: str = Header(None)):
            """Body {"edits": [{"cid", "sid": Sample_ID, "index", "base": {col: value the device saw}, "values": {col: new value}}]}.
            Per edit: applied | duplicate | conflict (with both values, nothing applied) | missing | error."""
            actor = authed(authorization)
            if int(request.headers.get("content-length") or 0) > MAX_APPEND_BYTES:
                raise HTTPException(413, "Too much data in one request")
            raw = data.get("edits")
            if not isinstance(raw, list) or not raw or len(raw) > 200:
                raise HTTPException(400, 'Send {"edits": [ ... ]} with 1 to 200 edits')
            def text(v):
                return "" if v is None or isinstance(v, (dict, list)) else str(v).strip()[:5000]
            ready, results = [], []
            for item in raw:
                cid = item.get("cid") if isinstance(item, dict) else None
                if not isinstance(cid, str) or not ID_RE.match(cid):
                    results.append({"cid": str(cid)[:20], "status": "error", "error": "bad record id"})
                    continue
                vals = item.get("values") if isinstance(item.get("values"), dict) else {}
                base = item.get("base") if isinstance(item.get("base"), dict) else {}
                vals = {str(k)[:80]: text(v) for k, v in list(vals.items())[:100] if isinstance(k, str) and k.strip() and not k.startswith("_")}
                base = {str(k)[:80]: text(v) for k, v in list(base.items())[:100] if isinstance(k, str)}
                sid = text(item.get("sid"))
                if not vals or not sid:
                    results.append({"cid": cid, "status": "error", "error": "nothing to change"})
                    continue
                idx = item.get("index")
                ready.append({"cid": cid, "sid": sid, "index": idx if isinstance(idx, int) else None, "base": base, "values": vals})
            if ready:
                try:
                    done = await asyncio.wait_for(asyncio.wrap_future(plugin.call_on_tk(lambda: plugin._apply_phone_edits(ready, actor))), 30)
                except asyncio.TimeoutError:
                    raise HTTPException(503, "The Toolkit window did not answer in time; try again")
                results.extend(done)
            return {"results": results, "revision": plugin.revision}

        @api.get("/api/export.csv")
        async def export_csv(authorization: str = Header(None)):
            authed(authorization)
            rows = plugin._rows()
            buf = io.StringIO()
            w = csv.DictWriter(buf, fieldnames=plugin._columns(rows), restval="")
            w.writeheader()
            w.writerows(rows)
            return Response(buf.getvalue(), media_type="text/csv",
                            headers={"Content-Disposition": 'attachment; filename="samples.csv"'})

        @api.post("/api/import")
        async def import_file(data: dict, authorization: str = Header(None)):
            """Body {"csv": "<file text>", "filename": "x.csv"}: goes through the desktop importer."""
            authed(authorization)
            text = data.get("csv")
            if not isinstance(text, str) or not text.strip():
                raise HTTPException(400, 'Send JSON like {"csv": "<file text>", "filename": "data.csv"}')
            if len(text) > MAX_IMPORT_BYTES:
                raise HTTPException(413, "File too large (limit 50 MB)")
            try:
                n_rows = sum(1 for _ in csv.reader(io.StringIO(text))) - 1
            except csv.Error as e:
                raise HTTPException(400, f"Not valid CSV: {e}")
            if n_rows < 1:
                raise HTTPException(400, "The CSV has no data rows")
            if any(plugin._points_outside(c) for row in csv.reader(io.StringIO(text)) for c in row):
                raise HTTPException(400, "The CSV holds picture paths outside the Toolkit folder; import it on the computer")
            safe = Path(str(data.get("filename") or "upload.csv")).name
            folder = Path(tempfile.mkdtemp(prefix="tk_web_"))
            tmp = folder / (safe if safe.lower().endswith(".csv") else safe + ".csv")
            tmp.write_text(text, encoding="utf-8")

            def do_import():                      # runs on the Tk thread
                try:
                    left = getattr(plugin.app, "left", None)
                    if left is not None and hasattr(left, "import_csv"):
                        left.import_csv(str(tmp), silent=True)
                    center = getattr(plugin.app, "center", None)
                    if center is not None and hasattr(center, "_refresh"):
                        center._refresh()
                finally:
                    try:
                        tmp.unlink()
                        folder.rmdir()
                    except OSError:
                        pass
            plugin.run_on_tk(do_import)
            return {"status": "imported", "filename": tmp.name, "rows": n_rows}

        return api

    def _set_sessions(self):
        self._purge_tokens()
        if self._window_alive():
            n = len(self.tokens)
            self.sessions_var.set(f"{n} browser session(s) signed in" if n else "")


def register_plugin(main_app):
    """Server Mode lives in the console area, next to the Julia, R and GIS consoles."""
    plugin = ServerModePlugin(main_app)
    center = getattr(main_app, "center", None)
    if center is not None and hasattr(center, "add_console_plugin"):
        center.add_console_plugin(console_name="Server", console_icon="🌐", console_instance=plugin)
        import atexit
        atexit.register(lambda: (plugin.stop_cf(), plugin.stop_ngrok()))     # no tunnel program is left behind
        return None
    return plugin
