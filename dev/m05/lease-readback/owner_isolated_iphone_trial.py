"""One-shot, owner-run private fixture. No call to the original daemon can mutate it."""
import hashlib
import json
import os
from pathlib import Path
import platform
import secrets
import signal
import stat
import subprocess as sp
import sys
import tempfile
import time
from datetime import datetime, timezone

from detached_tailnet_guard import TAG, diagnose
from owner_trial_backend import Backend, require
from candidate_peer_observer import sample_existing
from single_result_surface import LANDING
from test_native_browser_http import inspect_checkout

OLD=Path("/run/tailscale/tailscaled.sock")
TS="/usr/bin/tailscale"
TSD="/usr/sbin/tailscaled"
TIMEOUT="/usr/bin/timeout"
OLD_READ={("status","--json"),("debug","prefs")}
WAIT=900


def cli(sock,*args,seconds=4,show=False):
    require(Path(sock).resolve()!=OLD or tuple(args) in OLD_READ,"ORIGINAL_DAEMON_IS_READ_ONLY")
    try:
        return sp.run([TS,"--socket",str(sock),*args],check=True,timeout=seconds,
                      stdin=None if show else sp.DEVNULL,
                      stdout=None if show else sp.PIPE,
                      stderr=None if show else sp.DEVNULL).stdout
    except (sp.CalledProcessError,sp.TimeoutExpired,OSError):
        raise RuntimeError("TAILSCALE_"+args[0].upper()+"_REFUSED") from None


def query(sock,*args):
    try:
        return json.loads(cli(sock,*args))
    except (ValueError,TypeError):
        raise RuntimeError("TAILSCALE_SNAPSHOT_NOT_READABLE") from None


def valid_foreground(config,port):
    if type(config) is not dict or set(config)!={"Foreground"}:
        return False
    mappings=config["Foreground"]
    if type(mappings) is not dict or len(mappings)!=1:
        return False
    entry=next(iter(mappings.values()))
    return type(entry) is dict and entry=={"TCP":{"443":{"TCPForward":f"127.0.0.1:{port}"}}}


def status_samples(sock,*,forward_port=None,unshield=False):
    # All values come from authenticated local Unix control sockets, not from the browser.
    old,p_old=query(OLD,"status","--json"),query(OLD,"debug","prefs")
    now,p_now=query(sock,"status","--json"),query(sock,"debug","prefs")
    net=query(sock,"debug","netmap")
    serve,funnel=query(sock,"serve","status","--json"),query(sock,"funnel","status","--json")
    if forward_port is not None:
        require(valid_foreground(serve,forward_port) and (funnel=={} or valid_foreground(funnel,forward_port)),
                "FOREGROUND_TCP_FORWARD_NOT_EXACT")
        # Preserve the pure guard's pre-open contract. The actual values were checked above
        # and ShieldsUp below; this normalization does not amend any LocalAPI configuration.
        serve,funnel={},{}
    require(p_now.get("ShieldsUp") is not unshield and type(p_now.get("ShieldsUp")) is bool,
            "EPHEMERAL_SHIELD_WRONG_PHASE")
    expected=diagnose(old,p_old,now,dict(p_now,ShieldsUp=True),net,serve,funnel)
    require(expected=="OFFLINE_GATE_PASSED_NOT_OPENED",expected)
    return now["Self"]["DNSName"].rstrip(".")


def stop(process):
    if process is None or process.poll() is not None:
        return
    process.terminate()
    try:
        process.wait(timeout=4)
    except sp.TimeoutExpired:
        process.kill()
        process.wait(timeout=3)


def owned_file(path):
    s=path.lstat()
    require(stat.S_ISREG(s.st_mode) and s.st_uid==os.geteuid() and not s.st_mode & 0o077,
            "CERTIFICATE_STORAGE_NOT_PRIVATE")


def arm_state_root():
    root=Path(__file__).resolve().parents[3]
    s=root.stat()
    require(root.name.startswith("m05-iphone-ready.") and root.parent==Path("/tmp")
            and s.st_uid==os.geteuid() and not s.st_mode & 0o077,
            "LAUNCHER_NOT_IN_PRIVATE_STAGING")
    return root


def require_integrity(root):
    manifest=(root/"fixture-sha256s.json").read_bytes()
    expected=os.environ.get("JARVIS_M05_CODE_SHA256","")
    require(hashlib.sha256(manifest).hexdigest()==expected,"STAGED_MANIFEST_CHANGED")
    n=json.loads(manifest)
    have={str(x.relative_to(root)) for x in root.rglob("*.py")} - {"verified-bootstrap.py"}
    require(have==set(n) and all((root/k).resolve()==root/k and not (root/k).is_symlink()
                        and hashlib.sha256((root/k).read_bytes()).hexdigest()==v
                        for k,v in n.items()),"STAGED_PYTHON_CHANGED")


def one_shot(root,stock,stage,*,diagnostic_only=False):
    daemon=relay=app=None
    sock=root/"new.sock"
    require(sock.resolve()!=OLD,"CONTROL_SOCKET_NOT_DISTINCT")
    require(not (stage/"USED").exists(),"TRIAL_ALREADY_ATTEMPTED")
    os.umask(0o077)
    cert,key=root/"fixture.pem",root/"fixture.key"
    env={"PATH":"/usr/bin:/bin","HOME":str(root),"LANG":"C.UTF-8","TS_NO_LOGS_NO_SUPPORT":"true"}
    name="read-test-"+secrets.token_hex(6)   # no personal names in certificate-transparency logs
    shutdown=False
    try:
        require(query(OLD,"debug","prefs").get("ShieldsUp") is True,"LEGACY_BASELINE_NOT_CONFIRMED")
        (root/"state").mkdir(mode=0o700)
        daemon=sp.Popen([TIMEOUT,"-k","5s","1170s",TSD,"--tun=userspace-networking","--state=mem:",
            "--statedir="+str(root/"state"),"--socket="+str(sock),"--port=0"],
            env=env,stdout=sp.DEVNULL,stderr=sp.DEVNULL)
        deadline=time.monotonic()+8
        while not sock.exists() and daemon.poll() is None and time.monotonic()<deadline:
            time.sleep(.1)
        require(sock.is_socket() and sock.stat().st_uid==os.geteuid(),"EPHEMERAL_DAEMON_NOT_READY")
        print("Nouveau nœud de test uniquement. Si Tailscale affiche un lien de connexion, ouvre-le pour l’inscrire.",flush=True)
        cli(sock,"up","--hostname="+name,"--advertise-tags="+TAG,"--shields-up","--ssh=false",
            "--accept-dns=false","--accept-routes=false","--netfilter-mode=off","--timeout=120s",
            seconds=125,show=True)
        if diagnostic_only:
            print("M05_PREOPEN_DIAGNOSTIC="+json.dumps(sample_existing(sock),sort_keys=True),flush=True)
            return
        hostname=status_samples(sock)
        require(hostname.split(".",1)[0]==name,"CANDIDATE_NAME_CHANGED")
        cli(sock,"cert","--cert-file",str(cert),"--key-file",str(key),hostname,seconds=30)
        require(cert.resolve()==cert and key.resolve()==key,"CERTIFICATE_STORAGE_NOT_PRIVATE")
        os.chmod(cert,0o600)
        os.chmod(key,0o600)
        owned_file(cert)
        owned_file(key)
        fixture=root/"fixture"
        fixture.mkdir(mode=0o700)
        app=Backend(fixture,stock,hostname,cert,key,seconds=WAIT)
        app.start()
        app.preflight()
        require(status_samples(sock)==hostname and app.window.active(),"PREFLIGHT_CHANGED")
        # Consume exactly once before publication; a failed activation is not retried.
        fd=os.open(stage/"USED",os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
        os.close(fd)
        remain=max(1,int(app.expiry_mono-time.monotonic()))
        relay=sp.Popen([TIMEOUT,"-k","3s",f"{remain}s",TS,"--socket",str(sock),"serve","--tcp=443",
                        f"tcp://127.0.0.1:{app.port}"],stdin=sp.DEVNULL,stdout=sp.DEVNULL,stderr=sp.DEVNULL)
        t=time.monotonic()+6
        while time.monotonic()<t and relay.poll() is None:
            if valid_foreground(query(sock,"serve","status","--json"),app.port):
                break
            time.sleep(.15)
        require(relay.poll() is None and app.window.active(),"FOREGROUND_SERVE_DID_NOT_START")
        require(status_samples(sock,forward_port=app.port)==hostname,"INACTIVE_ROUTE_DID_NOT_MATCH")
        # Only this socket belongs to the new ephemeral node, never the original daemon.
        require(sock!=OLD and sock.is_socket(),"NOT_EPHEMERAL_CONTROL_SOCKET")
        cli(sock,"set","--shields-up=false")
        require(status_samples(sock,forward_port=app.port,unshield=True)==hostname and app.window.active(),
                "OPEN_ROUTE_DID_NOT_MATCH")
        print(f"SAFARI : https://{hostname}{LANDING}\nIdentifiant : {app.form_user}"
              f"\nMot de passe temporaire : {app.form_secret}"
              f"\nFermeture au plus tard : {datetime.fromtimestamp(app.expiry,timezone.utc):%H:%M:%S UTC}"
              "\nSur l’iPhone connecté à Tailscale, ouvre ce lien dans Safari. Ctrl+C ferme la fenêtre.",
              flush=True)
        while app.window.active() and relay.poll() is None:
            time.sleep(min(1.5,max(0,app.expiry_mono-time.monotonic())))
            if app.window.active():
                require(status_samples(sock,forward_port=app.port,unshield=True)==hostname,"ROUTE_SCOPE_CHANGED")
        shutdown=True
    finally:
        # Reachability ends even if the logout command fails, because Serve and the listener are stopped.
        if app is not None:
            app.window.close()
        if sock.is_socket() and not diagnostic_only:
            try:
                cli(sock,"set","--shields-up=true",seconds=3)
            except RuntimeError:
                pass
        stop(relay)
        backend_closed=app is None or app.close()
        logout_confirmed=False
        if sock.is_socket():
            try:
                cli(sock,"logout",seconds=8)
                logout_confirmed=True
            except RuntimeError:
                pass
        stop(daemon)
        require(query(OLD,"debug","prefs").get("ShieldsUp") is True,"LEGACY_BASELINE_CHANGED_OUTSIDE_TRIAL")
        require(backend_closed,"BACKEND_CLOSURE_UNVERIFIED")
        if shutdown or (stage/"USED").exists():
            print("ACCÈS FERMÉ. "+("Nœud déconnecté." if logout_confirmed else
                "Déconnexion côté Tailscale non confirmée ; entrée Serve et service locaux à l’arrêt."),flush=True)


def main():
    require(sys.version_info[:2]==(3,14) and os.geteuid()!=0 and platform.machine()=="aarch64",
            "UTILISER_LE_TERMINAL_ORACLE_ARM_COMPTE_ORDINAIRE")
    args=sys.argv[1:]
    require(args in ([],["--verify-only"],["--diagnose-only"]),"UNKNOWN_MODE")
    stage=arm_state_root()
    require_integrity(stage)
    home=Path.home()
    stock=(home/"jarvis-qual-dev.mTYujGp0"/"app").resolve(strict=True)
    inspect_checkout(stock)
    if args==["--verify-only"]:
        require(query(OLD,"debug","prefs").get("ShieldsUp") is True,"LEGACY_BASELINE_NOT_CONFIRMED")
        require(not (stage/"USED").exists(),"TRIAL_ALREADY_ATTEMPTED")
        require(all(Path(p).is_file() and os.access(p,os.X_OK) for p in (TS,TSD,TIMEOUT)),"REQUIRED_BINARIES_MISSING")
        print("M05_STAGING_VERIFIED_ONLY: code, native stock, binaries and original protection; no enrollment or route.")
        return
    require(sys.stdin.isatty() and sys.stdout.isatty(),"OPEN_ONLY_FROM_OWNER_INTERACTIVE_TERMINAL")
    for sig in (signal.SIGHUP,signal.SIGTERM):
        signal.signal(sig,lambda *_: (_ for _ in ()).throw(KeyboardInterrupt()))
    from unittest.mock import patch
    with tempfile.TemporaryDirectory(prefix="m05-ephemeral-",dir="/tmp") as scratch:
        env={k:os.environ["LANG"] for k in ("LANG",) if k in os.environ}
        env.update(PATH="/usr/bin:/bin",HOME=scratch,HERMES_HOME=scratch,XDG_CONFIG_HOME=scratch,
                   XDG_CACHE_HOME=scratch,GIT_OPTIONAL_LOCKS="0",PYTHONDONTWRITEBYTECODE="1")
        with patch.dict(os.environ,env,clear=True):
            one_shot(Path(scratch),stock,stage,diagnostic_only=args==["--diagnose-only"])


if __name__=="__main__":
    try:
        main()
    except RuntimeError as e:
        print("M05 arrêté sans relance automatique :", str(e),file=sys.stderr)
        sys.exit(2)
    except KeyboardInterrupt:
        print("M05 interrompu.",file=sys.stderr)
