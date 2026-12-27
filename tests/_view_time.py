"""Reports with exact times for the tests."""


def made(runs=8, steps=(("gaussian", 10.0), ("median", 60.0), ("otsu", 5.0)), cold=100.0, thread=1, limit=None, waiting=0.0, earlier=None):
    """A report with exact times: run 0 is cold, the others get 1 % longer each time. Times in milliseconds."""
    import fullseye_time as times
    clock, at = times.Clock(0), 0
    for run in range(runs):
        for name, ms in steps:
            length = int((ms * (1 + run / 100) + (cold / len(steps) if run == 0 else 0)) * 1e6)
            busy = int(length * (1 - waiting))
            clock.spans.append((name, "compute", at, at + length, thread, busy, busy, run))
            at += length + 100_000
    tick, times.CPU_TICK_MS = times.CPU_TICK_MS, 0.001           # the times are made up: they do not depend on the ticks of this system
    try:
        report = clock.report(picture=((480, 640), "uint8"), first=True, limit=limit)
    finally:
        times.CPU_TICK_MS = tick
    report.earlier = earlier
    return report
