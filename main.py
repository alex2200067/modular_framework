"""
SEER — Farm Energy System Simulator
Usage:  python main.py <scenario_path>
Example: python main.py scenarios/test_scenario/scenario.yaml
"""
from __future__ import annotations
from pathlib import Path

from core.engine import SimulationEngine

_HERE = Path(__file__).parent

def main() -> None:
    scenario_path = _HERE / "scenarios/on_grid_farm/on_grid_farm.yaml"
    engine = SimulationEngine()
    engine.run(scenario_path)


if __name__ == "__main__":
    main()
