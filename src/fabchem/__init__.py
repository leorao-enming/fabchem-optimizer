"""fabchem-optimizer computation core.

C1 (thermodynamics) modules:

- `fabchem.ipa_water`: constants, sourced NRTL parameter sets, independent numpy VLE reference
- `fabchem.nrtl_tdep`: IDAES property package with T-dependent NRTL tau
- `fabchem.nrtl_start`: initializer for that package's flash states

C2 (baseline flowsheet) modules:

- `fabchem.scenario`: `Scenario`, `RunResult`, the frozen configuration
- `fabchem.enthalpy`: sourced enthalpies (ADR 0002)
- `fabchem.column`: equation-oriented preheater + equilibrium-stage column
- `fabchem.flowsheet`: `simulate(scenario) -> RunResult`, including the REDUCED-ORDER
  dehydration unit (ADR 0003)
- `fabchem.verify`: independent verification of a finished result, without Pyomo

- `fabchem.dehydration`: fitted membrane flux law (ADR 0005)
- `fabchem.tea`, `fabchem.uncertainty`: screening-level cost model and Monte Carlo
- `fabchem.optimize`: `optimize(scenario, objective) -> OptimizationResult`

app/ only calls into this package via
simulate()/optimize(), never touching Pyomo variables directly.
"""

__version__ = "1.0.0rc1"
