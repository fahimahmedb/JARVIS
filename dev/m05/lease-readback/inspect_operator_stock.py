"""Read-only inventory of an already authorized native Hermes stock.

No environment or secret reads, no activation, no package import or Python
launch from the candidate runtime, no network/port and no privileges acquired.
The operator runs it from an existing authorized Oracle session if needed.
"""

import argparse
from hashlib import sha1
import json
from pathlib import Path
import re
import stat

BASE=Path("/var/lib/jarvis-qual")
DEFAULT_APP=BASE/"app-qual-20261213-0152-r4/app"
DEFAULT_STORE=BASE/"pm-qual-20261213-sentinel-2a9892cf/store"
BLOBS={
    "hermes_cli/web_server.py":"c9207e04e78150090a0724f39a026b362f276a49",
    "hermes_cli/dashboard_auth/middleware.py":"d3178caf4a6073211e63bbca012712f6702227f9",
    "hermes_cli/dashboard_auth/routes.py":"309d84f4c723cc3a838b028af668f71062c55705",
    "hermes_cli/webapp_sign_in.py":"903e029f625e8b21d727a7b226fa4066090dc6b6",
}


def pinned_file(root, relative):
    file=root/relative
    st=file.lstat()
    if not stat.S_ISREG(st.st_mode) or not 1<=st.st_size<=1024*1024 or file.resolve(strict=True)!=file:
        raise ValueError("outside the selected read-only stock")
    data=file.read_bytes()
    if len(data)!=st.st_size:
        raise ValueError("unstable stock")
    return sha1(f"blob {len(data)}\0".encode()+data).hexdigest()


def classify(call):
    try:
        return call()
    except PermissionError:
        return "not_accessible"
    except FileNotFoundError:
        return "not_found"
    except (OSError,ValueError,RuntimeError,UnicodeError):
        return "unverified"


def stock_state(path):
    if path.resolve(strict=True)!=path:
        return "unverified"
    return "exact_key_blobs" if all(pinned_file(path,k)==v for k,v in BLOBS.items()) else "different_key_blobs"


def runtime_state(app, store):
    if app.resolve(strict=True)!=app:
        return "unverified"
    cfg=(app/"pyvenv.cfg")
    if not stat.S_ISREG(cfg.lstat().st_mode) or cfg.resolve(strict=True)!=cfg or cfg.stat().st_size>8192:
        return "unverified"
    contents=cfg.read_text(encoding="utf-8")
    version=re.search(r"^version(?:_info)?\s*=\s*(\d+\.\d+)\b",contents,re.M)
    if not version or version[1]!="3.14":
        return "tested_python_series_not_found"
    launcher=app/"bin/python"
    where=launcher
    if stat.S_ISLNK(launcher.lstat().st_mode):
        link=launcher.readlink()
        if link.is_relative_to("/scratch/store"):
            where=store/link.relative_to("/scratch/store")
    target=where.resolve(strict=True)
    if not any(target.is_relative_to(p.resolve(strict=True)) for p in (app,store)):
        return "interpreter_outside_selected_stock"
    target_stat=target.stat()
    if not stat.S_ISREG(target_stat.st_mode) or not target_stat.st_mode & 0o111:
        return "interpreter_not_executable"
    packages=app/"lib/python3.14/site-packages"
    if not packages.resolve(strict=True).is_relative_to(app):
        return "unverified"
    return ("metadata_present_not_run" if all((packages/n/"__init__.py").is_file()
            for n in ("fastapi","httpx","uvicorn")) else "expected_web_metadata_missing")


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source",type=Path,default=BASE/"hermes-source")
    parser.add_argument("--app",type=Path,default=DEFAULT_APP)
    parser.add_argument("--store",type=Path,default=DEFAULT_STORE)
    args=parser.parse_args()
    stock=classify(lambda:stock_state(args.source.absolute()))
    runtime=classify(lambda:runtime_state(args.app.absolute(),args.store.absolute()))
    print(json.dumps(dict(source=stock,runtime=runtime,
        candidate_for_readonly_import_check=(stock=="exact_key_blobs" and runtime=="metadata_present_not_run"),
        imports_verified=False,listener_started=False,route_changed=False,owner_side_effect_performed=False),
        sort_keys=True))


if __name__=="__main__":
    main()
