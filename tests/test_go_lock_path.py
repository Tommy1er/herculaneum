"""GO lock bound to the real scoring path (mandate of 18/12, #53): a freeze whose config says
"go_lock": "required" cannot be scored outside ``scripts/go_lock.py evaluate``."""
import datetime as dt
import importlib.util
import json
import platform
from pathlib import Path

import pytest
from test_multiregion import TWO, build

from herculaneum import engine
from herculaneum import go_lock as gl
from herculaneum import multiregion as mr

ROOT = Path(__file__).resolve().parents[1]
GO_URL = "https://github.com/Tommy1er/herculaneum/issues/53#issuecomment-1"


def _cli(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture
def bound(tmp_path, monkeypatch):
    """A real multi-region freeze bound to the lock, with a validated record and the Director's GO."""
    monkeypatch.setattr(engine, "git_dirty", lambda: False)
    cfg = build(tmp_path, TWO)
    cfg["go_lock"] = "required"
    regions = mr.load_regions(cfg, tmp_path)
    frozen = mr.freeze(regions, cfg)
    frozen["code_dirty_at_freeze"] = False
    data = {r.region_id: r.data.sha256 for r in regions}
    common = {"code_root": ROOT, "data_sha256": data, "maps_manifest_sha256": None}
    rec = gl.prepare(frozen, author="Claude", host=platform.node(), ledger=tmp_path / "ledger", **common)
    t = dt.datetime.now(dt.timezone.utc)
    rec["validation"] = gl.validate(rec, frozen, validator="GLM",
                                    utc=(t - dt.timedelta(seconds=20)).strftime(gl._UTC), **common)
    rec["director_go"] = {"by": "Abdoulaye", "utc": (t - dt.timedelta(seconds=10)).strftime(gl._UTC),
                          "reference": GO_URL}
    return {"cfg": cfg, "frozen": frozen, "rec": rec, "common": common, "tmp": tmp_path}


def _score_with(b, fn):
    """run_once with a custom scoring callable (receives out and the pass)."""
    return gl.run_once(b["rec"], b["frozen"], fn, out=b["tmp"] / "scores.json", ledger_dir=b["tmp"] / "ledger",
                       director="Abdoulaye", git_dirty=lambda: False, **b["common"])


def _regions(b, archive="full"):
    return mr.load_regions(b["cfg"], b["tmp"], archive)


class _Boom(Exception):
    pass


def test_direct_evaluate_refused_before_any_score(bound, monkeypatch):
    def no_score(*a, **k):
        raise _Boom("a score was computed")

    monkeypatch.setattr(mr, "_score", no_score)
    with pytest.raises(gl.GoLockError, match="go_lock.py evaluate"):
        mr.evaluate(_regions(bound), bound["frozen"], bound["tmp"] / "scores.json")
    with pytest.raises(gl.GoLockError, match="go_lock.py evaluate"):
        mr.evaluate(_regions(bound), bound["frozen"])  # no output file either
    assert not (bound["tmp"] / "scores.json").exists()


def test_run_multiregion_cli_evaluate_refused(bound):
    fz = bound["tmp"] / "frozen.json"
    fz.write_text(json.dumps(bound["frozen"]), encoding="utf-8")
    with pytest.raises(gl.GoLockError, match="direct evaluation refused"):
        _cli("run_multiregion").main(["evaluate", "--frozen", str(fz), "--data-dir", str(bound["tmp"]),
                                      "--out", str(bound["tmp"] / "scores.json")])
    assert not (bound["tmp"] / "scores.json").exists()
    assert not (bound["tmp"] / "ledger").exists()


def test_single_window_engine_refuses_bound_config(bound):
    with pytest.raises(gl.GoLockError, match="single-window engine"):
        engine.evaluate(None, {"config": {"go_lock": "required"}}, bound["tmp"] / "s.json")
    with pytest.raises(gl.GoLockError):
        engine.freeze(None, {"go_lock": "required", "split": {}})


def test_pass_from_run_once_scores_and_is_recorded(bound):
    result = _score_with(bound, lambda out, p: mr.evaluate(_regions(bound), bound["frozen"], out, go_pass=p))
    claim = bound["tmp"] / "ledger" / f"{bound['frozen']['experiment']}.claim.json"
    assert result["go_lock"]["claim_sha256"] == engine.file_sha256(claim)
    assert json.loads((bound["tmp"] / "scores.json").read_text(encoding="utf-8"))["go_lock"] == result["go_lock"]


def test_pass_cannot_score_another_output(bound):
    def other(out, p):
        mr.evaluate(_regions(bound), bound["frozen"], out.with_name("elsewhere.json"), go_pass=p)

    with pytest.raises(gl.GoLockError, match="claimed for"):
        _score_with(bound, other)
    assert not (bound["tmp"] / "elsewhere.json").exists()


def test_pass_cannot_score_another_freeze(bound):
    other = json.loads(json.dumps(bound["frozen"]))
    first = next(iter(other["selected"]))
    other["selected"][first]["threshold"] += 1e-3

    with pytest.raises(gl.GoLockError, match="another freeze"):
        _score_with(bound, lambda out, p: mr.evaluate(_regions(bound), other, out, go_pass=p))


def test_pass_refused_once_its_claim_is_altered(bound):
    def tamper(out, p):
        p.claim_path.write_text(p.claim_path.read_text(encoding="utf-8") + " ", encoding="utf-8")
        mr.evaluate(_regions(bound), bound["frozen"], out, go_pass=p)

    with pytest.raises(gl.GoLockError, match="differs from the claim"):
        _score_with(bound, tamper)


def test_pass_refused_once_its_claim_is_removed(bound):
    def remove(out, p):
        p.claim_path.unlink()
        mr.evaluate(_regions(bound), bound["frozen"], out, go_pass=p)

    with pytest.raises(gl.GoLockError, match="unreadable"):
        _score_with(bound, remove)


def test_pass_refused_once_a_result_is_recorded(bound):
    def done_first(out, p):
        p.done_path.write_text("{}", encoding="utf-8")
        mr.evaluate(_regions(bound), bound["frozen"], out, go_pass=p)

    with pytest.raises(gl.GoLockError, match="already scored"):
        _score_with(bound, done_first)


def test_lookalike_pass_refused(bound):
    class Fake:
        def check(self, frozen, out):
            return {}

    with pytest.raises(gl.GoLockError, match="direct evaluation refused"):
        mr.evaluate(_regions(bound), bound["frozen"], bound["tmp"] / "scores.json", go_pass=Fake())


def test_unbound_freeze_still_scores_directly_and_rejects_a_pass(tmp_path, monkeypatch):
    """Cycle-1 freezes (no "go_lock") keep working; a pass given for them is a mistake."""
    monkeypatch.setattr(engine, "git_dirty", lambda: False)
    cfg = build(tmp_path, TWO)
    regions = mr.load_regions(cfg, tmp_path)
    frozen = mr.freeze(regions, cfg)
    result = mr.evaluate(regions, frozen, tmp_path / "s.json")
    assert "go_lock" not in result
    fake = gl.LockPass(experiment=frozen["experiment"], frozen_sha256=mr.frozen_digest(frozen),
                       out=tmp_path / "t.json", claim_path=tmp_path / "c", done_path=tmp_path / "d",
                       claim_sha256="0" * 64)
    with pytest.raises(gl.GoLockError, match="no \"go_lock\""):
        mr.evaluate(regions, frozen, tmp_path / "t.json", go_pass=fake)


def test_lock_refuses_an_unbound_freeze(tmp_path, monkeypatch):
    monkeypatch.setattr(engine, "git_dirty", lambda: False)
    cfg = build(tmp_path, TWO)
    regions = mr.load_regions(cfg, tmp_path)
    frozen = mr.freeze(regions, cfg)
    data = {r.region_id: r.data.sha256 for r in regions}
    with pytest.raises(gl.GoLockError, match="must say"):
        gl.prepare(frozen, author="Claude", code_root=ROOT, data_sha256=data, maps_manifest_sha256=None,
                   host="vm", ledger=tmp_path / "ledger")


@pytest.mark.parametrize("value", ["Required", "yes", True, 1, None, ""])
def test_misspelt_go_lock_value_fails_at_freeze(tmp_path, value):
    cfg = build(tmp_path, TWO)
    cfg["go_lock"] = value
    with pytest.raises(gl.GoLockError, match="must be"):
        mr.freeze(mr.load_regions(cfg, tmp_path), cfg)
    with pytest.raises(gl.GoLockError, match="must be"):
        gl.required(cfg)


def test_required_is_false_only_when_absent():
    assert gl.required({}) is False
    assert gl.required({"go_lock": "required"}) is True
    with pytest.raises(gl.GoLockError):
        gl.required(None)
