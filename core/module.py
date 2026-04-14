from abc import ABC, abstractmethod


class Module(ABC):
    """
    Base class for all simulation modules.

    Subclass this and implement initialize() and step().
    finalize() is optional.

    Naming convention for SharedState variables: "{self.name}.variable_name"
    This allows multiple instances of the same class to coexist without collision.

    Example:
        state.declare_write(f"{self.name}.power_kw", unit="kW", ...)
        state.set(f"{self.name}.power_kw", value)
    """

    def __init__(self, name):
        self.name = name

    @abstractmethod
    def initialize(self, config, state, time_index):
        """
        Called once before the simulation loop.

        Responsibilities:
        - Call state.declare_write() for every scalar this module writes.
        - Call state.declare_read() for every variable this module reads.
        - Parse and validate config values.
        - Precompute time-invariant quantities.
        - Load auxiliary input files (CSV schedules, lookup tables, etc.).
        """

    @abstractmethod
    def step(self, t, state):
        """
        Called once per timestep, in pipeline order.
        Read from state, compute, write results back to state.
        """

    def finalize(self, state):
        """
        Optional. Called once after the simulation loop ends.
        Use for cumulative statistics, summaries, or cleanup.
        """
