from lambda_function import _deve_treinar


def test_treina_quando_gravou():
    assert _deve_treinar({"status": "gravado"}, {}) is True


def test_nao_treina_sem_novidade():
    assert _deve_treinar({"status": "sem novidade"}, {}) is False
    assert _deve_treinar({"status": "sem novidade"}, None) is False


def test_evento_pode_forcar_o_treino():
    # demo: mês já gravado, mas queremos ver o modelo rodar de novo
    assert _deve_treinar({"status": "sem novidade"}, {"treinar": True}) is True
