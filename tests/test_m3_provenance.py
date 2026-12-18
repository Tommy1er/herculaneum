"""Tests for experiments/H003-cycle2/m3_provenance.py (static reading of the GP script)."""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("m3_provenance", ROOT / "experiments" / "H003-cycle2" / "m3_provenance.py")
mp = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(mp)

TRAIN = '''
import pytorch_lightning as pl
from pytorch_lightning.callbacks import ModelCheckpoint
class CFG:
    epochs = 30
def get_train_valid_dataset(fragment_ids=['111', 'recto', '222']):
    pass
fragments=['111']
for fid in fragments:
    trainer = pl.Trainer(max_epochs=20, callbacks=[ModelCheckpoint(monitor='train/total_loss', mode='min', save_top_k=CFG.epochs)])
'''

DOWNLOAD = """
rclone copy :http:/full-scrolls/Scroll1/PHercParis4.volpkg/paths/111/layers/ ./x
rclone copy :http:/full-scrolls/Scroll1/PHercParis4.volpkg/paths/222_superseded/layers/ ./x
rclone copy :http:/stephen-parsons-uploads/recto/Scroll1_part_1_wrap_recto_mask.png ./x
"""


def test_training_script_ids_and_rule():
    p = mp.parse_training_script(TRAIN)
    assert p["train_ids"] == ["111", "recto", "222"]
    assert p["validation_folds"] == ["111"]
    assert p["validation_also_listed_in_train"] == ["111"]
    assert p["checkpoint_rule"] == {"max_epochs": 20, "monitor": "train/total_loss", "mode": "min", "save_top_k": "CFG.epochs"}
    assert p["weight_loading_calls"] == []


@pytest.mark.parametrize("call", ["model.load_state_dict(sd)", "M.load_from_checkpoint('a.ckpt')", "torch.load('w.pt')"])
def test_weight_loading_is_reported(call):
    p = mp.parse_training_script(TRAIN + "\n" + call + "\n")
    assert p["weight_loading_calls"]


@pytest.mark.parametrize(
    "text, msg",
    [
        ("fragments=['1']\n", "get_train_valid_dataset not found"),
        ("def get_train_valid_dataset(fragment_ids=['1']):\n    pass\n", "fragments"),
        ("def get_train_valid_dataset(fragment_ids=IDS):\n    pass\nfragments=['1']\n", "literal list"),
        ("def get_train_valid_dataset(fragment_ids):\n    pass\nfragments=['1']\n", "no default"),
        ("def get_train_valid_dataset(fragment_ids=['1']):\n    pass\nfragments=['1']\nfragments=['2']\n", "more than once"),
    ],
)
def test_training_script_refuses_unreadable_shapes(text, msg):
    with pytest.raises(mp.ProvenanceError, match=msg):
        mp.parse_training_script(text)


def test_download_script_maps_scrolls_including_superseded_and_uploads():
    assert mp.parse_download_script(DOWNLOAD) == {"111": "Scroll1", "222": "Scroll1", "recto": "Scroll1"}


def test_download_script_refuses_an_id_from_two_scrolls():
    text = DOWNLOAD + "rclone copy :http:/full-scrolls/Scroll4/PHerc1667.volpkg/paths/111/layers/ ./x\n"
    with pytest.raises(mp.ProvenanceError, match="two scrolls"):
        mp.parse_download_script(text)


def _villa(tmp_path: Path, download: str) -> Path:
    d = tmp_path / "villa" / "deprecated" / "ink-detection"
    d.mkdir(parents=True)
    (d / "train_timesformer_og.py").write_text(TRAIN, encoding="utf-8")
    (d / "download.sh").write_text(download, encoding="utf-8")
    return tmp_path / "villa"


def test_cli_report_and_exit_code(tmp_path):
    out = tmp_path / "r.json"
    assert mp.main(["--villa", str(_villa(tmp_path, DOWNLOAD)), "--out", str(out)]) == 0
    r = json.loads(out.read_text(encoding="utf-8"))
    assert r["scrolls_used"] == ["Scroll1"]
    assert r["ids_without_download_source"] == []
    assert set(r["files"]) == {"deprecated/ink-detection/train_timesformer_og.py", "deprecated/ink-detection/download.sh"}


def test_cli_fails_when_an_id_has_no_source(tmp_path):
    villa = _villa(tmp_path, DOWNLOAD.replace("222_superseded", "999"))
    assert mp.main(["--villa", str(villa), "--out", str(tmp_path / "r.json")]) == 1
    r = json.loads((tmp_path / "r.json").read_text(encoding="utf-8"))
    assert r["ids_without_download_source"] == ["222"]


def test_archived_report_matches_pinned_reading():
    r = json.loads((ROOT / "experiments" / "H003-cycle2" / "results" / "m3_training_provenance.json").read_text(encoding="utf-8"))
    assert r["villa_commit"] == "a546cf25691a1349053e6cca87c2fa86c13c1dac"
    assert r["scrolls_used"] == ["Scroll1"] and len(r["train_ids"]) == 17
    assert r["validation_folds"] == ["20231210121321"] and r["weight_loading_calls"] == []
