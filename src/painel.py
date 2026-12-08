"""
Contas das telas Início e Dashboard: números, trajetória, funil, próximos
passos e desempenho por nicho.

Só cálculos com pandas: nada de Streamlit nem de banco aqui, para poder
testar sem abrir a tela. Recebe a tabela de FAVORITOS (categoria
'favorito') já carregada pelo app.
"""

import pandas as pd

FUSO = "America/Sao_Paulo"

# Ordem do funil (do primeiro contato ao fechamento); descartado fica por último
ORDEM_FUNIL = ["novo", "contatado", "respondeu", "negociando", "fechado", "descartado"]
STATUS_CONTATADOS = ["contatado", "respondeu", "negociando", "fechado"]
STATUS_EM_CONVERSA = ["respondeu", "negociando"]
STATUS_RETOMAR = ["contatado", "respondeu", "negociando"]

DIAS_TRAJETORIA = 30   # janela do gráfico de trajetória
DIAS_RECENTES = 7      # "novos nos últimos 7 dias"
LIMITE_PASSOS = 5      # itens em cada lista de próximos passos
LIMITE_NICHOS = 6      # linhas na tabela por nicho


def agora() -> pd.Timestamp:
    return pd.Timestamp.now(tz=FUSO)


def _datas(serie: pd.Series) -> pd.Series:
    """Converte para data/hora com fuso (aceita textos ou datas sem fuso)."""
    datas = pd.to_datetime(serie, utc=True, errors="coerce", format="mixed")
    return datas.dt.tz_convert(FUSO)


def _vazio(valor) -> bool:
    if valor is None:
        return True
    if isinstance(valor, str):
        return not valor.strip()
    try:
        return bool(pd.isna(valor))
    except (TypeError, ValueError):
        return False


def porcentagem(parte: int, total: int) -> int:
    """Porcentagem inteira (0 quando não há total)."""
    return round(100 * parte / total) if total else 0


def numeros(favoritos: pd.DataFrame, referencias: pd.DataFrame, hoje: pd.Timestamp | None = None) -> dict:
    """Números dos cards de status do Início."""
    hoje = hoje if hoje is not None else agora()
    total = len(favoritos)
    status = favoritos["status"].fillna("novo") if total else pd.Series(dtype=str)
    sem_site = int((~favoritos["tem_site"].eq(True)).sum()) if total else 0
    contatados = int(status.isin(STATUS_CONTATADOS).sum())
    em_conversa = int(status.isin(STATUS_EM_CONVERSA).sum())
    fechados = int((status == "fechado").sum())
    limite = hoje - pd.Timedelta(days=DIAS_RECENTES)
    novos_semana = int((_datas(favoritos["created_at"]) >= limite).sum()) if total else 0
    refs_semana = (
        int((_datas(referencias["created_at"]) >= limite).sum()) if len(referencias) else 0
    )
    return {
        "favoritos": total,
        "favoritos_semana": novos_semana,
        "sem_site": sem_site,
        "sem_site_pct": porcentagem(sem_site, total),
        "contatados": contatados,
        "contatados_pct": porcentagem(contatados, total),
        "em_conversa": em_conversa,
        "fechados": fechados,
        "conversao_pct": porcentagem(fechados, contatados),
        "referencias": len(referencias),
        "referencias_semana": refs_semana,
    }


def trajetoria(favoritos: pd.DataFrame, dias: int = DIAS_TRAJETORIA, hoje: pd.Timestamp | None = None) -> pd.DataFrame:
    """
    Favoritos salvos por dia nos últimos `dias` dias, com o total acumulado
    (quantos favoritos você tinha ao fim de cada dia).
    Colunas: data, novos, acumulado.
    """
    hoje = (hoje if hoje is not None else agora()).normalize()
    inicio = hoje - pd.Timedelta(days=dias - 1)
    dias_idx = pd.date_range(inicio, hoje, freq="D")
    if favoritos.empty:
        return pd.DataFrame({"data": dias_idx.tz_localize(None), "novos": 0, "acumulado": 0})

    salvos = _datas(favoritos["created_at"]).dt.normalize()
    antes = int((salvos < inicio).sum())  # favoritos que já existiam antes da janela
    por_dia = salvos[salvos >= inicio].value_counts().reindex(dias_idx, fill_value=0).sort_index()
    return pd.DataFrame(
        {
            "data": dias_idx.tz_localize(None),
            "novos": por_dia.to_numpy(dtype=int),
            "acumulado": antes + por_dia.cumsum().to_numpy(dtype=int),
        }
    )


def funil(favoritos: pd.DataFrame) -> list[dict]:
    """Quantos favoritos em cada status, na ordem do funil, com a porcentagem."""
    total = len(favoritos)
    contagem = favoritos["status"].fillna("novo").value_counts() if total else pd.Series(dtype=int)
    return [
        {"status": status, "qtd": int(contagem.get(status, 0)), "pct": porcentagem(int(contagem.get(status, 0)), total)}
        for status in ORDEM_FUNIL
    ]


def _registros(df: pd.DataFrame) -> list[dict]:
    return [{k: (None if _vazio(v) else v) for k, v in linha.items()} for linha in df.to_dict("records")]


def abordar_agora(favoritos: pd.DataFrame, limite: int = LIMITE_PASSOS) -> list[dict]:
    """Favoritos ainda 'novo' (nunca abordados), do maior para o menor score."""
    if favoritos.empty:
        return []
    novos = favoritos[favoritos["status"].fillna("novo") == "novo"].copy()
    novos["_score"] = pd.to_numeric(novos["score_oportunidade"], errors="coerce").fillna(0)
    novos["_aval"] = pd.to_numeric(novos["total_avaliacoes"], errors="coerce").fillna(0)
    novos = novos.sort_values(["_score", "_aval"], ascending=False).head(limite)
    return _registros(novos.drop(columns=["_score", "_aval"]))


def retomar_contato(favoritos: pd.DataFrame, limite: int = LIMITE_PASSOS, hoje: pd.Timestamp | None = None) -> list[dict]:
    """
    Leads em conversa (respondeu/negociando) e contatados sem resposta,
    dos mais parados para os menos. Quem respondeu ou está negociando vem
    antes de quem só foi contatado. Cada item ganha 'dias_parado'.
    """
    if favoritos.empty:
        return []
    hoje = hoje if hoje is not None else agora()
    abertos = favoritos[favoritos["status"].isin(STATUS_RETOMAR)].copy()
    if abertos.empty:
        return []
    atualizado = _datas(abertos["updated_at"]).fillna(_datas(abertos["created_at"]))
    abertos["dias_parado"] = (hoje - atualizado).dt.days.fillna(0).clip(lower=0).astype(int)
    abertos["_prioridade"] = (~abertos["status"].isin(STATUS_EM_CONVERSA)).astype(int)
    abertos = abertos.sort_values(["_prioridade", "dias_parado"], ascending=[True, False]).head(limite)
    return _registros(abertos.drop(columns=["_prioridade"]))


def sugestoes_instagram(favoritos: pd.DataFrame) -> int:
    """Quantos favoritos têm uma sugestão de Instagram esperando confirmação."""
    if favoritos.empty or "instagram_sugerido" not in favoritos:
        return 0
    return int(favoritos["instagram_sugerido"].map(lambda v: not _vazio(v)).sum())


def por_nicho(favoritos: pd.DataFrame, limite: int = LIMITE_NICHOS) -> list[dict]:
    """Desempenho por nicho: leads, % sem site, contatados e fechados (maiores primeiro)."""
    if favoritos.empty:
        return []
    df = favoritos.assign(
        nicho=favoritos["nicho"].fillna("(sem nicho)"),
        _sem_site=~favoritos["tem_site"].eq(True),
        _contatado=favoritos["status"].isin(STATUS_CONTATADOS),
        _fechado=favoritos["status"].eq("fechado"),
    )
    grupos = df.groupby("nicho").agg(
        leads=("nicho", "size"),
        sem_site=("_sem_site", "sum"),
        contatados=("_contatado", "sum"),
        fechados=("_fechado", "sum"),
    )
    grupos = grupos.sort_values(["leads", "fechados"], ascending=False).head(limite)
    return [
        {
            "nicho": nicho,
            "leads": int(linha.leads),
            "sem_site_pct": porcentagem(int(linha.sem_site), int(linha.leads)),
            "contatados": int(linha.contatados),
            "fechados": int(linha.fechados),
        }
        for nicho, linha in grupos.iterrows()
    ]
