"""Limits on measured time that a busy machine does not trip / 機械の混み具合で落ちない、時間の上限。

Tests of "this does not take minutes" compare a clock with a number of seconds. A shared CI runner that also measures
coverage is several times slower than a desk, so such a number is multiplied there.
"""
import os
import time

#: How much slower a CI runner may be / CI の時だけの余裕。
CI_SLACK = 4.0


def limit(seconds, most=None):
    """``seconds``, four times as much on CI; ``most`` keeps it below the time that the fault itself would take."""
    allowed = seconds * (CI_SLACK if os.environ.get("CI") else 1.0)
    return allowed if most is None else min(allowed, most)


def ratio_holds(measure, most, tries=5):
    """True as soon as one of ``tries`` measured ratios is at most ``most``; the ratios are in ``ratio_holds.seen``.

    Another process can make one side of a comparison slow for a moment, not every time. Code that is really slow
    misses the bound in every try.
    """
    ratio_holds.seen = []
    for attempt in range(tries):
        if attempt:
            time.sleep(0.2)
        ratio_holds.seen.append(measure())
        if ratio_holds.seen[-1] <= most:
            return True
    return False


def rounds_until(end, after=3):
    """Rounds of a loop that serves the window until ``time.monotonic()`` is ``end``, then ``after`` more.

    When the process is put aside for longer than the wait, the time is over before one event was served. Timers that
    came due meanwhile fire in the rounds after it.
    """
    while time.monotonic() < end:
        yield
    for _ in range(after):
        yield
