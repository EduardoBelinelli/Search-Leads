"""A explicação do score (perfil do lead) soma exatamente o score calculado."""

import pytest

from src.score import calcular_score, explicar_score

LEADS = [
    {},
    {"website": None, "total_avaliacoes": 250, "nota_google": 4.8, "telefone": "(41) 99282-2125",
     "instagram": "barbearia.x"},
    {"website": "https://instagram.com/x", "total_avaliacoes": 60, "nota_google": 4.1, "telefone": "4133334444"},
    {"website": "https://barbearia.com.br", "total_avaliacoes": 3, "nota_google": 3.6},
]


@pytest.mark.parametrize("lead", LEADS)
def test_explicacao_bate_com_o_score(lead):
    assert calcular_score(lead) == min(sum(p for _, p in explicar_score(lead)), 100)


def test_lead_completo_passa_de_100_e_fica_no_teto():
    itens = explicar_score(LEADS[1])
    assert sum(p for _, p in itens) == 110
    assert calcular_score(LEADS[1]) == 100
    assert ("Instagram ativo e sem site", 10) in itens


def test_regras_sem_pontos_aparecem_com_zero():
    regras = dict(explicar_score({"website": "https://barbearia.com.br"}))
    assert regras["Tem site próprio"] == 0
    assert regras["Sem telefone"] == 0
