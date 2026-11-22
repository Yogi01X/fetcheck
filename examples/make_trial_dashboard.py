"""Render every literature-trial report into a single-page HTML review board.

Run from the repository root: python examples/make_trial_dashboard.py
Output: docs/literature_trial/dashboard.html (self-contained, no JS).

Purpose: the verdict pipeline is mechanical, but the human review steps
(DOI resolves? numbers transcribed from the source? assumptions accepted?)
stay manual. This page puts all of them on one screen with checkboxes, so a
reviewer spends seconds per record instead of opening a dozen JSON files.
"""
from pathlib import Path
import json
from datetime import date

REPO = Path(__file__).resolve().parents[1]
TRIAL = REPO / "docs" / "literature_trial"
OUT = TRIAL / "dashboard.html"
TITLE = "fetcheck · literature trial review board"

VERDICT_COLORS = {
    "PASS": "#00A087", "CAUTION": "#E9A319", "UNRELIABLE": "#E64B35",
    "INSUFFICIENT DATA": "#8492A6", "NOT APPLICABLE": "#5A7BB0",
    "INVALID DATA": "#7A1F1F", "ERROR": "#7A1F1F",
}
FLAG_COLORS = {"OK": "#00A087", "NOTE": "#8492A6", "WARN": "#E9A319", "FAIL": "#E64B35"}


def esc(text):
    return (str(text).replace("&", "&amp;").replace("<", "&lt;")
            .replace(">", "&gt;").replace('"', "&quot;"))


def fmt(value):
    if isinstance(value, float):
        return f"{value:.4g}"
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (dict, list)):
        s = json.dumps(value)
        return esc(s[:120] + ("…" if len(s) > 120 else ""))
    return esc(value)


def collect():
    records = _record_index()
    rows = []
    for report_path in sorted(TRIAL.rglob("*.report.json")):
        report = json.loads(report_path.read_text(encoding="utf-8"))
        record_id = report.get("record_id")
        if not record_id or record_id not in records:
            raise ValueError(f"no matching record for report: {report_path}")
        record = records[record_id]
        rows.append((report_path.relative_to(TRIAL).as_posix(), report, record))
    return rows


def _record_index():
    index = {}
    for record_path in sorted(TRIAL.rglob("*.record.json")):
        record = json.loads(record_path.read_text(encoding="utf-8"))
        record_id = record.get("record_id")
        if not record_id:
            raise ValueError(f"record is missing record_id: {record_path}")
        if record_id in index:
            raise ValueError(f"duplicate record_id in trial: {record_id}")
        index[record_id] = record
    return index


def card(rel, report, record):
    verdict = report.get("verdict", "?")
    color = VERDICT_COLORS.get(verdict, "#333")
    source = record.get("source") or report.get("source") or {}
    doi = source.get("doi", "")
    doi_html = (f'<a href="https://doi.org/{esc(doi)}">{esc(doi)}</a>' if doi else "—")
    extracted = report.get("extracted") or {}
    chips = "".join(f'<span class="chip"><b>{esc(k)}</b> {fmt(v)}</span>'
                    for k, v in extracted.items()
                    if not isinstance(v, (list, dict)) and k not in
                    ("valid_mask_4pp", "mu_4pp_hofstein"))
    flags = "".join(
        f'<span class="flag {c["flag"]}" title="{esc(c.get("detail", ""))}">{esc(c["id"])}</span>'
        for c in report.get("checks", []))
    location = source.get("location") or ""
    limitations = source.get("limitations") or ""
    checks = "".join(
        f'<li><span class="flag {c["flag"]}">{c["flag"]}</span> <b>{esc(c["id"])}</b>'
        f' — {esc(c.get("detail", ""))}'
        + (f' <span class="target">[{esc(c["target"])}]</span>' if c.get("target") else "")
        + "</li>"
        for c in report.get("checks", []))
    # QA comparison image for digitized records (sibling of the report)
    qa_rel = rel.rsplit("/", 1)[0] + "/qa_comparison.png"
    qa_img = (f'<h4>Extraction QA — source figure vs re-plotted curve</h4>'
              f'<img class="qa" src="{esc(qa_rel)}" alt="QA comparison">'
              if (TRIAL / qa_rel).exists() else "")
    review_items = [
        "DOI resolves to the intended paper/dataset",
        "Extracted numbers match the source text or data file",
        "Geometry, structure and capacitance transcribed correctly",
        "Assumptions stated in source.limitations are acceptable",
        "Verdict is consistent with the flags shown",
    ]
    if source.get("type") == "digitized_curve":
        review_items.insert(3, "Legend name\u2194color mapping verified (swatch order and ON-current ranking)")
        review_items.insert(4, "Re-plotted curve matches the source figure (QA comparison above)")
    review = "\n".join(
        f'<li><label><input type="checkbox"> {t}</label></li>' for t in review_items)
    return f"""
    <div class="card" style="border-left:4px solid {color}">
      <div class="head">
        <span class="badge" style="background:{color}">{esc(verdict)}</span>
        <span class="rid">{esc(report.get("record_id", report.get("record", rel)))}</span>
        <span class="doi">{doi_html}</span>
      </div>
      <div class="sub">{esc(location)}</div>
      <div class="chips">{chips}</div>
      <div class="flags">{flags}</div>
      <details>
        <summary>human review · evidence · all checks</summary>
        <h4>Review checklist</h4><ul class="review">{review}</ul>
        <h4>Source limitations</h4><p class="lim">{esc(limitations)}</p>
        {qa_img}
        <h4>All checks</h4><ul class="checks">{checks}</ul>
      </details>
    </div>"""


def main():
    rows = collect()
    counts = {}
    for _, report, _ in rows:
        counts[report.get("verdict", "?")] = counts.get(report.get("verdict", "?"), 0) + 1
    summary = " · ".join(f'<span style="color:{VERDICT_COLORS.get(v, "#333")}">'
                         f"{esc(v)} {n}</span>" for v, n in sorted(counts.items()))
    cards = "\n".join(card(*r) for r in rows)
    html = f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<title>{TITLE}</title>
<style>
 body {{ font-family: Arial, Helvetica, sans-serif; margin: 2rem auto; max-width: 60rem;
        padding: 0 1rem; color: #222; }}
 h1 {{ font-size: 1.3rem; }} .sub {{ color: #667; font-size: .8rem; margin: .2rem 0; }}
 .card {{ border: 1px solid #e3e6ea; border-radius: 6px; padding: .6rem .8rem; margin: .7rem 0; }}
 .head {{ display: flex; gap: .6rem; align-items: baseline; flex-wrap: wrap; }}
 .badge {{ color: #fff; font-weight: bold; font-size: .72rem; padding: .12rem .5rem;
          border-radius: 10px; }}
 .rid {{ font-family: Consolas, monospace; font-size: .85rem; font-weight: bold; }}
 .doi {{ font-size: .78rem; }}
 .chips {{ margin: .35rem 0; }} .chip {{ display: inline-block; background: #f2f4f7;
          border-radius: 4px; padding: .1rem .35rem; margin: .1rem .2rem .1rem 0;
          font-size: .74rem; }}
 .flags {{ margin: .25rem 0; }}
 .flag {{ display: inline-block; font-size: .68rem; border-radius: 3px; padding: 0 .3rem;
          margin: .08rem .15rem .08rem 0; background: #eef0f3; color: #333; }}
 .flag.OK {{ background: #00A08722; color: #007055; }} .flag.NOTE {{ background: #8492A622; color: #4a5568; }}
 .flag.WARN {{ background: #E9A31922; color: #8a6405; }} .flag.FAIL {{ background: #E64B3522; color: #a02c1e; }}
 details {{ margin-top: .4rem; }} summary {{ cursor: pointer; font-size: .75rem; color: #345; }}
 img.qa {{ max-width: 100%; border: 1px solid #e3e6ea; border-radius: 4px; margin: .3rem 0; }}
 h4 {{ font-size: .78rem; margin: .5rem 0 .2rem; }} ul {{ margin: .1rem 0; padding-left: 1.1rem; }}
 li {{ font-size: .72rem; margin: .12rem 0; }} .lim {{ font-size: .74rem; color: #445; }}
 .target {{ color: #889; font-size: .65rem; }}
 input {{ transform: scale(.8); }}
</style></head><body>
<h1>{TITLE}</h1>
<p class="sub">Generated {date.today().isoformat()} · {len(rows)} records · {summary}</p>
<p class="sub">Checkboxes are for the human pass: each unchecked item is a review step that
the pipeline deliberately does not automate.</p>
{cards}
</body></html>"""
    OUT.write_text(html, encoding="utf-8")
    print(f"dashboard written: {OUT} ({len(rows)} records)")


if __name__ == "__main__":
    main()
