#!/usr/bin/env python3
"""Offline regression checks for video conversion and research reports."""

from contextlib import redirect_stderr, redirect_stdout
import importlib.util
import io
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import venv
from unittest.mock import patch

sys.dont_write_bytecode = True

ROOT = Path(__file__).resolve().parents[1]


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


VIDEO = load("video_to_gif", "plugins/v1tamins/skills/v1-prove-work/scripts/video_to_gif.py")
RESEARCH = load("validate_report", "plugins/v1tamins/skills/v1-deep-research/scripts/validate_report.py")


class DependencyTests(unittest.TestCase):
    def test_video_input_and_missing_dependencies_fail_without_installing(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            isolated = root / "venv"
            venv.EnvBuilder(with_pip=False, symlinks=True).create(isolated)
            source = root / "source.webm"
            source.write_bytes(b"synthetic input")
            before = set(isolated.rglob("*"))
            for input_path, error in ((root / "missing.webm", "No .webm file found"),
                                      (source, "Missing dependencies")):
                with self.subTest(input_path=input_path.name):
                    result = subprocess.run(
                        [str(isolated / "bin" / "python"), VIDEO.__file__,
                         "--input", str(input_path), "--output", str(root / "output" / "demo.gif"),
                         "--upload", "--repo", "example/example"],
                        env={"PATH": os.defpath, "HOME": directory,
                             "PYTHONNOUSERSITE": "1", "PYTHONDONTWRITEBYTECODE": "1"},
                        capture_output=True, text=True,
                    )
                    self.assertNotEqual(result.returncode, 0)
                    self.assertIn(error, result.stderr)
                    self.assertNotIn("Installing:", result.stdout)
                    self.assertFalse((root / "output").exists())
                    self.assertFalse((root / ".cache").exists())
                    self.assertFalse((root / ".config").exists())
                    self.assertEqual(set(isolated.rglob("*")), before)


class ResearchTests(unittest.TestCase):
    def test_bibliography_entries_do_not_count_as_body_citations(self):
        issues = RESEARCH._check_citations(
            "## Findings\nSupported [1].\n## Bibliography\n"
            "[1] https://example.com/used\n[2] https://example.com/unused\n"
        )
        self.assertTrue(any("[2] never cited" in issue for issue in issues))
        self.assertEqual(RESEARCH._check_citations(
            "## Findings\nSupported [1].\n## Bibliography\n[1] https://example.com/used\n"
        ), [])


def quiet(call, *args, **kwargs):
    """Run a converter entry point without its progress and error output."""
    with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
        return call(*args, **kwargs)


class VideoTests(unittest.TestCase):
    def test_frame_delay_matches_kept_frame_rate(self):
        # 25fps source at default 10fps keeps every 2nd frame: 12.5fps, so 80ms per frame.
        self.assertEqual(VIDEO.frame_timing(25, 10), (2, 80))
        self.assertEqual(VIDEO.frame_timing(30, 10), (3, 100))
        # Requests faster than the GIF floor skip more frames instead of using clamped delays.
        self.assertEqual(VIDEO.frame_timing(25, 60), (1, 40))
        self.assertEqual(VIDEO.frame_timing(60, 60), (2, 33))
        for src in (24, 25, 30, 60, 120):
            for fps in (1, 5, 10, 30, 60, 100):
                skip, duration = VIDEO.frame_timing(src, fps)
                self.assertGreaterEqual(duration, VIDEO.MIN_FRAME_MS)
                self.assertAlmostEqual(duration, 1000 * skip / src, delta=0.5)

    def test_requested_settings_reach_conversion(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "demo.gif"

            def save(frames, path, **kwargs):
                path.write_bytes(b"gif")

            with patch.object(VIDEO, "check_gifsicle", return_value=False), \
                 patch.object(VIDEO, "decode_webm", return_value=([object()], 80)) as decode, \
                 patch.object(VIDEO, "save_gif", side_effect=save) as encode:
                quiet(VIDEO.enforce_size_limit, Path("input.webm"), output, 1024, fps=5, max_width=320, colors=32)
            decode.assert_called_once_with(Path("input.webm"), target_fps=5, max_width=320)
            self.assertEqual(encode.call_args.kwargs, {"duration_ms": 80, "colors": 32})
            self.assertEqual(output.read_bytes(), b"gif")

    def test_reductions_never_increase_requested_quality(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "demo.gif"

            def save(frames, path, **kwargs):
                path.write_bytes(b"too large")

            with patch.object(VIDEO, "check_gifsicle", return_value=False), \
                 patch.object(VIDEO, "decode_webm", return_value=([object()] * 100, 200)) as decode, \
                 patch.object(VIDEO, "save_gif", side_effect=save) as encode:
                with self.assertRaises(SystemExit):
                    quiet(VIDEO.enforce_size_limit, Path("input.webm"), output, 1, fps=5, max_width=320, colors=32)
            self.assertEqual(decode.call_count, 1)
            self.assertTrue(all(c.kwargs == {"target_fps": 5, "max_width": 320} for c in decode.call_args_list))
            self.assertEqual(len(encode.call_args.args[0]), 100)

    def test_cli_passes_settings_and_rejects_invalid_input_before_dependencies(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "input.webm"
            source.write_bytes(b"fixture")
            argv = ["video_to_gif.py", "--input", str(source), "--output", str(Path(directory) / "out.gif"),
                    "--fps", "5", "--max-width", "320", "--colors", "32"]
            with patch.object(VIDEO.sys, "argv", argv), patch.object(VIDEO, "ensure_dependencies"), \
                 patch.object(VIDEO, "check_gifsicle", return_value=True), \
                 patch.object(VIDEO, "OUTPUT_DIR", Path(directory)), \
                 patch.object(VIDEO, "enforce_size_limit") as convert:
                quiet(VIDEO.main)
            self.assertEqual(convert.call_args.args[3:], (5, 320, 32))
            with patch.object(VIDEO.sys, "argv", argv + ["--fps", "0"]), \
                 patch.object(VIDEO, "ensure_dependencies") as dependencies:
                with self.assertRaises(SystemExit) as caught:
                    quiet(VIDEO.main)
            self.assertEqual(caught.exception.code, 2)
            dependencies.assert_not_called()


if __name__ == "__main__":
    unittest.main()
