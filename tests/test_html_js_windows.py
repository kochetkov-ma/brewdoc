"""Verify Windows job ownership with a child blocked on a private pipe."""

import platform
import sys
from contextlib import ExitStack
from functools import partial

import pytest


_CHILD = """
import sys
from multiprocessing.connection import PipeConnection
from brewdoc._urljs.windows import check_job

with PipeConnection(int(sys.argv[1])) as pipe:
    pipe.poll(15) or sys.exit(2)
    token = pipe.recv_bytes(16)
    check_job(256 * 1048576)
    pipe.send_bytes(token)
    pipe.poll(30)
    sys.exit(3)
"""


@pytest.mark.skipif(sys.platform != "win32" or platform.machine().lower() != "amd64", reason="Windows x64 jobs")
@pytest.mark.parametrize("operation,expected", [("close", 0), ("cancel", 0x42524443)])
def test_job_stops_a_blocked_worker_before_pipe_cleanup(operation, expected):
    import _winapi
    from brewdoc._urljs import windows

    # GIVEN a child that verifies the job limits and then waits on the still-open pipe
    def command(handle):
        return [sys.executable, "-I", "-c", _CHILD, str(handle)]

    with ExitStack() as cleanup, ExitStack() as owner:
        child, pipe, job = windows.start_worker(command, 256 * 1048576)
        cleanup.callback(child.wait, timeout=5)
        cleanup.callback(child.kill)
        cleanup.callback(pipe.close)
        owner.callback(_winapi.CloseHandle, job)
        pipe.send_bytes(b"ready")
        assert pipe.poll(10) is True, "The child must acknowledge its job before cancellation."
        assert (pipe.recv_bytes(16), _winapi.WaitForSingleObject(child._handle, 0)) == (
            b"ready", _winapi.WAIT_TIMEOUT,
        ), "The assigned worker must be running at the ownership boundary."
        # WHEN the last job handle closes or the owner explicitly cancels it
        {"close": owner.close, "cancel": partial(windows.terminate, job)}[operation]()
        # THEN both stop the worker, and only explicit cancellation promises a specific exit code
        status = _winapi.WaitForSingleObject(child._handle, 5000)
        assert (status, {"close": status, "cancel": child.poll()}[operation]) == (
            _winapi.WAIT_OBJECT_0, expected,
        ), "The job must signal child exit before cleanup can unblock the pipe."
