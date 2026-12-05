"""Under mutmut, leave out the tests that read backend source instead of running it.

Some guard tests scan ``app/`` as text — every relation writer orients, every
notification passes its actor, every card read takes the scope. Under mutmut
``app/`` is its copy of the code, rewritten with a trampoline around every
function, so those scans fail on code that is not the code. They could not
kill a mutant anyway: a mutant changes behaviour at run time and a scan never
runs anything. So a test marked ``@pytest.mark.source_scan`` (or a module with
``pytestmark = pytest.mark.source_scan``) is deselected whenever mutmut is the
one running pytest, which it signals with ``MUTANT_UNDER_TEST`` in every
process it starts. Everywhere else the marker changes nothing.

It is the variable's presence that counts, not its value: mutmut runs its
clean pass with ``MUTANT_UNDER_TEST=""``, and when the run is scoped to
functions (``mutmut_scope.py --changed``) that pass is the whole suite,
because a function's mutant pattern never matches the name mutmut files its
tests under — so a truthiness check let every scan run against the rewritten
copy and fail the clean pass.

Registered by ``tests/conftest.py``'s ``pytest_configure``.
"""

from __future__ import annotations

import os

import pytest

MARKER = "source_scan"
DESCRIPTION = (
    f"{MARKER}: reads backend source files instead of running them; deselected under "
    "mutmut, whose app/ is a rewritten copy (tests/mutation_plugin.py)"
)


def under_mutmut() -> bool:
    return "MUTANT_UNDER_TEST" in os.environ


@pytest.hookimpl(tryfirst=True)
def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    if not under_mutmut():
        return
    dropped = [item for item in items if item.get_closest_marker(MARKER)]
    if dropped:
        config.hook.pytest_deselected(items=dropped)
        items[:] = [item for item in items if not item.get_closest_marker(MARKER)]


PROC_STATUS = "/proc/self/status"


def _vm_size_kb() -> int:
    """This process's current virtual size in KiB, 0 when /proc cannot be read."""
    try:
        with open(PROC_STATUS) as status:
            for line in status:
                if line.startswith("VmSize:"):
                    return int(line.split()[1])
    except (OSError, ValueError, IndexError):
        pass
    return 0


def pytest_sessionstart(session: pytest.Session | None) -> None:
    """Cap the address space of a mutant's own test run (``MUTMUT_VMEM_KB``, KiB).

    A runaway mutant then dies of MemoryError instead of exhausting the runner. The
    nightly cannot use ``ulimit -v`` for this: it would also cap mutmut's own process
    and its mutant-generation pool, which run out of address space on a large suite.
    The budget is added to what the child already holds: it is forked from a parent
    that may be large, and an absolute cap would fail its first allocation.
    """
    limit_kb = os.environ.get("MUTMUT_VMEM_KB")
    if not limit_kb or "__mutmut_" not in os.environ.get("MUTANT_UNDER_TEST", ""):
        return
    import resource  # POSIX only; mutmut itself needs fork

    limit = (int(limit_kb) + _vm_size_kb()) * 1024
    resource.setrlimit(resource.RLIMIT_AS, (limit, limit))
