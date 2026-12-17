"""Private in-process evidence selection for a historical documentary brief.
 
The model can propose a subset of observed, curated claims, not raw final prose
or a higher evidence grade. Published words and provenance come from the pinned
documentary projection. No inference, file access, authority, or persistence here.
"""
from __future__ import annotations

from copy import deepcopy
import secrets

from dev.m04.document_brief import need
from dev.m04.documentary_mission import documentary_brief
from jarvis.core import Refusal
from jarvis.model import strict_json

MAX_PROPOSAL = 4096


class DocumentaryReview:
    """One view; caller owns admission and closes it on loss of authority."""

    def __init__(self, _questions, **sources):
        body = documentary_brief(_questions, **sources)
        self._data = body
        self._qids = tuple(_questions)
        self._tokens = {}
        self._observed = set()
        self._finished = False
        for key, row in zip(self._qids, body["reponses"], strict=True):
            if row["source"] is not None:
                token = secrets.token_urlsafe(24)
                while token in self._tokens.values():
                    token = secrets.token_urlsafe(24)
                self._tokens[key] = token

    def observe(self, key):
        """Tool payload after a permitted observation; no raw sources or live claims."""
        need(self._data is not None and not self._finished and type(key) is str and key in self._qids)
        index = self._qids.index(key)
        row = self._data["reponses"][index]
        if key in self._tokens:
            self._observed.add(key)
            return {"question_id": key, "constat": row["reponse"], "niveau": row["statut"],
                    "preuve": self._tokens[key]}
        return {"question_id": key, "constat": row["reponse"], "niveau": row["statut"], "preuve": None}

    def publish(self, raw):
        need(self._data is not None and not self._finished and type(raw) is bytes and 0 < len(raw) <= MAX_PROPOSAL)
        try:
            obj = strict_json(raw.decode("utf-8"))
        except (ValueError, RecursionError):
            raise Refusal("DOCUMENTARY_REVIEW_PROPOSAL") from None
        need(type(obj) is dict and obj.keys() == {"choix"} and type(obj["choix"]) is list
             and len(obj["choix"]) == len(self._qids))
        out = deepcopy(self._data)
        for key, selected, row in zip(self._qids, obj["choix"], out["reponses"], strict=True):
            need(type(selected) is dict and selected.keys() == {"question_id", "preuve"}
                 and selected["question_id"] == key)
            token = selected["preuve"]
            if token is not None:
                need(type(token) is str and len(token) == 32 and key in self._observed and token == self._tokens[key])
            elif key in self._tokens:
                row.update(statut="NON_RESTITUE", reponse="Cette preuve n’a pas été retenue dans la réponse.", source=None)
            # If no source can provide the answer, preserve history/unknown. Never
            # replace an unknown with the model's prose or infer a new conclusion.
        self._finished = True
        return out

    def close(self):
        self._data = None
        self._qids = ()
        self._tokens.clear()
        self._observed.clear()
        self._finished = True
