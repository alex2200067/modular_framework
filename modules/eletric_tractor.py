from core.module import Module


class ElectricTractor(Module):
    """
    Models an autonomous electric agricultural robot.

    The robot follows a fixed daily schedule during its operating season:
      - Work periods: draws power from its on-board battery
      - Charge periods: battery receives a fixed charge power (sourced externally)
      - Outside operating season: all outputs are zero

    Writes each timestep:
      {name}.demand_kw  — power that must be supplied by PV/grid (50 kW when charging, else 0)
      {name}.soc_kwh    — battery state of charge in kWh
      {name}.soc_pct    — battery state of charge in percent
    """

    def initialize(self, config, state, time_index):
        self.capacity_kwh = config["capacity_kwh"]
        self.work_power_kw = config["work_power_kw"]
        self.charge_power_kw = config["charge_power_kw"]
        self.soc_kwh = self.capacity_kwh * config.get("initial_soc_pct", 100) / 100

        season = config["operating_season"]
        self.season_start_month = season["start_month"]
        self.season_end_month = season["end_month"]

        # Work intervals as list of (start_hour, end_hour) — end is exclusive
        self.work_intervals = [tuple(interval) for interval in config["work_schedule"]]

        state.declare_write(
            f"{self.name}.demand_kw",
            unit="kW",
            description="Charging power demand from grid/PV",
            owner=self.name,
        )
        state.declare_write(
            f"{self.name}.soc_kwh",
            unit="kWh",
            description="Robot battery state of charge",
            owner=self.name,
        )
        state.declare_write(
            f"{self.name}.soc_pct",
            unit="%",
            description="Robot battery state of charge (percent)",
            owner=self.name,
        )

    def step(self, t, state):
        in_season = self.season_start_month <= t.month <= self.season_end_month
        # --- not in season -> no demand ---
        if not in_season:
            state.set(f"{self.name}.demand_kw", 0.0)
            state.set(f"{self.name}.soc_kwh", self.soc_kwh)
            state.set(f"{self.name}.soc_pct", self.soc_kwh / self.capacity_kwh * 100)
            return

        # --- is the robot working ---
        hour = t.hour + t.minute / 60
        is_working = any(start <= hour < end for start, end in self.work_intervals)

        # --- Yes -> discharge ---
        if is_working:
            self.soc_kwh = max(self.soc_kwh - self.work_power_kw * 0.25, 0.0)
            demand_kw = 0.0
        # --- No -> charge ---
        else:
            self.soc_kwh = min(self.soc_kwh + self.charge_power_kw * 0.25, self.capacity_kwh)
            demand_kw = self.charge_power_kw

        state.set(f"{self.name}.demand_kw", demand_kw)
        state.set(f"{self.name}.soc_kwh", self.soc_kwh)
        state.set(f"{self.name}.soc_pct", self.soc_kwh / self.capacity_kwh * 100)
