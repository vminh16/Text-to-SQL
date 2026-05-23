import os
import yaml
from typing import Any, Dict

class PreprocessingConfig:
    """
    Manages loading and validation of Preprocessing configurations from YAML files.
    Ensures domain-agnostic behavior and parameter safety.
    """
    def __init__(self, config_dict: Dict[str, Any] = None):
        self.config = config_dict or {}

    @classmethod
    def from_yaml(cls, yaml_path: str) -> "PreprocessingConfig":
        """Loads configuration from a YAML file."""
        if not os.path.exists(yaml_path):
            raise FileNotFoundError(f"Configuration file not found: {yaml_path}")
        with open(yaml_path, "r", encoding="utf-8") as f:
            data = yaml.safe_load(f)
        return cls(data or {})

    def get(self, path: str, default: Any = None) -> Any:
        """Retrieves a nested configuration value using dot notation (e.g., 'security.mask_pii_in_logs')."""
        keys = path.split(".")
        val = self.config
        for key in keys:
            if isinstance(val, dict):
                val = val.get(key)
            else:
                return default
            if val is None:
                return default
        return val
