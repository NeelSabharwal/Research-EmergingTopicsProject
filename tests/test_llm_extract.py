"""AC4.1 (critical), AC4.2: LLM adapter isolation, schema validation. Never calls Ollama."""

import pytest

from src import llm_extract as le

GOOD = {
    "project": "Flamanville 3",
    "type": "new_build",
    "cost_value": 13.2,
    "currency": "EUR",
    "cost_year": 2015,
    "scope": "overnight construction cost",
    "start_date": "2007",
    "end_date": "2024",
    "page": "12",
    "quote": "the cost of construction is now estimated at EUR 13.2 billion",
}


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    import requests

    def boom(*a, **k):
        raise AssertionError("network/Ollama must not be called in tests")

    monkeypatch.setattr(requests, "post", boom)
    monkeypatch.setattr(requests, "get", boom)


def test_stub_client_satisfies_protocol():
    client = le.StubClient({"doc1": GOOD})
    assert isinstance(client, le.LLMClient)
    out = client.complete(prompt="...doc1...", schema=le.SCHEMA, doc_id="doc1")
    assert out == GOOD


def test_make_client_stub_never_builds_ollama():
    assert isinstance(le.make_client("stub", canned={}), le.StubClient)


def test_ollama_client_defaults_are_spec_compliant():
    c = le.OllamaClient()  # constructing must not touch the network
    assert c.model == "qwen2.5:7b"
    assert c.fallback_model == "llama3.1:8b"
    assert c.temperature == 0


def test_prompt_is_loaded_from_prompts_dir_and_includes_document():
    prompt = le.build_prompt("SOME DOCUMENT TEXT")
    assert "SOME DOCUMENT TEXT" in prompt
    assert le.PROMPT_PATH.parent.name == "prompts"
    assert le.PROMPT_PATH.exists()


def test_schema_fields():
    required = set(le.SCHEMA["required"])
    assert {
        "project",
        "type",
        "cost_value",
        "currency",
        "cost_year",
        "scope",
        "start_date",
        "end_date",
        "page",
        "quote",
    } <= required
    assert set(le.SCHEMA["properties"]["type"]["enum"]) == {"lto", "new_build"}


def test_validate_accepts_good_record():
    assert le.validate(GOOD) == []


@pytest.mark.parametrize(
    "bad",
    [
        {**GOOD, "type": "refurb"},
        {k: v for k, v in GOOD.items() if k != "quote"},
        {**GOOD, "cost_value": "lots"},
        {**GOOD, "cost_year": 1800},
    ],
)
def test_validate_rejects_bad_records(bad):
    assert le.validate(bad) != []


def test_extract_all_logs_invalid_answers_instead_of_dropping():
    docs = {"doc1": "text one", "doc2": "text two"}
    client = le.StubClient({"doc1": GOOD, "doc2": {**GOOD, "type": "oops"}})
    records, invalid = le.extract_all(docs, client)
    assert [r["doc_id"] for r in records] == ["doc1"]
    assert len(invalid) == 1
    assert invalid[0]["doc_id"] == "doc2"
    assert invalid[0]["errors"]
    assert invalid[0]["raw"]["type"] == "oops"


def test_load_cached_extractions_roundtrip(tmp_path):
    path = tmp_path / "extractions.json"
    le.save_extractions(path, [{**GOOD, "doc_id": "doc1"}], [], model="stub")
    data = le.load_extractions(path)
    assert data["records"][0]["project"] == "Flamanville 3"
    assert data["model"] == "stub"


def test_refresh_with_zero_successes_keeps_cache_and_fails(tmp_path, monkeypatch):
    cache = tmp_path / "extractions.json"
    cache.write_text('{"model": "old", "records": [{"doc_id": "x"}], "invalid": []}')
    src = tmp_path / "sources"
    src.mkdir()
    (src / "d1.txt").write_text("text")
    failing = le.StubClient({})  # every document raises / is missing
    code = le.refresh(sources_dir=src, cache_path=cache, client=failing)
    assert code != 0
    assert '"old"' in cache.read_text()


def test_records_store_serving_model():
    client = le.StubClient({"doc1": GOOD})
    records, _ = le.extract_all({"doc1": "t"}, client)
    assert records[0]["serving_model"] == "stub"
