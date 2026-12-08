"""Testes das contas da tela Home (src/painel.py). Não usa banco nem internet."""

import pandas as pd

from src import painel

HOJE = pd.Timestamp("2026-12-08 15:00", tz=painel.FUSO)


def favorito(id_, status="novo", dias_atras=1, score=50, tem_site=False, nicho="barbearia",
             atualizado_dias=None, sugerido=None, avaliacoes=10):
    criado = HOJE - pd.Timedelta(days=dias_atras)
    atualizado = HOJE - pd.Timedelta(days=atualizado_dias if atualizado_dias is not None else dias_atras)
    return {
        "id": id_, "nome": f"Lead {id_}", "nicho": nicho, "cidade": "Curitiba", "uf": "PR",
        "status": status, "score_oportunidade": score, "tem_site": tem_site, "telefone": None,
        "total_avaliacoes": avaliacoes, "created_at": criado, "updated_at": atualizado,
        "instagram_sugerido": sugerido,
    }


def tabela(*linhas) -> pd.DataFrame:
    return pd.DataFrame(list(linhas))


def test_numeros_basicos():
    fav = tabela(
        favorito(1, "novo", dias_atras=2),
        favorito(2, "contatado", dias_atras=10, tem_site=True),
        favorito(3, "respondeu", dias_atras=20),
        favorito(4, "fechado", dias_atras=3),
    )
    ref = tabela(favorito(9, dias_atras=1))
    n = painel.numeros(fav, ref, HOJE)
    assert n["favoritos"] == 4
    assert n["favoritos_semana"] == 2          # criados há 2 e 3 dias
    assert n["sem_site"] == 3 and n["sem_site_pct"] == 75
    assert n["contatados"] == 3                # contatado, respondeu, fechado
    assert n["em_conversa"] == 1
    assert n["fechados"] == 1 and n["conversao_pct"] == 33
    assert n["referencias"] == 1 and n["referencias_semana"] == 1


def test_numeros_sem_dados():
    vazio = pd.DataFrame(columns=["status", "tem_site", "created_at"])
    n = painel.numeros(vazio, vazio, HOJE)
    assert n["favoritos"] == 0 and n["conversao_pct"] == 0


def test_trajetoria_acumula_e_conta_os_antigos():
    fav = tabela(
        favorito(1, dias_atras=60),   # antes da janela: conta no acumulado desde o 1º dia
        favorito(2, dias_atras=5),
        favorito(3, dias_atras=5),
        favorito(4, dias_atras=0),
    )
    dados = painel.trajetoria(fav, dias=30, hoje=HOJE)
    assert len(dados) == 30
    assert dados["acumulado"].iloc[0] == 1
    assert dados["novos"].sum() == 3
    assert dados["acumulado"].iloc[-1] == 4
    assert dados["acumulado"].is_monotonic_increasing


def test_trajetoria_vazia():
    dados = painel.trajetoria(pd.DataFrame(), dias=7, hoje=HOJE)
    assert len(dados) == 7 and dados["acumulado"].sum() == 0


def test_funil_na_ordem_com_porcentagem():
    fav = tabela(favorito(1, "novo"), favorito(2, "novo"), favorito(3, "fechado"), favorito(4, "descartado"))
    linhas = painel.funil(fav)
    assert [l["status"] for l in linhas] == painel.ORDEM_FUNIL
    por_status = {l["status"]: l for l in linhas}
    assert por_status["novo"]["qtd"] == 2 and por_status["novo"]["pct"] == 50
    assert por_status["contatado"]["qtd"] == 0


def test_abordar_agora_so_novos_por_score():
    fav = tabela(
        favorito(1, "novo", score=40),
        favorito(2, "novo", score=90),
        favorito(3, "contatado", score=99),
        favorito(4, "novo", score=90, avaliacoes=500),
    )
    ids = [l["id"] for l in painel.abordar_agora(fav)]
    assert ids == [4, 2, 1]   # empate no score: mais avaliações primeiro


def test_retomar_contato_prioriza_conversa_e_mais_parados():
    fav = tabela(
        favorito(1, "contatado", atualizado_dias=30),
        favorito(2, "respondeu", atualizado_dias=2),
        favorito(3, "negociando", atualizado_dias=9),
        favorito(4, "novo", atualizado_dias=40),
        favorito(5, "fechado", atualizado_dias=40),
    )
    itens = painel.retomar_contato(fav, hoje=HOJE)
    assert [i["id"] for i in itens] == [3, 2, 1]
    assert itens[0]["dias_parado"] == 9


def test_sugestoes_e_nichos():
    fav = tabela(
        favorito(1, "fechado", nicho="dentista", sugerido="dent"),
        favorito(2, "contatado", nicho="dentista", tem_site=True),
        favorito(3, "novo", nicho="barbearia"),
    )
    assert painel.sugestoes_instagram(fav) == 1
    nichos = painel.por_nicho(fav)
    assert nichos[0] == {"nicho": "dentista", "leads": 2, "sem_site_pct": 50, "contatados": 2, "fechados": 1}
