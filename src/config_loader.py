from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any, Dict


DEFAULT_CONFIG_PATH = Path("config.json")
EXAMPLE_CONFIG_PATH = Path("config.example.json")


def load_config(config_path: str | Path | None = None, allow_example_fallback: bool = False) -> Dict[str, Any]:
    """Load monitor configuration with optional environment-variable overrides.

    Resolution order:
    1. Explicit ``config_path`` argument if provided.
    2. ``XHS_MONITOR_CONFIG`` environment variable if set.
    3. ``config.json`` in the current directory.
    4. ``config.example.json`` when ``allow_example_fallback=True`` (e.g. demo mode).
    """
    candidates: list[Path] = []
    if config_path is not None:
        candidates.append(Path(config_path))
    elif os.getenv("XHS_MONITOR_CONFIG"):
        candidates.append(Path(os.environ["XHS_MONITOR_CONFIG"]))
    else:
        candidates.append(DEFAULT_CONFIG_PATH)
        if allow_example_fallback:
            candidates.append(EXAMPLE_CONFIG_PATH)

    selected: Path | None = None
    for path in candidates:
        if path.exists():
            selected = path
            break

    if selected is None:
        searched = ", ".join(str(p) for p in candidates)
        raise FileNotFoundError(
            f"Configuration file not found (searched: {searched}). "
            "Copy config.example.json to config.json and fill in your account settings."
        )

    with selected.open("r", encoding="utf-8") as fh:
        cfg: Dict[str, Any] = json.load(fh)

    # Allow secrets / account identifiers to come from environment variables
    vseller_env = os.getenv("XHS_VSELLER_ID")
    if vseller_env:
        cfg.setdefault("account", {})["vseller_id"] = vseller_env.strip()

    subaccount_env = os.getenv("XHS_SUBACCOUNT_KEYWORD")
    if subaccount_env:
        cfg.setdefault("account", {})["partner_subaccount_keyword"] = subaccount_env.strip()

    validate_config(cfg)
    return cfg


def validate_config(cfg: Dict[str, Any]) -> None:
    """Perform structural validation on loaded configuration."""
    required_top = ("account", "schedule", "categories", "product_lines")
    for key in required_top:
        if key not in cfg:
            raise ValueError(f"Missing required config section: '{key}'")

    category_keys = {cat["key"] for cat in cfg["categories"]}
    if not category_keys:
        raise ValueError("Config 'categories' must contain at least one commercial category.")

    for line in cfg["product_lines"]:
        cat_key = line.get("category_key")
        if cat_key not in category_keys:
            raise ValueError(
                f"Product line '{line.get('name')}' references unknown category_key '{cat_key}'."
            )
