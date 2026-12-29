# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""``fullseye apply`` and ``fullseye pipeline`` with their times: the options, and the run that measures (called by ``imgevolve``).

Without one of these options the two commands run as ever. With one of them the picture is computed first with a clock and shown afterwards, so
that no window counts into the time.
"""
from __future__ import annotations

import argparse
import os
import sys

import fullseye_time as times

LIMIT_FAILED = 4                                                 # exit code: computed and saved, but slower than --limit


def add_time_options(parser):
    """For ``fullseye apply`` and ``fullseye pipeline``."""
    group = parser.add_argument_group("times")
    group.add_argument("--time", dest="repeat", action="store_true",
                       help="measure: repeat the computation (at least %d runs and %g second) and give median and spread, the first run apart"
                       % (times.RUNS, times.SECONDS))
    group.add_argument("--no-time", dest="timed", action="store_false", default=None, help="measure and show no times (also FULLSEYE_TIME=off)")
    group.add_argument("--limit", metavar="TIME", type=_limit,
                       help="target for the computation, such as 20ms: pass or fail (exit code %d); repeats like --time" % LIMIT_FAILED)
    group.add_argument("--rule", choices=times.RULES, help="when --limit is kept: p99 (the default) = 99 %% of the runs, with fewer than 100 runs "
                       "every one; every = one run over it fails")
    group.add_argument("--mps", action="store_true", help="megapixels per second in the window, too")
    group.add_argument("--timing", dest="timing_file", metavar="FILE", help="save the times (name.timing.json) for a later --compare")
    group.add_argument("--compare", metavar="FILE", help="compare with times that were saved before")
    group.add_argument("--timeline", action="store_true", help="open the times in a window of their own")


def _limit(text):
    try:
        return times.parse_limit(text)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(str(exc)) from None


def asked(args):
    """Does one of the options ask for times?"""
    return any(getattr(args, k, None) for k in ("repeat", "limit", "rule", "mps", "timing_file", "compare", "timeline"))


def start(args):
    """The clock of this command; one that measures nothing when no time is asked for."""
    if not asked(args):
        return times.NOTHING
    if times.switched_off(args.timed):
        raise ValueError("the times are switched off (--no-time or FULLSEYE_TIME=off), but an option asks for them")
    if args.rule and not args.limit:
        raise ValueError("--rule needs --limit, for example --limit 20ms")
    _check_files(args)
    args.earlier = times.Report.load(args.compare) if args.compare else None
    return times.Clock.of_process()


def _same_file(one, two):
    """Do both names lead to one file? Also through links, and before either of them exists."""
    try:
        if os.path.samefile(one, two):
            return True
    except (OSError, ValueError):
        pass
    return os.path.normcase(os.path.realpath(one)) == os.path.normcase(os.path.realpath(two))


def _check_files(args):
    """Before anything is computed: the times get a file of their own, and there is a folder for it."""
    files = [(getattr(args, "inp", None), "the picture that is read"), (getattr(args, "input2", None), "the second picture that is read"),
             (getattr(args, "out", None), "the picture that is written")]
    for option, path in (("--timing", args.timing_file), ("--compare", args.compare)):
        for other, what in files if path else ():
            if other and _same_file(path, other) and (option == "--timing" or other is args.out):
                raise ValueError("%s %s is also %s: give the times a file of their own, for example name.timing.json" % (option, path, what))
    if args.timing_file:
        folder = os.path.dirname(os.path.abspath(args.timing_file))
        if os.path.isdir(args.timing_file) or not (os.path.isdir(folder) or os.path.exists(args.timing_file)):
            raise ValueError("--timing %s: %s" % (args.timing_file, "this is a folder" if os.path.isdir(args.timing_file) else "there is no folder %s" % folder))


def run(args, clock, picture, stages, compute, course=None, single=False):
    """The value of ``compute()``, measured. *stages*: ``[(name, a, b), ...]``; each gets a time of its own unless *single* says that they
    can only run together. *course* (the :class:`fullseye_view.Steps` of ``--show``) gets every picture with its time afterwards."""
    import api
    repeat, values, notes = bool(args.repeat or args.limit), [], []
    ops = [] if single else [api.find_op(name) for name, _a, _b in stages]
    whole = " > ".join(name for name, _a, _b in stages)

    def once(clock, keep=False):
        if len(stages) > 1 and not single:
            return times.run_steps(picture, stages, clock, (lambda value, _name: values.append(value)) if keep and course is not None else None)
        with clock.step(whole[:80]):
            return compute()
    progress = times.Progress(times.RUNS, times.SECONDS) if repeat else None
    senders = [times.terminal_sender()] + ([times.window_sender(args.window)] if course is not None else [])
    with times.Watch(clock, lambda facts: [send(facts) for send in senders], of=1 if single else len(stages), progress=progress):
        if repeat:
            _clock, result, notes = times.measure(lambda c: once(c, c.run == 0), clock,
                                                  on_run=lambda p: progress.__dict__.update(done=p.done, spent=p.spent))
        else:
            result = once(clock, True)

    def report(final=True):
        one = clock.report(picture=picture, limit=args.limit, rule=args.rule, first=True, notes=notes if final else (),
                           device=(api.last_device_decision() or {}).get("device"))
        one.earlier = args.earlier
        return one
    args.report = report
    if course is not None:
        early = report(False)
        with clock.step("display", "display"):
            course.add(picture, "input")
            for index, (name, a, b) in enumerate(stages):
                last = index == len(stages) - 1
                if last or index < len(values):
                    course.add(result if last else values[index], api._stage_label(name, a, b), data_kind=getattr(ops[index], "out_kind", None) if ops else None,
                               timing=early.wire(None if last and not course.every else index if not single else None, args.mps))
    return result


def finish(args):
    """After the picture is saved and shown: the line, the file, the window of the times. Returns the exit code of the command."""
    if getattr(args, "report", None) is None:
        return 0
    final = args.report()
    if args.timing_file:
        try:
            final.save(args.timing_file)
        except OSError as exc:
            raise SystemExit("cannot write the times to %s (%s)" % (args.timing_file, exc)) from None
    if args.timeline:
        import fullseye_view
        print("fullseye: %s" % fullseye_view.show(final, "times", window="timing", screen=args.screen), file=sys.stderr)
    print(final.line(), file=sys.stderr)
    limit = final.data["limit"]
    return LIMIT_FAILED if limit and not limit["pass"] else 0
