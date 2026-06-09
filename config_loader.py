"""
config_loader.py
----------------
Loads business configuration from config.yaml and validates required fields.
Keeps all business-specific settings separate from code.
"""

import yaml
import os
import logging

logger = logging.getLogger(__name__)

_config = None  # module-level cache so we only read disk once


def load_config(path: str = "config.yaml") -> dict:
    """Load and return the business config. Cached after first load."""
    global _config
    if _config is not None:
        return _config

    if not os.path.exists(path):
        raise FileNotFoundError(
            f"config.yaml not found at '{path}'. "
            "Copy config.yaml.example and fill in your business details."
        )

    with open(path, "r") as f:
        _config = yaml.safe_load(f)

    _validate_config(_config)
    logger.info(f"Config loaded for: {_config['company']['name']}")
    return _config


def _validate_config(cfg: dict) -> None:
    """Raise ValueError if required config keys are missing."""
    required = [
        ("company", "name"),
        ("company", "owner_name"),
        ("company", "phone"),
        ("company", "email"),
        ("company", "service_area"),
    ]
    for section, key in required:
        if not cfg.get(section, {}).get(key):
            raise ValueError(
                f"Missing required config: {section}.{key} in config.yaml"
            )
