# Contributing to Herculaneum

We welcome reproducible experiments, bug reports, tests and focused improvements that help the scientific software community, especially work that can run on modest hardware.

## Local changes

1. Read [AGENTS.md](AGENTS.md) and [TASKS.md](TASKS.md). Discuss substantial changes in a GitHub issue before starting.
2. Create a branch and a focused pull request against `main`. Explain the problem, changes, evidence and limitations.
3. Run `pytest` and provide exact reproduction commands. Do not claim that tests were run unless they were actually executed.
4. Respect the repository's review process: independent review before merging; the human maintainer makes the merge decision.
5. Disclose AI assistance when relevant. Submit only contributions you understand and are entitled to license. Identify third-party code, dependencies and data sources and preserve their notices.

## Scientific experiments

Use spatially separated tuning and test regions; freeze configuration before test evaluation; document provenance, hashes, parameter selection, counts, scores and limitations. Negative results are welcome. A change inspired by a test result requires a new held-out region. Do not commit raw restricted data, credentials or large scans. Check the applicable terms before publishing dataset-derived artifacts.

## Upstream work

For issues in [ScrollPrize/villa](https://github.com/ScrollPrize/villa), inspect existing issues and pull requests to avoid duplication, seek maintainer guidance on ambiguous behavior, reproduce problems on a named upstream commit and include minimal tests. Follow upstream contribution rules and let the human maintainer submit the final contribution. Do not manufacture activity or claim upstream acceptance without an accepted contribution.

## License

See [LICENSE](LICENSE) and [LICENSING.md](LICENSING.md). Third-party materials and data retain their own terms.
