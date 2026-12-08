"""
Busca de leads na Google Places API (New) - endpoint Text Search.

Uso:
    from src.busca_leads import buscar_leads
    resultado = buscar_leads("barbearia", "Curitiba", "PR", quantidade=20)

A busca NÃO salva os leads no banco: só os que você favoritar (ou marcar
como referência) na tela são gravados (veja app.py).

O que fica escondido da lista:
    - leads já salvos (favoritos e referências);
    - leads que já apareceram numa busca nas últimas 48 horas (tabela
      leads_vistos, que guarda só o place_id e a data).
Se, depois de esconder esses, sobrar menos do que você pediu, a busca pede
a próxima página ao Google (até MAX_PAGINAS_GOOGLE páginas por busca).

Durante a busca, todo lead sem Instagram passa pela cascata de
src/instagram.py (Google -> site -> busca na Brave) ANTES de a lista
aparecer na tela.

IMPORTANTE: a chave do Google é lida do .env e nunca é impressa.
"""

import os

import requests

from src import database, instagram  # database também carrega o .env
from src.score import calcular_score

URL_TEXT_SEARCH = "https://places.googleapis.com/v1/places:searchText"

# Só os campos que usamos. Pedir menos campos = pagar menos.
FIELD_MASK = ",".join(
    [
        "places.id",
        "places.displayName",
        "places.formattedAddress",
        "places.nationalPhoneNumber",
        "places.websiteUri",
        "places.rating",
        "places.userRatingCount",
        "places.googleMapsUri",
        "nextPageToken",  # para pedir a próxima página, quando faltar lead
    ]
)

# Quantidade MÁXIMA de leads por busca (o campo da tela vai de 1 até aqui).
LIMITE_MAXIMO_LEADS = 20

# O Google entrega no máximo 20 resultados por página. Pedimos sempre 20
# (o preço é por página, não por resultado), assim sobra lead para
# completar a lista quando alguns são escondidos.
RESULTADOS_POR_PAGINA = 20

# Máximo de páginas do Google por busca (cada página é uma consulta cobrada).
# Só pedimos a página seguinte se ainda faltar lead para completar o pedido.
MAX_PAGINAS_GOOGLE = 3

TEMPO_LIMITE = 20  # segundos esperando o Google responder


class ErroBusca(Exception):
    """Erro com mensagem amigável, em português, para mostrar ao usuário."""


def limpar_entrada(texto: str) -> str:
    """
    Remove espaços extras e caracteres invisíveis (ex: o BOM \\ufeff que o
    PowerShell às vezes coloca no começo do texto digitado).
    """
    for invisivel in ("﻿", "​", " "):
        texto = texto.replace(invisivel, " " if invisivel == " " else "")
    return " ".join(texto.split())


# ---------------------------------------------------------------------
# Conversa com o Google
# ---------------------------------------------------------------------

def _ler_chave_google() -> str:
    chave = (os.getenv("GOOGLE_PLACES_API_KEY") or "").strip()
    if not chave:
        raise ErroBusca(
            "A chave GOOGLE_PLACES_API_KEY não está preenchida no arquivo .env."
        )
    return chave


def _traduzir_erro_google(resposta: requests.Response) -> ErroBusca:
    """Transforma a resposta de erro do Google em uma mensagem clara."""
    try:
        erro = resposta.json().get("error", {})
    except ValueError:
        erro = {}

    mensagem = erro.get("message", "")
    status = erro.get("status", "")
    motivos = {
        d.get("reason", "")
        for d in erro.get("details", [])
        if isinstance(d, dict)
    }

    if "API_KEY_INVALID" in motivos or "API key not valid" in mensagem:
        return ErroBusca(
            "Chave do Google inválida. Confira a GOOGLE_PLACES_API_KEY no "
            "arquivo .env (sem espaços e sem aspas)."
        )
    if "SERVICE_DISABLED" in motivos or "has not been used" in mensagem:
        return ErroBusca(
            "A 'Places API (New)' não está ativada no seu projeto do Google "
            "Cloud. Ative em: console.cloud.google.com > APIs e serviços > "
            "Biblioteca > 'Places API (New)' > Ativar. Depois espere alguns "
            "minutos e tente de novo."
        )
    if "BILLING_DISABLED" in motivos or "billing" in mensagem.lower():
        return ErroBusca(
            "O faturamento (billing) não está ativado no seu projeto do Google "
            "Cloud. A Places API exige uma conta de faturamento vinculada."
        )
    if "API_KEY_SERVICE_BLOCKED" in motivos:
        return ErroBusca(
            "Sua chave do Google tem restrição e não pode usar a "
            "'Places API (New)'. Nas configurações da chave, em 'Restrições "
            "de API', adicione a 'Places API (New)'."
        )
    if any(m.startswith("API_KEY_") and m.endswith("_BLOCKED") for m in motivos):
        return ErroBusca(
            "Sua chave do Google tem uma restrição (de site, IP ou app) que "
            "bloqueia este computador. Revise as restrições da chave."
        )
    if resposta.status_code == 429 or status == "RESOURCE_EXHAUSTED":
        return ErroBusca(
            "Cota do Google estourada (limite diário ou por minuto atingido). "
            "Espere um pouco (ou até amanhã) ou aumente a cota no Google Cloud."
        )
    if resposta.status_code == 403:
        return ErroBusca(
            "O Google negou o acesso (erro 403). Confira se a 'Places API "
            f"(New)' está ativada e se a chave não tem restrições. "
            f"Detalhe do Google: {mensagem or status}"
        )
    if resposta.status_code >= 500:
        return ErroBusca(
            "O Google está com instabilidade no momento. Tente de novo em "
            "alguns minutos."
        )
    return ErroBusca(
        f"Erro na busca do Google (código {resposta.status_code}). "
        f"Detalhe: {mensagem or status or 'sem detalhes'}"
    )


def _requisitar_google(chave: str, corpo: dict) -> dict:
    """Faz a chamada ao Text Search e devolve o JSON da resposta."""
    cabecalhos = {
        "Content-Type": "application/json",
        "X-Goog-Api-Key": chave,
        "X-Goog-FieldMask": FIELD_MASK,
    }
    try:
        resposta = requests.post(
            URL_TEXT_SEARCH, json=corpo, headers=cabecalhos, timeout=TEMPO_LIMITE
        )
    except requests.exceptions.Timeout:
        raise ErroBusca(
            "O Google demorou demais para responder. Verifique sua internet "
            "e tente de novo."
        ) from None
    except requests.exceptions.ConnectionError:
        raise ErroBusca(
            "Sem conexão com a internet (ou o Google está fora do ar). "
            "Verifique sua conexão e tente de novo."
        ) from None
    except requests.exceptions.RequestException as erro:
        raise ErroBusca(
            f"Falha ao falar com o Google ({type(erro).__name__})."
        ) from None

    if not resposta.ok:
        raise _traduzir_erro_google(resposta)

    try:
        return resposta.json()
    except ValueError:
        raise ErroBusca("O Google devolveu uma resposta inesperada.") from None


def montar_texto_busca(nicho: str, cidade: str, uf: str = "") -> str:
    """'barbearia', 'Curitiba', 'PR' -> 'barbearia em Curitiba - PR'."""
    texto = f"{limpar_entrada(nicho)} em {limpar_entrada(cidade)}"
    uf = limpar_entrada(uf or "").upper()
    return f"{texto} - {uf}" if uf else texto


def validar_quantidade(quantidade) -> int:
    """Garante um número inteiro entre 1 e LIMITE_MAXIMO_LEADS."""
    try:
        quantidade = int(quantidade)
    except (TypeError, ValueError):
        raise ErroBusca("A quantidade de leads precisa ser um número inteiro.") from None
    if not 1 <= quantidade <= LIMITE_MAXIMO_LEADS:
        raise ErroBusca(f"A quantidade de leads deve ficar entre 1 e {LIMITE_MAXIMO_LEADS}.")
    return quantidade


def validar_nicho_cidade(nicho: str, cidade: str) -> tuple[str, str]:
    """Limpa e confere o nicho e a cidade. Devolve (nicho, cidade)."""
    nicho, cidade = limpar_entrada(nicho or ""), limpar_entrada(cidade or "")
    if not nicho or not cidade:
        raise ErroBusca("Informe o nicho e a cidade.")
    if sum(c.isalpha() for c in cidade) < 3:
        raise ErroBusca(
            f"'{cidade}' não parece ser uma cidade. Escolha ou digite o nome "
            "da cidade, por exemplo: Curitiba."
        )
    return nicho, cidade


def buscar_pagina_google(
    nicho: str, cidade: str, uf: str = "", token: str | None = None
) -> tuple[list[dict], str | None]:
    """
    Pede UMA página (até 20 lugares) de "<nicho> em <cidade> - <UF>" ao
    Google. Devolve (lugares, token da próxima página ou None se acabou).
    """
    corpo = {
        "textQuery": montar_texto_busca(nicho, cidade, uf),
        "languageCode": "pt-BR",
        "regionCode": "BR",
        "pageSize": RESULTADOS_POR_PAGINA,
    }
    if token:
        corpo["pageToken"] = token
    dados = _requisitar_google(_ler_chave_google(), corpo)
    return dados.get("places") or [], dados.get("nextPageToken") or None


def buscar_no_google(nicho: str, cidade: str, uf: str = "", quantidade: int = LIMITE_MAXIMO_LEADS) -> list[dict]:
    """
    Busca "<nicho> em <cidade> - <UF>" no Google (uma página) e devolve até
    `quantidade` lugares, no formato do Google. Não esconde nada.
    """
    nicho, cidade = validar_nicho_cidade(nicho, cidade)
    quantidade = validar_quantidade(quantidade)
    lugares, _ = buscar_pagina_google(nicho, cidade, uf)
    return lugares[:quantidade]


# ---------------------------------------------------------------------
# Conversão para o formato da tabela "leads"
# ---------------------------------------------------------------------

def _texto(valor) -> str | None:
    """Devolve o texto limpo, ou None se estiver vazio."""
    if valor is None:
        return None
    valor = limpar_entrada(str(valor))
    return valor or None


def converter_para_lead(lugar: dict, nicho: str, cidade: str, uf: str = "") -> dict | None:
    """
    Converte um lugar do Google em um lead.
    Qualquer campo ausente vira None (nulo no banco), sem dar erro.
    Devolve None se o lugar não tiver id (não dá para salvar sem ele).
    """
    place_id = _texto(lugar.get("id"))
    if not place_id:
        return None

    nome = lugar.get("displayName")
    if isinstance(nome, dict):
        nome = nome.get("text")

    website = _texto(lugar.get("websiteUri"))

    # Forma 1 do Instagram: o "site" do Google é um perfil do Instagram.
    # Nesse caso o negócio conta como SEM site.
    usuario_instagram = instagram.instagram_do_google(website)

    nota = lugar.get("rating")
    avaliacoes = lugar.get("userRatingCount")

    return {
        "place_id": place_id,
        "nome": _texto(nome),
        "nicho": limpar_entrada(nicho).lower(),
        "cidade": limpar_entrada(cidade),
        "uf": limpar_entrada(uf or "").upper() or None,
        "endereco": _texto(lugar.get("formattedAddress")),
        "telefone": _texto(lugar.get("nationalPhoneNumber")),
        "website": website,
        "tem_site": website is not None and usuario_instagram is None,
        "nota_google": float(nota) if isinstance(nota, (int, float)) else None,
        "total_avaliacoes": int(avaliacoes) if isinstance(avaliacoes, (int, float)) else None,
        "link_google_maps": _texto(lugar.get("googleMapsUri")),
        "instagram": usuario_instagram,
        "instagram_origem": instagram.ORIGEM_GOOGLE if usuario_instagram else None,
    }


# ---------------------------------------------------------------------
# Função principal
# ---------------------------------------------------------------------

class _Vistos:
    """
    Conversa com a tabela leads_vistos durante uma busca.
    Se a tabela não existir (ou o Supabase falhar), a busca continua sem
    esconder os vistos e deixa UM aviso em português.
    """

    def __init__(self) -> None:
        self.ativo = True
        self.aviso: str | None = None

    def _falhou(self, erro: Exception, acao: str) -> None:
        self.ativo = False
        if database.falta_tabela(erro):
            self.aviso = (
                "A tabela leads_vistos ainda não existe, então os leads vistos nas "
                "últimas 48 horas não foram escondidos. Rode o arquivo "
                "sql/criar_tabela_leads_vistos.sql no SQL Editor do Supabase."
            )
        else:
            self.aviso = (
                f"Não consegui {acao} os leads vistos no Supabase ({type(erro).__name__}). "
                "A lista pode repetir leads das últimas 48 horas."
            )

    def limpar_antigos(self) -> None:
        try:
            database.limpar_vistos_antigos()
        except Exception as erro:  # noqa: BLE001
            self._falhou(erro, "limpar")

    def recentes(self, place_ids: list[str]) -> set[str]:
        if not self.ativo or not place_ids:
            return set()
        try:
            return database.buscar_vistos_recentes(place_ids)
        except Exception as erro:  # noqa: BLE001
            self._falhou(erro, "conferir")
            return set()

    def marcar(self, place_ids: list[str]) -> None:
        if not self.ativo or not place_ids:
            return
        try:
            database.marcar_como_vistos(place_ids)
        except Exception as erro:  # noqa: BLE001
            self._falhou(erro, "gravar")


def buscar_leads(
    nicho: str,
    cidade: str,
    uf: str = "",
    quantidade: int = LIMITE_MAXIMO_LEADS,
    ao_progredir=None,
) -> dict:
    """
    Busca no Google e devolve os leads para você avaliar. Os leads NÃO são
    salvos no banco (só o place_id deles vai para leads_vistos).

    Passo a passo:
        1. Apaga de leads_vistos os registros com mais de 48 horas.
        2. Pede uma página ao Google e esconde os já salvos (favoritos e
           referências) e os vistos nas últimas 48 horas.
        3. Se ainda faltar lead para chegar na quantidade pedida, pede a
           próxima página (até MAX_PAGINAS_GOOGLE). Para assim que completa.
        4. Passa os escolhidos pela cascata do Instagram (Google -> site ->
           Brave), calcula o score e grava os place_ids em leads_vistos.

    Leads salvos encontrados no caminho também passam pela cascata quando
    precisam (pendentes, nunca processados ou "não encontrado" há mais de
    30 dias), ou ganham o @ do Google se a prioridade deixar. Só os campos
    do Instagram mudam no banco; status e observações nunca são tocados.

    ao_progredir(feitos, total): chamado a cada lead terminado na cascata.

    Devolve:
        {
            "busca": "barbearia em Curitiba - PR",
            "pedidos": 20,             # quantidade que você pediu
            "encontrados": 27,         # resultados do Google olhados
            "novos": 20,               # para avaliar (aparecem na lista)
            "ocultados_vistos": 4,     # vistos nas últimas 48 horas
            "ocultados_salvos": 3,     # já salvos (favoritos e referências)
            "ocultados": 7,            # soma dos dois
            "paginas_google": 2,       # páginas pedidas ao Google
            "fim_do_google": False,    # True se o Google não tinha mais resultados
            "avisos": [...],           # avisos em português (ex: tabela faltando)
            "com_instagram": 6,        # novos com Instagram aceito
            "instagram_favoritos": 1,  # salvos com Instagram atualizado
            "instagram": {...},        # resumo da cascata (instagram.resumir)
            "leads": [ ...leads novos, do maior para o menor score... ],
        }
    """
    nicho, cidade = validar_nicho_cidade(nicho, cidade)
    uf = limpar_entrada(uf or "").upper()
    quantidade = validar_quantidade(quantidade)
    avisos: list[str] = []

    # 1) Limpeza dos vistos com mais de 48 horas
    vistos = _Vistos()
    vistos.limpar_antigos()

    # 2 e 3) Páginas do Google até completar a quantidade pedida
    novos: list[dict] = []
    salvos_encontrados: list[tuple[dict, dict]] = []  # (lead do Google, linha do banco)
    ja_olhados: set[str] = set()
    ocultados_vistos = ocultados_salvos = 0
    paginas = 0
    token: str | None = None
    fim_do_google = False

    while len(novos) < quantidade and paginas < MAX_PAGINAS_GOOGLE:
        try:
            lugares, token = buscar_pagina_google(nicho, cidade, uf, token)
        except ErroBusca as erro:
            if paginas == 0:
                raise
            # Uma página extra falhou: fica com o que já veio
            avisos.append(f"Não consegui pedir a página {paginas + 1} do Google: {erro}")
            break
        paginas += 1

        # Converte e remove repetidos (o Google às vezes repete entre páginas)
        leads_pagina: list[dict] = []
        for lugar in lugares:
            lead = converter_para_lead(lugar, nicho, cidade, uf)
            if lead and lead["place_id"] not in ja_olhados:
                ja_olhados.add(lead["place_id"])
                leads_pagina.append(lead)

        ids = [lead["place_id"] for lead in leads_pagina]
        try:
            salvos = database.buscar_favoritos_por_place_ids(ids)
        except database.ErroConfiguracao as erro:
            raise ErroBusca(str(erro)) from None
        except Exception as erro:  # noqa: BLE001
            raise ErroBusca(_mensagem_erro_supabase(erro)) from None
        recentes = vistos.recentes([pid for pid in ids if pid not in salvos])

        # Olha na ordem do Google e para assim que completar
        for lead in leads_pagina:
            if len(novos) >= quantidade:
                break
            pid = lead["place_id"]
            if pid in salvos:
                ocultados_salvos += 1
                salvos_encontrados.append((lead, salvos[pid]))
            elif pid in recentes:
                ocultados_vistos += 1
            else:
                novos.append(lead)

        if not token:
            fim_do_google = True
            break

    # Leads salvos: só se o banco já tiver as colunas do Instagram
    favoritos_na_cascata: list[tuple[dict, dict]] = []  # (dados p/ cascata, linha do banco)
    favoritos_so_google: list[tuple[dict, dict]] = []
    for lead_google, linha in salvos_encontrados:
        if "instagram" not in linha:
            continue
        # Sem as colunas da cascata no banco, o status nunca ficaria salvo e
        # o favorito gastaria consultas da Brave em toda busca: fica de fora.
        if "instagram_status" in linha and instagram.precisa_reprocessar(linha):
            # Dados atuais do Google + campos do Instagram que estão no banco
            entrada = {**lead_google, **{k: linha.get(k) for k in database.COLUNAS_INSTAGRAM_TODAS}}
            favoritos_na_cascata.append((entrada, linha))
        elif lead_google.get("instagram_origem") == instagram.ORIGEM_GOOGLE:
            favoritos_so_google.append((lead_google, linha))

    # 4) Cascata: novos + salvos que precisam, 5 por vez, com progresso
    controle = instagram.ControleBrave()
    entradas = novos + [entrada for entrada, _ in favoritos_na_cascata]
    instagram_favoritos = 0

    def ao_concluir(indice: int, resultado) -> None:
        nonlocal instagram_favoritos
        if indice < len(novos):
            lead = novos[indice]
            lead.update(instagram.mudancas_da_cascata(lead, resultado))
            return
        linha = favoritos_na_cascata[indice - len(novos)][1]
        try:
            final = instagram.aplicar_no_banco(int(linha["id"]), resultado)
            if final.get("instagram") and not linha.get("instagram"):
                instagram_favoritos += 1
        except Exception:  # noqa: BLE001 - um favorito com problema não para a busca
            pass

    instagram.processar_varios(entradas, controle, ao_progredir, ao_concluir)

    # Salvos que já tinham algo e agora vieram com @ no "site" do Google
    for lead_google, linha in favoritos_so_google:
        if _aplicar_google_no_favorito(linha, lead_google["instagram"]):
            instagram_favoritos += 1

    # Score depois do Instagram (Instagram sem site vale pontos)
    for lead in novos:
        lead["score_oportunidade"] = calcular_score(lead)
    novos.sort(
        key=lambda l: (l["score_oportunidade"], l["total_avaliacoes"] or 0),
        reverse=True,
    )

    # Tudo o que vai aparecer na lista fica "visto" por 48 horas
    vistos.marcar([lead["place_id"] for lead in novos])
    if vistos.aviso:
        avisos.append(vistos.aviso)

    return {
        "busca": montar_texto_busca(nicho, cidade, uf),
        "pedidos": quantidade,
        "encontrados": ocultados_vistos + ocultados_salvos + len(novos),
        "novos": len(novos),
        "ocultados_vistos": ocultados_vistos,
        "ocultados_salvos": ocultados_salvos,
        "ocultados": ocultados_vistos + ocultados_salvos,
        "paginas_google": paginas,
        "fim_do_google": fim_do_google,
        "avisos": avisos,
        "com_instagram": sum(1 for lead in novos if lead.get("instagram")),
        "instagram_favoritos": instagram_favoritos,
        "instagram": instagram.resumir(novos, controle),
        "leads": novos,
    }


def _aplicar_google_no_favorito(linha: dict, usuario: str) -> bool:
    """
    Grava o @ do Google em um favorito, se a regra de prioridade deixar.
    Relê o lead na hora (nunca passa por cima de algo que você confirmou).
    """
    try:
        atual = database.buscar_por_id(linha["id"]) or linha
        mudancas = instagram.decidir_instagram(atual, usuario, instagram.ORIGEM_GOOGLE)
        if not mudancas:
            return False
        mudancas["instagram_status"] = instagram.STATUS_ENCONTRADO
        database.atualizar_instagram(atual["id"], mudancas, atual)
        return True
    except Exception:  # noqa: BLE001
        return False


def _mensagem_erro_supabase(erro: Exception) -> str:
    texto = str(erro)
    base = "A busca no Google funcionou, mas não consegui conferir seus favoritos no Supabase: "
    if "PGRST205" in texto or "42P01" in texto:
        return base + "a tabela 'leads' não existe. Rode o sql/criar_tabelas.sql."
    if "Invalid API key" in texto or "401" in texto:
        return base + "a SUPABASE_KEY parece estar errada."
    if "42501" in texto or "permission denied" in texto:
        return base + "permissão negada. Use a chave SECRETA do Supabase."
    if "ConnectError" in type(erro).__name__ or "getaddrinfo" in texto:
        return base + "sem conexão. Confira a internet e a SUPABASE_URL."
    return base + f"{type(erro).__name__}."
