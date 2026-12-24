# Docs

- `adr/` — architecture decision records, one file per non-obvious engineering
  decision. `0001-c0-feasibility-spike.md` is the most important early one:
  it records the go/no-go result for IDAES/IPOPT environment stability,
  checked in the first two weeks rather than left until Gate C1.
- `c1-gate-evidence.md`, `c2-gate-evidence.md`: evidence pages for the gate owner. The tables in
  the C2 page are generated from `evidence/c2-*.json`.
- Model-basis memo (feed definition, purity/recovery targets, distillation vs
  dehydration boundary, NRTL parameter candidate sources, VLE validation
  dataset, cost-basis placeholders) lands here per the P0 startup checklist.
- Architecture notes, report source (feeds `make report`), and the interview
  package will land here starting at Gate C4-C5.

Empty of real content at P0 beyond the ADR template.
