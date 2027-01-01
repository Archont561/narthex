"""One invocation: the native binding, its host, the context and the invocation itself.

The pipeline -- tokenizing, binding, validating, the dependency graph, the hooks,
rendering and the exit code -- runs in ``narthex-core`` behind the PyO3 seam, in
``native``. What lives in Python is what decision-28 assigns it: the hosts that
draw and prompt, the invocation an app can see, and the context its bodies take.
"""
