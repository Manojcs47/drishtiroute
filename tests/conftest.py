"""Shared fixtures. Default tests must never touch the network."""

import socket

import pytest


class NetworkBlockedError(RuntimeError):
    """Raised when a default (non-live) test tries to open a connection."""


@pytest.fixture(autouse=True)
def _block_network(request, monkeypatch):
    if request.node.get_closest_marker("live"):
        return

    def guard(*_args, **_kwargs):
        raise NetworkBlockedError("network access is blocked in default tests")

    monkeypatch.setattr(socket.socket, "connect", guard)
    monkeypatch.setattr(socket.socket, "connect_ex", guard)
    monkeypatch.setattr(socket, "create_connection", guard)
