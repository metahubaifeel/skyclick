"""Chinese/English instruction adapter for Freefall's English planner.

Freefall's brain prompt is English. We tested sending Chinese directly (it
worked in our early runs), but a short zh -> en normalization via the same
OpenAI-compatible provider is the most reliable path: the planner gets a
clean English instruction, while the user keeps speaking Chinese. If the
translation call fails for any reason we fall back to sending the original
instruction unchanged.
"""

from __future__ import annotations

import json
import re
import urllib.error
import urllib.request

from .config import Config

CJK_RE = re.compile(r"[\u3400-\u9fff\uf900-\ufaff]")

SYSTEM_PROMPT = (
    "You translate a user's desktop computer-use instruction into one concise, "
    "imperative English sentence for a GUI planning model. Preserve application "
    "names, numbers, symbols, and quoted text exactly. If the user asks to "
    "calculate something in a calculator, spell out the reliable button sequence: "
    "click C to clear, then click the digit and operator buttons in order "
    "(e.g. 1, 2, ×, 3, 4), then click = and finish after seeing the result. "
    "Output only the translated instruction, with no explanation or quotes."
)


def _chat_complete(cfg: Config, text: str, timeout: float = 25.0) -> str:
    if not cfg.provider.api_key:
        raise RuntimeError("no API key configured")
    url = cfg.provider.base_url.rstrip("/") + "/chat/completions"
    payload = {
        "model": cfg.provider.model,
        "temperature": 0,
        "max_tokens": 160,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": text},
        ],
    }
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {cfg.provider.api_key}",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    content = data["choices"][0]["message"]["content"]
    line = " ".join(str(content).strip().split())
    line = line.strip().strip('"').strip("'")
    line = re.sub(r"(\d)\s*[xX*]\s*(\d)", r"\1 × \2", line)
    if not line:
        raise RuntimeError("empty translation")
    return line


def prepare_instruction(text: str, cfg: Config, translate: bool | None = None) -> str:
    """Return the instruction to send to the Freefall planner."""
    text = " ".join(text.strip().split())
    if not text:
        return text
    if translate is None:
        translate = cfg.planner.translate_zh
    if not translate or not CJK_RE.search(text):
        return text
    try:
        english = _chat_complete(cfg, text)
        print(f"[translate] zh -> en: {english}", flush=True)
        return english
    except Exception as exc:
        print(f"[translate] failed ({exc}); sending the original instruction", flush=True)
        return text
