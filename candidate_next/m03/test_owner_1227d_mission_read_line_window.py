"""Tests positifs/négatifs du candidat OWNER-20261227-D-M03 (fenêtre read).

Fixtures Git synthétiques locales uniquement : aucun réseau, aucun projet réel,
aucune production, aucune qualification produit. Les tests exercent le vrai
contrat versionné ``ReadOnlyGitProject.read`` via le module candidat.
"""
from __future__ import annotations

import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))

import owner_1227d_mission_read_line_window as cand  # noqa: E402
from owner_1227d_mission_read_line_window import (  # noqa: E402
    MAX_READ_LINES,
    MAX_START_LINE,
    MissionRefusal,
    ReadOnlyGitProject,
    WindowRefusal,
    digest,
    project_read_window,
    read_window,
)

GIT_ENV = {
    "PATH": "/usr/bin:/bin",
    "HOME": "/tmp",
    "LANG": "C.UTF-8",
    "GIT_CONFIG_NOSYSTEM": "1",
    "GIT_CONFIG_GLOBAL": "/dev/null",
    "GIT_TERMINAL_PROMPT": "0",
}


def git(repo: Path, *args: str) -> bytes:
    proc = subprocess.run(
        ["/usr/bin/git", "-C", str(repo),
         "-c", "user.name=jarvis-fixture", "-c", "user.email=fixture@example.invalid",
         *args],
        check=True, capture_output=True, env=GIT_ENV, stdin=subprocess.DEVNULL, timeout=20,
    )
    return proc.stdout


class _NeverReadsReader:
    """Stub : prouve qu'aucune lecture Git n'est tentée avant la garde fenêtre."""

    project_id = "proj"
    commit = "a" * 40

    def read(self, *args, **kwargs):
        raise AssertionError("accès Git tenté avant la garde de fenêtre")


class GitFixtureTestCase(unittest.TestCase):
    """Un dépôt synthétique unique, deux commits épinglables, en scratch privé."""

    NOTE = b"alpha\nbravo\ncharlie\ndelta\necho\nfoxtrot\ngolf\n"
    NOTAIL = b"one\ntwo"
    CRLF = b"one\r\ntwo\r\n"
    U2028 = "pre\u2028post\nsecond\n".encode("utf-8")
    HUGELINE = b"z" * 20000 + b"\n"
    ENVFILE = b"SECRET_INvented_value=1\n"

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(prefix="m03-readwin-")
        cls.base = Path(cls.tmp.name)
        cls.repo = cls.base / "repo"
        cls.repo.mkdir()
        docs = cls.repo / "docs"
        docs.mkdir()
        (docs / "note.txt").write_bytes(cls.NOTE)
        (docs / "notail.txt").write_bytes(cls.NOTAIL)
        (docs / "crlf.txt").write_bytes(cls.CRLF)
        (docs / "u2028.txt").write_bytes(cls.U2028)
        (cls.repo / "long.txt").write_bytes(
            "".join(f"line {i:03d}\n" for i in range(1, 201)).encode("ascii"))
        (cls.repo / "wide.txt").write_bytes(
            "".join(f"{i:04d}" + "x" * 250 + "\n" for i in range(1, 91)).encode("ascii"))
        (cls.repo / "hugeline.txt").write_bytes(cls.HUGELINE)
        (cls.repo / ".env").write_bytes(cls.ENVFILE)
        os.symlink("docs/note.txt", cls.repo / "link.txt")
        git(cls.repo, "init", "-q")
        git(cls.repo, "add", "-A")
        git(cls.repo, "commit", "-q", "-m", "fixture v1")
        cls.commit1 = git(cls.repo, "rev-parse", "HEAD").decode().strip()
        # Second commit : la voie HEAD bouge, commit1 doit rester immuable.
        (docs / "note.txt").write_bytes(b"HACKED line 1\nHACKED line 2\n")
        git(cls.repo, "add", "-A")
        git(cls.repo, "commit", "-q", "-m", "fixture v2")
        cls.commit2 = git(cls.repo, "rev-parse", "HEAD").decode().strip()

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def reader(self, commit=None):
        return ReadOnlyGitProject(self.repo, "proj", commit or self.commit1)


class TestPositiveWindowProjection(GitFixtureTestCase):
    def test_window_projects_exact_lines_bytes_and_identity(self):
        projected = read_window(
            self.reader(), "docs/note.txt", start_line=2, max_lines=3,
            truth=self.NOTE,
        )
        self.assertEqual(projected["project"], "proj")
        self.assertEqual(projected["commit"], self.commit1)
        self.assertEqual(projected["path"], "docs/note.txt")
        self.assertEqual(projected["start_line"], 2)
        self.assertEqual(projected["end_line"], 4)
        self.assertEqual(projected["n_lines"], 3)
        self.assertEqual(projected["total_lines"], 7)
        self.assertEqual(projected["lines"], ["bravo", "charlie", "delta"])
        self.assertEqual(projected["text"], "bravo\ncharlie\ndelta")
        # Décalages d'octets cohérents avec la source réelle : « alpha\n » = 6 octets.
        self.assertEqual(projected["start_byte"], 6)
        self.assertEqual(
            projected["end_byte"], 6 + len(b"bravo\ncharlie\ndelta"))
        self.assertEqual(projected["slice_sha256"], digest(b"bravo\ncharlie\ndelta"))
        self.assertEqual(projected["blob_sha256"], digest(self.NOTE))
        self.assertRegex(projected["blob_oid"], r"^[0-9a-f]{40}$")

    def test_commit_pinned_content_immutable_after_head_moves(self):
        reader = self.reader(self.commit1)
        projected = read_window(reader, "docs/note.txt", start_line=1, max_lines=2)
        self.assertEqual(projected["text"], "alpha\nbravo")
        self.assertEqual(projected["commit"], self.commit1)
        # HEAD (déplacé après épinglage) montre la dérive : commit1 est distinct.
        head = git(self.repo, "rev-parse", "HEAD").decode().strip()
        self.assertNotEqual(head, self.commit1)
        head_reader = ReadOnlyGitProject(self.repo, "proj")
        moved = read_window(head_reader, "docs/note.txt", start_line=1, max_lines=2)
        self.assertEqual(moved["commit"], head)
        self.assertIn("HACKED", moved["text"])

    def test_window_clamped_at_end_of_file_and_no_trailing_newline(self):
        projected = read_window(
            self.reader(), "docs/notail.txt", start_line=2, max_lines=5,
            truth=self.NOTAIL,
        )
        self.assertEqual(projected["start_line"], 2)
        self.assertEqual(projected["end_line"], 2)
        self.assertEqual(projected["n_lines"], 1)
        self.assertIs(projected["clamped"], True)
        self.assertEqual(projected["total_lines"], 2)
        self.assertEqual(projected["text"], "two")

    def test_max_lines_upper_bound_accepted_and_clamps_long_file(self):
        projected = read_window(
            self.reader(), "long.txt", start_line=1, max_lines=MAX_READ_LINES)
        self.assertEqual(projected["n_lines"], MAX_READ_LINES)
        self.assertEqual(projected["end_line"], MAX_READ_LINES)
        self.assertEqual(projected["total_lines"], 200)
        tail = read_window(self.reader(), "long.txt", start_line=195,
                           max_lines=MAX_READ_LINES)
        self.assertEqual(tail["end_line"], 200)
        self.assertEqual(tail["n_lines"], 6)
        self.assertIs(tail["clamped"], True)

    def test_line_split_is_lf_only_cr_and_u2028_preserved(self):
        # Contrat : découpe LF stricte, CR conservés DANS les lignes, y compris
        # le CR terminal d'un fichier CRLF (dernière ligne = « two\r »).
        crlf = read_window(self.reader(), "docs/crlf.txt", truth=self.CRLF)
        self.assertEqual(crlf["total_lines"], 2)
        self.assertEqual(crlf["text"], "one\r\ntwo\r")
        self.assertEqual(crlf["lines"], ["one\r", "two\r"])
        u2028 = read_window(self.reader(), "docs/u2028.txt", truth=self.U2028)
        self.assertEqual(u2028["total_lines"], 2)
        self.assertEqual(u2028["lines"], ["pre\u2028post", "second"])

    def test_context_budget_trims_window_and_offsets_stay_consistent(self):
        # 90 lignes de 255 octets > MAX_CONTEXT_BYTES : la fenêtre native est
        # tronquée, mais end_line/octets/texte restent mutuellement cohérents.
        projected = read_window(self.reader(), "wide.txt", start_line=1,
                                max_lines=MAX_READ_LINES)
        self.assertLess(projected["n_lines"], MAX_READ_LINES)
        self.assertEqual(projected["end_line"], projected["start_line"] + projected["n_lines"] - 1)
        self.assertEqual(projected["end_byte"] - projected["start_byte"],
                         len(projected["text"].encode("utf-8")))
        self.assertLessEqual(
            projected["end_byte"] - projected["start_byte"],
            cand.WINDOW_CONTRACT["max_context_bytes"])

    def test_truth_recalculation_accepts_honest_result(self):
        reader = self.reader()
        raw = reader.read("docs/note.txt", 3, 4)
        projected = project_read_window(
            raw, project="proj", commit=self.commit1, path="docs/note.txt",
            truth=self.NOTE, max_lines=4)
        self.assertEqual(projected["lines"], ["charlie", "delta", "echo", "foxtrot"])
        self.assertEqual(projected["max_lines_requested"], 4)


class TestNegativeWindowBoundaries(GitFixtureTestCase):
    def test_zero_negative_bool_float_start_line_refused_before_any_git_access(self):
        stub = _NeverReadsReader()
        for bad in (0, -1, -99999, True, False, 1.0, 2.5, "2", None):
            with self.subTest(start_line=bad):
                with self.assertRaises(WindowRefusal) as ctx:
                    read_window(stub, "docs/note.txt", start_line=bad, max_lines=10)
                self.assertEqual(ctx.exception.code, "WINDOW_START_LINE_INVALID")

    def test_max_lines_out_of_exact_bounds_refused_before_any_git_access(self):
        stub = _NeverReadsReader()
        for bad in (0, -1, MAX_READ_LINES + 1, 500, 80.0, True, None):
            with self.subTest(max_lines=bad):
                with self.assertRaises(WindowRefusal) as ctx:
                    read_window(stub, "docs/note.txt", start_line=1, max_lines=bad)
                self.assertEqual(ctx.exception.code, "WINDOW_MAX_LINES_INVALID")

    def test_start_line_above_schema_ceiling_refused(self):
        stub = _NeverReadsReader()
        self.assertEqual(MAX_START_LINE, 50000)
        with self.assertRaises(WindowRefusal) as ctx:
            read_window(stub, "docs/note.txt", start_line=MAX_START_LINE + 1, max_lines=10)
        self.assertEqual(ctx.exception.code, "WINDOW_START_LINE_INVALID")
        cand.check_window(MAX_START_LINE, MAX_READ_LINES)  # bornes hautes admises

    def test_start_line_beyond_end_of_file_refused_by_contract(self):
        with self.assertRaises(MissionRefusal):
            read_window(self.reader(), "docs/note.txt", start_line=8, max_lines=10)
        with self.assertRaises(MissionRefusal):
            read_window(self.reader(), "docs/note.txt", start_line=MAX_START_LINE, max_lines=1)

    def test_oversized_single_line_exceeding_read_budget_refused(self):
        # La borne de contenu s'applique à la fenêtre projetée : première ligne
        # de 20 000 octets > budget → refus natif, aucun texte renvoyé.
        with self.assertRaises(MissionRefusal):
            read_window(self.reader(), "hugeline.txt", start_line=1, max_lines=10)

    def test_unsafe_or_secret_paths_refused_without_git_access(self):
        stub = _NeverReadsReader()
        for bad in ("../outside.txt", "/etc/passwd", "docs/../note.txt",
                    ".env", "keys/token.json", "config/api_token", "", "a//b", "x/"):
            with self.subTest(path=bad):
                with self.assertRaises(WindowRefusal) as ctx:
                    read_window(stub, bad, start_line=1, max_lines=10)
                self.assertEqual(ctx.exception.code, "WINDOW_PATH_REFUSED")

    def test_secret_and_symlink_entries_refused_by_native_contract(self):
        reader = self.reader()
        # Présent au commit épinglé, mais refusé par le contrat de chemin.
        with self.assertRaises(MissionRefusal):
            reader.read(".env")
        # Entrée de type lien symbolique (mode 120000) : objet non régulier.
        with self.assertRaises(MissionRefusal):
            reader.read("link.txt")

    def test_symlink_escape_outside_repo_never_read(self):
        # Scratch dédié : ne pas polluer le dépôt partagé (ordre des classes).
        repo = self.base / "escape-repo"
        repo.mkdir()
        outside = self.base / "outside-secret.txt"
        outside.write_bytes(b"synthetic-secret\n")
        os.symlink("outside-secret.txt", repo / "escape.txt")
        os.symlink(str(outside), repo / "escape-abs.txt")
        (repo / "plain.txt").write_bytes(b"plain\n")
        git(repo, "init", "-q")
        git(repo, "add", "-A")
        git(repo, "commit", "-q", "-m", "escape attempt")
        reader = ReadOnlyGitProject(repo, "proj")
        with self.assertRaises(MissionRefusal):
            reader.read("escape.txt")
        with self.assertRaises(MissionRefusal):
            reader.read("escape-abs.txt")
        # Le blob d'un lien pointe hors dépôt : jamais déréférencé, jamais lu.
        self.assertNotIn("synthetic-secret", reader.read("plain.txt")["text"])


class TestNegativeMetadataContradictions(GitFixtureTestCase):
    def honest_result(self):
        return self.reader().read("docs/note.txt", 2, 3)

    def project(self, result, **overrides):
        kwargs = dict(project="proj", commit=self.commit1, path="docs/note.txt")
        kwargs.update(overrides)
        return project_read_window(result, **kwargs)

    def test_answer_from_another_path_refused(self):
        result = self.honest_result()
        with self.assertRaises(WindowRefusal) as ctx:
            self.project(result, path="docs/notail.txt")
        self.assertEqual(ctx.exception.code, "READ_RESULT_PATH_MISMATCH")

    def test_answer_from_another_project_or_commit_refused(self):
        with self.assertRaises(WindowRefusal) as ctx:
            self.project(self.honest_result(), project="autre-projet")
        self.assertEqual(ctx.exception.code, "READ_RESULT_PROJECT_MISMATCH")
        # commit2 est un SHA réel du même dépôt : identité néanmoins refusée.
        with self.assertRaises(WindowRefusal) as ctx:
            self.project(self.honest_result(), commit=self.commit2)
        self.assertEqual(ctx.exception.code, "READ_RESULT_COMMIT_MISMATCH")

    def test_contradictory_line_or_byte_metadata_refused(self):
        for mutate, needle in (
            (lambda r: r.__setitem__("end_line", r["end_line"] + 1), "end_line"),
            (lambda r: r.__setitem__("end_line", r["total_lines"]), None),
            (lambda r: r.__setitem__("start_byte", 0), None),
            (lambda r: r.__setitem__("total_lines", 0), None),
            (lambda r: r.__setitem__("text", r["text"] + "\n"), None),
            (lambda r: r.__setitem__("tool", "grep"), "tool"),
        ):
            with self.subTest(metadata=needle or "auto"):
                result = self.honest_result()
                mutate(result)
                with self.assertRaises(WindowRefusal) as ctx:
                    self.project(result)
                self.assertEqual(ctx.exception.code, "READ_RESULT_INCONSISTENT")

    def test_forged_slice_hash_refused(self):
        result = self.honest_result()
        result["slice_sha256"] = "0" * 64
        with self.assertRaises(WindowRefusal) as ctx:
            self.project(result)
        self.assertEqual(ctx.exception.code, "READ_RESULT_INCONSISTENT")

    def test_schema_missing_keys_or_bad_types_refused(self):
        result = self.honest_result()
        del result["blob_sha256"]
        with self.assertRaises(WindowRefusal) as ctx:
            self.project(result)
        self.assertEqual(ctx.exception.code, "READ_RESULT_SCHEMA_INVALID")
        result = self.honest_result()
        result["start_line"] = "2"
        with self.assertRaises(WindowRefusal) as ctx:
            self.project(result)
        self.assertEqual(ctx.exception.code, "READ_RESULT_INCONSISTENT")
        result = self.honest_result()
        result["commit"] = "abc"
        with self.assertRaises(WindowRefusal) as ctx:
            self.project(result)
        self.assertEqual(ctx.exception.code, "READ_RESULT_INCONSISTENT")
    def test_truth_recalculation_detects_blob_drift_and_counts(self):
        result = self.honest_result()
        with self.assertRaises(WindowRefusal) as ctx:
            self.project(result, truth=self.NOTE.replace(b"bravo", b"BRAVO!"))
        self.assertEqual(ctx.exception.code, "READ_SOURCE_BLOB_MISMATCH")

        result = self.honest_result()
        result["total_lines"] = 999
        with self.assertRaises(WindowRefusal) as ctx:
            self.project(result, truth=self.NOTE)
        self.assertEqual(ctx.exception.code, "READ_SOURCE_TOTAL_LINES_MISMATCH")

        # Plage auto-cohérente (longueur du texte respectée) mais décalée par
        # rapport aux offsets absolus de la source → seul le recalcul détecte.
        result = self.honest_result()
        result["start_byte"] += 1
        result["end_byte"] += 1
        with self.assertRaises(WindowRefusal) as ctx:
            self.project(result, truth=self.NOTE)
        self.assertEqual(ctx.exception.code, "READ_SOURCE_BYTE_RANGE_MISMATCH")

        result = self.honest_result()
        result["text"] = "bravo\ncharlie\nDELTA"
        result["slice_sha256"] = digest(result["text"].encode())
        with self.assertRaises(WindowRefusal) as ctx:
            self.project(result, truth=self.NOTE)
        self.assertEqual(ctx.exception.code, "READ_SOURCE_TEXT_MISMATCH")

    def test_window_beyond_limit_answer_refused_structurally(self):
        # Une réponse annonçant plus de lignes que la borne MAX_READ_LINES est
        # refusée même si elle est sinon auto-cohérente.
        lines = [f"line {i:03d}" for i in range(1, MAX_READ_LINES + 2)]
        text = "\n".join(lines)
        raw = (text + "\n").encode("ascii")
        result = {
            "tool": "read", "project": "proj", "commit": self.commit1,
            "path": "docs/note.txt", "blob_oid": "b" * 40,
            "blob_sha256": digest(raw), "start_line": 1,
            "end_line": MAX_READ_LINES + 1, "total_lines": MAX_READ_LINES + 1,
            "start_byte": 0, "end_byte": len(text.encode("ascii")),
            "slice_sha256": digest(text.encode("ascii")), "text": text,
        }
        with self.assertRaises(WindowRefusal) as ctx:
            self.project(result)
        self.assertEqual(ctx.exception.code, "READ_RESULT_INCONSISTENT")


class TestNoRemoteAccess(GitFixtureTestCase):
    def test_reads_succeed_with_network_syscalls_forbidden(self):
        reader = self.reader()
        reader.tree()
        with mock.patch("socket.socket.connect",
                        side_effect=AssertionError("réseau interdit")):
            projected = read_window(reader, "docs/note.txt", start_line=1, max_lines=4)
        self.assertEqual(projected["end_line"], 4)

    def test_reads_succeed_with_hostile_remote_declared(self):
        git(self.repo, "remote", "add", "origin", "https://example.invalid/nope.git")
        self.addCleanup(git, self.repo, "remote", "remove", "origin")
        reader = ReadOnlyGitProject(self.repo, "proj", self.commit1)
        with mock.patch("socket.socket.connect",
                        side_effect=AssertionError("réseau interdit")):
            projected = read_window(reader, "docs/note.txt", start_line=5, max_lines=2)
        self.assertEqual(projected["text"], "echo\nfoxtrot")
        self.assertEqual(projected["commit"], self.commit1)

    def test_every_git_invocation_uses_hardened_local_only_command(self):
        real_run = subprocess.run
        observed = []

        def spy(cmd, *args, **kwargs):
            observed.append((list(cmd), dict(kwargs.get("env") or {})))
            return real_run(cmd, *args, **kwargs)

        reader = self.reader()
        with mock.patch("p0_missions.subprocess.run", side_effect=spy):
            read_window(reader, "docs/note.txt", start_line=1, max_lines=2)
        self.assertGreaterEqual(len(observed), 2)
        for cmd, env in observed:
            self.assertEqual(cmd[0], "/usr/bin/git")
            self.assertIn("--no-replace-objects", cmd)
            self.assertIn("protocol.allow=never", cmd)
            self.assertEqual(env.get("GIT_TERMINAL_PROMPT"), "0")
            self.assertEqual(env.get("GIT_CONFIG_NOSYSTEM"), "1")
            self.assertEqual(env.get("PATH"), "/usr/bin:/bin")
            self.assertNotIn("http_proxy", env)
            self.assertNotIn("HTTPS_PROXY", env)


class TestWindowContractMirror(GitFixtureTestCase):
    def test_contract_bounds_come_from_versioned_source_not_invented(self):
        import p0_missions
        self.assertEqual(cand.MAX_READ_LINES, p0_missions.MAX_READ_LINES)
        self.assertEqual(cand.MAX_CONTEXT_BYTES, p0_missions.MAX_CONTEXT_BYTES)
        self.assertEqual(
            cand.MAX_START_LINE, p0_missions.STEP_SCHEMA["properties"]["start_line"]["maximum"])
        self.assertEqual(
            cand.WINDOW_CONTRACT["source"],
            "deploy/conversation/p0_missions.py::ReadOnlyGitProject.read")

    def test_preflight_agrees_with_native_read_guard(self):
        reader = self.reader()
        # Ce que le préflight refuse, read() natif le refuserait aussi ;
        # ce que le préflight admet dans [1, MIN(total)] réussit.
        for start, limit, admitted in ((1, MAX_READ_LINES, True), (7, 1, True),
                                       (8, MAX_READ_LINES, False)):
            with self.subTest(start=start):
                preflight_ok = True
                try:
                    cand.check_window(start, limit)
                except WindowRefusal:
                    preflight_ok = False
                if preflight_ok:
                    if admitted:
                        read_window(reader, "docs/note.txt", start_line=start, max_lines=limit)
                    else:
                        with self.assertRaises(MissionRefusal):
                            read_window(reader, "docs/note.txt", start_line=start, max_lines=limit)


if __name__ == "__main__":
    unittest.main()
