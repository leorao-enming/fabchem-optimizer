# Demo video

`fabchem-demo.mp4` is a **draft**, built by `make demo`: screenshots of the real dashboard on the frozen cases, numbers from the case manifests, English subtitles.
The narration is a macOS computer voice. Record your own voice before publishing; Apple limits the use of its system voices, so check its terms first if you keep them.

Length 153 s: Problem 19 s, Architecture 24 s, Demo 74 s, Results 21 s, Limits 15 s.

| Time | Part | Narration |
|---|---|---|
| 00:00 | Problem | Factories that clean with isopropanol are left with a wet solvent. Distillation alone cannot dry it, because the mixture has an azeotrope near eighty-seven percent. This project combines a column with a membrane, and asks which operating point is cheapest, and how sure we can be. |
| 00:18 | Architecture | The column is one equation system, built with IDAES and Pyomo, and solved with IPOPT. The membrane is a simple flux law, fitted to published data. The cost model uses published prices. A solver can say optimal and still be wrong. So a separate verifier, which uses only basic math, checks every result before it counts. |
| 00:42 | Demo | This is the dashboard. The form opens with the frozen baseline case: feed, trays, purity, steam price, and the thermodynamic data set. |
| 00:54 | Demo | One click solves it in about a second. The process recovers 99.5 percent of the isopropanol, and needs 293 kilowatts of heat. Below are all the streams. |
| 01:07 | Demo | Steam, labor and the membrane modules dominate the cost. All independent checks passed, and the known limits are printed below the result. |
| 01:18 | Demo | The optimizer starts from eight different points. It makes a leaner distillate and loses less isopropanol in the waste water. Three limits are active, and the page names them. |
| 01:30 | Demo | 7 of 8 starts reach the same verified optimum. One did not converge, and it stays in the table. |
| 01:38 | Demo | What if I ask the column for ninety percent? That is beyond the azeotrope. The model says that there is no solution, and shows no invented number. |
| 01:49 | Demo | The stress case maps this. Only 32 of 99 combinations give a valid design. |
| 01:56 | Results | The optimum saves about 14 thousand euros a year, or 2.3 percent. The cost itself is far more uncertain than that. But on equal assumptions, the optimized design was cheaper in every one of five thousand random draws. Against a published Aspen Plus study, energy use agrees within five percent. |
| 02:18 | Limits | There are limits. No plant data. One of four vapor-liquid checks failed, and is reported as failed. The membrane model rests on five data rows. And a shorter column looks cheaper still. That is the next step. |
