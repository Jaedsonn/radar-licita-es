from fastapi.testclient import TestClient

from radar.main import app


def test_saude_responde_sem_configuracao_nem_banco() -> None:
    resposta = TestClient(app).get("/saude")

    assert resposta.status_code == 200
    assert resposta.json() == {"status": "ok"}
