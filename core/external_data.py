from pathlib import Path

import pandas as pd

from core.shared_state import SharedState

_DATA_DIR = Path(__file__).resolve().parent.parent / "data"
_EXPECTED_FREQ = pd.Timedelta("15min")


class ExternalDataLoader:
    """
    Pre-simulation loader for generic CSV external data.

    YAML entry::

        external_data:
          - name: weather          # namespace prefix for SharedState keys
            time_column: DateTime  # column parsed as DatetimeIndex
            file: pvgis_data.csv   # resolved from modular_framework/data/

    Behaviour
    ---------
    1. Read the CSV file and parse ``time_column`` as a DatetimeIndex.
    2. Verify all row-to-row intervals are exactly 15 min.
    3. Verify the CSV covers the full simulation ``time_index``; refuse with a
       descriptive error if any timestep is missing.
    4. Crop the dataframe to the simulation period.
    5. Register every remaining column as a time series in SharedState under
       the key ``<name>.<column>``, preserving the column name's original case.

    Module access (unchanged from previous weather variables)::

        value = state.get_at("weather.GHI", t)
    """

    def __init__(self, config: dict):
        self.name = config["name"]
        self.time_column = config["time_column"]
        self.file = config["file"]

    def load(self, state: SharedState, time_index: pd.DatetimeIndex) -> None:
        path = _DATA_DIR / self.file
        df = pd.read_csv(path, parse_dates=[self.time_column])
        df = df.set_index(self.time_column)
        df.index = pd.DatetimeIndex(df.index)

        # 1. Validate 15-min spacing
        diffs = df.index.to_series().diff().dropna().unique()
        if len(diffs) != 1 or diffs[0] != _EXPECTED_FREQ:
            raise ValueError(
                f"[{self.name}] '{self.file}' must have exactly 15-min intervals. "
                f"Found: {diffs.tolist()}"
            )

        # 2. Validate full coverage of the simulation period
        missing = time_index.difference(df.index)
        if len(missing) > 0:
            raise ValueError(
                f"[{self.name}] '{self.file}' does not cover the full simulation period. "
                f"{len(missing)} timestep(s) missing "
                f"(first: {missing[0]}, last: {missing[-1]}). "
                f"File spans {df.index[0]} → {df.index[-1]}."
            )

        # 3. Crop to simulation period and load each column
        df = df.loc[time_index]
        for col in df.columns:
            state.load_timeseries(
                f"{self.name}.{col}",
                df[col].copy(),
                unit="-",
                description=f"External column '{col}' from '{self.file}'",
                owner=self.name,
            )
        # Also store the full DataFrame under the bare name for modules that
        # need the whole time series at once (e.g. pvlib ModelChain).
        state.load_timeseries(
            self.name,
            df.copy(),
            unit="-",
            description=f"Full DataFrame from '{self.file}'",
            owner=self.name,
        )
        print(
            f"  Loaded external data: '{self.name}' "
            f"({len(df.columns)} column(s) from '{self.file}')"
        )
