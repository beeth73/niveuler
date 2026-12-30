# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.
"""Parts not yet tried against the real services they talk to say so when used (0.1.5).

`nl.models` with a cloud endpoint, sound generation through one, and `nl.mcp.connect` were marked experimental in
API.md only; a person using them heard nothing (second outside review, 30 Dec 2026, asked whether they are premature).
They now raise one ExperimentalWarning per endpoint or connector a session, and are frozen until tested for real."""
import warnings

import pytest

import niveuler as nl
from niveuler import mcp, models


@pytest.fixture(autouse=True)
def fresh(monkeypatch):
    from niveuler import _experimental
    monkeypatch.setattr(_experimental, "_warned", set())


def test_a_cloud_endpoint_warns_once():
    ep = models.Endpoint("cloud", "https://api.example.com/v1", "m")
    with pytest.warns(nl.models.ExperimentalWarning, match="cloud.*experimental"):
        models._warn_if_untested(ep)
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        models._warn_if_untested(ep)                   # once a session per endpoint


def test_an_endpoint_on_this_machine_does_not_warn():
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        models._warn_if_untested(models.Endpoint("here", "http://127.0.0.1:8080/v1", "m"))


@pytest.mark.parametrize("api", ["openai", "elevenlabs"])
def test_every_call_out_goes_through_the_warning(monkeypatch, api):
    """Both doors to a cloud service: language and vision models, and sound generation."""
    from niveuler import _soundgen
    seen = []
    monkeypatch.setattr(models, "_warn_if_untested", lambda ep: seen.append(ep.name) or (_ for _ in ()).throw(KeyError))
    ep = models.Endpoint("cloud", "https://api.example.com/v1", "m", api=api)
    with pytest.raises(KeyError):
        if api == "openai":
            models._call(ep, "p", [], None, 1)
        else:
            _soundgen._request(ep, "https://api.example.com/x", b"", {})
    assert seen == ["cloud"]


def test_connecting_to_an_outside_server_warns(monkeypatch):
    c = mcp.Connector("someone", command=["true"])
    monkeypatch.setattr(mcp, "Session", lambda *a, **k: object())
    with pytest.warns(nl.models.ExperimentalWarning, match="someone"):
        mcp.connect(c)
