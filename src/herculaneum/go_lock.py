"""Executable GO lock before the single scoring of a reserved test set (T32/T35).

The engines already refuse to overwrite a score file (``engine._write_once``).
That does not stop a second scoring under another file name, nor a scoring
after the config, the freeze, the code or the data changed, nor a scoring
without the Director's distinct GO. The plan (#53, 17/12) asks for a lock
that checks all of that before the test is touched. This module is that
lock. It authorises nothing by itself: it only lets through a run whose
record was prepared, validated by another agent and signed off by the
Director, for exactly the freeze, config, code and data that are present.

A GO record (JSON, committed before the run) holds:

- ``prepared``: digests of the freeze, its config, the code and the data,
  written by the agent who froze (``author``);
- ``validation``: the same digests recomputed by another agent
  (``by`` != ``author``), with its UTC time;
- ``execution``: the single machine allowed to run the pass (``host``) and
  the absolute path of its single ledger directory (``ledger``), set at
  preparation and confirmed by the validator;
- ``director_go``: who gave the test GO, when (UTC, strictly after the
  validation), and where it is written (the URL of the GitHub comment).

Agent names (author, validator, Director) must be canonical: ASCII letters
and digits, single inner separators (space, ``.``, ``_``, ``-``), no
surrounding space. The three roles are compared after ``casefold``, so
``"Claude "``, ``"   "`` or ``"claude"`` cannot pass for another agent.

``run_once`` then:

1. recomputes every digest now and compares it with ``prepared`` and
   ``validation``, and checks that it runs on ``execution.host`` with
   ``execution.ledger`` as ledger (``verify``);
2. claims the experiment in a ledger directory with an exclusive create, so
   a second run fails even with another output path;
3. runs the scoring callable once, and records its output's SHA-256 and the
   end time in a separate file.

Everything fails closed: a missing or unknown field, a digest that differs,
a check that cannot run (no git, unreadable file), a claim already present,
all raise ``GoLockError`` before the scoring callable is called. A claim is
never removed by this module: a run that started and failed uses up the
pass, and a new run needs a new freeze and a new GO.

A config that says ``"go_lock": "required"`` (and the lock accepts no other
config) binds the scoring itself to the lock: ``multiregion.evaluate``
refuses to score such a freeze unless it gets the ``LockPass`` that
``run_once`` hands to the scoring callable after its claim, for that freeze,
that output file and a claim still open in the ledger. The single-window
engine refuses such a freeze outright. Calling the evaluation directly, or
through ``scripts/run_multiregion.py evaluate``, then fails before any
label is loaded.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import platform
import re
from collections.abc import Callable, Iterable
from pathlib import Path, PurePosixPath, PureWindowsPath

SCHEMA = "herculaneum-go-lock/2"
CODE_PATHS = ("src/herculaneum", "scripts")
_SHA = re.compile(r"^[0-9a-f]{64}$")
_UTC = "%Y-%m-%dT%H:%M:%SZ"
_AGENT = re.compile(r"[A-Za-z0-9]+(?:[ ._-][A-Za-z0-9]+)*")
_HOST = re.compile(r"[A-Za-z0-9]+(?:[.-][A-Za-z0-9]+)*")
_GO_URL = re.compile(r"https://github\.com/Tommy1er/herculaneum/(?:issues|pull)/[0-9]+#issuecomment-[0-9]+")

RECORD_KEYS = {"schema", "experiment", "author", "prepared", "execution", "validation", "director_go"}
DIGEST_KEYS = {"frozen_sha256", "frozen_commit", "config_sha256", "code_sha256", "data_sha256",
               "external_maps_manifest_sha256"}
VALIDATION_KEYS = {"by", "utc", "recomputed", "execution"}
EXECUTION_KEYS = {"host", "ledger"}
DIRECTOR_KEYS = {"by", "utc", "reference"}


class GoLockError(RuntimeError):
    """The lock refuses the run. Nothing was scored."""


GO_LOCK_REQUIRED = "required"


def required(config: dict) -> bool:
    """True if the config binds its scoring to the lock; fails closed on any value but absent or "required"."""
    if not isinstance(config, dict):
        raise GoLockError("config must be a JSON object")
    if "go_lock" not in config:
        return False
    if config["go_lock"] != GO_LOCK_REQUIRED:
        raise GoLockError(f'config "go_lock" must be "{GO_LOCK_REQUIRED}" or absent, got {config["go_lock"]!r}')
    return True


class LockPass:
    """Handed by ``run_once`` to the scoring callable once the pass is claimed.

    ``check`` is called by the evaluation before it loads anything: the pass
    must be for this freeze and this output file, its claim file must still
    hold what ``run_once`` wrote, and no result may be recorded yet.
    """

    __slots__ = ("experiment", "frozen_sha256", "out", "claim_path", "done_path", "claim_sha256")

    def __init__(self, *, experiment: str, frozen_sha256: str, out: Path, claim_path: Path, done_path: Path,
                 claim_sha256: str):
        self.experiment, self.frozen_sha256, self.out = experiment, frozen_sha256, Path(out)
        self.claim_path, self.done_path, self.claim_sha256 = Path(claim_path), Path(done_path), claim_sha256

    def check(self, frozen: dict, out: Path | str | None) -> dict:
        if out is None or Path(out).resolve() != self.out.resolve():
            raise GoLockError(f"the pass was claimed for {self.out}, not for {out}")
        if frozen.get("experiment") != self.experiment or canonical_sha256(frozen) != self.frozen_sha256:
            raise GoLockError("the pass was claimed for another freeze")
        if self.done_path.exists():
            raise GoLockError(f"{self.done_path.name} exists: this experiment was already scored")
        try:
            body = self.claim_path.read_bytes()
        except OSError as e:
            raise GoLockError(f"claim {self.claim_path} unreadable: {e}") from e
        if hashlib.sha256(body).hexdigest() != self.claim_sha256:
            raise GoLockError(f"{self.claim_path.name} differs from the claim written for this pass")
        return {"experiment": self.experiment, "claim_file": self.claim_path.name,
                "claim_sha256": self.claim_sha256}


def require_pass(frozen: dict, out: Path | str | None, go_pass) -> dict | None:
    """Called by an evaluation before it loads labels. None if the freeze is not bound to the lock."""
    if not required(frozen.get("config", {})):
        if go_pass is not None:
            raise GoLockError('a lock pass was given for a freeze whose config has no "go_lock": "required"')
        return None
    if not isinstance(go_pass, LockPass):
        raise GoLockError('this freeze has "go_lock": "required": score it only with '
                          "`python scripts/go_lock.py evaluate` (direct evaluation refused)")
    return go_pass.check(frozen, out)


def agent_key(name, role: str) -> str:
    """Comparison key of a canonical agent name; refuses an empty or non-canonical one."""
    if not isinstance(name, str) or len(name) > 64 or not _AGENT.fullmatch(name):
        raise GoLockError(f"{role} is not a canonical agent name: {name!r}")
    return name.casefold()


def host_key(name, role: str = "execution.host") -> str:
    if not isinstance(name, str) or len(name) > 253 or not _HOST.fullmatch(name):
        raise GoLockError(f"{role} is not a canonical host name: {name!r}")
    return name.casefold()


def _check_execution(ex, name: str) -> None:
    _keys(ex, EXECUTION_KEYS, name)
    host_key(ex["host"], f"{name}.host")
    led = ex["ledger"]
    # checked as a path of the execution host, whatever the OS of the agent checking it:
    # a Linux runner's "/home/..." must pass on a Windows validator, and "C:\\..." on a Linux one
    if not isinstance(led, str) or not _absolute_on_some_host(led):
        raise GoLockError(f"{name}.ledger must be an absolute path without '..': {led!r}")


def _absolute_on_some_host(led: str) -> bool:
    return any(f(led).is_absolute() and ".." not in f(led).parts for f in (PurePosixPath, PureWindowsPath))


def canonical_sha256(obj) -> str:
    """SHA-256 of canonical JSON (the same form as ``engine.frozen_digest``)."""
    blob = json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    return hashlib.sha256(blob.encode("ascii")).hexdigest()


def code_digest(root: Path | str, paths: Iterable[str] = CODE_PATHS) -> str:
    """SHA-256 over the Python files under ``paths`` (sorted, line endings normalised to LF).

    LF normalisation keeps the digest equal on a Windows checkout with
    ``core.autocrlf``. A path that does not exist makes the digest fail.
    """
    root = Path(root)
    lines = []
    for p in paths:
        base = root / p
        if not base.is_dir():
            raise GoLockError(f"code path missing: {p}")
        for f in sorted(base.rglob("*.py")):
            if "__pycache__" in f.parts:
                continue
            data = f.read_bytes().replace(b"\r\n", b"\n")
            rel = f.relative_to(root).as_posix()
            lines.append(f"{rel}\0{hashlib.sha256(data).hexdigest()}\n")
    if not lines:
        raise GoLockError("no code file found")
    return hashlib.sha256("".join(lines).encode("utf-8")).hexdigest()


def digests(frozen: dict, *, code_root: Path | str, data_sha256: dict[str, str],
            maps_manifest_sha256: str | None) -> dict:
    """Digests of what is present now. ``data_sha256``: region id -> SHA-256 of the full archive.

    Refuses a freeze whose config does not bind its scoring to the lock
    (``"go_lock": "required"``): otherwise the same freeze could still be
    scored directly, outside the lock.
    """
    if not required(frozen.get("config")):
        raise GoLockError('the freeze config must say "go_lock": "required" so that its scoring cannot '
                          "run outside the lock; set it in the config before freezing")
    return {
        "frozen_sha256": canonical_sha256(frozen),
        "frozen_commit": frozen["code_commit_at_freeze"],
        "config_sha256": canonical_sha256(frozen["config"]),
        "code_sha256": code_digest(code_root),
        "data_sha256": dict(sorted(data_sha256.items())),
        "external_maps_manifest_sha256": maps_manifest_sha256,
    }


def prepare(frozen: dict, *, author: str, code_root: Path | str, data_sha256: dict[str, str],
            maps_manifest_sha256: str | None, host: str, ledger: Path | str) -> dict:
    """GO record skeleton: ``validation`` and ``director_go`` are left for others to fill.

    ``host`` is the single machine allowed to run the pass, ``ledger`` the
    absolute path of its single ledger directory.
    """
    agent_key(author, "author")
    execution = {"host": host, "ledger": str(ledger)}
    _check_execution(execution, "execution")
    return {"schema": SCHEMA, "experiment": frozen["experiment"], "author": author,
            "prepared": digests(frozen, code_root=code_root, data_sha256=data_sha256,
                                maps_manifest_sha256=maps_manifest_sha256),
            "execution": execution, "validation": None, "director_go": None}


def validate(record: dict, frozen: dict, *, validator: str, utc: str, code_root: Path | str,
             data_sha256: dict[str, str], maps_manifest_sha256: str | None) -> dict:
    """Validation block, recomputed by ``validator`` from its own copies. Refuses on any mismatch."""
    if agent_key(validator, "validator") == agent_key(record.get("author"), "author"):
        raise GoLockError("validation must come from an agent other than the author")
    _check_execution(record.get("execution"), "execution")
    now = digests(frozen, code_root=code_root, data_sha256=data_sha256,
                  maps_manifest_sha256=maps_manifest_sha256)
    _same("validator's digests vs prepared", now, record.get("prepared"))
    _parse_utc(utc, "validation.utc")
    return {"by": validator, "utc": utc, "recomputed": now, "execution": dict(record["execution"])}


def _parse_utc(s, name: str) -> dt.datetime:
    if not isinstance(s, str):
        raise GoLockError(f"{name} missing")
    try:
        return dt.datetime.strptime(s, _UTC).replace(tzinfo=dt.timezone.utc)
    except ValueError as e:
        raise GoLockError(f"{name} is not UTC {_UTC}: {s!r}") from e


def _keys(obj, keys: set, name: str) -> None:
    if not isinstance(obj, dict):
        raise GoLockError(f"{name} missing or not an object")
    if set(obj) != keys:
        raise GoLockError(f"{name} fields {sorted(obj)} != {sorted(keys)}")


def _same(what: str, a, b) -> None:
    if a != b:
        diff = sorted(k for k in set(a or {}) | set(b or {}) if (a or {}).get(k) != (b or {}).get(k))
        raise GoLockError(f"{what} differ on {diff}")


def _check_digest_block(d: dict, name: str) -> None:
    _keys(d, DIGEST_KEYS, name)
    for k in ("frozen_sha256", "config_sha256", "code_sha256"):
        if not isinstance(d[k], str) or not _SHA.match(d[k]):
            raise GoLockError(f"{name}.{k} is not a SHA-256")
    if not isinstance(d["data_sha256"], dict) or not d["data_sha256"]:
        raise GoLockError(f"{name}.data_sha256 missing")
    for rid, s in d["data_sha256"].items():
        if not isinstance(s, str) or not _SHA.match(s):
            raise GoLockError(f"{name}.data_sha256[{rid}] is not a SHA-256")
    m = d["external_maps_manifest_sha256"]
    if m is not None and (not isinstance(m, str) or not _SHA.match(m)):
        raise GoLockError(f"{name}.external_maps_manifest_sha256 is not a SHA-256")


def verify(record: dict, frozen: dict, *, director: str, code_root: Path | str,
           data_sha256: dict[str, str], maps_manifest_sha256: str | None,
           git_dirty: Callable[[], bool | None], ledger_dir: Path | str, host: str,
           now: dt.datetime | None = None) -> dict:
    """Check the GO record against what is present now. Returns the digests; raises otherwise.

    ``ledger_dir`` and ``host`` are the ledger about to be used and this
    machine's name; both must be the record's ``execution``.
    """
    try:
        return _verify(record, frozen, director=director, code_root=code_root, data_sha256=data_sha256,
                       maps_manifest_sha256=maps_manifest_sha256, git_dirty=git_dirty,
                       ledger_dir=ledger_dir, host=host, now=now)
    except GoLockError:
        raise
    except Exception as e:  # any check that cannot run refuses the run
        raise GoLockError(f"lock check failed: {type(e).__name__}: {e}") from e


def _verify(record, frozen, *, director, code_root, data_sha256, maps_manifest_sha256, git_dirty,
            ledger_dir, host, now):
    _keys(record, RECORD_KEYS, "record")
    if record["schema"] != SCHEMA:
        raise GoLockError(f"unknown schema {record['schema']!r}")
    if record["experiment"] != frozen.get("experiment"):
        raise GoLockError("record and freeze name different experiments")
    author = agent_key(record["author"], "author")
    _check_digest_block(record["prepared"], "prepared")
    ex = record["execution"]

    val = record["validation"]
    _keys(val, VALIDATION_KEYS, "validation")
    if agent_key(val["by"], "validation.by") == author:
        raise GoLockError("validation must come from an agent other than the author")
    _check_digest_block(val["recomputed"], "validation.recomputed")
    _same("validation and prepared digests", val["recomputed"], record["prepared"])
    _check_execution(val["execution"], "validation.execution")  # and so ``ex``, which must equal it
    _same("validated and prepared execution", val["execution"], ex)

    go = record["director_go"]
    _keys(go, DIRECTOR_KEYS, "director_go")
    go_by = agent_key(go["by"], "director_go.by")
    if go_by != agent_key(director, "expected director"):
        raise GoLockError(f"director_go.by is {go['by']!r}, expected {director!r}")
    if go_by in (author, agent_key(val["by"], "validation.by")):
        raise GoLockError("the Director's GO cannot be the author's or the validator's")
    if not isinstance(go["reference"], str) or not _GO_URL.fullmatch(go["reference"]):
        raise GoLockError("director_go.reference must be the URL of the GitHub comment holding the GO")
    t_val = _parse_utc(val["utc"], "validation.utc")
    t_go = _parse_utc(go["utc"], "director_go.utc")
    now = now or dt.datetime.now(dt.timezone.utc)
    if not t_val < t_go <= now:
        raise GoLockError("order must be validation < Director's GO <= now (strict at the second)")

    if host_key(host, "this machine's name") != host_key(ex["host"]):
        raise GoLockError(f"this machine is {host!r}; the pass is reserved to {ex['host']!r}")
    if not Path(ex["ledger"]).is_absolute():  # native check: a foreign path would resolve against the cwd
        raise GoLockError(f"execution.ledger {ex['ledger']!r} is not an absolute path on this machine")
    if Path(ledger_dir).resolve() != Path(ex["ledger"]).resolve():
        raise GoLockError(f"ledger {str(ledger_dir)!r} is not the record's ledger {ex['ledger']!r}")

    if frozen.get("code_dirty_at_freeze") is not False:
        raise GoLockError("the freeze was not made from a clean tree")
    expected_data = {r["region_id"]: r["data_sha256"] for r in frozen["regions"]}
    if dict(sorted(data_sha256.items())) != dict(sorted(expected_data.items())):
        raise GoLockError("data present differs from the frozen regions' data_sha256")
    if maps_manifest_sha256 != frozen.get("external_maps_manifest_sha256"):
        raise GoLockError("external maps manifest differs from the freeze")
    dirty = git_dirty()
    if dirty is not False:
        raise GoLockError("working tree is dirty or git is unavailable")
    present = digests(frozen, code_root=code_root, data_sha256=data_sha256,
                      maps_manifest_sha256=maps_manifest_sha256)
    _same("present and prepared digests", present, record["prepared"])
    return present


def ledger_paths(ledger_dir: Path | str, experiment: str) -> tuple[Path, Path]:
    if not re.fullmatch(r"[A-Za-z0-9._-]+", experiment or ""):
        raise GoLockError(f"experiment name not usable as a file name: {experiment!r}")
    d = Path(ledger_dir)
    return d / f"{experiment}.claim.json", d / f"{experiment}.done.json"


def claim(ledger_dir: Path | str, record: dict, present: dict, started_utc: str) -> Path:
    """Exclusive claim of the experiment's single pass. Fails if any claim or result exists."""
    claim_path, done_path = ledger_paths(ledger_dir, record["experiment"])
    if done_path.exists():
        raise GoLockError(f"{done_path.name} exists: this experiment was already scored")
    claim_path.parent.mkdir(parents=True, exist_ok=True)
    body = {"schema": SCHEMA, "experiment": record["experiment"], "started_utc": started_utc,
            "record_sha256": canonical_sha256(record), "frozen_sha256": present["frozen_sha256"]}
    try:
        fd = os.open(claim_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)
    except FileExistsError as e:
        raise GoLockError(f"{claim_path.name} exists: the single pass is already used") from e
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(body, f, indent=2)
    return claim_path


def run_once(record: dict, frozen: dict, score: Callable[[Path, LockPass], dict], *, out: Path | str,
             ledger_dir: Path | str, director: str, code_root: Path | str, data_sha256: dict[str, str],
             maps_manifest_sha256: str | None, git_dirty: Callable[[], bool | None],
             clock: Callable[[], dt.datetime] | None = None, host: str | None = None) -> dict:
    """Verify, claim, then call ``score(out, go_pass)`` once. ``score`` must write ``out`` and return the result.

    ``go_pass`` is the ``LockPass`` the evaluation needs for a freeze bound to the lock.

    ``host`` defaults to this machine's name (``platform.node()``).
    """
    clock = clock or (lambda: dt.datetime.now(dt.timezone.utc))
    host = platform.node() if host is None else host
    out = Path(out)
    if out.exists():
        raise GoLockError(f"{out} already exists")
    start = clock()
    present = verify(record, frozen, director=director, code_root=code_root, data_sha256=data_sha256,
                     maps_manifest_sha256=maps_manifest_sha256, git_dirty=git_dirty,
                     ledger_dir=ledger_dir, host=host, now=start)
    claim_path = claim(ledger_dir, record, present, start.strftime(_UTC))
    _, done_path = ledger_paths(ledger_dir, record["experiment"])
    go_pass = LockPass(experiment=record["experiment"], frozen_sha256=present["frozen_sha256"], out=out,
                       claim_path=claim_path, done_path=done_path,
                       claim_sha256=hashlib.sha256(claim_path.read_bytes()).hexdigest())
    result = score(out, go_pass)  # a failure here keeps the claim: the pass is used
    if not out.is_file():
        raise GoLockError(f"the scoring did not write {out}; the pass is used")
    out_sha = hashlib.sha256(out.read_bytes()).hexdigest()
    with open(done_path, "x", encoding="utf-8") as f:
        json.dump({"schema": SCHEMA, "experiment": record["experiment"],
                   "frozen_sha256": present["frozen_sha256"], "output_file": out.name,
                   "output_sha256": out_sha, "finished_utc": clock().strftime(_UTC)}, f, indent=2)
    return result
