"""Pytest configuration for desktop testing.

Stubs the Enigma2 / Twisted / ConfigElement runtime imports so the pure-logic
modules under noip/ and providers/ can be imported on a plain Python 3.12
desktop without an Enigma2 box. UI modules (ui/) are NOT covered by these
stubs; they require a real Enigma2 runtime and are smoke-tested via the
quickstart procedure (per plan.md).
"""
from __future__ import annotations

import sys
import types
from typing import Any


def _make_stub_module(name: str, **attrs: Any) -> types.ModuleType:
    mod = types.ModuleType(name)
    for k, v in attrs.items():
        setattr(mod, k, v)
    sys.modules[name] = mod
    return mod


class _ConfigValue:
    """Lightweight stand-in for ConfigElement, sufficient for unit tests."""

    def __init__(self, value: Any = None, choices: list[Any] | None = None) -> None:
        self.value = value
        self.choices = choices or []
        self._notifiers: list[Any] = []

    def addNotifier(self, fn: Any, initial_call: bool = False, immediate_feedback: bool = True) -> None:
        self._notifiers.append(fn)
        if initial_call:
            fn(self)

    def save(self) -> None:
        pass


class _ConfigSubsection:
    def __init__(self) -> None:
        self._children: dict[str, Any] = {}

    def __getattr__(self, name: str) -> Any:
        if name.startswith("_"):
            raise AttributeError(name)
        if name not in self._children:
            self._children[name] = _ConfigSubsection()
        return self._children[name]

    def __setattr__(self, name: str, value: Any) -> None:
        if name.startswith("_"):
            object.__setattr__(self, name, value)
        else:
            self._children[name] = value

    def save(self) -> None:
        pass


def _install_stubs() -> None:
    """Install minimal stubs for Enigma2-only modules."""

    # Components.config
    config_mod = _make_stub_module("Components")
    cfg_sub = _make_stub_module("Components.config")
    config_mod.config = _ConfigSubsection()  # type: ignore[attr-defined]
    cfg_sub.config = config_mod.config  # type: ignore[attr-defined]
    cfg_sub.ConfigText = lambda default="", fixed_size=False: _ConfigValue(default)
    cfg_sub.ConfigPassword = lambda default="", fixed_size=False: _ConfigValue(default)
    cfg_sub.ConfigYesNo = lambda default=False: _ConfigValue(default)
    cfg_sub.ConfigInteger = lambda default=0, limits=(0, 0): _ConfigValue(default)
    cfg_sub.ConfigSelection = lambda choices, default=None: _ConfigValue(default, choices)
    cfg_sub.ConfigSubsection = _ConfigSubsection
    cfg_sub.NoSave = lambda x: x
    cfg_sub.getConfigListEntry = lambda *args: args
    cfg_sub.configfile = types.SimpleNamespace(save=lambda: None)

    # enigma (eTimer)
    eni = _make_stub_module("enigma")

    class _ETimer:
        def __init__(self) -> None:
            self.timeout = types.SimpleNamespace(get=lambda: _Sig())
            self._running = False
            self._interval_ms = 0

        def start(self, interval_ms: int, singleShot: bool = False) -> None:
            self._interval_ms = interval_ms
            self._running = True

        def stop(self) -> None:
            self._running = False

        def isActive(self) -> bool:
            return self._running

    class _Sig:
        def __init__(self) -> None:
            self._cbs: list[Any] = []

        def append(self, cb: Any) -> None:
            self._cbs.append(cb)

        def remove(self, cb: Any) -> None:
            if cb in self._cbs:
                self._cbs.remove(cb)

    eni.eTimer = _ETimer

    # twisted shims (sufficient for retry/state-machine tests; not for real I/O)
    tw = _make_stub_module("twisted")
    tw_internet = _make_stub_module("twisted.internet")

    class _Deferred:
        def __init__(self) -> None:
            self._cbs: list[Any] = []
            self._ebs: list[Any] = []
            self._result: Any = None
            self._fired: bool = False
            self._failed: bool = False

        def addCallback(self, fn: Any, *a: Any, **kw: Any) -> "_Deferred":
            if self._fired and not self._failed:
                self._result = fn(self._result, *a, **kw)
            else:
                self._cbs.append((fn, a, kw))
            return self

        def addErrback(self, fn: Any, *a: Any, **kw: Any) -> "_Deferred":
            if self._fired and self._failed:
                self._result = fn(self._result, *a, **kw)
                self._failed = False
            else:
                self._ebs.append((fn, a, kw))
            return self

        def addBoth(self, fn: Any) -> "_Deferred":
            self.addCallback(fn)
            self.addErrback(fn)
            return self

        def callback(self, result: Any) -> None:
            self._result = result
            self._fired = True
            self._failed = False
            cbs = self._cbs
            self._cbs = []
            for fn, a, kw in cbs:
                self._result = fn(self._result, *a, **kw)

        def errback(self, fail: Any) -> None:
            self._result = fail
            self._fired = True
            self._failed = True
            ebs = self._ebs
            self._ebs = []
            for fn, a, kw in ebs:
                self._result = fn(self._result, *a, **kw)
                self._failed = False

    tw_defer = _make_stub_module("twisted.internet.defer")
    tw_defer.Deferred = _Deferred
    tw_defer.succeed = lambda v: (lambda d: (d.callback(v) or d))(_Deferred())
    tw_defer.fail = lambda f: (lambda d: (d.errback(f) or d))(_Deferred())

    tw_reactor = _make_stub_module("twisted.internet.reactor")
    tw_reactor.callLater = lambda delay, fn, *a, **kw: None
    tw_reactor.connectTCP = lambda host, port, factory, timeout=30: None

    tw_web = _make_stub_module("twisted.web")
    tw_web_client = _make_stub_module("twisted.web.client")

    class _Agent:
        def __init__(self, *a: Any, **kw: Any) -> None:
            pass

        def request(self, method: bytes, uri: bytes, headers: Any = None, body: Any = None) -> _Deferred:
            return _Deferred()

    tw_web_client.Agent = _Agent
    tw_web_client.HTTPConnectionPool = lambda reactor, persistent=True: types.SimpleNamespace()
    tw_web_client.readBody = lambda response: _Deferred()

    tw_web_http_headers = _make_stub_module("twisted.web.http_headers")
    tw_web_http_headers.Headers = lambda d=None: d or {}


_install_stubs()


