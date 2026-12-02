# Derived from skill_agent (https://github.com/lfenghx/skill_agent)
# Copyright 2025 lfenghx
# Modified for Antom payment integration use cases
# Licensed under the Apache License, Version 2.0

from __future__ import annotations

import os
import re
from typing import Any

from utils.tools import _safe_get


def _dbg(msg: str) -> None:
    """Opt-in event logging; never emit prompt, tool arguments, or result bodies."""
    if os.getenv("ANTOM_PLUGIN_DEBUG") != "1":
        return
    try:
        event = re.match(r"[a-z_]+", str(msg))
        if event:
            print(f"[skill][debug] {event.group(0)}", flush=True)
    except Exception:
        return


def _model_brief(model_config: Any) -> str:
    if isinstance(model_config, dict):
        provider = model_config.get("provider")
        model = model_config.get("model")
        mode = model_config.get("mode")
        return f"provider={provider!s} model={model!s} mode={mode!s}"
    provider = _safe_get(model_config, "provider")
    model = _safe_get(model_config, "model")
    mode = _safe_get(model_config, "mode")
    return f"provider={provider!s} model={model!s} mode={mode!s}"
