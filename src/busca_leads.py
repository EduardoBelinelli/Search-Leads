"""
Busca de leads na Google Places API (New) - endpoint Text Search.

Uso:
    from src.busca_leads import buscar_leads
    resultado = buscar_leads("barbearia", "Curitiba", "PR", quantidade=20)

Cada busca faz UMA única requisição ao Google (uma página, sem paginação).
A busca NÃO salva nada no banco: só os leads que você favoritar na tela
são gravados (veja app.py).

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
    ]
)

# Quantidade MÁXIMA de leads por busca (o campo da tela vai de 1 até aqui).
# Mude só este número se quiser outro limite. Atenção: o Google entrega no
# máximo 20 resultados por requisição; acima de 20 seria preciso voltar a
# usar paginação (várias requisições, cada uma cobrada).
LIMITE_MAXIMO_LEADS = 20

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


def buscar_no_google(nicho: str, cidade: str, uf: str = "", quantidade: int = LIMITE_MAXIMO_LEADS) -> list[dict]:
    """
    Busca "<nicho> em <cidade> - <UF>" no Google com UMA única requisição
    (sem paginação) e devolve até `quantidade` lugares, no formato do Google.
    """
    nicho, cidade = limpar_entrada(nicho), limpar_entrada(cidade)
    if not nicho or not cidade:
        raise ErroBusca("Informe o nicho e a cidade.")
    if sum(c.isalpha() for c in cidade) < 3:
        raise ErroBusca(
            f"'{cidade}' não parece ser uma cidade. Escolha ou digite o nome "
            "da cidade, por exemplo: Curitiba."
        )
    quantidade = validar_quantidade(quantidade)

    corpo = {
        "textQuery": montar_texto_busca(nicho, cidade, uf),
        "languageCode": "pt-BR",
        "regionCode": "BR",
        "pageSize": quantidade,
    }
    dados = _requisitar_google(_ler_chave_google(), corpo)
    return (dados.get("places") or [])[:quantidade]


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

def buscar_leads(
    nicho: str,
    cidade: str,
    uf: str = "",
    quantidade: int = LIMITE_MAXIMO_LEADS,
    ao_progredir=None,
) -> dict:
    """
    Busca no Google (uma única requisição) e devolve os leads para você
    avaliar. Os leads novos NÃO são salvos no banco. Antes de devolver,
    passa todos pela cascata do Instagram (Google -> site -> Brave), calcula
    o score e esconde os que já estão nos seus favoritos (pelo place_id).

    Favoritos escondidos também passam pela cascata quando precisam
    (pendentes, nunca processados ou "não encontrado" há mais de 30 dias),
    ou ganham o @ do Google se a prioridade deixar. Só os campos do
    Instagram mudam no banco; status e observações nunca são tocados.

    ao_progredir(feitos, total): chamado a cada lead terminado na cascata.

    Devolve:
        {
            "busca": "barbearia em Curitiba - PR",
            "pedidos": 20,         # quantidade que você pediu
            "encontrados": 20,     # quantos o Google trouxe
            "ocultados": 5,        # já estavam nos favoritos
            "novos": 15,           # para avaliar
            "com_instagram": 6,    # novos com Instagram aceito
            "instagram_favoritos": 1,  # favoritos com Instagram atualizado
            "instagram": {...},    # resumo da cascata (instagram.resumir)
            "leads": [ ...leads novos, do maior para o menor score... ],
        }
    """
    nicho, cidade = limpar_entrada(nicho), limpar_entrada(cidade)
    uf = limpar_entrada(uf or "").upper()
    quantidade = validar_quantidade(quantidade)
    lugares = buscar_no_google(nicho, cidade, uf, quantidade)

    # Converte e remove repetidos (por segurança, caso o Google repita)
    por_id: dict[str, dict] = {}
    for lugar in lugares:
        lead = converter_para_lead(lugar, nicho, cidade, uf)
        if lead:
            por_id.setdefault(lead["place_id"], lead)

    # Separa os que já são favoritos (eles ficam escondidos da lista)
    try:
        favoritos = database.buscar_favoritos_por_place_ids(list(por_id))
    except database.ErroConfiguracao as erro:
        raise ErroBusca(str(erro)) from None
    except Exception as erro:  # noqa: BLE001
        raise ErroBusca(_mensagem_erro_supabase(erro)) from None

    novos = [lead for pid, lead in por_id.items() if pid not in favoritos]

    # Favoritos: só se o banco já tiver as colunas do Instagram
    favoritos_na_cascata: list[tuple[dict, dict]] = []  # (dados p/ cascata, linha do banco)
    favoritos_so_google: list[tuple[dict, dict]] = []
    for pid, linha in favoritos.items():
        if "instagram" not in linha:
            continue
        lead_google = por_id[pid]
        # Sem as colunas da cascata no banco, o status nunca ficaria salvo e
        # o favorito gastaria consultas da Brave em toda busca: fica de fora.
        if "instagram_status" in linha and instagram.precisa_reprocessar(linha):
            # Dados atuais do Google + campos do Instagram que estão no banco
            entrada = {**lead_google, **{k: linha.get(k) for k in database.COLUNAS_INSTAGRAM_TODAS}}
            favoritos_na_cascata.append((entrada, linha))
        elif lead_google.get("instagram_origem") == instagram.ORIGEM_GOOGLE:
            favoritos_so_google.append((lead_google, linha))

    # Cascata: novos + favoritos que precisam, 5 por vez, com progresso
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

    # Favoritos que já tinham algo e agora vieram com @ no "site" do Google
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

    return {
        "busca": montar_texto_busca(nicho, cidade, uf),
        "pedidos": quantidade,
        "encontrados": len(por_id),
        "ocultados": len(por_id) - len(novos),
        "novos": len(novos),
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
