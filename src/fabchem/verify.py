"""Independent verification of a finished flowsheet result.

Input is the plain RunResult dictionary (what is written to JSON). Nothing here touches Pyomo,
IDAES or solver state, and none of the model's equations are imported: NRTL, vapor pressure,
enthalpy and the flowsheet topology are written again, in a different form, using only `math`.
What is shared with the model is data only: molar masses, critical constants, Wagner
coefficients and the published NRTL parameters. Enthalpy constants are transcribed separately
from the sources in ADR 0002.

An IPOPT "optimal" is not evidence (ADR 0001 Finding 2); this is the check that decides.
"""

from __future__ import annotations

import math
from typing import Any

from fabchem.ipa_water import MW, NRTL_SETS, PC, TC, WAGNER

T0 = 298.15
CP_RESIDUE_KJ = 75.3326 / 18.01528  # kJ/(kg K): liquid water, NIST

# unit -> (inlet streams, outlet streams, duties)
UNITS: dict[str, tuple[tuple[str, ...], tuple[str, ...], tuple[str, ...]]] = {
    "preheater": (("feed",), ("column_feed",), ("preheater",)),
    "distillation": (("column_feed",), ("distillate", "bottoms"), ("reboiler", "condenser")),
    "dehydrator_feed_heater": (
        ("distillate",),
        ("dehydrator_feed",),
        ("dehydrator_feed_heater",),
    ),
    "dehydrator": (
        ("dehydrator_feed",),
        ("product", "permeate_vapor"),
        ("dehydrator_interstage_heat",),
    ),
    "permeate_condenser": (("permeate_vapor",), ("permeate_condensate",), ("permeate_condenser",)),
}
SPECIES = ("ipa", "water", "nonvolatile")


# ------------------------------------------------------------------ properties, kJ/mol


def _through(T: float, pts: tuple[tuple[float, float], ...]) -> float:
    """Lagrange polynomial through the given points."""
    total = 0.0
    for i, (ti, fi) in enumerate(pts):
        w = 1.0
        for j, (tj, _) in enumerate(pts):
            if i != j:
                w *= (T - tj) / (ti - tj)
        total += w * fi
    return total


# IPA liquid heat capacity, J/mol/K, Zabransky et al. (ADR 0004)
_IPA_CP = ((280.0, 141.829), (320.0, 173.206), (360.0, 205.951), (405.0, 233.880))
_W_LIQ = ((283.15, 0.757024), (343.15, 5.27965), (403.15, 9.84325))
_W_VAP = ((283.15, 45.3842), (343.15, 47.3098), (403.15, 49.0030))


def _dhvap_ipa(T: float) -> float:
    r = T / 508.3
    return 53.38 * math.exp(0.708 * r) * math.pow(1.0 - r, 0.6538)


def molar_enthalpy(c: str, phase: str, T: float) -> float:
    """kJ/mol relative to the pure liquid at 298.15 K."""
    if c == "water":
        return _through(T, _W_LIQ if phase == "liquid" else _W_VAP) - _through(T0, _W_LIQ)
    # Simpson's rule is exact for the cubic heat capacity (ADR 0004)
    cp = [_through(t, _IPA_CP) for t in (T0, 0.5 * (T0 + T), T)]
    liquid = (T - T0) * (cp[0] + 4.0 * cp[1] + cp[2]) / 6000.0
    return liquid if phase == "liquid" else liquid + _dhvap_ipa(T)


def k_values(x_ipa: float, T: float, P: float, nrtl_key: str) -> tuple[float, float]:
    """gamma_i Psat_i / P from the general multicomponent NRTL summation."""
    p = NRTL_SETS[nrtl_key]
    x = (x_ipa, 1.0 - x_ipa)
    tau = ((0.0, p.a[0] + p.b[0] / T), (p.a[1] + p.b[1] / T, 0.0))
    g = [[math.exp(-p.alpha * t) for t in row] for row in tau]
    s = [sum(x[k] * g[k][j] for k in (0, 1)) for j in (0, 1)]
    c = [sum(x[k] * tau[k][j] * g[k][j] for k in (0, 1)) / s[j] for j in (0, 1)]
    out = []
    for i, name in enumerate(("ipa", "water")):
        ln_g = c[i] + sum(x[j] * g[i][j] / s[j] * (tau[i][j] - c[j]) for j in (0, 1))
        th = 1.0 - T / TC[name]
        w = [WAGNER[(name, k)] for k in "ABCD"]
        ln_p = (w[0] * th + w[1] * th * math.sqrt(th) + w[2] * th**3 + w[3] * th**6) / (1 - th)
        out.append(math.exp(ln_g + ln_p) * PC[name] / P)
    return out[0], out[1]


def _bisect(f: Any, lo: float, hi: float) -> float:
    f_lo = f(lo)
    if f_lo * f(hi) > 0:
        raise ValueError("root not bracketed")
    for _ in range(200):
        mid = 0.5 * (lo + hi)
        if mid in (lo, hi):
            break
        if f_lo * f(mid) <= 0:
            hi = mid
        else:
            lo = mid
    return 0.5 * (lo + hi)


def bubble_T(x_ipa: float, P: float, key: str) -> float:
    def f(T: float) -> float:
        k = k_values(x_ipa, T, P, key)
        return x_ipa * k[0] + (1 - x_ipa) * k[1] - 1.0

    return _bisect(f, 290.0, 420.0)


def azeotrope(P: float, key: str) -> dict[str, float]:
    """Composition where the relative volatility is 1 at the bubble point."""

    def f(x: float) -> float:
        k = k_values(x, bubble_T(x, P, key), P, key)
        return k[0] - k[1]

    x = _bisect(f, 0.3, 0.95)
    m = x * MW["ipa"]
    return {"x_ipa": x, "wt_ipa": m / (m + (1 - x) * MW["water"]), "T_K": bubble_T(x, P, key)}


# ------------------------------------------------------------------ balances


def _stream_enthalpy_kW(s: dict[str, Any]) -> float:
    kg = s["kg_h"]
    kj_h = sum(kg[c] / MW[c] * molar_enthalpy(c, s["phase"], s["T_K"]) for c in ("ipa", "water"))
    return (kj_h + kg["nonvolatile"] * CP_RESIDUE_KJ * (s["T_K"] - T0)) / 3600.0


def _energy_residual(h_in: list[float], h_out: list[float], q: list[float]) -> float:
    scale = max(sum(map(abs, q)), sum(map(abs, h_in)), sum(map(abs, h_out)))
    return abs(math.fsum([*h_in, *q, *(-h for h in h_out)])) / scale


def _material_residuals(ins: list[dict], outs: list[dict], names: tuple[str, ...]) -> dict:
    """ins/outs: component mass flows."""
    m_in = math.fsum(s[c] for s in ins for c in names)
    out = {
        "total_mass": abs(
            math.fsum([*(s[c] for s in ins for c in names)] + [-s[c] for s in outs for c in names])
        )
        / m_in
    }
    for c in names:
        c_in, c_out = math.fsum(s[c] for s in ins), math.fsum(s[c] for s in outs)
        out[c] = abs(c_in - c_out) / (c_in if c_in > 0 else m_in)
    return out


def _unit(streams: dict, duties: dict, ins: Any, outs: Any, qs: Any) -> dict[str, float]:
    r = _material_residuals(
        [streams[k]["kg_h"] for k in ins], [streams[k]["kg_h"] for k in outs], SPECIES
    )
    r["energy"] = _energy_residual(
        [_stream_enthalpy_kW(streams[k]) for k in ins],
        [_stream_enthalpy_kW(streams[k]) for k in outs],
        [duties[k] for k in qs],
    )
    return r


def _column_internals(col: dict, streams: dict, sc: dict) -> dict[str, Any]:
    """Residuals of every stage and the condenser, from the reported stage profile."""
    P = sc["column_pressure_kPa"] * 1e3
    key, stages, n = sc["nrtl_set"], col["stages"], len(col["stages"])

    def flow(total: float, comp: dict) -> dict:  # kg/h
        return {c: 1e3 * total * comp[c] * MW[c] for c in ("ipa", "water")}

    def H(total: float, comp: dict, phase: str, T: float) -> float:  # kW
        return total * sum(comp[c] * molar_enthalpy(c, phase, T) for c in comp) / 3.6

    d, r, T_c = col["distillate_kmol_h"], col["reflux_ratio"], col["T_condenser_K"]
    y1 = stages[0]["y"]
    fd = streams["column_feed"]
    feed = {c: fd["kg_h"][c] for c in ("ipa", "water")}
    h_feed = _stream_enthalpy_kW({**fd, "kg_h": {**fd["kg_h"], "nonvolatile": 0.0}})

    worst = {"total_mass": 0.0, "ipa": 0.0, "water": 0.0, "energy": 0.0}
    vle = summation = 0.0
    margin_flow = math.inf

    def record(ins: list, outs: list, h_in: list, h_out: list, q: list) -> None:
        res = _material_residuals(ins, outs, ("ipa", "water"))
        res["energy"] = _energy_residual(h_in, h_out, q)
        for k, v in res.items():
            worst[k] = max(worst[k], v)

    v1 = stages[0]["vapor_kmol_h"]
    record(
        [flow(v1, y1)],
        [flow(r * d, y1), flow(d, y1)],
        [H(v1, y1, "vapor", stages[0]["T_K"])],
        [H((r + 1) * d, y1, "liquid", T_c)],
        [col["condenser_duty_kW"]],
    )
    for i, s in enumerate(stages):
        ins = (
            [flow(r * d, y1)]
            if i == 0
            else [flow(stages[i - 1]["liquid_kmol_h"], stages[i - 1]["x"])]
        )
        h_in = (
            [H(r * d, y1, "liquid", T_c)]
            if i == 0
            else [
                H(
                    stages[i - 1]["liquid_kmol_h"],
                    stages[i - 1]["x"],
                    "liquid",
                    stages[i - 1]["T_K"],
                )
            ]
        )
        q = [col["reboiler_duty_volatile_kW"]] if i == n - 1 else []
        if i < n - 1:
            below = stages[i + 1]
            ins.append(flow(below["vapor_kmol_h"], below["y"]))
            h_in.append(H(below["vapor_kmol_h"], below["y"], "vapor", below["T_K"]))
        if s["stage"] == col["feed_tray"]:
            ins.append(feed)
            h_in.append(h_feed)
        record(
            ins,
            [flow(s["liquid_kmol_h"], s["x"]), flow(s["vapor_kmol_h"], s["y"])],
            h_in,
            [
                H(s["liquid_kmol_h"], s["x"], "liquid", s["T_K"]),
                H(s["vapor_kmol_h"], s["y"], "vapor", s["T_K"]),
            ],
            q,
        )
        k = k_values(s["x"]["ipa"], s["T_K"], P, key)
        for kc, c in zip(k, ("ipa", "water"), strict=True):
            vle = max(vle, abs(kc * s["x"][c] / s["y"][c] - 1.0))
        summation = max(summation, abs(sum(s["x"].values()) - 1), abs(sum(s["y"].values()) - 1))
        margin_flow = min(margin_flow, s["liquid_kmol_h"], s["vapor_kmol_h"])
    k = k_values(y1["ipa"], T_c, P, key)
    vle = max(vle, abs(y1["ipa"] * k[0] + y1["water"] * k[1] - 1.0))
    # preheater outlet at (bubble point - subcooling)
    x_f = feed["ipa"] / MW["ipa"] / sum(feed[c] / MW[c] for c in feed)
    k = k_values(x_f, fd["T_K"] + sc["feed_subcooling_K"], P, key)
    vle = max(vle, abs(x_f * k[0] + (1 - x_f) * k[1] - 1.0))
    return {
        "stage_residuals": worst,
        "vle_relative": vle,
        "mole_fraction_sum": summation,
        "min_stage_flow_kmol_h": margin_flow,
    }


def membrane_area(s: dict[str, Any], key: str, law: dict[str, Any]) -> float:
    """Area from the reported streams: composite Simpson rule on the flux law in w/(1-w)."""
    T, vac, p = law["operating_T_K"], law["vacuum_kPa"], law["parameters"][key]
    d, r = s["dehydrator_feed"]["kg_h"], s["product"]["kg_h"]
    hi, lo = d["water"] / d["ipa"], r["water"] / r["ipa"]

    def inverse_flux(ratio: float) -> float:
        n_i, n_w = 1.0 / MW["ipa"], ratio / MW["water"]
        k = k_values(n_i / (n_i + n_w), T, 1e3, key)[1]  # relative to 1 kPa
        w = ratio / (1.0 + ratio)
        return 1.0 / (p["Q5"] * math.pow(w / 0.05, p["n"]) * (n_w / (n_i + n_w) * k - vac))

    n = 4000
    step = (hi - lo) / n
    total = inverse_flux(lo) + inverse_flux(hi)
    total += sum((4 if i % 2 else 2) * inverse_flux(lo + i * step) for i in range(1, n))
    per_ipa = total * step / 3.0  # m2 per kg/h IPA for the removal at constant IPA
    average = (hi - lo) / per_ipa
    return s["permeate_condensate"]["kg_h"]["water"] / average


def recost(result: dict[str, Any], basis: dict[str, Any], vac_kPa: float) -> dict[str, float]:
    """Annual cost written out again from the reported streams and duties."""
    v = {k: x["value"] for k, x in basis["values"].items()}
    v.update(result["scenario"].get("cost_overrides", {}))
    e, s, d = basis["equipment"], result["streams"], result["duties_kW"]
    area = result["dehydrator"]["area_m2"]
    top = s["distillate"]["total_kg_h"]
    perm = s["permeate_vapor"]["total_kg_h"]
    chill = abs(d["permeate_condenser"])

    def buy(name: str, size: float) -> float:
        c = e[name]
        return c["cost"] * math.exp(c["exponent"] * math.log(size / c["capacity"])) * c["install"]

    torr = vac_kPa * 7.500616827
    lp = math.log(torr)
    leak = 5 + (0.0298 + 0.03088 * lp - 0.0005733 * lp * lp) * math.pow(
        basis["vacuum"]["module_volume_m3_per_m2"] * area * 35.3147, 0.66
    )
    base = v["column_fixed"] + v["column_per_vapor"] * top * (1 + result["column"]["reflux_ratio"])
    n_stages = result["scenario"]["n_trays"] + 2
    ordinary = (
        base * math.pow(n_stages / 10, v["column_stage_exponent"]) * e["column"]["install"]
        + buy("heater", result["scenario"]["feed_kg_h"])
        + buy("pump", top)
        + buy("heater", top)
        + buy("interstage_heater", perm)
        + buy("permeate_condenser", perm)
        + buy("vacuum_pump", leak * 0.45359237 / vac_kPa)
    )
    chiller, module = buy("chiller", chill), v["module_price"] * area * e["module"]["install"]
    up = (1 + v["offsites"]) * (1 + v["engineering"] + v["contingency"]) * v["capex_factor"]

    def annuity(years: float) -> float:
        return 1.0 / sum((1 + v["wacc"]) ** -t for t in range(1, round(years) + 1))

    a25, a20, a5 = (annuity(v[k]) for k in ("plant_life", "chiller_life", "membrane_life"))
    share = v["membrane_share"]
    capital = up * (ordinary * a25 + chiller * a20 + module * (a25 + share * (a5 - a25)))
    heat = sum(q for q in d.values() if q > 0)
    kWh = chill / v["chiller_cop"] + 3.974 * math.pow(leak / torr, 0.963)
    hourly = (
        heat * 3600 / v["steam_latent"] / 1000 * v["steam_price"]
        + kWh / 1000 * v["electricity_price"]
        + abs(d["condenser"]) * 3.6 / v["cooling_water_heat"] * v["cooling_water_price"]
        + (s["bottoms"]["total_kg_h"] + perm) / 1000 * v["waste_price"]
    )
    operating = (
        hourly * v["operating_hours"]
        + v["labor"]
        + v["insurance_maintenance"] * up * (ordinary + chiller + module)
    )
    lost = s["feed"]["kg_h"]["ipa"] - s["product"]["kg_h"]["ipa"]
    loss = lost / 1000 * v["operating_hours"] * v["ipa_price"]
    return {
        "capital_EUR_yr": capital,
        "operating_EUR_yr": operating,
        "tac_with_loss_EUR_yr": capital + operating + loss,
    }


def verify(
    result: dict[str, Any],
    cfg: dict[str, Any],
    c3: dict[str, Any] | None = None,
    basis: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Recompute everything from the reported numbers and compare with frozen tolerances."""
    tol = cfg["tolerances"]
    sc, streams, duties = result["scenario"], result["streams"], result["duties_kW"]
    col = {**result["column"], "condenser_duty_kW": duties["condenser"]}
    complete = "product" in streams
    checks: list[dict[str, Any]] = []

    def check(name: str, observed: float, limit: float, ok: bool | None = None) -> None:
        passed = (observed < limit) if ok is None else ok
        checks.append({"name": name, "observed": observed, "limit": limit, "passed": bool(passed)})

    units = {
        name: _unit(streams, duties, *spec)
        for name, spec in UNITS.items()
        if all(k in streams for k in spec[0] + spec[1])
    }
    outs = ("product", "permeate_condensate", "bottoms") if complete else ("distillate", "bottoms")
    overall = _unit(streams, duties, ("feed",), outs, tuple(duties))
    inside = _column_internals(col, streams, sc)

    b = tol["balance_normalized"]
    for name, r in units.items():
        check(f"balance:{name}", max(r.values()), b)
    check("balance:overall", max(overall.values()), b)
    check("balance:column_stages", max(inside["stage_residuals"].values()), b)
    check("vle", inside["vle_relative"], tol["vle_relative"])
    check("mole_fraction_sum", inside["mole_fraction_sum"], tol["mole_fraction_sum"])
    f_min = inside["min_stage_flow_kmol_h"]
    check("stages_two_phase", f_min, 0.0, f_min > 0.0)

    # the profile, the streams and the scenario must describe the same column
    d_kg = {c: 1e3 * col["distillate_kmol_h"] * col["stages"][0]["y"][c] * MW[c] for c in MW}
    last = col["stages"][-1]
    b_kg = {c: 1e3 * last["liquid_kmol_h"] * last["x"][c] * MW[c] for c in MW}
    link = max(
        *(abs(d_kg[c] / streams["distillate"]["kg_h"][c] - 1) for c in MW),
        *(abs(b_kg[c] / streams["bottoms"]["kg_h"][c] - 1) for c in MW),
        abs(last["T_K"] - streams["bottoms"]["T_K"]) / last["T_K"],
        abs(col["T_condenser_K"] - streams["distillate"]["T_K"]) / col["T_condenser_K"],
        abs(col["feed_tray"] - sc["feed_tray"]),
        abs(len(col["stages"]) - sc["n_trays"] - 1),
        *(
            abs(streams["feed"]["kg_h"][c] - sc["feed_kg_h"] * sc[f"{c}_wt"]) / sc["feed_kg_h"]
            for c in SPECIES
        ),
        abs(streams["feed"]["T_K"] - sc["feed_T_K"]) / sc["feed_T_K"],
    )
    check("streams_match_profile_and_scenario", link, b)

    slack = tol["physical_slack"]
    low = min(v for s in streams.values() for v in s["kg_h"].values())
    check("nonnegative_flows", low, -slack, low >= -slack)
    leak = max(
        s["kg_h"]["nonvolatile"]
        for k, s in streams.items()
        if k not in ("feed", "column_feed", "bottoms")
    )
    check("nonvolatile_only_in_bottoms", leak, 0.0, leak == 0.0)

    def w_ipa(s: dict) -> float:
        return s["kg_h"]["ipa"] / (s["kg_h"]["ipa"] + s["kg_h"]["water"])

    spec = tol["spec_abs_mass_fraction"]
    if sc["column_spec"] == "composition":
        err = max(
            abs(w_ipa(streams["distillate"]) - sc["distillate_ipa_wt"]),
            abs(w_ipa(streams["bottoms"]) - sc["bottoms_ipa_wt"]),
        )
    else:
        err = max(
            abs(sum(d_kg.values()) - sc["distillate_kg_h"]) / sc["feed_kg_h"],
            abs(col["reflux_ratio"] - sc["reflux_ratio"]),
        )
    check("column_specification", err, spec)
    if complete:
        check("product_purity", abs(w_ipa(streams["product"]) - sc["product_ipa_wt"]), spec)

    if complete and sc.get("basis") == "c3":
        assert c3 is not None and basis is not None
        law, area = c3["dehydrator"], result["dehydrator"]["area_m2"]
        limit = c3["tolerances"]["area_relative"]
        check("membrane_area", abs(membrane_area(streams, sc["nrtl_set"], law) / area - 1), limit)
        ipa = streams["permeate_vapor"]["kg_h"]["ipa"]
        check("membrane_ipa_flux", abs(ipa / area / law["ipa_flux_kg_m2_h"] - 1), limit)
        cost = recost(result, basis, law["vacuum_kPa"])
        off = max(abs(cost[k] / result["cost"][k] - 1) for k in cost)
        check("cost", off, c3["tolerances"]["cost_relative"])

    az = azeotrope(sc["column_pressure_kPa"] * 1e3, sc["nrtl_set"])
    top = max(s["y"]["ipa"] for s in col["stages"])
    check("below_model_azeotrope", top, az["x_ipa"], top < az["x_ipa"])

    return {
        "passed": all(c["passed"] for c in checks),
        "checks": checks,
        "unit_residuals": units,
        "overall_residuals": overall,
        "column_stage_residuals": inside["stage_residuals"],
        "azeotrope": az,
        "azeotrope_margin_wt_pct": 100 * (az["wt_ipa"] - w_ipa(streams["distillate"])),
    }
