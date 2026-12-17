"""fetcheck: FET mobility and contact-resistance reliability assessment.

Implements the model framework of Zhang et al. 2025, Adv. Electron. Mater.
11, e00924 (DOI: 10.1002/aelm.202400924) for
  (a) rigorous mobility extraction from gated four-point-probe (4PP) FET data
      (Hofstein-Heiman integral method), and
  (b) reliability screening of conventional two-probe (2P) literature data
      (reliability factor, apparent-mobility distortion diagnostics).

Units: geometry in cm, Ci in F/cm^2 -> mobility in cm^2/(V s),
resistance-width products in ohm*cm.
"""

from . import (mobility, reliability, contact, diagnostics, transfer_quality,
               probe_quality, reported, admission, fem_interface)
from .record import assess_record

__version__ = "0.2.1"
__all__ = ["mobility", "reliability", "contact", "diagnostics",
           "transfer_quality", "probe_quality", "reported", "admission", "fem_interface",
           "assess_record"]
