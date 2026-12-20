import json
from types import SimpleNamespace as NS

import pytest
from fastapi.testclient import TestClient

from compliance import cli, llm, rules
from compliance.analyse import DocumentError, analyse, read_document
from compliance.server import SAMPLES, app


def read(name):
    return (SAMPLES / name).read_text(encoding="utf-8")


def fake(*payloads):
    """Stands in for the OpenAI client and returns the given function-call arguments."""
    queue, seen = list(payloads), []

    def create(**kw):
        seen.append(kw)
        call = NS(function=NS(name="record_findings", arguments=queue.pop(0)))
        return NS(choices=[NS(message=NS(tool_calls=[call]))])
    return NS(chat=NS(completions=NS(create=create)), seen=seen)


def test_vendor_sample_finds_the_planted_risks():
    r = analyse(read("vendor_agreement.txt"), "rules")
    assert {x["category"] for x in r["risks"]} == {
        "Automatic renewal", "Late payment penalty", "Unlimited liability", "Personal data sharing",
        "Indefinite retention", "Late breach notification", "Unilateral change"}
    assert [(d["iso"], d["meaning"]) for d in r["dates"]] == [
        ("2026-03-01", "Effective date"), ("2028-02-28", "End or expiry date"), ("2027-11-30", "Deadline")]


def test_clean_policy_has_no_risks():
    assert analyse(read("clean_policy.txt"), "rules")["risk_score"] == 0


def test_offsets_point_at_the_quote():
    for p in SAMPLES.glob("*.txt"):
        r = analyse(p.read_text(encoding="utf-8"), "rules")
        for key in ("dates", "entities", "risks"):
            for x in r[key]:
                assert r["text"][x["start"]:x["end"]].lower() == x["quote"].lower()


@pytest.mark.parametrize("text,iso", [
    ("3rd of May 2026", "2026-05-03"), ("Sept 9, 2026", "2026-09-09"), ("25/12/2026", "2026-12-25"),
    ("03/04/2026", None), ("31 February 2026", None)])
def test_dates(text, iso):
    assert rules.extract(text).dates[0].iso == iso


def test_llm_call_is_forced_and_invented_quotes_are_rejected():
    c = fake(json.dumps({"dates": [], "entities": [{"quote": "Acme Ltd", "type": "organisation"},
                                                   {"quote": "Ghost Corp", "type": "organisation"},
                                                   {"quote": "x", "type": "not-a-type"}],
                         "risks": [{"quote": "pay   late", "category": "Payment", "severity": "low", "why": "w"}]}))
    r = analyse("Acme Ltd may pay\nlate.", "llm", client=c)
    assert [e["quote"] for e in r["entities"]] == ["Acme Ltd"]
    assert r["rejected_quotes"] == 1 and len(r["risks"]) == 1
    assert c.seen[0]["tool_choice"]["function"]["name"] == "record_findings"


def test_broken_json_from_the_model_is_survivable():
    assert analyse("hello", "llm", client=fake("{oops"))["risks"] == []


def test_chunks_lose_nothing():
    text = "Clause one. " * 3000
    parts = list(llm.chunks(text))
    assert "".join(parts) == text and max(map(len, parts)) <= llm.CHUNK


def test_bad_documents():
    with pytest.raises(DocumentError):
        read_document("a.pdf", b"not a pdf")
    with pytest.raises(DocumentError):
        read_document("a.exe", b"x")
    with pytest.raises(DocumentError):
        analyse("   ", "rules")


def test_cli_reports_and_exit_codes(tmp_path, capsys):
    assert cli.main([str(SAMPLES), "-o", str(tmp_path), "--engine", "rules"]) == 0
    assert len(list(tmp_path.glob("*.json"))) == 3
    assert cli.main([str(SAMPLES / "vendor_agreement.txt"), "--engine", "rules", "--fail-on", "high"]) == 2
    assert cli.main([str(tmp_path / "missing.txt"), "--engine", "rules"]) == 1


def test_api():
    c = TestClient(app)
    assert c.get("/").status_code == 200
    assert len(c.get("/api/info").json()["samples"]) == 3
    assert c.get("/api/samples/..%2Fpyproject.toml").status_code == 404
    assert c.post("/api/analyse", json={"text": read("security_memo.txt"), "engine": "rules"}).json()["risks"]
    assert c.post("/api/analyse", json={"text": ""}).status_code == 400
    assert c.post("/api/analyse-file?engine=rules", files={"file": ("a.txt", b"Effective 1 May 2026")}).json()["dates"]
