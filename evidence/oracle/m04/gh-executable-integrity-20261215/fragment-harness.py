import json, os, re, selectors, stat, subprocess, sys, tempfile, threading, time
from pathlib import Path

class Refusal(Exception):
    pass

def _repo_valid(repo):
    return isinstance(repo,str) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9-]{0,38}/[A-Za-z0-9_.-]{1,100}\Z",repo) is not None and repo.split("/")[1] not in {".",".."}

def strict_json(raw):
    return json.loads(bytes(raw).decode("utf-8"))

def _trusted_executable(exe):
    """Resolve and pin an executable only through root/current-UID path components."""
    try:
        if not exe.is_absolute():
            return None
        trusted_uids = {0, os.getuid()}
        resolved = Path("/")
        root_stat = resolved.stat()
        if (not stat.S_ISDIR(root_stat.st_mode) or root_stat.st_uid not in trusted_uids
                or root_stat.st_mode & (stat.S_IWGRP | stat.S_IWOTH)):
            return None
        pending = list(exe.parts[1:])
        symlink_count = 0
        while pending:
            part = pending.pop(0)
            if part in {"", "."}:
                continue
            if part == "..":
                resolved = resolved.parent
                continue
            candidate = resolved / part
            s = candidate.lstat()
            if stat.S_ISLNK(s.st_mode):
                if s.st_uid not in trusted_uids:
                    return None
                symlink_count += 1
                if symlink_count > 40:
                    return None
                target = Path(os.readlink(candidate))
                if target.is_absolute():
                    resolved = Path("/")
                    pending = list(target.parts[1:]) + pending
                else:
                    pending = list(target.parts) + pending
                continue
            if pending:
                if (not stat.S_ISDIR(s.st_mode) or s.st_uid not in trusted_uids
                        or ((s.st_mode & (stat.S_IWGRP | stat.S_IWOTH))
                            and not (s.st_mode & stat.S_ISVTX))):
                    return None
                resolved = candidate
                continue
            if (not stat.S_ISREG(s.st_mode) or not os.access(candidate, os.X_OK)
                    or s.st_uid not in trusted_uids
                    or s.st_mode & (stat.S_IWGRP | stat.S_IWOTH | stat.S_ISUID | stat.S_ISGID)):
                return None
            return candidate
        return None
    except (OSError, RuntimeError):
        return None

MAX_RESPONSE_BYTES=2*1024*1024

class GhReadOnlyGet:
    """Candidate fragment matching jarvis/github_document.py @ 120d9aeaaeafde7edbf1b51ee57443c6e557bbbb; baseline @ 13b895e77c469aac565068a063cf4ee0d8c9cd27."""
    def __init__(self,repo,gh,home,token,*,max_calls,wall_seconds,timeout=12.0,is_running=None):
        if (not _repo_valid(repo) or not isinstance(token,str) or not token
                or len(token)>4096 or any(c.isspace() for c in token)
                or type(timeout) not in (int,float) or not 0<timeout<=30
                or type(max_calls) is not int or not 1<=max_calls<=128
                or type(wall_seconds) not in (int,float) or not 0<wall_seconds<=600
                or (is_running is not None and not callable(is_running))):
            raise Refusal("GH_CONTROLLER_CONFIG_INVALID")
        exe=Path(gh)
        root=Path(home)
        cfg=root/"gh"
        if not exe.is_absolute() or not exe.is_file() or not os.access(exe,os.X_OK):
            raise Refusal("GH_EXECUTABLE_UNAVAILABLE")
        trusted_exe = _trusted_executable(exe)
        if trusted_exe is None:
            raise Refusal("GH_EXECUTABLE_UNTRUSTED")
        for p in (root,cfg):
            if (not p.is_absolute() or p.is_symlink() or not p.is_dir()
                    or p.resolve()!=p):
                raise Refusal("GH_PRIVATE_HOME_REQUIRED")
            s=p.stat()
            if s.st_uid!=os.getuid() or stat.S_IMODE(s.st_mode)!=0o700:
                raise Refusal("GH_PRIVATE_HOME_REQUIRED")
        if any(cfg.iterdir()):
            raise Refusal("GH_CONFIG_NOT_EMPTY")
        self._repo,self._gh,self._timeout=repo,str(trusted_exe),timeout
        self._is_running=is_running
        self._revoked=threading.Event()
        self._budget_lock=threading.Lock()
        self._remaining=max_calls
        self._wall_deadline=time.monotonic()+wall_seconds
        self._env={"PATH":os.defpath,"HOME":str(root),"GH_CONFIG_DIR":str(cfg),
                   "GH_TOKEN":token,"GH_PROMPT_DISABLED":"1",
                   "GH_NO_UPDATE_NOTIFIER":"1","GH_NO_EXTENSION_UPDATE_NOTIFIER":"1",
                   "GIT_TERMINAL_PROMPT":"0","LANG":"C.UTF-8"}

    def _check_running(self):
        if self._is_running is None:
            return
        if self._revoked.is_set():
            raise Refusal("GH_CONTROLLER_REVOKED")
        try:
            allowed=self._is_running() is True
        except Exception:
            allowed=False
        if not allowed:
            self._revoked.set()
        if self._revoked.is_set():
            raise Refusal("GH_CONTROLLER_REVOKED")

    def __call__(self,endpoint):
        prefix="repos/"+self._repo+"/git/"
        if not isinstance(endpoint,str) or not endpoint.startswith(prefix):
            raise Refusal("GH_ENDPOINT_NOT_GRANTED")
        suffix=endpoint[len(prefix):]
        if suffix!="ref/heads/main" and not re.fullmatch(r"(?:commits|trees|blobs)/[0-9a-f]{40}",suffix):
            raise Refusal("GH_ENDPOINT_NOT_GRANTED")
        self._check_running()
        with self._budget_lock:
            now=time.monotonic()
            if self._remaining<=0 or now>=self._wall_deadline:
                raise Refusal("GH_CALL_BUDGET_EXHAUSTED")
            self._remaining-=1
            deadline=min(now+self._timeout,self._wall_deadline)
        args=[self._gh,"api","--hostname","github.com","--method","GET",
              "--header","Accept: application/vnd.github+json",
              "--header","X-GitHub-Api-Version: 2022-11-28",endpoint]
        out=bytearray()
        self._check_running()
        if time.monotonic()>=deadline:
            raise Refusal("GH_GET_TIMEOUT")
        try:
            p=subprocess.Popen(args,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,
                               stderr=subprocess.DEVNULL,env=self._env)
        except OSError as exc:
            raise Refusal("GH_GET_FAILED") from exc
        try:
            with selectors.DefaultSelector() as sel:
                sel.register(p.stdout,selectors.EVENT_READ)
                while True:
                    self._check_running()
                    remain=deadline-time.monotonic()
                    if remain<=0:
                        raise Refusal("GH_GET_TIMEOUT")
                    interval=remain if self._is_running is None else min(remain,0.1)
                    if not sel.select(interval):
                        continue
                    self._check_running()
                    chunk=os.read(p.stdout.fileno(),min(65536,MAX_RESPONSE_BYTES+1-len(out)))
                    if not chunk:
                        break
                    out.extend(chunk)
                    if len(out)>MAX_RESPONSE_BYTES:
                        raise Refusal("GH_RESPONSE_LIMIT")
            while True:
                self._check_running()
                remain=deadline-time.monotonic()
                if remain<=0:
                    raise Refusal("GH_GET_TIMEOUT")
                try:
                    code=p.wait(timeout=remain if self._is_running is None else min(remain,0.1))
                    break
                except subprocess.TimeoutExpired:
                    if self._is_running is None:
                        raise
            self._check_running()
            if code!=0:
                raise Refusal("GH_GET_FAILED")
        except subprocess.TimeoutExpired as exc:
            raise Refusal("GH_GET_TIMEOUT") from exc
        finally:
            if p.poll() is None:
                p.kill()
                p.wait(timeout=5)
            p.stdout.close()
        if time.monotonic()>=deadline:
            raise Refusal("GH_GET_TIMEOUT")
        try:
            obj=strict_json(out)
        except (Refusal,ValueError,UnicodeError) as exc:
            raise Refusal("GH_RESPONSE_INVALID") from exc
        if type(obj) is not dict:
            raise Refusal("GH_RESPONSE_INVALID")
        self._check_running()
        if time.monotonic()>=deadline:
            raise Refusal("GH_GET_TIMEOUT")
        return obj

def make_exe(path, capture=None):
    body="#!"+sys.executable+"\nimport os,pathlib\n"
    if capture is not None:
        body+="pathlib.Path("+repr(str(capture))+").write_text(os.environ['GH_TOKEN'])\n"
    body+="print('{}')\n"
    path.write_text(body)
    path.chmod(0o700)
    return path

def make_transport(exe,home):
    return GhReadOnlyGet("fixture/project",exe,home,"SYNTHETIC-ONLY-NOT-A-REAL-CREDENTIAL",max_calls=1,wall_seconds=10,timeout=3)

with tempfile.TemporaryDirectory(prefix="m04-gh-hardening-") as d:
    root=Path(d);os.chmod(root,0o700)
    home=root/"home";home.mkdir(mode=0o700);(home/"gh").mkdir(mode=0o700)
    safe=make_exe(root/"gh-safe")
    assert make_transport(safe,home)._remaining==1
    print("SAFE_PRIVATE_EXECUTABLE=ACCEPT")

    safe_link=root/"gh-safe-link";safe_link.symlink_to(safe)
    assert make_transport(safe_link,home)._remaining==1
    print("SYMLINK_WITH_TRUSTED_TARGET_AND_PRIVATE_PARENTS=ACCEPT")

    unsafe_file=make_exe(root/"gh-world-writable")
    unsafe_file.chmod(0o777)
    try:
        make_transport(unsafe_file,home)
        raise AssertionError("world-writable executable accepted")
    except Refusal as exc:
        assert str(exc)=="GH_EXECUTABLE_UNTRUSTED"
    print("GROUP_WORLD_WRITABLE_EXECUTABLE=REFUSE")

    unsafe_dir=root/"shared";unsafe_dir.mkdir(mode=0o777);os.chmod(unsafe_dir,0o777)
    unsafe_parent_exe=make_exe(unsafe_dir/"gh")
    try:
        make_transport(unsafe_parent_exe,home)
        raise AssertionError("untrusted writable parent accepted")
    except Refusal as exc:
        assert str(exc)=="GH_EXECUTABLE_UNTRUSTED"
    print("GROUP_WORLD_WRITABLE_PARENT=REFUSE")

    unsafe_target_dir=root/"shared-target";unsafe_target_dir.mkdir(mode=0o777);os.chmod(unsafe_target_dir,0o777)
    unsafe_target=make_exe(unsafe_target_dir/"gh")
    unsafe_link=root/"link-to-shared-gh";unsafe_link.symlink_to(unsafe_target)
    try:
        make_transport(unsafe_link,home)
        raise AssertionError("symlink to untrusted target accepted")
    except Refusal as exc:
        assert str(exc)=="GH_EXECUTABLE_UNTRUSTED"
    print("SYMLINK_TO_GROUP_WORLD_WRITABLE_TARGET=REFUSE")

    if os.getuid()==0 and hasattr(os,"lchown"):
        sticky=Path(tempfile.gettempdir())
        if sticky.stat().st_mode & stat.S_ISVTX:
            foreign_link=sticky/("m04-gh-foreign-link-"+str(os.getpid()))
            foreign_link.unlink(missing_ok=True)
            foreign_link.symlink_to(safe)
            try:
                os.lchown(foreign_link,65534,65534)
                try:
                    make_transport(foreign_link,home)
                    raise AssertionError("foreign-owned sticky-directory symlink accepted")
                except Refusal as exc:
                    assert str(exc)=="GH_EXECUTABLE_UNTRUSTED"
                print("FOREIGN_OWNED_STICKY_PARENT_SYMLINK=REFUSE")
            finally:
                foreign_link.unlink(missing_ok=True)
        else:
            print("FOREIGN_OWNED_STICKY_PARENT_SYMLINK=SKIP_NO_STICKY_PARENT")
    else:
        print("FOREIGN_OWNED_STICKY_PARENT_SYMLINK=SKIP_NEEDS_ROOT_LCHOWN")

    nested_foreign = Path(tempfile.gettempdir()) / ("m04-nested-foreign-" + str(os.getpid()))
    nested_outer_dir = root / "trusted"
    nested_outer_dir.mkdir(mode=0o700)
    nested_outer = nested_outer_dir / "gh"
    nested_foreign.unlink(missing_ok=True)
    try:
        nested_foreign.symlink_to(safe)
        os.lchown(nested_foreign,65534,65534)
        nested_outer.symlink_to(nested_foreign)
        try:
            make_transport(nested_outer,home)
            raise AssertionError("nested foreign-owned symlink accepted")
        except Refusal as exc:
            assert str(exc)=="GH_EXECUTABLE_UNTRUSTED"
        print("NESTED_FOREIGN_SYMLINK=REFUSE")
    finally:
        nested_outer.unlink(missing_ok=True)
        nested_foreign.unlink(missing_ok=True)

    inner_dir=root/"inner";inner_dir.mkdir(mode=0o700)
    outer_dir=root/"outer";outer_dir.mkdir(mode=0o700)
    inner=inner_dir/"gh";outer=outer_dir/"gh"
    inner.symlink_to(safe);outer.symlink_to(inner)
    pinned=make_transport(outer,home)
    assert Path(pinned._gh)==safe.resolve()
    replacement=make_exe(root/"replacement-gh")
    inner.unlink();inner.symlink_to(replacement)
    assert Path(pinned._gh)==safe.resolve()
    print("NESTED_TRUSTED_CHAIN_PINNED=PASS")

    a=root/"relative-a";b=root/"relative-b";c=root/"relative-c"
    a.mkdir();b.mkdir();c.mkdir()
    relative_target=make_exe(c/"gh")
    relative_link=a/"gh";relative_link.symlink_to("../relative-b/../relative-c/gh")
    assert Path(make_transport(relative_link,home)._gh)==relative_target.resolve()
    print("RELATIVE_SYMLINK_DOTDOT=PASS")

    loop_a=root/"loop-a";loop_b=root/"loop-b"
    loop_a.symlink_to(loop_b);loop_b.symlink_to(loop_a)
    assert _trusted_executable(loop_a) is None
    print("SYMLINK_LOOP=REFUSE")

    chain=root/"chain-0";chain.symlink_to(safe)
    for index in range(1,42):
        next_link=root/("chain-"+str(index));next_link.symlink_to(chain);chain=next_link
    assert _trusted_executable(chain) is None
    print("SYMLINK_CHAIN_OVER_40=REFUSE")

    assert (root.parent.stat().st_mode & stat.S_ISVTX)
    print("STICKY_TMP_PARENT=ACCEPTED_AS_PARENT")
    print("NETWORK=0 REAL_CREDENTIAL=0 PROJECT_READ=0")
