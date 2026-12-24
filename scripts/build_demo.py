"""Build the draft demo video docs/demo/fabchem-demo.mp4 (macOS: Chrome, node, ffmpeg, say).

Slides and script are here; the demo part is screenshots of the real dashboard running the
frozen cases (scripts/capture_demo.mjs). Numbers come from the case manifests. The video has
no sound: `say` only sets how long each part stays on screen, and the text is part of the picture.
It stays a draft until the owner records the narration.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

from build_report import CHROME

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "demo"
PORT = 8519
STYLE = """<style>body{margin:0;width:1280px;height:720px;background:#fff;color:#191919;
font:27px/1.45 "Helvetica Neue",Arial;display:flex;flex-direction:column;justify-content:center;
box-sizing:border-box;padding:0 90px}h1{font-size:46px;line-height:1.2;margin:0 0 26px}
p{margin:0 0 16px}img{max-width:100%;max-height:480px;align-self:center}b{color:#1c5fae}
.big{font-size:60px;font-weight:700;line-height:1.1}.row{display:flex;gap:60px}
.row div{flex:1}small{color:#666;font-size:21px;display:block}</style>"""


def kpis(case: str) -> dict:
    path = ROOT / "cases" / case / "manifest.json"
    return json.loads(path.read_text(encoding="utf-8"))["kpis"]


def segments() -> list[tuple[str, str, str]]:
    """(section, picture or slide HTML, narration)."""
    b, o, s = (kpis(c) for c in ("validated-baseline", "baseline-vs-optimized", "stress-scenarios"))
    figure = (ROOT / "docs" / "report" / "figures" / "architecture.png").as_uri()
    save, pct = o["saving_EUR_yr"] / 1e3, o["saving_pct"]
    lo, hi = o["mc_optimized_p5_EUR_yr"] / 1e3, o["mc_optimized_p95_EUR_yr"] / 1e3
    return [
        (
            "Problem",
            "<h1>Recovering clean isopropanol from a wet solvent stream</h1>"
            "<p>Feed: 1000 kg/h, 40 wt% isopropanol. Goal: 99.5 wt%.</p>"
            "<p>Distillation stops near <b>87 wt%</b>: the azeotrope.</p>"
            "<small>Simulated results. Screening-level cost.</small>",
            "Factories that clean with isopropanol are left with a wet solvent. Distillation "
            "alone cannot dry it, because the mixture has an azeotrope near eighty-seven percent. "
            "This project combines a column with a membrane, and asks which operating point is "
            "cheapest, and how sure we can be.",
        ),
        (
            "Architecture",
            f'<h1>One model, checked by separate code</h1><img src="{figure}">',
            "The column is one equation system, built with IDAES and Pyomo, and solved with IPOPT. "
            "The membrane is a simple flux law, fitted to published data. The cost model uses "
            "published prices. A solver can say optimal and still be wrong. So a separate "
            "verifier, which uses only basic math, checks every result before it counts.",
        ),
        (
            "Demo",
            "01-form",
            "This is the dashboard. The form opens with the frozen baseline case: feed, trays, "
            "purity, steam price, and the thermodynamic data set.",
        ),
        (
            "Demo",
            "02-result",
            f"One click solves it in about a second. The process recovers "
            f"{b['overall_ipa_recovery_pct']:.1f} percent of the isopropanol, and needs "
            f"{b['total_heating_kW']:.0f} kilowatts of heat. Below are all the streams.",
        ),
        (
            "Demo",
            "03-charts",
            "Steam, labor and the membrane modules dominate the cost. All independent checks "
            "passed, and the known limits are printed below the result.",
        ),
        (
            "Demo",
            "04-optimum",
            "The optimizer starts from eight different points. It makes a leaner distillate and "
            "loses less isopropanol in the waste water. Three limits are active, and the page "
            "names them.",
        ),
        (
            "Demo",
            "05-starts",
            f"{o['verified_starts']} of {o['n_starts']} starts reach the same verified optimum. "
            "One did not converge, and it stays in the table.",
        ),
        (
            "Demo",
            "06-infeasible",
            "What if I ask the column for ninety percent? That is beyond the azeotrope. The model "
            "says that there is no solution, and shows no invented number.",
        ),
        (
            "Demo",
            "09-feasibility",
            f"The stress case maps this. Only {s['map_success']} of {s['map_points']} "
            "combinations give a valid design.",
        ),
        (
            "Results",
            f"<h1>What the optimization is worth</h1><div class=row><div><p class=big>"
            f"{save:.1f} k€/yr</p><small>saving, {pct:.1f} % of cost including lost solvent"
            f"</small></div><div><p class=big>{lo:.0f}-{hi:.0f} k€/yr</p><small>uncertainty of "
            "the cost itself, 5-95 %</small></div></div><p style='margin-top:40px'>Cheaper in "
            "every one of 5000 equal draws.<br>Energy use within 5 % of a published Aspen Plus "
            "case.</p>",
            f"The optimum saves about {save:.0f} thousand euros a year, or {pct:.1f} percent. The "
            "cost itself is far more uncertain than that. But on equal assumptions, the optimized "
            "design was cheaper in every one of five thousand random draws. Against a published "
            "Aspen Plus study, energy use agrees within five percent.",
        ),
        (
            "Limits",
            "<h1>Limits and next steps</h1><p>No plant data. One of four vapor-liquid checks "
            "failed and is reported.</p><p>The membrane model rests on five published rows.</p>"
            "<p>A shorter column looks cheaper still.</p>",
            "There are limits. No plant data. One of four vapor-liquid checks failed, and is "
            "reported as failed. The membrane model rests on five data rows. And a shorter column "
            "looks cheaper still. That is the next step.",
        ),
    ]


# Picture on top, a band for the text below it.
FRAME = """<meta charset=utf-8><style>body{{margin:0;width:1280px;height:720px;background:#fff;
overflow:hidden}}
img{{display:block;margin:0 auto;height:592px;max-width:1280px;object-fit:contain}}
p{{margin:0;height:128px;box-sizing:border-box;padding:0 60px;display:flex;align-items:center;
justify-content:center;text-align:center;border-top:1px solid #ddd;background:#f6f6f6;color:#191919;
font:20px/1.32 "Helvetica Neue",Arial}}</style><img src="{image}"><p>{words}</p>"""


def run(*args: object) -> str:
    return subprocess.run([str(a) for a in args], check=True, capture_output=True, text=True).stdout


def stamp(t: float) -> str:
    ms = round(t * 1000)
    return f"{ms // 3600000:02}:{ms // 60000 % 60:02}:{ms // 1000 % 60:02},{ms % 1000:03}"


def main() -> int:
    chrome = next((p for c in CHROME if c and (p := shutil.which(c))), None)
    missing = [t for t in ("node", "ffmpeg", "ffprobe", "say") if not shutil.which(t)]
    if chrome is None or missing:
        print("missing:", ", ".join([*missing, *([] if chrome else ["Chrome"])]), file=sys.stderr)
        return 1
    OUT.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        app = subprocess.Popen(
            [sys.executable, "-m", "streamlit", "run", str(ROOT / "app" / "main.py"),
             "--server.headless", "true", "--server.port", str(PORT)],
            cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )  # fmt: skip
        try:
            url = f"http://localhost:{PORT}"
            for _ in range(60):
                try:
                    urllib.request.urlopen(url + "/_stcore/health", timeout=1).read()
                    break
                except OSError:
                    time.sleep(0.5)
            print(run("node", ROOT / "scripts" / "capture_demo.mjs", chrome, url, work).strip())
        finally:
            app.terminate()
            app.wait()

        parts, subs, script, t = [], [], [], 0.0
        lengths: dict[str, float] = {}
        shot = (chrome, "--headless=new", "--hide-scrollbars", "--window-size=1280,720",
                "--force-device-scale-factor=1.5")  # fmt: skip
        for i, (section, picture, words) in enumerate(segments()):
            image = work / f"{picture}.png"
            if picture.startswith("<"):
                page, image = work / f"slide{i}.html", work / f"slide{i}.png"
                page.write_text(f"<meta charset=utf-8>{STYLE}<body>{picture}", encoding="utf-8")
                run(*shot, f"--screenshot={image}", page.as_uri())
            page, frame = work / f"frame{i}.html", work / f"frame{i}.png"
            page.write_text(FRAME.format(image=image.as_uri(), words=words), encoding="utf-8")
            run(*shot, f"--screenshot={frame}", page.as_uri())
            voice, clip = work / f"{i}.aiff", work / f"{i}.mp4"
            run("say", "-v", "Samantha", "-r", 148, "-o", voice, words)
            probe = ("ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0")
            length = round(float(run(*probe, voice)) + 1.4, 2)
            run("ffmpeg", "-y", "-loop", 1, "-framerate", 25, "-i", frame, "-an",
                "-vf", "scale=1920:1080,format=yuv420p", "-t", length, "-c:v", "libx264", "-tune",
                "stillimage", "-crf", 24, clip)  # fmt: skip
            parts.append(f"file '{clip}'")
            subs.append(f"{i + 1}\n{stamp(t)} --> {stamp(t + length)}\n{words}\n")
            script.append(f"| {stamp(t)[3:8]} | {section} | {words} |")
            lengths[section] = lengths.get(section, 0.0) + length
            t += length
        (work / "list.txt").write_text("\n".join(parts), encoding="utf-8")
        (OUT / "fabchem-demo.srt").write_text("\n".join(subs), encoding="utf-8")
        run("ffmpeg", "-y", "-f", "concat", "-safe", 0, "-i", work / "list.txt", "-c", "copy",
            "-movflags", "+faststart", OUT / "fabchem-demo.mp4")  # fmt: skip
    head = [
        "# Demo video",
        "",
        "`fabchem-demo.mp4` is a **draft**, built by `make demo`: screenshots of the real "
        "dashboard on the frozen cases, numbers from the case manifests. **It has no sound**; the "
        "text is shown below the picture and is also in `fabchem-demo.srt`.",
        "A version with the owner's narration follows after v1.0.0. "
        "The table is the script for it.",
        "",
        f"Length {t:.0f} s: " + ", ".join(f"{k} {v:.0f} s" for k, v in lengths.items()) + ".",
        "",
        "| Time | Part | Narration |",
        "|---|---|---|",
    ]
    (OUT / "README.md").write_text("\n".join([*head, *script, ""]), encoding="utf-8")
    print(f"video {t:.0f} s:", {k: round(v) for k, v in lengths.items()})
    return 0


if __name__ == "__main__":
    sys.exit(main())
