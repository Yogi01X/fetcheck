# External literature trial — two FET records

Purpose: run `fetcheck assess` on mobility reports from two published papers
(outside the reference study of Zhang et al. 2025) exactly as a database
ingestion pipeline would, with only the information actually extractable
from the papers' text. Inputs are the JSON records in this directory
(`*.record.json`); outputs are the untouched tool reports (`reports/`).

## Results

| paper | reported μ (cm² V⁻¹ s⁻¹) | extraction | verdict | reading |
|---|---|---|---|---|
| Bittle et al. 2016, *Nat. Commun.*, [DOI 10.1038/ncomms10908](https://doi.org/10.1038/ncomms10908) | 6.0 (low-gate fit) vs 0.9 (high-gate fit), single-crystal rubrene | 2P saturation, V_DS = −20 V | NOT APPLICABLE | The record declares the GCA/MOSFET model inapplicable (`gca_valid = false`), as the paper itself demonstrates: the abrupt turn-on and two-slope transfer are produced by a gate-bias-dependent contact resistance, and the impedance-resolved channel mobility is ~0.9. The tool refuses to certify or "correct" a number under a model the evidence excludes — the as-reported value is retained with its provenance. |
| Zhu et al. 2022, *Nat. Electron.* (accepted manuscript, [preprint DOI 10.21203/rs.3.rs-1023357/v1](https://doi.org/10.21203/rs.3.rs-1023357/v1)) | μ_FE = 19.6, MASnI3 I/Br/Cl p-TFT | 2P transfer (regime not identifiable) | INSUFFICIENT DATA | The claim itself is well supported experimentally (hysteresis-free, textbook-like output curves, 12 % scan-direction mobility variation), but the record lacks L, W, C_i, V_DS and curves — none of the extraction-fidelity criteria can be evaluated. The verdict is therefore not a judgement on the paper but a statement about what a database can certify from reported numbers alone. |

## What this demonstrates

The two cases are the two honest ends of metadata-only ingestion: a paper
whose own evidence invalidates the standard extraction model (recorded as
NOT APPLICABLE rather than silently re-extracted), and a paper whose
numbers cannot be audited without curves and geometry (INSUFFICIENT DATA
rather than trusted on reputation). Where curves and geometry are
available — as in the [Zhang 2025 benchmark](../benchmarks/zhang2025/README.md) —
the same pipeline produces corrected values with a reliability ranking.

## Caveats

- Bittle 2016's gate capacitance (6.06×10⁻⁸ F/cm²) is computed by us from
  the reported 57 nm SiO₂; the channel length is the midpoint of the
  reported 50–100 µm range. Both assumptions are stated in the record.
- Zhu 2022's accessible text does not state the extraction regime or
  geometry; the record therefore leaves them null, which is precisely what
  drives the INSUFFICIENT DATA verdict.

## Round 2 — papers outside the framework citation network

Independent set, added 2026-11-21. Selection criterion: the papers are
absent from Zhang et al. 2025's full text and reference list (verified by
text search) and come from author groups disjoint from both framework
studies.

| paper | reported values | verdict | reading |
|---|---|---|---|
| Steffens et al. 2025, *ACS Appl. Mater. Interfaces*, [DOI 10.1021/acsami.5c17364](https://doi.org/10.1021/acsami.5c17364) | PhC2-BQQDI n-channel TFT (BC/MeSTP, Si): μ_eff,lin = 0.9 cm² V⁻¹ s⁻¹, intrinsic μ₀ = 1.1, R_C·W = 130 Ω cm (TLM), L = 80.7 µm, C_i = 0.6 µF cm⁻² | INSUFFICIENT DATA | No curves are published in extractable form, so the extraction-fidelity criteria cannot run. The record's own parameters are internally consistent: L_1/2 = R_C·W·C_i·μ₀ ≈ 0.9 µm ≪ L, so contact resistance should hardly distort the 2P value — matching the reported μ_eff ≈ μ₀. **Upgraded in Round 5 by digitizing the published transfer curve.** |
| Ling et al. 2026, *J. Am. Chem. Soc.* 148, 12764, [DOI 10.1021/jacs.5c20756](https://doi.org/10.1021/jacs.5c20756) | (PDMA)SnI₄ DJ perovskite FET (SVAD): μ_FET = 0.25 cm² V⁻¹ s⁻¹, L/W = 80/1000 µm, 300 nm SiO₂; local OPTP mobility 3.4 cm² V⁻¹ s⁻¹ | INSUFFICIENT DATA | Geometry and capacitance are complete but curves are absent, so the 0.25 value cannot be certified — only stored with provenance. The 13× gap between local (OPTP) and FET mobility is an extrinsic-limitation flag (grain boundaries, interface traps), the same distinction the criteria layer is built to keep visible. |

Both cases again show the ingestion-time boundary: when only reported
numbers exist, the pipeline stores them with provenance but declines to
certify — regardless of whether the paper is good or bad.

## Round 3 — scope and applicability gates (2026-11-21)

| paper | reported values | verdict | reading |
|---|---|---|---|
| Fu et al. 2026, *Nat. Commun.*, [DOI 10.1038/s41467-026-75302-3](https://doi.org/10.1038/s41467-026-75302-3) | C10-DNTT organic source-gated transistor, L/W = 200/1000 µm, V_sat reduced from −60 to −15 V, on/off 10⁶ at 300 % strain; **no FET mobility extracted** (the authors state the device does not follow V_sat = V_GS − V_TH) | NOT APPLICABLE | `gca_valid = false` and no reported mobility: the pipeline refuses to invent a mobility for a Schottky-barrier-dominated device class where the MOSFET model is explicitly inapplicable. |
| Ling et al. 2026, *J. Am. Chem. Soc.* 148, 12764 (spin-coated control device) | (HDA)SnI₄ SC film: μ_FET = 2.5×10⁻⁴ cm² V⁻¹ s⁻¹, SS = 40.2 V/dec | INSUFFICIENT DATA | Curves absent. The extreme SS flags a trap-dominated interface — the record is stored, the low value is not certified, and no correction is attempted. |

Across all three rounds the verdicts have so far fallen exactly into the
designed buckets — CAUTION/UNRELIABLE only where the physics is runnable,
INSUFFICIENT DATA where evidence is missing, NOT APPLICABLE where the
model is out of scope — which is the behavior a database ingestion layer
needs: decisive where it can be, silent where it cannot.

## Round 4 — curve-level trial on an independent open dataset (2026-11-21)

Dataset: IIT-Flexterra OFET characterisation sweeps, Zenodo
[10.5281/zenodo.17701094](https://doi.org/10.5281/zenodo.17701094)
(CC-BY-4.0; IIT Krahne lab, Flexterra samples, curation S. Bamford).
Raw instrument `.dat` sweeps: W = 100 µm, L = 5 µm, ε_r = 3.01 / 700 nm
dielectric, 291.15 K. Imported by `examples/import_iit_flexterra.py`;
the archive is pinned by the published md5. The dataset predates and is
unrelated to Zhang et al. 2025 — the first fully independent curve-level
run, i.e. the raw-data path that rounds 1–3 could not exercise.

Thresholds are estimated from the data (ELR on the deep-linear transfer),
not taken from any paper: p-type 3.52 V, n-type 3.29 V.

| record | conditions | extracted | verdict | reading |
|---|---|---|---|---|
| ptype_lin | V_DS = −0.1 V, deep-linear window −30…1.5 V | μ_app = 0.059, r = 0.99, μ_eff = 0.058 cm² V⁻¹ s⁻¹ | CAUTION | Short-channel geometry WARN (L = 5 µm). Reverse pass gives 0.053 (−10 % hysteresis). |
| ptype_midbias | V_DS = −5 V, "linear" extraction as often published | — | UNRELIABLE | Deep-linear gate FAIL: \|V_DS\|/overdrive = 15 % > 5 %, so the −5 V sweep cannot yield a certified linear mobility. This is exactly the common literature practice the window gate exists to catch. |
| ptype_sat | V_DS = −30 V | — | INSUFFICIENT DATA | The output curve shows no pinch-off plateau (I₃₀/I₂₀ > 1.15), so saturation_valid is false and the fit is refused. Physically: overdrive ≈ 33 V ≈ V_DS, the device sits at the pinch-off boundary and the current keeps rising. |
| ntype_lin | V_DS = 0.1 V | μ_app = 0.95, μ_eff = 0.92 cm² V⁻¹ s⁻¹ | CAUTION | Geometry WARN as above. |
| ntype_midbias | V_DS = 1 V | μ_app = 1.00 cm² V⁻¹ s⁻¹ | CAUTION | Passes deep-linear (overdrive > 20 V); consistent with the 0.1 V extraction. |
| ntype_sat | V_DS = 30 V | — | INSUFFICIENT DATA | No output plateau; refused on the same evidence basis as ptype_sat. |

Contact-resistance cross-check (`examples/iit_flexterra_contact_series.py`,
Zhang 2025 Eqs. 9–10 on the p-type L = 8–30 µm series at V_G = −30 V,
\|V_D\| ≤ 1 V): R_on scales linearly with L, giving intrinsic
μ = 0.066 cm² V⁻¹ s⁻¹ against the 2P apparent 0.059 (+12 % correction) and
R_C·W = 3.62 kΩ cm — i.e. contact is ≈5 % of R_on at L = 5 µm, consistent
with the small gap. This is the Zhang contact method running end-to-end on
raw data its authors never touched.

QA figures: [transfers](literature_trial/iit_flexterra2021/figs/iit_transfers.png),
[outputs](literature_trial/iit_flexterra2021/figs/iit_outputs.png),
[contact series](literature_trial/iit_flexterra2021/figs/iit_contact_series.png).

## Human-review ergonomics and the surrounding ecosystem

The verdict pipeline is mechanical, but five steps stay human (DOI resolves;
numbers match the source; geometry/structure transcribed correctly;
stated assumptions acceptable; verdict consistent with flags).
`examples/make_trial_dashboard.py` renders all reports into one
self-contained page — [dashboard.html](literature_trial/dashboard.html) —
with verdict badges, extracted numbers, flags, DOIs and a checkbox
checklist per record, so a reviewer spends seconds per record instead of
opening a dozen JSON files.

Similar projects found (2026-11-21):

- **OFET-Database** (Georgia Tech, Persson & McBride 2016,
  *Curr. Opin. Solid State Mater. Sci.*, DOI 10.1016/j.cossms.2016.06.002;
  [github.com/Imperssonator/OFET-Database](https://github.com/Imperssonator/OFET-Database)) —
  the largest literature-compiled OFET processing/property table. Complementary:
  it stores what was reported; OECheck can attach verdict/check columns.
- **[ofetdb_public](https://github.com/aaronliu64/ofetdb_public)** — conjugated-polymer
  process ontology + experimental data repository for OFETs.
- **[ofet_import](https://github.com/event-driven-robotics/ofet_import) + ivplot** —
  imports raw OFET sweeps from public sources into a common Python structure;
  the IIT-Flexterra dataset used above is one of its three sources. A fetcheck
  importer could accept its structure directly.
- [ofet_agent](https://github.com/YajingSun-Group/ofet_agent) (GPT-4 OFET
  optimization agent) and [OE-FET](https://github.com/OE-FET) (instrument
  control) are adjacent but neither reviews literature numbers.

None of these projects runs literature criteria/QA verdicts; that niche is
still open, and the two integration points above (consume `ofet_import`
structures; emit verdict columns for OFET-Database-style tables) are the
practical path into the existing ecosystem.

## Round 5 — digitize-then-check on a published figure (2026-11-21)

When a paper publishes no machine-readable curves, the last resort is to
digitize the printed figure. Target: the Round 2 Steffens record, whose
INSUFFICIENT DATA verdict was caused precisely by missing curves.
`examples/digitize_steffens_fig3.py` downloads the Fig. 3 image from
PMC12781057, crops the PhC2-BQQDI panel (L = 80 µm, W = 200 µm,
V_DS = 0.1 V), calibrates against the figure's tick positions
(x: −1 V and +2 V; y: 10⁻¹³–10⁻⁵ A log-linear, cross-checked against the
readable bottom-row panel), isolates the green MeSTP curve by color and
connected components (legend swatch and inset excluded), and produces an
auditable CSV plus metadata. All digitized values are estimates:
y ≈ 26 px/decade, x ≈ 69 px/V, roughly ±0.04 decade in I and ±0.03 V in V_G.

| quantity | digitized re-extraction | article value | agreement |
|---|---|---|---|
| threshold V_th (ELR) | −0.258 V | turn-on −0.2 to −0.7 V | ✓ |
| μ_lin (linear fit, V_DS = 0.1 V) | 0.758 cm² V⁻¹ s⁻¹ | μ_eff,lin = 0.9 | −16 %, within digitization error |
| reliability factor r | 0.786 | — | WARN (threshold 0.8): the fit window is only ~0.16 V wide and the digitized curve flattens at high V_G |
| verdict | CAUTION | — | consistent with the geometry note and r WARN |

The independent re-extraction lands within ~16 % of the reported value and
reproduces the paper's own turn-on range, which validates the digitization
itself (a badly calibrated extraction would miss by factors, not fractions).
The remaining caveats are honest: log-axis raster digitization cannot beat
the authors' raw data, and the verdict is CAUTION rather than PASS because
the reliability factor within the narrow deep-linear window is 0.79.

For the human pass, the extraction reliability check is visual:
[qa_comparison.png](literature_trial/steffens_digitized/qa_comparison.png)
places the source figure next to the re-plotted digitized curve, and the
trial [dashboard](literature_trial/dashboard.html) embeds it with a
dedicated checkbox ("re-plotted curve matches the source figure") for every
digitized record.

The QA images adapt Figure 3 from Steffens et al., [*Flexible n-Channel Organic Transistors with Low Contact Resistance*](https://doi.org/10.1021/acsami.5c17364), under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The adaptations crop the source panel and add calibration, marker overlays and a re-plotted curve.

Before any extraction the script runs a **legend gate**: it reads the five
legend swatches top to bottom and refuses to proceed unless they are
black/red/blue/magenta/green — i.e. the green MeSTP series is the one being
digitized, not a misread neighbour. A second, softer corroboration checks
the ON-current ranking at the high-V_G end: green (63 px) sits above red
(65.5 px) and black (69 px), consistent with the article reporting MeSTP as
the best-performing thiol. Both checks are recorded in
[extraction_metadata.json](literature_trial/steffens_digitized/extraction_metadata.json)
and the legend check is its own dashboard checkbox.
