# fetcheck — FET mobility check

[![tests](https://github.com/Yogi01X/fetcheck/actions/workflows/tests.yml/badge.svg)](https://github.com/Yogi01X/fetcheck/actions/workflows/tests.yml)
![python](https://img.shields.io/badge/python-3.9%2B-blue)
![license](https://img.shields.io/badge/license-MIT-green)

![What contact resistance does to a reported mobility, and how fetcheck recovers it](docs/figures/fig_mobility_distortion.png)

*Demonstration on a synthetic device whose true μ(V_G) and R_C(V_G) are
known by construction. (a) The two-probe (2P) derivative method
underestimates the mobility through contact voltage drops and develops a
spurious near-threshold hump from ∂R_C/∂V_G — the same failure modes
reported experimentally in Cs₀.₁₅FA₀.₈₅SnI₃ FETs, where 2P
linear/saturation extraction gives ≈2 / 5.5 cm² V⁻¹ s⁻¹ against a
four-point-probe (4PP) value of 3.4 ± 0.2 cm² V⁻¹ s⁻¹
([Zhang et al. 2025](https://doi.org/10.1002/aelm.202400924)). (b) The
gated 4PP Hofstein inversion (Eq. 8) recovers the true μ(V_G) to machine
precision, and the reliability factor
([Choi et al. 2018](https://doi.org/10.1038/nmat5035)) ranks 4PP
(r = 0.97) above 2P (r = 0.88).*

A reported mobility is only as good as the formula used to extract it. In
perovskite and organic FETs, almost every published value comes from
two-probe transfer curves fitted with textbook derivative formulas — formulas
that quietly assume negligible contact resistance and a gate-independent
mobility. In these materials neither holds, and the failure is not symmetric:
contact voltage drops make linear-regime mobilities look **too small**, while
a gate-dependent contact resistance inflates saturation values near
threshold — in some reports by more than a factor of three
([Zhang et al., *Adv. Electron. Mater.* 2025](https://doi.org/10.1002/aelm.202400924)).

`fetcheck` packages that critique into an out-of-the-box checker. Hand it a
literature FET record — transfer or output curves, device geometry, gate
capacitance, bias conditions — and it hands back the reported mobility, a
per-criterion reliability verdict, and where possible a **corrected**
mobility: the reliability-factor-corrected value
([Choi et al., *Nat. Mater.* 2018](https://doi.org/10.1038/nmat5035)) from
two-probe data, or the four-point-probe (4PP) Hofstein mobility where probe
voltages exist. It is one member of the **OECheck** family of criteria
packages, built for literature databases that need every number auditable:
the as-reported value, the verdict, and the corrected value all land in the
record with the package version and framework reference attached.

## Quick start

```bash
pip install .            # numpy only; .[plot] / .[test] for extras
fetcheck check           # 7 synthetic-device self-checks (all must PASS)
```

## What it checks

| check | criterion | red flag |
|---|---|---|
| R1 | reliability factor r ≥ 0.8 (Choi 2018) | non-ideal transfer |
| R2 | μ_sat ≈ μ_lin | μ_sat ≫ μ_lin → ∂R_C/∂V_G overestimation |
| R3 | μ independent of \|V_DS\|/L | contact / pinch-off distortion |
| R4 | L/W ≥ 0.5 | small L/W + high μ → R_C-dominated |
| R5 | no μ–V_G hump near threshold | large ∂R_C/∂V_G |
| R6 | geometry, C_i, bias, scan rate, temperature, hysteresis reported | incomplete reporting |
| R7 | (4PP) probe voltage follows V_DS | pinch-off; extraction invalid |

Applicability windows enforced throughout: deeply-linear criterion
|V_DS|/|V_G − V_th| < 5 %; 4PP invalid beyond pinch-off onset
(|V_DS|/L ≳ 20–30 V/mm in the reference study). Flag vocabulary
**OK / NOTE / WARN / FAIL** (NOTE = required information missing or minor
advisory); record verdicts PASS / CAUTION / UNRELIABLE / INSUFFICIENT DATA.

## Usage

```bash
fetcheck check                       # synthetic self-check battery
fetcheck assess record.json          # one JSON record -> JSON report
fetcheck assess records/ -o reports/ # batch directory
fetcheck batch input.csv -o out.csv  # one CSV row per record (curve_file
                                     # column points to per-record curve CSV)
```

```python
from fetcheck import assess_record
report = assess_record(record)   # schema: src/fetcheck/record.py
```

The report carries `package{name, version}`, `extracted{}` (μ_fit, r,
μ_eff), `checks[]` with the flags above, a record-level verdict, and a
`corrected` block with the recommended database value and its method
provenance (`4PP_Hofstein` > `2P_linear_fit_x_reliability` >
`as_reported_unverified`). Rows with missing curves or geometry degrade to
NOTE instead of failing the batch.

## Underlying physics

Reported 2-probe (2P) mobilities are apparent values. Contact resistance
R_C and a gate-voltage-dependent mobility distort the standard derivative
formulas in both directions (Zhang 2025, Eqs. 3–5):

- large R_C → linear-regime mobility **underestimated** (contact voltage drop);
- large ∂R_C/∂V_G near threshold → saturation-regime mobility
  **overestimated** (reported up to >3×, Bittle et al. 2016);
- μ–V_G dependence → derivative methods cannot separate μ from ∂μ/∂V_G.

The rigorous alternative is the gated 4PP measurement analysed with the
Hofstein–Heiman integral MOSFET model — exact within the gradual-channel
approximation, tolerant of μ–V_G dependence, no differentiation:

$$\mu_{4PP} = \frac{D_{4P}}{W\,C_i}\cdot
\frac{|I_{DS}|}{|V_G - V_{th}|\,|V_{P1} - V_{P2}| - \tfrac{1}{2}|V_{P1}^2 - V_{P2}^2|}$$

When only 2P literature data exist, `fetcheck` quantifies the risk (R1–R6)
and corrects what can be corrected (μ_eff = r × μ_fit).

## Validation

All checks run against a **synthetic** GCA device (fetcheck.synth) whose
μ(V_G) and R_C(V_G) are known by construction (`fetcheck check`,
`tests/test_core.py`):

- Hofstein 4PP recovers true μ(V_G) to ~1e-15 (machine precision);
- 2P derivative underestimates the on-state by 16 % and shows the
  near-threshold hump; 2P saturation overestimates by 62 % near threshold;
- Eq. 9–10 recover R_C·W, R_S·W to <2 %; r_4PP = 0.97 > r_2P = 0.88.

## Checked against

- **Synthetic ground truth.** All seven self-checks (`fetcheck check`) run
  on a gradual-channel device with known μ(V_G) and R_C(V_G)
  (`fetcheck.synth`): the Hofstein 4PP inversion recovers the true mobility
  to ~10⁻¹⁵ relative error; the 2P derivative underestimates the on-state
  by 16 % and reproduces the threshold hump; the 2P saturation value
  overestimates by 62 % near threshold; Eqs. 9–10 of the reference study
  recover R_C·W and R_S·W to <2 %.
- **The reference study.** Applicability windows follow Zhang et al. 2025:
  the deep-linear condition |V_DS|/|V_G − V_th| < 5 % and the 4PP
  pinch-off onset at |V_DS|/L ≈ 20–30 V/mm are the paper's own validity
  bounds; the reported 2P/4PP spread (≈2 / 5.5 vs 3.4 ± 0.2 cm² V⁻¹ s⁻¹,
  with R_C/(R_C + R_ch) ≈ 15 % on-state in the 2P geometry) is the regime
  the synthetic device is calibrated to.
- **The wider critique.** The reliability factor and its 0.8 acceptability
  bound are from Choi et al. 2018 (*Nat. Mater.* 17, 2); the >3×
  saturation overestimation bound is as reported by Bittle et al. 2016
  (*Nat. Commun.* 7, 10908) and discussed in Zhang 2025. Validation on
  measured 4PP datasets is on the roadmap.

## Conventions

Geometry in cm, C_i in F/cm² → μ in cm²V⁻¹s⁻¹; R·W in Ω·cm. Signed measured
data; sweep branches must be split before analysis. Derivatives use actual
(non-uniform) V_G spacing, no implicit smoothing. All 2P mobilities are
labelled **apparent**.

## Database integration

`fetcheck` is a criteria package of the **OECheck** family for an
organic-electronics literature database, alongside
[hallcheck](https://github.com/Yogi01X/hallcheck) (carrier density check).
The shared record/report interface contract (envelopes, flag/verdict
vocabulary, corrected-value storage, versioning) is defined in
`SHARED_SCHEMA.md`, to be published with the host database.

## Acknowledgements

Developed with support from the **Bohr platform** (DeepPotential).

## License & citation

MIT (see LICENSE). If you use `fetcheck`, cite
Zhang et al., *Adv. Electron. Mater.* 11, e00924 (2025),
[DOI 10.1002/aelm.202400924](https://doi.org/10.1002/aelm.202400924), and
Choi et al., *Nat. Mater.* 17, 2 (2018),
[DOI 10.1038/nmat5035](https://doi.org/10.1038/nmat5035).
