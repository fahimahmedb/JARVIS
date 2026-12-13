"""M05 DEV candidate: after a verified, quiescent F24 restore, prepare native
Hermes Basic auth overrides and rotate the native browser credential.

This is not a launcher, authorization, complete environment, or backup policy.
Call only under the dedicated admitted identity, after restore and before any
listener opens. The current username/hash MUST come from a separately trusted
current authority, never the restored profile. Pass an explicit, independently admitted base_env, never ambient os.environ.
The returned environment is the complete mapping for a fresh child process;
never merge it with inherited auth variables. Do not log,
serialize or snapshot the return value. The caller must independently verify
actual provider registration, private listener and restart/revocation.
"""
from __future__ import annotations
import base64
import os
import secrets
import stat
from pathlib import Path


def prepare_mobile_restore(home, *, current_username, current_password_hash,
                           validate_password_hash, browser_session_token, base_env):
    """Use native verifier and rotation hooks; return an in-memory child environment.

    If refused or rotation fails, there is no launch authorization or env result.
    A failure after rotation can leave the quiescent profile changed; keep it closed.
    """
    if not isinstance(current_username,str) or not current_username.strip() or current_username!=current_username.strip():
        raise ValueError('CURRENT_USERNAME_REQUIRED')
    if not isinstance(current_password_hash,str) or not current_password_hash or not validate_password_hash(current_password_hash):
        raise ValueError('CURRENT_PASSWORD_HASH_REQUIRED')
    home=Path(home)
    if not home.is_absolute() or home.resolve()!=home or not home.is_dir():
        raise ValueError('CANONICAL_QUIESCENT_HOME_REQUIRED')
    if home.stat().st_uid!=os.geteuid() or stat.S_IMODE(home.stat().st_mode)&0o077:
        raise ValueError('PRIVATE_HOME_REQUIRED')
    if not isinstance(base_env,dict) or any(not isinstance(k,str) or not k or '=' in k or '\0' in k or not isinstance(v,str) or '\0' in v for k,v in base_env.items()):
        raise ValueError('EXPLICIT_BASE_ENV_REQUIRED')
    if any(k.startswith('HERMES_DASHBOARD_') or k=='HERMES_DESKTOP' for k in base_env):
        raise ValueError('STALE_AUTH_ENV_REFUSED')
    if 'HERMES_HOME' in base_env and base_env['HERMES_HOME']!=str(home):
        raise ValueError('HERMES_HOME_MISMATCH')
    child_env=dict(base_env,HERMES_HOME=str(home))
    directory=home/'webapp'; token=directory/'session-token' 
    for path in (directory,token):
        if path.is_symlink():raise ValueError('LINKED_CREDENTIAL_PATH')
    key=base64.b64encode(secrets.token_bytes(32)).decode('ascii')
    browser_session_token(home,rotate=True)
    ds,ts=directory.lstat(),token.lstat()
    if (not stat.S_ISDIR(ds.st_mode) or not stat.S_ISREG(ts.st_mode) or ts.st_nlink!=1
            or ds.st_uid!=os.geteuid() or ts.st_uid!=os.geteuid()
            or stat.S_IMODE(ds.st_mode)!=0o700 or stat.S_IMODE(ts.st_mode)!=0o600):
        raise ValueError('NATIVE_CREDENTIAL_PERMISSIONS_NOT_PROVEN')
    child_env.update(HERMES_DASHBOARD_BASIC_AUTH_USERNAME=current_username,
                     HERMES_DASHBOARD_BASIC_AUTH_PASSWORD_HASH=current_password_hash,
                     HERMES_DASHBOARD_BASIC_AUTH_SECRET=key)
    return child_env
