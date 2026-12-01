"""Console interface used by the adapted deployment patches."""

import sys


def verbose():
    return True


def add_arguments(parser):
    parser.add_argument("-v", "--verbose", action="store_true")


def configure(args):
    pass


def message(text, kind="info"):
    print(f"[{kind}] {text}", file=sys.stderr)


def detail(text):
    print(text, file=sys.stderr)
