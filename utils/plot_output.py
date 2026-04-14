"""
Plot simulation outputs from scenarios/<scenario>/outputs/<scenario>.csv.

Configure what to plot in plot_config.yaml (same directory as this script),
then run:
    python utils/plot_output.py
"""

from pathlib import Path
import matplotlib.pyplot as plt
import matplotlib.dates as mdates
import pandas as pd
import yaml


CONFIG_PATH = Path(__file__).parent / "plot_config.yaml"
SCENARIOS_DIR = Path(__file__).parent.parent / "scenarios"


def load_config():
    with open(CONFIG_PATH) as f:
        return yaml.safe_load(f)


def load_csv(scenario: str) -> pd.DataFrame:
    csv_path = SCENARIOS_DIR / scenario / "outputs" / f"{scenario}.csv"
    return pd.read_csv(csv_path, parse_dates=["timestamp"], index_col="timestamp")


def make_plot(df: pd.DataFrame, plot_cfg: dict):
    title = plot_cfg.get("title", "")
    series = plot_cfg["series"]
    use_subplots = plot_cfg.get("subplots", False)

    if use_subplots:
        fig, axes = plt.subplots(len(series), 1, sharex=True, figsize=(12, 3 * len(series)))
        if len(series) == 1:
            axes = [axes]
        for ax, s in zip(axes, series):
            ax.plot(df.index, df[s["col"]], label=s["label"])
            ax.legend()
            ax.set_ylabel(s["label"])
        locator = mdates.AutoDateLocator()
        axes[-1].xaxis.set_major_locator(locator)
        axes[-1].xaxis.set_major_formatter(mdates.ConciseDateFormatter(locator))
        fig.autofmt_xdate()
    else:
        fig, ax = plt.subplots(figsize=(12, 5))
        for s in series:
            ax.plot(df.index, df[s["col"]], label=s["label"])
        ax.legend()
        locator = mdates.AutoDateLocator()
        ax.xaxis.set_major_locator(locator)
        ax.xaxis.set_major_formatter(mdates.ConciseDateFormatter(locator))
        fig.autofmt_xdate()

    fig.suptitle(title)
    plt.tight_layout()


if __name__ == "__main__":
    cfg = load_config()
    df = load_csv(cfg["scenario"])

    for plot_cfg in cfg["plots"]:
        make_plot(df, plot_cfg)

    plt.show()
