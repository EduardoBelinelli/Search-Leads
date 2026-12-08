"""
Conexão com o Supabase e funções para trabalhar com a tabela "leads".

As chaves são lidas do arquivo .env (na pasta principal do projeto).
IMPORTANTE: este módulo nunca imprime nem registra o valor das chaves.
"""

import base64
import json
import os
from datetime import datetime, timedelta, timezone
from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv
from supabase import Client, create_client

from src.score import calcular_score

# Pasta principal do projeto (uma acima de "src/")
PASTA_PROJETO = Path(__file__).resolve().parent.parent
load_dotenv(PASTA_PROJETO / ".env")

TABELA = "leads"

# Tabela que lembra os leads mostrados nas buscas (só place_id + data).
# Criada por sql/criar_tabela_leads_vistos.sql.
TABELA_VISTOS = "leads_vistos"

# Por quantas horas um lead visto numa busca fica escondido das próximas.
# Mude só este número para outro prazo (e o '48 hours' do
# sql/limpeza_automatica_opcional.sql, se você usar a limpeza automática).
HORAS_LEADS_VISTOS = 48

# Categoria de um lead salvo (coluna criada por sql/adicionar_coluna_categoria.sql)
CATEGORIA_FAVORITO = "favorito"      # lead para vender: aparece em Meus leads
CATEGORIA_REFERENCIA = "referencia"  # site/Instagram bonito, guardado como inspiração
CATEGORIAS_VALIDAS = (CATEGORIA_FAVORITO, CATEGORIA_REFERENCIA)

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
    "uf",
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
    "instagram",
    "instagram_origem",
    "instagram_sugerido",
    "instagram_rejeitados",
    "instagram_buscado_em",
    "instagram_status",
    "instagram_confianca",
    "instagram_tentativas",
    "categoria",
}

# Colunas do Instagram (criadas por sql/adicionar_colunas_instagram.sql).
# São as ÚNICAS que as funções automáticas do Instagram podem alterar
# (junto com o score, que muda quando o Instagram muda).
COLUNAS_INSTAGRAM = (
    "instagram",
    "instagram_origem",
    "instagram_sugerido",
    "instagram_rejeitados",
    "instagram_buscado_em",
)

# Colunas da cascata do Instagram (criadas por
# sql/adicionar_colunas_instagram_cascata.sql)
COLUNAS_INSTAGRAM_CASCATA = (
    "instagram_status",
    "instagram_confianca",
    "instagram_tentativas",
)
COLUNAS_INSTAGRAM_TODAS = COLUNAS_INSTAGRAM + COLUNAS_INSTAGRAM_CASCATA


# Momento em que o sistema passou a salvar SÓ os favoritos (horário UTC).
# Tudo o que foi salvo antes disso veio do fluxo antigo, que gravava todos
# os resultados de cada busca. Usado pela limpeza dos leads antigos.
DATA_INICIO_FAVORITOS = "2026-12-07T06:05:00+00:00"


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


def listar_todos_leads(tamanho_pagina: int = 1000) -> list[dict]:
    """
    Devolve TODOS os leads da tabela.
    O Supabase entrega no máximo 1000 linhas por vez, então buscamos
    em páginas até acabar.
    """
    todos: list[dict] = []
    inicio = 0
    while True:
        resposta = (
            get_client()
            .table(TABELA)
            .select("*")
            .order("id")
            .range(inicio, inicio + tamanho_pagina - 1)
            .execute()
        )
        pagina = resposta.data or []
        todos.extend(pagina)
        if len(pagina) < tamanho_pagina:
            return todos
        inicio += tamanho_pagina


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


def buscar_place_ids_existentes(place_ids: list[str]) -> set[str]:
    """Dos place_ids informados, devolve quais já estão salvos no banco."""
    existentes: set[str] = set()
    # Consulta em blocos para não criar endereços (URLs) gigantes
    for i in range(0, len(place_ids), 100):
        bloco = place_ids[i : i + 100]
        resposta = (
            get_client()
            .table(TABELA)
            .select("place_id")
            .in_("place_id", bloco)
            .execute()
        )
        existentes.update(linha["place_id"] for linha in resposta.data or [])
    return existentes


def inserir_leads_em_lote(leads: list[dict]) -> int:
    """
    Insere vários leads novos de uma vez só. Devolve quantos foram gravados.
    Se algum place_id já existir, ele é ignorado (não altera nada).
    """
    if not leads:
        return 0
    dados = [_limpar_dados(lead) for lead in leads]
    # O Supabase exige que todos os itens do lote tenham as mesmas colunas
    colunas = set().union(*dados)
    dados = [{coluna: item.get(coluna) for coluna in colunas} for item in dados]
    resposta = (
        get_client()
        .table(TABELA)
        .upsert(dados, on_conflict="place_id", ignore_duplicates=True)
        .execute()
    )
    return len(resposta.data or [])


def remover_lead(lead_id: int) -> bool:
    """Apaga um lead da tabela (remover dos favoritos). True se apagou."""
    resposta = get_client().table(TABELA).delete().eq("id", lead_id).execute()
    return bool(resposta.data)


# ---------------------------------------------------------------------
# Limpeza dos leads salvos pelo fluxo antigo
# ---------------------------------------------------------------------

def _filtro_leads_antigos(consulta):
    """
    Leads do fluxo antigo que você nunca trabalhou:
    status "novo", sem observações e salvos ANTES de DATA_INICIO_FAVORITOS.
    (A data protege os favoritos novos, que também começam como "novo".)
    """
    return (
        consulta.eq("status", "novo")
        .or_("observacoes.is.null,observacoes.eq.")
        .lt("created_at", DATA_INICIO_FAVORITOS)
    )


def contar_leads_antigos_nao_trabalhados() -> int:
    """Quantos leads a limpeza vai apagar (para mostrar antes de confirmar)."""
    consulta = get_client().table(TABELA).select("id", count="exact")
    resposta = _filtro_leads_antigos(consulta).limit(1).execute()
    return resposta.count or 0


def apagar_leads_antigos_nao_trabalhados() -> int:
    """Apaga os leads antigos não trabalhados. Devolve quantos apagou."""
    consulta = get_client().table(TABELA).delete()
    resposta = _filtro_leads_antigos(consulta).execute()
    return len(resposta.data or [])


# ---------------------------------------------------------------------
# Instagram (a lógica fica em src/instagram.py; aqui só lemos e gravamos)
# ---------------------------------------------------------------------

def buscar_por_id(lead_id: int) -> dict | None:
    """Devolve o lead com esse id (lido agora do banco), ou None."""
    resposta = (
        get_client().table(TABELA).select("*").eq("id", int(lead_id)).limit(1).execute()
    )
    return resposta.data[0] if resposta.data else None


def buscar_favoritos_por_place_ids(place_ids: list[str]) -> dict[str, dict]:
    """
    Dos place_ids informados, devolve os que já estão salvos, no formato
    {place_id: linha}, com os campos do Instagram.
    Se as colunas do Instagram ainda não existirem, devolve as linhas sem
    esses campos (a busca continua funcionando).
    """
    base = "id,place_id,nome,nicho,cidade,website,tem_site,telefone,nota_google,total_avaliacoes,"
    # Da mais completa para a mais simples: se alguma coluna ainda não
    # existir no banco, tenta a próxima.
    opcoes = [
        base + ",".join(COLUNAS_INSTAGRAM_TODAS),
        base + ",".join(COLUNAS_INSTAGRAM),
        "id,place_id",
    ]
    favoritos: dict[str, dict] = {}
    for i in range(0, len(place_ids), 100):
        bloco = place_ids[i : i + 100]
        for posicao, colunas in enumerate(opcoes):
            try:
                resposta = get_client().table(TABELA).select(colunas).in_("place_id", bloco).execute()
                break
            except Exception as erro:  # noqa: BLE001
                if not falta_coluna(erro) or posicao == len(opcoes) - 1:
                    raise
        for linha in resposta.data or []:
            favoritos[linha["place_id"]] = linha
    return favoritos


def atualizar_instagram(lead_id: int, mudancas: dict, atual: dict | None = None) -> dict | None:
    """
    Grava SÓ os campos do Instagram de um lead (nunca status/observações).
    Também recalcula o score, porque ter Instagram sem site vale pontos.
    `atual` é o lead como está no banco (se não vier, é lido agora).
    """
    mudancas = {k: v for k, v in mudancas.items() if k in COLUNAS_INSTAGRAM_TODAS}
    if not mudancas:
        return None
    atual = atual if atual is not None else (buscar_por_id(lead_id) or {})
    if atual:
        novo_score = calcular_score({**atual, **mudancas})
        if novo_score != atual.get("score_oportunidade"):
            mudancas["score_oportunidade"] = novo_score
    try:
        resposta = get_client().table(TABELA).update(mudancas).eq("id", int(lead_id)).execute()
    except Exception as erro:  # noqa: BLE001
        # Banco ainda sem as colunas da cascata: grava o resto mesmo assim
        if not falta_coluna_cascata(erro):
            raise
        mudancas = {k: v for k, v in mudancas.items() if k not in COLUNAS_INSTAGRAM_CASCATA}
        resposta = get_client().table(TABELA).update(mudancas).eq("id", int(lead_id)).execute()
    return resposta.data[0] if resposta.data else None


def mudar_categoria(lead_id: int, categoria: str, status: str | None = None) -> dict | None:
    """
    Move um lead salvo entre Meus leads ('favorito') e Referências
    ('referencia'). Opcionalmente troca também o status (ex: 'novo').
    """
    if categoria not in CATEGORIAS_VALIDAS:
        raise ValueError(f"Categoria inválida: '{categoria}'.")
    mudancas = {"categoria": categoria}
    if status is not None:
        if status not in STATUS_VALIDOS:
            raise ValueError(f"Status inválido: '{status}'.")
        mudancas["status"] = status
    resposta = get_client().table(TABELA).update(mudancas).eq("id", int(lead_id)).execute()
    return resposta.data[0] if resposta.data else None


# ---------------------------------------------------------------------
# Leads vistos nas últimas 48 horas (tabela leads_vistos)
# ---------------------------------------------------------------------
# Só guardamos o place_id e a data. Nenhum outro dado do lead.

def _agora_utc() -> datetime:
    return datetime.now(timezone.utc)


def _texto_data(momento: datetime) -> str:
    """Data no formato que o Supabase entende (UTC, terminando em Z)."""
    return momento.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _limite_vistos() -> str:
    """Momento de corte: o que foi visto antes disto já pode aparecer de novo."""
    return _texto_data(_agora_utc() - timedelta(hours=HORAS_LEADS_VISTOS))


def limpar_vistos_antigos() -> int:
    """Apaga os registros vistos há mais de HORAS_LEADS_VISTOS. Devolve quantos."""
    resposta = (
        get_client().table(TABELA_VISTOS).delete().lt("visto_em", _limite_vistos()).execute()
    )
    return len(resposta.data or [])


def buscar_vistos_recentes(place_ids: list[str]) -> set[str]:
    """Dos place_ids informados, devolve os vistos nas últimas HORAS_LEADS_VISTOS."""
    vistos: set[str] = set()
    limite = _limite_vistos()
    for i in range(0, len(place_ids), 100):
        bloco = place_ids[i : i + 100]
        resposta = (
            get_client()
            .table(TABELA_VISTOS)
            .select("place_id")
            .in_("place_id", bloco)
            .gte("visto_em", limite)
            .execute()
        )
        vistos.update(linha["place_id"] for linha in resposta.data or [])
    return vistos


def marcar_como_vistos(place_ids: list[str]) -> int:
    """
    Grava (ou atualiza a data de) cada place_id em leads_vistos.
    Devolve quantos foram gravados.
    """
    unicos = list(dict.fromkeys(pid for pid in place_ids if pid))
    if not unicos:
        return 0
    agora = _texto_data(_agora_utc())
    total = 0
    for i in range(0, len(unicos), 500):
        dados = [{"place_id": pid, "visto_em": agora} for pid in unicos[i : i + 500]]
        resposta = (
            get_client().table(TABELA_VISTOS).upsert(dados, on_conflict="place_id").execute()
        )
        total += len(resposta.data or [])
    return total


def contar_vistos() -> int:
    """Quantos place_ids estão guardados em leads_vistos agora."""
    resposta = (
        get_client().table(TABELA_VISTOS).select("place_id", count="exact").limit(1).execute()
    )
    return resposta.count or 0


def esquecer_vistos() -> int:
    """Apaga a tabela leads_vistos inteira. Devolve quantos registros apagou."""
    # O Supabase exige um filtro para apagar; este pega todas as linhas
    # (visto_em nunca é vazio).
    resposta = (
        get_client()
        .table(TABELA_VISTOS)
        .delete()
        .gte("visto_em", "1970-01-01T00:00:00Z")
        .execute()
    )
    return len(resposta.data or [])


def falta_tabela(erro: Exception) -> bool:
    """True se o erro do Supabase for 'essa tabela não existe'."""
    texto = str(erro)
    return any(
        codigo in texto
        for codigo in ("PGRST205", "42P01", "Could not find the table", "relation")
    ) and "column" not in texto


def falta_tabela_vistos(erro: Exception) -> bool:
    """True se o erro for 'a tabela leads_vistos não existe'."""
    return falta_tabela(erro) and TABELA_VISTOS in str(erro)


def tabela_vistos_existe() -> bool:
    """A tabela é criada por sql/criar_tabela_leads_vistos.sql."""
    try:
        get_client().table(TABELA_VISTOS).select("place_id").limit(1).execute()
        return True
    except Exception as erro:  # noqa: BLE001
        if falta_tabela(erro):
            return False
        raise


# ---------------------------------------------------------------------
# Conferência das colunas criadas pelos arquivos SQL de atualização
# ---------------------------------------------------------------------

def coluna_existe(colunas: str) -> bool:
    """True se as colunas (ex: 'uf' ou 'instagram,instagram_origem') existem."""
    try:
        get_client().table(TABELA).select(colunas).limit(1).execute()
        return True
    except Exception as erro:  # noqa: BLE001
        if falta_coluna(erro):
            return False
        raise


def coluna_uf_existe() -> bool:
    """A coluna 'uf' é criada pelo arquivo sql/adicionar_coluna_uf.sql."""
    return coluna_existe("uf")


def colunas_instagram_existem() -> bool:
    """As colunas do Instagram são criadas por sql/adicionar_colunas_instagram.sql."""
    return coluna_existe(",".join(COLUNAS_INSTAGRAM))


def colunas_cascata_existem() -> bool:
    """As colunas da cascata são criadas por sql/adicionar_colunas_instagram_cascata.sql."""
    return coluna_existe(",".join(COLUNAS_INSTAGRAM_CASCATA))


def coluna_categoria_existe() -> bool:
    """A coluna 'categoria' é criada por sql/adicionar_coluna_categoria.sql."""
    return coluna_existe("categoria")


def falta_coluna_categoria(erro: Exception) -> bool:
    """True se o erro for 'falta a coluna categoria' (ou a regra de valores dela)."""
    texto = str(erro)
    return (falta_coluna(erro) and "categoria" in texto) or "leads_categoria_valida" in texto


def falta_coluna(erro: Exception) -> bool:
    """True se o erro do Supabase for 'essa coluna não existe na tabela'."""
    texto = str(erro)
    if falta_tabela(erro):
        return False
    return any(
        codigo in texto for codigo in ("42703", "PGRST204", "does not exist", "Could not find")
    )


def falta_coluna_cascata(erro: Exception) -> bool:
    """True se o erro for 'falta uma coluna da cascata do Instagram'."""
    texto = str(erro)
    return falta_coluna(erro) and any(c in texto for c in COLUNAS_INSTAGRAM_CASCATA)


def violou_regra_origem(erro: Exception) -> bool:
    """
    True se o banco recusou a origem 'busca' (ou um status novo) porque o
    sql/adicionar_colunas_instagram_cascata.sql ainda não foi rodado.
    """
    texto = str(erro)
    return "23514" in texto or "leads_instagram_origem_valida" in texto or "leads_instagram_status_valido" in texto


def falta_coluna_uf(erro: Exception) -> bool:
    """True se o erro do Supabase for 'a coluna uf não existe'."""
    return falta_coluna(erro) and "uf" in str(erro)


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
