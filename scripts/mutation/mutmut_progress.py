"""Plain progress for the selected mutants in a mutmut 3.8.1 CI run.

The normal stats include cached verdicts outside the selection. Observe fresh
verdict writes while leaving the selected work and its persisted values intact.
"""

import importlib
import sys
import time


class Progress:
    def __init__(self, selected):
        self.selected = selected
        self.completed = set()
        self.started = time.monotonic()
        self.last_report = self.started

    def report(self):
        done = len(self.completed)
        total = len(self.selected)
        percent = f" ({100 * done / total:.1f}%)" if total else ""
        self.last_report = time.monotonic()
        elapsed = self.last_report - self.started
        print(
            f"\nMutation progress: {done}/{total} assessed{percent}; "
            f"elapsed {elapsed / 60:.1f} min",
            flush=True,
        )


class Verdicts(dict):
    def __init__(self, existing, progress):
        super().__init__(existing)
        self.progress = progress

    def __setitem__(self, name, value):
        super().__setitem__(name, value)
        if value is not None and name in self.progress.selected:
            self.progress.completed.add(name)
            if time.monotonic() - self.progress.last_report >= 60:
                self.progress.report()


def main():
    runner = importlib.import_module("mutmut.__main__")
    collect = runner.collect_source_file_mutation_data
    selected_names = set(sys.argv[4:])
    progress = None

    def collect_with_progress(*, mutant_names):
        nonlocal progress
        mutants, mapping = collect(mutant_names=mutant_names)
        if progress is None and set(mutant_names) == selected_names:
            progress = Progress({name for _, name, _ in mutants})
            for data, _, _ in mutants:
                if not isinstance(data.exit_code_by_key, Verdicts):
                    data.exit_code_by_key = Verdicts(data.exit_code_by_key, progress)
            progress.report()
        return mutants, mapping

    runner.collect_source_file_mutation_data = collect_with_progress
    try:
        runner.cli()
    finally:
        if progress is not None:
            progress.report()
        runner.collect_source_file_mutation_data = collect


if __name__ == "__main__":
    main()
