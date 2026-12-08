"""
Estados e municípios do Brasil, pela API pública de Localidades do IBGE
(gratuita, sem chave).

Os resultados ficam em cache por vários dias, porque esses dados quase
nunca mudam. Se a API estiver fora do ar, as funções levantam ErroIBGE e
a tela deixa você digitar a cidade manualmente.
"""

from datetime import timedelta

import requests
import streamlit as st

URL_ESTADOS = "https://servicodados.ibge.gov.br/api/v1/localidades/estados?orderBy=nome"
URL_MUNICIPIOS = "https://servicodados.ibge.gov.br/api/v1/localidades/estados/{uf}/municipios?orderBy=nome"

TEMPO_CACHE = timedelta(days=7)
TEMPO_LIMITE = 10  # segundos esperando o IBGE responder

# Lista fixa das siglas, usada quando o IBGE está fora do ar
SIGLAS_UF = [
    "AC", "AL", "AP", "AM", "BA", "CE", "DF", "ES", "GO", "MA", "MT", "MS", "MG", "PA",
    "PB", "PR", "PE", "PI", "RJ", "RN", "RS", "RO", "RR", "SC", "SP", "SE", "TO",
]


class ErroIBGE(Exception):
    """A API do IBGE não respondeu como esperado."""


def _buscar_json(url: str) -> list:
    try:
        resposta = requests.get(url, timeout=TEMPO_LIMITE)
        resposta.raise_for_status()
        dados = resposta.json()
    except (requests.RequestException, ValueError) as erro:
        raise ErroIBGE(
            f"Não foi possível consultar o IBGE ({type(erro).__name__})."
        ) from None
    if not isinstance(dados, list) or not dados:
        raise ErroIBGE("O IBGE devolveu uma resposta vazia ou inesperada.")
    return dados


@st.cache_data(ttl=TEMPO_CACHE, show_spinner=False)
def listar_estados() -> list[dict]:
    """
    Devolve os estados em ordem alfabética:
        [{"sigla": "AC", "nome": "Acre"}, {"sigla": "AL", "nome": "Alagoas"}, ...]
    """
    # A própria API já devolve em ordem alfabética (respeitando acentos)
    dados = _buscar_json(URL_ESTADOS)
    return [
        {"sigla": item["sigla"], "nome": item["nome"]}
        for item in dados
        if item.get("sigla") and item.get("nome")
    ]


@st.cache_data(ttl=TEMPO_CACHE, show_spinner=False)
def listar_municipios(uf: str) -> list[str]:
    """Devolve os nomes das cidades do estado (ex: 'PR'), em ordem alfabética."""
    dados = _buscar_json(URL_MUNICIPIOS.format(uf=uf.upper()))
    return [item["nome"] for item in dados if item.get("nome")]
