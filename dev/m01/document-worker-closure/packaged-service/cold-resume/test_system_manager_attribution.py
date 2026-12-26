"""Typed in-memory system-manager observations; no D-Bus socket is opened."""
import json
from system_manager_attribution import Reader, Gio, GLib, NAME, B, M, U, S, T, P, MP

BOOT="a"*64
TAG="b"*32
INV="a371e1e945874216aa89359907909951"
UID=1001
RCPT="d"*64
LOGIN="user@1001.service"
WORK="jarvis-m01-cold-fixture-"+TAG+".service"
TIMER="jarvis-m01-cold-fixture-"+TAG+".timer"
UNITPATH={LOGIN:MP+"/unit/login",WORK:MP+"/unit/worker",TIMER:MP+"/unit/timer"}


class Bus:
    def __init__(self):
        self.owner=":1.55"
        self.path=UNITPATH[WORK]
        self.closed=False
        self.login_visible=True
        self.old_login=True
        self.clock=200
        self.calls=[]
        self.replace_during_scan=False
        self.inv_reads=0
        self.props={(path,U,"Id"):("s",name) for name,path in UNITPATH.items()}
        for p in UNITPATH.values():
            self.props[p,U,"LoadState"]=("s","loaded")
        w=UNITPATH[WORK]; t=UNITPATH[TIMER]
        self.props.update({
            (w,U,"Transient"):("b",True), (t,U,"Transient"):("b",True),
            (w,U,"InvocationID"):("ay",list(bytes.fromhex(INV))),
            (t,T,"Unit"):("s",WORK),(t,T,"LastTriggerUSecMonotonic"):("t",900),
            (w,S,"User"):("s","ubuntu"),(w,S,"ExecMainStartTimestampMonotonic"):("t",950),
            (w,S,"ExecMainExitTimestampMonotonic"):("t",1300),
            (w,S,"ExecMainCode"):("i",1),(w,S,"ExecMainStatus"):("i",0),(w,S,"Result"):("s","success"),
        })

    def is_closed(self):
        return self.closed

    def now(self):
        return self.clock

    def call_sync(self,name,path,iface,method,args,reply,flags,ms,_cancel):
        self.calls.append(method)
        assert method in ("GetNameOwner","GetUnit","GetUnitByInvocationID","Get")
        assert flags==Gio.DBusCallFlags.NO_AUTO_START and ms<=850
        if (name,iface,method)==(B,B,"GetNameOwner"):
            assert args.unpack()==(NAME,)
            return GLib.Variant("(s)",(self.owner,))
        assert name==self.owner
        if (iface,method)==(M,"GetUnit"):
            (unit,)=args.unpack()
            if unit==LOGIN and not self.login_visible:
                raise GLib.Error("NoSuchUnit")
            return GLib.Variant("(o)",(UNITPATH[unit],))
        if (iface,method)==(M,"GetUnitByInvocationID"):
            (iv,)=args.unpack()
            assert bytes(iv).hex()==INV
            return GLib.Variant("(o)",(self.path,))
        assert (iface,method)==(P,"Get")
        a,key=args.unpack()
        if path==UNITPATH[LOGIN] and a==U and key=="ActiveState":
            prop=("s","active" if self.old_login else "inactive")
        elif path==UNITPATH[LOGIN] and a==U and key=="InactiveEnterTimestampMonotonic":
            prop=("t",100 if self.old_login else 700)
        else:
            prop=self.props[path,a,key]
        if (path,a,key)==(UNITPATH[WORK],U,"InvocationID"):
            self.inv_reads+=1
            if self.replace_during_scan and self.inv_reads>1:
                prop=("ay",[250]*16)
        return GLib.Variant("(v)",(GLib.Variant(*prop),))


count=0

def trial(hook=lambda *_:None, reason=None, **changes):
    global count
    bus=Bus()
    r=Reader(bus,target_uid=UID,fixture_tag=TAG,ordinary_user="ubuntu",boot_scope=BOOT,reader_clock=bus.now)
    try:
        if changes.pop("gc_before",False):
            bus.login_visible=False
        before=r.login_state()
        bus.old_login=False
        bus.clock=changes.pop("after_sample",1500)
        after=r.login_state()
        bus.clock=1600
        hook(bus,r)
        args=dict(boot=BOOT,observed_logout_us=400,stop_delay_us=100,worker_pid_uid=UID,
                  worker_reported_invocation=INV,worker_reported_trigger_us=900,receipt_sha=RCPT)|changes
        result=r.check_worker_after_login_boundary(before,after,**args)
    except ValueError as exc:
        assert reason is not None and str(exc)==reason,(reason,str(exc))
    else:
        assert reason is None,result
        assert result["system_manager_attribution_consistent"] and result["fixture_receipt_sha256"]==RCPT
        assert [result[k] for k in ("inactive_to_system_trigger_us","system_trigger_to_exec_us",
                                    "system_exec_duration_us")]==[200,50,350]
        assert not result["authenticates_system_bus"] and not result["cold_boundary_proven"]
        assert not result["authenticates_source_clocks"] and not result["authorizes_startup"]
        assert not any(x in json.dumps(result) for x in ("ubuntu",INV,TAG,LOGIN,WORK))
    count+=1


trial()
trial(reason="DIFFERENT_BOOT_OR_LOGIN_MANAGER",boot="e"*64)
trial(reason="USER_MANAGER_STOP_NOT_OBSERVED",stop_delay_us=301)
trial(reason="INVALID_WORKER_PROVENANCE_INPUT",worker_pid_uid=0)
trial(reason="SYSTEM_READ_UNAVAILABLE",gc_before=True)
trial(reason="LOGIN_INACTIVITY_NOT_SAMPLED_AFTER_WORK",after_sample=1000)
trial(reason="WRONG_SYSTEM_TIMER_CAUSAL_ORDER",worker_reported_trigger_us=901)
trial(lambda b,r:setattr(b,"path",UNITPATH[TIMER]),reason="SYSTEM_INVOCATION_RESOLVED_TO_DIFFERENT_UNIT")
trial(lambda b,r:setattr(b,"replace_during_scan",True),reason="SYSTEM_INVOCATION_CHANGED_DURING_OBSERVATION")
trial(lambda b,r:b.props.__setitem__((UNITPATH[WORK],S,"User"),("s","root")),
      reason="WRONG_SYSTEM_TIMER_OR_WORKER_SCOPE")
trial(lambda b,r:b.props.__setitem__((UNITPATH[TIMER],T,"Unit"),("s",LOGIN)),
      reason="WRONG_SYSTEM_TIMER_OR_WORKER_SCOPE")
trial(lambda b,r:b.props.__setitem__((UNITPATH[WORK],S,"ExecMainStatus"),("i",2)),
      reason="SYSTEM_TERMINAL_NOT_CONFIRMED")
trial(lambda b,r:setattr(b,"owner",":1.56"),reason="SYSTEM_MANAGER_OWNER_CHANGED")
trial(lambda b,r:setattr(b,"closed",True),reason="SYSTEM_OBSERVER_DISCONNECTED")
print(json.dumps({"assertions":count,"real_glib_variants":True,"system_bus_accessed":False,
                  "oracle_contacted":False,"cold_resume_run":False,"privileged_action":False},sort_keys=True))
