"""enigma2-noip-plugin — providers package.

Importing this package triggers registration of all built-in providers via
their @register decorators.
"""

# Trigger provider registration at package import time.
import providers.noip  # noqa: F401

__all__: list[str] = []

