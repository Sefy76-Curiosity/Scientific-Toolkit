"""Programs that some plugins need but pip cannot install (Julia, R, Ollama): find them, and install them with the
computer's own package manager when there is a safe way. Tk-free; nothing here runs unless a caller asks.

Install commands were taken from the programs' own pages / package registries:
  Julia  - github.com/JuliaLang/juliaup (winget msstore id 9NJNWW8PVKMN; brew juliaup; install.julialang.org script)
  R      - winget id RProject.R; Homebrew cask r; Linux needs the system package manager (administrator)
  Ollama - winget id Ollama.Ollama; ollama.com/download script for macOS; Linux installer needs administrator
A tool that needs an administrator password is never installed silently: the command is shown for the user to run.
"""
import glob
import os
import shutil
import subprocess
import sys

WINGET_FLAGS = ["--accept-package-agreements", "--accept-source-agreements"]


def _platform():
    p = sys.platform
    return "windows" if p.startswith("win") else "macos" if p == "darwin" else "linux"


def _home():
    return os.path.expanduser("~")


def _env(name):
    return os.environ.get(name, "")


# program id -> description. `plans` are tried in order; each plan is
#   {"manager": program that must exist, "cmd": argv list (or shell string with shell=True), "shell": bool, "note": text}
#   or {"manual": text, "url": page} when it cannot be done without an administrator.
TOOLS = {
    "julia": {
        "label": "Julia",
        "exes": ["julia"],
        "version_args": ["--version"],
        "dirs": {
            "windows": [_env("LOCALAPPDATA") + r"\Programs\Julia-*\bin", _env("LOCALAPPDATA") + r"\Microsoft\WindowsApps",
                        _home() + r"\.juliaup\bin"],
            "macos": [_home() + "/.juliaup/bin", "/opt/homebrew/bin", "/usr/local/bin"],
            "linux": [_home() + "/.juliaup/bin", "/usr/local/bin"],
        },
        "url": "https://julialang.org/downloads/",
        "plans": {
            "windows": [{"manager": "winget", "cmd": ["winget", "install", "--name", "Julia", "--id", "9NJNWW8PVKMN", "-e", "-s", "msstore"] + WINGET_FLAGS,
                         "note": "Installs Julia (juliaup) from the Microsoft Store through winget."}],
            "macos": [{"manager": "brew", "cmd": ["brew", "install", "juliaup"], "note": "Installs juliaup with Homebrew."},
                      {"manager": "curl", "shell": True, "cmd": "curl -fsSL https://install.julialang.org | sh -s -- --yes",
                       "note": "Runs the official Julia installer (juliaup) into your home folder."}],
            "linux": [{"manager": "curl", "shell": True, "cmd": "curl -fsSL https://install.julialang.org | sh -s -- --yes",
                       "note": "Runs the official Julia installer (juliaup) into your home folder; no administrator needed."}],
        },
    },
    "r": {
        "label": "R",
        "exes": ["Rscript"],
        "version_args": ["--version"],
        "dirs": {
            "windows": [r"C:\Program Files\R\R-*\bin\x64", r"C:\Program Files\R\R-*\bin"],
            "macos": ["/Library/Frameworks/R.framework/Resources/bin", "/opt/homebrew/bin", "/usr/local/bin"],
            "linux": ["/usr/bin", "/usr/local/bin"],
        },
        "url": "https://cran.r-project.org/",
        "plans": {
            "windows": [{"manager": "winget", "cmd": ["winget", "install", "--id", "RProject.R", "-e"] + WINGET_FLAGS,
                         "note": "Installs R with winget (the installer may ask for administrator approval)."}],
            "macos": [{"manager": "brew", "cmd": ["brew", "install", "--cask", "r"], "note": "Installs R with Homebrew."}],
            "linux": [{"manager": "apt-get", "admin": True, "shell": True,
                       "cmd": "DEBIAN_FRONTEND=noninteractive apt-get install -y r-base",
                       "note": "Installs R from your distribution's packages (Debian / Ubuntu)."},
                      {"manager": "dnf", "admin": True, "cmd": ["dnf", "install", "-y", "R"],
                       "note": "Installs R from your distribution's packages (Fedora / RHEL)."},
                      {"manager": "zypper", "admin": True, "cmd": ["zypper", "--non-interactive", "install", "R-base"],
                       "note": "Installs R from your distribution's packages (openSUSE)."},
                      {"manager": "pacman", "admin": True, "cmd": ["pacman", "-S", "--noconfirm", "r"],
                       "note": "Installs R from your distribution's packages (Arch)."}],
        },
    },
    "ollama": {
        "label": "Ollama",
        "exes": ["ollama"],
        "version_args": ["--version"],
        "dirs": {
            "windows": [_env("LOCALAPPDATA") + r"\Programs\Ollama"],
            "macos": ["/usr/local/bin", "/opt/homebrew/bin", "/Applications/Ollama.app/Contents/Resources"],
            "linux": ["/usr/local/bin", "/usr/bin"],
        },
        "url": "https://ollama.com/download",
        "plans": {
            "windows": [{"manager": "winget", "cmd": ["winget", "install", "--id", "Ollama.Ollama", "-e"] + WINGET_FLAGS,
                         "note": "Installs Ollama with winget (about 1.5 GB)."}],
            "macos": [{"manager": "curl", "shell": True, "cmd": "curl -fsSL https://ollama.com/install.sh | sh",
                       "note": "Runs Ollama's own install script."}],
            "linux": [{"manager": "curl", "admin": True, "shell": True, "cmd": "curl -fsSL https://ollama.com/install.sh | sh",
                       "note": "Runs Ollama's own install script (about 1.5 GB)."}],
        },
    },
}

# Plugins that need a program although their PLUGIN_INFO 'requires' does not say so (checked in their code).
EXTRA_NEEDS = {"petrogenetic_modeling_suite": ["julia"], "ollama_ai": ["ollama"]}
REQUIRES_NAME = {"julia": "julia", "r": "r"}          # 'requires' entries (any capitalisation) that mean a program


def tools_needed(plugin_id, requires=()):
    """Program ids that a plugin needs: its 'requires' entries Julia / R plus the known extras."""
    out = []
    for r in requires or ():
        t = REQUIRES_NAME.get(str(r).strip().lower())
        if t and t not in out:
            out.append(t)
    for t in EXTRA_NEEDS.get(plugin_id, []):
        if t not in out:
            out.append(t)
    return out


def _exe_names(exe, platform):
    return [exe + ".exe", exe + ".cmd", exe] if platform == "windows" else [exe]


def find_tool(tool_id, platform=None, which=shutil.which, globber=glob.glob, isfile=os.path.isfile):
    """Full path of the program, or None. Looks on PATH first, then in the places the installers use (a program
    installed a minute ago is often not on this process's PATH yet)."""
    platform = platform or _platform()
    t = TOOLS[tool_id]
    for exe in t["exes"]:
        p = which(exe)
        if p:
            return p
    for pat in t["dirs"].get(platform, []):
        if not pat or pat.startswith("\\"):          # an environment variable was empty
            continue
        for d in (sorted(globber(pat), reverse=True) if "*" in pat else [pat]):
            for exe in t["exes"]:
                for name in _exe_names(exe, platform):
                    full = os.path.join(d, name)
                    if isfile(full):
                        return full
    return None


def add_to_path(tool_id, **kw):
    """Put the folder of an installed program on this process's PATH, so plugins that start it by name find it
    without a restart. Returns the folder or None."""
    p = find_tool(tool_id, **kw)
    if not p:
        return None
    d = os.path.dirname(p)
    parts = os.environ.get("PATH", "").split(os.pathsep)
    if d and d not in parts:
        os.environ["PATH"] = d + os.pathsep + os.environ.get("PATH", "")
    return d


def add_all_to_path():
    return {t: add_to_path(t) for t in TOOLS}


def version_of(tool_id):
    p = find_tool(tool_id)
    if not p:
        return None
    try:
        r = subprocess.run([p] + TOOLS[tool_id]["version_args"], capture_output=True, text=True, timeout=15)
        out = (r.stdout or r.stderr or "").strip().splitlines()
        return out[0] if out else "installed"
    except Exception:
        return "installed"


def plan_install(tool_id, platform=None, which=shutil.which):
    """The first install plan that can be used here: {'cmd', 'shell', 'note', 'text'} to run it, or
    {'manual', 'url'} to show the user, or {'url'} when nothing fits (no winget / brew / curl)."""
    platform = platform or _platform()
    t = TOOLS[tool_id]
    for plan in t["plans"].get(platform, []):
        if "manual" in plan:
            return dict(plan)
        if which(plan["manager"]):
            out = dict(plan)
            out["text"] = plan["cmd"] if isinstance(plan["cmd"], str) else " ".join(plan["cmd"])
            if plan.get("admin"):
                out["method"] = elevation_method(which=which)
                if out["method"] is None:
                    out = {"manual": f"{plan['note']}\nThis needs administrator rights and neither pkexec nor sudo was found. "
                                     f"Run as administrator:  {out['text']}", "url": t["url"]}
            return out
    return {"manual": f"No installer tool was found on this computer for {t['label']}. Download it from {t['url']}", "url": t["url"]}


def elevation_method(which=shutil.which, geteuid=None, has_display=None):
    """How an administrator command can be run: 'root' (already), 'pkexec' (the system shows its own password
    window, the toolkit never sees the password), 'sudo' (the toolkit must ask for the password itself), or None."""
    try:
        euid = (geteuid or os.geteuid)()
    except Exception:
        return None
    if euid == 0:
        return "root"
    if has_display is None:
        has_display = bool(os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY"))
    if which("pkexec") and has_display:
        return "pkexec"
    if which("sudo"):
        return "sudo"
    return None


def _elevated(plan):
    """(argv, stdin text prefix) for a plan that needs administrator rights, by plan['method']."""
    import shlex
    text = plan["cmd"] if isinstance(plan["cmd"], str) else " ".join(shlex.quote(x) for x in plan["cmd"])
    m = plan.get("method")
    if m == "root":
        return ["sh", "-c", text]
    if m == "pkexec":
        return ["pkexec", "sh", "-c", text]
    return ["sudo", "-S", "-p", "", "sh", "-c", text]


def run_install(plan, on_line=None, timeout=3600, password=None):
    """Run a plan from plan_install. Returns (ok, last output lines). `on_line(text)` gets each output line.
    `password` is only used for method 'sudo': it goes to sudo's standard input and is not kept or printed."""
    if "cmd" not in plan:
        return False, plan.get("manual", "Nothing to run.")
    lines = []
    try:
        if plan.get("admin"):
            argv, shell = _elevated(plan), False
        else:
            argv, shell = plan["cmd"], bool(plan.get("shell"))
        use_pw = bool(plan.get("admin")) and plan.get("method") == "sudo"
        proc = subprocess.Popen(argv, shell=shell, stdin=subprocess.PIPE if use_pw else None, stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT, text=True, errors="replace")
        if use_pw:
            try:
                proc.stdin.write((password or "") + "\n"); proc.stdin.flush(); proc.stdin.close()
            except Exception:
                pass
            password = None
        for line in proc.stdout:
            lines.append(line.rstrip())
            if on_line:
                on_line(line)
        proc.wait(timeout=timeout)
        tail = "\n".join(lines[-8:])
        if proc.returncode != 0 and plan.get("method") == "pkexec" and proc.returncode in (126, 127):
            tail = (tail + "\nThe password window was closed or the password was wrong.").strip()
        return proc.returncode == 0, tail
    except Exception as e:
        return False, str(e)
