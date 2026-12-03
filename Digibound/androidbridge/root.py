"""Optional root access. Digibound never needs root for conversion, but data transfer between apps does."""
import shlex
import subprocess


def run(command, timeout=120):
    """Run a command through su. Returns (exit_code, output). Never raises on missing su."""
    try:
        proc = subprocess.run(["su", "-c", command], capture_output=True, text=True, timeout=timeout)
        return proc.returncode, (proc.stdout + proc.stderr).strip()
    except FileNotFoundError:
        return 127, "The su binary was not found. This device is not rooted."
    except subprocess.TimeoutExpired:
        return 124, "The root command timed out."


def available():
    code, out = run("id -u", timeout=20)
    return code == 0 and out.strip().endswith("0")


def quote(text):
    return shlex.quote(text)
