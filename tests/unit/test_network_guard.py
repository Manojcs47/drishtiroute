import socket

import pytest

from tests.conftest import NetworkBlockedError


def test_network_is_blocked_by_default():
    with pytest.raises(NetworkBlockedError):
        socket.create_connection(("127.0.0.1", 9))
