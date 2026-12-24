"""A persistent R session driven through pipes (no rpy2). Tk-free.

One Rscript process runs a small read-eval loop on its standard input, so variables, loaded packages and fitted models
stay alive between commands (the old console started a fresh R for every command). Each command is written to a
temporary file and run with source(print.eval = TRUE), inside tryCatch, so an error prints a message instead of
ending the session. Standard error is merged into standard output; a sentinel line marks the end of each command.
"""
import csv
import os
import queue
import shutil
import subprocess
import sys
import tempfile
import threading
import time

SENTINEL = "<<<TK-R-DONE>>>"

LOOP = r'''
options(warn = 1, width = 100, max.print = 1000, repos = c(CRAN = "https://cloud.r-project.org"),
        device = function(...) png(file = file.path(Sys.getenv("TK_PLOT_DIR"), sprintf("plot_%03d_%%03d.png", .tk_n <<- .tk_n + 1)),
                                   width = 900, height = 650, res = 110))
.tk_n <- 0
.tk_con <- file("stdin", "r")
repeat {
  .l <- readLines(.tk_con, n = 1)
  if (length(.l) == 0) break
  if (startsWith(.l, "RUN ")) {
    tryCatch(
      source(substring(.l, 5), echo = FALSE, print.eval = TRUE, local = FALSE),
      error = function(e) cat("Error:", conditionMessage(e), "\n"),
      interrupt = function(i) cat("Interrupted\n"))
    graphics.off()
    cat("\n@@SENT@@\n")
    flush(stdout())
  }
}
'''.replace("@@SENT@@", SENTINEL)


def find_rscript():
    p = shutil.which("Rscript")
    if p:
        return p
    try:
        from engines import external_tools as xt
        return xt.find_tool("r")
    except Exception:
        return None


def write_csv(rows, path):
    """Write the table (a list of dicts) to CSV. The header is the union of every row's columns in first-seen order."""
    names = list(dict.fromkeys(k for row in rows for k in row))
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=names, restval="")
        w.writeheader()
        w.writerows(rows)
    return names


def r_string(path):
    """A path as an R string literal (forward slashes work everywhere, including Windows)."""
    return '"' + str(path).replace("\\", "/").replace('"', '\\"') + '"'


class RSession:
    def __init__(self, rscript=None, workdir=None):
        self.rscript = rscript or find_rscript()
        self.dir = workdir or tempfile.mkdtemp(prefix="tk_r_")
        self.plot_dir = os.path.join(self.dir, "plots")
        os.makedirs(self.plot_dir, exist_ok=True)
        self.proc = None
        self._q = queue.Queue()
        self._lock = threading.Lock()
        self._n = 0

    # ------------------------------------------------------------------ process
    @property
    def alive(self):
        return self.proc is not None and self.proc.poll() is None

    def start(self):
        if self.alive:
            return True
        if not self.rscript:
            return False
        loop = os.path.join(self.dir, "loop.R")
        with open(loop, "w", encoding="utf-8") as f:
            f.write(LOOP)
        env = dict(os.environ, TK_PLOT_DIR=self.plot_dir)
        self._q = queue.Queue()
        self.proc = subprocess.Popen([self.rscript, "--vanilla", loop], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                     stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace",
                                     env=env, cwd=self.dir, bufsize=1)
        threading.Thread(target=self._reader, args=(self.proc, self._q), daemon=True).start()
        return True

    def _reader(self, proc, q):
        try:
            for line in proc.stdout:
                q.put(line)
        finally:
            q.put(None)                       # the process ended

    def close(self):
        p, self.proc = self.proc, None
        if p is not None:
            try:
                p.stdin.close()
            except Exception:
                pass
            try:
                p.terminate()
            except Exception:
                pass

    def restart(self):
        self.close()
        return self.start()

    def interrupt(self):
        """Stop the running command. On Linux / macOS this is a real interrupt (the session and its variables stay);
        elsewhere the only way is to end the process, so the caller restarts the session."""
        if not self.alive:
            return "dead"
        try:
            import signal
            if hasattr(signal, "SIGINT") and os.name == "posix":
                self.proc.send_signal(signal.SIGINT)
                return "interrupted"
        except Exception:
            pass
        self.close()
        return "killed"

    # ------------------------------------------------------------------ running
    def run(self, code, timeout=120, on_line=None):
        """Run R code. Returns (output text, ok, new plot files). ok is False when the session died or timed out
        (the session is then closed; start() again to get a fresh one)."""
        with self._lock:
            if not self.start():
                return "R was not found on this computer.", False, []
            self._n += 1
            path = os.path.join(self.dir, f"cmd_{self._n}.R")
            with open(path, "w", encoding="utf-8") as f:
                f.write(code if code.endswith("\n") else code + "\n")
            before = set(os.listdir(self.plot_dir))
            try:
                self.proc.stdin.write("RUN " + path.replace("\\", "/") + "\n")
                self.proc.stdin.flush()
            except Exception as e:
                self.close()
                return f"Could not talk to R: {e}", False, []
            out, ok, end = [], True, time.time() + timeout
            while True:
                left = end - time.time()
                if left <= 0:
                    self.close()
                    out.append(f"\nTimed out after {timeout} s; the R session was stopped (variables are lost).\n")
                    ok = False
                    break
                try:
                    line = self._q.get(timeout=min(left, 0.5))
                except queue.Empty:
                    continue
                if line is None:
                    out.append("\nThe R session ended unexpectedly.\n")
                    ok = False
                    break
                if line.strip() == SENTINEL:
                    break
                out.append(line)
                if on_line:
                    on_line(line)
            try:
                os.unlink(path)
            except OSError:
                pass
            new = sorted(set(os.listdir(self.plot_dir)) - before)
            text = "".join(out)
            while text.endswith("\n\n"):
                text = text[:-1]
            return text, ok, [os.path.join(self.plot_dir, n) for n in new]

    def load_table(self, rows, name="samples", timeout=120):
        """Put a list of dicts into the session as the data frame `name`."""
        path = os.path.join(self.dir, f"{name}.csv")
        write_csv(rows, path)
        code = f'{name} <- read.csv({r_string(path)}, stringsAsFactors = FALSE)\n'
        return self.run(code, timeout)
