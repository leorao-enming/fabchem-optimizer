# Introductions

## 30 seconds

Solvent used for cleaning comes back wet. Distillation cannot dry isopropanol beyond about 87 percent, so I modelled
a column followed by a membrane and optimized the operating point. The optimum saves 2.3 percent, about 14 thousand euros a year.
What I care about most is how the result is checked: separate code verifies every solution, and the cost uncertainty is
reported next to the saving.

## 2 minutes

The feed is 1000 kilograms per hour with 40 percent isopropanol. The product must reach 99.5 percent. There is an azeotrope at
about 87 percent, so the column stops at 85 and a pervaporation membrane removes the rest of the water.

The column is one equation system in IDAES and Pyomo, solved with IPOPT. For the vapor-liquid data I compared two published
parameter sets against measurements from other laboratories. Three of four checks passed. One failed, I kept it as a failure, and I
carry both sets through the study.

Early on I saw IPOPT report "optimal" with a wrong answer. So a separate verifier with its own thermodynamics recalculates
balances, equilibrium, membrane area and cost. Nothing counts as a success without it.

The optimum makes a slightly leaner distillate and loses less isopropanol in the waste water. That saves 13.8 thousand euros a
year. The cost itself is uncertain by more than 100 thousand in each direction, but on equal assumptions the optimized design is
cheaper in all 5000 random draws. At the operating point of a published Aspen Plus study, energy use agrees within 5 percent.

The biggest weakness is the membrane model: two parameters on five published points.

## 5 minutes

Use the 2-minute version, then add:

1. **The trade-off.** Close to the azeotrope each extra percent costs much reflux. The membrane does not care about the azeotrope, but
   it is expensive and slows down as the product gets dry. The optimum lies at 83.7 percent instead of the assumed 85.
2. **What limits the optimum.** Three limits are active: bottoms composition, feed subcooling and product purity. I chose the first
   two bounds, so the result says "lose less solvent", not where exactly to stop.
3. **What the optimizer did not see.** I assumed 20 trays. A scan shows that 12 trays are cheaper by 17 thousand euros a year, more
   than the optimization saves. The choice made before the optimization mattered more than the optimization.
4. **Two ways to read uncertainty.** The two cost distributions overlap by 92 percent, which looks like "no difference". That is the
   wrong comparison, because both designs share the same prices. Compared draw by draw, the sign is clear.
5. **Where the model stops.** It refuses purities above 99.5 percent because there are no membrane data. In a map of 99 designs, 32 are
   valid. The others are shown as failures.
6. **What I would do next.** Shorter column, membrane data at other temperatures, a second simulator, one real data set.
