"""Mutation check of the GO lock: each check of go_lock.py is disabled in turn; every mutant must fail a test.

Run from the repository root:  python experiments/T32-verrou-GO/mutation_check.py
The module file is restored at the end, even on error.
"""
import pathlib
import subprocess
import sys

p = pathlib.Path("src/herculaneum/go_lock.py")
orig = p.read_text(encoding="utf-8")
muts = [
 ('if record["schema"] != SCHEMA:', 'if False:'),
 ('if record["experiment"] != frozen.get("experiment"):', 'if False:'),
 ('if agent_key(val["by"], "validation.by") == author:', 'if False:'),
 ('_same("validation and prepared digests", val["recomputed"], record["prepared"])', 'pass'),
 ('if go_by != agent_key(director, "expected director"):', 'if False:'),
 ('if go_by in (author, agent_key(val["by"], "validation.by")):', 'if False:'),
 ('if not isinstance(go["reference"], str) or not _GO_URL.fullmatch(go["reference"]):', 'if False:'),
 ('if not t_val < t_go <= now:', 'if False:'),
 ('if not t_val < t_go <= now:', 'if not t_val <= t_go <= now:'),
 ('if frozen.get("code_dirty_at_freeze") is not False:', 'if frozen.get("code_dirty_at_freeze") is True:'),
 ('if dict(sorted(data_sha256.items())) != dict(sorted(expected_data.items())):', 'if False:'),
 ('if maps_manifest_sha256 != frozen.get("external_maps_manifest_sha256"):', 'if False:'),
 ('if dirty is not False:', 'if dirty is True:'),
 ('_same("present and prepared digests", present, record["prepared"])', 'pass'),
 ('if done_path.exists():', 'if False:'),
 ('os.O_WRONLY | os.O_CREAT | os.O_EXCL', 'os.O_WRONLY | os.O_CREAT'),
 ('if out.exists():\n        raise', 'if False:\n        raise'),
 ('if not out.is_file():', 'if False:'),
 ('_keys(record, RECORD_KEYS, "record")', 'pass'),
 # identities (contre-revue ChatGPT du 18/12)
 ('if not isinstance(name, str) or len(name) > 64 or not _AGENT.fullmatch(name):', 'if False:'),
 ('        raise GoLockError(f"{role} is not a canonical agent name: {name!r}")\n    return name.casefold()',
  '        raise GoLockError(f"{role} is not a canonical agent name: {name!r}")\n    return name'),
 ('    if agent_key(validator, "validator") == agent_key(record.get("author"), "author"):',
  '    if validator == record.get("author"):'),
 ('    agent_key(author, "author")\n', ''),
 # single machine and single ledger
 ('    _check_execution(val["execution"], "validation.execution")', '    pass'),
 ('_same("validated and prepared execution", val["execution"], ex)', 'pass'),
 ('if not isinstance(led, str) or not _absolute_on_some_host(led):', 'if False:'),
 ('f(led).is_absolute() and ".." not in f(led).parts', 'f(led).is_absolute()'),
 ('if host_key(host, "this machine\'s name") != host_key(ex["host"]):', 'if False:'),
 ('if Path(ledger_dir).resolve() != Path(ex["ledger"]).resolve():', 'if False:'),
 ('if not Path(ex["ledger"]).is_absolute():  # native', 'if False:  # native'),
 # scoring bound to the lock (mandat du 18/12 : pas de contournement par la commande directe)
 ('    if not required(frozen.get("config")):\n        raise GoLockError(\'the freeze config must say',
  '    if False:\n        raise GoLockError(\'the freeze config must say'),
 ('    if config["go_lock"] != GO_LOCK_REQUIRED:', '    if False:'),
 ('        if go_pass is not None:\n', '        if False:\n'),
 ('    if not isinstance(go_pass, LockPass):', '    if go_pass is None:'),
 ('        if out is None or Path(out).resolve() != self.out.resolve():', '        if out is None:'),
 ('        if frozen.get("experiment") != self.experiment or canonical_sha256(frozen) != self.frozen_sha256:',
  '        if frozen.get("experiment") != self.experiment:'),
 ('        if self.done_path.exists():', '        if False:'),
 ('        if hashlib.sha256(body).hexdigest() != self.claim_sha256:', '        if False:'),
]
surv = []
try:
    for a, b in muts:
        assert orig.count(a) == 1, a
        p.write_text(orig.replace(a, b), encoding="utf-8")
        r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-x", "tests/test_go_lock.py", "tests/test_go_lock_path.py"], capture_output=True, text=True)
        if r.returncode == 0:
            surv.append(a)
finally:
    p.write_text(orig, encoding="utf-8")
print(f"{len(muts)} mutants, survivors: {surv}")
sys.exit(1 if surv else 0)
