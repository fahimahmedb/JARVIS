async def consultation_status(request):
    unavailable={"source":"UNAVAILABLE","execution":"UNKNOWN","verified_completion":"UNKNOWN"}
    if (getattr(request.app.state,"ui_surface",None)!="webapp"
        or getattr(request.app.state,"auth_required",False) is not True):
        return JSONResponse(unavailable,status_code=503,headers=NO_STORE)
    if request.query_params or request.headers.get("authorization") or request.headers.get("x-hermes-session-token"):
        return JSONResponse({"detail":"Forbidden"},status_code=403,headers=NO_STORE)
    try:
        sess=await run_in_threadpool(peek_session,request)
    except Exception:
        sess=None
    if sess is None or (sess.provider,sess.issuer,sess.user_id,sess.org_id)!=OWNER or sess.expires_at<=int(time.time()):
        return JSONResponse({"detail":"Unauthorized"},status_code=401,headers=NO_STORE)
    try:
        value=await run_in_threadpool(observe,request.app.state.m05_consultation_grant)
    except (OSError,ValueError,TypeError,AttributeError):
        value=None
    if value is None:
        return JSONResponse(unavailable,status_code=503,headers=NO_STORE)
    # Revalidate the same request after observation; never refresh or broaden access.
    try:
        current=await run_in_threadpool(peek_session,request)
        valid=(current is not None
               and (current.provider,current.issuer,current.user_id,current.org_id)==OWNER
               and current.expires_at>int(time.time())
               and current.access_token==sess.access_token)
    except Exception:
        valid=False
    if not valid:
        return JSONResponse({"detail":"Unauthorized"},status_code=401,headers=NO_STORE)
    return JSONResponse(value,headers=NO_STORE)
