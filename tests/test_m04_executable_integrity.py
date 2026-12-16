"""Local DEV guard for the executable that receives GH_TOKEN.

No real credential, GitHub request, model, or project read is performed.
"""
import os
import stat
import struct
import sys
import types
import tempfile
import unittest
import shutil
from pathlib import Path
from unittest.mock import patch

from jarvis.core import Refusal
from jarvis.github_document import GhReadOnlyGet, _trusted_executable


class ExecutableIntegrityTests(unittest.TestCase):
    def setUp(self):
        if not sys.platform.startswith("linux"):
            self.skipTest("requires Linux ELF executable guard")
        self.tmp = tempfile.TemporaryDirectory(prefix="m04-gh-exe-")
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name).resolve()
        os.chmod(self.root, 0o700)
        self.home = self.root / "home"
        self.home.mkdir(mode=0o700)
        (self.home / "gh").mkdir(mode=0o700)
        self.safe_exe = self.make_exe(self.root / "gh-safe")

    def make_exe(self, path):
        # The transport requires a native executable, not a script wrapper.
        native = Path("/usr/bin/true")
        if not native.is_file():
            native = Path(sys.executable)
        if native.read_bytes().startswith(b"#!"):
            raise RuntimeError("native executable fixture unavailable")
        shutil.copyfile(native, path)
        path.chmod(0o700)
        return path

    def transport(self, exe):
        return GhReadOnlyGet(
            "fixture/project", exe, self.home, "SYNTHETIC-ONLY",
            max_calls=1, wall_seconds=10, timeout=3,
        )

    def assert_refused_before_spawn(self, exe):
        with patch("jarvis.github_document.subprocess.Popen") as popen:
            with self.assertRaisesRegex(Refusal, "^GH_EXECUTABLE_UNTRUSTED$"):
                self.transport(exe)
            popen.assert_not_called()

    def test_private_executable_accepted(self):
        self.assertEqual(self.transport(self.safe_exe)._remaining, 1)

    def test_foreign_machine_elf_refused_before_spawn(self):
        expected_machine = {"x86_64": 62, "aarch64": 183}.get(os.uname().machine)
        if expected_machine is None:
            self.skipTest("requires a supported Linux ELF64 architecture")
        raw = bytearray(self.safe_exe.read_bytes())
        if raw[:4] != b"\\x7fELF" or raw[4] != 2 or raw[5] != 1:
            self.skipTest("requires an ELF64 little-endian executable fixture")
        foreign_machine = 183 if expected_machine == 62 else 62
        struct.pack_into("<H", raw, 18, foreign_machine)
        binary = self.root / "gh-foreign-machine"
        binary.write_bytes(raw)
        binary.chmod(0o700)
        self.assert_refused_before_spawn(binary)

    def test_unknown_host_architecture_refused_before_spawn(self):
        with patch("jarvis.github_document.os.uname",
                   return_value=types.SimpleNamespace(machine="riscv64")):
            self.assert_refused_before_spawn(self.safe_exe)

    def test_shebang_script_refused_before_spawn(self):
        tmp = Path(tempfile.gettempdir())
        if (os.getuid() != 0 or not hasattr(os, "lchown")
                or not (tmp.stat().st_mode & stat.S_ISVTX)):
            self.skipTest("requires root, lchown and a sticky temporary directory")
        interpreter = tmp / f"m04-gh-shebang-interpreter-{os.getpid()}"
        script = self.root / "gh-script"
        interpreter.unlink(missing_ok=True)
        try:
            interpreter.write_text("#!/bin/sh\nexit 0\n")
            interpreter.chmod(0o755)
            os.lchown(interpreter, 65534, 65534)
            script.write_text(f"#!{interpreter}\n")
            script.chmod(0o700)
            self.assert_refused_before_spawn(script)
        finally:
            interpreter.unlink(missing_ok=True)

    def test_foreign_owned_elf_interpreter_refused_before_spawn(self):
        if (os.getuid() != 0 or not hasattr(os, "chown")):
            self.skipTest("requires root and chown")
        tmp = Path(tempfile.gettempdir())
        if not (tmp.stat().st_mode & stat.S_ISVTX):
            self.skipTest("requires a sticky temporary directory")

        fd, interpreter_name = tempfile.mkstemp(prefix="m04i", dir=str(tmp))
        os.close(fd)
        interpreter = Path(interpreter_name)
        binary = self.root / "gh-foreign-elf-interpreter"
        try:
            shutil.copyfile(self.safe_exe, interpreter)
            interpreter.chmod(0o755)
            os.chown(interpreter, 65534, 65534)
            shutil.copyfile(self.safe_exe, binary)
            binary.chmod(0o700)
            raw = bytearray(binary.read_bytes())
            if raw[:4] != b"\x7fELF" or raw[4] != 2 or raw[5] != 1:
                self.skipTest("requires an ELF64 little-endian executable fixture")
            phoff = struct.unpack_from("<Q", raw, 32)[0]
            phentsize, phnum = struct.unpack_from("<HH", raw, 54)
            if phentsize != 56 or phnum == 0 or phnum > 4096:
                self.skipTest("unsupported ELF program-header table")

            patched = False
            for index in range(phnum):
                header_offset = phoff + index * phentsize
                p_type = struct.unpack_from("<I", raw, header_offset)[0]
                if p_type != 3:
                    continue
                p_offset = struct.unpack_from("<Q", raw, header_offset + 8)[0]
                p_filesz = struct.unpack_from("<Q", raw, header_offset + 32)[0]
                replacement = os.fsencode(str(interpreter)) + b"\0"
                if (not 2 <= p_filesz <= 4096 or p_offset > len(raw)
                        or p_filesz > len(raw) - p_offset or len(replacement) > p_filesz):
                    self.skipTest("PT_INTERP slot cannot hold the temporary loader path")
                raw[p_offset:p_offset + p_filesz] = (
                    replacement + b"\0" * (p_filesz - len(replacement))
                )
                patched = True
                break
            if not patched:
                self.skipTest("requires a dynamic ELF fixture with PT_INTERP")
            binary.write_bytes(raw)
            self.assert_refused_before_spawn(binary)
        finally:
            interpreter.unlink(missing_ok=True)

    def test_safe_symlink_to_private_executable_accepted(self):
        link = self.root / "gh-link"
        link.symlink_to(self.safe_exe)
        self.assertEqual(self.transport(link)._remaining, 1)

    def test_safe_symlink_uses_the_checked_canonical_target(self):
        link = self.root / "gh-link"
        link.symlink_to(self.safe_exe)
        transport = self.transport(link)
        self.assertEqual(Path(transport._gh), self.safe_exe.resolve())

    def test_safe_symlink_in_sticky_tmp_is_accepted(self):
        tmp = Path(tempfile.gettempdir())
        if not (tmp.stat().st_mode & stat.S_ISVTX):
            self.skipTest("requires a sticky temporary directory")
        link = tmp / f"m04-gh-safe-link-{os.getpid()}"
        link.unlink(missing_ok=True)
        link.symlink_to(self.safe_exe)
        try:
            transport = self.transport(link)
            self.assertEqual(Path(transport._gh), self.safe_exe.resolve())
        finally:
            link.unlink(missing_ok=True)

    def test_executable_owned_by_other_uid_refused(self):
        if os.getuid() != 0 or not hasattr(os, "chown"):
            self.skipTest("requires root and chown")
        exe = self.make_exe(self.root / "foreign-owner-gh")
        os.chown(exe, 65534, 65534)
        self.assert_refused_before_spawn(exe)

    def test_parent_directory_owned_by_other_uid_refused(self):
        if os.getuid() != 0 or not hasattr(os, "chown"):
            self.skipTest("requires root and chown")
        shared = self.root / "foreign-owner-parent"
        shared.mkdir(mode=0o700)
        exe = self.make_exe(shared / "gh")
        os.chown(shared, 65534, 65534)
        self.assert_refused_before_spawn(exe)

    def test_foreign_owned_sticky_symlink_with_dotdot_refused(self):
        tmp = Path(tempfile.gettempdir())
        if (os.getuid() != 0 or not hasattr(os, "lchown")
                or not (tmp.stat().st_mode & stat.S_ISVTX)):
            self.skipTest("requires root, lchown and a sticky temporary directory")
        target_dir = tmp / f"m04-gh-target-{os.getpid()}"
        target_dir.mkdir(mode=0o700)
        (target_dir / "sub").mkdir(mode=0o700)
        target = self.make_exe(target_dir / "gh")
        link = tmp / f"m04-gh-dotdot-link-{os.getpid()}"
        link.unlink(missing_ok=True)
        link.symlink_to(target_dir / "sub")
        try:
            os.lchown(link, 65534, 65534)
            escaped = Path(str(link) + "/../gh")
            self.assertEqual(escaped.resolve(strict=True), target.resolve())
            self.assert_refused_before_spawn(escaped)
        finally:
            link.unlink(missing_ok=True)
            import shutil
            shutil.rmtree(target_dir, ignore_errors=True)

    def test_nested_foreign_symlink_in_sticky_tmp_refused_before_spawn(self):
        tmp = Path(tempfile.gettempdir())
        target = Path("/usr/bin/true")
        if (os.getuid() != 0 or not hasattr(os, "lchown")
                or not (tmp.stat().st_mode & stat.S_ISVTX)
                or not target.is_file() or not os.access(target, os.X_OK)):
            self.skipTest("requires root, lchown, sticky tmp and /usr/bin/true")
        foreign = tmp / f"m04-gh-nested-foreign-{os.getpid()}"
        outer_dir = self.root / "trusted"
        outer_dir.mkdir(mode=0o700)
        outer = outer_dir / "gh"
        foreign.unlink(missing_ok=True)
        try:
            foreign.symlink_to(target)
            os.lchown(foreign, 65534, 65534)
            outer.symlink_to(foreign)
            self.assert_refused_before_spawn(outer)
        finally:
            outer.unlink(missing_ok=True)
            foreign.unlink(missing_ok=True)

    def test_nested_trusted_symlink_swap_keeps_spawn_on_resolved_target(self):
        inner_dir = self.root / "inner"
        outer_dir = self.root / "outer"
        inner_dir.mkdir(mode=0o700)
        outer_dir.mkdir(mode=0o700)
        inner = inner_dir / "gh"
        outer = outer_dir / "gh"
        inner.symlink_to(self.safe_exe)
        outer.symlink_to(inner)
        transport = self.transport(outer)
        self.assertEqual(Path(transport._gh), self.safe_exe.resolve())

        replacement = self.make_exe(self.root / "replacement-gh")
        inner.unlink()
        inner.symlink_to(replacement)
        self.assertEqual(Path(transport._gh), self.safe_exe.resolve())

        read_fd, write_fd = os.pipe()
        os.write(write_fd, b"{}")
        os.close(write_fd)
        stdout = os.fdopen(read_fd, "rb", buffering=0)
        process = types.SimpleNamespace(
            stdout=stdout, wait=lambda timeout=None: 0,
            poll=lambda: 0, kill=lambda: None,
        )
        with patch("jarvis.github_document.subprocess.Popen", return_value=process) as popen:
            self.assertEqual(transport("repos/fixture/project/git/ref/heads/main"), {})
        args = popen.call_args.args[0]
        self.assertEqual(args[0], str(self.safe_exe.resolve()))
        self.assertNotEqual(args[0], str(outer))
        self.assertEqual(popen.call_args.kwargs["env"]["GH_TOKEN"], "SYNTHETIC-ONLY")

    def test_relative_symlink_target_with_dotdot_resolves_canonical_executable(self):
        a = self.root / "a"
        b = self.root / "b"
        c = self.root / "c"
        a.mkdir(mode=0o700)
        b.mkdir(mode=0o700)
        c.mkdir(mode=0o700)
        target = self.make_exe(c / "gh")
        link = a / "gh"
        link.symlink_to("../b/../c/gh")
        transport = self.transport(link)
        self.assertEqual(Path(transport._gh), target.resolve())

    def test_symlink_loop_is_refused_by_path_resolver(self):
        first = self.root / "loop-first"
        second = self.root / "loop-second"
        first.symlink_to(second)
        second.symlink_to(first)
        self.assertIsNone(_trusted_executable(first))

    def test_symlink_chain_of_40_is_accepted_by_path_resolver(self):
        link = self.root / "chain-0"
        link.symlink_to(self.safe_exe)
        for index in range(1, 40):
            next_link = self.root / f"chain-{index}"
            next_link.symlink_to(link)
            link = next_link
        self.assertEqual(_trusted_executable(link), self.safe_exe.resolve())

    def test_symlink_chain_over_40_is_refused_by_path_resolver(self):
        link = self.root / "chain-0"
        link.symlink_to(self.safe_exe)
        for index in range(1, 42):
            next_link = self.root / f"chain-{index}"
            next_link.symlink_to(link)
            link = next_link
        self.assertIsNone(_trusted_executable(link))

    def test_group_world_writable_executable_refused_before_spawn(self):
        self.safe_exe.chmod(0o777)
        self.assert_refused_before_spawn(self.safe_exe)

    def test_group_world_writable_parent_refused_before_spawn(self):
        shared = self.root / "shared"
        shared.mkdir(mode=0o777)
        shared.chmod(0o777)
        exe = self.make_exe(shared / "gh")
        self.assert_refused_before_spawn(exe)

    def test_symlink_to_group_world_writable_target_refused(self):
        shared = self.root / "shared-target"
        shared.mkdir(mode=0o777)
        shared.chmod(0o777)
        target = self.make_exe(shared / "gh")
        link = self.root / "gh-link"
        link.symlink_to(target)
        self.assert_refused_before_spawn(link)

    def test_symlink_owned_by_other_uid_in_sticky_parent_refused(self):
        tmp = Path(tempfile.gettempdir())
        if (os.getuid() != 0 or not hasattr(os, "lchown")
                or not (tmp.stat().st_mode & stat.S_ISVTX)):
            self.skipTest("requires root and a sticky temporary directory")
        link = tmp / f"m04-gh-untrusted-link-{os.getpid()}"
        link.unlink(missing_ok=True)
        link.symlink_to(self.safe_exe)
        try:
            os.lchown(link, 65534, 65534)
            self.assert_refused_before_spawn(link)
        finally:
            link.unlink(missing_ok=True)

    def test_setuid_or_setgid_executable_refused(self):
        for mode in (0o4755, 0o2755):
            with self.subTest(mode=oct(mode)):
                self.safe_exe.chmod(mode)
                self.assert_refused_before_spawn(self.safe_exe)


if __name__ == "__main__":
    unittest.main()
