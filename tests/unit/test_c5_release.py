"""Release material: generated pages are current, and quoted numbers match the evidence."""

import hashlib
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
import build_report  # noqa: E402
import c3_report  # noqa: E402

import fabchem  # noqa: E402


def text(path):
    return (ROOT / path).read_text(encoding="utf-8")


def kpis(case):
    return json.loads(text(f"cases/{case}/manifest.json"))["kpis"]


def test_generated_pages_are_current():
    assert text("docs/c3-gate-evidence.md") == c3_report.render()
    assert text("docs/report/report.md") == build_report.render()
    assert text("docs/report/report.html") == build_report.to_html(build_report.render())


def test_report_has_the_required_sections_in_order():
    heads = re.findall(r"^## \d+\. (.+)$", text("docs/report/report.md"), re.M)
    assert heads == [
        "Executive summary",
        "Problem",
        "Engineering background",
        "Assumptions and data",
        "Architecture",
        "Methods",
        "Validation",
        "Case studies",
        "Limitations",
        "Future work",
    ]


def test_report_figures_exist_and_are_the_case_figures():
    for name in re.findall(r"\]\(figures/(.+?)\)", text("docs/report/report.md")):
        copy = (ROOT / "docs" / "report" / "figures" / name).read_bytes()
        source = list(ROOT.glob(f"cases/*/figures/{name}"))
        assert name == "architecture.png" or source[0].read_bytes() == copy


def test_pdf_checksum():
    digest, path = text("docs/release/SHA256SUMS").split()
    assert hashlib.sha256((ROOT / path).read_bytes()).hexdigest() == digest


def test_numbers_written_by_hand_match_the_manifests():
    b, o = kpis("validated-baseline"), kpis("baseline-vs-optimized")
    s = kpis("stress-scenarios")
    k = 1e-3
    saving = f"{o['saving_EUR_yr'] * k:.1f}"
    band = f"{o['mc_optimized_p5_EUR_yr'] * k:.0f}", f"{o['mc_optimized_p95_EUR_yr'] * k:.0f}"
    pct, overlap = f"{o['saving_pct']:.1f}", f"{100 * o['mc_overlap']:.0f}"
    base_band = f"{o['mc_baseline_p5_EUR_yr'] * k:.0f}-{o['mc_baseline_p95_EUR_yr'] * k:.0f}"
    expected = {
        "README.md": [
            f"{o['optimized_distillate_ipa_wt_pct']:.2f}",
            f"{b['overall_ipa_recovery_pct']:.2f} %",
            f"{o['optimized_overall_ipa_recovery_pct']:.2f} %",
            f"{b['total_heating_kW']:.0f} kW",
            f"{o['optimized_total_heating_kW']:.0f} kW",
            f"{b['tac_with_loss_EUR_yr'] * k:.0f} k€",
            f"{o['optimized_tac_with_loss_EUR_yr'] * k:.0f} k€",
            base_band,
            "-".join(band),
            saving,
            f"{pct} %",
            f"{overlap} %",
        ],
        "docs/release/release-notes-draft.md": [saving, f"{pct} %", " and ".join(band)],
        "docs/interview/introductions.md": [
            f"{saving} thousand",
            f"{pct} percent",
            f"{overlap} percent",
            f"{s['map_success']} are",
        ],
        "docs/interview/question-cards.md": [
            " to ".join(band),
            f"{b['heating_change_with_barbieri_pct']:.1f} percent",
        ],
        "docs/interview/resume-bullets.md": [f"{pct} %", f"{overlap} %"],
    }
    for path, numbers in expected.items():
        page = " ".join(text(path).split())
        assert not [n for n in numbers if n not in page], path
    assert o["mc_probability_cheaper"] == 1.0  # "all 5,000 draws"


def test_twelve_question_cards_and_sbom_version():
    assert len(re.findall(r"^\*\*\d+\. ", text("docs/interview/question-cards.md"), re.M)) == 12
    sbom = json.loads(text("docs/release/sbom.json"))
    assert sbom["metadata"]["component"]["version"] == fabchem.__version__


def test_energy_agreement_claim():
    c = json.loads(text("evidence/c3-literature.json"))["check"]["comparison"]
    for k in ("steam_t_yr", "electricity_MWh_yr", "cooling_water_m3_yr"):
        assert abs(c[k]["relative_difference"]) < 0.05
