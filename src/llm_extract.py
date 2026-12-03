"""Extract cost evidence from source documents and score it against verified gold rows."""

import argparse
import json
import logging
import math
import os
import re
from copy import deepcopy
from dataclasses import dataclass
from datetime import UTC, date, datetime
from decimal import Decimal, DecimalException
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Protocol, runtime_checkable

import pandas as pd
import requests
from scipy.stats import beta

PROMPT_PATH = Path(__file__).with_name("prompts") / "extract_v1.txt"
DEFAULT_CACHE_PATH = Path(__file__).resolve().parents[1] / "data/llm/extractions.json"
SOURCES_DIR = DEFAULT_CACHE_PATH.parent / "sources"
COST_REL_TOLERANCE = Decimal("0.05")
YEAR_TOLERANCE = 1

_LOGGER = logging.getLogger(__name__)
_DATE_FIELDS = ("start_date", "end_date", "cost_year")
_DATE_PATTERN = r"^[0-9]{4}(-[0-9]{2}-[0-9]{2})?$"
_JSON_TYPES = {
    "string": (str,),
    "number": (int, float),
    "integer": (int,),
    "null": (type(None),),
}
_PROPERTIES = {
    "project": {"type": "string"},
    "type": {"type": "string", "enum": ["lto", "new_build"]},
    "cost_value": {"type": ["number", "null"]},
    "currency": {"type": ["string", "null"]},
    "cost_year": {"type": ["integer", "null"], "minimum": 1950, "maximum": 2100},
    "scope": {"type": ["string", "null"]},
    "start_date": {"type": ["string", "null"], "pattern": _DATE_PATTERN},
    "end_date": {"type": ["string", "null"], "pattern": _DATE_PATTERN},
    "page": {"type": ["string", "null"]},
    "quote": {"type": "string", "minLength": 1, "pattern": r"\S"},
}
SCHEMA = {"type": "object", "properties": _PROPERTIES, "required": list(_PROPERTIES)}


@runtime_checkable
class LLMClient(Protocol):
    def complete(self, prompt: str, schema: dict, doc_id: str) -> dict: ...


class StubClient:
    """Return canned document answers for offline use."""

    serving_model = "stub"

    def __init__(self, canned: dict[str, dict]) -> None:
        self.canned = canned

    def complete(self, prompt: str, schema: dict, doc_id: str) -> dict:
        return deepcopy(self.canned[doc_id])


class OllamaClient:
    def __init__(
        self,
        model: str = "qwen2.5:7b",
        fallback_model: str = "llama3.1:8b",
        temperature: float = 0,
        host: str = "http://localhost:11434",
        timeout: float | None = None,
    ) -> None:
        # CPU-only inference of a 7B model can take several minutes per document.
        self.timeout = timeout or float(os.environ.get("OLLAMA_TIMEOUT", "900"))
        self.model = model
        self.fallback_model = fallback_model
        self.temperature = temperature
        self.host = host.rstrip("/")
        self.serving_model: str | None = None

    def complete(self, prompt: str, schema: dict, doc_id: str) -> dict:
        self.serving_model = None
        url = f"{self.host}/api/generate"
        requested_model = self.model
        payload = {
            "model": requested_model,
            "prompt": prompt,
            "format": schema,
            "options": {"temperature": self.temperature},
            "stream": False,
        }
        response = requests.post(url, json=payload, timeout=self.timeout)
        if response.status_code == 404 or (
            response.status_code >= 400 and "not found" in response.text.casefold()
        ):
            _LOGGER.info(
                "Model %s unavailable for %s. Trying %s.", self.model, doc_id, self.fallback_model
            )
            requested_model = self.fallback_model
            response = requests.post(
                url, json={**payload, "model": requested_model}, timeout=self.timeout
            )

        response.raise_for_status()
        answer = response.json()
        record = json.loads(answer["response"])
        if not isinstance(record, dict):
            raise ValueError("Ollama response must contain a JSON object")
        self.serving_model = answer.get("model") or requested_model
        return record


def make_client(kind: str, canned: dict[str, dict] | None = None) -> LLMClient:
    if kind == "stub":
        return StubClient({} if canned is None else canned)
    if kind == "ollama":
        return OllamaClient()
    raise ValueError(f"Unknown LLM client kind: {kind!r}")


def build_prompt(doc_text: str) -> str:
    return PROMPT_PATH.read_text(encoding="utf-8").format(document=doc_text)


def _valid_date(value: str) -> bool:
    if not re.fullmatch(_DATE_PATTERN, value):
        return False
    try:
        date.fromisoformat(f"{value}-01-01" if len(value) == 4 else value)
    except ValueError:
        return False
    return True


def validate(record: object) -> list[str]:
    """Return schema violations in field order."""
    if not isinstance(record, dict):
        return ["Expected an object"]

    errors = []
    for field in SCHEMA["required"]:
        if field not in record:
            errors.append(f"{field}: required")
            continue

        value = record[field]
        rule = _PROPERTIES[field]
        types = rule["type"]
        if isinstance(types, str):
            types = [types]
        if not any(type(value) in _JSON_TYPES[name] for name in types):
            errors.append(f"{field}: expected {' or '.join(types)}")
        elif value is None:
            continue
        elif "enum" in rule and value not in rule["enum"]:
            errors.append(f"{field}: expected one of {', '.join(rule['enum'])}")
        elif field == "cost_value" and isinstance(value, float) and not math.isfinite(value):
            errors.append(f"{field}: expected a finite number")
        elif field == "cost_year" and not rule["minimum"] <= value <= rule["maximum"]:
            errors.append(
                f"{field}: expected a year between {rule['minimum']} and {rule['maximum']}"
            )
        elif field in ("start_date", "end_date") and not _valid_date(value):
            errors.append(f"{field}: expected YYYY or YYYY-MM-DD")
        elif field == "quote" and not value.strip():
            errors.append(f"{field}: expected a non-empty quote")
    return errors


def extract_all(docs: dict[str, str], client: LLMClient) -> tuple[list[dict], list[dict]]:
    """Collect valid records and report failures for individual documents."""
    records = []
    invalid = []
    for doc_id, document in docs.items():
        prompt = build_prompt(document)
        raw = None
        try:
            raw = client.complete(prompt=prompt, schema=SCHEMA, doc_id=doc_id)
        except Exception as exc:
            errors = [f"{type(exc).__name__}: {exc}"]
        else:
            errors = validate(raw)

        if errors:
            _LOGGER.warning("Extraction failed for %s. %s", doc_id, ". ".join(errors))
            invalid.append({"doc_id": doc_id, "errors": errors, "raw": raw})
        else:
            serving_model = (
                getattr(client, "serving_model", None)
                or getattr(client, "model", None)
                or "unknown"
            )
            records.append({**raw, "doc_id": doc_id, "serving_model": serving_model})
    return records, invalid


def save_extractions(
    path: str | Path, records: list[dict], invalid: list[dict], model: str
) -> None:
    path = Path(path)
    cache = {
        "model": model,
        "created": datetime.now(UTC).isoformat(),
        "records": records,
        "invalid": invalid,
    }
    contents = json.dumps(cache, ensure_ascii=False, indent=2) + "\n"
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as handle:
        temporary_path = Path(handle.name)
        try:
            handle.write(contents)
            handle.close()
            temporary_path.replace(path)
        finally:
            temporary_path.unlink(missing_ok=True)


def load_extractions(path: str | Path = DEFAULT_CACHE_PATH) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def _year(value: object) -> int | None:
    match = re.match(r"[0-9]{4}", str(value).strip())
    return int(match[0]) if match else None


def field_matches(field: str, gold: object, pred: object) -> bool:
    if gold is None or pred is None:
        return gold is pred
    if field == "cost_value":
        try:
            expected = Decimal(str(gold))
            actual = Decimal(str(pred))
            return (
                expected.is_finite()
                and actual.is_finite()
                and abs(actual - expected) <= abs(expected) * COST_REL_TOLERANCE
            )
        except DecimalException:
            return False
    if field in _DATE_FIELDS:
        expected_year, actual_year = _year(gold), _year(pred)
        return (
            expected_year is not None
            and actual_year is not None
            and abs(actual_year - expected_year) <= YEAR_TOLERANCE
        )
    return " ".join(str(gold).casefold().split()) == " ".join(str(pred).casefold().split())


@dataclass(frozen=True)
class Accuracy:
    k: int
    n: int
    raw_accuracy: float
    mean: float
    ci95: tuple[float, float]

    def as_dict(self) -> dict:
        return {
            "k": self.k,
            "n": self.n,
            "n_verified": self.n,
            "status": "ok" if self.n else "insufficient_verified_data",
            "raw_accuracy": self.raw_accuracy if self.n else None,
            "mean": self.mean,
            "ci95": list(self.ci95),
        }


def score(predictions: list[dict], gold: pd.DataFrame) -> Accuracy:
    """Score verified fields and compute the Beta posterior for the match rate."""
    by_document = {record["doc_id"]: record for record in predictions}
    verified = gold["verified"].astype("string").str.strip().str.casefold().eq("yes")
    rows = gold.loc[verified, ["doc_id", "field", "value"]]
    k = 0
    for doc_id, field, value in rows.itertuples(index=False, name=None):
        record = by_document.get(doc_id, {})
        if field in record and field_matches(
            field, None if pd.isna(value) else value, record[field]
        ):
            k += 1

    n = len(rows)
    alpha, beta_shape = 1 + k, 1 + n - k
    lower, upper = beta.ppf((0.025, 0.975), alpha, beta_shape)
    return Accuracy(
        k, n, k / n if n else math.nan, alpha / (alpha + beta_shape), (float(lower), float(upper))
    )


def cross_check(assumptions_df: pd.DataFrame, extracted_df: pd.DataFrame) -> pd.DataFrame:
    return assumptions_df.merge(extracted_df[["name", "llm_value"]], on="name", how="left")


def refresh(sources_dir: str | Path, cache_path: str | Path, client: LLMClient) -> int:
    """Replace the extraction cache only when at least one source yields a valid record."""
    docs = {
        path.stem: path.read_text(encoding="utf-8")
        for path in sorted(Path(sources_dir).glob("*.txt"))
    }
    records, invalid = extract_all(docs, client)
    if not records:
        _LOGGER.error(
            "No valid extractions from %s. Cache left unchanged at %s.", sources_dir, cache_path
        )
        return 1
    model = getattr(client, "model", None) or records[0]["serving_model"]
    save_extractions(cache_path, records, invalid, model=model)
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Refresh cached cost extractions with local Ollama."
    )
    parser.add_argument("--refresh", action="store_true", help="Run Ollama on the source texts.")
    if not parser.parse_args(argv).refresh:
        parser.print_usage()
        return 0

    return refresh(SOURCES_DIR, DEFAULT_CACHE_PATH, OllamaClient())


if __name__ == "__main__":
    raise SystemExit(main())
