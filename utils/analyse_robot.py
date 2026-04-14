"""
Analyse the electric robot scenario outputs.

Computes and prints:
  - Total energy consumed by the robot (kWh)
  - Total energy bought from the grid (kWh)
  - Total energy supplied by PV (kWh)
  - Global self-production rate (taux d'autoproduction)

Plots:
  - Instantaneous self-production rate per 15-min timestep (operating season only)
  - Stacked area: PV vs grid contribution to robot charging

Run from the modular_framework/ directory:
    python utils/analyse_robot.py
"""

from pathlib import Path

import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import pandas as pd

SCENARIO = "on_grid_farm"
CSV_PATH = (
    Path(__file__).parent.parent / "scenarios" / SCENARIO / "outputs" / f"{SCENARIO}.csv"
)


def load_data() -> pd.DataFrame:
    df = pd.read_csv(CSV_PATH, parse_dates=["timestamp"], index_col="timestamp")
    return df


def compute_metrics(df: pd.DataFrame) -> dict:
    # Only timesteps where the robot is actually charging
    charging = df[df["eletric_tractor_1.demand_kw"] > 0]

    # Energy = power × 0.25 h (15-min timestep)
    total_demand_kwh = charging["eletric_tractor_1.demand_kw"].sum() * 0.25
    total_pv_kwh = charging["buy_from_grid.pv_to_robot_kw"].sum() * 0.25
    total_grid_kwh = charging["buy_from_grid.grid_import_kw"].sum() * 0.25

    self_production_rate = total_pv_kwh / total_demand_kwh if total_demand_kwh > 0 else 0.0

    return {
        "total_demand_kwh": total_demand_kwh,
        "total_pv_kwh": total_pv_kwh,
        "total_grid_kwh": total_grid_kwh,
        "self_production_rate": self_production_rate,
    }


def print_summary(metrics: dict) -> None:
    print("\n── Robot energy summary ─────────────────────────────────────────")
    print(f"  Total robot charging demand : {metrics['total_demand_kwh']:>10,.1f} kWh")
    print(f"  Supplied by PV              : {metrics['total_pv_kwh']:>10,.1f} kWh")
    print(f"  Bought from grid            : {metrics['total_grid_kwh']:>10,.1f} kWh")
    print(f"  Self-production rate        : {metrics['self_production_rate']:>10.1%}")
    print("────────────────────────────────────────────────────────────────\n")


def plot_self_production_rate(df: pd.DataFrame) -> None:
    """Instantaneous self-production rate at each charging timestep."""
    charging = df[df["eletric_tractor_1.demand_kw"] > 0].copy()
    charging["self_production_rate"] = (
        charging["buy_from_grid.pv_to_robot_kw"] / charging["eletric_tractor_1.demand_kw"]
    )

    fig, ax = plt.subplots(figsize=(14, 4))
    ax.plot(
        charging.index,
        charging["self_production_rate"] * 100,
        linewidth=0.8,
        color="steelblue",
        alpha=0.85,
    )
    ax.set_ylabel("Taux d'autoproduction (%)")
    ax.set_ylim(0, 105)
    ax.yaxis.set_major_formatter(plt.FuncFormatter(lambda v, _: f"{v:.0f}%"))
    ax.set_title("Taux d'autoproduction instantané — recharge du robot (pas de 15 min)")

    locator = mdates.AutoDateLocator()
    ax.xaxis.set_major_locator(locator)
    ax.xaxis.set_major_formatter(mdates.ConciseDateFormatter(locator))
    fig.autofmt_xdate()
    plt.tight_layout()


def plot_charging_breakdown(df: pd.DataFrame) -> None:
    """Stacked area: PV vs grid contribution during charging periods."""
    charging = df[df["eletric_tractor_1.demand_kw"] > 0].copy()

    fig, ax = plt.subplots(figsize=(14, 4))
    ax.stackplot(
        charging.index,
        charging["buy_from_grid.pv_to_robot_kw"],
        charging["buy_from_grid.grid_import_kw"],
        labels=["PV", "Réseau"],
        colors=["#f4a824", "#4a90d9"],
        alpha=0.85,
    )
    ax.set_ylabel("Puissance de recharge (kW)")
    ax.set_title("Origine de l'énergie de recharge du robot")
    ax.legend(loc="upper left")

    locator = mdates.AutoDateLocator()
    ax.xaxis.set_major_locator(locator)
    ax.xaxis.set_major_formatter(mdates.ConciseDateFormatter(locator))
    fig.autofmt_xdate()
    plt.tight_layout()


def plot_daily_self_production(df: pd.DataFrame) -> None:
    """Daily self-production rate aggregated over each day."""
    charging = df[df["eletric_tractor_1.demand_kw"] > 0].copy()
    daily = charging.resample("D").sum() * 0.25  # kWh per day

    # Only keep days with non-zero demand
    daily = daily[daily["eletric_tractor_1.demand_kw"] > 0]
    daily["self_production_rate"] = (
        daily["buy_from_grid.pv_to_robot_kw"] / daily["eletric_tractor_1.demand_kw"]
    )

    fig, ax = plt.subplots(figsize=(14, 4))
    ax.bar(
        daily.index,
        daily["self_production_rate"] * 100,
        width=1,
        color="steelblue",
        alpha=0.85,
    )
    ax.set_ylabel("Taux d'autoproduction (%)")
    ax.set_ylim(0, 105)
    ax.yaxis.set_major_formatter(plt.FuncFormatter(lambda v, _: f"{v:.0f}%"))
    ax.set_title("Taux d'autoproduction journalier — recharge du robot")

    locator = mdates.AutoDateLocator()
    ax.xaxis.set_major_locator(locator)
    ax.xaxis.set_major_formatter(mdates.ConciseDateFormatter(locator))
    fig.autofmt_xdate()
    plt.tight_layout()


if __name__ == "__main__":
    df = load_data()
    metrics = compute_metrics(df)
    print_summary(metrics)
    plot_self_production_rate(df)
    plot_charging_breakdown(df)
    plot_daily_self_production(df)
    plt.show()
