# Gated four-probe model and future FEM interface

## Status and scope

FETCheck's present numerical method is the gated-four-probe Hofstein--Heiman extraction from signed `VG`, `IDS`, `VP1`, and `VP2` transfer data. The new `fetcheck.fem_interface` module is **only a request-construction and validation contract for a possible external finite-element study**. It contains no mesh generator, solver, numerical FEM result, shunting correction, or mesh-convergence claim. Request readiness is not model applicability, measurement reliability, or database acceptance.

This note rechecks the model boundaries against the verified evidence registry in [LITERATURE_BENCHMARK.md](LITERATURE_BENCHMARK.md). It does not promote reported points to new raw-data validation.

## 1. What the Hofstein/GCA calculation assumes

For source-referred local channel potential \(V(x)\), the conventional gradual-channel approximation (GCA) uses a local gate-controlled sheet charge proportional to

\[
Q(x) \propto C_i\,[V_G-V_{th}-V(x)].
\]

With a uniform effective channel width, a local Ohmic transport law, and a defensible threshold/reference convention, integration between the two probes leads to the implemented Hofstein--Heiman expression

\[
\mu_{4P}=\frac{D_{4P}}{W C_i}\frac{|I_{DS}|}
{|V_G-V_{th}|\,|V_{P1}-V_{P2}|-\tfrac12|V_{P1}^2-V_{P2}^2|}.
\]

The integral avoids differentiating a possibly gate-dependent mobility curve; it does **not** make the underlying device model universally valid. In particular, a finite quotient still depends on:

- the declared source reference, carrier/sign convention, threshold, and probe identities;
- accumulation at both probe locations and a positive, resolved denominator;
- the stated separation representing the actual channel region being integrated;
- approximately one-dimensional transport through a well-defined width and a gate capacitance that is meaningful for the operating conditions;
- no unmodelled probe current path, geometric current redistribution, spatial conductivity variation, or regime change that invalidates the integration assumptions.

[Hofstein and Heiman (1963)](https://doi.org/10.1109/PROC.1963.2488) supply original silicon insulated-gate model provenance, not an OFET-specific validity certificate. [Zhang et al. (2025)](https://doi.org/10.1002/aelm.202400924) demonstrate both the utility of the method and the need to distinguish bias regimes, contact effects, threshold, uncertainty, and apparent/effective/contact-corrected quantities. Their 5% deep-linear screen and 20 V mm⁻¹ pinch-off marker are study-specific, not universal physical cutoffs.

## 2. Evidence tiers: what can and cannot be established

“Present data” below means the existing signed `VG/IDS/VP1/VP2` arrays together with already supplied scalar conditions such as `VDS`, `Vth`, carrier type, `W`, `Ci`, and probe separation. Missing scalars remain missing. A diagnostic flag is not a unique physical identification.

| Effect | Assessable from present transfer data | Requires output sweeps and/or instrument metadata | Requires FEM and/or structural evidence |
|---|---|---|---|
| **Local potential, order, and reference** | Check finite values, signed drain/probe polarity, source-side VP2 to drain-side VP1 ordering under the declared convention, local probe overdrive, denominator sign, and consistency with supplied `VDS`. These are algebraic consistency checks. | Voltmeter offsets, calibration, input common-mode limits, source-reference wiring, probe resolution/noise, and timing are instrument/wiring evidence. A nominal source of 0 V is not a measured reference calibration. | Potential maps establish whether a finite probe samples a representative potential and whether transverse/vertical variation invalidates a point-probe interpretation. |
| **Accumulation** | Signed current/gate response and \(V_G-V_{th}-V_P\) can reject points inconsistent with the declared carrier and local accumulation direction. Smooth monotonicity alone is insufficient. | Reverse sweeps, rate/history metadata, leakage, and output characteristics help distinguish trapping, bias history, and regime changes. | Charge/potential distributions are needed where depletion regions, vertical fields, or spatially varying charge are suspected. |
| **Contacts** | A four-probe difference can exclude ideal series drops outside the probed interval from that particular denominator; this is not a measurement of contact resistance and does not prove contacts are harmless. | Fixed-`VG` output sweeps with `IDS/VP1/VP2`, gate-dependent contact estimates, instrument compliance, and independent TLM/length series provide stronger separation. | Contact geometry, specific contact resistivity, injection barriers, and potential/current fields are needed to model contact spreading and interface-limited transport. |
| **Probe invasiveness/loading** | No present-array check proves non-invasiveness. A local input-resistance/channel-resistance ratio can only screen one loading mechanism when resistance metadata exist. | Voltmeter input resistance/capacitance, bias current, guarding, range, resolution, and direct probe-current evidence are required. | Finite-probe current paths and shunting require a model with realistic probe/channel properties or direct structural/electrical perturbation evidence. |
| **Finite probe width and geometry** | Scalar separation and ordering can be checked if supplied. Raw potentials do not reveal probe width, edge placement, or the effective sampled area. | Microscopy, mask/CAD data, fabrication tolerances, and coordinate metrology supply the actual geometry. | Geometry-resolved FEM or an independently validated geometry correction is needed to estimate finite-width/shunting effects. |
| **Current crowding/fringe currents** | Smooth transfer curves, high \(R^2\), sensible polarity, and a finite Hofstein denominator do not rule out crowding or fringe paths. | Multi-bias/output and geometry series can expose inconsistency but generally do not uniquely localize current paths. | Current-density fields, geometry variation, and/or spatially resolved structural/electrical evidence are needed. |
| **Nonuniform conductivity** | Gate dependence, residuals, or probe inconsistency may flag non-ideality but cannot establish a unique spatial conductivity distribution. | Temperature, bias-history, multi-bias, and repeated-device evidence constrain alternatives; material/instrument characterization remains necessary. | Spatial conductivity maps, thickness/composition/structural measurements, and forward sensitivity calculations are needed for a defensible nonuniform model. |
| **Pinch-off/saturation** | Local-overdrive and field screens can exclude some points, but static transfer data alone cannot establish bias independence or prove saturation. | Output sweeps at matched `VG`, direct saturation/pinch-off evidence, compliance limits, and per-point probe-saturation labels are required. | Potential/charge fields can test the inferred regime, especially near drain and finite probes. |

**Static checks do not rule out probe shunting or current crowding.** They can reject inconsistent inputs; they cannot certify the unobserved current-density field.

### Literature-specific boundaries

- [Choi et al., *Accurate Extraction of Charge Carrier Mobility in 4-Probe Field-Effect Transistors*](https://doi.org/10.1002/adfm.201707105) report geometry-dependent probe-shunting overestimation, including simulated cases up to 350%, across their studied `L/W` and `t/D` ranges. Those values are not a universal correction or acceptance threshold. High-impedance readout alone does not remove finite-probe geometry effects.
- [Pesavento et al. (2004)](https://doi.org/10.1063/1.1806533) is verified as an early explicitly named gated-four-probe contact/gate/temperature study. [Yagi et al. (2004)](https://doi.org/10.1063/1.1645316) directly separated contact and channel behavior in a four-terminal pentacene device. Neither provenance nor contact domination in another device establishes contact correction for the present record.
- [von Hauff et al. (2008)](https://doi.org/10.1515/zna-2008-0910) used approximately 200 TΩ electrometers and identified a current regime where the homogeneous-channel approximation failed. Its approximately 1 nA regime marker and observed contact loss are device-specific; they are not generic pass/fail thresholds.
- Zhang's author-supplied curves support numerical checks of resolution, local accumulation, ordering, and uncertainty. They do not supply a converged FEM shunting factor. The benchmark's article/SI separation override is documented provenance, not a reason to infer unknown probe widths or coordinates in other records.

## 3. Future FEM request API

```python
from fetcheck.fem_interface import build_fem_request, validate_fem_request

built = build_fem_request(record)
request = built["request"]
print(built["ready"])             # input completeness/validity only
print(built["missing_fields"])    # dotted request paths
print(built["validation_errors"])

if built["ready"]:
    validate_fem_request(request) # returns None; raises ValueError on any error
```

The strict JSON Schema is [`src/fetcheck/schemas/fem_request.schema.json`](../src/fetcheck/schemas/fem_request.schema.json), draft 2020-12. The runtime validator has no JSON-Schema dependency and additionally checks cross-field geometry that JSON Schema cannot express. `jsonschema` is used by the tests to verify the shipped schema.

### Request shape and conventions

The current request version is `1.0.0`. All quantities use canonical units; unsupported units are rejected rather than converted implicitly.

| Field | Meaning |
|---|---|
| `schema_version`, `record_id` | Contract version and non-empty source-record identifier. |
| `units` | Required constants: `cm`, `V`, `F_cm^-2`, `S_cm^-1`, `ohm`, and `ohm_cm2`. |
| `channel.length_cm`, `width_cm`, `thickness_cm` | Positive channel dimensions. The footprint is `0 <= x <= length`, `0 <= y <= width`. |
| `electrodes.source`, `electrodes.drain` | Each has `position_cm: {x, y}` and `size_cm: {length, width}`. Positions are centres and sizes are full extents, not half-widths. |
| `probes.vp1`, `probes.vp2` | Each has `position_cm: {x, y}`, finite `width_cm` along x, and `length_cm` along y. VP1 is drain-side and VP2 source-side, matching existing FETCheck data conventions. |
| `probes.separation_cm` | Positive centre separation; must equal `vp1.x - vp2.x`. |
| `conductivity_anisotropy` | Positive `in_plane_S_cm` and `out_of_plane_S_cm`; this is a diagonal tensor approximation, not a claim of measured homogeneity. |
| `gate` | Positive `capacitance_F_cm2` and finite `threshold_V`. |
| `bias` | Finite scalar `source_V`, `drain_V`, and `gate_V`; drain and source must differ for the requested biased solve. A transfer-curve array is not silently reduced to one operating point. |
| `contacts` (optional) | Any non-empty subset of source/drain `*_resistance_ohm` and `*_specific_resistance_ohm_cm2`; values must be non-negative. |

Unknown properties are rejected at every level. All required numbers must be finite JSON numbers, not booleans. Dimensions and conductivities are positive; contact values are non-negative. Rectangles must remain inside the channel footprint. Source must be entirely left of drain; VP1/VP2 must be disjoint, ordered, outside the source/drain rectangles, and consistent with their declared separation. Schema validation handles shape and scalar bounds; `validate_fem_request` handles both those checks and cross-field placement/order/consistency.

### Builder mapping and readiness

Existing record values populate `channel.length_cm/width_cm`, `channel.thickness_cm` when present, `probes.separation_cm`, `gate.capacitance_F_cm2`, `gate.threshold_V`, and scalar source/drain/gate biases. Both current canonical names and established legacy aliases are read. Structural inputs can be supplied under `record["fem"]` in exactly the request shape; explicit FEM values take precedence, and the input record is not modified.

The builder does **not** infer electrode/probe coordinates, finite sizes, thickness, anisotropy, source reference, or a gate operating point from measured curves. An incomplete legacy record therefore normally returns `ready: false` and explicit missing paths. Even `ready: true` means only that the request passed this input contract. It does not mean that GCA is valid, the chosen conductivity model is adequate, or an external solve has converged.

## 4. Prospective result ingestion — not implemented

A future result-ingestion contract should remain separate from the request schema and should require at least the following fields. These names document the intended interchange boundary; no current FETCheck function consumes them.

| Prospective field | Required provenance/meaning |
|---|---|
| `schema_version`, `request_sha256` | Result-contract version and hash of the exact immutable request solved. |
| `solver` | External solver name/version, equation formulation, material law, boundary conditions, probe/contact treatment, and relevant settings. |
| `status` | Explicit solver completion/convergence state; failed or partial runs are not correction evidence. |
| `convergence` | Refinement history, degrees of freedom, monitored quantities, changes between refinements, declared tolerance, and independent verification of spatial convergence. A solver's “completed” message alone is insufficient. |
| `operating_point` | Gate/source/drain bias and material/geometry assumptions actually used, checked against the request hash. |
| `shunting_factors` | Explicitly defined per-probe and/or combined factors, units where applicable, numerator/denominator definitions, reference geometry, and whether they apply to conductance, apparent mobility, or another quantity. |
| `uncertainty` | Standard uncertainties or intervals for each supplied factor and derived correction, units, coverage, method, input uncertainties/sensitivity samples, and covariance where factors are combined. Numerical discretization error and experimental uncertainty must remain distinct. |
| `diagnostics` | Current conservation/residuals and other solver diagnostics needed to audit the run. |
| `provenance` | Solver artifacts/logs and reproducible identifiers sufficient to trace the result. |

No shunting factor, FEM-derived mobility correction, or uncertainty becomes acceptance evidence merely because a JSON object contains it. It must come from an identified external solver run with a matching request, verified convergence, applicable physics/geometry, and a documented uncertainty/provenance chain. Until then such fields remain absent/unknown and cannot upgrade a static assessment. A converged result also supports only its modeled device and conditions; it is not a universal correction law.

No external solver was run for this interface, and no numerical FEM or mesh-convergence result is asserted here.
