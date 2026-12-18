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
 ('or val["by"] == author:', 'or False:'),
 ('_same("validation and prepared digests", val["recomputed"], record["prepared"])', 'pass'),
 ('if go["by"] != director or not director:', 'if False:'),
 ('if go["by"] in (author, val["by"]):', 'if False:'),
 ('if not isinstance(go["reference"], str) or not go["reference"].strip():', 'if False:'),
 ('if not t_val <= t_go <= now:', 'if False:'),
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
]
surv = []
try:
    for a, b in muts:
        assert orig.count(a) == 1, a
        p.write_text(orig.replace(a, b), encoding="utf-8")
        r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-x", "tests/test_go_lock.py"], capture_output=True, text=True)
        if r.returncode == 0:
            surv.append(a)
finally:
    p.write_text(orig, encoding="utf-8")
print(f"{len(muts)} mutants, survivors: {surv}")
sys.exit(1 if surv else 0)
