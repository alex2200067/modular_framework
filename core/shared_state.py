from dataclasses import dataclass

import pandas as pd


@dataclass
class VarInfo:
    owner: str
    unit: str
    description: str


class SharedState:
    """
    Central data bus for the simulation.

    Holds two kinds of data:

    - Scalars     : per-timestep values written by modules via set().
                    Accessed via get(). Captured in snapshots.
    - Time series : full pre-loaded pd.Series (weather, schedules).
                    Written before the loop via load_timeseries().
                    Accessed per-timestep via get_at(name, t).
    """

    def __init__(self):
        self._scalars = {}
        self._timeseries = {}
        self._declared = {}
        self._reads = {}
        self._tracked = set()

    # ------------------------------------------------------------------
    # Registration (called in Module.initialize)
    # ------------------------------------------------------------------

    def declare_write(self, name, *, unit, description, owner):
        """Register a scalar variable this module will write each timestep."""
        self._declared[name] = VarInfo(owner=owner, unit=unit, description=description)

    def declare_read(self, name, *, reader):
        """Document that this module reads this variable (scalar or timeseries)."""
        self._reads.setdefault(name, []).append(reader)

    def load_timeseries(self, name, series, *, unit, description, owner):
        """Pre-load a full time series before the simulation loop."""
        self._timeseries[name] = series
        self._declared[name] = VarInfo(owner=owner, unit=unit, description=description)

    def track_timeseries(self, name):
        """Mark a timeseries column to be sampled into snapshots each timestep."""
        if name not in self._timeseries:
            raise KeyError(
                f"SharedState: cannot track '{name}' — timeseries not loaded yet. "
                "Call track_timeseries() after load_timeseries()."
            )
        self._tracked.add(name)

    # ------------------------------------------------------------------
    # Access (called in Module.step)
    # ------------------------------------------------------------------

    def get(self, name):
        """Get the current scalar value of a variable."""
        if name not in self._scalars:
            raise KeyError(
                f"SharedState: scalar '{name}' not found. "
                "Check pipeline ordering — the module that writes this variable "
                "must appear before the module that reads it."
            )
        return self._scalars[name]

    def set(self, name, value):
        """Set the scalar value of a variable for the current timestep."""
        self._scalars[name] = value

    def get_at(self, name, t):
        """Get the value of a pre-loaded time series at timestep t."""
        if name not in self._timeseries:
            raise KeyError(
                f"SharedState: timeseries '{name}' not found. "
                "Check that WeatherDataProvider loaded it before the loop."
            )
        return self._timeseries[name].loc[t]
    
    def get_timeseries(self, name):
        """Get the value of a pre-loaded time series at timestep t."""
        if name not in self._timeseries:
            raise KeyError(
                f"SharedState: timeseries '{name}' not found. "
                "Check that WeatherDataProvider loaded it before the loop."
            )
        return self._timeseries[name]

    # ------------------------------------------------------------------
    # Snapshot (called by engine each timestep)
    # ------------------------------------------------------------------

    def snapshot(self, t):
        """Return scalar values plus any tracked timeseries columns at timestep t."""
        result = dict(self._scalars)
        for name in self._tracked:
            result[name] = self._timeseries[name].loc[t]
        return result

    # ------------------------------------------------------------------
    # Reporting
    # ------------------------------------------------------------------

    def print_dependency_report(self):
        """Print declared variables, their owners, units, and readers."""
        print("\n── SharedState dependency report ──────────────────────────────")
        for name, info in sorted(self._declared.items()):
            readers = self._reads.get(name, [])
            reader_str = ", ".join(readers) if readers else "—"
            kind = "timeseries" if name in self._timeseries else "scalar   "
            print(
                f"  {name:<40} [{kind}]  "
                f"owner={info.owner:<20}  unit={info.unit}"
            )
            print(f"    read by: {reader_str}")
        print("────────────────────────────────────────────────────────────────\n")
