from fastapi.testclient import TestClient

import forgeai.api as api
from forgeai.llm import FakeLLM
from forgeai.settings import load_settings
from tests.fakes import responder
from tests.test_pipeline import FIX
from forgeai.pipeline import run_factory


def test_api_reads_runs_and_chats(tmp_path, monkeypatch):
    s = load_settings(env_path=None)
    run_dir = run_factory(FIX / "tiny_brief.md", FIX / "tiny_docs", llm=FakeLLM(s, responder), settings=s, runs_dir=tmp_path, run_name="api")
    monkeypatch.setattr(api, "RUNS", tmp_path)
    monkeypatch.setattr(api, "make_llm", lambda settings: FakeLLM(s, responder))
    c = TestClient(api.app)
    assert c.get("/runs").json()[0]["run_id"] == run_dir.name
    d = c.get(f"/runs/{run_dir.name}").json()
    assert d["scorecards"] and d["has_agent"]
    assert "ForgeAI run report" in c.get(f"/runs/{run_dir.name}/report").text
    assert c.get(f"/runs/{run_dir.name}/artifacts/eval_suite.json").status_code == 200
    assert c.get(f"/runs/{run_dir.name}/artifacts/../../etc/passwd").status_code == 404
    r = c.post(f"/agents/{run_dir.name}/chat", json={"question": "How many items can members borrow?"}).json()
    assert "answer" in r and r["sources"]
    assert c.get("/runs/..%2Fx").status_code in (400, 404)
