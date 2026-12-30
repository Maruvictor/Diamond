# SPDX-License-Identifier: MPL-2.0 OR GPL-2.0-or-later
"""Chat services for Diamond AI. Standard library only."""
import ipaddress
import json
import os
import re
import ssl
import tempfile
import urllib.error
import urllib.request
from pathlib import Path
from typing import NamedTuple
from urllib.parse import urlsplit

MAX_KEY = 512
MAX_REPLY = 60000
HISTORY = 20


class Service(NamedTuple):
    name: str
    style: str      # "anthropic" or "openai" request format
    url: str
    keys: str       # page where the owner creates a key
    model: str      # empty: choose from the service's own list


SERVICES = {
    "claude": Service("Claude", "anthropic", "https://api.anthropic.com/v1", "https://platform.claude.com/settings/keys", "claude-sonnet-5-6"),
    "mistral": Service("Mistral", "openai", "https://api.mistral.ai/v1", "https://console.mistral.ai/api-keys", "mistral-large-latest"),
    "openai": Service("ChatGPT (OpenAI)", "openai", "https://api.openai.com/v1", "https://platform.openai.com/api-keys", ""),
    "gemini": Service("Gemini", "openai", "https://generativelanguage.googleapis.com/v1beta/openai", "https://aistudio.google.com/apikey", ""),
    "grok": Service("Grok", "openai", "https://api.x.ai/v1", "https://console.x.ai", ""),
    "openrouter": Service("OpenRouter", "openai", "https://openrouter.ai/api/v1", "https://openrouter.ai/keys", ""),
    "custom": Service("My own server", "openai", "", "", ""),
}


class ChatError(Exception):
    """A message that is safe to show on screen."""


def server_url(text):
    """Accept HTTPS anywhere, and plain HTTP only inside a private network."""
    parts = urlsplit(text.strip().rstrip("/"))
    host = parts.hostname or ""
    if parts.username or parts.password or parts.query or parts.fragment or not host:
        return ""
    if parts.scheme == "http":
        try:
            address = ipaddress.ip_address(host)
            local = address.is_private or address.is_loopback
        except ValueError:
            local = host == "localhost" or host.endswith(".local")
        if not local:
            return ""
    elif parts.scheme != "https":
        return ""
    return parts.geturl()


def parse_keys(text):
    """Read 'service = key' lines. Unknown names and malformed keys are ignored."""
    found = {}
    for line in text.lstrip("\ufeff").splitlines():
        name, mark, value = line.partition("=")
        name, value = name.strip().lower(), value.strip().strip("\"'")
        if not mark or name.startswith("#") or not value or len(value) > MAX_KEY:
            continue
        if name == "custom.url":
            if server_url(value):
                found[name] = server_url(value)
        elif name in SERVICES and re.fullmatch(r"[\x21-\x7e]+", value):
            found[name] = value
    return found


class Settings:
    """Keys and model choices, in a folder that only this app can open."""
    def __init__(self, folder):
        self.path = Path(folder) / "settings.json"
        self.keys, self.models = {}, {}
        try:
            data = json.loads(self.path.read_text())
            self.keys = {k: v for k, v in data["keys"].items() if isinstance(v, str)}
            self.models = {k: v for k, v in data["models"].items() if isinstance(v, str)}
        except (OSError, ValueError, KeyError, AttributeError, TypeError):
            pass

    def save(self):
        temporary = None
        try:
            fd, temporary = tempfile.mkstemp(dir=self.path.parent)  # mode 0600
            with os.fdopen(fd, "w") as file:
                json.dump({"keys": self.keys, "models": self.models}, file)
                file.flush()
                os.fsync(file.fileno())
            os.replace(temporary, self.path)
            return True
        except OSError:
            if temporary:
                Path(temporary).unlink(missing_ok=True)
            return False

    def load_card(self, folders):
        """Copy keys from ai/keys.txt. Returns the names that changed."""
        changed = set()
        for folder in folders:
            try:
                with open(Path(folder) / "keys.txt", encoding="utf-8", errors="replace") as file:
                    found = parse_keys(file.read(16384))
            except OSError:
                continue
            for name, value in found.items():
                if self.keys.get(name) != value:
                    self.keys[name] = value
                    changed.add(name)
        return changed

    def ready(self, name):
        return bool(self.keys.get("custom.url" if name == "custom" else name))

    def model(self, name):
        return self.models.get(name) or SERVICES[name].model

    def base(self, name):
        return self.keys.get("custom.url", "") if name == "custom" else SERVICES[name].url


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    # Following a redirect would send the key to another address.
    def redirect_request(self, *args, **kwargs):
        return None


def _open(settings, name, path, body=None):
    key = settings.keys.get(name, "")
    headers = {"Content-Type": "application/json", "User-Agent": "Diamond-AI/1"}
    if SERVICES[name].style == "anthropic":
        headers.update({"x-api-key": key, "anthropic-version": "2023-06-01"})
    elif key:
        headers["Authorization"] = "Bearer " + key
    request = urllib.request.Request(settings.base(name) + path, headers=headers,
                                     data=None if body is None else json.dumps(body).encode())
    opener = urllib.request.build_opener(_NoRedirect, urllib.request.HTTPSHandler(context=ssl.create_default_context()))
    try:
        return opener.open(request, timeout=60)
    except urllib.error.HTTPError as error:
        with error:
            raise ChatError(_explain(error.code, error.read(8192), key)) from None
    except (OSError, ValueError) as error:
        raise ChatError(_network(error)) from None


def _network(error):
    reason = getattr(error, "reason", error)
    if isinstance(reason, ssl.SSLError):
        return "Secure connection failed. Check the date and time in Settings."
    if isinstance(reason, TimeoutError):
        return "The service took too long to answer. Try again."
    return "Cannot reach the service. Check Wi-Fi in Settings."


def _explain(code, raw, key):
    try:
        detail = json.loads(raw)
        if isinstance(detail, list):
            detail = detail[0]
        detail = detail.get("error", detail)
        detail = detail.get("message", "") if isinstance(detail, dict) else detail
        detail = detail if isinstance(detail, str) else ""
    except (ValueError, AttributeError, IndexError):
        detail = ""
    if key:
        detail = detail.replace(key, "[key]")
    lead = {401: "The key was not accepted.", 403: "This key has no access.",
            402: "This account needs API credit.", 404: "Model or address not found. Choose another model.",
            429: "Usage limit reached, or no API credit left."}.get(
                code, "The service is busy. Try again." if code >= 500 else f"Request refused ({code}).")
    return lead if code == 401 or not detail else f"{lead} {' '.join(detail.split())[:180]}"


def list_models(settings, name):
    path = "/models?limit=100" if SERVICES[name].style == "anthropic" else "/models"
    try:
        with _open(settings, name, path) as reply:
            data = json.loads(reply.read(4 << 20))
        names = {item["id"].removeprefix("models/") for item in data["data"] if isinstance(item.get("id"), str)}
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        raise ChatError("The model list could not be read. Try again.") from None
    # These entries cannot hold a text conversation.
    skip = re.compile(r"embed|tts|whisper|transcri|moderation|dall-e|image|audio|realtime|ocr|rerank|veo|imagen|sora", re.I)
    return sorted(n for n in names if not skip.search(n))


def recent(messages):
    """Limit the context. Conversations must start with the person."""
    messages = messages[-HISTORY:]
    while messages and messages[0]["role"] != "user":
        messages = messages[1:]
    return messages


def stream(settings, name, messages, stopped=lambda: False):
    """Yield pieces of the reply as they arrive."""
    anthropic = SERVICES[name].style == "anthropic"
    body = {"model": settings.model(name), "messages": recent(messages), "stream": True}
    if anthropic:
        body["max_tokens"] = 4096
    size, finished = 0, False
    try:
        with _open(settings, name, "/messages" if anthropic else "/chat/completions", body) as reply:
            for line in reply:
                if stopped():
                    return
                if not line.startswith(b"data:"):
                    continue
                payload = line[5:].strip()
                if payload == b"[DONE]":
                    return
                event = json.loads(payload)
                if event.get("error"):
                    raise ChatError(_explain(500, payload, settings.keys.get(name, "")))
                if anthropic:
                    delta = event.get("delta") or {}
                    text = delta.get("text", "") if event.get("type") == "content_block_delta" else ""
                    reason = delta.get("stop_reason") if event.get("type") == "message_delta" else None
                    finished = finished or event.get("type") == "message_stop"
                else:
                    choice = (event.get("choices") or [{}])[0]
                    text = (choice.get("delta") or {}).get("content") or ""
                    if isinstance(text, list):
                        text = "".join(p.get("text") or "" for p in text if p.get("type") == "text")
                    reason = choice.get("finish_reason")
                    finished = finished or bool(reason)
                if text:
                    size += len(text)
                    yield text
                if reason in ("max_tokens", "length") or size > MAX_REPLY:
                    yield "\n[Reply cut short by the length limit]"
                    return
                if reason == "refusal":
                    yield "\n[The service declined to continue]"
    except ChatError:
        raise
    except (OSError, ValueError, AttributeError, TypeError) as error:
        raise ChatError("The reply was interrupted. Try again." if size else _network(error)) from None
    if not finished:
        raise ChatError("The reply was interrupted. Try again.")
