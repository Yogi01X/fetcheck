# fetcheck — FET mobility check

**FET mobility check**: reliability assessment and correction of
field-effect transistor (FET) mobility data — a modular criteria layer for
literature-extracted organic/perovskite electronics databases.

## Introduction

**What this is.** `fetcheck` is an open-source criteria package that takes a
literature-extracted FET record — transfer/output curves plus reported
geometry, gate capacitance and measurement conditions — and returns the
mobility as reported, a reliability verdict, and where possible a *corrected*
mobility (reliability-factor-corrected, or four-point-probe Hofstein
mobility) with full provenance. It is one member of the **OECheck** family
of criteria packages, each built around a published, quantitative critique
of how a common figure of merit is extracted from measurements.

**Why.** FET mobilities in the perovskite and organic literature are almost
always extracted from two-probe transfer curves with formulas (the linear
and saturation derivative methods) that silently break down when contact
resistance is significant or the mobility depends on gate voltage. Zhang
et al. (2025) mapped both failure modes quantitatively on tin-perovskite
devices: linear-regime values are *underestimated* by contact voltage drops,
saturation values are *overestimated* near threshold — in some reported
cases by more than a factor of three. A database that stores such values
as-is propagates a systematic, regime-dependent bias into every downstream
use of the data.

**Why it matters.** Literature-derived databases increasingly feed
meta-analysis and machine-learning models, where a systematic bias in the
target quantity corrupts every conclusion drawn from it. Embedding a
versioned, citable correction layer at ingestion keeps both the as-reported
value (for auditability) and the corrected value (for analysis), together
with an explicit reliability verdict and the framework reference — so the
database's numbers can be defended, reproduced, and re-corrected when the
criteria improve.

`fetcheck` implements the model framework of Zhang et al. 2025
(*Adv. Electron. Mater.* 11, e00924, [DOI: 10.1002/aelm.202400924](https://doi.org/10.1002/aelm.202400924))
and the mobility reliability factor of Choi et al. 2018
(*Nat. Mater.* 17, 2, [DOI: 10.1038/nmat5035](https://doi.org/10.1038/nmat5035)).
It is designed to run **inside a literature-database ingestion pipeline**:
each extracted FET record is checked against contact-resistance and
non-ideality criteria, flagged, and—where possible—assigned a corrected
mobility (effective mobility, or 4PP Hofstein mobility) instead of the
as-reported value.

## Why

Reported 2-probe (2P) FET mobilities are apparent values. Contact resistance
$R_C$ and a gate-voltage-dependent mobility distort the standard derivative
formulas in both directions (Zhang 2025, Eqs. 3–5):

- large $R_C$ → linear-regime mobility **underestimated** (contact voltage drop);
- large $\partial R_C/\partial V_G$ near threshold → saturation-regime mobility
  **overestimated** (reported up to >3×, Bittle et al. 2016);
- $\mu$–$V_G$ dependence → derivative methods cannot separate $\mu$ from
  $\partial\mu/\partial V_G$.

The rigorous alternative is the gated four-point-probe (4PP) measurement
analysed with the Hofstein–Heiman integral MOSFET model (Eq. 8 below).
When only 2P literature data exist, `fetcheck` quantifies the risk and
corrects what can be corrected.

## Install

```bash
pip install .          # core (numpy only)
pip install .[plot]    # + matplotlib for examples
pip install .[test]    # + pytest
```

## Usage

`fetcheck` follows the same interface pattern as its sibling
[hallcheck](../hallcheck/README.md) (Q1D tight-binding Hall model for
doped conducting polymers, Ma et al. 2026): both are **OECheck** criteria
packages with subcommands `check` / (`assess`|`analyze`) / `batch`, and the
shared flag vocabulary **OK / NOTE / WARN / FAIL** (NOTE = required
information missing or minor advisory).
Record-level verdicts are PASS / CAUTION / UNRELIABLE / INSUFFICIENT DATA.

```bash
fetcheck check                        # built-in self-tests (synthetic device)
fetcheck assess record.json           # one JSON record -> JSON report
fetcheck assess records/ -o reports/  # batch directory of JSON records
fetcheck batch input.csv -o out.csv   # one CSV row per record -> CSV report
```

Batch CSV columns (only `label` required): `label, L_cm, W_cm, Ci_F_cm2,
vds_V, vth_V, reported_mu, regime, temperature_K, scan_rate_V_s,
hysteresis_direction, curve_file`. `curve_file` points to a per-record
curve CSV (`vg_V, ids_A`; aliases accepted). Rows without curves get
NOTE-flagged checks instead of failing. See `examples/demo_batch.csv`.

### Python API (record → report)

```python
from fetcheck import assess_record
report = assess_record(record)   # record: dict, schema in fetcheck/record.py
```

The report is JSON-ready and contains: per-check flags (`R1`–`R6`), an
overall verdict, extracted quantities ($\mu_{fit}$, $r$, $\mu_{eff}$), and
a `corrected` block — the recommended value for the database with its
provenance (`4PP_Hofstein` > `2P_linear_fit_x_reliability` >
`as_reported_unverified`), following the shared record/report schema
(see below).

See `examples/literature_record_demo.py` and
`examples/output/mock_record.report.json`.

### Method-level API

| function | paper equation | purpose |
|---|---|---|
| `mobility.derivative_linear` | Eq. 1 | 2P linear μ (apparent) |
| `mobility.derivative_saturation` | Eq. 2 | 2P saturation μ (apparent) |
| `mobility.derivative_4pp` | Eq. 6 | 4PP derivative μ |
| `mobility.hofstein_4pp` | Eq. 8 / SI S2 | **rigorous** 4PP μ($V_G$) |
| `mobility.hofstein_2p` | Eq. 7 | 2P Hofstein with known $R_C$ |
| `mobility.fit_linear_regime` / `fit_saturation_regime` | — | least-squares μ with diagnostics |
| `reliability.reliability_factor` | Choi 2018, SI Sec. 3 | $r$ with configurable reference points |
| `reliability.effective_mobility` | Choi 2018 | $\mu_{eff} = r \times \mu_{fit}$ |
| `contact.extract_resistances` | Eq. 9–10 | $R_C$, $R_S$ from 4PP output curves |
| `contact.convert_geometry` | SI Sec. 10 | $R_C\!\cdot\!W$, $R_S\!\cdot\!W/L$ chip-level conversion |
| `diagnostics.r1`–`r6`, `check_*` | Sec. 2.5–2.7 | criteria layer (below) |

## Criteria layer (database checks)

| check | criterion | red flag |
|---|---|---|
| R1 | reliability factor $r \ge 0.8$ | non-ideal transfer |
| R2 | $\mu_{sat} \approx \mu_{lin}$ | $\mu_{sat} \gg \mu_{lin}$ → $\partial R_C/\partial V_G$ overestimation |
| R3 | μ independent of $\|V_{DS}\|/L$ | contact/pinch-off distortion |
| R4 | $L/W \ge 0.5$ | small $L/W$ + high μ → $R_C$-dominated |
| R5 | no μ–$V_G$ hump near threshold | large $\partial R_C/\partial V_G$ |
| R6 | geometry, $C_i$, bias, scan rate, temperature, hysteresis reported | incomplete reporting |
| R7 | (4PP) probe voltage follows $V_{DS}$ | pinch-off; extraction invalid |

Applicability windows enforced throughout: deeply-linear criterion
$\|V_{DS}\|/\|V_G - V_{th}\| < 5\%$; 4PP invalid beyond pinch-off onset
($\|V_{DS}\|/L \gtrsim 20$–$30$ V/mm in the reference study).

## Key equation (4PP gold standard)

$$\mu_{4PP} = \frac{D_{4P}}{W\,C_i}\cdot
\frac{|I_{DS}|}{|V_G - V_{th}|\,|V_{P1} - V_{P2}| - \tfrac{1}{2}|V_{P1}^2 - V_{P2}^2|}$$

exact within the gradual-channel approximation including the source
contact drop — no differentiation, tolerant to μ–$V_G$ dependence;
requires only $V_{th}$.

## Validation

`examples/validate_synthetic.py` builds a **synthetic** GCA device
($\mu(V_G)$, $R_C(V_G)$ known by construction) and verifies
(`tests/test_core.py` runs the same checks as unit tests):

- Hofstein 4PP recovers true $\mu(V_G)$ to machine precision (~1e-15);
- 2P derivative underestimates on-state μ by 16% (contact drop) and shows
  the near-threshold hump;
- 2P saturation derivative overestimates by 62% near threshold;
- Eq. 9/10 recover $R_C\!\cdot\!W$, $R_S\!\cdot\!W$ to <2%;
- $r_{4PP} = 0.97 > r_{2P} = 0.88$; diagnostics verdict CAUTION on the 2P record.

```bash
fetcheck check                    # same battery, no files written
python examples/validate_synthetic.py   # + figure and CSV snapshots
python tests/test_core.py               # or: pytest tests/
```

## Conventions

- geometry in cm, $C_i$ in F/cm² → μ in cm²V⁻¹s⁻¹; $R\!\cdot\!W$ in Ω·cm;
- signed measured data; sweep branches must be split before analysis;
- derivatives use actual (non-uniform) $V_G$ spacing (`numpy.gradient`),
  no implicit smoothing;
- all 2P mobilities are labelled **apparent**.

## Database integration (shared schema)

fetcheck is one criteria package of the **OECheck** family for an
organic-electronics literature database, alongside
[hallcheck](../hallcheck/README.md) (Q1D Hall model).
The interface contract between the extraction pipeline and all criteria
packages — record envelope, report envelope, flag/verdict vocabulary
(OK/NOTE/WARN/FAIL; PASS/CAUTION/UNRELIABLE/INSUFFICIENT DATA), corrected
value storage, versioning — is defined in
[SHARED_SCHEMA.md](../organic-db-schema/SHARED_SCHEMA.md).
fetcheck's report output already conforms (report envelope with
`package{name, version}`, `checks[]`, `verdict`, `corrected` block);
input field names will migrate to the canonical envelope in v0.2.

## Roadmap

- [ ] input field names migrate to the shared canonical record envelope
- [ ] batch reports with per-material/per-journal statistics
- [ ] import adapters (WebPlotDigitizer CSV, FetCh/JISA, Agilent 4155C)
- [ ] Zenodo DOI for citability

## License & citation

MIT (see LICENSE). If you use `fetcheck`, cite Zhang et al. 2025
(DOI: 10.1002/aelm.202400924) and Choi et al. 2018 (DOI: 10.1038/nmat5035).
