"""시험은 네트워크를 쓰지 않는다. GitHub API는 tests/fixtures/github/의 녹화본으로만 본다."""

import socket

import pytest


class NetworkBlocked(OSError):
    pass


def _blocked(*args, **kwargs):
    raise NetworkBlocked("시험에서 네트워크를 쓰려 했다. tests/fixtures/github/의 녹화본을 쓴다")


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    monkeypatch.setattr(socket, "getaddrinfo", _blocked)
    monkeypatch.setattr(socket, "create_connection", _blocked)
    monkeypatch.setattr(socket.socket, "connect", _blocked)
