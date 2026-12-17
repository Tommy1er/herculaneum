"""GO lock (T32/T35): every mutation of the freeze, config, code, data, record or ledger refuses the run."""
import copy
import datetime as dt
import json

import pytest

from herculaneum import go_lock as gl

SHA_A = "a" * 64
SHA_B = "b" * 64
T_VAL = "2026-12-18T10:00:00Z"
T_GO = "2026-12-18T11:00:00Z"
NOW = dt.datetime(2026, 12, 18, 12, 0, tzinfo=dt.timezone.utc)


@pytest.fixture
def code_root(tmp_path):
    root = tmp_path / "repo"
    (root / "src" / "herculaneum").mkdir(parents=True)
    (root / "scripts").mkdir()
    # bytes, not text: on Windows write_text would already turn "\n" into "\r\n"
    (root / "src" / "herculaneum" / "m.py").write_bytes(b"x = 1\n")
    (root / "scripts" / "run.py").write_bytes(b"print(1)\n")
    return root


@pytest.fixture
def frozen():
    return {"experiment": "H003-cycle2", "code_commit_at_freeze": "c" * 40, "code_dirty_at_freeze": False,
            "config": {"experiment": "H003-cycle2", "seed": 1},
            "external_maps_manifest_sha256": None,
            "regions": [{"region_id": "R1", "data_sha256": SHA_A}, {"region_id": "R2", "data_sha256": SHA_B}],
            "selected": {"m": {"threshold": 0.5}}}


DATA = {"R1": SHA_A, "R2": SHA_B}


def make_record(frozen, code_root):
    rec = gl.prepare(frozen, author="Claude", code_root=code_root, data_sha256=DATA, maps_manifest_sha256=None)
    rec["validation"] = gl.validate(rec, frozen, validator="GLM", utc=T_VAL, code_root=code_root,
                                    data_sha256=DATA, maps_manifest_sha256=None)
    rec["director_go"] = {"by": "Abdoulaye", "utc": T_GO, "reference": "#53 comment 1"}
    return rec


def run(rec, frozen, code_root, tmp_path, *, data=DATA, manifest=None, dirty=False, director="Abdoulaye",
        out_name="scores.json"):
    calls = []

    def score(out):
        calls.append(out)
        out.write_text(json.dumps({"ok": True}), encoding="utf-8")
        return {"ok": True}

    result = gl.run_once(rec, frozen, score, out=tmp_path / out_name, ledger_dir=tmp_path / "ledger",
                         director=director, code_root=code_root, data_sha256=data,
                         maps_manifest_sha256=manifest, git_dirty=lambda: dirty, clock=lambda: NOW)
    return result, calls


def test_valid_record_scores_once(frozen, code_root, tmp_path):
    rec = make_record(frozen, code_root)
    result, calls = run(rec, frozen, code_root, tmp_path)
    assert result == {"ok": True} and len(calls) == 1
    done = json.loads((tmp_path / "ledger" / "H003-cycle2.done.json").read_text(encoding="utf-8"))
    claim = json.loads((tmp_path / "ledger" / "H003-cycle2.claim.json").read_text(encoding="utf-8"))
    assert done["output_file"] == "scores.json" and claim["started_utc"] == "2026-12-18T12:00:00Z"
    assert claim["frozen_sha256"] == gl.canonical_sha256(frozen)


def test_second_run_refused_even_with_another_output(frozen, code_root, tmp_path):
    rec = make_record(frozen, code_root)
    run(rec, frozen, code_root, tmp_path)
    with pytest.raises(gl.GoLockError, match="already scored"):
        run(rec, frozen, code_root, tmp_path, out_name="other.json")


def test_failed_scoring_uses_the_pass(frozen, code_root, tmp_path):
    rec = make_record(frozen, code_root)

    def boom(out):
        raise RuntimeError("crash after reading the test")

    with pytest.raises(RuntimeError):
        gl.run_once(rec, frozen, boom, out=tmp_path / "s.json", ledger_dir=tmp_path / "ledger",
                    director="Abdoulaye", code_root=code_root, data_sha256=DATA, maps_manifest_sha256=None,
                    git_dirty=lambda: False, clock=lambda: NOW)
    with pytest.raises(gl.GoLockError, match="single pass is already used"):
        run(rec, frozen, code_root, tmp_path, out_name="s2.json")


def test_scoring_that_writes_nothing_is_refused_and_uses_the_pass(frozen, code_root, tmp_path):
    rec = make_record(frozen, code_root)
    with pytest.raises(gl.GoLockError, match="did not write"):
        gl.run_once(rec, frozen, lambda out: {}, out=tmp_path / "s.json", ledger_dir=tmp_path / "ledger",
                    director="Abdoulaye", code_root=code_root, data_sha256=DATA, maps_manifest_sha256=None,
                    git_dirty=lambda: False, clock=lambda: NOW)
    with pytest.raises(gl.GoLockError):
        run(rec, frozen, code_root, tmp_path, out_name="s2.json")


def test_existing_output_refused(frozen, code_root, tmp_path):
    rec = make_record(frozen, code_root)
    (tmp_path / "scores.json").write_text("{}", encoding="utf-8")
    with pytest.raises(gl.GoLockError, match="already exists"):
        run(rec, frozen, code_root, tmp_path)
    assert not (tmp_path / "ledger").exists()


# ---- mutations of what is present at run time (record unchanged) ----

def _mutate_frozen_threshold(f, root):
    f["selected"]["m"]["threshold"] = 0.51


def _mutate_config(f, root):
    f["config"]["seed"] = 2


def _mutate_commit(f, root):
    f["code_commit_at_freeze"] = "d" * 40


def _mutate_code(f, root):
    (root / "src" / "herculaneum" / "m.py").write_text("x = 2\n", encoding="utf-8")


def _add_code_file(f, root):
    (root / "scripts" / "extra.py").write_text("pass\n", encoding="utf-8")


def _dirty_freeze(f, root):
    f["code_dirty_at_freeze"] = True


@pytest.mark.parametrize("mutate", [_mutate_frozen_threshold, _mutate_config, _mutate_commit, _mutate_code,
                                    _add_code_file, _dirty_freeze])
def test_present_state_mutation_refused(frozen, code_root, tmp_path, mutate):
    rec = make_record(frozen, code_root)
    mutate(frozen, code_root)
    with pytest.raises(gl.GoLockError):
        run(rec, frozen, code_root, tmp_path)
    assert not (tmp_path / "ledger").exists()  # refused before any claim


def test_crlf_checkout_has_the_same_code_digest(code_root):
    before = gl.code_digest(code_root)
    p = code_root / "src" / "herculaneum" / "m.py"
    assert p.read_bytes() == b"x = 1\n"
    p.write_bytes(b"x = 1\r\n")
    assert gl.code_digest(code_root) == before


@pytest.mark.parametrize("kw", [
    {"data": {"R1": SHA_A, "R2": SHA_A}},
    {"data": {"R1": SHA_A}},
    {"data": {"R1": SHA_A, "R2": SHA_B, "R3": SHA_A}},
    {"manifest": "e" * 64},
    {"dirty": True},
    {"dirty": None},
    {"director": "GLM"},
])
def test_run_time_mismatch_refused(frozen, code_root, tmp_path, kw):
    rec = make_record(frozen, code_root)
    with pytest.raises(gl.GoLockError):
        run(rec, frozen, code_root, tmp_path, **kw)
    assert not (tmp_path / "ledger").exists()


# ---- mutations of the record ----

def _r(path, value):
    def m(rec):
        obj = rec
        for k in path[:-1]:
            obj = obj[k]
        if value is _DELETE:
            del obj[path[-1]]
        else:
            obj[path[-1]] = value
    return m


_DELETE = object()

RECORD_MUTATIONS = {
    "schema": _r(["schema"], "herculaneum-go-lock/0"),
    "experiment": _r(["experiment"], "H003-cycle1"),
    "no_author": _r(["author"], ""),
    "extra_field": _r(["comment"], "trust me"),
    "no_validation": _r(["validation"], None),
    "self_validation": _r(["validation", "by"], "Claude"),
    "validation_digest": _r(["validation", "recomputed", "code_sha256"], "f" * 64),
    "prepared_digest": _r(["prepared", "frozen_sha256"], "f" * 64),
    "prepared_not_sha": _r(["prepared", "config_sha256"], "abc"),
    "prepared_missing_key": _r(["prepared", "data_sha256"], _DELETE),
    "validation_bad_utc": _r(["validation", "utc"], "18/12/2026 10:00"),
    "no_go": _r(["director_go"], None),
    "go_by_other": _r(["director_go", "by"], "ChatGPT"),
    "go_no_reference": _r(["director_go", "reference"], " "),
    "go_before_validation": _r(["director_go", "utc"], "2026-12-18T09:00:00Z"),
    "go_in_future": _r(["director_go", "utc"], "2026-12-19T09:00:00Z"),
    "go_extra_field": _r(["director_go", "scope"], "all tests"),
}


@pytest.mark.parametrize("name", sorted(RECORD_MUTATIONS))
def test_record_mutation_refused(frozen, code_root, tmp_path, name):
    rec = make_record(frozen, code_root)
    RECORD_MUTATIONS[name](rec)
    with pytest.raises(gl.GoLockError):
        run(rec, frozen, code_root, tmp_path)
    assert not (tmp_path / "ledger").exists()


def test_validation_refuses_author_and_mismatch(frozen, code_root):
    rec = gl.prepare(frozen, author="Claude", code_root=code_root, data_sha256=DATA, maps_manifest_sha256=None)
    with pytest.raises(gl.GoLockError, match="other than the author"):
        gl.validate(rec, frozen, validator="Claude", utc=T_VAL, code_root=code_root, data_sha256=DATA,
                    maps_manifest_sha256=None)
    with pytest.raises(gl.GoLockError, match="data_sha256"):
        gl.validate(rec, frozen, validator="GLM", utc=T_VAL, code_root=code_root,
                    data_sha256={"R1": SHA_B, "R2": SHA_B}, maps_manifest_sha256=None)


def test_unexpected_error_fails_closed(frozen, code_root, tmp_path):
    rec = make_record(frozen, code_root)
    broken = copy.deepcopy(frozen)
    del broken["regions"]
    with pytest.raises(gl.GoLockError, match="lock check failed"):
        run(rec, broken, code_root, tmp_path)


def test_bad_experiment_name_cannot_escape_ledger(frozen, code_root, tmp_path):
    with pytest.raises(gl.GoLockError):
        gl.ledger_paths(tmp_path, "../H003")


def test_digest_matches_engine_frozen_digest(frozen):
    from herculaneum import engine
    assert gl.canonical_sha256(frozen) == engine.frozen_digest(frozen)


def _consistent_record(frozen, code_root, data, manifest):
    """Record prepared and validated on the same wrong inputs: only the checks against the freeze catch it."""
    rec = gl.prepare(frozen, author="Claude", code_root=code_root, data_sha256=data, maps_manifest_sha256=manifest)
    rec["validation"] = gl.validate(rec, frozen, validator="GLM", utc=T_VAL, code_root=code_root,
                                    data_sha256=data, maps_manifest_sha256=manifest)
    rec["director_go"] = {"by": "Abdoulaye", "utc": T_GO, "reference": "#53 comment 1"}
    return rec


def test_data_not_the_frozen_data_refused_even_if_record_agrees(frozen, code_root, tmp_path):
    data = {"R1": SHA_B, "R2": SHA_B}
    rec = _consistent_record(frozen, code_root, data, None)
    with pytest.raises(gl.GoLockError, match="frozen regions"):
        run(rec, frozen, code_root, tmp_path, data=data)


def test_maps_not_the_frozen_maps_refused_even_if_record_agrees(frozen, code_root, tmp_path):
    rec = _consistent_record(frozen, code_root, DATA, "e" * 64)
    with pytest.raises(gl.GoLockError, match="manifest"):
        run(rec, frozen, code_root, tmp_path, manifest="e" * 64)


def test_freeze_from_dirty_tree_refused_even_if_record_agrees(frozen, code_root, tmp_path):
    frozen["code_dirty_at_freeze"] = None
    rec = _consistent_record(frozen, code_root, DATA, None)
    with pytest.raises(gl.GoLockError, match="clean tree"):
        run(rec, frozen, code_root, tmp_path)


# ------------------------------------------------------ CLI end to end ---

def test_cli_prepare_validate_verify_evaluate_once(tmp_path, monkeypatch):
    """The CLI chain on a real multi-region freeze: one scoring, then every rerun refused."""
    import importlib.util
    from pathlib import Path

    from herculaneum import engine
    from herculaneum import multiregion as mr
    from test_multiregion import TWO, build

    root = Path(__file__).resolve().parents[1]
    spec = importlib.util.spec_from_file_location("go_lock_cli", root / "scripts" / "go_lock.py")
    cli = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(cli)
    monkeypatch.setattr(engine, "git_dirty", lambda: False)  # the CI checkout is clean; a dev tree may not be

    cfg = build(tmp_path, TWO)
    frozen = mr.freeze(mr.load_regions(cfg, tmp_path), cfg)
    frozen["code_dirty_at_freeze"] = False
    fz = tmp_path / "frozen.json"
    fz.write_text(json.dumps(frozen), encoding="utf-8")
    rec = tmp_path / "go.json"
    base = ["--frozen", str(fz), "--data-dir", str(tmp_path)]
    assert cli.main(["prepare", *base, "--author", "Claude", "--out", str(rec)]) == 0
    with pytest.raises(gl.GoLockError, match="validation missing"):
        cli.main(["verify", *base, "--record", str(rec), "--director", "Abdoulaye"])
    with pytest.raises(gl.GoLockError):
        cli.main(["validate", *base, "--record", str(rec), "--validator", "Claude"])  # author cannot validate
    assert cli.main(["validate", *base, "--record", str(rec), "--validator", "GLM"]) == 0
    record = json.loads(rec.read_text(encoding="utf-8"))
    record["director_go"] = {"by": "Abdoulaye", "utc": record["validation"]["utc"], "reference": "#53"}
    rec.write_text(json.dumps(record), encoding="utf-8")
    assert cli.main(["verify", *base, "--record", str(rec), "--director", "Abdoulaye"]) == 0

    ev = ["evaluate", *base, "--record", str(rec), "--director", "Abdoulaye", "--ledger", str(tmp_path / "ledger")]
    assert cli.main([*ev, "--out", str(tmp_path / "scores.json")]) == 0
    scores = json.loads((tmp_path / "scores.json").read_text(encoding="utf-8"))
    assert scores["frozen_sha256"] == mr.frozen_digest(frozen)
    done = json.loads((tmp_path / "ledger" / f"{frozen['experiment']}.done.json").read_text(encoding="utf-8"))
    assert done["output_sha256"] == engine.file_sha256(tmp_path / "scores.json")
    with pytest.raises(gl.GoLockError):
        cli.main([*ev, "--out", str(tmp_path / "scores2.json")])  # one pass
    assert not (tmp_path / "scores2.json").exists()


@pytest.mark.parametrize("who", ["author", "validator"])
def test_director_cannot_be_author_or_validator(frozen, code_root, tmp_path, who):
    """Even when the expected director is named, the GO cannot come from the author or the validator."""
    rec = make_record(frozen, code_root)
    name = rec["author"] if who == "author" else rec["validation"]["by"]
    rec["director_go"]["by"] = name
    with pytest.raises(gl.GoLockError, match="cannot be the author's or the validator's"):
        run(rec, frozen, code_root, tmp_path, director=name)
    assert not (tmp_path / "ledger").exists()
