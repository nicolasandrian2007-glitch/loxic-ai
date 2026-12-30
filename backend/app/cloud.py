"""AI models on the internet. Only used for projects where the user turned that on.

Everything given to ask_json leaves this computer. Nothing but ai.py may call it, because
that is where a project's permission is checked.
"""

import json
import re
from collections.abc import Callable
from dataclasses import asdict, dataclass
from datetime import date

import httpx
import jsonschema

from . import vault
from .db import connect
from .errors import AppError

# Fixed addresses: a project's text and the key go nowhere else.
SERVICES = {
    "groq": ("Groq", "https://api.groq.com/openai/v1"),
    "openrouter": ("OpenRouter", "https://openrouter.ai/api/v1"),
    "gemini": ("Google Gemini", "https://generativelanguage.googleapis.com/v1beta/openai"),
}
# US dollars per million tokens read and written, from the price pages on 2026-12-30.
# OpenRouter reports the real cost itself. A model that is not listed shows no estimate.
PRICES = {
    ("groq", "openai/gpt-oss-120b"): (0.33, 0.71),
    ("groq", "openai/gpt-oss-20b"): (0.17, 0.36),
    ("groq", "qwen/qwen3.8-27b"): (0.80, 4.00),
    ("gemini", "gemini-helium"): (1.50, 7.50),
    ("gemini", "gemini-4-hydrogen"): (1.50, 7.50),
    ("gemini", "gemini-3.8-flash"): (1.50, 7.50),  # Half of this until the end of 2026.
    ("gemini", "gemini-3.5-flash-lite"): (0.30, 2.50),
}
# Offered by Groq, and able to answer in a fixed form.
_GROQ_MODELS = ("openai/gpt-oss-120b", "openai/gpt-oss-20b", "qwen/qwen3.8-27b")
_NOT_FOR_TEXT = ("image", "live", "tts", "audio", "embedding", "transcribe", "veo", "robotics", "computer", "decision")
# Room to think, for models that cannot be told not to. It is counted as text they write.
THINKING = 1500
# A limit per minute can take a whole minute to pass.
LONGEST_WAIT = 65
WAITS = 3


@dataclass(frozen=True)
class Choice:
    service: str
    model: str
    # Whether the model thinks before it answers, which has to be kept short.
    thinks: bool = True

    @property
    def name(self) -> str:
        return SERVICES[self.service][0]


@dataclass(frozen=True)
class Model:
    id: str
    name: str
    free: bool
    price_in: float | None
    price_out: float | None
    thinks: bool


class Failed(Exception):
    """The cloud gave no usable answer. `lasting` means that asking again makes no sense now."""

    def __init__(self, reason: str, lasting: bool):
        super().__init__(reason)
        self.reason, self.lasting = reason, lasting


# Which project uses what


def choice_of(project_id: int) -> Choice | None:
    """The cloud model the user allowed for this project. None means: this computer only."""
    with connect() as db:
        row = db.execute(
            "SELECT data FROM cloud_projects JOIN api_keys USING (service) WHERE project_id = ?", (project_id,)
        ).fetchone()
    return Choice(**json.loads(row["data"])) if row else None


def allow(project_id: int, choice: Choice) -> None:
    with connect() as db:
        db.execute(
            "INSERT INTO cloud_projects (project_id, service, data) VALUES (?, ?, ?) "
            "ON CONFLICT (project_id) DO UPDATE SET service = excluded.service, data = excluded.data",
            (project_id, choice.service, json.dumps(asdict(choice))),
        )


def disallow(project_id: int) -> None:
    with connect() as db:
        db.execute("DELETE FROM cloud_projects WHERE project_id = ?", (project_id,))


def forget(service: str) -> None:
    """Remove the key. A new key later must not silently turn projects on again."""
    with connect() as db:
        db.execute("DELETE FROM cloud_projects WHERE service = ?", (service,))
    vault.delete(service)


# Asking


def _client(timeout: float) -> httpx.Client:
    # Redirects are not followed, so the text cannot be sent on to another address.
    return httpx.Client(timeout=httpx.Timeout(timeout, connect=10), follow_redirects=False)


def check_key(service: str, key: str) -> None:
    """Raises an error for the user unless the service accepts this key."""
    # OpenRouter shows its models to anyone, so those would prove nothing.
    path = "/key" if service == "openrouter" else "/models"
    _get(service, path, key)


def models(service: str) -> list[Model]:
    key = vault.key_of(service)
    if key is None:
        raise AppError(409, "Masukkan kunci API-nya dahulu.")
    found = []
    for item in _get(service, "/models", key).get("data", []):
        model_id = str(item.get("id", "")).removeprefix("models/")
        if service == "openrouter":
            can = item.get("supported_parameters") or []
            if "structured_outputs" not in can or model_id.startswith("~") or re.search(r":(?!free$)", model_id):
                continue
            prices = [round(float(item["pricing"][part]) * 1_000_000, 3) for part in ("prompt", "completion")]
            if min(prices) < 0:
                continue  # A router whose price depends on where it sends the question.
            found.append(Model(model_id, item.get("name") or model_id, max(prices) == 0, *prices, "reasoning" in can))
            continue
        if service == "groq" and model_id not in _GROQ_MODELS:
            continue
        if service == "gemini" and (
            not model_id.startswith("gemini-") or any(word in model_id for word in _NOT_FOR_TEXT)
        ):
            continue
        prices = PRICES.get((service, model_id), (None, None))
        found.append(Model(model_id, model_id, False, *prices, not model_id.startswith("qwen/")))
    return sorted(found, key=lambda model: (not model.free, _GROQ_MODELS.index(model.id) if service == "groq" else 0, model.name))


def _get(service: str, path: str, key: str) -> dict:
    name, address = SERVICES[service]
    try:
        with _client(20) as client:
            answer = client.get(address + path, headers={"Authorization": f"Bearer {key}"})
            if answer.status_code in (400, 401, 403):
                raise AppError(422, f"{name} menolak kunci ini. Periksa lagi, atau buat kunci baru.")
            data = answer.raise_for_status().json()
    except (httpx.HTTPError, ValueError):
        raise AppError(503, f"{name} tidak bisa dihubungi. Periksa internet Anda, lalu coba lagi.") from None
    return data if isinstance(data, dict) else {}


def ask_json(
    choice: Choice, instructions: str, question: str, answer_format: dict, max_tokens: int, wait: Callable[[float], bool]
) -> dict:
    """An answer that follows the JSON schema. `wait` pauses, and gives true if the user stopped."""
    try:
        key = vault.key_of(choice.service)
    except AppError as error:
        raise Failed(error.message, lasting=True) from None
    if key is None:
        raise Failed("kunci API-nya sudah dihapus", lasting=True)
    answer = None
    for exact in (True, False):
        body = _body(choice, instructions, question, answer_format, max_tokens, exact)
        answer = _post(choice, key, body, wait)
        if answer is not None:
            break
    if answer is None:
        raise Failed("permintaannya ditolak", lasting=False)
    _count(choice, answer.get("usage") or {})
    try:
        text = answer["choices"][0]["message"]["content"]
        # Without the exact form, some models put the answer between code marks.
        found = _fit(json.loads(re.sub(r"^\s*```(?:json)?|```\s*$", "", text)), answer_format)
        jsonschema.validate(found, answer_format)
    except (KeyError, IndexError, TypeError, ValueError, jsonschema.ValidationError):
        raise Failed("jawabannya tidak lengkap", lasting=False) from None
    return found


def _body(choice: Choice, instructions: str, question: str, answer_format: dict, max_tokens: int, exact: bool) -> dict:
    if not exact:
        # Not every model accepts every schema. Then it is asked in words, and the answer is checked.
        instructions += f"\n\nAnswer with JSON only, following this JSON schema:\n{json.dumps(answer_format)}"
    form = {"name": "answer", "strict": True, "schema": _strict(answer_format)}
    body = {
        "model": choice.model,
        "messages": [{"role": "system", "content": instructions}, {"role": "user", "content": question}],
        "response_format": {"type": "json_schema", "json_schema": form} if exact else {"type": "json_object"},
        "max_completion_tokens" if choice.service == "groq" else "max_tokens": max_tokens + THINKING * choice.thinks,
    }
    match choice.service:
        case "groq":
            body["temperature"] = 0
            body["reasoning_effort"] = "low" if choice.thinks else "none"
            if choice.thinks:
                body["include_reasoning"] = False
        case "openrouter":
            body["temperature"] = 0
            # Only companies that do not keep the text or train on it, and that can do what is asked.
            body["provider"] = {"data_collection": "deny", "require_parameters": exact}
            if choice.thinks:
                body["reasoning"] = {"effort": "low", "exclude": True}
        case "gemini":
            body["reasoning_effort"] = "low"
    return body


def _strict(schema: dict) -> dict:
    """The part of a schema that every service understands. What is lost, _fit and the check
    afterwards make up for."""
    kept = {key: schema[key] for key in ("type", "enum", "description") if key in schema}
    if "properties" in schema:
        kept["properties"] = {name: _strict(part) for name, part in schema["properties"].items()}
        kept |= {"required": list(schema["properties"]), "additionalProperties": False}
    if "items" in schema:
        kept["items"] = _strict(schema["items"])
    return kept


def _fit(value: object, schema: dict) -> object:
    """Cut off what is longer than allowed, as the local model does while it writes."""
    if isinstance(value, dict):
        parts = schema.get("properties", {})
        return {name: _fit(part, parts[name]) for name, part in value.items() if name in parts}
    if isinstance(value, list):
        return [_fit(part, schema.get("items", {})) for part in value[: schema.get("maxItems")]]
    if isinstance(value, str):
        return value[: schema.get("maxLength")]
    return value


def _post(choice: Choice, key: str, body: dict, wait: Callable[[float], bool]) -> dict | None:
    """The answer, or None if the service does not accept a request of this form."""
    for attempt in range(WAITS + 1):
        last = attempt == WAITS
        try:
            with _client(120) as client:
                answer = client.post(
                    SERVICES[choice.service][1] + "/chat/completions",
                    headers={"Authorization": f"Bearer {key}"}, json=body,
                )  # fmt: skip
        except httpx.ConnectError:
            raise Failed("tidak ada sambungan internet", lasting=True) from None
        except httpx.HTTPError:
            raise Failed("tidak merespons", lasting=True) from None
        match answer.status_code:
            case 200:
                try:
                    data = answer.json()
                except ValueError:
                    data = None
                if not isinstance(data, dict) or "error" in data:
                    raise Failed("jawabannya rusak", lasting=False)
                return data
            case 400 | 404 | 422:
                return None
            case 401 | 403:
                raise Failed("kunci API-nya ditolak", lasting=True)
            case 402:
                raise Failed("saldonya habis", lasting=True)
            case 413:
                raise Failed("teksnya terlalu panjang untuk paket Anda", lasting=False)
            case 429:
                pause = _pause(answer.headers)
                if last or pause > LONGEST_WAIT:
                    raise Failed("kuotanya habis", lasting=True)
            case _:
                pause = 3.0
                if attempt >= 1:
                    raise Failed("sedang terganggu", lasting=True)
        if wait(pause):
            raise Failed("dihentikan", lasting=True)
    return None


def _pause(headers: httpx.Headers) -> float:
    """Seconds until there is room again. A limit per minute is worth waiting for, one per day is not."""
    try:
        return max(float(headers.get("retry-after", "")), 1.0)
    except ValueError:
        return 15.0


# Counting


def _count(choice: Choice, usage: dict) -> None:
    def number(name: str) -> float:
        value = usage.get(name)
        return value if isinstance(value, int | float) else 0

    read, written = number("prompt_tokens"), number("completion_tokens")
    if choice.service == "openrouter":
        cost = number("cost")
    else:
        prices = PRICES.get((choice.service, choice.model))
        cost = (read * prices[0] + written * prices[1]) / 1_000_000 if prices else None
    with connect() as db:
        db.execute(
            "INSERT INTO cloud_usage (day, service, model, requests, tokens_in, tokens_out, cost) "
            "VALUES (?, ?, ?, 1, ?, ?, ?) ON CONFLICT (day, service, model) DO UPDATE SET "
            "requests = requests + 1, tokens_in = tokens_in + excluded.tokens_in, "
            "tokens_out = tokens_out + excluded.tokens_out, cost = cost + excluded.cost",
            (date.today().isoformat(), choice.service, choice.model, read, written, cost),
        )


def usage() -> list[dict]:
    """This month's use per model."""
    today = date.today().isoformat()
    with connect() as db:
        rows = db.execute(
            "SELECT service, model, SUM(requests) AS requests, SUM(tokens_in) AS tokens_in, "
            "SUM(tokens_out) AS tokens_out, SUM(cost) AS cost, "
            "SUM(CASE WHEN day = ? THEN requests ELSE 0 END) AS today "
            "FROM cloud_usage WHERE day >= ? GROUP BY service, model ORDER BY service, model",
            (today, today[:8] + "01"),
        )
        return [dict(row) for row in rows]
