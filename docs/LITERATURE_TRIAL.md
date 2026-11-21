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
| Steffens et al. 2025, *ACS Appl. Mater. Interfaces*, [DOI 10.1021/acsami.5c17364](https://doi.org/10.1021/acsami.5c17364) | PhC2-BQQDI n-channel TFT (BC/MeSTP, Si): μ_eff,lin = 0.9 cm² V⁻¹ s⁻¹, intrinsic μ₀ = 1.1, R_C·W = 130 Ω cm (TLM), L = 80.7 µm, C_i = 0.6 µF cm⁻² | INSUFFICIENT DATA | No curves are published in extractable form, so the extraction-fidelity criteria cannot run. The record's own parameters are internally consistent: L_1/2 = R_C·W·C_i·μ₀ ≈ 0.9 µm ≪ L, so contact resistance should hardly distort the 2P value — matching the reported μ_eff ≈ μ₀. |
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
