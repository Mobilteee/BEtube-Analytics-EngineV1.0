from __future__ import annotations

import os
from typing import Optional

import streamlit as st

_LOCAL_HOSTS = ("localhost", "127.0.0.1", "::1", "0.0.0.0")


def is_local_runtime() -> bool:
    """
    Strictly detect whether the app is running on the user's local machine.
    Returns False on Streamlit Community Cloud (/mount/src) or any non-local HTTP Host,
    so private API keys (DeepSeek / Dify) are NEVER auto-loaded in public deployments.
    """
    # Streamlit Community Cloud / container deployments typically mount under /mount/src
    if os.path.exists("/mount/src") or os.environ.get("STREAMLIT_SHARING_MODE"):
        return False

    try:
        headers = getattr(st, "context", None)
        if headers is not None:
            host = str(getattr(headers, "headers", {}).get("Host", "")).strip().lower()
            if host:
                hostname = host.split(":")[0]
                return hostname in _LOCAL_HOSTS
    except Exception:
        pass

    # Fallback during headless local AppTest / local CLI runs (no remote Host header)
    return True


def load_local_secret(key_name: str) -> str:
    """
    Load a secret ONLY when running locally.
    Checks local .streamlit/secrets.toml first, then local environment variables.
    Returns empty string in non-local/public environments to prevent key leakage/abuse.
    """
    if not is_local_runtime():
        return ""

    try:
        val = st.secrets.get(key_name, "")
        if val:
            return str(val).strip()
    except Exception:
        pass

    env_val: Optional[str] = os.environ.get(key_name)
    return env_val.strip() if env_val else ""
