import io
import json

import pytest
from docx import Document
from fastapi.testclient import TestClient

from intellicredit import samples
from intellicredit.api import app as api
from intellicredit.pipeline import GRAPH, LEVERS, RANK, all_evidence, counterfactuals, outcome, resolve, run, stream

NAMES = ["strong", "borderline", "fraud"]
client = TestClient(api)


@pytest.mark.parametrize("name, expected", [("strong", "approve"), ("borderline", "conditional"), ("fraud", "reject")])
def test_sample_outcomes(name, expected):
    assert outcome(run(samples.load(name))) == expected


def test_fraud_sample_is_rejected_for_the_right_reasons():
    found = {f.code for r in run(samples.load("fraud")).values() for f in r.flags}
    assert {"ITC_FRAUD_SUSPECTED", "CIRCULAR_TRADING_SUSPECTED", "BUYER_CONCENTRATION", "REPEATED_BOUNCES"} <= found


def test_committed_samples_match_the_generator():
    for name, data in samples.build().items():
        assert json.loads((samples.SAMPLES_DIR / f"{name}.json").read_text()) == data


def test_graph_runs_the_middle_agents_side_by_side():
    edges = {(e.source, e.target) for e in GRAPH.get_graph().edges}
    for name in ("financials", "gst", "bank", "diligence"):
        assert {("documents", name), (name, "risk")} <= edges
    order = [r.agent for r in stream(samples.load("strong"))]
    assert len(order) == 7 and order[0] == "documents" and order[-2:] == ["risk", "decision"]


@pytest.mark.parametrize("name", NAMES)
def test_every_figure_points_at_real_input(name):
    app = samples.load(name)
    for e in all_evidence(run(app)):
        if e.metric != "score":
            for path in e.sources:
                assert resolve(app, path), (e.metric, path)


def test_same_input_gives_the_same_answer():
    def clean(reports):
        return {k: r.model_dump() | {"details": {a: b for a, b in r.details.items() if a != "ms"}} for k, r in reports.items()}
    app = samples.load("borderline")
    assert clean(run(app)) == clean(run(app))


def test_counterfactuals_work_and_are_minimal():
    app = samples.load("borderline")
    before = RANK[outcome(run(app))]
    found = counterfactuals(app)
    assert found
    for c in found:
        change, _, _ = LEVERS[c["lever"]]
        assert RANK[outcome(run(change(app, c["size"])))] > before
        assert RANK[outcome(run(change(app, c["size"] * 0.9)))] == before


def test_no_counterfactual_can_buy_off_suspected_fraud():
    assert counterfactuals(samples.load("fraud")) == []


def test_api_round_trip():
    names = {s["id"] for s in client.get("/samples").json()}
    assert names == set(NAMES)
    app = client.get("/samples/borderline").json()
    whole = client.post("/appraise", json=app).json()
    lines = [json.loads(x) for x in client.post("/appraise/stream", json=app).text.splitlines()]
    assert [x["type"] for x in lines] == ["report"] * 7 + ["counterfactuals"]
    assert lines[-1]["items"] == whole["counterfactuals"]


def test_memo_is_a_word_file_with_the_decision():
    app = client.get("/samples/fraud").json()
    text = "\n".join(p.text for p in Document(io.BytesIO(client.post("/memo", json=app).content)).paragraphs)
    assert "Reject" in text and "Northgate Exim" in text


def test_bad_input_is_refused():
    app = client.get("/samples/strong").json()
    app["loan"]["amount"] = -5
    assert client.post("/appraise", json=app).status_code == 422
    assert client.get("/samples/..%2Fpyproject").status_code == 404
