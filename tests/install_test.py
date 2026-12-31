"""Run install.sh in a throwaway home with stand-in commands. Installs nothing. Needs a Strix Halo CPU and the Qt parts."""
import os
import pty
import shutil
import sys
import tempfile
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
failed = 0
REAL = ("bash", "cat", "dirname", "readlink", "install", "ln", "sed", "grep", "env")


def run(have, answers, helper="paru", works=True, tty=True):
    """have: parts already present. Returns (exit code, output, commands run, app installed)."""
    home = tempfile.mkdtemp()
    fake = home + "/fake"
    os.mkdir(fake)
    for name in REAL:
        os.symlink(shutil.which(name), f"{fake}/{name}")
    def script(name, body):
        with open(f"{fake}/{name}", "w") as f:
            f.write("#!/bin/bash\n" + body)
        os.chmod(f"{fake}/{name}", 0o755)
    log = f'echo "$(basename $0) $*" >> {home}/log\n'
    script("basename", 'echo "${1##*/}"\n')
    script("pacman", "")
    script("sudo", log)
    script("systemctl", '[[ $* == *z13gui* ]] && exit 1\nexit 0\n')
    script("modinfo", f"[[ -e {home}/driver ]]\n")
    if "driver" in have:
        open(home + "/driver", "w").close()
    if "z13ctl" in have:
        script("z13ctl", "")
    if helper:
        script(helper, log + (f'[[ $* == *ryzen_smu* ]] && echo > {home}/driver\n[[ $* == *z13ctl* ]] && {{ echo > {fake}/z13ctl; '
                              f'{shutil.which("chmod")} +x {fake}/z13ctl; }}\nexit 0\n' if works else "exit 1\n"))
    env = {"PATH": fake, "HOME": home, "LANG": "C"}
    pid, fd = pty.fork()
    if pid == 0:
        if not tty:
            os.dup2(os.open("/dev/null", os.O_RDONLY), 0)
        os.execve(ROOT + "/install.sh", ["install.sh"], env)
    if tty:
        os.write(fd, "".join(a + "\n" for a in answers).encode())
    out = b""
    while True:
        try:
            data = os.read(fd, 4096)
        except OSError:
            break
        if not data:
            break
        out += data
    code = os.waitstatus_to_exitcode(os.waitpid(pid, 0)[1])
    ran = open(home + "/log").read().splitlines() if os.path.exists(home + "/log") else []
    result = code, out.decode(), ran, os.path.exists(home + "/.local/lib/z13-command/sensors.py")
    shutil.rmtree(home)
    return result


def check(name, ok, info):
    global failed
    failed += not ok
    print("PASS" if ok else "FAIL", name, "" if ok else info, flush=True)


r = run({"z13ctl", "driver"}, ["n"])
check("everything present: installs without offering anything", r[0] == 0 and r[3] and not r[2] and "ryzen_smu" not in r[1], r)
r = run(set(), ["y", "y", "n"])
check("both missing, yes to both: installs them and the app", r[0] == 0 and r[3] and len(r[2]) == 3 and r[2][0] == "paru -S --needed z13ctl-bin"
      and r[2][1].startswith("paru -S --needed ryzen_smu-dkms-git") and r[2][2] == "sudo modprobe ryzen_smu", r)
r = run({"z13ctl"}, ["n", "n"])
check("driver declined: the app is installed anyway", r[0] == 0 and r[3] and not r[2], r)
check("  and what won't work was said before and after the question",
      r[1].index("If you decline") < r[1].index("Install it now") < r[1].index("won't work:") and "real-time temperature of each CPU core" in r[1], r)
r = run(set(), ["n"])
check("z13ctl declined: stops and installs nothing", r[0] == 1 and not r[3] and not r[2], r)
r = run({"z13ctl"}, ["y", "n"], works=False)
check("driver install fails: says so and carries on", r[0] == 0 and r[3] and "couldn't be installed" in r[1] and "won't work" in r[1], r)
r = run(set(), ["y"], works=False)
check("z13ctl install fails: stops", r[0] == 1 and not r[3], r)
r = run({"z13ctl"}, ["n"], helper=None)
check("no AUR helper: explains and carries on", r[0] == 0 and r[3] and "won't work" in r[1] and "Install it now" not in r[1], r)
r = run({"z13ctl"}, ["y", "n"], helper="yay")
check("yay works too", r[3] and r[2] and r[2][0].startswith("yay -S --needed ryzen_smu-dkms-git"), r)
r = run({"z13ctl"}, [], tty=False)
check("not interactive: never installs packages", r[0] == 0 and r[3] and not r[2], r)
print("all passed" if not failed else f"{failed} failed")
sys.exit(failed)
