"""The practical series: one job each, from the photo to the report (docs/practical/)."""

#: word of ``fullseye`` = module of this package -> what it does
JOBS = {"count": "count, measure and sort the things in one photo, with a report",
        "size": "measure holes and widths against a master and judge them, with a report"}


def run(word, argv):
    """The job *word* of :data:`JOBS` with the words *argv* of the command line; the exit code."""
    import importlib
    return importlib.import_module("fullseye.practical." + word).main(argv)
