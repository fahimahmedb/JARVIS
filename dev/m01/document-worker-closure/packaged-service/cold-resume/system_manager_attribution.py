"""Read-only attribution of a proposed LAST_LOGOUT fixture to the system manager.

A trusted local observer supplies the same system bus and clock; this code
cannot authenticate a transport, confirm absence of PAM attempts, or start
anything. The v255 system-manager paths below have not been opened on Oracle.
"""
import hashlib
import re

from gi.repository import Gio, GLib

B = "org.freedesktop.DBus"
P = "org.freedesktop.DBus.Properties"
NAME = "org.freedesktop.systemd1"
MP = "/org/freedesktop/systemd1"
M = NAME+".Manager"
U = NAME+".Unit"
S = NAME+".Service"
T = NAME+".Timer"


def need(ok, reason):
    if not ok:
        raise ValueError(reason)


def monotonic(value):
    need(type(value) is int and 0 <= value < 2**63, "INVALID_SYSTEM_MONOTONIC_TIMESTAMP")
    return value


def hexval(value, n):
    return type(value) is str and re.fullmatch(r"[a-f0-9]{%d}"%n,value) is not None and value!="0"*n


class Reader:
    """Only GetNameOwner, GetUnit, GetUnitByInvocationID and selected Get."""
    def __init__(self, connection, *, target_uid, fixture_tag, ordinary_user, boot_scope, reader_clock):
        need(type(target_uid) is int and 0<target_uid<2**32, "INVALID_FIXTURE_TARGET")
        need(hexval(fixture_tag,32) and hexval(boot_scope,64), "INVALID_FIXTURE_PINS")
        need(type(ordinary_user) is str and re.fullmatch(r"[a-z_][a-z0-9_-]{0,30}",ordinary_user)
             and ordinary_user!="root", "INVALID_FIXTURE_USER")
        self.conn=connection
        self.uid=target_uid
        self.tag=fixture_tag
        self.user=ordinary_user
        self.boot=boot_scope
        self.clock=reader_clock
        self.login_unit=f"user@{target_uid}.service"
        self.worker_unit="jarvis-m01-cold-fixture-"+fixture_tag+".service"
        self.timer_unit="jarvis-m01-cold-fixture-"+fixture_tag+".timer"
        self.allowed=(self.login_unit,self.worker_unit,self.timer_unit)
        self.owner=self.current_owner()

    def call(self, owner,path,iface,method,args,signature):
        try:
            need(not self.conn.is_closed(), "SYSTEM_OBSERVER_DISCONNECTED")
            return self.conn.call_sync(owner,path,iface,method,args,GLib.VariantType.new(signature),
                 Gio.DBusCallFlags.NO_AUTO_START,850,None).unpack()[0]
        except GLib.Error:
            raise ValueError("SYSTEM_READ_UNAVAILABLE") from None

    def current_owner(self):
        token=self.call(B,"/org/freedesktop/DBus",B,"GetNameOwner",GLib.Variant("(s)",(NAME,)),"(s)")
        need(type(token) is str and re.fullmatch(r":[0-9]{1,14}\.[0-9]{1,14}",token) is not None,"INVALID_SYSTEM_OWNER")
        return token

    def prop(self,path,iface,key):
        return self.call(self.owner,path,P,"Get",GLib.Variant("(ss)",(iface,key)),"(v)")

    def get_unit(self,name):
        need(name in self.allowed,"UNADMITTED_UNIT_LOOKUP")
        need(self.current_owner()==self.owner,"SYSTEM_MANAGER_OWNER_CHANGED")
        unit=self.call(self.owner,MP,M,"GetUnit",GLib.Variant("(s)",(name,)),"(o)")
        need(type(unit) is str and re.fullmatch(r"/org/freedesktop/systemd1/unit/[A-Za-z0-9_]{1,230}",unit)
             and self.prop(unit,U,"Id")==name and self.prop(unit,U,"LoadState")=="loaded",
             "NONEXACT_SYSTEM_UNIT")
        return unit

    def same_invocation(self,path,expected):
        seen=self.prop(path,U,"InvocationID")
        return (type(seen) in (list,bytes,tuple) and len(seen)==16
                and all(type(x) is int and 0<=x<256 for x in seen)
                and bytes(seen)==expected)

    def login_state(self):
        """Keep private. Absence of the unit is not an inactive observation."""
        unit=self.get_unit(self.login_unit)
        state=self.prop(unit,U,"ActiveState")
        inactive=monotonic(self.prop(unit,U,"InactiveEnterTimestampMonotonic"))
        now=monotonic(self.clock())
        need(self.current_owner()==self.owner and inactive<=now,"SYSTEM_LOGIN_SNAPSHOT_UNCERTAIN")
        return {"boot_scope":self.boot,"unit":self.login_unit,"state":state,
                "inactive_us":inactive,"sample_us":now}

    def check_worker_after_login_boundary(self,before,after,*,boot,observed_logout_us,stop_delay_us,
                        worker_pid_uid,worker_reported_invocation,worker_reported_trigger_us,receipt_sha):
        """Check system-manager attribution only; don't credit cold completion."""
        need(boot==self.boot and before["boot_scope"]==boot and after["boot_scope"]==boot
             and before["unit"]==after["unit"]==self.login_unit,
             "DIFFERENT_BOOT_OR_LOGIN_MANAGER")
        last=monotonic(observed_logout_us)
        delay=monotonic(stop_delay_us)
        inactive=monotonic(after["inactive_us"])
        need(before["state"]=="active" and after["state"]=="inactive"
             and monotonic(before["sample_us"])<=last and inactive>=last+delay
             and monotonic(after["sample_us"])>=inactive,
             "USER_MANAGER_STOP_NOT_OBSERVED")
        need(type(worker_pid_uid) is int and worker_pid_uid==self.uid and hexval(receipt_sha,64)
             and hexval(worker_reported_invocation,32),"INVALID_WORKER_PROVENANCE_INPUT")
        worker=self.get_unit(self.worker_unit)
        timer=self.get_unit(self.timer_unit)
        by_id=self.call(self.owner,MP,M,"GetUnitByInvocationID",
                         GLib.Variant("(ay)",(list(bytes.fromhex(worker_reported_invocation)),)),"(o)")
        expected_id=bytes.fromhex(worker_reported_invocation)
        need(by_id==worker,"SYSTEM_INVOCATION_RESOLVED_TO_DIFFERENT_UNIT")
        need(self.same_invocation(worker,expected_id),"SYSTEM_INVOCATION_CHANGED_DURING_OBSERVATION")
        need(self.prop(worker,U,"Transient") is True and self.prop(timer,U,"Transient") is True
             and self.prop(timer,T,"Unit")==self.worker_unit and self.prop(worker,S,"User")==self.user,
             "WRONG_SYSTEM_TIMER_OR_WORKER_SCOPE")
        trigger=monotonic(self.prop(timer,T,"LastTriggerUSecMonotonic"))
        started=monotonic(self.prop(worker,S,"ExecMainStartTimestampMonotonic"))
        finished=monotonic(self.prop(worker,S,"ExecMainExitTimestampMonotonic"))
        now=monotonic(self.clock())
        need(inactive<trigger==monotonic(worker_reported_trigger_us)<=started<finished<=now,
             "WRONG_SYSTEM_TIMER_CAUSAL_ORDER")
        need(finished<=monotonic(after["sample_us"])<=now, "LOGIN_INACTIVITY_NOT_SAMPLED_AFTER_WORK")
        exit_kind=self.prop(worker,S,"ExecMainCode")
        exit_status=self.prop(worker,S,"ExecMainStatus")
        need(self.prop(worker,S,"Result")=="success"
             and type(exit_kind) is int and exit_kind==1 and type(exit_status) is int and exit_status==0,
             "SYSTEM_TERMINAL_NOT_CONFIRMED")
        need(self.same_invocation(worker,expected_id) and self.current_owner()==self.owner,
             "SYSTEM_INVOCATION_CHANGED_DURING_OBSERVATION")
        # No raw subjects, invocation ids, clocks, unit paths or account names.
        value=hashlib.sha256(b"m01.system-manager-fixture/v1\x00"+bytes.fromhex(self.tag)+
                             bytes.fromhex(worker_reported_invocation)).hexdigest()
        return {"system_manager_attribution_consistent":True,"fixture_invocation_scope":value,
                "fixture_receipt_sha256":receipt_sha,"inactive_to_system_trigger_us":trigger-inactive,
                "system_trigger_to_exec_us":started-trigger,"system_exec_duration_us":finished-started,
                "authenticates_system_bus":False,"authenticates_source_clocks":False,
                "cold_boundary_proven":False,"authorizes_startup":False}
