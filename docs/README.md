# Docs

- `adr/` — architecture decision records, one file per non-obvious engineering
  decision. `0001-c0-feasibility-spike.md` is the most important early one:
  it records the go/no-go result for IDAES/IPOPT environment stability,
  checked in the first two weeks rather than left until Gate C1.
- `c1-` to `c5-gate-evidence.md`: evidence pages for the gate owner. Tables of C2 and the whole C3 page are generated.
- `model-basis-memo.md`, `c3-data-sources.md`: sources, parameters and their limits.
- `report/`: technical report, built by `make report` and `make release-files`.
- `release/`: checklist, release notes draft, licenses, SBOM, checksum. `interview/`: interview package. `demo/`: draft video.
