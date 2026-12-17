"""Per-open-view citation lookup, in memory. No web/identity service or storage.

The hosting application must already have checked the user's right to open
the dossier. A citation handle is not an access grant or a route to the file.
"""
from copy import deepcopy
import secrets

from dev.m04.document_brief import CARDS, bound, cards, manual, need
from dev.m04.l06_review_answer import answer


class CitationView:
    def __init__(self):
        # Even two parallel views of identical input get disjoint random handles.
        self._locations = {}
        self._payload = None

    def _register(self, public, private):
        while True:
            token = secrets.token_urlsafe(24)
            if token not in self._locations:
                break
        self._locations[token] = (deepcopy(public),deepcopy(private))
        return token

    @classmethod
    def from_report(cls, raw, expected):
        data = bound(raw,expected)
        view = cls()
        if data["schema"] != CARDS:
            view._payload = manual(data)
            return view
        out, locations = cards(data)
        for row in out["questions"]:
            q = row["question"]
            if q in locations:
                public = {"question":q,"source":row["source"]}
                row["selection"] = view._register(public,locations[q])
        view._payload = out
        return view

    @classmethod
    def from_l06(cls, note, receipt, question=None):
        out = answer(note,receipt,question=question)
        view = cls()
        for row in out["reponses"]:
            ref = row["reference"]
            private = answer(note,receipt,private_ref=ref)
            row["selection"] = view._register({"reference":ref},private)
        view._payload = out
        return view

    def display(self):
        need(self._payload is not None)
        return deepcopy(self._payload)

    def _lookup(self, token):
        need(self._payload is not None and type(token) is str and len(token) == 32
             and token in self._locations)
        return self._locations[token]

    def citation(self, token):
        """For the UI: coordinates or alias only; never path, revision, or excerpt."""
        return deepcopy(self._lookup(token)[0])

    def private_locator(self, token):
        """Only for an independently authorized local operator, not mobile delivery."""
        return deepcopy(self._lookup(token)[1])

    def close(self):
        self._locations.clear()
        self._payload = None
