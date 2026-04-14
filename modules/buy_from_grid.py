from core.module import Module


class BuyFromGrid(Module):
    """
    Dummy Energy Management System for robot charging.

    Reads the robot's charging demand and available PV production.
    PV covers the demand first; the grid supplies any shortfall.

    Config:
      tractor: name of the ElectricTractor module instance
      pv_sources: list of PV module instance names

    Writes each timestep:
      {name}.pv_to_robot_kw  — portion of charging power supplied by PV
      {name}.grid_import_kw  — portion of charging power supplied by the grid
    """

    def initialize(self, config, state, time_index):
        self.tractor_name = config["tractor"]
        self.pv_sources = config["pv_sources"]

        state.declare_read(f"{self.tractor_name}.demand_kw", reader=self.name)
        for pv in self.pv_sources:
            state.declare_read(f"{pv}.energy_kwh", reader=self.name)

        state.declare_write(
            f"{self.name}.pv_to_robot_kw",
            unit="kW",
            description="PV power allocated to robot charging",
            owner=self.name,
        )
        state.declare_write(
            f"{self.name}.grid_import_kw",
            unit="kW",
            description="Grid power used to supplement robot charging",
            owner=self.name,
        )

    def step(self, t, state):
        demand_kw = state.get(f"{self.tractor_name}.demand_kw")

        # Sum PV production in kW (energy_kwh is energy over 15 min → divide by 0.25 h)
        pv_total_kw = sum(
            state.get_at(f"{pv}.energy_kwh", t) / 0.25 for pv in self.pv_sources
        )

        pv_to_robot = min(pv_total_kw, demand_kw)
        grid_import = max(demand_kw - pv_to_robot, 0.0)

        state.set(f"{self.name}.pv_to_robot_kw", pv_to_robot)
        state.set(f"{self.name}.grid_import_kw", grid_import)
