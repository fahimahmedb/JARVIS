"""An admitted Atlas decision can validate an agent's selection without inventing evidence."""
from __future__ import annotations

import secrets

from dev.m04.document_brief import need
from dev.m04.evidence_synthesis import compile_brief
from jarvis.core import Refusal
from jarvis.model import strict_json


class AcceptanceDecision:
    """One-use read and final comparison on a brief from independently pinned input."""

    def __init__(self, source_manifest, expected_manifest_sha256, source_exhibits):
        self._brief=compile_brief(source_manifest,expected_manifest_sha256,source_exhibits)
        rows=self._brief["criteres"]
        tokens=set()
        self._offers=[]
        for r in rows:
            ref=secrets.token_urlsafe(24)
            while ref in tokens:
                ref=secrets.token_urlsafe(24)
            tokens.add(ref)
            self._offers.append(dict(ref=ref,critique=r["critique"],point=r["point"],
                    tests_archives=r["tests_archives"]["etat"],usage_date=r["usage_date"]["etat"]))
        self._seen=False

    def observe(self):
        need(self._brief is not None and not self._seen)
        self._seen=True
        return [r.copy() for r in self._offers]

    def publish(self, raw):
        need(self._brief is not None and self._seen and type(raw) is bytes and 0<len(raw)<=4096)
        try:
            candidate=strict_json(raw.decode("utf-8"))
        except (ValueError,RecursionError):
            raise Refusal("M04_DECISION_SHAPE") from None
        need(type(candidate) is dict and candidate.keys()=={"critique_reste","priorites"}
             and type(candidate["critique_reste"]) is int and type(candidate["priorites"]) is list)
        required={row["ref"] for row,r in zip(self._offers,self._brief["criteres"],strict=True)
                  if r["critique"] and r["suite_proposee"] is not None}
        refs=candidate["priorites"]
        need(all(type(k) is str for k in refs) and len(set(refs))==len(refs)
             and set(refs)==required and candidate["critique_reste"]==len(required)==self._brief["blocages_documentaires_critiques"])
        result=self._brief
        self.close()
        return result

    def close(self):
        self._brief=None
        self._offers.clear()
        self._seen=False
