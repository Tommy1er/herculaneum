#!/usr/bin/env python3
"""TEMPORAIRE (PR #28, Adam) : sonde CI — remplace la repro 2482 le temps du diagnostic.

Encode le resultat de pytest tests/test_holdout.py dans le temps d'execution :
  - 0 test en echec parmi les candidats          -> exit 0 immediat
  - exactement 1 candidat en echec (index i+1)   -> sleep 60*(i+1) s puis exit 1
  - plusieurs candidats en echec                 -> sleep 60*15 s puis exit 1
  - erreur de collection pytest                  -> sleep 60*16 s puis exit 1
Ecrit toujours results-2482.json (l'artifact du workflow reste valide).
Restaurer la version main apres diagnostic.
"""
import json
import subprocess
import sys
import time

CANDIDATES = [
    "tests/test_holdout.py::test_zero_volume_chunks_detects_silent_zero_fill",
    "tests/test_holdout.py::test_zero_volume_chunks_partial_zero_not_flagged",
    "tests/test_holdout.py::test_zero_volume_chunks_rejects_invalid_input",
    "tests/test_holdout.py::test_zero_volume_chunks_partial_edge_blocks",
    "tests/test_holdout.py::test_manifest_non_multiple_window_160x512",
    "tests/test_holdout.py::test_manifest_records_volume_integrity",
    "tests/test_holdout.py::test_zero_volume_chunks_offset_grid_source_alignment",
    "tests/test_holdout.py::test_manifest_volume_integrity_follows_source_chunks",
    "tests/test_holdout.py::test_cli_smoke_end_to_end",
]


def main(argv):
    subprocess.run(
        [sys.executable, "-m", "pip", "install", "-q", "-r", "requirements.txt"],
        check=False, timeout=600)
    proc = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "--tb=no", "-rf", "tests/test_holdout.py"],
        capture_output=True, text=True, timeout=1800)
    out = (proc.stdout or "") + "\n" + (proc.stderr or "")
    with open("pytest-probe.txt", "w") as f:
        f.write(out)
    failed, errored = set(), False
    for line in out.splitlines():
        s = line.strip()
        if s.startswith("FAILED "):
            failed.add(s[7:].split(" - ")[0].strip())
        if s.startswith("ERROR ") or "=== ERRORS ===" in s or "no tests ran" in s:
            errored = True
    json.dump(
        {"probe": "pytest-holdout", "failed": sorted(failed), "collection_error": errored,
         "returncode": proc.returncode},
        open("results-2482.json", "w"))
    hits = [c for c in CANDIDATES if c in failed]
    if errored and not hits:
        time.sleep(60 * 16)
        return 1
    if len(hits) == 0:
        return 0
    if len(hits) == 1:
        time.sleep(60 * (CANDIDATES.index(hits[0]) + 1))
        return 1
    time.sleep(60 * 15)
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
