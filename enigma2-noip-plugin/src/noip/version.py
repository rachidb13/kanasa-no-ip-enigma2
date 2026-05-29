"""Single source of truth for plugin identity / version metadata.

Used by the Enigma2 PluginDescriptors, the Setup/Status screen titles and
the version banner shown in the top-right corner of each screen (feature #8).
Keep VERSION in sync with pyproject.toml and packaging/CONTROL/control.
"""
from __future__ import annotations

__all__ = ["PLUGIN_NAME", "PLUGIN_DESCRIPTION", "VERSION", "RELEASE_DATE", "version_banner"]

PLUGIN_NAME = "KANASA NO-IP"
PLUGIN_DESCRIPTION = "Dynamic DNS updater for No-IP"
VERSION = "1.0.0"
RELEASE_DATE = "2026-05-29"


def version_banner() -> str:
    """Compact one-line banner, e.g. 'v1.0.0  (2026-05-29)'.

    Pure ASCII on purpose — some Enigma2 skin fonts don't carry glyphs like
    the bullet '•', which would render as a blank/box.
    """
    return "v%s  (%s)" % (VERSION, RELEASE_DATE)
