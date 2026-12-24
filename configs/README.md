# Configs

Version-controlled, human-readable configuration: feed/operating scenarios,
`cost_basis` (CAPEX factors, utility prices, discount rate, CEPCI/currency
year — plus, per the Monte Carlo differentiator in section 5.3, declared
*distributions* for the uncertain ones, not just point values), and the NRTL
parameter sets under evaluation (each tagged with its literature source and
declared applicability range — section 5.5).

Nothing here is generated — these are the frozen inputs that `make cases` reads.
`c2/frozen.json`: Gate C2 tolerances, baseline, scenario list and parameter applicability, committed
before the first flowsheet run.
`c3/frozen.json`: Gate C3 criteria, bounds, starting points. `cost_basis.json`: every cost value with source and range.
`cases/*.json`: inputs of the three cases. All were committed before the first run that used them.
