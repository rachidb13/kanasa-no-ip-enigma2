"""enigma2-noip-plugin — UI package (Enigma2 screens)."""
from __future__ import annotations

import os
import xml.etree.ElementTree as _ET

__all__: list[str] = ["load_screen_skin"]

_SKIN_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "NoIPPlugin.xml")


def load_screen_skin(screen_name: str):
    """Return the single ``<screen>`` element named *screen_name* from
    NoIPPlugin.xml, serialized as a string (or ``None`` if unavailable).

    Enigma2's ``readSkin`` expects ``self.skin`` to be a lone ``<screen>``
    element. Handing it the full ``<skin>`` wrapper — which holds multiple
    screens — makes it match nothing and apply no skin at all, producing a
    blank screen. So we extract just the one screen each class needs.
    """
    try:
        root = _ET.parse(_SKIN_FILE).getroot()
    except Exception:
        return None
    for screen in root.iter("screen"):
        if screen.get("name") == screen_name:
            return _ET.tostring(screen, encoding="unicode")
    return None
