"""One owner-authorized session. Launch separately with isolated system Python."""
import http.client
import json
import os
from pathlib import Path
import shlex
import signal
import socket
import stat
import struct
import subprocess
import time

UNIT = "ollama.service"
DROP = Path("/run/systemd/system/ollama.service.d/zzzz-glimmerbench.conf")
OPTIONS = {b"B": ("q8_0","1"), b"C": ("f16","1"), b"D": ("f16","0")}
KV = "OLLAMA_KV_CACHE_TYPE"
FLASH = "OLLAMA_FLASH_ATTENTION"


def command(*args):
    return subprocess.run(args, stdin=subprocess.DEVNULL, capture_output=True, text=True,
                          env={"PATH":"/usr/bin:/usr/sbin","LC_ALL":"C"}, check=True,
                          timeout=25).stdout.strip()


def systemctl(*args):
    return command("/usr/bin/systemctl","--no-ask-password",*args)


def settings():
    fields = shlex.split(systemctl("show",UNIT,"-p","Environment","--value"))
    return dict(field.split("=",1) for field in fields)


def check_process(pid,target):
    fields = Path(f"/proc/{pid}/environ").read_bytes().split(b"\0")
    env = dict(f.split(b"=",1) for f in fields if b"=" in f)
    for key in (KV,FLASH):
        desired = target[key].encode() if key in target else None
        if env.get(key.encode())!=desired:
            raise RuntimeError(f"Running service differs from unit for {key}")


class ResidentBusy(RuntimeError):
    """A model or worker is still present. Never force its release."""


def idle_pid():
    pid = int(systemctl("show",UNIT,"-p","MainPID","--value"))
    if pid<=1 or Path(f"/proc/{pid}/comm").read_text().strip()!="ollama":
        raise RuntimeError("Ollama service identity unavailable")
    listeners = command("/usr/bin/ss","-Hltnp","sport = :11434").splitlines()
    if (len(listeners)!=1 or listeners[0].split()[3]!="127.0.0.1:11434"
            or f"pid={pid}," not in listeners[0]):
        raise RuntimeError("Unexpected Ollama listener")
    conn = http.client.HTTPConnection("127.0.0.1",11434,timeout=3)
    try:
        conn.request("GET","/api/ps")
        response = conn.getresponse()
        models = json.loads(response.read(65536))["models"] if response.status==200 else None
        if not isinstance(models,list):
            raise RuntimeError("Ambiguous model inventory")
        if models:
            raise ResidentBusy("Resident model")
    finally:
        conn.close()
    for path in Path("/proc").glob("[0-9]*/comm"):
        try:
            if path.read_text().strip() in ("llama-server","ollama_llama_ser"):
                raise ResidentBusy("Active model worker")
        except ProcessLookupError:
            continue
        except FileNotFoundError:
            continue
    if command("/usr/bin/ss","-Htn","state","established","sport = :11434"):
        raise RuntimeError("Active inference client")
    return pid


class Profiles:
    def __init__(self):
        self.original = self.expected = settings()
        if self.original.get(KV)!="q4_0" or self.original.get(FLASH) not in (None,"auto","1","true"):
            raise RuntimeError("Start from reviewed q4_0 and Flash Attention on/auto")
        self.pid = idle_pid()
        check_process(self.pid,self.original)
        self.owned = None
        self.dirty = False
        self.next = None

    def remove(self):
        if self.owned is not None:
            current = DROP.lstat()
            if not os.path.samestat(current,self.owned):
                raise RuntimeError("Temporary drop-in replaced externally")
            DROP.unlink()
            self.owned = None

    def restart(self, target, *, restoring=False):
        systemctl("daemon-reload")
        deadline = time.monotonic()+30
        while True:
            if settings()!=target:
                raise RuntimeError("Service state changed before restart")
            try:
                current = idle_pid()
                break
            except ResidentBusy:
                # After cancellation a short-lived worker can outlast the queue.
                # Wait only on restoration, then repeat every idle/identity check.
                if not restoring or time.monotonic()>=deadline:
                    raise
                time.sleep(1)
        if current!=self.pid:
            raise RuntimeError("Service state changed before restart")
        systemctl("try-restart",UNIT)
        # Type=simple can report success before the API listener is ready.
        deadline = time.monotonic()+15
        while True:
            try:
                new = idle_pid()
                break
            except (OSError,RuntimeError,http.client.HTTPException):
                if time.monotonic()>=deadline:
                    raise
                time.sleep(.5)
        if new==self.pid or settings()!=target:
            raise RuntimeError("Service restart unverified")
        self.pid = new
        check_process(new,target)
        self.expected = target

    def switch(self, code):
        if code not in OPTIONS or (self.next is not None and code!=self.next):
            raise RuntimeError("Unexpected profile sequence")
        if settings()!=self.expected or idle_pid()!=self.pid:
            raise RuntimeError("Service changed outside the session")
        kv,flash = OPTIONS[code]
        DROP.parent.mkdir(mode=0o755,exist_ok=True)
        info = DROP.parent.lstat()
        if not stat.S_ISDIR(info.st_mode) or info.st_uid or info.st_mode & 0o022:
            raise RuntimeError("Unsafe drop-in directory")
        self.remove()
        with DROP.open("x") as f:
            self.owned = os.fstat(f.fileno())
            self.dirty = True
            f.write(f'[Service]\nEnvironment="{KV}={kv}"\nEnvironment="{FLASH}={flash}"\n')
        self.restart({**self.original,KV:kv,FLASH:flash})
        self.next = {b"B":b"C",b"C":b"D",b"D":b""}[code]
        print(f"Verified {code.decode()} profile",flush=True)

    def restore(self):
        if self.dirty:
            self.remove()
            # Remove our runtime settings even if an active client, changed PID
            # or failed service prevents a safe restart. Never force release.
            self.restart(self.original,restoring=True)
            self.dirty = False
            print("Original Ollama profile restored",flush=True)


def serve(conn):
    session = Profiles()
    engineering_deadline = None
    try:
        while True:
            # G8 and H8 share one Q8 profile for up to 295 minutes.
            timeout = (5 if session.next==b"C" else 4)*3600+600
            if engineering_deadline is not None:
                timeout = engineering_deadline-time.monotonic()
                if timeout<=0:
                    raise TimeoutError("Engineering profile session expired")
            conn.settimeout(timeout)
            code = conn.recv(16)
            if code in (b"",b"restore"):
                break
            if code==b"I" and session.next is None and engineering_deadline is None:
                # The first two parts retain Q4. Permit just one later Q8 switch.
                engineering_deadline = time.monotonic()+16*3600+600
                conn.sendall(b"ready")
                continue
            if engineering_deadline is not None and (code!=b"B" or session.next is not None):
                raise RuntimeError("Only one Q8 switch allowed for engineering")
            session.switch(code)
            conn.sendall(b"ok")
    finally:
        session.restore()
    if code:
        conn.sendall(b"restored")


def main():
    uid = int(os.environ["PKEXEC_UID"])
    if os.getuid()!=0 or uid<=0:
        raise RuntimeError("Use pkexec from the benchmark account")
    os.umask(0o077)
    address = f"/run/glimmerbench-{uid}.sock"
    with socket.socket(socket.AF_UNIX,socket.SOCK_SEQPACKET) as listener:
        listener.bind(address)
        try:
            os.chown(address,uid,-1)
            listener.listen(1)
            listener.settimeout(900)
            print("Ready for one benchmark connection within 15 minutes.",flush=True)
            conn,_ = listener.accept()
            with conn:
                _,peer,_ = struct.unpack("3i",conn.getsockopt(socket.SOL_SOCKET,socket.SO_PEERCRED,12))
                if peer!=uid:
                    raise RuntimeError("Wrong benchmark account")
                listener.close()
                # The unprivileged queue owns cancellation and closes the
                # connection after cleanup. Keep the helper alive to restore.
                signal.signal(signal.SIGINT,signal.SIG_IGN)
                signal.signal(signal.SIGHUP,signal.SIG_IGN)
                serve(conn)
        finally:
            os.unlink(address)


if __name__=="__main__":
    main()
