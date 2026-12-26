"""Read-only, bounded logind signal coverage, not a cold-resume verdict.

The caller supplies an already-admitted independent connection. This module
never opens a system bus itself and never starts, stops or creates a session.
"""
import os
import re
import time

import gi
gi.require_version("Gio", "2.0")
from gi.repository import Gio, GLib

B = "org.freedesktop.DBus"
BP = "/org/freedesktop/DBus"
M = "org.freedesktop.login1.Manager"
S = "org.freedesktop.login1.Session"
MP = "/org/freedesktop/login1"
PR = "org.freedesktop.DBus.Properties"
FIXTURE_NAME = "org.example.JarvisColdFixtureLogind"
REAL_NAME = "org.freedesktop.login1"


def need(ok, reason):
    if not ok:
        raise ValueError(reason)


def us():
    return time.monotonic_ns() // 1000


class Witness:
    """Track only managed-session signals and compare closing snapshot.

    Signal arrival can follow user_start. The result cannot certify that no
    PAM request occurred, nor identify what invoked the worker. A future host
    witness needs a separate system-manager invocation check and outside trust.
    """

    def __init__(self, connection, target_uid, *, endpoint=REAL_NAME):
        need(endpoint in (REAL_NAME, FIXTURE_NAME), "UNKNOWN_LOGIND_ENDPOINT")
        need(type(target_uid) is int and 0 <= target_uid < 2**32 and target_uid != os.geteuid(),
             "WITNESS_MUST_NOT_BE_TARGET_UID")
        self.conn = connection
        self.uid = target_uid
        self.name = endpoint
        self.ctx = GLib.MainContext.get_thread_default() or GLib.MainContext.default()
        self.owner = None
        self.rows = {}
        self.initialized = False
        self.started_once = False
        self.live = False
        self.initial_count = None
        self.gap = None
        self.rules = []
        self.subs = []
        self.n_events = 0
        self.n_new = 0
        self.n_removed = 0
        self.first_new_offset = None
        self.last_target_removed_offset = None
        self.t0 = None
        self.close_id = connection.connect("closed", lambda *_: self.fail("BUS_DISCONNECTED"))

    def fail(self, reason):
        if self.gap is None:
            self.gap = reason

    def checked(self):
        need(not self.conn.is_closed(), "BUS_DISCONNECTED")
        need(self.gap is None, self.gap or "COVERAGE_GAP")

    def get(self, name,path,iface,method,args,reply):
        return self.conn.call_sync(name,path,iface,method,args,GLib.VariantType.new(reply),
                                   Gio.DBusCallFlags.NO_AUTO_START,850,None).unpack()

    def get_owner(self):
        (owner,) = self.get(B,BP,B,"GetNameOwner",GLib.Variant("(s)",(self.name,)),"(s)")
        need(re.fullmatch(r":[0-9]{1,14}\.[0-9]{1,14}",owner) is not None, "UNKNOWN_UNIQUE_OWNER")
        return owner

    def subscription(self,sender,iface,member,path,arg0,callback):
        token=self.conn.signal_subscribe(sender,iface,member,path,arg0,Gio.DBusSignalFlags.NO_MATCH_RULE,callback,None)
        self.subs.append(token)
        rule=f"type='signal',sender='{sender}',interface='{iface}',member='{member}',path='{path}'"
        if arg0 is not None:
            rule += f",arg0='{arg0}'"
        try:
            self.get(B,BP,B,"AddMatch",GLib.Variant("(s)",(rule,)),"()")
        except GLib.Error:
            raise ValueError("LOGIND_ADD_MATCH_REJECTED") from None
        self.rules.append(rule)

    def drain(self):
        for _ in range(256):
            if not self.ctx.pending():
                return
            self.ctx.iteration(False)
        self.fail("OBSERVER_BACKLOG_NOT_DRAINED")

    def snapshot(self):
        try:
            (rows,) = self.get(self.owner,MP,M,"ListSessions",None,"(a(susso))")
        except GLib.Error:
            raise ValueError("LOGIND_SNAPSHOT_UNAVAILABLE") from None
        need(len(rows)<=256, "SESSION_ENUMERATION_BOUND_EXCEEDED")
        seen={}
        for ident,uid,_user,_seat,path in rows:
            self.check_row(ident,path)
            need(ident not in seen, "DUPLICATE_SESSION_IN_SNAPSHOT")
            seen[ident]=(uid,path)
        return seen

    @staticmethod
    def check_row(ident,path):
        need(type(ident) is str and re.fullmatch(r"[a-zA-Z0-9_-]{1,64}",ident) is not None
             and type(path) is str and re.fullmatch(r"/org/freedesktop/login1/session/[A-Za-z0-9_]{1,180}",path) is not None,
             "UNEXPECTED_LOGIND_SESSION_IDENTIFIER")

    def owner_changed(self,_c,_sender,_path,_iface,_member,params,_data):
        name,before,after=params.unpack()
        if name==self.name and before!=after:
            self.fail("LOGIND_OWNER_CHANGED")

    def event(self,_c,sender,_path,_iface,member,params,_data):
        try:
            need(sender==self.owner and params.get_type_string()=="(so)", "UNEXPECTED_LOGIND_EVENT")
            self.n_events+=1
            need(self.n_events<=256, "SESSION_EVENT_LIMIT_EXCEEDED")
            need(self.initialized, "SESSIONS_CHANGED_DURING_INITIAL_FENCE")
            ident,path=params.unpack()
            self.check_row(ident,path)
            off=us()-self.t0
            if member=="SessionNew":
                need(ident not in self.rows, "UNMATCHED_NEW_SESSION")
                try:
                    ((uid,_userpath),)=self.get(self.owner,path,PR,"Get",GLib.Variant("(ss)",(S,"User")),"(v)")
                except GLib.Error:
                    raise ValueError("NEW_SESSION_UID_UNRESOLVED") from None
                need(type(uid) is int and 0 <= uid < 2**32, "NEW_SESSION_UID_UNRESOLVED")
                self.rows[ident]=(uid,path)
                if uid==self.uid:
                    self.n_new+=1
                    if self.first_new_offset is None:
                        self.first_new_offset=off
            else:
                need(member=="SessionRemoved" and ident in self.rows and self.rows[ident][1]==path,
                     "UNMATCHED_REMOVED_SESSION")
                uid,_=self.rows.pop(ident)
                if uid==self.uid:
                    self.n_removed+=1
                    self.last_target_removed_offset=off
        except (ValueError,TypeError,GLib.Error) as err:
            self.fail(str(err) if isinstance(err,ValueError) and re.fullmatch(r"[A-Z_]{1,70}",str(err))
                      else "UNEXPECTED_LOGIND_EVENT")

    def start(self):
        need(not self.started_once, "COVERAGE_ALREADY_STARTED")
        self.started_once=True
        self.live=True
        try:
            self.subscription(B,B,"NameOwnerChanged",BP,self.name,self.owner_changed)
            self.owner=self.get_owner()
            for signal in ("SessionNew","SessionRemoved"):
                self.subscription(self.owner,M,signal,MP,None,self.event)
            self.t0=us()
            self.rows=self.snapshot()
            need(self.get_owner()==self.owner, "LOGIND_OWNER_CHANGED")
            self.drain()
            self.checked()
            self.initial_count=sum(u==self.uid for u,_ in self.rows.values())
            self.initialized=True
        except (ValueError,GLib.Error):
            self.close()
            raise

    def finish(self):
        self.drain()
        self.checked()
        need(self.initialized and self.live, "NO_INITIAL_SESSION_FENCE")
        end=self.snapshot()
        need(self.get_owner()==self.owner, "LOGIND_OWNER_CHANGED")
        self.drain()
        self.checked()
        need(self.rows==end, "SNAPSHOT_SIGNAL_FENCE_MISMATCH")
        return {"source":"LOGIND_MANAGED_SESSION_SIGNALS", "initial_target_sessions":self.initial_count,
                "final_target_sessions":sum(u==self.uid for u,_ in end.values()),
                "target_sessions_started":self.n_new, "target_sessions_removed":self.n_removed,
                "first_target_new_offset_us":self.first_new_offset,
                "last_target_removed_offset_us":self.last_target_removed_offset,
                "covers_pam_attempts":False, "manager_inactivity_proven":False,
                "cold_boundary_proven":False, "authorizes_startup":False}

    def close(self):
        for token in self.subs:
            self.conn.signal_unsubscribe(token)
        self.subs.clear()
        if not self.conn.is_closed():
            for rule in reversed(self.rules):
                try:
                    self.get(B,BP,B,"RemoveMatch",GLib.Variant("(s)",(rule,)),"()")
                except GLib.Error:
                    self.fail("BUS_DISCONNECTED")
        self.rules.clear()
        if self.close_id is not None:
            self.conn.disconnect(self.close_id)
            self.close_id=None
        self.live=False
