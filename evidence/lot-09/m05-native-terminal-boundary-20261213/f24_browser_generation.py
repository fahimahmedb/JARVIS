import hashlib, hmac, logging, os, re, secrets, sys, tempfile, types
from pathlib import Path
from typing import Optional

CONSTANTS = '''TOKEN_PATH = Path("webapp") / "session-token"
# secrets.token_urlsafe(32); the launch page refuses any other shape.
_TOKEN_FORMAT = re.compile(r"[A-Za-z0-9_-]{43}")
'''
LOADER = r'''class BrowserCredentialError(OSError):
    """The Webapp's browser credential cannot be stored in the home; ``str()`` names the file and why."""


def browser_session_token(home, *, rotate: bool = False) -> str:
    """The dashboard session token a Webapp browser holds, kept user-only in *home*.

    Created on first use; *rotate* replaces it, which signs every open tab out. A stored token that
    cannot be read, is not text or is malformed, or that other users could read, is replaced the same
    way, and its folder is closed to them again (POSIX). Raises :class:`BrowserCredentialError` when
    no token can be written there."""
    from utils import atomic_write_text

    path = Path(home) / TOKEN_PATH
    _close_to_other_users(path.parent)
    if not rotate:
        try:
            token = path.read_text(encoding="utf-8-sig").strip()
        except (OSError, ValueError):  # missing, unreadable or not UTF-8: replaced below
            token = ""
        if _TOKEN_FORMAT.fullmatch(token) and not _readable_by_other_users(path):
            return token
    token = secrets.token_urlsafe(32)
    try:
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        atomic_write_text(path, token + "\n", mode=0o600)
    except OSError as exc:
        raise BrowserCredentialError(
            f"could not store the Webapp's browser credential in {path} ({exc.strerror or exc})") from exc
    return token


def _readable_by_other_users(path: Path) -> bool:
    """POSIX: whether *path* grants group or other access, or belongs to another user. Windows homes
    keep their own ACL."""
    if os.name == "nt":
        return False
    try:
        info = path.stat()
    except OSError:
        return False
    return bool(info.st_mode & 0o077) or info.st_uid != os.geteuid()  # windows-footgun: ok — POSIX-only branch


def _close_to_other_users(folder: Path) -> None:
    """POSIX: make an existing credential folder user-only (0700) again."""
    if os.name == "nt":
        return
    try:
        if folder.stat().st_mode & 0o077:
            folder.chmod(0o700)
    except FileNotFoundError:
        return
    except OSError as exc:  # the token file itself stays 0600
        logger.warning("Could not make %s user-only: %s", folder, exc)
'''
GENERATION = '''def current() -> str:
    """The browser credential in use now."""
    from hermes_cli import web_server
    return web_server._SESSION_TOKEN


def generation_of(credential: str) -> str:
    """The generation a grant made under *credential* records."""
    return hashlib.sha256(credential.encode()).hexdigest()


def generation() -> str:
    """The generation of the credential in use now."""
    return generation_of(current())


def is_current(recorded: Optional[str]) -> bool:
    """Whether a grant that recorded generation *recorded* was made under the credential in use now."""
    return current_if(recorded) is not None


def current_if(recorded: Optional[str]) -> Optional[str]:
    """The credential in use now when *recorded* is its generation, else None. For a grant that
    hands the credential over or binds a login to it: one read, so a rotation between the check
    and the use cannot pass on the credential that replaced the one the grant was made under."""
    credential = current()
    if recorded is None or not hmac.compare_digest(recorded, generation_of(credential)):
        return None
    return credential
'''
def fnv(s):
    h=14695981039346656037
    # connector hash was over JS code units; the only non-ASCII is a BMP em dash
    for ch in s: h=((h^ord(ch))*1099511628211)&((1<<64)-1)
    return f'{h:016x}'
assert [fnv(x) for x in (CONSTANTS,LOADER,GENERATION)]==['80544ac373c3eeda','81371ee8f3718c32','422baf0c935aa951']
# Double only the writer seam; the native read branch, mode/owner checks and generation are exact.
writes=[]
def atomic_write_text(path, content, *, mode):
    assert mode==0o600
    fd,name=tempfile.mkstemp(dir=path.parent)
    with os.fdopen(fd,'w') as f: f.write(content);f.flush();os.fsync(f.fileno())
    os.chmod(name,mode);os.replace(name,path);writes.append(path)
utils=types.ModuleType('utils');utils.atomic_write_text=atomic_write_text;sys.modules['utils']=utils
hermes=types.ModuleType('hermes_cli');hermes.web_server=types.SimpleNamespace(_SESSION_TOKEN='');sys.modules['hermes_cli']=hermes
ns=dict(Path=Path,re=re,os=os,secrets=secrets,logger=logging.getLogger('fixture'),hashlib=hashlib,hmac=hmac,Optional=Optional)
exec(compile(CONSTANTS+LOADER+GENERATION,'native_browser_generation_fragments','exec'),ns)
load=ns['browser_session_token'];current_if=ns['current_if'];gen=ns['generation_of'];token_path=ns['TOKEN_PATH']
with tempfile.TemporaryDirectory(prefix='m05-f24-browser-') as tmp:
    root=Path(tmp);active=root/'active';restored=root/'restored';fresh=root/'fresh'
    old=load(active);old_gen=gen(old);snapshot=(active/token_path).read_bytes()
    assert (active/token_path).stat().st_mode&0o777==0o600
    newer=load(active,rotate=True);assert newer!=old
    hermes.web_server._SESSION_TOKEN=newer
    assert current_if(old_gen) is None
    print('post_rotation old_generation=REFUSED')
    # Model a historical archive containing a correctly protected browser token.
    p=restored/token_path;p.parent.mkdir(parents=True,mode=0o700);p.write_bytes(snapshot);p.chmod(0o600)
    count=len(writes);loaded=load(restored);assert loaded==old and len(writes)==count
    hermes.web_server._SESSION_TOKEN=loaded;assert current_if(old_gen)==old
    print('restored_valid_0600_file old_generation=ACCEPTED write_count_delta=0')
    rotated=load(restored,rotate=True);assert rotated!=old
    hermes.web_server._SESSION_TOKEN=rotated;assert current_if(old_gen) is None
    print('explicit_rotate_before_open old_generation=REFUSED')
    absent=load(fresh);assert absent!=old
    hermes.web_server._SESSION_TOKEN=absent;assert current_if(old_gen) is None
    print('fresh_home_without_browser_credential old_generation=REFUSED')
    assert all((h/token_path).stat().st_mode&0o777==0o600 for h in (active,restored,fresh))
assert not root.exists()
print(f'PASS_SCOPE_M05_F24_BROWSER_FILE_GENERATION_FRAGMENTS_ONLY writes_double={len(writes)} cleanup=PASS pid={os.getpid()} python={sys.version.split()[0]}')
