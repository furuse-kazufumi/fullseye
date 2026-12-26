"""The helper process of the video window loads native libraries while it waits for the next request (2026-12-27).

On Windows a DLL that looks at the standard input while a thread reads it waits until something arrives there:
the first processing of a video did not answer until the next request came.
"""
import json
import os
import subprocess
import sys
import threading

import pytest

import fullseye_view_video_work as work


@pytest.mark.parametrize("steps", [[["gaussian", 0.3, 0.5]], [["nosuch_op_x", 0.5, 0.5]]])
def test_the_first_processing_answers_without_another_request(steps):
    """A new helper, one request, nothing after it: it answers by itself."""
    helper, answers = work.Remote(), []

    def ask():
        try:
            answers.append(helper.ask({"do": "warm", "steps": steps}))
        except (ValueError, work.HostGone) as exc:
            answers.append(exc)
    thread = threading.Thread(target=ask, daemon=True)
    thread.start()
    try:
        thread.join(45)
        assert not thread.is_alive(), "no answer: the helper waits for its standard input"
        assert answers and not isinstance(answers[0], work.HostGone), answers
    finally:
        helper.close()
        thread.join(10)


PROBE = """
import os, stat
import fullseye_view_video_work as work
work.Host.do_probe = lambda self, ask, cancelled, say: ({"pipe": stat.S_ISFIFO(os.fstat(0).st_mode)}, [])
work.main()
"""


def test_the_standard_input_is_not_the_line_of_the_requests():
    """The cause itself: whether a library stalls depends on what is loaded already, this does not."""
    root = os.path.dirname(os.path.abspath(work.__file__))
    path = os.pathsep.join(p for p in (root, os.environ.get("PYTHONPATH", "")) if p)
    child = subprocess.Popen([sys.executable, "-c", PROBE], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                             stderr=subprocess.DEVNULL, env={**os.environ, "PYTHONPATH": path})
    guard = threading.Timer(60, child.kill)
    guard.start()
    try:
        child.stdin.write(b'{"do": "probe", "id": 1, "out": null}\n')
        child.stdin.flush()
        line = child.stdout.readline()                           # before the input is closed: the helper leaves then
    finally:
        guard.cancel()
        child.kill()
        child.communicate()
    assert json.loads(line)["pipe"] is False
