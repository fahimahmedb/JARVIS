import os,re,stat

def diagnostic_projection(path):
    # Only emit fixed labels and numeric line numbers from a bounded fixture-owned log.
    allowed={"session_managed_worker.py","session_worker_reservation.py","managed_worker.py","runtime_session_store.py","session_kanban.py"}
    reasons=("invalid_worker_frame","managed_worker_failed","worker_not_live","permission_denied","owner_unavailable","stale_epoch","stale_kanban_claim","TypeError","AttributeError","ModuleNotFoundError","ImportError")
    out={"available":False,"frames":[],"reasons":[]}
    try:
        fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
        with os.fdopen(fd,"rb") as f:
            s=os.fstat(f.fileno())
            if not stat.S_ISREG(s.st_mode) or s.st_uid!=os.getuid() or s.st_nlink!=1:return out
            f.seek(max(0,s.st_size-32768))
            raw=f.read(32768).decode("utf-8",errors="replace")
    except OSError:return out
    out["available"]=True
    for name,line in re.findall(r'File "[^"\n]*/([A-Za-z_]+\.py)", line ([0-9]{1,6})\b',raw):
        if name in allowed:out["frames"].append([name,int(line)])
    out["frames"]=out["frames"][-16:]
    out["reasons"]=[reason for reason in reasons if re.search(r'(?<![A-Za-z0-9_])'+re.escape(reason)+r'(?![A-Za-z0-9_])',raw)]
    return out

def diagnostic_http_route(path):
    # Do not echo arbitrary URLs, paths, query strings, headers or bodies.
    return path if path in ("/v1/chat/completions","/v1/models","/models","/api/tags","/api/show","/health") else "other"
