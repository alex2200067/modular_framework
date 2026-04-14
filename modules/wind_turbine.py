import pandas as pd

from core.module import Module


class WindTurbine(Module):
    """
    Models wind power production for an EOX-26 turbine.

    The turbine uses a height-adjusted wind speed and a piecewise power curve:
      - zero below cut-in and above cut-out
      - cubic ramp from cut-in to rated wind speed
      - rated power between rated speed and cut-out

    Writes a tracked timeseries:
      {name}.energy_kwh  — energy produced by the turbine each timestep
    """

    def initialize(self, config, state, time_index):
        self.weather_timeseries = config["weather_timeseries"]
        turbine_config = config["turbine"]
        wind_profile = config["wind_profile"]

        self.nominal_power_kw = turbine_config["nominal_power_kw"]
        self.hub_height_m = turbine_config["hub_height_m"]
        self.v_min = turbine_config["v_min"]
        self.v_nom = turbine_config["v_nom"]
        self.v_max = turbine_config["v_max"]

        self.measurement_height_m = wind_profile["measurement_height_m"]
        self.shear_exponent = wind_profile["shear_exponent"]

        state.declare_read(
            f"{self.weather_timeseries}.wind_speed",
            reader=self.name,
        )

        weather = state.get_timeseries(self.weather_timeseries)
        if "wind_speed" not in weather.columns:
            raise KeyError(
                f"WindTurbine: expected '{self.weather_timeseries}.wind_speed' in weather data"
            )

        v0 = weather["wind_speed"].astype(float)
        v_hub = v0 * (self.hub_height_m / self.measurement_height_m) ** self.shear_exponent

        power_kw = pd.Series(0.0, index=v_hub.index)
        ramp = (v_hub >= self.v_min) & (v_hub < self.v_nom)
        full = (v_hub >= self.v_nom) & (v_hub < self.v_max)

        power_kw.loc[ramp] = self.nominal_power_kw * (
            (v_hub.loc[ramp] - self.v_min) / (self.v_nom - self.v_min)
        ) ** 3
        power_kw.loc[full] = self.nominal_power_kw

        energy_kwh = power_kw * 0.25

        state.load_timeseries(
            name=f"{self.name}.energy_kwh",
            series=energy_kwh,
            unit="kwh",
            description=f"Energy produced by {self.name} (wind turbine)",
            owner=self.name,
        )
        state.track_timeseries(f"{self.name}.energy_kwh")

    def step(self, t, state):
        # Wind energy is precomputed during initialize.
        pass
