#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Regression tests for APK / Android MCP wrappers (issue #17)."""

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

MCP_DIR = os.path.dirname(os.path.abspath(__file__))
if MCP_DIR not in sys.path:
    sys.path.insert(0, MCP_DIR)

import seep_mcp_server as srv


def _proc(returncode=0, stdout="", stderr=""):
    return subprocess.CompletedProcess(
        args=["mock"],
        returncode=returncode,
        stdout=stdout,
        stderr=stderr,
    )


class ApkDecompileAndUnpackTests(unittest.TestCase):
    def test_decompile_fails_when_tool_exits_zero_without_java_and_cleans_empty_dir(self):
        with tempfile.TemporaryDirectory() as td:
            apk = Path(td) / "sample.apk"
            apk.write_bytes(b"PK\x03\x04dummy")
            out_dir = Path(td) / "out_src"

            def fake_run(cmd, **kwargs):
                # 模拟 jadx.bat 缺 JAVA_HOME 或建了空子目录后以 0 退出
                (out_dir / "sources").mkdir(parents=True, exist_ok=True)
                (out_dir / "resources").mkdir(parents=True, exist_ok=True)
                return _proc(
                    returncode=0,
                    stdout="ERROR: JAVA_HOME is not set and no 'java' command could be found in your PATH.",
                )

            with mock.patch.object(srv, "_find_java", return_value="java"), \
                 mock.patch.object(srv.subprocess, "run", side_effect=fake_run):
                res = srv.seep_apk_decompile(str(apk), output_dir=str(out_dir))

            self.assertTrue(res.startswith("[ERROR"), msg=f"Expected [ERROR..., got: {res}")
            self.assertNotIn("finished", res.lower())
            self.assertFalse(out_dir.exists(), "Empty output_dir should be removed on failure")

    def test_decompile_fails_on_nonzero_exit_even_with_stdout_and_java_files(self):
        with tempfile.TemporaryDirectory() as td:
            apk = Path(td) / "sample.apk"
            apk.write_bytes(b"PK\x03\x04dummy")
            out_dir = Path(td) / "out_src"

            def fake_run(cmd, **kwargs):
                java_file = out_dir / "sources" / "Main.java"
                java_file.parent.mkdir(parents=True, exist_ok=True)
                java_file.write_text("class Main {}", encoding="utf-8")
                return _proc(returncode=1, stdout="INFO - loading", stderr="fatal error")

            with mock.patch.object(srv, "_find_java", return_value="java"), \
                 mock.patch.object(srv.subprocess, "run", side_effect=fake_run):
                res = srv.seep_apk_decompile(str(apk), output_dir=str(out_dir))

            self.assertTrue(res.startswith("[ERROR"), msg=f"Expected [ERROR..., got: {res}")
            self.assertNotIn("finished", res.lower())
            self.assertTrue((out_dir / "sources" / "Main.java").is_file())

    def test_decompile_preserves_preexisting_nonempty_dir_on_failure(self):
        with tempfile.TemporaryDirectory() as td:
            apk = Path(td) / "sample.apk"
            apk.write_bytes(b"PK\x03\x04dummy")
            out_dir = Path(td) / "existing"
            out_dir.mkdir()
            keep = out_dir / "keep.txt"
            keep.write_text("do not delete", encoding="utf-8")

            with mock.patch.object(srv, "_find_java", return_value="java"), \
                 mock.patch.object(
                     srv.subprocess, "run", return_value=_proc(returncode=0, stdout="ERROR - failed")
                 ):
                res = srv.seep_apk_decompile(str(apk), output_dir=str(out_dir))

            self.assertTrue(res.startswith("[ERROR"), msg=f"Expected [ERROR..., got: {res}")
            self.assertTrue(keep.is_file(), "Pre-existing non-empty directory must not be deleted")

    def test_decompile_success_reports_java_count(self):
        with tempfile.TemporaryDirectory() as td:
            apk = Path(td) / "sample.apk"
            apk.write_bytes(b"PK\x03\x04dummy")
            out_dir = Path(td) / "ok_src"

            def fake_run(cmd, **kwargs):
                f = out_dir / "sources" / "com" / "example" / "App.java"
                f.parent.mkdir(parents=True, exist_ok=True)
                f.write_text("class App {}", encoding="utf-8")
                return _proc(returncode=0, stdout="INFO  - done")

            with mock.patch.object(srv, "_find_java", return_value="java"), \
                 mock.patch.object(srv.subprocess, "run", side_effect=fake_run):
                res = srv.seep_apk_decompile(str(apk), output_dir=str(out_dir))

            self.assertTrue(res.startswith("Decompilation finished."), msg=res)
            self.assertIn("Java files: 1", res)

    def test_unpack_fails_on_nonzero_exit_with_stdout_and_cleans_empty_dir(self):
        with tempfile.TemporaryDirectory() as td:
            apk = Path(td) / "sample.apk"
            apk.write_bytes(b"PK\x03\x04dummy")
            out_dir = Path(td) / "out_apktool"

            def fake_run(cmd, **kwargs):
                out_dir.mkdir(parents=True, exist_ok=True)
                return _proc(
                    returncode=1,
                    stdout="I: Using Apktool 2.11.0 on sample.apk with 8 threads",
                    stderr="Exception in thread \"main\" ZipException",
                )

            with mock.patch.object(srv, "_find_java", return_value="java"), \
                 mock.patch.object(srv.subprocess, "run", side_effect=fake_run):
                res = srv.seep_apk_unpack(str(apk), output_dir=str(out_dir))

            self.assertTrue(res.startswith("[ERROR"), msg=f"Expected [ERROR..., got: {res}")
            self.assertNotIn("finished", res.lower())
            self.assertFalse(out_dir.exists(), "Empty output_dir should be removed on failure")

    def test_unpack_fails_when_zero_exit_produces_no_output(self):
        with tempfile.TemporaryDirectory() as td:
            apk = Path(td) / "sample.apk"
            apk.write_bytes(b"PK\x03\x04dummy")
            out_dir = Path(td) / "out_apktool"

            def fake_run(cmd, **kwargs):
                out_dir.mkdir(parents=True, exist_ok=True)
                return _proc(returncode=0, stdout="I: Using Apktool")

            with mock.patch.object(srv, "_find_java", return_value="java"), \
                 mock.patch.object(srv.subprocess, "run", side_effect=fake_run):
                res = srv.seep_apk_unpack(str(apk), output_dir=str(out_dir))

            self.assertTrue(res.startswith("[ERROR"), msg=f"Expected [ERROR..., got: {res}")
            self.assertNotIn("finished", res.lower())
            self.assertFalse(out_dir.exists())

    def test_unpack_preserves_preexisting_nonempty_dir_on_failure(self):
        with tempfile.TemporaryDirectory() as td:
            apk = Path(td) / "sample.apk"
            apk.write_bytes(b"PK\x03\x04dummy")
            out_dir = Path(td) / "existing_unpack"
            out_dir.mkdir()
            keep = out_dir / "keep.txt"
            keep.write_text("keep", encoding="utf-8")

            with mock.patch.object(srv, "_find_java", return_value="java"), \
                 mock.patch.object(
                     srv.subprocess, "run", return_value=_proc(returncode=1, stdout="I: Using Apktool", stderr="boom")
                 ):
                res = srv.seep_apk_unpack(str(apk), output_dir=str(out_dir))

            self.assertTrue(res.startswith("[ERROR"), msg=f"Expected [ERROR..., got: {res}")
            self.assertTrue(keep.is_file(), "Pre-existing non-empty directory must not be deleted")

    def test_unpack_success_reports_smali_count_and_supports_no_src(self):
        with tempfile.TemporaryDirectory() as td:
            apk = Path(td) / "sample.apk"
            apk.write_bytes(b"PK\x03\x04dummy")
            out_dir = Path(td) / "ok_apktool"

            def fake_run(cmd, **kwargs):
                target_dir = Path(cmd[cmd.index("-o") + 1])
                target_dir.mkdir(parents=True, exist_ok=True)
                (target_dir / "AndroidManifest.xml").write_text("<manifest/>", encoding="utf-8")
                if "-s" not in cmd:
                    s = target_dir / "smali" / "Main.smali"
                    s.parent.mkdir(parents=True, exist_ok=True)
                    s.write_text(".class LMain;", encoding="utf-8")
                return _proc(returncode=0, stdout="I: Copying assets and libs...")

            with mock.patch.object(srv, "_find_java", return_value="java"), \
                 mock.patch.object(srv.subprocess, "run", side_effect=fake_run):
                res = srv.seep_apk_unpack(str(apk), output_dir=str(out_dir), no_src=False)
                self.assertTrue(res.startswith("Apktool unpack finished."), msg=res)
                self.assertIn("Smali files: 1", res)

            out_no_src = Path(td) / "ok_apktool_nosrc"
            with mock.patch.object(srv, "_find_java", return_value="java"), \
                 mock.patch.object(srv.subprocess, "run", side_effect=fake_run):
                res2 = srv.seep_apk_unpack(str(apk), output_dir=str(out_no_src), no_src=True)
                self.assertTrue(res2.startswith("Apktool unpack finished."), msg=res2)
                self.assertIn("Smali files: 0", res2)

    def test_real_jadx_and_apktool_on_invalid_apk(self):
        if not os.path.isfile(srv.JADX_BAT) or not os.path.isfile(srv.APKTOOL_JAR) or not srv._find_java():
            self.skipTest("Bundled jadx/apktool or java not available")

        with tempfile.TemporaryDirectory() as td:
            bad_apk = Path(td) / "invalid.apk"
            bad_apk.write_bytes(b"not-a-valid-apk")

            jadx_out = Path(td) / "jadx_fail"
            res_jadx = srv.seep_apk_decompile(str(bad_apk), output_dir=str(jadx_out))
            self.assertTrue(res_jadx.startswith("[ERROR"), msg=res_jadx)
            self.assertNotIn("finished", res_jadx.lower())
            self.assertFalse(jadx_out.exists(), "Real jadx failure should not leave empty directory")

            apktool_out = Path(td) / "apktool_fail"
            res_apktool = srv.seep_apk_unpack(str(bad_apk), output_dir=str(apktool_out))
            self.assertTrue(res_apktool.startswith("[ERROR"), msg=res_apktool)
            self.assertNotIn("finished", res_apktool.lower())
            self.assertFalse(apktool_out.exists(), "Real apktool failure should not leave empty directory")

    def test_decompile_propagates_java_home_when_env_missing(self):
        with tempfile.TemporaryDirectory() as td:
            jdk_bin = Path(td) / "jdk" / "bin"
            jdk_bin.mkdir(parents=True)
            fake_java = jdk_bin / ("java.exe" if sys.platform == "win32" else "java")
            fake_java.write_text("", encoding="utf-8")

            apk = Path(td) / "sample.apk"
            apk.write_bytes(b"PK\x03\x04dummy")
            out_dir = Path(td) / "out_src"
            captured = {}

            def fake_run(cmd, **kwargs):
                captured["env"] = kwargs.get("env")
                f = out_dir / "sources" / "A.java"
                f.parent.mkdir(parents=True, exist_ok=True)
                f.write_text("class A {}", encoding="utf-8")
                return _proc(returncode=0, stdout="ok")

            env_without_java_home = {k: v for k, v in os.environ.items() if k.upper() != "JAVA_HOME"}
            with mock.patch.dict(os.environ, env_without_java_home, clear=True), \
                 mock.patch.object(srv, "_find_java", return_value=str(fake_java)), \
                 mock.patch.object(srv.subprocess, "run", side_effect=fake_run):
                res = srv.seep_apk_decompile(str(apk), output_dir=str(out_dir))

            self.assertTrue(res.startswith("Decompilation finished."), msg=res)
            self.assertIsNotNone(captured["env"])
            self.assertEqual(Path(captured["env"]["JAVA_HOME"]).resolve(), (Path(td) / "jdk").resolve())


class SiblingAndroidWrappersTests(unittest.TestCase):
    def test_apkid_scan_reports_error_on_nonzero_exit_with_stdout(self):
        with tempfile.TemporaryDirectory() as td:
            apk = Path(td) / "sample.apk"
            apk.write_bytes(b"PK\x03\x04dummy")
            with mock.patch.object(srv, "_resolve_android_tool", return_value="apkid"), \
                 mock.patch.object(srv.subprocess, "run", return_value=_proc(returncode=2, stdout="APKiD failed")):
                res = srv.seep_apkid_scan(str(apk))
            self.assertTrue(res.startswith("[ERROR"), msg=res)

    def test_aotopsy_signal_failure_cleans_empty_dir_and_returns_error(self):
        with tempfile.TemporaryDirectory() as td:
            so = Path(td) / "libapp.so"
            so.write_bytes(b"\x7fELF")
            expected_out_dir = Path(td) / "libapp.aotopsy"

            def fake_run(cmd, **kwargs):
                (expected_out_dir / "signal").mkdir(parents=True, exist_ok=True)
                return _proc(returncode=1, stdout="aotopsy running...", stderr="unsupported snapshot")

            with mock.patch.object(srv, "_resolve_android_tool", return_value="aotopsy"), \
                 mock.patch.object(srv.subprocess, "run", side_effect=fake_run):
                res = srv.seep_aotopsy(str(so), action="signal")

            self.assertTrue(res.startswith("[ERROR"), msg=res)
            self.assertNotIn("[产物]", res)
            self.assertFalse(expected_out_dir.exists())

    def test_aotopsy_invalid_action_does_not_create_empty_dir(self):
        with tempfile.TemporaryDirectory() as td:
            so = Path(td) / "libapp.so"
            so.write_bytes(b"\x7fELF")
            expected_out_dir = Path(td) / "libapp.aotopsy"

            with mock.patch.object(srv, "_resolve_android_tool", return_value="aotopsy"):
                res = srv.seep_aotopsy(str(so), action="bogus")

            self.assertTrue(res.startswith("[ERROR"), msg=res)
            self.assertFalse(expected_out_dir.exists())

    def test_run_cmd_preserves_nonzero_stdout_for_existing_callers(self):
        # pe_diff / aob_scan intentionally return exit code 1 with normal stdout
        with mock.patch.object(
            srv.subprocess, "run", return_value=_proc(returncode=1, stdout="DIFFERENCE FOUND")
        ):
            res = srv._run_cmd(["dummy"])
        self.assertEqual(res, "DIFFERENCE FOUND")


if __name__ == "__main__":
    unittest.main()
