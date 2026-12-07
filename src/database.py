"""
Conexão com o Supabase e funções para trabalhar com a tabela "leads".

As chaves são lidas do arquivo .env (na pasta principal do projeto).
IMPORTANTE: este módulo nunca imprime nem registra o valor das chaves.
"""

import base64
import json
import os
from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv
from supabase import Client, create_client

# Pasta principal do projeto (uma acima de "src/")
PASTA_PROJETO = Path(__file__).resolve().parent.parent
load_dotenv(PASTA_PROJETO / ".env")

TABELA = "leads"

# Status possíveis de um lead no funil de vendas
STATUS_VALIDOS = [
    "novo",
    "contatado",
    "respondeu",
    "negociando",
    "fechado",
    "descartado",
]

# Colunas que podem ser gravadas pelo programa (id e datas são automáticos)
COLUNAS_PERMITIDAS = {
    "place_id",
    "nome",
    "nicho",
    "cidade",
    "endereco",
    "telefone",
    "website",
    "tem_site",
    "nota_google",
    "total_avaliacoes",
    "link_google_maps",
    "score_oportunidade",
    "status",
    "observacoes",
}


class ErroConfiguracao(Exception):
    """Erro quando falta alguma chave no arquivo .env."""


def _ler_variavel(nome: str) -> str:
    valor = (os.getenv(nome) or "").strip()
    if not valor:
        raise ErroConfiguracao(
            f"A variável {nome} não está preenchida no arquivo .env."
        )
    return valor


def tipo_da_chave() -> str:
    """
    Descobre o tipo da SUPABASE_KEY sem mostrar o valor dela.
    Retorna: "secreta", "publica" ou "desconhecida".
    """
    chave = (os.getenv("SUPABASE_KEY") or "").strip()

    # Formato novo de chaves do Supabase
    if chave.startswith("sb_secret_"):
        return "secreta"
    if chave.startswith("sb_publishable_"):
        return "publica"

    # Formato antigo (JWT): o "papel" (role) fica no meio da chave
    partes = chave.split(".")
    if len(partes) == 3:
        try:
            meio = partes[1] + "=" * (-len(partes[1]) % 4)
            dados = json.loads(base64.urlsafe_b64decode(meio))
            if dados.get("role") == "service_role":
                return "secreta"
            if dados.get("role") == "anon":
                return "publica"
        except (ValueError, json.JSONDecodeError):
            pass
    return "desconhecida"


@lru_cache(maxsize=1)
def get_client() -> Client:
    """Cria (uma única vez) e devolve o cliente do Supabase."""
    url = _ler_variavel("SUPABASE_URL")
    chave = _ler_variavel("SUPABASE_KEY")
    return create_client(url, chave)


def _limpar_dados(dados: dict) -> dict:
    """Mantém só as colunas conhecidas, para evitar erros de digitação."""
    return {k: v for k, v in dados.items() if k in COLUNAS_PERMITIDAS}


# ---------------------------------------------------------------------
# Funções principais
# ---------------------------------------------------------------------

def inserir_lead(lead: dict) -> dict | None:
    """
    Insere um novo lead.

    - Se o place_id ainda não existe: grava e devolve o lead salvo.
    - Se o place_id já existe: NÃO altera nada (preserva status e
      observações que você já escreveu) e devolve None.
    """
    dados = _limpar_dados(lead)
    if not dados.get("place_id"):
        raise ValueError("O lead precisa ter um 'place_id'.")

    resposta = (
        get_client()
        .table(TABELA)
        .upsert(dados, on_conflict="place_id", ignore_duplicates=True)
        .execute()
    )
    return resposta.data[0] if resposta.data else None


def listar_leads(
    nicho: str | None = None,
    cidade: str | None = None,
    status: str | None = None,
    tem_site: bool | None = None,
    score_minimo: int | None = None,
    limite: int = 500,
) -> list[dict]:
    """
    Lista leads, do maior para o menor score.
    Todos os filtros são opcionais: deixe None para não filtrar.
    A cidade aceita parte do nome (ex: "paulo" encontra "São Paulo").
    """
    consulta = get_client().table(TABELA).select("*")

    if nicho:
        consulta = consulta.eq("nicho", nicho)
    if cidade:
        consulta = consulta.ilike("cidade", f"%{cidade}%")
    if status:
        consulta = consulta.eq("status", status)
    if tem_site is not None:
        consulta = consulta.eq("tem_site", tem_site)
    if score_minimo is not None:
        consulta = consulta.gte("score_oportunidade", score_minimo)

    resposta = (
        consulta.order("score_oportunidade", desc=True)
        .limit(limite)
        .execute()
    )
    return resposta.data or []


def atualizar_lead(
    lead_id: int,
    status: str | None = None,
    observacoes: str | None = None,
) -> dict | None:
    """
    Atualiza o status e/ou as observações de um lead (pelo id).
    O campo updated_at é atualizado automaticamente pelo banco.
    """
    mudancas = {}
    if status is not None:
        if status not in STATUS_VALIDOS:
            raise ValueError(
                f"Status inválido: '{status}'. Use um destes: "
                + ", ".join(STATUS_VALIDOS)
            )
        mudancas["status"] = status
    if observacoes is not None:
        mudancas["observacoes"] = observacoes

    if not mudancas:
        return None  # nada para atualizar

    resposta = (
        get_client()
        .table(TABELA)
        .update(mudancas)
        .eq("id", lead_id)
        .execute()
    )
    return resposta.data[0] if resposta.data else None


def buscar_por_place_id(place_id: str) -> dict | None:
    """Devolve o lead com esse place_id, ou None se não existir."""
    resposta = (
        get_client()
        .table(TABELA)
        .select("*")
        .eq("place_id", place_id)
        .limit(1)
        .execute()
    )
    return resposta.data[0] if resposta.data else None


def contar_leads() -> int:
    """Devolve quantos leads existem na tabela."""
    resposta = (
        get_client()
        .table(TABELA)
        .select("id", count="exact")
        .limit(1)
        .execute()
    )
    return resposta.count or 0
