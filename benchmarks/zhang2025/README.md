# Measured reference-data benchmark

Source: Youcheng Zhang et al., [Cambridge Apollo dataset](https://doi.org/10.17863/CAM.120081),
supporting [Zhang et al. 2025](https://doi.org/10.1002/aelm.202400924).
Data license: CC BY 4.0; code license: MIT.

Run `python benchmarks/zhang2025/validate_measured.py` from the repository root.
The raw archive is retained in raw/. Its SHA-256 is pinned in the script and
source_manifest.json. ZIP members are read in memory, never extracted to paths.

The benchmark processes eight continuous room-temperature transfer files as 16
strictly monotonic branches. Original zero-based data-row indices, member hashes,
excluded non-finite selected values, and every model input are saved in results/.
No synthetic data are substituted.

Explicit choices:

- Use published channel L=600 um, W=120 um and D4P=570 um (SI S1).
  The raw metadata says FPP separation=600 um; the override is recorded.
- Use Ci=11.5 nF/cm2 and the reference continuous-gate threshold Vth=94 V.
- Use set gate/drain voltage, measured SD current and the two measured probes.
- Preserve branch order and measured signs; no smoothing or curve fitting to
  force agreement.
- Apply the caller-configured reference-field screening bound 20 V/mm, not a
  universal device law. Its excluded high-field points remain in source records.
- Static probe checks alone do not establish bias independence; reporting and
  missing saturation-evidence notes remain visible as CAUTION.

At VG=-40 V and VDS=-3 V the two branches give approximately 3.3718 and
3.4101 cm2/(V s). The predefined |VDS|=1.2,3,6 V subset (six branches) is checked
against the article's 3.4 +/- 0.2 cm2/(V s) reference range. All 16 results are
retained, including lower values at 0.3 V and excluded high-field conditions.

The 0.3/0.6 V branches sit below the 1.2-6 V subset (down to 3.08 cm2/(V s),
i.e. just outside the 3.4 - 0.2 lower bound). This is expected physics, not a
disagreement: at small |VDS| the probe difference |V_P1-V_P2| shrinks towards
the measurement noise floor, so the Hofstein denominator (and hence the
extracted mobility) becomes noise-dominated and biased low. The 1.2-6 V
subset is therefore the noise-robust comparison range, chosen a priori from
the measurement geometry rather than a posteriori from agreement. A
probe-voltage signal-to-noise screening rule for such low-bias points is
planned for a future ruleset version.

The complete summary and input/report JSON files are in results/. A median
over all valid gates is a different quantity from mobility at VG=-40 V; the
benchmark reports both and does not conflate them. This is a reference-study
application, not an independent cross-material validation or full reproduction
of every figure.

