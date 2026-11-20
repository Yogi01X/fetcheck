"""Metadata-only plugin descriptor; no dependency on the database host."""
from . import __version__
from .record import assess_record

plugin = {"name": "fetcheck", "version": __version__,
          "schema_version": "0.2.0",
          "techniques": ("fet_2p", "fet_4pp"), "assess": assess_record}
