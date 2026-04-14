from pathlib import Path

import yaml


class ConfigLoader:
    """Loads and returns YAML configuration files as plain dicts."""

    @staticmethod
    def load(path):
        path = Path(path)
        if not path.exists():
            raise FileNotFoundError(f"Config file not found: {path}")
        with path.open("r", encoding="utf-8") as f:
            data = yaml.safe_load(f)
        return data or {}
