# HERCULANEUM

Independent, human-led research software project supporting the goals of the [Vesuvius Challenge](https://scrollprize.org/): recovering ancient texts from carbonized Herculaneum scrolls without physically unrolling them.

Our focus is **reproducible, resource-efficient ink-detection experiments and useful upstream software investigations**. We work on modest hardware so that researchers and independent contributors without dedicated GPUs can reproduce our baselines.

[Research results](experiments/H001-ink-baseline/results/README.md) · [Upstream investigation](upstream/2482/NOTES.md) · [Contribution guide](CONTRIBUTING.md) · [Task tracker](TASKS.md)

## Current results and evidence

Status as of 8 December 2026, based on the merged work of 3 December 2026.

### H001 — CPU-accessible ink-detection baseline

We evaluated classical image-processing methods on a real, annotated PHerc. Paris 4 surface crop (2,048 × 3,072 pixels, 65 layers). The spatially separated test comprises 80 tiles and 1,310,720 pixels; tuning uses 272 tiles and a 32-pixel margin on either side of the boundary. Method configurations were frozen before evaluation.

| Method | Test precision | Test recall | F1 | F0.5 |
|---|---:|---:|---:|---:|
| Always predict ink | 0.178 | 1.000 | 0.301 | 0.212 |
| Global intensity threshold | 0.198 | 0.842 | 0.321 | 0.234 |
| Local contrast threshold | 0.178 | 0.992 | 0.302 | 0.213 |

These are modest/negative results, not a breakthrough: the simple threshold only slightly improves on the naive baseline, and local contrast provides no useful improvement. The findings apply to this test region only. Further methods require a fresh held-out region.

- [Protocol](experiments/H001-ink-baseline/README.md)
- [Data provenance, commands, scores and limitations](experiments/H001-ink-baseline/results/README.md)
- [Merged experiment PR #7](https://github.com/Tommy1er/herculaneum/pull/7)
- [Merged input-validation and spatial-split safeguards PR #6](https://github.com/Tommy1er/herculaneum/pull/6)

### Upstream investigation — ScrollPrize/villa #2482

We built and ran two official readers on the same synthetic tifxyz surface. On upstream commit `659e2fa`, the readers disagree on whether mask values 1, 128 and 254 preserve a vertex; both agree on the controls 0 and 255. This is a reproducible software interoperability issue, not a claimed upstream fix.

- [Original upstream issue](https://github.com/ScrollPrize/villa/issues/2482)
- [Reproduction, evidence and limitations](upstream/2482/NOTES.md)
- [Recorded CI reproduction](https://github.com/Tommy1er/herculaneum/actions/runs/45866382414)
- [Merged local investigation PR #5](https://github.com/Tommy1er/herculaneum/pull/5)

The upstream maintainers must determine the intended mask semantics before a corrective PR is proposed. The investigation is published here; no upstream acceptance, merged upstream fix or external adoption is claimed. A separate third-party documentation PR (#2703) is credited in the investigation notes.

## Research principles

- Publish reproducible protocols, negative results, limitations and provenance.
- Keep tuning and testing spatially separate; freeze configurations before test evaluation.
- Report precision, recall, F1, F0.5 and underlying confusion counts.
- Prefer small, actionable upstream fixes over duplicate work; seek maintainer input when behavior is ambiguous.
- Keep human oversight and disclose AI assistance. Assistants support research, implementation and review; the human maintainer is responsible for submissions and merge decisions.

## Repository layout

| Path | Purpose |
|---|---|
| `src/herculaneum/` | Python metrics and spatial splitting utilities |
| `tests/` | Automated regression tests |
| `experiments/` | Protocols, frozen settings, scores and reproducibility evidence |
| `upstream/` | Upstream issue investigations and synthetic reproductions |
| `scripts/` | Environment checks and data retrieval tools |
| `notebooks/` | Colab / Kaggle notebooks |
| `docs/` | Research context, decisions and verification reports |
| `TASKS.md`, `AGENTS.md` | Work tracker and collaboration rules |

## Quick start

Python 3.11+ is required. On Linux/macOS:

```bash
git clone https://github.com/Tommy1er/herculaneum.git
cd herculaneum
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python scripts/check_env.py
pytest
```

On Windows PowerShell, activate with ` .venv\Scripts\Activate.ps1` (without the leading space). The reference machine has an AMD Ryzen 3 CPU and 12 GB RAM; local experiments use CPU, with Colab or Kaggle available for GPU experiments when needed.

For H001 reproduction, follow the exact commands and pinned data references in the [results documentation](experiments/H001-ink-baseline/results/README.md). Raw scroll volumes and local data are not intended to be versioned.

## Contributing

Contributions are welcome, especially reproducible bug reports, tests and CPU-friendly experiments. See [CONTRIBUTING.md](CONTRIBUTING.md) and [AGENTS.md](AGENTS.md). The project is independent and is not an official Vesuvius Challenge team or endorsed by its organizers.

Maintainer: [Abdoulaye DOLO (Tommy1er)](https://github.com/Tommy1er). ChatGPT, Claude, GLM and Qwen are AI assistants, not independent human contributors. Existing French documentation remains available in the repository.

## License and third-party materials

See [LICENSE](LICENSE) and [LICENSING.md](LICENSING.md) for the proposed MIT terms covering original project software only, subject to maintainer review before this change is merged. External datasets, scroll imagery, annotations, third-party code and derived material remain subject to their respective rights and terms. The software license does not grant rights in Vesuvius Challenge data. See the [data manifest](experiments/H001-ink-baseline/results/data-manifest.json) and [Vesuvius Challenge](https://scrollprize.org/) for provenance.

## Résumé en français

Herculaneum est un projet indépendant de recherche et de développement logiciel visant à contribuer aux objectifs du Vesuvius Challenge. Notre approche associe expériences de détection d'encre reproductibles sur matériel modeste et investigations techniques utiles au dépôt officiel. Les résultats H001 et la reproduction de la divergence des lecteurs de masques sont documentés ci-dessus. Aucune résolution officielle ni adoption externe n'est revendiquée.
