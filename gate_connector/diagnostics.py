"""Local diagnostics never include raw exceptions, URLs or request fields."""
import json
import sys


def event(code, **counters):
    print(json.dumps({"event": code, **counters}, sort_keys=True), file=sys.stderr, flush=True)
