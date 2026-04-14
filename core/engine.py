import importlib
import inspect
from pathlib import Path

import pandas as pd

from core.external_data import ExternalDataLoader
from core.module import Module
from core.shared_state import SharedState
from fileio.config_loader import ConfigLoader
from fileio.output_writer import OutputWriter


# ---------------------------------------------------------------------------
# Fixed simulation timestep — not configurable in scenario YAML.
# All external data must be provided at this resolution.
# ---------------------------------------------------------------------------
TIMESTEP = "15min"


def _discover_modules(modules_dir: Path) -> dict:
    """
    Scan *modules_dir* for Module subclasses and return a registry dict.

    Each .py file in the directory (except __init__.py) is imported as
    ``modules.<stem>``.  All classes that inherit from Module (but are not
    Module itself) are collected, keyed by their class name.

    This replaces the hand-maintained MODULE_REGISTRY: dropping a new file
    into modules/ is all that is needed to make its class available.
    """
    registry = {}
    registry_sources = {}
    for path in sorted(modules_dir.glob("*.py")):
        if path.stem == "__init__":
            continue
        mod = importlib.import_module(f"modules.{path.stem}")
        for _, obj in inspect.getmembers(mod, inspect.isclass):
            if issubclass(obj, Module) and obj is not Module:
                name = obj.__name__
                if name in registry:
                    raise ValueError(
                        f"Duplicate module class name '{name}' found in:\n"
                        f"  - {registry_sources[name]}\n"
                        f"  - {path}\n"
                        f"Refusing to run simulation."
                    )
                registry[name] = obj
                registry_sources[name] = path
    return registry


class SimulationEngine:
    """
    Orchestrates a full simulation run from a scenario YAML file.

    Steps
    -----
    1. Load scenario YAML and resolve sub-config paths.
    2. Build the DatetimeIndex at the fixed 15-min resolution.
    3. Initialise SharedState and pre-load any external data series.
    4. Discover available Module subclasses from the modules/ directory.
    5. Instantiate and initialise modules in pipeline order.
    6. Print SharedState dependency report.
    7. Run the timestep loop: call each module's step() in order,
       snapshot SharedState after each timestep.
    8. Call finalize() on all modules.
    9. Write the history DataFrame to CSV.
    """

    def run(self, scenario_path):
        scenario_path = Path(scenario_path).resolve()
        scenario = ConfigLoader.load(scenario_path)
        base_dir = scenario_path.parent

        # 1. Build time index (fixed 15-min timestep)
        sim = scenario["simulation"]
        time_index = pd.date_range(
            start=sim["start"],
            end=sim["end"],
            freq=TIMESTEP,
            inclusive="left",
        )
        print(
            f"Simulation: {sim['start']} → {sim['end']}  "
            f"timestep={TIMESTEP}  ({len(time_index)} steps)"
        )

        # 2. Initialise SharedState
        state = SharedState()

        # 3. Pre-load external data (optional — skipped if section absent)
        for entry in scenario.get("external_data", []):
            ExternalDataLoader(entry).load(state, time_index)

        # 4. Discover modules
        modules_dir = Path(__file__).resolve().parent.parent / "modules"
        registry = _discover_modules(modules_dir)

        # 5. Instantiate and initialise modules
        seen_names = {}
        for i, entry in enumerate(scenario["pipeline"]):
            n = entry["name"]
            if n in seen_names:
                raise ValueError(
                    f"Duplicate pipeline element name '{n}' in scenario:\n"
                    f"  {scenario_path} (positions {seen_names[n]+1} and {i+1})\n"
                    f"Refusing to run simulation."
                )
            seen_names[n] = i

        pipeline = []
        for entry in scenario["pipeline"]:
            module_key = entry["module"]
            if module_key not in registry:
                raise ValueError(
                    f"Unknown module '{module_key}'. "
                    f"Discovered: {sorted(registry)}"
                )
            cls = registry[module_key]
            module = cls(name=entry["name"])
            config = ConfigLoader.load(base_dir / entry["config"])
            module.initialize(config, state, time_index)
            pipeline.append(module)
            print(f"  Loaded module: {entry['name']} ({module_key})")

        # 6. Dependency report
        state.print_dependency_report()

        # 7. Main simulation loop
        history = []
        n = len(time_index)
        report_every = max(1, n // 10)

        for i, t in enumerate(time_index):
            for module in pipeline:
                module.step(t, state)
            snapshot = state.snapshot(t)
            snapshot["timestamp"] = t
            history.append(snapshot)

            if (i + 1) % report_every == 0:
                print(f"  {i + 1}/{n} timesteps done...")

        # 8. Finalise
        for module in pipeline:
            module.finalize(state)

        # 9. Write output
        df = pd.DataFrame(history).set_index("timestamp")
        output_path = Path(scenario["output"]["path"])
        if not output_path.is_absolute():
            output_path = base_dir / output_path
        OutputWriter.write(df, output_path)
        print(f"\nOutput written to {output_path}  ({len(df)} rows, {len(df.columns)} columns)")

        return df
