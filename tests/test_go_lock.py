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
HOST = "runner-vm"
GO_URL = "https://github.com/Tommy1er/herculaneum/issues/53#issuecomment-1"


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
            "config": {"experiment": "H003-cycle2", "seed": 1, "go_lock": "required"},
            "external_maps_manifest_sha256": None,
            "regions": [{"region_id": "R1", "data_sha256": SHA_A}, {"region_id": "R2", "data_sha256": SHA_B}],
            "selected": {"m": {"threshold": 0.5}}}


DATA = {"R1": SHA_A, "R2": SHA_B}


def make_record(frozen, code_root):
    # code_root is tmp_path / "repo": the canonical ledger is tmp_path / "ledger"
    rec = gl.prepare(frozen, author="Claude", code_root=code_root, data_sha256=DATA, maps_manifest_sha256=None,
                     host=HOST, ledger=code_root.parent / "ledger")
    rec["validation"] = gl.validate(rec, frozen, validator="GLM", utc=T_VAL, code_root=code_root,
                                    data_sha256=DATA, maps_manifest_sha256=None)
    rec["director_go"] = {"by": "Abdoulaye", "utc": T_GO, "reference": GO_URL}
    return rec


def run(rec, frozen, code_root, tmp_path, *, data=DATA, manifest=None, dirty=False, director="Abdoulaye",
        out_name="scores.json", ledger="ledger", host=HOST, calls=None):
    calls = [] if calls is None else calls

    def score(out, go_pass):
        calls.append(out)
        out.write_text(json.dumps({"ok": True}), encoding="utf-8")
        return {"ok": True}

    result = gl.run_once(rec, frozen, score, out=tmp_path / out_name, ledger_dir=tmp_path / ledger,
                         director=director, code_root=code_root, data_sha256=data,
                         maps_manifest_sha256=manifest, git_dirty=lambda: dirty, clock=lambda: NOW, host=host)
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

    def boom(out, go_pass):
        raise RuntimeError("crash after reading the test")

    with pytest.raises(RuntimeError):
        gl.run_once(rec, frozen, boom, out=tmp_path / "s.json", ledger_dir=tmp_path / "ledger",
                    director="Abdoulaye", code_root=code_root, data_sha256=DATA, maps_manifest_sha256=None,
                    git_dirty=lambda: False, clock=lambda: NOW, host=HOST)
    with pytest.raises(gl.GoLockError, match="single pass is already used"):
        run(rec, frozen, code_root, tmp_path, out_name="s2.json")


def test_scoring_that_writes_nothing_is_refused_and_uses_the_pass(frozen, code_root, tmp_path):
    rec = make_record(frozen, code_root)
    with pytest.raises(gl.GoLockError, match="did not write"):
        gl.run_once(rec, frozen, lambda out, go_pass: {}, out=tmp_path / "s.json", ledger_dir=tmp_path / "ledger",
                    director="Abdoulaye", code_root=code_root, data_sha256=DATA, maps_manifest_sha256=None,
                    git_dirty=lambda: False, clock=lambda: NOW, host=HOST)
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
    # identities (contre-revue ChatGPT 18/12): empty or non-canonical names, roles compared after casefold
    "author_trailing_space": _r(["author"], "Claude "),
    "author_blank": _r(["author"], "   "),
    "author_not_str": _r(["author"], None),
    "validator_blank": _r(["validation", "by"], "   "),
    "validator_trailing_space": _r(["validation", "by"], "GLM "),
    "validator_is_author_casefold": _r(["validation", "by"], "claude"),
    "validator_is_author_spaced": _r(["validation", "by"], "Claude "),
    "go_by_trailing_space": _r(["director_go", "by"], "Abdoulaye "),
    "go_by_blank": _r(["director_go", "by"], "   "),
    # strict order at the second, and the GO's reference is the GitHub comment's URL
    "go_same_second_as_validation": _r(["director_go", "utc"], T_VAL),
    "go_reference_not_a_comment_url": _r(["director_go", "reference"], "#53 comment 1"),
    "go_reference_other_repo": _r(["director_go", "reference"],
                                  "https://github.com/ScrollPrize/villa/issues/1#issuecomment-1"),
    # single execution machine and single ledger, fixed at preparation and confirmed by the validator
    "no_execution": _r(["execution"], None),
    "execution_extra_field": _r(["execution", "note"], "any machine"),
    "execution_host_blank": _r(["execution", "host"], " "),
    "execution_ledger_relative": _r(["execution", "ledger"], "results/go-ledger"),
    "execution_ledger_dotdot": _r(["execution", "ledger"], "/tmp/x/../ledger"),
    "validation_execution_differs": _r(["validation", "execution", "host"], "other-vm"),
    "validation_execution_missing": _r(["validation", "execution"], _DELETE),
}


@pytest.mark.parametrize("name", sorted(RECORD_MUTATIONS))
def test_record_mutation_refused(frozen, code_root, tmp_path, name):
    rec = make_record(frozen, code_root)
    RECORD_MUTATIONS[name](rec)
    with pytest.raises(gl.GoLockError):
        run(rec, frozen, code_root, tmp_path)
    assert not (tmp_path / "ledger").exists()


def test_validation_refuses_author_and_mismatch(frozen, code_root):
    rec = gl.prepare(frozen, author="Claude", code_root=code_root, data_sha256=DATA, maps_manifest_sha256=None,
                     host=HOST, ledger=code_root.parent / "ledger")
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
    rec = gl.prepare(frozen, author="Claude", code_root=code_root, data_sha256=data, maps_manifest_sha256=manifest,
                     host=HOST, ledger=code_root.parent / "ledger")
    rec["validation"] = gl.validate(rec, frozen, validator="GLM", utc=T_VAL, code_root=code_root,
                                    data_sha256=data, maps_manifest_sha256=manifest)
    rec["director_go"] = {"by": "Abdoulaye", "utc": T_GO, "reference": GO_URL}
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
    import platform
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
    cfg["go_lock"] = "required"
    frozen = mr.freeze(mr.load_regions(cfg, tmp_path), cfg)
    frozen["code_dirty_at_freeze"] = False
    fz = tmp_path / "frozen.json"
    fz.write_text(json.dumps(frozen), encoding="utf-8")
    rec = tmp_path / "go.json"
    base = ["--frozen", str(fz), "--data-dir", str(tmp_path)]
    ledger = tmp_path / "ledger"
    assert cli.main(["prepare", *base, "--author", "Claude", "--out", str(rec), "--host", platform.node(),
                     "--ledger", str(ledger)]) == 0
    vf = ["verify", *base, "--record", str(rec), "--director", "Abdoulaye", "--ledger", str(ledger)]
    with pytest.raises(gl.GoLockError, match="validation missing"):
        cli.main(vf)
    with pytest.raises(gl.GoLockError):
        cli.main(["validate", *base, "--record", str(rec), "--validator", "Claude"])  # author cannot validate
    assert cli.main(["validate", *base, "--record", str(rec), "--validator", "GLM"]) == 0
    record = json.loads(rec.read_text(encoding="utf-8"))
    t = dt.datetime.now(dt.timezone.utc)
    record["validation"]["utc"] = (t - dt.timedelta(seconds=20)).strftime(gl._UTC)
    record["director_go"] = {"by": "Abdoulaye", "utc": (t - dt.timedelta(seconds=10)).strftime(gl._UTC),
                             "reference": GO_URL}
    rec.write_text(json.dumps(record), encoding="utf-8")
    assert cli.main(vf) == 0
    with pytest.raises(gl.GoLockError, match="not the record's ledger"):
        cli.main([*vf[:-1], str(tmp_path / "other-ledger")])

    ev = ["evaluate", *base, "--record", str(rec), "--director", "Abdoulaye", "--ledger", str(ledger)]
    assert cli.main([*ev, "--out", str(tmp_path / "scores.json")]) == 0
    scores = json.loads((tmp_path / "scores.json").read_text(encoding="utf-8"))
    assert scores["frozen_sha256"] == mr.frozen_digest(frozen)
    claim_file = tmp_path / "ledger" / f"{frozen['experiment']}.claim.json"
    assert scores["go_lock"] == {"experiment": frozen["experiment"], "claim_file": claim_file.name,
                                 "claim_sha256": engine.file_sha256(claim_file)}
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


# ------------------------------- identities, single machine, single ledger ---

@pytest.mark.parametrize("name", ["Claude ", " Claude", "   ", "", "Cl  aude", "Claude\n", "Cl\u0430ude", None, "x" * 65])
def test_prepare_and_validate_refuse_non_canonical_names(frozen, code_root, name):
    with pytest.raises(gl.GoLockError, match="canonical agent name"):
        gl.prepare(frozen, author=name, code_root=code_root, data_sha256=DATA, maps_manifest_sha256=None,
                   host=HOST, ledger=code_root.parent / "ledger")
    rec = gl.prepare(frozen, author="GLM", code_root=code_root, data_sha256=DATA, maps_manifest_sha256=None,
                     host=HOST, ledger=code_root.parent / "ledger")
    with pytest.raises(gl.GoLockError, match="canonical agent name"):
        gl.validate(rec, frozen, validator=name, utc=T_VAL, code_root=code_root, data_sha256=DATA,
                    maps_manifest_sha256=None)


@pytest.mark.parametrize("validator", ["claude", "CLAUDE", "Claude "])
def test_self_validation_refused_whatever_the_spelling(frozen, code_root, validator):
    rec = gl.prepare(frozen, author="Claude", code_root=code_root, data_sha256=DATA, maps_manifest_sha256=None,
                     host=HOST, ledger=code_root.parent / "ledger")
    with pytest.raises(gl.GoLockError):
        gl.validate(rec, frozen, validator=validator, utc=T_VAL, code_root=code_root, data_sha256=DATA,
                    maps_manifest_sha256=None)


@pytest.mark.parametrize("field", ["author", "validation.by"])
def test_prepared_json_with_blank_identity_never_calls_the_scoring(frozen, code_root, tmp_path, field):
    """The case from the review: an already prepared JSON whose identity is blanked by hand."""
    rec = json.loads(json.dumps(make_record(frozen, code_root)))
    if field == "author":
        rec["author"] = "   "
    else:
        rec["validation"]["by"] = "   "
    calls = []
    with pytest.raises(gl.GoLockError, match="canonical agent name"):
        run(rec, frozen, code_root, tmp_path, calls=calls)
    assert calls == [] and not (tmp_path / "ledger").exists()


def test_director_name_compared_after_casefold(frozen, code_root, tmp_path):
    rec = make_record(frozen, code_root)
    rec["director_go"]["by"] = "abdoulaye"
    result, calls = run(rec, frozen, code_root, tmp_path, director="Abdoulaye")
    assert result == {"ok": True} and len(calls) == 1
    with pytest.raises(gl.GoLockError, match="canonical agent name"):
        run(make_record(frozen, code_root), frozen, code_root, tmp_path, director="Abdoulaye ", out_name="s2.json")


def test_other_machine_refused(frozen, code_root, tmp_path):
    rec = make_record(frozen, code_root)
    calls = []
    with pytest.raises(gl.GoLockError, match="reserved to"):
        run(rec, frozen, code_root, tmp_path, host="laptop", calls=calls)
    assert calls == [] and not (tmp_path / "ledger").exists()


def test_other_ledger_cannot_replay_the_pass(frozen, code_root, tmp_path):
    """Same record, another ledger path: refused before any claim, so the first pass stays the only one."""
    rec = make_record(frozen, code_root)
    run(rec, frozen, code_root, tmp_path)
    calls = []
    with pytest.raises(gl.GoLockError, match="not the record's ledger"):
        run(rec, frozen, code_root, tmp_path, ledger="ledger-2", out_name="scores2.json", calls=calls)
    assert calls == [] and not (tmp_path / "ledger-2").exists()


def test_ledger_path_compared_after_resolution(frozen, code_root, tmp_path):
    rec = make_record(frozen, code_root)
    result, calls = run(rec, frozen, code_root, tmp_path, ledger="repo/../ledger")
    assert len(calls) == 1 and (tmp_path / "ledger" / "H003-cycle2.done.json").is_file()


def test_prepare_refuses_relative_ledger_and_bad_host(frozen, code_root):
    kw = dict(author="Claude", code_root=code_root, data_sha256=DATA, maps_manifest_sha256=None)
    with pytest.raises(gl.GoLockError, match="absolute path"):
        gl.prepare(frozen, host=HOST, ledger="results/go-ledger", **kw)
    with pytest.raises(gl.GoLockError, match="canonical host name"):
        gl.prepare(frozen, host="runner vm", ledger=code_root.parent / "ledger", **kw)


def test_old_schema_records_refused(frozen, code_root, tmp_path):
    rec = make_record(frozen, code_root)
    rec["schema"] = "herculaneum-go-lock/1"
    with pytest.raises(gl.GoLockError, match="unknown schema"):
        run(rec, frozen, code_root, tmp_path)


@pytest.mark.parametrize("field,value", [("ledger", "results/go-ledger"), ("host", "any machine")])
def test_bad_execution_refused_even_if_validation_agrees(frozen, code_root, tmp_path, field, value):
    rec = make_record(frozen, code_root)
    rec["execution"][field] = value
    rec["validation"]["execution"][field] = value
    with pytest.raises(gl.GoLockError, match="validation.execution"):
        run(rec, frozen, code_root, tmp_path, ledger="results/go-ledger" if field == "ledger" else "ledger",
            host=value if field == "host" else HOST)
    assert not (tmp_path / "ledger").exists()


@pytest.mark.parametrize("ledger,ok", [("/home/runner/go-ledger", True), ("C:\\runs\\go-ledger", True),
                                       ("//server/share/go-ledger", True), ("results/go-ledger", False),
                                       ("C:runs\\go-ledger", False), ("/home/x/../go-ledger", False),
                                       ("C:\\x\\..\\go-ledger", False)])
def test_ledger_checked_as_a_path_of_the_execution_host(frozen, code_root, ledger, ok):
    """A Linux runner's ledger validates on a Windows validator and the other way round (Codex on #98)."""
    kw = dict(author="Claude", code_root=code_root, data_sha256=DATA, maps_manifest_sha256=None, host=HOST)
    if ok:
        rec = gl.prepare(frozen, ledger=ledger, **kw)
        val = gl.validate(rec, frozen, validator="GLM", utc=T_VAL, code_root=code_root, data_sha256=DATA,
                          maps_manifest_sha256=None)
        assert val["execution"]["ledger"] == ledger
    else:
        with pytest.raises(gl.GoLockError, match="absolute path"):
            gl.prepare(frozen, ledger=ledger, **kw)


def test_foreign_ledger_path_refused_on_the_execution_host(frozen, code_root, tmp_path, monkeypatch):
    """Codex on #99: a Windows path on a Linux host (or the reverse) resolves against the cwd.

    Without the native check, changing directory between two runs gave two passes with one record.
    """
    import os
    foreign = "/srv/go-ledger" if os.name == "nt" else "C:\\runs\\go-ledger"
    rec = gl.prepare(frozen, author="Claude", code_root=code_root, data_sha256=DATA, maps_manifest_sha256=None,
                     host=HOST, ledger=foreign)
    rec["validation"] = gl.validate(rec, frozen, validator="GLM", utc=T_VAL, code_root=code_root,
                                    data_sha256=DATA, maps_manifest_sha256=None)
    rec["director_go"] = {"by": "Abdoulaye", "utc": T_GO, "reference": GO_URL}
    for i, cwd in enumerate((tmp_path / "a", tmp_path / "b")):
        cwd.mkdir()
        monkeypatch.chdir(cwd)
        calls = []
        with pytest.raises(gl.GoLockError, match="not an absolute path on this machine"):
            gl.run_once(rec, frozen, lambda out, go_pass: calls.append(out) or {}, out=tmp_path / f"s{i}.json",
                        ledger_dir=foreign, director="Abdoulaye", code_root=code_root, data_sha256=DATA,
                        maps_manifest_sha256=None, git_dirty=lambda: False, clock=lambda: NOW, host=HOST)
        assert calls == [] and not any(cwd.iterdir())
