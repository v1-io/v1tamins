#!/usr/bin/env python3
"""Offline checks of server startup, command status, and descendant cleanup."""

import os
import importlib.util
import io
from pathlib import Path
import shlex
import signal
import socket
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch, call, Mock


ROOT = Path(__file__).resolve().parents[1]
HELPER = ROOT / "plugins/v1tamins/skills/v1-prove-work/scripts/with_server.py"
sys.dont_write_bytecode = True
SPEC = importlib.util.spec_from_file_location("with_server", HELPER)
helper = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(helper)


@unittest.skipUnless(os.name == "posix", "server process groups require POSIX")
class GroupSignalTests(unittest.TestCase):
    def test_cleanup_failure_does_not_skip_other_owned_groups(self):
        first, second, command = Mock(pid=12345), Mock(pid=12346), Mock(pid=12347)
        first.stdout, second.stdout = io.BytesIO(), io.BytesIO()
        command.wait.return_value = 0
        denied = PermissionError("owned group still denied")
        signals = (signal.SIGINT, signal.SIGTERM, signal.SIGHUP)
        handlers = {sig: signal.getsignal(sig) for sig in signals}
        with patch.object(sys, "argv", [str(HELPER), "--server", "first", "--port", "1234",
                                      "--server", "second", "--port", "2345", "--", "command"]), \
                patch.object(helper, "port_is_open", return_value=False), \
                patch.object(helper, "wait_for_server"), \
                patch.object(helper.subprocess, "Popen", side_effect=[first, second, command]), \
                patch.object(helper, "stop_process_group", side_effect=[denied, None, None]) as stop:
            with self.assertRaises(PermissionError) as caught:
                helper.main()
            self.assertIs(caught.exception, denied)
            self.assertEqual(stop.call_args_list, [call(command), call(second), call(first)])
        self.assertEqual({sig: signal.getsignal(sig) for sig in signals}, handlers)

    def test_denied_signal_succeeds_only_after_group_disappears(self):
        for signum in (signal.SIGTERM, signal.SIGKILL):
            with self.subTest(signum=signum), \
                    patch.object(helper.os, "killpg", side_effect=[PermissionError(), PermissionError(), ProcessLookupError()]) as kill, \
                    patch.object(helper.time, "sleep"):
                helper.signal_process_group(12345, signum)
                self.assertEqual(kill.call_args_list, [call(12345, signum), call(12345, 0), call(12345, 0)])

    def test_persistent_permission_failure_is_not_hidden(self):
        denied = PermissionError("still denied")
        with patch.object(helper.os, "killpg", side_effect=denied), \
                patch.object(helper.time, "monotonic", side_effect=[0, 2]), \
                patch.object(helper.time, "sleep") as sleep:
            with self.assertRaises(PermissionError) as caught:
                helper.signal_process_group(12345, signal.SIGKILL)
            self.assertIs(caught.exception, denied)
            sleep.assert_not_called()

    def test_present_group_after_denied_signal_is_not_clean(self):
        denied = PermissionError("signal denied")
        with patch.object(helper.os, "killpg", side_effect=[denied, None]), \
                patch.object(helper.time, "monotonic", side_effect=[0, 2]):
            with self.assertRaises(PermissionError) as caught:
                helper.signal_process_group(12345, signal.SIGKILL)
            self.assertIs(caught.exception, denied)


@unittest.skipUnless(os.name == "posix", "server process groups require POSIX")
class ServerTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.directory = Path(self.temporary.name)
        self.server_script = self.directory / "server.py"
        self.server_script.write_text(
            "import os, pathlib, socket, sys, time\n"
            "pathlib.Path(sys.argv[2]).write_text(str(os.getpid()))\n"
            "listener = socket.socket()\n"
            "listener.bind(('127.0.0.1', int(sys.argv[1])))\n"
            "listener.listen()\n"
            "while True: time.sleep(1)\n"
        )
        self.command_marker = self.directory / "command-ran"

    def tearDown(self):
        # A failed cleanup assertion must not leave the deliberately nested fixture alive.
        for pidfile in self.directory.glob("*.pid"):
            try:
                os.kill(int(pidfile.read_text()), signal.SIGKILL)
            except ProcessLookupError:
                pass
        self.temporary.cleanup()

    def free_port(self):
        with socket.socket() as listener:
            listener.bind(("127.0.0.1", 0))
            return listener.getsockname()[1]

    def server_command(self, port, name="server"):
        argv = [sys.executable, str(self.server_script), str(port), str(self.directory / f"{name}.pid")]
        # Force an actual shell parent, like an npm wrapper, instead of shell exec optimization.
        return f"{shlex.join(argv)} & wait"

    def command(self, status=0):
        return [sys.executable, "-c", f"from pathlib import Path; Path({str(self.command_marker)!r}).touch(); raise SystemExit({status})"]

    def run_helper(self, servers, command=None, timeout=2):
        argv = [sys.executable, str(HELPER), "--timeout", str(timeout)]
        for server, port in servers:
            argv.extend(["--server", server, "--port", str(port)])
        argv.extend(["--", *(command or self.command())])
        return subprocess.run(argv, capture_output=True, text=True, timeout=15, stdin=subprocess.DEVNULL)

    def assert_port_closed(self, port):
        deadline = time.monotonic() + 2
        while time.monotonic() < deadline:
            with socket.socket() as connection:
                if connection.connect_ex(("127.0.0.1", port)) != 0:
                    return
            time.sleep(0.05)
        self.fail(f"server descendant still accepts connections on {port}")

    def assert_process_stopped(self, pid):
        deadline = time.monotonic() + 2
        while time.monotonic() < deadline:
            result = subprocess.run(["ps", "-p", str(pid), "-o", "stat="], capture_output=True, text=True)
            if not result.stdout.strip() or result.stdout.strip().startswith("Z"):
                return
            time.sleep(0.05)
        self.fail(f"owned process {pid} is still running")

    def check_cancellation(self, signum, process_group):
        command_script = self.directory / "long-command.py"
        command_pid = self.directory / "command.pid"
        child_pid = self.directory / "command-child.pid"
        child_code = ("import os, pathlib, time; "
                      f"pathlib.Path({str(child_pid)!r}).write_text(str(os.getpid())); time.sleep(60)")
        command_script.write_text(
            "import os, pathlib, subprocess, sys, time\n"
            f"pathlib.Path({str(command_pid)!r}).write_text(str(os.getpid()))\n"
            f"subprocess.Popen([sys.executable, '-c', {child_code!r}])\n"
            f"pathlib.Path({str(self.command_marker)!r}).touch()\n"
            "time.sleep(60)\n"
        )
        port = self.free_port()
        argv = [sys.executable, str(HELPER), "--server", self.server_command(port),
                "--port", str(port), "--", sys.executable, str(command_script)]
        unrelated_listener = socket.socket()
        unrelated_listener.bind(("127.0.0.1", 0))
        unrelated_listener.listen()
        wrapper = subprocess.Popen(argv, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                   text=True, stdin=subprocess.DEVNULL, start_new_session=True)
        try:
            deadline = time.monotonic() + 5
            while not (self.command_marker.exists() and child_pid.exists()):
                if wrapper.poll() is not None or time.monotonic() >= deadline:
                    self.fail("test command did not start before cancellation")
                time.sleep(0.02)
            owned_pids = [int(path.read_text()) for path in
                          (self.directory / "server.pid", command_pid, child_pid)]
            if process_group:
                os.killpg(wrapper.pid, signum)
            else:
                wrapper.send_signal(signum)
            wrapper.wait(timeout=8)
            self.assert_port_closed(port)
            for pid in owned_pids:
                self.assert_process_stopped(pid)
            self.assertEqual(wrapper.returncode, 128 + signum, wrapper.communicate(timeout=5))
            with socket.create_connection(unrelated_listener.getsockname(), timeout=1):
                pass
        finally:
            unrelated_listener.close()
            if wrapper.poll() is None:
                os.killpg(wrapper.pid, signal.SIGKILL)
                wrapper.wait()
            # Also clean the old implementation's escaped fixture processes on red.
            for pidfile in self.directory.glob("*.pid"):
                try:
                    os.kill(int(pidfile.read_text()), signal.SIGKILL)
                except ProcessLookupError:
                    pass
            wrapper.communicate(timeout=5)

    def test_sigterm_to_wrapper_group_stops_owned_processes(self):
        self.check_cancellation(signal.SIGTERM, process_group=True)

    def test_sighup_to_wrapper_group_stops_owned_processes(self):
        self.check_cancellation(signal.SIGHUP, process_group=True)

    def test_sigterm_to_wrapper_alone_stops_owned_processes(self):
        self.check_cancellation(signal.SIGTERM, process_group=False)

    def test_sighup_to_wrapper_alone_stops_owned_processes(self):
        self.check_cancellation(signal.SIGHUP, process_group=False)

    def test_sigint_to_wrapper_group_stops_owned_processes(self):
        self.check_cancellation(signal.SIGINT, process_group=True)

    def test_sigint_to_wrapper_alone_stops_owned_processes(self):
        self.check_cancellation(signal.SIGINT, process_group=False)

    def test_command_status_is_preserved_and_shell_descendants_are_stopped(self):
        port = self.free_port()
        result = self.run_helper([(self.server_command(port), port)], self.command(23))
        self.assertEqual(result.returncode, 23, result.stderr)
        self.assertTrue(self.command_marker.exists())
        self.assert_port_closed(port)

    def test_term_ignoring_server_child_is_force_stopped(self):
        self.server_script.write_text(
            self.server_script.read_text().replace(
                "import os,", "import signal; signal.signal(signal.SIGTERM, signal.SIG_IGN)\nimport os,", 1))
        port = self.free_port()
        result = self.run_helper([(self.server_command(port), port)], self.command(23))
        self.assertEqual(result.returncode, 23, result.stderr)
        self.assert_port_closed(port)
        self.assert_process_stopped(int((self.directory / "server.pid").read_text()))

    def test_existing_listener_is_rejected_before_launch_or_test_command(self):
        with socket.socket() as listener:
            listener.bind(("127.0.0.1", 0))
            listener.listen()
            port = listener.getsockname()[1]
            result = self.run_helper([(self.server_command(port), port)])
            self.assertNotEqual(result.returncode, 0)
            self.assertFalse(self.command_marker.exists())
            self.assertFalse((self.directory / "server.pid").exists())
            # The helper must leave the pre-existing listener alone.
            with socket.create_connection(("127.0.0.1", port), timeout=1):
                pass

    def test_closed_status_pipe_does_not_interrupt_cleanup(self):
        port = self.free_port()
        # Abandon the status stream only after the server is listening.
        release = self.directory / "release"
        command = [sys.executable, "-c",
                   "import pathlib, sys, time\n"
                   "pathlib.Path(sys.argv[1]).touch()\n"
                   "for _ in range(100):\n"
                   "    if pathlib.Path(sys.argv[2]).exists(): break\n"
                   "    time.sleep(.02)", str(self.command_marker), str(release)]
        argv = [sys.executable, "-u", str(HELPER), "--server", self.server_command(port),
                "--port", str(port), "--timeout", "3", "--", *command]
        with subprocess.Popen(argv, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                              stdin=subprocess.DEVNULL) as wrapper:
            try:
                deadline = time.monotonic() + 5
                while not self.command_marker.exists() and time.monotonic() < deadline:
                    time.sleep(.01)
                self.assertTrue(self.command_marker.exists())
                wrapper.stdout.close()
                release.touch()
                self.assertEqual(wrapper.wait(timeout=8), 0, wrapper.stderr.read())
            finally:
                release.touch()
                if wrapper.poll() is None:
                    wrapper.kill()
        self.assert_port_closed(port)

    def test_detached_listener_is_reported_without_killing_by_port(self):
        port = self.free_port()
        pidfile = self.directory / "detached.pid"
        launch = (
            "import subprocess, sys; "
            "subprocess.Popen(sys.argv[1:], start_new_session=True, "
            "stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).wait()"
        )
        server = shlex.join([sys.executable, "-c", launch, sys.executable,
                             str(self.server_script), str(port), str(pidfile)])
        result = self.run_helper([(server, port)])
        self.assertTrue(self.command_marker.exists())
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(f"port {port}", result.stderr)
        self.assertIn("still", result.stderr)
        # A different owner could have rebound this port. tearDown owns our fixture.
        with socket.create_connection(("127.0.0.1", port), timeout=1):
            pass

    def test_failed_start_exits_promptly_without_running_test_command(self):
        port = self.free_port()
        started = time.monotonic()
        result = self.run_helper([("echo 'missing example setting' >&2; exit 7", port)], timeout=4)
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(self.command_marker.exists())
        self.assertLess(time.monotonic() - started, 2)
        self.assertIn("7", result.stderr)
        self.assertIn("missing example setting", result.stderr)

    def test_chatty_failed_start_shows_only_the_diagnostic_tail(self):
        server = shlex.join([sys.executable, "-c",
                             "print('start-marker' + 'x' * 200000 + 'end-marker'); raise SystemExit(9)"])
        result = self.run_helper([(server, self.free_port())])
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("end-marker", result.stderr)
        self.assertNotIn("start-marker", result.stderr + result.stdout)
        self.assertLess(len(result.stderr), 4300)

    def test_later_failed_start_cleans_up_an_already_started_server(self):
        first, second = self.free_port(), self.free_port()
        result = self.run_helper([(self.server_command(first), first), ("exit 9", second)])
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(self.command_marker.exists())
        self.assert_port_closed(first)


if __name__ == "__main__":
    unittest.main()
