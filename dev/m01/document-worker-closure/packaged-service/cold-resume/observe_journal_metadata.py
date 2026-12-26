"""One bounded read-only Oracle observation; not a cold resume witness."""
import json
import os
import platform
import pwd
import re
import subprocess

START="8d45620c1a4348dbb17410da57c60c66"
STOP="3354939424b4456d9802ca8333ed424a"


def read_journal(*args):
    env={"PATH":"/usr/bin:/bin","LC_ALL":"C","SYSTEMD_COLORS":"0","SYSTEMD_PAGER":"cat"}
    r=subprocess.run(["/usr/bin/journalctl","--system","--no-pager","--quiet",*args],
                     env=env,stdin=subprocess.DEVNULL,capture_output=True,text=True,timeout=2,check=False)
    return (r.returncode,r.stdout) if len(r.stdout)<=65536 else (1,"")


def items(text):
    return [json.loads(l) for l in text.splitlines() if l.startswith("{")]


def times(row):
    return (re.fullmatch(r"[a-f0-9]{32}",str(row.get("_BOOT_ID",""))) is not None
            and str(row.get("__MONOTONIC_TIMESTAMP","")).isdigit())


def main():
    uid=os.geteuid()
    if uid!=1001 or platform.machine()!="aarch64":
        raise RuntimeError("REQUIRES_ALREADY_AUTHORIZED_ORDINARY_ARM_IDENTITY")
    name=pwd.getpwuid(uid).pw_name
    if not re.fullmatch(r"[a-zA-Z0-9_-]{1,32}",name):
        raise RuntimeError("UNRECOGNIZED_TARGET_IDENTITY")
    bcode,b=read_journal("--list-boots","-n","2")
    boots=[l for l in b.splitlines() if re.match(r"^\s*-?\d+\s+[a-f0-9]{32}\s",l)]
    scode,s=read_journal("--boot=0","-n","12","--output=json","--output-fields=MESSAGE_ID,_BOOT_ID,__MONOTONIC_TIMESTAMP",
                        "_SYSTEMD_UNIT=systemd-logind.service","USER_ID="+name,"MESSAGE_ID="+START,"MESSAGE_ID="+STOP)
    mcode,m=read_journal("--boot=0","--unit="+f"user@{uid}.service","-n","2","--output=json","--output-fields=_BOOT_ID,__MONOTONIC_TIMESTAMP")
    a,x=items(s),items(m)
    print(json.dumps(dict(read_only=True,prior_boot_metadata_visible=bcode==0 and len(boots)>1,
          limit_boot_descriptors=2,unit_entries_visible=bool(x) and mcode==0,
          unit_entries_boot_and_monotonic_present=bool(x) and all(map(times,x)),
          selected_session_entries_status=scode,selected_session_starts=sum(i.get("MESSAGE_ID")==START for i in a),
          selected_session_stops=sum(i.get("MESSAGE_ID")==STOP for i in a),
          session_entries_have_boot_and_monotonic=bool(a) and all(map(times,a)),
          complete_session_coverage_proven=False),sort_keys=True))


if __name__=="__main__":
    main()
