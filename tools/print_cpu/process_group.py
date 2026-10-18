"""Bound CPU tools and their descendants in one private POSIX process group."""
import math
import os
import signal
import subprocess


def _stop_group(process):
    # The group was created only for this process; never signal the caller group.
    try:
        os.killpg(process.pid, signal.SIGTERM)
    except ProcessLookupError:
        return
    try:
        process.wait(timeout=3)
    except subprocess.TimeoutExpired:
        pass
    # A wrapper can exit before its descendants. Kill the remaining group too.
    try:
        os.killpg(process.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass
    process.wait(timeout=3)


def run_bounded(command, *, timeout, stdout=None, stderr=None, capture_output=False, text=False):
    if not isinstance(timeout, (int, float)) or not math.isfinite(timeout) or not .05 <= timeout <= 3600:
        raise ValueError('INVALID_PROCESS_TIMEOUT')
    if capture_output:
        if stdout is not None or stderr is not None:
            raise ValueError('CONFLICTING_PROCESS_OUTPUT')
        stdout, stderr = subprocess.PIPE, subprocess.PIPE
    process = subprocess.Popen(command, stdout=stdout, stderr=stderr, text=text, start_new_session=True)
    try:
        out, err = process.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        _stop_group(process)
        out, err = process.communicate(timeout=3)
        raise subprocess.TimeoutExpired(command, timeout, output=out, stderr=err) from None
    finally:
        _stop_group(process)
    return subprocess.CompletedProcess(command, process.returncode, out, err)
