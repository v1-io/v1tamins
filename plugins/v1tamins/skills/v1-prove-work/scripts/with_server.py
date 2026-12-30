#!/usr/bin/env python3
"""
Start one or more servers, wait for them to be ready, run a command, then clean up.

Requires POSIX process groups (macOS/Linux). Keep server children in the
foreground group. Readiness checks only TCP. Occupied ports are rejected.
A listener that survives cleanup is reported without signaling it by port.

Usage:
    # Single server
    python scripts/with_server.py --server "npm run dev" --port 5173 -- python interact.py <run-dir>
    python scripts/with_server.py --server "npm start" --port 3000 -- python test.py

    # Multiple servers
    python scripts/with_server.py \
      --server "cd backend && python server.py" --port 3000 \
      --server "cd frontend && npm run dev" --port 5173 \
      -- python test.py
"""

import subprocess
import socket
import time
import sys
import argparse
import os
import signal
import threading


def report(message, *, file=None):
    """A closed output pipe must never prevent group cleanup."""
    try:
        print(message, file=file, flush=True)
    except OSError:
        pass


def drain_startup_output(stream, tail):
    # Always drain so a chatty server cannot fill a pipe. Keep only the last
    # 4 KiB for startup failures, even if the recording runs for hours.
    with stream:
        while chunk := stream.read(4096):
            tail[:] = (tail + chunk)[-4096:]


def port_is_open(port):
    """Check only TCP availability; callers must verify application readiness."""
    try:
        with socket.create_connection(("localhost", port), timeout=0.2):
            return True
    except OSError:
        return False


def wait_for_server(process, port, timeout, check_interrupted):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        check_interrupted()
        status = process.poll()
        if status is not None:
            raise RuntimeError(f"Server command exited with status {status} before port {port} was ready")
        if port_is_open(port) and process.poll() is None:
            return
        time.sleep(0.1)
    raise RuntimeError(f"Server failed to start on port {port} within {timeout}s")


def signal_process_group(pgid, signum):
    """Signal an owned group; tolerate a denial only once it is gone."""
    try:
        os.killpg(pgid, signum)
    except ProcessLookupError:
        pass
    except PermissionError:
        # macOS can return EPERM while a group contains only exiting/zombie
        # members. Event-driven waits expose this brief state. Do not equate
        # EPERM with successful cleanup: require ESRCH within a bounded grace.
        deadline = time.monotonic() + 1
        while True:
            try:
                os.killpg(pgid, 0)
            except ProcessLookupError:
                return
            except PermissionError:
                pass
            if time.monotonic() >= deadline:
                raise
            time.sleep(0.01)


def stop_process_group(process):
    """Stop the command's entire group, including children of a shell wrapper."""
    signal_process_group(process.pid, signal.SIGTERM)
    try:
        process.wait(timeout=5)
    except subprocess.TimeoutExpired:
        pass
    finally:
        # The shell may have exited while a descendant is still running.
        signal_process_group(process.pid, signal.SIGKILL)
        process.wait()


def main():
    parser = argparse.ArgumentParser(description="Run command with one or more servers")
    parser.add_argument(
        "--server",
        action="append",
        dest="servers",
        required=True,
        help="Server command (can be repeated)",
    )
    parser.add_argument(
        "--port",
        action="append",
        dest="ports",
        type=int,
        required=True,
        help="Port for each server (must match --server count)",
    )
    parser.add_argument(
        "--timeout",
        type=int,
        default=30,
        help="Timeout in seconds per server (default: 30)",
    )
    parser.add_argument(
        "command", nargs=argparse.REMAINDER, help="Command to run after server(s) ready"
    )

    args = parser.parse_args()

    if os.name != "posix":
        parser.error("Server descendant cleanup requires POSIX process groups (macOS/Linux)")
    if args.timeout <= 0:
        parser.error("--timeout must be positive")
    if any(port < 1 or port > 65535 for port in args.ports):
        parser.error("--port must be between 1 and 65535")

    # Remove the '--' separator if present
    if args.command and args.command[0] == "--":
        args.command = args.command[1:]

    if not args.command:
        report("Error: No command specified to run")
        sys.exit(1)

    # Parse server configurations
    if len(args.servers) != len(args.ports):
        report("Error: Number of --server and --port arguments must match")
        sys.exit(1)

    servers = []
    for cmd, port in zip(args.servers, args.ports):
        servers.append({"cmd": cmd, "port": port})

    server_processes = []
    command_process = None
    interrupted_signal = None

    def handle_signal(signum, frame):
        nonlocal interrupted_signal
        # Defer interruption until a launched process is recorded for cleanup.
        if interrupted_signal is None:
            interrupted_signal = signum

    def check_interrupted():
        if interrupted_signal is not None:
            raise KeyboardInterrupt

    previous_handlers = {}
    for signum in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
        previous_handlers[signum] = signal.signal(signum, handle_signal)

    exit_status = 1

    try:
        # Start all servers
        for i, server in enumerate(servers):
            check_interrupted()
            if port_is_open(server["port"]):
                raise RuntimeError(f"Port {server['port']} already has a listener; server was not launched")
            report(f"Starting server {i+1}/{len(servers)} on port {server['port']}")

            # Use shell=True to support commands with cd and &&.
            process = subprocess.Popen(
                server["cmd"],
                shell=True,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                bufsize=0,
                start_new_session=True,
            )
            server_processes.append(process)
            tail = bytearray()
            reader = threading.Thread(
                target=drain_startup_output, args=(process.stdout, tail), daemon=True
            )
            reader.start()
            report(f"Waiting for server on port {server['port']}...")
            try:
                wait_for_server(process, server["port"], args.timeout, check_interrupted)
            except RuntimeError:
                # A detached child may still have the write end open.
                reader.join(timeout=0.2)
                if tail:
                    report(bytes(tail).decode(errors="replace").rstrip(), file=sys.stderr)
                raise

            report(f"Server ready on port {server['port']}")

        report(f"\nAll {len(servers)} server(s) ready")

        # Run the command
        check_interrupted()
        report("Running the requested command...")
        command_process = subprocess.Popen(args.command, start_new_session=True)
        while True:
            check_interrupted()
            try:
                exit_status = command_process.wait(timeout=0.1)
                break
            except subprocess.TimeoutExpired:
                pass

    except (OSError, RuntimeError) as error:
        report(f"Error: {error}", file=sys.stderr)
    except KeyboardInterrupt:
        exit_status = 130

    finally:
        cleanup_error = None
        try:
            report(f"\nStopping {len(server_processes)} server(s)...")
            for process in [command_process, *reversed(server_processes)]:
                if process is None:
                    continue
                try:
                    stop_process_group(process)
                    report(f"Process group {process.pid} stopped")
                except OSError as error:
                    report(f"Error stopping process group {process.pid}: {error}", file=sys.stderr)
                    if cleanup_error is None:
                        cleanup_error = error
            # A supervisor can start a listener in a separate process group.
            # Only signal owned groups. A port alone never proves ownership.
            for port in args.ports[:len(server_processes)]:
                deadline = time.monotonic() + 1
                while port_is_open(port):
                    if time.monotonic() >= deadline:
                        report(
                            f"Error: port {port} still accepts connections after cleanup. "
                            "Check the server supervisor for detached children.",
                            file=sys.stderr,
                        )
                        exit_status = exit_status or 1
                        break
                    time.sleep(0.05)
        finally:
            for signum, handler in previous_handlers.items():
                signal.signal(signum, handler)
        if cleanup_error is not None:
            raise cleanup_error

    return 128 + interrupted_signal if interrupted_signal is not None else exit_status


if __name__ == "__main__":
    sys.exit(main())
