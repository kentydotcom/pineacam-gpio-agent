"""Minimal MAP (ModelBest) API client: one image + prompt -> text (MiniCPM-V).

Credential order (pineacam-docs/docs/02):
  1. MAP_API_KEY in /root/gpioagent/gpioagent.env (personal key; never in the repo).
  2. If empty and GPIOAGENT_ALLOW_DEVICE_BINDING=1, the board's QR-binding credential through the read-only
     map_demos helpers shipped with CPM Harness (same path the preinstalled MiniCPM-V app uses).
"""
import base64
import json
import os
import sys
import time
import urllib.error
import urllib.request

API_BASE = os.environ.get("MAP_API_BASE", "https://api.modelbest.cn").rstrip("/")
HARNESS_DIR = os.environ.get("GPIOAGENT_HARNESS_DIR", "/maixapp/modelbest/current/apps/map_omni_cam2")
TIMEOUT = float(os.environ.get("GPIOAGENT_MODEL_TIMEOUT", "20"))


def _key():
    return os.environ.get("MAP_API_KEY", "").strip()


def _binding():
    if HARNESS_DIR not in sys.path:
        sys.path.insert(0, HARNESS_DIR)
    from map_demos import config, vision  # noqa: E402  read-only import
    return config, vision


def credential_mode():
    if _key():
        return "personal_key"
    if os.environ.get("GPIOAGENT_ALLOW_DEVICE_BINDING", "1") == "1":
        try:
            config, _ = _binding()
            if config.has_credentials():
                return "device_binding"
        except Exception:
            pass
    return None


def chat_image(jpeg, prompt, model, max_tokens=16):
    key = _key()
    if key:
        payload = {"model": model, "max_tokens": max_tokens, "temperature": 0.0, "stream": False,
                   "messages": [{"role": "user", "content": [
                       {"type": "text", "text": prompt},
                       {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + base64.b64encode(jpeg).decode()}}]}]}
        req = urllib.request.Request(API_BASE + "/v1/chat/completions", data=json.dumps(payload).encode(), method="POST",
                                     headers={"Content-Type": "application/json", "Authorization": "Bearer " + key})
        last = None
        for _ in range(2):
            try:
                with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
                    return json.load(r)["choices"][0]["message"]["content"]
            except urllib.error.HTTPError as e:
                raise RuntimeError("MAP HTTP %s: %s" % (e.code, e.read()[:300].decode("utf-8", "replace")))
            except (urllib.error.URLError, TimeoutError, OSError) as e:
                last = e
                time.sleep(0.5)
        raise RuntimeError("MAP network error: %r" % (last,))
    if credential_mode() == "device_binding":
        config, vision = _binding()
        c = config.credentials()
        return vision.describe_jpeg(c.api_key, jpeg, prompt, signer=c.signer, model=model)
    raise RuntimeError("no MAP credential: set MAP_API_KEY in /root/gpioagent/gpioagent.env or bind the board by QR")
