from pathlib import Path


class OutputWriter:
    """Writes simulation results to disk."""

    @staticmethod
    def write(df, path):
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        df.to_csv(path)
