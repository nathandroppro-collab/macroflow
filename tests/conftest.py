import os, sys, tempfile
from pathlib import Path
import pytest
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "server"))
os.environ.setdefault("MACROFLOW_VAR", str(Path(tempfile.gettempdir()) / "macroflow-tests"))


@pytest.fixture()
def client(tmp_path):
    """Serveur complet sur un dossier vierge ; le préchauffage fictif est partagé entre les tests."""
    from fastapi.testclient import TestClient
    from macroflow.api.app import create_app
    with TestClient(create_app(tmp_path)) as c:
        yield c


@pytest.fixture()
def no_network(monkeypatch):
    """Toute connexion hors boucle locale échoue et est consignée."""
    import socket
    tried, real = [], socket.socket.connect

    def connect(self, addr):
        host = addr[0] if isinstance(addr, tuple) else addr
        if self.family != getattr(socket, "AF_UNIX", -1) and host not in ("127.0.0.1", "::1", "localhost"):
            tried.append(host)
            raise OSError("réseau coupé")
        return real(self, addr)
    monkeypatch.setattr(socket.socket, "connect", connect)
    return tried
