//go:build windows

// ScientificToolkit.exe: holds the core interface (core.zip). On the first start it downloads a private Python,
// installs the core libraries and unpacks the interface under %LOCALAPPDATA%\ScientificToolkit, then starts it.
// Later starts go straight to the program. The user never installs Python.
package main

import (
	"archive/tar"
	"archive/zip"
	"bytes"
	"compress/gzip"
	"crypto/sha256"
	"embed"
	"encoding/hex"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"io/fs"
	"net/http"
	"os"
	"os/exec"
	"path/filepath"
	"strings"
	"syscall"
	"unsafe"
)

//go:embed core.zip
var coreZip []byte

//go:embed requirements-core.txt
var requirements []byte

// Wheels built in advance for the libraries that PyPI ships only as source, so nothing is ever built on the user's PC.
//
//go:embed wheels/*.whl
var wheels embed.FS

// Pinned Python build (python-build-standalone, the builds the uv tool downloads). It includes Tkinter and pip.
const (
	pyTag  = "20261215"
	pyFile = "cpython-3.13.18+20261215-x86_64-pc-windows-msvc-install_only_stripped.tar.gz"
	pySHA  = "8eeb270d51cc9cd544cb6c314719f170b251859b61016ec7915494d016ef5932"
	pyURL  = "https://github.com/astral-sh/python-build-standalone/releases/download/" + pyTag + "/" + pyFile
)

type state struct{ Python, Libs, Core string }

var (
	kernel32 = syscall.NewLazyDLL("kernel32.dll")
	user32   = syscall.NewLazyDLL("user32.dll")
	console  *os.File
)

func messageBox(text string) {
	t, _ := syscall.UTF16PtrFromString(text)
	c, _ := syscall.UTF16PtrFromString("Scientific Toolkit")
	user32.NewProc("MessageBoxW").Call(0, uintptr(unsafe.Pointer(t)), uintptr(unsafe.Pointer(c)), 0x40)
}

// say shows progress in a window that is opened only when there is something to set up.
func say(format string, a ...any) {
	if console == nil {
		kernel32.NewProc("AllocConsole").Call()
		console, _ = os.OpenFile("CONOUT$", os.O_WRONLY, 0)
		fmt.Fprint(console, "Scientific Toolkit - first-time setup\r\nThis needs the internet and takes a few minutes. Please leave this window open.\r\n\r\n")
	}
	fmt.Fprintf(console, format+"\r\n", a...)
}

func closeConsole() {
	if console != nil {
		console.Close()
		console = nil
		kernel32.NewProc("FreeConsole").Call()
	}
}

func hashOf(b []byte) string { s := sha256.Sum256(b); return hex.EncodeToString(s[:]) }

func readState(p string) (s state) {
	if b, err := os.ReadFile(p); err == nil {
		json.Unmarshal(b, &s)
	}
	return
}

func writeState(p string, s state) error {
	b, _ := json.Marshal(s)
	return os.WriteFile(p, b, 0o644)
}

type progress struct {
	done, total int64
	last        int
}

func (p *progress) Write(b []byte) (int, error) {
	p.done += int64(len(b))
	if p.total > 0 {
		if pc := int(p.done * 100 / p.total); pc >= p.last+10 {
			p.last = pc
			say("    %d%%", pc)
		}
	}
	return len(b), nil
}

func download(dest string) error {
	url := pyURL
	if u := os.Getenv("STK_PYTHON_URL"); u != "" { // mirror for offline rooms and testing; the checksum still applies
		url = u
	}
	resp, err := http.Get(url)
	if err != nil {
		return err
	}
	defer resp.Body.Close()
	if resp.StatusCode != 200 {
		return fmt.Errorf("download failed: %s", resp.Status)
	}
	f, err := os.Create(dest)
	if err != nil {
		return err
	}
	defer f.Close()
	h := sha256.New()
	if _, err := io.Copy(io.MultiWriter(f, h, &progress{total: resp.ContentLength}), resp.Body); err != nil {
		return err
	}
	if got := hex.EncodeToString(h.Sum(nil)); got != pySHA {
		return errors.New("the downloaded Python file is damaged (checksum mismatch); please try again")
	}
	return nil
}

func inside(root, name string) (string, error) {
	if !fs.ValidPath(strings.TrimSuffix(name, "/")) {
		return "", fmt.Errorf("unsafe path in archive: %q", name)
	}
	return filepath.Join(root, filepath.FromSlash(name)), nil
}

func writeFile(path string, r io.Reader) error {
	if err := os.MkdirAll(filepath.Dir(path), 0o755); err != nil {
		return err
	}
	f, err := os.Create(path)
	if err != nil {
		return err
	}
	_, err = io.Copy(f, r)
	if cerr := f.Close(); err == nil {
		err = cerr
	}
	return err
}

func untar(archive, root string) error {
	f, err := os.Open(archive)
	if err != nil {
		return err
	}
	defer f.Close()
	gz, err := gzip.NewReader(f)
	if err != nil {
		return err
	}
	tr := tar.NewReader(gz)
	for {
		h, err := tr.Next()
		if err == io.EOF {
			return nil
		}
		if err != nil {
			return err
		}
		if h.Typeflag != tar.TypeReg {
			continue
		}
		p, err := inside(root, h.Name)
		if err != nil {
			return err
		}
		if err := writeFile(p, tr); err != nil {
			return err
		}
	}
}

// unpackCore writes the interface. Files under config/ that already exist are kept (they hold the user's choices),
// and plugins the user added from the store are not in core.zip, so they are never touched.
func unpackCore(app string) error {
	z, err := zip.NewReader(bytes.NewReader(coreZip), int64(len(coreZip)))
	if err != nil {
		return err
	}
	for _, e := range z.File {
		if strings.HasSuffix(e.Name, "/") {
			continue
		}
		p, err := inside(app, e.Name)
		if err != nil {
			return err
		}
		if strings.HasPrefix(e.Name, "config/") {
			if _, err := os.Stat(p); err == nil {
				continue
			}
		}
		r, err := e.Open()
		if err != nil {
			return err
		}
		err = writeFile(p, r)
		r.Close()
		if err != nil {
			return err
		}
	}
	return nil
}

func pyEnv() []string {
	var env []string
	for _, v := range os.Environ() {
		u := strings.ToUpper(v)
		if strings.HasPrefix(u, "PYTHONHOME=") || strings.HasPrefix(u, "PYTHONPATH=") {
			continue // another Python on this computer must not leak in
		}
		env = append(env, v)
	}
	return append(env, "PYTHONNOUSERSITE=1", "PYTHONUTF8=1", "PYTHONIOENCODING=utf-8", "PYTHONUNBUFFERED=1")
}

func hidden() *syscall.SysProcAttr { return &syscall.SysProcAttr{HideWindow: true, CreationFlags: 0x08000000} }

func setup(base string) error {
	python := filepath.Join(base, "python", "python.exe")
	app := filepath.Join(base, "app")
	stateFile := filepath.Join(base, "installed.json")
	have := readState(stateFile)
	want := state{Python: pySHA, Libs: hashOf(requirements), Core: hashOf(coreZip)}
	_, errPy := os.Stat(python)
	_, errApp := os.Stat(filepath.Join(app, "Scientific-Toolkit.py"))
	if have == want && errPy == nil && errApp == nil {
		return nil
	}

	name, _ := syscall.UTF16PtrFromString(`Local\ScientificToolkitSetup`)
	h, _, lastErr := kernel32.NewProc("CreateMutexW").Call(0, 0, uintptr(unsafe.Pointer(name)))
	defer syscall.CloseHandle(syscall.Handle(h))
	if lastErr == syscall.ERROR_ALREADY_EXISTS {
		return errors.New("setup is already running in another window; please wait for it to finish")
	}

	if have.Python != want.Python || errPy != nil {
		say("1/3  Downloading Python (about 22 MB)...")
		tmp := filepath.Join(base, "python-download.tar.gz")
		defer os.Remove(tmp)
		if err := download(tmp); err != nil {
			return err
		}
		staging := filepath.Join(base, "python-new")
		os.RemoveAll(staging)
		if err := untar(tmp, staging); err != nil {
			return err
		}
		os.RemoveAll(filepath.Join(base, "python"))
		if err := os.Rename(filepath.Join(staging, "python"), filepath.Join(base, "python")); err != nil {
			return err
		}
		os.RemoveAll(staging)
		have = state{Core: have.Core, Python: want.Python}
		writeState(stateFile, have)
	}

	if have.Libs != want.Libs {
		say("2/3  Installing the core libraries...")
		req := filepath.Join(base, "requirements-core.txt")
		if err := os.WriteFile(req, requirements, 0o644); err != nil {
			return err
		}
		wheelDir := filepath.Join(base, "wheels")
		entries, err := wheels.ReadDir("wheels")
		if err != nil {
			return err
		}
		for _, e := range entries {
			b, err := wheels.ReadFile("wheels/" + e.Name())
			if err != nil {
				return err
			}
			if err := writeFile(filepath.Join(wheelDir, e.Name()), bytes.NewReader(b)); err != nil {
				return err
			}
		}
		logFile, err := os.Create(filepath.Join(base, "setup.log"))
		if err != nil {
			return err
		}
		defer logFile.Close()
		cmd := exec.Command(python, "-m", "pip", "install", "--disable-pip-version-check", "--no-warn-script-location",
			"--only-binary=:all:", "--find-links", wheelDir, "-r", req)
		cmd.Env, cmd.SysProcAttr = pyEnv(), hidden()
		cmd.Stdout = io.MultiWriter(logFile, console)
		cmd.Stderr = cmd.Stdout
		if err := cmd.Run(); err != nil {
			return fmt.Errorf("installing the libraries failed (%v). Details: %s", err, logFile.Name())
		}
		have.Libs = want.Libs
		writeState(stateFile, have)
	}

	say("3/3  Preparing the Toolkit...")
	if err := unpackCore(app); err != nil {
		return err
	}
	return writeState(stateFile, want)
}

func run() error {
	local := os.Getenv("LOCALAPPDATA")
	if local == "" {
		return errors.New("LOCALAPPDATA is not set")
	}
	base := filepath.Join(local, "ScientificToolkit")
	if err := os.MkdirAll(base, 0o755); err != nil {
		return err
	}
	if err := setup(base); err != nil {
		return fmt.Errorf("Setup did not finish:\n\n%v\n\nStart the program again. The first start needs a working internet connection.", err)
	}
	closeConsole()

	logPath := filepath.Join(base, "toolkit.log")
	logFile, err := os.Create(logPath)
	if err != nil {
		return err
	}
	defer logFile.Close()
	cmd := exec.Command(filepath.Join(base, "python", "python.exe"), "Scientific-Toolkit.py")
	cmd.Dir = filepath.Join(base, "app")
	cmd.Env, cmd.SysProcAttr = pyEnv(), hidden()
	cmd.Stdout, cmd.Stderr = logFile, logFile
	if err := cmd.Run(); err != nil {
		return fmt.Errorf("The Toolkit stopped with an error.\n\nPlease send this file to the developer:\n%s", logPath)
	}
	return nil
}

func main() {
	if err := run(); err != nil {
		closeConsole()
		messageBox(err.Error())
		os.Exit(1)
	}
}
