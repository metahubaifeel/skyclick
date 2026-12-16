"""Configuration loading for Skyclick.

Reads a small TOML file (default: ~/.config/skyclick/config.toml) and applies
environment overrides. API keys are never required to live in the config:
SKYCLICK_API_KEY / OPENAI_COMPATIBLE_API_KEY works, and if neither is set we
look for a matching provider entry in ~/.pi/agent/models.json at runtime.
"""

from __future__ import annotations

import os
import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


def _expand(value: str) -> str:
    return os.path.expanduser(os.path.expandvars(str(value)))


@dataclass
class ProviderCfg:
    base_url: str = "https://api.openai.com/v1"
    model: str = "gpt-4o-mini"
    api_key: str = ""


@dataclass
class SttCfg:
    engine: str = "whisper"          # "whisper" (local) or "cmd"
    cmd: str = ""                    # custom STT command; {wav} is replaced by the audio path
    model: str = "small"
    model_dir: str = "~/.cache/whisper"
    language: str = "zh"             # "auto", "zh", "en", ...
    whisper_bin: str = "whisper"
    timeout: int = 300
    audio_device: str = ""           # optional arecord -D device


@dataclass
class BrainCfg:
    host: str = "127.0.0.1"
    port: int = 8785
    max_turns: int = 10
    max_seconds: int = 600
    python: str = ""                 # override interpreter that can run `python -m freefall`
    freefall_path: str = ""          # override path to a Freefall checkout


@dataclass
class PlannerCfg:
    translate_zh: bool = True        # zh -> en adapter before the English Freefall prompt
    default_app: str = "gnome-calculator"
    seconds: int = 400


@dataclass
class PathsCfg:
    state_dir: str = "~/.local/state/skyclick"
    install_dir: str = "~/.local/share/skyclick"


@dataclass
class Config:
    provider: ProviderCfg = field(default_factory=ProviderCfg)
    stt: SttCfg = field(default_factory=SttCfg)
    brain: BrainCfg = field(default_factory=BrainCfg)
    planner: PlannerCfg = field(default_factory=PlannerCfg)
    paths: PathsCfg = field(default_factory=PathsCfg)
    config_path: Path = field(default_factory=lambda: Path.home() / ".config" / "skyclick" / "config.toml")

    def ensure_runtime_dirs(self) -> None:
        Path(_expand(self.paths.state_dir)).mkdir(parents=True, exist_ok=True)


def default_config_path() -> Path:
    override = os.environ.get("SKYCLICK_CONFIG")
    if override:
        return Path(_expand(override))
    xdg = os.environ.get("XDG_CONFIG_HOME")
    base = Path(xdg) if xdg else Path.home() / ".config"
    return base / "skyclick" / "config.toml"


def _get(data: dict, section: str, key: str, default: Any) -> Any:
    sec = data.get(section) or {}
    if isinstance(sec, dict) and key in sec:
        return sec[key]
    return default


def _matching_pi_key(base_url: str) -> str:
    """Optional convenience: reuse an API key from a matching provider in
    ~/.pi/agent/models.json (runtime only, never written anywhere)."""
    path = Path.home() / ".pi" / "agent" / "models.json"
    if not path.exists():
        return ""
    try:
        import json

        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return ""
    target = base_url.rstrip("/")
    for provider in (data.get("providers") or {}).values():
        if not isinstance(provider, dict):
            continue
        if str(provider.get("baseUrl", "")).rstrip("/") == target and provider.get("apiKey"):
            return str(provider["apiKey"])
    return ""


def load_config() -> Config:
    cfg = Config(config_path=default_config_path())
    data: dict = {}
    if cfg.config_path.exists():
        try:
            data = tomllib.loads(cfg.config_path.read_text(encoding="utf-8"))
        except Exception as exc:
            print(f"[skyclick] warning: cannot parse {cfg.config_path}: {exc}")
            data = {}

    cfg.provider.base_url = str(
        os.environ.get("SKYCLICK_BASE_URL")
        or os.environ.get("FREEFALL_OPENAI_COMPATIBLE_BASE_URL")
        or _get(data, "provider", "base_url", cfg.provider.base_url)
    )
    cfg.provider.model = str(
        os.environ.get("SKYCLICK_MODEL") or _get(data, "provider", "model", cfg.provider.model)
    )
    cfg.provider.api_key = str(
        os.environ.get("SKYCLICK_API_KEY")
        or os.environ.get("OPENAI_COMPATIBLE_API_KEY")
        or os.environ.get("OPENAI_API_KEY")
        or _get(data, "provider", "api_key", "")
    )
    if not cfg.provider.api_key:
        cfg.provider.api_key = _matching_pi_key(cfg.provider.base_url)

    cfg.stt.engine = str(os.environ.get("SKYCLICK_STT_ENGINE") or _get(data, "stt", "engine", cfg.stt.engine))
    cfg.stt.cmd = str(os.environ.get("SKYCLICK_STT_CMD") or _get(data, "stt", "cmd", cfg.stt.cmd))
    cfg.stt.model = str(_expand(_get(data, "stt", "model", cfg.stt.model)))
    cfg.stt.model_dir = _expand(str(_get(data, "stt", "model_dir", cfg.stt.model_dir)))
    cfg.stt.language = str(_get(data, "stt", "language", cfg.stt.language))
    cfg.stt.whisper_bin = str(os.environ.get("SKYCLICK_WHISPER") or _get(data, "stt", "whisper_bin", cfg.stt.whisper_bin))
    cfg.stt.timeout = int(_get(data, "stt", "timeout", cfg.stt.timeout))
    cfg.stt.audio_device = str(_get(data, "stt", "audio_device", cfg.stt.audio_device))

    cfg.brain.host = str(_get(data, "brain", "host", cfg.brain.host))
    cfg.brain.port = int(os.environ.get("SKYCLICK_PORT") or _get(data, "brain", "port", cfg.brain.port))
    cfg.brain.max_turns = int(_get(data, "brain", "max_turns", cfg.brain.max_turns))
    cfg.brain.max_seconds = int(_get(data, "brain", "max_seconds", cfg.brain.max_seconds))
    cfg.brain.python = _expand(str(os.environ.get("SKYCLICK_BRAIN_PYTHON") or _get(data, "brain", "python", cfg.brain.python)))
    cfg.brain.freefall_path = _expand(str(
        os.environ.get("SKYCLICK_FREEFALL_PATH") or _get(data, "brain", "freefall_path", cfg.brain.freefall_path)
    ))

    cfg.planner.translate_zh = bool(_get(data, "planner", "translate_zh", cfg.planner.translate_zh))
    cfg.planner.default_app = str(_get(data, "planner", "default_app", cfg.planner.default_app))
    cfg.planner.seconds = int(_get(data, "planner", "seconds", cfg.planner.seconds))

    cfg.paths.state_dir = _expand(str(_get(data, "paths", "state_dir", cfg.paths.state_dir)))
    cfg.paths.install_dir = _expand(str(_get(data, "paths", "install_dir", cfg.paths.install_dir)))
    return cfg
