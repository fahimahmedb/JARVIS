"""Pure in-memory D-Bus adapter tests; real GLib variants, no sockets."""
from collections import deque
import json
import os

from logind_signal_witness import Gio, GLib, Witness, B, BP, M, S, MP, PR, FIXTURE_NAME as NAME


def path(i):
    return MP+"/session/"+i


class MemoryBus:
    def __init__(self, uid):
        self.uid=uid
        self.owner=":1.13"
        self.sigs={}
        self.queue=deque()
        self.rows={"first":uid}
        self.rules=[]
        self.number=0
        self.closed=False
        self.disconnect_handler=None
        self.start_race=False
        self.denied=False
        self.calls=[]
        self.context=self

    def pending(self):
        return bool(self.queue)

    def iteration(self,_blocking):
        self.queue.popleft()()

    def connect(self, name, cb):
        assert name=="closed"
        self.disconnect_handler=cb
        return 2

    def disconnect(self, n):
        assert n==2
        self.disconnect_handler=None

    def is_closed(self):
        return self.closed

    def signal_subscribe(self,sender,iface,member,obj,arg0,flags,cb,data):
        assert flags==Gio.DBusSignalFlags.NO_MATCH_RULE and data is None
        self.number+=1
        self.sigs[self.number]=(sender,iface,member,obj,arg0,cb)
        return self.number

    def signal_unsubscribe(self,n):
        self.sigs.pop(n)

    def send(self,sender,iface,member,obj,body):
        for who,inter,what,where,match,cb in self.sigs.values():
            if (who,inter,what,where)==(sender,iface,member,obj) and (match is None or body.unpack()[0]==match):
                self.queue.append(lambda cb=cb: cb(self,sender,obj,iface,member,body,None))

    def call_sync(self,name,obj,iface,method,args,reply,flags,timeout,_cancel):
        assert flags==Gio.DBusCallFlags.NO_AUTO_START and timeout<=850
        self.calls.append((name,iface,method))
        if (name,iface,method)==(B,B,"AddMatch"):
            if self.denied:
                raise GLib.Error("AccessDenied")
            (rule,)=args.unpack()
            self.rules.append(rule)
            return GLib.Variant("()",())
        if (name,iface,method)==(B,B,"RemoveMatch"):
            (rule,)=args.unpack()
            self.rules.remove(rule)
            return GLib.Variant("()",())
        if (name,iface,method)==(B,B,"GetNameOwner"):
            assert args.unpack()==(NAME,)
            return GLib.Variant("(s)",(self.owner,))
        if (name,iface,method)==(self.owner,M,"ListSessions"):
            assert len(self.rules)==3 and type(args) is type(None)
            if self.start_race:
                self.start_race=False
                self.add("raced",self.uid)
            return GLib.Variant("(a(susso))",([(i,u,"opaque_username","opaque_seat",path(i))
                                             for i,u in self.rows.items()],))
        if (name,iface,method)==(self.owner,PR,"Get"):
            assert args.unpack()==(S,"User") and obj.startswith(MP+"/session/")
            i=obj.rsplit("/",1)[1]
            if i not in self.rows:
                raise GLib.Error("UnknownObject")
            n=self.rows[i]
            return GLib.Variant("(v)",(GLib.Variant("(uo)",(n,MP+"/user/_"+str(n))),))
        raise AssertionError("non-read-only method attempted: "+method)

    def add(self,i,uid,*,emit=True,transient=False):
        if not transient:
            self.rows[i]=uid
        if emit:
            self.send(self.owner,M,"SessionNew",MP,GLib.Variant("(so)",(i,path(i))))

    def remove(self,i):
        del self.rows[i]
        self.send(self.owner,M,"SessionRemoved",MP,GLib.Variant("(so)",(i,path(i))))

    def drop_owner(self):
        old=self.owner
        self.owner=":1.14"
        self.send(B,B,"NameOwnerChanged",BP,GLib.Variant("(sss)",(NAME,old,self.owner)))

    def drop_bus(self):
        self.closed=True
        self.disconnect_handler(self,False,None)


count=0
uid=os.geteuid()+510


def scenario(action, *, initial=None, verdict=None, reason=None):
    global count
    t=MemoryBus(uid)
    w=Witness(t,uid,endpoint=NAME)
    w.ctx=t
    try:
        try:
            if initial:
                initial(t)
            w.start()
            action(t,w)
            result=w.finish()
            assert reason is None,(reason,result)
            verdict(result,t)
        except (ValueError,GLib.Error) as err:
            assert reason is not None and str(err).endswith(reason),(reason,str(err))
        count+=1
    finally:
        w.close()
        assert not t.sigs and t.disconnect_handler is None
        if not t.closed:
            assert not t.rules


def final_only(o,t):
    assert (o["initial_target_sessions"],o["final_target_sessions"],
            o["target_sessions_started"],o["target_sessions_removed"])==(1,0,0,1)
    assert type(o["last_target_removed_offset_us"]) is int
    assert not o["covers_pam_attempts"] and not o["manager_inactivity_proven"] and not o["cold_boundary_proven"]
    assert "opaque_username" not in json.dumps(o) and "opaque_seat" not in json.dumps(o)
    assert all(method in {"AddMatch","RemoveMatch","GetNameOwner","ListSessions","Get"} for _,_,method in t.calls)


scenario(lambda t,w:t.remove("first"),verdict=final_only)
def unrelated(t,w):
    t.add("other",uid+1)
    t.send(":1.99",M,"SessionNew",MP,GLib.Variant("(so)",("spoofed",path("spoofed"))))
    t.remove("first")
scenario(unrelated,verdict=final_only)

def relog(t,w):
    t.remove("first")
    t.add("new_target",uid)
def relog_check(o,t):
    assert o["final_target_sessions"]==o["target_sessions_started"]==o["target_sessions_removed"]==1
    assert o["last_target_removed_offset_us"]<=o["first_target_new_offset_us"]
scenario(relog,verdict=relog_check)
scenario(lambda t,w:t.add("gone",uid,transient=True),reason="NEW_SESSION_UID_UNRESOLVED")
scenario(lambda t,w:t.add("silent",uid,emit=False),reason="SNAPSHOT_SIGNAL_FENCE_MISMATCH")
scenario(lambda t,w:t.drop_owner(),reason="LOGIND_OWNER_CHANGED")
scenario(lambda t,w:t.drop_bus(),reason="BUS_DISCONNECTED")
scenario(lambda t,w:None,initial=lambda t:setattr(t,"start_race",True),reason="SESSIONS_CHANGED_DURING_INITIAL_FENCE")
scenario(lambda t,w:None,initial=lambda t:setattr(t,"denied",True),reason="LOGIND_ADD_MATCH_REJECTED")
try:
    Witness(MemoryBus(os.geteuid()),os.geteuid(),endpoint=NAME)
except ValueError as exc:
    assert str(exc)=="WITNESS_MUST_NOT_BE_TARGET_UID"
else:
    raise AssertionError("target account cannot witness own cold boundary")
count+=1
state=MemoryBus(uid)
watch=Witness(state,uid,endpoint=NAME)
watch.ctx=state
watch.start()
watch.close()
try:
    watch.start()
except ValueError as exc:
    assert str(exc)=="COVERAGE_ALREADY_STARTED"
else:
    raise AssertionError("an ended range cannot be reopened as if continuous")
count+=1
print(json.dumps({"assertions":count,"real_glib_variants":True,"in_memory_broker_only":True,
                  "system_bus_accessed":False,"oracle_contacted":False,"cold_host_observation":False},sort_keys=True))
