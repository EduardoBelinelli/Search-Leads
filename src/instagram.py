"""
Identificação automática do Instagram dos leads: a CASCATA.

Todo lead que chega sem Instagram passa pelas fontes abaixo, em ordem,
parando na primeira que ACEITAR um @. Precisão vem antes de tudo: na
dúvida, o @ vira SUGESTÃO (você confirma) ou fica "não encontrado".

    1. GOOGLE  - o "site" que o Google informa é um perfil do Instagram.
                 Origem "google" (e o lead conta como SEM site).
    2. SITE    - junta TODOS os Instagrams do site (página inicial, até 3
                 páginas internas e agregadores como linktr.ee), descarta
                 links de crédito ("desenvolvido por"...) e contas de
                 plataforma (CONTAS_NUNCA_DO_LEAD) e compara cada um com o
                 nome do negócio. Aceita (origem "site") só se for parecido
                 com o nome e não houver outro candidato com nota parecida;
                 senão, o melhor vira sugestão e a busca ainda é tentada.
    3. BUSCA   - até 4 consultas na Brave Search API, uma por vez. Cada perfil
                 ganha uma NOTA DE CONFIANÇA (0 a 100). Aceite automático
                 (origem "busca") só com nota >= 85 E (cidade no título/
                 descrição OU parte distintiva do nome no @), nome não
                 genérico e sem outro candidato a menos de 10 pontos.
                 Perfis de OUTRA cidade são descartados. Nota >= 50 sem
                 aceite: sugestão. Abaixo de 50: descartado.
    4. NÃO ENCONTRADO - nenhuma fonte achou: status "nao_encontrado".

Regra de prioridade (a mais confiável sempre vence):
    confirmado > google > site > busca > sugestão

    - Nada automático sobrescreve um Instagram "confirmado".
    - Uma origem só substitui o Instagram atual se tiver prioridade maior.
    - Nenhuma fonte usa um @ que esteja na lista de rejeitados do lead.

Cada rodada da cascata grava no lead:
    instagram_status      "encontrado", "sugerido", "nao_encontrado" ou "pendente"
    instagram_confianca   a nota da busca (só quando o @ veio da busca)
    instagram_tentativas  lista com cada fonte/consulta tentada e o resultado
    instagram_buscado_em  quando a cascata rodou

IMPORTANTE: a chave da Brave é lida do .env e nunca é impressa.
"""

import html
import os
import re
import threading
import time
import unicodedata
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from difflib import SequenceMatcher
from urllib.parse import quote_plus, unquote, urldefrag, urljoin, urlparse

import requests
import urllib3
from dotenv import dotenv_values

from src import database  # também carrega o arquivo .env
from src.score import e_rede_social

# ---------------------------------------------------------------------
# Origens e status
# ---------------------------------------------------------------------

ORIGEM_CONFIRMADO = "confirmado"
ORIGEM_GOOGLE = "google"
ORIGEM_SITE = "site"
ORIGEM_BUSCA = "busca"
ORIGENS_AUTOMATICAS = (ORIGEM_GOOGLE, ORIGEM_SITE, ORIGEM_BUSCA)

# Quanto maior o número, mais confiável a origem.
# (A sugestão não entra aqui: ela nunca vai para o campo instagram sozinha.)
PRIORIDADE = {ORIGEM_CONFIRMADO: 4, ORIGEM_GOOGLE: 3, ORIGEM_SITE: 2, ORIGEM_BUSCA: 1}

# Chave do ícone de cada origem no dicionário central (src/icones.py)
ICONES_ORIGEM = {
    ORIGEM_CONFIRMADO: "origem_confirmado", ORIGEM_GOOGLE: "origem_google",
    ORIGEM_SITE: "origem_site", ORIGEM_BUSCA: "origem_busca",
}
# Nome curto de cada origem (também usado na coluna "Origem" da tabela)
NOMES_ORIGEM = {
    ORIGEM_CONFIRMADO: "Confirmado", ORIGEM_GOOGLE: "Google",
    ORIGEM_SITE: "Site", ORIGEM_BUSCA: "Busca",
}
EXPLICACAO_ORIGEM = {
    ORIGEM_CONFIRMADO: "Confirmado por você",
    ORIGEM_GOOGLE: "Veio do Google (era o “site” do negócio)",
    ORIGEM_SITE: "Encontrado no site do negócio",
    ORIGEM_BUSCA: "Encontrado pela busca na Brave (confiança alta)",
}

STATUS_ENCONTRADO = "encontrado"
STATUS_SUGERIDO = "sugerido"
STATUS_NAO_ENCONTRADO = "nao_encontrado"
STATUS_PENDENTE = "pendente"
NOMES_STATUS = {
    STATUS_ENCONTRADO: "encontrado",
    STATUS_SUGERIDO: "sugestão pendente",
    STATUS_NAO_ENCONTRADO: "não encontrado",
    STATUS_PENDENTE: "pendente",
}

# ---------------------------------------------------------------------
# Configurações (mude aqui se quiser)
# ---------------------------------------------------------------------

# Paralelismo: quantos leads passam pela cascata ao mesmo tempo
MAX_LEADS_EM_PARALELO = 5

# Fonte 2 (site do lead)
TEMPO_LIMITE_SITE = 5          # segundos esperando cada página
TAMANHO_MAXIMO_PAGINA = 2_000_000  # bytes lidos de cada página, no máximo
MAX_PAGINAS_EXTRAS = 3         # páginas internas (contato, sobre...) além da inicial
MAX_AGREGADORES = 2            # links de agregador (linktr.ee...) abertos por lead
# Palavras que indicam uma página interna boa para procurar o Instagram
PALAVRAS_PAGINAS_INTERNAS = ("contato", "contact", "sobre", "about", "fale-conosco")
# Sites que só juntam links (o Instagram costuma estar lá dentro)
DOMINIOS_AGREGADORES = ("linktr.ee", "linkin.bio", "beacons.ai", "bio.link")
# "Sites" que na verdade são páginas de plataformas (iFood, Doctoralia...).
# A página é aberta, mas as páginas internas (contato, sobre) não: elas são
# da plataforma, não do negócio.
DOMINIOS_PLATAFORMAS = (
    "ifood.com.br", "doctoralia.com.br", "booksy.com", "trinks.com", "getninjas.com.br",
    "goomer.app", "anota.ai", "aiqfome.com", "ubereats.com", "rappi.com.br",
    "boaconsulta.com", "zenklub.com.br", "jusbrasil.com.br", "tripadvisor.com.br",
    "tripadvisor.com", "sites.google.com", "business.site", "linkedin.com", "youtube.com",
)
CABECALHOS_NAVEGADOR = {
    # Identificação genérica de navegador (alguns sites bloqueiam robôs)
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "pt-BR,pt;q=0.9,en;q=0.8",
}

# Fonte 3 (Brave Search API)
URL_BRAVE = "https://api.search.brave.com/res/v1/web/search"
TEMPO_LIMITE_BRAVE = 15        # segundos esperando a Brave responder
PAUSA_ENTRE_CONSULTAS = 1.1    # segundos entre duas consultas à Brave (limite da API: 1/s)
LIMITE_CONSULTAS_BRAVE = 60    # máximo de consultas à Brave por rodada (busca ou reprocessamento)
DIAS_PARA_REPROCESSAR = 30     # "não encontrado" só volta para a fila depois disso

MENSAGEM_SEM_CHAVE_BRAVE = "Configure a chave da Brave no .env"

# ---------------------------------------------------------------------
# CONTAS QUE NUNCA SÃO DO LEAD (complete esta lista à vontade)
# ---------------------------------------------------------------------
# Plataformas, ferramentas e empresas conhecidas que aparecem em rodapés,
# páginas de plataforma e resultados de busca. Vale para o site E para a
# busca. Escreva o @ sem "@" (maiúsculas, pontos e "_" não importam).
# Variações com "br", "brasil", "oficial", "official" ou "app" no final
# também são bloqueadas (ex: "ifood" bloqueia @ifoodbrasil e @ifood.br).
CONTAS_NUNCA_DO_LEAD = {
    # pedidos de comida / delivery
    "ifood", "ubereats", "uber", "rappi", "aiqfome", "goomer", "anotaai",
    "cardapioweb", "deliverymuch", "zedelivery", "99food", "keeta",
    # agendamento / saúde / serviços
    "doctoralia", "boaconsulta", "zenklub", "booksy", "trinks", "getninjas",
    "avec", "agendaedu", "simplesagenda", "salaovip", "jusbrasil",
    # criação de sites / hospedagem / lojas virtuais
    "wix", "wixbrasil", "hostinger", "wordpress", "locaweb", "hostgator", "godaddy",
    "umbler", "kinghost", "squarespace", "shopify", "nuvemshop", "tray",
    "lojaintegrada", "elementor", "canva", "hotmart",
    # redes sociais, agregadores e big techs
    "google", "googlemeunegocio", "facebook", "meta", "instagram", "whatsapp",
    "whatsappbusiness", "youtube", "tiktok", "linkedin", "twitter", "x",
    "linktree", "linktree_", "beacons.ai", "beaconsai", "biolink", "bio.link", "linkinbio",
    # guias e avaliações
    "tripadvisor", "reclameaqui", "mercadolivre", "olx", "sympla", "guiamais",
}
SUFIXOS_DE_CONTA_OFICIAL = ("br", "brasil", "oficial", "official", "app", "bra")

# --- Fonte 2 (site): como escolher entre os Instagrams da página -------
# Textos de crédito: um link de Instagram perto deles é da agência que
# fez o site, não do negócio. (Comparados sem acento e em minúsculas.)
TEXTOS_DE_CREDITO = (
    "desenvolvido por", "desenvolvido pela", "criado por", "criado pela",
    "feito por", "feito pela", "made by", "powered by", "site por", "site feito",
    "agencia", "design by", "designed by", "developed by", "criacao de sites",
    "criacao e desenvolvimento",
)
# "Perto" = no mesmo bloco de texto (mesmo parágrafo/div), até estes
# caracteres antes do link, ou dentro do próprio texto do link.
JANELA_CREDITO_ANTES = 250

# Cada Instagram da página ganha uma nota de 0 a 100 de relação com o
# nome do negócio (a mesma comparação de nome usada na nota da busca).
SITE_NOTA_ACEITE = 60          # a partir daqui pode ser aceito automaticamente
SITE_NOTA_MINIMA_SUGESTAO = 30 # com vários candidatos, abaixo disto nem vira sugestão
# Se os dois melhores candidatos (no site ou na busca) estiverem a menos
# de tantos pontos um do outro, nenhum é aceito: o melhor vira sugestão.
DIFERENCA_MINIMA_ENTRE_CANDIDATOS = 10

# --- Fonte 3 (busca): nota de confiança (0 a 100) ----------------------
# Compara o nome do negócio (sem acentos, minúsculas) com o resultado:
PESO_ARROBA = 35       # nome parecido com o @ do perfil
PESO_TITULO = 25       # nome parecido com o título do resultado
PESO_DESCRICAO = 10    # palavras do nome aparecem na descrição
BONUS_CIDADE = 20      # a cidade aparece no título ou na descrição
BONUS_NICHO = 10       # o nicho aparece no título ou na descrição
# (os pesos somam 100)

# Os bônus de cidade/nicho só contam se o nome já for minimamente parecido
# com o @ ou com o título (0 a 1). Evita aceitar "qualquer barbearia de
# Curitiba" só porque cidade e nicho bateram.
SEMELHANCA_MINIMA_PARA_BONUS = 0.6
# Se nenhuma palavra que identifica o negócio (o nome sem as palavras
# genéricas) aparece no @ ou no título, a semelhança fica limitada a isto.
SEMELHANCA_SEM_NUCLEO = 0.4

# Aceite automático da busca: nota >= CONFIANCA_ALTA E (a cidade aparece no
# título/descrição OU o @ contém a parte distintiva do nome).
CONFIANCA_ALTA = 85
CONFIANCA_MEDIA = 50   # de 50 até 84 (ou bloqueado por alguma regra): sugestão
# Abaixo de CONFIANCA_MEDIA: descartado.

# Nome genérico: sem as palavras genéricas, sobra menos que isto de letras
# (ex: "Barbearia Central", "Pizzaria Top"). Nunca é aceito sozinho.
TAMANHO_MINIMO_PARTE_DISTINTIVA = 4
TETO_NOME_FRACO = CONFIANCA_ALTA - 1

# Palavras que não ajudam a identificar o negócio. Usadas para montar a
# consulta "nome curto" (c) e para achar o "núcleo" do nome na nota.
PALAVRAS_GENERICAS = {
    # do pedido original
    "barbearia", "hamburgueria", "clinica", "consultorio", "escritorio",
    "studio", "espaco", "ltda", "me", "de", "da", "do", "dos", "das", "e",
    # outras do mesmo tipo
    "estudio", "salao", "barber", "barbershop", "loja", "restaurante",
    "pizzaria", "lanchonete", "academia", "advocacia", "advogado", "advogada",
    "advogados", "associados", "odontologia", "odontologica", "estetica",
    "psicologo", "psicologa", "psicologia", "nutricionista", "dentista",
    "contador", "contabilidade", "oficina", "mecanica", "petshop", "pet", "shop",
    "centro", "instituto", "dr", "dra", "eireli", "epp", "cia", "a", "o", "em",
    # adjetivos e palavras de marca que muita gente usa
    "central", "top", "prime", "premium", "express", "gourmet", "master", "vip",
    "plus", "mais", "new", "nova", "novo", "point", "house", "club", "center",
    "store", "ponto", "real", "ideal", "total", "mega", "super", "arte", "art",
    "style", "life", "bar", "the",
}
# Palavras de ligação que nunca contam na comparação de nomes
PALAVRAS_IGNORADAS = {
    "de", "da", "do", "das", "dos", "e", "a", "o", "as", "os", "em", "no", "na",
    "the", "and", "ltda", "me", "eireli", "epp", "cia", "sa",
}

# --- "Outra cidade" -------------------------------------------------------
# Se o título/descrição do perfil citar uma destas cidades (e não a cidade
# do lead), o perfil é descartado. Ficaram de fora nomes que também são
# palavras comuns (Natal, Serra, Vitória, Palmas, Santos, Salvador...),
# para não descartar perfis certos por engano. Complete se quiser.
CIDADES_CONHECIDAS = (
    "sao paulo", "rio de janeiro", "belo horizonte", "brasilia", "curitiba",
    "porto alegre", "florianopolis", "goiania", "manaus", "belem", "recife",
    "fortaleza", "teresina", "aracaju", "maceio", "cuiaba", "campo grande",
    "porto velho", "rio branco", "macapa", "sao luis", "boa vista",
    "guarulhos", "campinas", "sao goncalo", "duque de caxias", "nova iguacu",
    "sao bernardo do campo", "santo andre", "osasco", "jaboatao dos guararapes",
    "ribeirao preto", "uberlandia", "sorocaba", "joinville", "londrina",
    "juiz de fora", "niteroi", "feira de santana", "caxias do sul",
    "sao jose dos campos", "aparecida de goiania", "vila velha", "betim",
    "diadema", "campina grande", "jundiai", "carapicuiba", "piracicaba", "olinda",
    "montes claros", "maringa", "anapolis", "bauru", "pelotas", "ponta grossa",
    "blumenau", "foz do iguacu", "sao jose dos pinhais", "chapeco", "itajai",
    "balneario camboriu", "uberaba", "petropolis", "volta redonda", "macae",
    "cabo frio", "santa maria", "novo hamburgo", "sao leopoldo", "gravatai",
)
# Apelidos usados em bios e @ (contam como a própria cidade)
APELIDOS_CIDADES = {
    "curitiba": ("cwb",), "florianopolis": ("floripa",), "sao paulo": ("sampa",),
    "porto alegre": ("poa",), "belo horizonte": ("bh",), "brasilia": ("bsb",),
}
SIGLAS_UF = (
    "AC", "AL", "AP", "AM", "BA", "CE", "DF", "ES", "GO", "MA", "MT", "MS", "MG", "PA",
    "PB", "PR", "PE", "PI", "RJ", "RN", "RS", "RO", "RR", "SC", "SP", "SE", "TO",
)

# Consultas da Brave, na ordem em que são tentadas
CONSULTAS_BRAVE = (
    ("nome + cidade", 'site:instagram.com "{nome}" {cidade}'),
    ("nome + nicho + cidade", 'site:instagram.com "{nome}" {nicho} {cidade}'),
    ("nome curto + cidade", "site:instagram.com {nome_curto} {cidade}"),
    ("só o nome", 'site:instagram.com "{nome}"'),
)

# ---------------------------------------------------------------------
# Links do Instagram
# ---------------------------------------------------------------------

# Links do Instagram que NÃO são perfis
CAMINHOS_IGNORADOS = {"p", "reel", "reels", "explore", "accounts", "stories", "tv"}
# Outras páginas do próprio Instagram que também não são perfis de negócio
PAGINAS_DO_INSTAGRAM = {
    "about", "legal", "privacy", "terms", "developer", "developers", "direct",
    "web", "share", "sharer", "oauth", "api", "graphql", "challenge", "help",
    "press", "session", "emails", "invites", "nametag", "directory", "static",
    "embed", "embed.js", "instagram", "login", "signup", "_n",
}
DOMINIOS_INSTAGRAM = {
    "instagram.com", "www.instagram.com", "m.instagram.com",
    "instagr.am", "www.instagr.am",
}
USUARIO_VALIDO = re.compile(r"^[a-z0-9._]{1,30}$")
# Qualquer menção a instagram.com/... dentro do HTML de uma página
PADRAO_LINK_NA_PAGINA = re.compile(
    r"(?<![a-z0-9-])(?:[a-z0-9-]+\.)?(?:instagram\.com|instagr\.am)/[^\s\"'<>()\\,;]*",
    re.IGNORECASE,
)
# Links de agregadores (linktr.ee/fulano...) dentro do HTML
PADRAO_AGREGADOR_NA_PAGINA = re.compile(
    r"(?:https?:)?//(?:www\.)?(?:linktr\.ee|linkin\.bio|beacons\.ai|bio\.link)/[^\s\"'<>()\\,;]+",
    re.IGNORECASE,
)
# Atributos href="..." (para achar as páginas internas)
PADRAO_HREF = re.compile(r"""href\s*=\s*["']([^"']+)["']""", re.IGNORECASE)
EXTENSOES_QUE_NAO_SAO_PAGINAS = (
    ".pdf", ".jpg", ".jpeg", ".png", ".gif", ".webp", ".svg", ".zip", ".mp4",
    ".css", ".js", ".ico", ".xml", ".doc", ".docx",
)


class ErroBrave(Exception):
    """
    Erro da busca na Brave, com mensagem em português.
    interromper=True quando não adianta continuar (chave inválida, cota
    estourada, sem internet): a etapa da Brave para para todos os leads.
    """

    def __init__(self, mensagem: str, interromper: bool = False):
        super().__init__(mensagem)
        self.interromper = interromper


# ---------------------------------------------------------------------
# Normalização (usada por todas as fontes)
# ---------------------------------------------------------------------

def normalizar_usuario(texto) -> str | None:
    """
    '@Barbearia.X/' -> 'barbearia.x'. Sem '@', sem barra, sem parâmetros
    (?igshid=...), em minúsculas. Devolve None se não parecer um @ válido.
    """
    if _vazio(texto):
        return None
    usuario = str(texto).strip().split("?")[0].split("#")[0].strip("/").strip()
    usuario = usuario.lstrip("@").lower()
    if (
        not USUARIO_VALIDO.match(usuario)
        or usuario in PAGINAS_DO_INSTAGRAM
        or usuario.startswith(".")
        or usuario.endswith(".")
        or ".." in usuario
    ):
        return None
    return usuario


def extrair_usuario(url) -> str | None:
    """
    Extrai o @ de um link de PERFIL do Instagram.
        'https://www.instagram.com/Barbearia.X/?igshid=abc' -> 'barbearia.x'
        'https://instagram.com/p/C1abc/'                     -> None (post)
        'https://www.site.com.br'                            -> None
    """
    if url is None:
        return None
    texto = str(url).strip().replace("\\/", "/")
    if not texto:
        return None
    if not re.match(r"^[a-z][a-z0-9+.-]*://", texto, re.IGNORECASE):
        texto = "https://" + texto.lstrip("/")
    try:
        partes = urlparse(texto)
        host = (partes.hostname or "").lower()
    except ValueError:
        return None
    if host not in DOMINIOS_INSTAGRAM:
        return None

    segmentos = [s for s in unquote(partes.path).split("/") if s]
    if segmentos and segmentos[0].lower() == "_u":  # instagram.com/_u/usuario
        segmentos = segmentos[1:]
    if not segmentos:
        return None
    if any(s.lower() in CAMINHOS_IGNORADOS for s in segmentos):
        return None
    return normalizar_usuario(segmentos[0])


def link_perfil(usuario) -> str:
    """'barbearia.x' -> 'https://www.instagram.com/barbearia.x/'."""
    return f"https://www.instagram.com/{usuario}/"


def lista_rejeitados(valor) -> set[str]:
    """A lista instagram_rejeitados do banco (pode vir None) como conjunto."""
    if not isinstance(valor, (list, tuple, set)):
        return set()
    return {u for u in (normalizar_usuario(v) for v in valor) if u}


def _vazio(valor) -> bool:
    if valor is None:
        return True
    if isinstance(valor, str):
        return not valor.strip()
    if isinstance(valor, (list, tuple, set, dict)):
        return False
    try:
        return valor != valor  # NaN / NaT
    except Exception:  # noqa: BLE001
        return False


def _texto(valor) -> str:
    return "" if _vazio(valor) else str(valor)


# ---------------------------------------------------------------------
# Regra de prioridade
# ---------------------------------------------------------------------

def decidir_instagram(atual: dict, novo_usuario, nova_origem: str) -> dict | None:
    """
    Decide se um @ encontrado automaticamente (google, site ou busca) deve
    ir para o campo instagram do lead `atual`.

    Devolve as mudanças a gravar (ex: {"instagram": "x", "instagram_origem":
    "google"}) ou None se nada deve mudar.
    """
    usuario = normalizar_usuario(novo_usuario)
    if not usuario or nova_origem not in ORIGENS_AUTOMATICAS:
        return None
    if usuario in lista_rejeitados(atual.get("instagram_rejeitados")):
        return None

    usuario_atual = normalizar_usuario(atual.get("instagram"))
    origem_atual = atual.get("instagram_origem")
    if usuario_atual:
        if origem_atual == ORIGEM_CONFIRMADO:
            return None  # nada automático mexe no que você confirmou
        if PRIORIDADE[nova_origem] <= PRIORIDADE.get(origem_atual, 0):
            return None  # a origem atual é tão ou mais confiável

    mudancas = {"instagram": usuario, "instagram_origem": nova_origem}
    if normalizar_usuario(atual.get("instagram_sugerido")) == usuario:
        mudancas["instagram_sugerido"] = None  # a sugestão virou realidade
    return mudancas


# ---------------------------------------------------------------------
# Fonte 1 - Google (o "site" do Google é um perfil do Instagram)
# ---------------------------------------------------------------------

def instagram_do_google(website) -> str | None:
    """Se o websiteUri do Google for um perfil do Instagram, devolve o @."""
    return extrair_usuario(website)


# ---------------------------------------------------------------------
# Fonte 2 - Site do lead (página inicial, páginas internas, agregadores)
# ---------------------------------------------------------------------

# Alguns sites pequenos têm certificado de segurança vencido. Como só lemos
# páginas públicas (nada é enviado), tentamos de novo sem verificar o
# certificado - e escondemos o aviso que isso gera.
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)


def e_site_de_verdade(website) -> bool:
    """True se for um site próprio (e não Instagram, Facebook, Linktree...)."""
    if _vazio(website):
        return False
    texto = str(website).strip().lower()
    return texto.startswith(("http://", "https://")) and not e_rede_social(texto)


def _host(url: str) -> str:
    try:
        host = (urlparse(url).hostname or "").lower()
    except ValueError:
        return ""
    return host[4:] if host.startswith("www.") else host


def e_agregador(url) -> bool:
    """True para links como https://linktr.ee/fulano (com algo depois da barra)."""
    if _vazio(url):
        return False
    texto = str(url).strip()
    if texto.startswith("//"):
        texto = "https:" + texto
    elif not re.match(r"^https?://", texto, re.IGNORECASE):
        texto = "https://" + texto
    try:
        caminho = urlparse(texto).path.strip("/")
    except ValueError:
        return False
    return _host(texto) in DOMINIOS_AGREGADORES and bool(caminho)


def baixar_pagina_com_endereco(url: str) -> tuple[str | None, str]:
    """
    Baixa UMA página (no máximo TEMPO_LIMITE_SITE segundos).
    Devolve (html, endereço_final_depois_de_redirecionar). Em qualquer erro,
    devolve (None, url) - nunca quebra a cascata.
    """
    for verificar_certificado in (True, False):
        inicio = time.monotonic()
        try:
            with requests.get(
                url,
                headers=CABECALHOS_NAVEGADOR,
                timeout=TEMPO_LIMITE_SITE,
                stream=True,
                allow_redirects=True,
                verify=verificar_certificado,
            ) as resposta:
                if resposta.status_code >= 400:
                    return None, url
                tipo = resposta.headers.get("Content-Type", "").lower()
                if tipo and "html" not in tipo and "text" not in tipo:
                    return None, url
                pedacos, total = [], 0
                for pedaco in resposta.iter_content(65536):
                    pedacos.append(pedaco)
                    total += len(pedaco)
                    if total >= TAMANHO_MAXIMO_PAGINA:
                        break
                    if time.monotonic() - inicio > TEMPO_LIMITE_SITE:
                        break
                texto = b"".join(pedacos).decode(resposta.encoding or "utf-8", errors="replace")
                return texto, resposta.url or url
        except requests.exceptions.SSLError:
            continue  # tenta de novo sem verificar o certificado
        except Exception:  # noqa: BLE001 - timeout, site fora do ar etc.
            return None, url
    return None, url


def baixar_pagina(url: str) -> str | None:
    """Baixa uma página e devolve só o HTML (ou None)."""
    return baixar_pagina_com_endereco(url)[0]


def usuarios_na_pagina(pagina: str) -> list[str]:
    """
    Todos os @ de perfis do Instagram citados no HTML, do mais citado para
    o menos citado (empate: o que aparece primeiro).
    """
    if not pagina:
        return []
    texto = html.unescape(pagina.replace("\\/", "/"))
    encontrados = [extrair_usuario(m.group(0)) for m in PADRAO_LINK_NA_PAGINA.finditer(texto)]
    encontrados = [u for u in encontrados if u]
    contagem = Counter(encontrados)
    primeira_vez = {}
    for posicao, usuario in enumerate(encontrados):
        primeira_vez.setdefault(usuario, posicao)
    return sorted(contagem, key=lambda u: (-contagem[u], primeira_vez[u]))


def conta_nunca_do_lead(usuario) -> bool:
    """
    True se o @ for de uma plataforma/empresa conhecida (CONTAS_NUNCA_DO_LEAD),
    inclusive variações como @ifoodbrasil, @wix.br, @trinks_oficial.
    """
    alvo = _compacto(usuario)
    if not alvo:
        return False
    for conta in CONTAS_NUNCA_DO_LEAD:
        base = _compacto(conta)
        if not base:
            continue
        if alvo == base:
            return True
        if alvo.startswith(base) and alvo[len(base):] in SUFIXOS_DE_CONTA_OFICIAL:
            return True
    return False


# Onde termina um bloco de texto no HTML (parágrafo, div, item de lista...)
FRONTEIRA_DE_BLOCO = re.compile(
    r"</(?:p|div|li|ul|ol|section|footer|header|nav|td|tr|h[1-6])>|<br\s*/?>", re.IGNORECASE
)


def _perto_de_credito(texto: str, inicio: int, fim: int, nome="") -> bool:
    """
    True se o link (entre `inicio` e `fim` no HTML) estiver perto de um
    texto de crédito ("desenvolvido por", "made by", "agência"...): no mesmo
    bloco de texto, logo antes do link, ou no próprio texto do link.
    Termos que fazem parte do nome do negócio não contam (ex: "Agência Viaje Bem").
    """
    antes = texto[max(0, inicio - JANELA_CREDITO_ANTES):inicio]
    fronteiras = list(FRONTEIRA_DE_BLOCO.finditer(antes))
    if fronteiras:
        antes = antes[fronteiras[-1].end():]
    depois = texto[fim:fim + 300]
    corte = depois.lower().find("</a>")
    depois = depois[:corte] if corte >= 0 else ""
    trecho = " ".join(_sem_acento(_limpar_html(f"{antes} {depois}")).split())
    nome_normalizado = " ".join(_sem_acento(nome).split())
    return any(termo in trecho for termo in TEXTOS_DE_CREDITO if termo.strip() not in nome_normalizado)


def candidatos_na_pagina(pagina: str | None, nome="") -> dict[str, dict]:
    """
    TODOS os @ de perfis do Instagram citados na página:
        {usuario: {"citacoes": quantas vezes, "credito": perto de crédito de agência?}}
    """
    if not pagina:
        return {}
    texto = html.unescape(pagina.replace("\\/", "/"))
    candidatos: dict[str, dict] = {}
    for m in PADRAO_LINK_NA_PAGINA.finditer(texto):
        usuario = extrair_usuario(m.group(0))
        if not usuario:
            continue
        info = candidatos.setdefault(usuario, {"citacoes": 0, "credito": False})
        info["citacoes"] += 1
        if _perto_de_credito(texto, m.start(), m.end(), nome):
            info["credito"] = True
    return candidatos


def nota_relacao_nome(nome, usuario) -> int:
    """De 0 a 100: quão parecido o @ é com o nome do negócio (a mesma
    comparação de nome usada na nota de confiança da busca)."""
    return round(100 * semelhanca(nome, usuario)) if _palavras(nome) else 0


def avaliar_candidatos_site(candidatos: dict, lead: dict, rejeitados=()) -> dict:
    """
    Decide entre os Instagrams encontrados no site:
        - descarta rejeitados, contas de plataforma e links de crédito;
        - aceita o melhor só se a relação com o nome for >= SITE_NOTA_ACEITE
          e não houver outro candidato com nota parecida;
        - senão, o melhor vira sugestão (ou nada, se forem vários perfis
          sem relação nenhuma com o nome).
    Devolve {"resultado": "encontrado"|"sugerido"|"nada", "usuario", "nota",
             "motivo", "ignorados": [(usuario, motivo), ...]}.
    """
    rejeitados = lista_rejeitados(list(rejeitados))
    nome = lead.get("nome") or ""
    validos, ignorados = [], []
    for usuario, info in candidatos.items():
        if usuario in rejeitados:
            ignorados.append((usuario, "rejeitado"))
        elif conta_nunca_do_lead(usuario):
            ignorados.append((usuario, "plataforma"))
        elif info.get("credito"):
            ignorados.append((usuario, "crédito"))
        else:
            validos.append({
                "usuario": usuario,
                "nota": nota_relacao_nome(nome, usuario),
                "citacoes": info.get("citacoes", 1),
            })
    decisao = {"resultado": "nada", "usuario": None, "nota": None, "motivo": "", "ignorados": ignorados}
    if not validos:
        return decisao
    validos.sort(key=lambda c: (c["nota"], c["citacoes"]), reverse=True)
    melhor = validos[0]
    segundo = validos[1] if len(validos) > 1 else None
    parecidos = segundo is not None and melhor["nota"] - segundo["nota"] < DIFERENCA_MINIMA_ENTRE_CANDIDATOS
    decisao.update(usuario=melhor["usuario"], nota=melhor["nota"])

    if melhor["nota"] >= SITE_NOTA_ACEITE and not parecidos:
        decisao["resultado"] = "encontrado"
    elif segundo is not None and melhor["nota"] < SITE_NOTA_MINIMA_SUGESTAO:
        decisao.update(usuario=None, nota=None, motivo=f"{len(validos)} perfis sem relação com o nome")
    else:
        decisao["resultado"] = "sugerido"
        decisao["motivo"] = (
            f"candidatos parecidos (@{segundo['usuario']} {segundo['nota']})" if parecidos
            else "pouca relação com o nome"
        )
    return decisao


def e_pagina_de_plataforma(url) -> bool:
    """True se o "site" for uma página de iFood, Doctoralia, Booksy..."""
    host = _host(str(url or ""))
    return any(host == d or host.endswith("." + d) for d in DOMINIOS_PLATAFORMAS)


def links_de_agregadores(pagina: str | None) -> list[str]:
    """Links de linktr.ee / linkin.bio / beacons.ai / bio.link citados na página."""
    if not pagina:
        return []
    texto = html.unescape(pagina.replace("\\/", "/"))
    vistos: list[str] = []
    for m in PADRAO_AGREGADOR_NA_PAGINA.finditer(texto):
        link = m.group(0).rstrip(".")
        if link.startswith("//"):
            link = "https:" + link
        if e_agregador(link) and link not in vistos:
            vistos.append(link)
    return vistos


def links_paginas_internas(pagina: str | None, endereco_base: str) -> list[str]:
    """
    Links do próprio site que parecem páginas de contato/sobre (até
    MAX_PAGINAS_EXTRAS), na ordem em que aparecem na página.
    """
    if not pagina:
        return []
    host_base = _host(endereco_base)
    base_sem_fragmento = urldefrag(endereco_base)[0].rstrip("/")
    escolhidos: list[str] = []
    for m in PADRAO_HREF.finditer(pagina):
        href = html.unescape(m.group(1)).strip()
        if not href or href.startswith(("#", "mailto:", "tel:", "javascript:", "whatsapp:")):
            continue
        endereco = urldefrag(urljoin(endereco_base, href))[0]
        if not endereco.lower().startswith(("http://", "https://")):
            continue
        if _host(endereco) != host_base or endereco.rstrip("/") == base_sem_fragmento:
            continue
        caminho = _sem_acento(unquote(urlparse(endereco).path))
        if caminho.endswith(EXTENSOES_QUE_NAO_SAO_PAGINAS):
            continue
        if not any(palavra in caminho for palavra in PALAVRAS_PAGINAS_INTERNAS):
            continue
        if endereco not in escolhidos:
            escolhidos.append(endereco)
        if len(escolhidos) >= MAX_PAGINAS_EXTRAS:
            break
    return escolhidos


def procurar_no_site(url: str, rejeitados=(), lead: dict | None = None) -> dict:
    """
    Procura o Instagram no site do lead, juntando os candidatos de:
        1. página inicial;
        2. agregadores (linktr.ee...) citados na página inicial;
        3. até 3 páginas internas (contato, sobre...) - não em páginas de plataforma;
        4. agregadores citados nas páginas internas.
    Para assim que um candidato for aceito (veja avaliar_candidatos_site).
    Se o próprio "site" já for um agregador, abre só ele.
    Erro em uma página não interrompe as outras.

    Devolve a decisão de avaliar_candidatos_site mais
    {"paginas": int, "onde": str, "abriu": bool}.
    """
    lead = lead or {}
    nome = lead.get("nome") or ""
    juntos: dict[str, dict] = {}
    onde_achou: dict[str, str] = {}
    estado = {"paginas": 0, "abriu": False}
    agregadores: list[str] = []
    abertos: set[str] = set()

    def abrir(link: str, onde: str) -> tuple[str | None, str]:
        pagina, endereco = baixar_pagina_com_endereco(link)
        estado["paginas"] += 1
        if pagina is not None:
            estado["abriu"] = True
            for usuario, info in candidatos_na_pagina(pagina, nome).items():
                junto = juntos.setdefault(usuario, {"citacoes": 0, "credito": False})
                junto["citacoes"] += info["citacoes"]
                junto["credito"] = junto["credito"] or info["credito"]
                onde_achou.setdefault(usuario, onde)
        return pagina, endereco

    def decidir() -> dict:
        decisao = avaliar_candidatos_site(juntos, lead, rejeitados)
        decisao.update(
            paginas=estado["paginas"], abriu=estado["abriu"],
            onde=onde_achou.get(decisao["usuario"], "") if decisao["usuario"] else "",
        )
        return decisao

    def abrir_agregadores(limite_total: int) -> dict | None:
        for link in agregadores:
            if link in abertos or len(abertos) >= limite_total:
                continue
            abertos.add(link)
            abrir(link, _host(link))
            decisao = decidir()
            if decisao["resultado"] == "encontrado":
                return decisao
        return None

    if e_agregador(url):
        agregadores.append(url)
        return abrir_agregadores(1) or decidir()

    inicial, endereco_final = abrir(url, "página inicial")
    if inicial is None:
        return decidir()
    decisao = decidir()
    if decisao["resultado"] == "encontrado":
        return decisao

    agregadores.extend(links_de_agregadores(inicial))
    achado = abrir_agregadores(MAX_AGREGADORES)
    if achado:
        return achado

    if not e_pagina_de_plataforma(endereco_final) and not e_pagina_de_plataforma(url):
        for interna in links_paginas_internas(inicial, endereco_final):
            pagina, _ = abrir(interna, urlparse(interna).path or "/")
            decisao = decidir()
            if decisao["resultado"] == "encontrado":
                return decisao
            for link in links_de_agregadores(pagina):
                if link not in agregadores:
                    agregadores.append(link)
        achado = abrir_agregadores(MAX_AGREGADORES)
        if achado:
            return achado

    return decidir()


# ---------------------------------------------------------------------
# Fonte 3 - Brave Search API
# ---------------------------------------------------------------------

def _chave_brave() -> str:
    """
    Lê a chave do .env NA HORA (assim, depois de colar a chave, basta
    recarregar a página, sem reiniciar o sistema). Nunca é impressa.
    """
    try:
        do_arquivo = dotenv_values(database.PASTA_PROJETO / ".env").get("BRAVE_SEARCH_API_KEY")
    except OSError:
        do_arquivo = None
    return (do_arquivo or os.getenv("BRAVE_SEARCH_API_KEY") or "").strip()


def brave_configurada() -> bool:
    """True se a chave BRAVE_SEARCH_API_KEY estiver preenchida no .env."""
    return bool(_chave_brave())


class ControleBrave:
    """
    Controla as consultas à Brave de UMA rodada (uma busca de leads, um
    reprocessamento ou um "buscar de novo"), mesmo com vários leads em
    paralelo:
        - limite de consultas (LIMITE_CONSULTAS_BRAVE);
        - pausa mínima entre duas consultas (PAUSA_ENTRE_CONSULTAS);
        - se a cota acabar ou der erro grave, a etapa da Brave para para
          todos os leads (o resto da cascata continua).
    """

    def __init__(self, limite: int | None = None, chave: str | None = None):
        self.limite = LIMITE_CONSULTAS_BRAVE if limite is None else limite
        self._chave = _chave_brave() if chave is None else chave
        self.usadas = 0
        self.limite_atingido = False
        self.erro: str | None = None       # mensagem em português (nunca a chave)
        self._trava_contagem = threading.Lock()
        self._trava_ritmo = threading.Lock()
        self._ultima = 0.0

    @property
    def configurada(self) -> bool:
        return bool(self._chave)

    @property
    def parada(self) -> bool:
        return self.erro is not None

    def reservar(self) -> bool:
        """Reserva 1 consulta. False se o limite foi atingido ou a Brave parou."""
        with self._trava_contagem:
            if self.erro is not None:
                return False
            if self.usadas >= self.limite:
                self.limite_atingido = True
                return False
            self.usadas += 1
            return True

    def parar(self, mensagem: str) -> None:
        with self._trava_contagem:
            if self.erro is None:
                self.erro = mensagem

    def consultar(self, consulta: str) -> list[dict] | None:
        """
        Faz a consulta respeitando a pausa entre consultas (todas as threads
        esperam na mesma fila). Devolve None, sem chamar a Brave, se na vez
        deste lead o limite já tiver sido atingido ou a Brave tiver parado.
        """
        with self._trava_ritmo:
            if not self.reservar():
                return None
            espera = self._ultima + PAUSA_ENTRE_CONSULTAS - time.monotonic()
            if espera > 0:
                time.sleep(espera)
            try:
                return _consultar_brave(consulta, self._chave)
            finally:
                self._ultima = time.monotonic()


def _traduzir_erro_brave(resposta: requests.Response) -> ErroBrave:
    try:
        erro = resposta.json().get("error") or {}
    except ValueError:
        erro = {}
    codigo = str(erro.get("code") or "").upper()
    detalhe = str(erro.get("detail") or "")
    status = resposta.status_code

    if "TOKEN" in codigo or "SUBSCRIPTION" in codigo or status in (401, 403):
        return ErroBrave(
            "Chave da Brave inválida. Confira a BRAVE_SEARCH_API_KEY no arquivo "
            ".env (sem espaços e sem aspas).",
            interromper=True,
        )
    if status in (402, 429) or "QUOTA" in codigo or "RATE" in codigo:
        return ErroBrave(
            "A cota da Brave Search acabou (ou o limite de consultas foi "
            "atingido). Espere a cota renovar ou aumente o plano no painel "
            "da Brave.",
            interromper=True,
        )
    if status >= 500:
        return ErroBrave(
            "A Brave Search está instável no momento. Tente de novo mais tarde.",
            interromper=True,
        )
    return ErroBrave(
        f"Erro na busca da Brave (código {status}). Detalhe: {detalhe or codigo or 'sem detalhes'}",
        interromper=True,
    )


def _consultar_brave(consulta: str, chave: str) -> list[dict]:
    """Faz UMA consulta à Brave e devolve a lista de resultados da web."""
    if not chave:
        raise ErroBrave(MENSAGEM_SEM_CHAVE_BRAVE + " (BRAVE_SEARCH_API_KEY).", interromper=True)
    cabecalhos = {
        "Accept": "application/json",
        "Accept-Encoding": "gzip",
        "X-Subscription-Token": chave,
    }
    parametros = {"q": consulta, "count": 20, "country": "BR"}

    for tentativa in range(2):
        try:
            resposta = requests.get(
                URL_BRAVE, headers=cabecalhos, params=parametros, timeout=TEMPO_LIMITE_BRAVE
            )
        except requests.exceptions.Timeout:
            raise ErroBrave(
                "A Brave demorou demais para responder. Verifique sua internet e tente de novo.",
                interromper=True,
            ) from None
        except requests.exceptions.ConnectionError:
            raise ErroBrave(
                "Sem conexão com a internet (ou a Brave está fora do ar). "
                "Verifique sua conexão e tente de novo.",
                interromper=True,
            ) from None
        except requests.exceptions.RequestException as erro:
            raise ErroBrave(
                f"Falha ao falar com a Brave ({type(erro).__name__}).", interromper=True
            ) from None

        # Limite de 1 consulta por segundo: espera um pouco e tenta 1 vez
        if resposta.status_code == 429 and tentativa == 0:
            try:
                codigo = str((resposta.json().get("error") or {}).get("code") or "").upper()
            except ValueError:
                codigo = ""
            if "QUOTA" not in codigo:
                time.sleep(1.5)
                continue
        if not resposta.ok:
            raise _traduzir_erro_brave(resposta)
        try:
            return ((resposta.json().get("web") or {}).get("results")) or []
        except ValueError:
            raise ErroBrave("A Brave devolveu uma resposta inesperada.") from None
    return []


# --- Texto: acentos, palavras, nome curto ------------------------------

def _sem_acento(texto) -> str:
    texto = unicodedata.normalize("NFKD", str(texto or ""))
    return "".join(c for c in texto if not unicodedata.combining(c)).lower()


def _espacado(texto) -> str:
    """'Café São-Jorge!' -> ' cafe sao jorge ' (para procurar palavras inteiras)."""
    return " " + " ".join(re.sub(r"[^a-z0-9]+", " ", _sem_acento(texto)).split()) + " "


def _palavras(texto) -> list[str]:
    """'Barbearia do João Ltda.' -> ['barbearia', 'joao']."""
    palavras = re.sub(r"[^a-z0-9]+", " ", _sem_acento(texto)).split()
    return [p for p in palavras if p not in PALAVRAS_IGNORADAS]


def _nucleo(texto) -> list[str]:
    """'Barbearia do João Ltda.' -> ['joao'] (sem palavras genéricas)."""
    return [p for p in _palavras(texto) if p not in PALAVRAS_GENERICAS]


def _compacto(texto) -> str:
    """'Barbearia do João' -> 'barbeariadojoao' (só letras e números)."""
    return re.sub(r"[^a-z0-9]+", "", _sem_acento(texto))


def remover_palavras_genericas(nome) -> str:
    """
    Tira do nome as palavras genéricas (barbearia, clínica, studio, ltda,
    de, da...), mantendo as outras como foram escritas.
        'Barbearia do João Ltda.' -> 'João'
        'Clínica Sorriso Feliz'   -> 'Sorriso Feliz'
    """
    sobra = []
    for pedaco in str(nome or "").split():
        chave = re.sub(r"[^a-z0-9]", "", _sem_acento(pedaco))
        if not chave or chave in PALAVRAS_GENERICAS:
            continue
        sobra.append(pedaco.strip(".,;:!?()[]{}\"'|/&-–—"))
    return " ".join(p for p in sobra if p)


def _limpar_consulta(texto) -> str:
    return " ".join(str(texto or "").replace('"', " ").split())


def montar_consultas(nome, cidade, nicho="") -> list[tuple[str, str]]:
    """
    As consultas da Brave para um lead, na ordem, sem repetidas.
    Devolve [(rótulo, consulta), ...].
    """
    valores = {
        "nome": _limpar_consulta(nome),
        "cidade": _limpar_consulta(cidade),
        "nicho": _limpar_consulta(nicho),
        "nome_curto": _limpar_consulta(remover_palavras_genericas(nome)),
    }
    if not valores["nome"]:
        return []
    consultas, vistas = [], set()
    for rotulo, modelo in CONSULTAS_BRAVE:
        if "{nome_curto}" in modelo and not valores["nome_curto"]:
            continue
        if "{nicho}" in modelo and not valores["nicho"]:
            continue
        consulta = " ".join(modelo.format(**valores).split())
        chave = _sem_acento(consulta)
        if chave in vistas:
            continue
        vistas.add(chave)
        consultas.append((rotulo, consulta))
    return consultas


# --- Nota de confiança -------------------------------------------------

def _nome_no_titulo(titulo) -> str:
    """'Barbearia X (@barbeariax) • Fotos e vídeos do Instagram' -> 'Barbearia X'."""
    return re.split(
        r"\s*(?:\(@|•|\||·| - Instagram|on Instagram|no Instagram)", str(titulo or "")
    )[0]


def _limpar_html(texto) -> str:
    """Tira as marcações (<strong>...) que a Brave coloca na descrição."""
    return html.unescape(re.sub(r"<[^>]+>", " ", str(texto or "")))


def _ratio(a: str, b: str) -> float:
    return SequenceMatcher(None, a, b).ratio() if a and b else 0.0


def parte_distintiva(nome) -> str:
    """'Barbearia do João Ltda.' -> 'joao' (o nome sem palavras genéricas, junto)."""
    return "".join(_nucleo(nome))


def nome_generico(nome) -> bool:
    """
    True se, sem as palavras genéricas, o nome fica vazio ou com menos de
    TAMANHO_MINIMO_PARTE_DISTINTIVA letras (ex: 'Barbearia Central',
    'Pizzaria Top', 'Studio'). Esses nunca são aceitos sozinhos pela busca.
    """
    return len(parte_distintiva(nome)) < TAMANHO_MINIMO_PARTE_DISTINTIVA


nome_fraco = nome_generico  # nome antigo, mantido por compatibilidade


def parte_distintiva_no_arroba(nome, usuario) -> bool:
    """True se o @ contém a parte distintiva do nome (com 4 letras ou mais)."""
    parte = parte_distintiva(nome)
    return len(parte) >= TAMANHO_MINIMO_PARTE_DISTINTIVA and parte in _compacto(usuario)


def semelhanca(nome, alvo) -> float:
    """
    De 0 a 1: quão parecido o nome do negócio é com `alvo` (um @ ou o
    nome no título). Ignora acentos, maiúsculas e palavras de ligação.
    """
    palavras = _palavras(nome)
    alvo_c = _compacto(alvo)
    if not palavras or not alvo_c:
        return 0.0
    nucleo = [p for p in palavras if p not in PALAVRAS_GENERICAS]
    nome_junto = "".join(palavras)        # sem "de/da/do"
    nome_completo = _compacto(nome)       # com "de/da/do"
    nucleo_junto = "".join(nucleo)

    notas = [_ratio(nome_junto, alvo_c), _ratio(nome_completo, alvo_c), _ratio(nucleo_junto, alvo_c)]
    # O nome inteiro aparece dentro do alvo (ex: @barbeariadojoao_cwb)
    if any(len(n) >= 5 and n in alvo_c for n in (nome_junto, nome_completo)):
        notas.append(1.0)
    # O núcleo (sem palavras genéricas) aparece dentro do alvo
    # (ex: @sorrisofeliz para "Clínica Sorriso Feliz"). Com uma palavra
    # só, vale menos: "joao" aparece em muitos perfis.
    if len(nucleo_junto) >= 4 and nucleo_junto in alvo_c:
        if len(nucleo) >= 2:
            notas.append(0.95)
        else:
            notas.append(0.7 if len(nucleo_junto) >= 6 else 0.5)
    # O alvo é um pedaço grande do nome (@ abreviado)
    if len(alvo_c) >= 6 and (alvo_c in nome_junto or alvo_c in nome_completo):
        notas.append(0.85)
    # Quantas palavras importantes do nome aparecem no alvo
    base = nucleo or palavras
    importantes = [p for p in base if len(p) >= 3] or base
    cobertura = sum(p in alvo_c for p in importantes) / len(importantes)
    notas.append(cobertura * (0.9 if len(importantes) >= 2 else 0.5))
    nota = min(1.0, max(notas))

    # A parte que identifica o negócio (o núcleo) precisa aparecer no alvo.
    # Sem isso, "Barbearia do João" x @barbeariacuritiba só combinaria pela
    # palavra genérica "barbearia".
    if nucleo and _ratio(nucleo_junto, alvo_c) < 0.6:
        distintivas = [p for p in nucleo if len(p) >= 3] or nucleo
        if not any(p in alvo_c for p in distintivas):
            nota = min(nota, SEMELHANCA_SEM_NUCLEO)
    return nota


def _presenca_na_descricao(nome, descricao) -> float:
    """De 0 a 1: o nome (ou as palavras dele) aparece na descrição?"""
    if not descricao:
        return 0.0
    if len(_compacto(nome)) >= 6 and _compacto(nome) in _compacto(descricao):
        return 1.0
    base = _nucleo(nome) or _palavras(nome)
    importantes = [p for p in base if len(p) >= 3] or base
    if not importantes:
        return 0.0
    texto = _espacado(descricao)
    cobertura = sum(f" {p} " in texto for p in importantes) / len(importantes)
    return cobertura * (1.0 if len(importantes) >= 2 else 0.6)


def _formas_da_cidade(cidade) -> list[str]:
    """'São Paulo' -> ['sao paulo', 'saopaulo', 'sampa'] (como aparece em textos e hashtags)."""
    nome = _espacado(cidade).strip()
    if not nome:
        return []
    formas = [nome]
    if " " in nome:
        formas.append(nome.replace(" ", ""))
    formas.extend(APELIDOS_CIDADES.get(nome, ()))
    return formas


def _cidade_aparece(cidade, texto_espacado: str) -> bool:
    """A cidade (ou o apelido dela, ex: 'cwb') aparece como palavra no texto?"""
    return any(f" {forma} " in texto_espacado for forma in _formas_da_cidade(cidade))


def outra_cidade(lead: dict, usuario, titulo="", descricao="") -> str | None:
    """
    Se o perfil mostra OUTRA cidade e não a do lead, devolve qual (ex:
    'sao paulo' ou 'SP'). Senão, None. Olha:
        - cidades de CIDADES_CONHECIDAS no título/descrição;
        - "Cidade - UF", "Cidade/UF" ou "Cidade, UF" com UF diferente da do lead;
        - @ terminando em UF diferente (ex: @barbeariadojoao_sp).
    Cidades que fazem parte do nome do negócio não contam.
    """
    texto = f"{_limpar_html(titulo)} {_limpar_html(descricao)}"
    espacado = _espacado(texto)
    cidade_lead = _espacado(lead.get("cidade")).strip()
    if cidade_lead and _cidade_aparece(cidade_lead, espacado):
        return None  # a cidade do lead aparece: não é "outra cidade"

    nome_espacado = _espacado(lead.get("nome"))
    for cidade in CIDADES_CONHECIDAS:
        if cidade == cidade_lead or f" {cidade} " in nome_espacado:
            continue
        if _cidade_aparece(cidade, espacado):
            return cidade

    uf_lead = _texto(lead.get("uf")).strip().upper()
    if uf_lead:
        siglas = "|".join(SIGLAS_UF)
        for m in re.finditer(rf"(?:\s[-–]\s*|/\s*|,\s+|\(\s*)({siglas})(?![A-Za-zÀ-ÿ])", texto):
            if m.group(1) != uf_lead:
                return m.group(1)
        sufixo = re.search(rf"[._]({siglas.lower()})$", _texto(usuario).lower())
        if sufixo and sufixo.group(1).upper() != uf_lead:
            return sufixo.group(1).upper()
    return None


def _nicho_aparece(nicho, texto_compacto: str) -> bool:
    """
    Alguma palavra do nicho aparece? Compara pela "raiz" (sem as 2 últimas
    letras nas palavras grandes), para 'psicólogo' achar 'psicóloga'.
    """
    for palavra in _palavras(nicho):
        if len(palavra) < 4:
            continue
        raiz = palavra[:-2] if len(palavra) >= 6 else palavra
        if raiz in texto_compacto:
            return True
    return False


def nota_confianca(nome, usuario, titulo="", descricao="", cidade="", nicho="") -> int:
    """
    Nota de 0 a 100: quão provável é que o perfil @usuario seja do negócio.

        nome x @               até PESO_ARROBA    (35)
        nome x título          até PESO_TITULO    (25)
        nome na descrição      até PESO_DESCRICAO (10)
        cidade no título/desc. +BONUS_CIDADE      (20)
        nicho no título/desc.  +BONUS_NICHO       (10)

    Tudo comparado sem acentos e em minúsculas. Nomes genéricos (veja
    nome_generico) ficam limitados a TETO_NOME_FRACO.
    """
    if not _palavras(nome) or not usuario:
        return 0
    descricao = _limpar_html(descricao)
    titulo = _limpar_html(titulo)

    sim_arroba = semelhanca(nome, usuario)
    sim_titulo = semelhanca(nome, _nome_no_titulo(titulo))
    sim_descricao = _presenca_na_descricao(nome, descricao)

    nota = PESO_ARROBA * sim_arroba + PESO_TITULO * sim_titulo + PESO_DESCRICAO * sim_descricao
    if max(sim_arroba, sim_titulo) >= SEMELHANCA_MINIMA_PARA_BONUS:
        contexto = f"{titulo} {descricao}"
        if _cidade_aparece(cidade, _espacado(contexto)):
            nota += BONUS_CIDADE
        if _nicho_aparece(nicho, _compacto(contexto)):
            nota += BONUS_NICHO

    nota = max(0, min(100, round(nota)))
    if nome_generico(nome):
        nota = min(nota, TETO_NOME_FRACO)
    return nota


def avaliar_resultados_brave(resultados: list[dict], lead: dict, ignorar=()) -> dict:
    """
    Decide entre os perfis que a Brave devolveu, com as regras rígidas:
        - ignora rejeitados e contas de plataforma (CONTAS_NUNCA_DO_LEAD);
        - descarta perfis que mostram OUTRA cidade;
        - aceite automático só com nota >= CONFIANCA_ALTA E (cidade no
          título/descrição OU parte distintiva do nome no @);
        - nome genérico: nunca aceita, só sugere;
        - dois melhores com notas próximas (< DIFERENCA_MINIMA_ENTRE_CANDIDATOS): sugere;
        - nota de CONFIANCA_MEDIA para cima (sem aceite): sugere; abaixo: descarta.
    Devolve {"resultado": "encontrado"|"sugerido"|"baixa"|"outra_cidade"|"nada",
             "usuario", "confianca", "motivo", "cidade"}.
    """
    ignorar = lista_rejeitados(list(ignorar))
    nome = lead.get("nome") or ""
    por_usuario: dict[str, dict] = {}
    for resultado in resultados or []:
        if not isinstance(resultado, dict):
            continue
        usuario = extrair_usuario(resultado.get("url"))
        if not usuario or usuario in ignorar or conta_nunca_do_lead(usuario):
            continue
        titulo = resultado.get("title") or ""
        descricao = resultado.get("description") or ""
        extras = resultado.get("extra_snippets")
        if isinstance(extras, list):
            descricao = " ".join([descricao, *[str(e) for e in extras]])
        candidato = {
            "usuario": usuario,
            "confianca": nota_confianca(nome, usuario, titulo, descricao, lead.get("cidade"), lead.get("nicho")),
            "outra_cidade": outra_cidade(lead, usuario, titulo, descricao),
            "cidade_aparece": _cidade_aparece(lead.get("cidade"), _espacado(f"{_limpar_html(titulo)} {_limpar_html(descricao)}")),
        }
        atual = por_usuario.get(usuario)
        if atual is None or candidato["confianca"] > atual["confianca"]:
            por_usuario[usuario] = candidato

    decisao = {"resultado": "nada", "usuario": None, "confianca": None, "motivo": "", "cidade": None}
    if not por_usuario:
        return decisao
    validos = sorted(
        (c for c in por_usuario.values() if not c["outra_cidade"]),
        key=lambda c: c["confianca"], reverse=True,
    )
    if not validos:
        descartado = max(por_usuario.values(), key=lambda c: c["confianca"])
        decisao.update(
            resultado="outra_cidade", usuario=descartado["usuario"],
            confianca=descartado["confianca"], cidade=descartado["outra_cidade"],
        )
        return decisao

    melhor = validos[0]
    segundo = validos[1] if len(validos) > 1 else None
    decisao.update(usuario=melhor["usuario"], confianca=melhor["confianca"])
    if melhor["confianca"] < CONFIANCA_MEDIA:
        decisao["resultado"] = "baixa"
        return decisao

    motivo = ""
    if nome_generico(nome):
        motivo = "nome genérico"
    elif segundo is not None and melhor["confianca"] - segundo["confianca"] < DIFERENCA_MINIMA_ENTRE_CANDIDATOS:
        motivo = f"candidatos parecidos (@{segundo['usuario']} {segundo['confianca']})"
    elif melhor["confianca"] < CONFIANCA_ALTA:
        motivo = "confiança média"
    elif not (melhor["cidade_aparece"] or parte_distintiva_no_arroba(nome, melhor["usuario"])):
        motivo = "sem a cidade e sem o nome no @"
    decisao["resultado"] = "sugerido" if motivo else "encontrado"
    decisao["motivo"] = motivo
    return decisao


# ---------------------------------------------------------------------
# A cascata
# ---------------------------------------------------------------------

@dataclass
class ResultadoCascata:
    """O que a cascata achou para UM lead (ainda sem gravar nada)."""

    usuario: str | None = None       # @ aceito automaticamente
    origem: str | None = None        # google, site ou busca
    sugestao: str | None = None      # @ provável, mas não certo (você confirma)
    confianca: int | None = None     # nota do @ aceito (ou da sugestão)
    pendente: bool = False           # a busca na Brave não pôde rodar até o fim
    tentativas: list[dict] = field(default_factory=list)


def rodar_cascata(lead: dict, controle: ControleBrave | None = None) -> ResultadoCascata:
    """
    Passa UM lead pelas fontes, em ordem, parando na primeira que ACEITAR.
    Se o site só achar uma sugestão, a busca ainda é tentada (pode achar o
    perfil com confiança alta); se não, a sugestão do site é mantida.
    `lead` precisa de: nome, website, cidade, nicho, instagram_rejeitados.
    Não grava nada (veja mudancas_da_cascata). Nunca levanta erro.
    """
    res = ResultadoCascata()
    rejeitados = lista_rejeitados(lead.get("instagram_rejeitados"))
    website = _texto(lead.get("website")).strip()

    # 1. Google
    usuario = instagram_do_google(website)
    if usuario and usuario not in rejeitados:
        res.usuario, res.origem = usuario, ORIGEM_GOOGLE
        res.tentativas.append({"fonte": "google", "resultado": "encontrado", "usuario": usuario})
        return res
    if usuario:
        res.tentativas.append({"fonte": "google", "resultado": "rejeitado", "usuario": usuario})
    else:
        res.tentativas.append({"fonte": "google", "resultado": "nada"})

    # 2. Site
    if e_site_de_verdade(website) or e_agregador(website):
        try:
            achado = procurar_no_site(website, rejeitados, lead)
        except Exception:  # noqa: BLE001 - um site com problema não para a cascata
            achado = {"resultado": "nada", "usuario": None, "nota": None, "motivo": "",
                      "ignorados": [], "paginas": 0, "onde": "", "abriu": False}
        tentativa = {"fonte": "site", "paginas": achado["paginas"]}
        if achado.get("ignorados"):
            tentativa["ignorados"] = [f"@{u} ({motivo})" for u, motivo in achado["ignorados"]]
        if achado["resultado"] == "encontrado":
            res.usuario, res.origem, res.confianca = achado["usuario"], ORIGEM_SITE, achado["nota"]
            tentativa.update(resultado="encontrado", usuario=achado["usuario"],
                             confianca=achado["nota"], onde=achado["onde"])
            res.tentativas.append(tentativa)
            return res
        if achado["resultado"] == "sugerido":
            res.sugestao, res.confianca = achado["usuario"], achado["nota"]
            tentativa.update(resultado="sugerido", usuario=achado["usuario"], confianca=achado["nota"],
                             onde=achado["onde"], motivo=achado["motivo"])
        else:
            tentativa["resultado"] = "nada" if achado["abriu"] else "nao_abriu"
            if achado.get("motivo"):
                tentativa["motivo"] = achado["motivo"]
        res.tentativas.append(tentativa)
    else:
        res.tentativas.append({"fonte": "site", "resultado": "sem_site"})

    # 3. Busca na Brave
    _etapa_brave(lead, rejeitados, controle, res)
    return res


def _etapa_brave(lead: dict, rejeitados: set, controle: ControleBrave | None, res: ResultadoCascata) -> None:
    consultas = montar_consultas(lead.get("nome"), lead.get("cidade"), lead.get("nicho"))
    if not consultas:
        res.tentativas.append({"fonte": "busca", "resultado": "sem_nome"})
        return
    if controle is None or not controle.configurada:
        res.pendente = True
        res.tentativas.append({"fonte": "busca", "resultado": "sem_chave"})
        return

    for rotulo, consulta in consultas:
        tentativa = {"fonte": "busca", "rotulo": rotulo, "consulta": consulta}
        try:
            resultados = controle.consultar(consulta)
        except ErroBrave as erro:
            controle.parar(str(erro))
            res.pendente = True
            tentativa.update(resultado="erro", mensagem=str(erro))
            res.tentativas.append(tentativa)
            return
        except Exception as erro:  # noqa: BLE001
            mensagem = f"Falha inesperada na busca da Brave ({type(erro).__name__})."
            controle.parar(mensagem)
            res.pendente = True
            tentativa.update(resultado="erro", mensagem=mensagem)
            res.tentativas.append(tentativa)
            return

        if resultados is None:  # limite atingido ou Brave parada: fica pendente
            res.pendente = True
            if controle.parada:
                res.tentativas.append({"fonte": "busca", "resultado": "interrompida", "mensagem": controle.erro})
            else:
                res.tentativas.append({"fonte": "busca", "resultado": "limite"})
            return

        decisao = avaliar_resultados_brave(resultados, lead, rejeitados)
        tentativa["resultado"] = decisao["resultado"]
        if decisao["usuario"]:
            tentativa.update(usuario=decisao["usuario"], confianca=decisao["confianca"])
        if decisao["motivo"]:
            tentativa["motivo"] = decisao["motivo"]
        if decisao["cidade"]:
            tentativa["cidade"] = decisao["cidade"]
        res.tentativas.append(tentativa)

        if decisao["resultado"] == "encontrado":
            res.usuario, res.origem, res.confianca = decisao["usuario"], ORIGEM_BUSCA, decisao["confianca"]
            return
        if decisao["resultado"] == "sugerido":
            if res.sugestao is None:  # a sugestão do site (se houver) tem preferência
                res.sugestao, res.confianca = decisao["usuario"], decisao["confianca"]
            return


def mudancas_da_cascata(atual: dict, res: ResultadoCascata, agora: datetime | None = None) -> dict:
    """
    Transforma o resultado da cascata nas mudanças a gravar no lead `atual`,
    respeitando a prioridade, o "confirmado" e a lista de rejeitados.
    """
    mudancas: dict = {}
    if res.usuario and res.origem:
        mudancas.update(decidir_instagram(atual, res.usuario, res.origem) or {})

    rejeitados = lista_rejeitados(atual.get("instagram_rejeitados"))
    usuario_final = normalizar_usuario(mudancas.get("instagram", atual.get("instagram")))
    sugestao = normalizar_usuario(res.sugestao)
    if sugestao and sugestao not in rejeitados and sugestao != usuario_final:
        mudancas["instagram_sugerido"] = sugestao
    sugestao_final = normalizar_usuario(
        mudancas["instagram_sugerido"] if "instagram_sugerido" in mudancas
        else atual.get("instagram_sugerido")
    )

    if usuario_final:
        status = STATUS_ENCONTRADO
    elif sugestao_final:
        status = STATUS_SUGERIDO
    elif res.pendente:
        status = STATUS_PENDENTE
    else:
        status = STATUS_NAO_ENCONTRADO

    # A confiança acompanha o @ que veio do site/busca (aceito ou sugerido)
    if mudancas.get("instagram_origem") in (ORIGEM_SITE, ORIGEM_BUSCA) or "instagram_sugerido" in mudancas:
        mudancas["instagram_confianca"] = res.confianca
    elif "instagram_origem" in mudancas:
        mudancas["instagram_confianca"] = None

    mudancas["instagram_status"] = status
    mudancas["instagram_tentativas"] = res.tentativas
    mudancas["instagram_buscado_em"] = (agora or datetime.now(timezone.utc)).isoformat()
    return mudancas


def processar_varios(
    leads: list[dict],
    controle: ControleBrave,
    ao_progredir=None,
    ao_concluir=None,
) -> list[ResultadoCascata]:
    """
    Roda a cascata para vários leads, até MAX_LEADS_EM_PARALELO ao mesmo tempo.
        ao_progredir(feitos, total)   - chamado a cada lead terminado
        ao_concluir(indice, resultado) - idem, para gravar o resultado
    Os dois são chamados na thread de quem chamou (seguro para a tela).
    """
    resultados: list[ResultadoCascata] = [ResultadoCascata() for _ in leads]
    if not leads:
        return resultados
    total = len(leads)

    def tarefa(lead):
        try:
            return rodar_cascata(lead, controle)
        except Exception:  # noqa: BLE001 - um lead com problema não para os outros
            return ResultadoCascata(pendente=True, tentativas=[{"fonte": "erro", "resultado": "erro"}])

    with ThreadPoolExecutor(max_workers=MAX_LEADS_EM_PARALELO) as executor:
        futuros = {executor.submit(tarefa, lead): i for i, lead in enumerate(leads)}
        for feitos, futuro in enumerate(as_completed(futuros), start=1):
            indice = futuros[futuro]
            resultados[indice] = futuro.result()
            if ao_concluir:
                ao_concluir(indice, resultados[indice])
            if ao_progredir:
                ao_progredir(feitos, total)
    return resultados


# ---------------------------------------------------------------------
# Gravando no banco (favoritos)
# ---------------------------------------------------------------------

def aplicar_no_banco(lead_id: int, res: ResultadoCascata) -> dict:
    """
    Grava o resultado da cascata em um favorito. Relê o lead do banco na
    hora, para nunca passar por cima de algo que você acabou de confirmar.
    Devolve o lead como ficou.
    """
    atual = database.buscar_por_id(lead_id)
    if not atual:
        raise LookupError("Esse lead não existe mais no banco.")
    mudancas = mudancas_da_cascata(atual, res)
    database.atualizar_instagram(lead_id, mudancas, atual)
    return {**atual, **mudancas}


def precisa_reprocessar(lead: dict, agora: datetime | None = None) -> bool:
    """
    True se o favorito entra no "Reprocessar Instagram": status "pendente"
    (ou nunca processado), ou "nao_encontrado" há mais de DIAS_PARA_REPROCESSAR dias.
    Quem já tem Instagram ou sugestão esperando você não entra.
    """
    if normalizar_usuario(lead.get("instagram")) or normalizar_usuario(lead.get("instagram_sugerido")):
        return False
    if _vazio(lead.get("nome")):
        return False
    if lead.get("instagram_status") != STATUS_NAO_ENCONTRADO:
        return True  # pendente, ou nunca passou pela cascata
    buscado_em = lead.get("instagram_buscado_em")
    if _vazio(buscado_em):
        return True
    if isinstance(buscado_em, str):
        try:
            buscado_em = datetime.fromisoformat(buscado_em.replace("Z", "+00:00"))
        except ValueError:
            return True
    agora = agora or datetime.now(timezone.utc)
    try:
        return agora - buscado_em >= timedelta(days=DIAS_PARA_REPROCESSAR)
    except TypeError:  # data sem fuso horário
        return True


def reprocessar_favoritos(leads: list[dict], ao_progredir=None) -> dict:
    """
    Roda a cascata para os favoritos informados (linhas do banco) e grava
    cada resultado assim que fica pronto. Devolve o resumo (veja resumir).
    """
    controle = ControleBrave()
    finais: list[dict | None] = [None] * len(leads)
    falhas = 0

    def gravar(indice, res):
        nonlocal falhas
        try:
            finais[indice] = aplicar_no_banco(int(leads[indice]["id"]), res)
        except Exception:  # noqa: BLE001 - um lead com problema não para os outros
            falhas += 1

    processar_varios(leads, controle, ao_progredir, gravar)
    resumo = resumir([f for f in finais if f], controle)
    resumo["falhas"] = falhas
    return resumo


def refazer_fonte_site(leads: list[dict], ao_progredir=None) -> dict:
    """
    Roda a cascata de novo, com as regras atuais, nos favoritos cujo
    Instagram veio do SITE. O @ antigo é tirado antes: se as regras novas
    não o aceitarem, ele some (ou volta como sugestão, se for candidato).
    """
    controle = ControleBrave()
    finais: list[dict | None] = [None] * len(leads)
    falhas = 0

    def gravar(indice, res):
        nonlocal falhas
        try:
            lead_id = int(leads[indice]["id"])
            atual = database.buscar_por_id(lead_id)
            if not atual or atual.get("instagram_origem") != ORIGEM_SITE:
                return  # mudou enquanto rodava (ex: você confirmou): não mexe
            base = {**atual, "instagram": None, "instagram_origem": None, "instagram_confianca": None}
            mudancas = mudancas_da_cascata(base, res)
            mudancas.setdefault("instagram", None)
            mudancas.setdefault("instagram_origem", None)
            database.atualizar_instagram(lead_id, mudancas, atual)
            finais[indice] = {**atual, **mudancas}
        except Exception:  # noqa: BLE001 - um lead com problema não para os outros
            falhas += 1

    entradas = [{**lead, "instagram": None, "instagram_origem": None} for lead in leads]
    processar_varios(entradas, controle, ao_progredir, gravar)
    resumo = resumir([f for f in finais if f], controle)
    resumo["falhas"] = falhas
    return resumo


def buscar_de_novo(lead_id: int) -> tuple[dict, ControleBrave]:
    """
    "Buscar Instagram de novo": cascata completa só para este lead,
    ignorando a data da última busca. Devolve (lead como ficou, controle).
    """
    atual = database.buscar_por_id(lead_id)
    if not atual:
        raise LookupError("Esse lead não existe mais no banco.")
    controle = ControleBrave()
    res = rodar_cascata(atual, controle)
    mudancas = mudancas_da_cascata(atual, res)
    database.atualizar_instagram(lead_id, mudancas, atual)
    return {**atual, **mudancas}, controle


# ---------------------------------------------------------------------
# Resumo e linha do tempo (textos para a tela)
# ---------------------------------------------------------------------

def resumir(leads: list[dict], controle: ControleBrave | None) -> dict:
    """Contagem por fonte/status dos leads depois da cascata."""
    por_origem = {ORIGEM_GOOGLE: 0, ORIGEM_SITE: 0, ORIGEM_BUSCA: 0, ORIGEM_CONFIRMADO: 0}
    encontrados = sugestoes = nao_encontrados = pendentes = 0
    for lead in leads:
        if normalizar_usuario(lead.get("instagram")):
            encontrados += 1
            origem = lead.get("instagram_origem")
            if origem in por_origem:
                por_origem[origem] += 1
        elif normalizar_usuario(lead.get("instagram_sugerido")):
            sugestoes += 1
        elif lead.get("instagram_status") == STATUS_PENDENTE:
            pendentes += 1
        else:
            nao_encontrados += 1
    return {
        "total": len(leads),
        "encontrados": encontrados,
        "por_origem": por_origem,
        "sugestoes": sugestoes,
        "nao_encontrados": nao_encontrados,
        "pendentes": pendentes,
        "consultas_brave": controle.usadas if controle else 0,
        "limite_brave": controle.limite if controle else LIMITE_CONSULTAS_BRAVE,
        "limite_atingido": bool(controle and controle.limite_atingido),
        "erro_brave": controle.erro if controle else None,
        "brave_configurada": bool(controle and controle.configurada),
    }


def texto_resumo(resumo: dict) -> str:
    """
    'Instagram: 14 de 20 — 4 Google, 5 site, 5 busca | 2 sugestões |
    4 não encontrados | 47 consultas Brave usadas'
    """
    if not resumo or not resumo.get("total"):
        return ""
    o = resumo["por_origem"]
    fontes = [f"{o[ORIGEM_GOOGLE]} Google", f"{o[ORIGEM_SITE]} site", f"{o[ORIGEM_BUSCA]} busca"]
    if o.get(ORIGEM_CONFIRMADO):
        fontes.append(f"{o[ORIGEM_CONFIRMADO]} confirmado")
    partes = [f"Instagram: {resumo['encontrados']} de {resumo['total']} — " + ", ".join(fontes)]
    partes.append(f"{resumo['sugestoes']} sugest{'ão' if resumo['sugestoes'] == 1 else 'ões'}")
    partes.append(f"{resumo['nao_encontrados']} não encontrado{'' if resumo['nao_encontrados'] == 1 else 's'}")
    if resumo.get("pendentes"):
        partes.append(f"{resumo['pendentes']} pendente{'' if resumo['pendentes'] == 1 else 's'}")
    usadas = resumo.get("consultas_brave", 0)
    partes.append(f"{usadas} consulta{'' if usadas == 1 else 's'} Brave usada{'' if usadas == 1 else 's'}")
    return " | ".join(partes)


def avisos_do_resumo(resumo: dict) -> list[str]:
    """Avisos em português sobre a etapa da Brave (limite, cota, erro, sem chave)."""
    avisos = []
    if not resumo:
        return avisos
    pendentes = resumo.get("pendentes", 0)
    if resumo.get("erro_brave"):
        avisos.append(
            f"A busca na Brave parou: {resumo['erro_brave']} Google e site continuaram "
            f"normalmente. {pendentes} lead(s) ficaram pendentes; use “Reprocessar "
            "Instagram” depois."
        )
    elif resumo.get("limite_atingido"):
        avisos.append(
            f"Limite de {resumo.get('limite_brave', LIMITE_CONSULTAS_BRAVE)} consultas à Brave "
            f"atingido nesta rodada: {pendentes} lead(s) ficaram pendentes. Use “Reprocessar "
            "Instagram” depois para continuar."
        )
    elif not resumo.get("brave_configurada") and pendentes:
        avisos.append(
            f"Busca na Brave desligada ({MENSAGEM_SEM_CHAVE_BRAVE}, BRAVE_SEARCH_API_KEY): "
            f"{pendentes} lead(s) ficaram pendentes."
        )
    return avisos


# Estado de cada etapa da linha do tempo (a tela mostra um ícone para cada um)
ESTADO_ACEITO = "aceito"
ESTADO_SUGESTAO = "sugestao"
ESTADO_PENDENTE = "pendente"
PALAVRA_ESTADO = {ESTADO_ACEITO: "aceito", ESTADO_SUGESTAO: "sugestão", ESTADO_PENDENTE: "pendente"}


def etapa_da_tentativa(t: dict) -> dict:
    """
    Uma etapa da linha do tempo, em partes:
        {"fonte": "google"|"site"|"busca"|None,
         "texto": "Busca 'nome + cidade': @fulano (confiança 88)",
         "estado": "aceito"|"sugestao"|"pendente"|None,
         "detalhe": " — motivo; ignorados: ..."}
    """
    fonte, resultado = t.get("fonte"), t.get("resultado")
    usuario = f"@{t['usuario']}" if t.get("usuario") else ""
    motivo = f" — {t['motivo']}" if t.get("motivo") else ""

    def etapa(texto: str, estado: str | None = None, detalhe: str = "") -> dict:
        return {"fonte": fonte if fonte in ("google", "site", "busca") else None,
                "texto": texto, "estado": estado, "detalhe": detalhe}

    if fonte == "google":
        if resultado == "encontrado":
            return etapa(f"Google: {usuario}", ESTADO_ACEITO)
        if resultado == "rejeitado":
            return etapa(f"Google: {usuario} (rejeitado por você)")
        return etapa("Google: não tinha")
    if fonte == "site":
        paginas = t.get("paginas") or 0
        texto_paginas = f"{paginas} página{'s' if paginas != 1 else ''}"
        ignorados = f"; ignorados: {', '.join(t['ignorados'])}" if t.get("ignorados") else ""
        nota = f", relação {t['confianca']}" if t.get("confianca") is not None else ""
        onde = f" em {t['onde']}" if t.get("onde") else ""
        if resultado == "encontrado":
            return etapa(f"Site: {usuario}{onde} ({texto_paginas}{nota})", ESTADO_ACEITO, ignorados)
        if resultado == "sugerido":
            return etapa(f"Site: {usuario}{onde} ({texto_paginas}{nota})", ESTADO_SUGESTAO, f"{motivo}{ignorados}")
        if resultado == "sem_site":
            return etapa("Site: não tem site")
        if resultado == "nao_abriu":
            return etapa("Site: não abriu")
        return etapa(f"Site: {texto_paginas}, nada", None, f"{motivo}{ignorados}")
    if fonte == "busca":
        rotulo = f" '{t['rotulo']}'" if t.get("rotulo") else ""
        confianca = f" (confiança {t['confianca']})" if t.get("confianca") is not None else ""
        cidade = f" ({t['cidade']})" if t.get("cidade") else ""
        opcoes = {
            "encontrado": (f"Busca{rotulo}: {usuario}{confianca}", ESTADO_ACEITO, ""),
            "sugerido": (f"Busca{rotulo}: {usuario}{confianca}", ESTADO_SUGESTAO, motivo),
            "baixa": (f"Busca{rotulo}: {usuario}{confianca}, descartado", None, ""),
            "outra_cidade": (f"Busca{rotulo}: {usuario} é de outra cidade{cidade}, descartado", None, ""),
            "nada": (f"Busca{rotulo}: nada", None, ""),
            "erro": (f"Busca{rotulo}: erro", ESTADO_PENDENTE, ""),
            "limite": ("Busca: limite de consultas atingido", ESTADO_PENDENTE, ""),
            "interrompida": ("Busca: parada (cota ou erro da Brave)", ESTADO_PENDENTE, ""),
            "sem_chave": ("Busca: chave da Brave não configurada", ESTADO_PENDENTE, ""),
            "sem_nome": ("Busca: lead sem nome", None, ""),
        }
        texto, estado, detalhe = opcoes.get(resultado, (f"Busca{rotulo}: {resultado}", None, ""))
        return etapa(texto, estado, detalhe)
    return etapa("Erro inesperado")


def descrever_tentativa(t: dict) -> str:
    """Uma etapa como texto simples, ex: "Busca 'nome + cidade': @fulano (confiança 88) (aceito)"."""
    e = etapa_da_tentativa(t)
    estado = f" ({PALAVRA_ESTADO[e['estado']]})" if e["estado"] else ""
    return f"{e['texto']}{estado}{e['detalhe']}"


def etapas_da_linha_do_tempo(tentativas) -> list[dict]:
    """A lista de tentativas (coluna instagram_tentativas) em partes (ver etapa_da_tentativa)."""
    if not isinstance(tentativas, (list, tuple)):
        return []
    return [etapa_da_tentativa(t) for t in tentativas if isinstance(t, dict)]


def linha_do_tempo(tentativas) -> list[str]:
    """A lista de tentativas (coluna instagram_tentativas) como textos simples."""
    if not isinstance(tentativas, (list, tuple)):
        return []
    return [descrever_tentativa(t) for t in tentativas if isinstance(t, dict)]


# ---------------------------------------------------------------------
# Instagram colado à mão (só no perfil do lead, quando nada foi achado)
# ---------------------------------------------------------------------

# Finais que indicam um site, e não um @ (ex: "barbearia.com.br")
FINAIS_DE_SITE = (".com", ".com.br", ".net", ".net.br", ".org", ".org.br", ".br", ".app", ".site")
PARECE_LINK = re.compile(r"instagram\.com|instagr\.am|://|^www\.", re.IGNORECASE)


def validar_instagram_manual(texto) -> tuple[str | None, str | None]:
    """
    Valida o que você colou no campo "Colar @ ou link do perfil".
    Devolve (usuario, None) se for um perfil válido, ou (None, mensagem de erro).
        '@Barbearia.X'                                  -> ('barbearia.x', None)
        'https://www.instagram.com/barbearia.x/?hl=pt'  -> ('barbearia.x', None)
        'https://www.instagram.com/p/C1abc/'            -> (None, 'Esse link é de um post...')
    Usa a mesma normalização das fontes automáticas (normalizar_usuario e
    extrair_usuario).
    """
    entrada = "" if _vazio(texto) else str(texto).strip()
    if not entrada:
        return None, "Cole o @ ou o link do perfil do Instagram."

    sem_barras = entrada.strip("/")
    if PARECE_LINK.search(entrada) or "/" in sem_barras:
        endereco = entrada if re.match(r"^[a-z][a-z0-9+.-]*://", entrada, re.IGNORECASE) else "https://" + entrada.lstrip("/")
        try:
            partes = urlparse(endereco)
            host = (partes.hostname or "").lower()
        except ValueError:
            return None, "Não entendi esse link. Cole o link do perfil ou só o @."
        if host not in DOMINIOS_INSTAGRAM:
            return None, "Esse link não é do Instagram. Cole o link do perfil ou só o @."
        segmentos = [s.lower() for s in unquote(partes.path).split("/") if s]
        if any(s in CAMINHOS_IGNORADOS for s in segmentos):
            return None, (
                "Esse link é de um post, reel ou story, não de um perfil. "
                "Abra o perfil e copie o link dele (ou cole só o @)."
            )
        usuario = extrair_usuario(endereco)
        if not usuario:
            return None, "Não encontrei um perfil nesse link. Cole o link do perfil ou só o @."
        return usuario, None

    if not entrada.startswith("@") and entrada.lower().rstrip("/").endswith(FINAIS_DE_SITE):
        return None, "Isso parece o endereço de um site. Cole o link do perfil do Instagram ou o @."
    usuario = normalizar_usuario(entrada)
    if not usuario:
        return None, "Esse @ não é válido: use só letras, números, ponto e _ (até 30 caracteres)."
    return usuario, None


def pode_procurar_manual(lead: dict) -> bool:
    """
    True quando o perfil do lead deve mostrar "Procurar Instagram" e o campo
    para colar o @: sem Instagram, sem sugestão pendente e com a busca
    automática sem resultado (não encontrado ou pendente).
    """
    if normalizar_usuario(lead.get("instagram")) or normalizar_usuario(lead.get("instagram_sugerido")):
        return False
    status = lead.get("instagram_status")
    return _vazio(status) or status in (STATUS_NAO_ENCONTRADO, STATUS_PENDENTE)


def link_busca_google(nome, cidade) -> str:
    """Pesquisa do Google: "nome do negócio" cidade instagram."""
    partes = []
    if not _vazio(nome):
        partes.append(f'"{str(nome).strip()}"')
    if not _vazio(cidade):
        partes.append(str(cidade).strip())
    partes.append("instagram")
    return "https://www.google.com/search?q=" + quote_plus(" ".join(partes))


def salvar_instagram_manual(lead_id: int, texto) -> str:
    """
    Grava o @ colado à mão como Instagram do lead (origem 'confirmado',
    status 'encontrado'). Se o @ estava na lista de rejeitados, sai dela:
    você disse que ele é o certo. Levanta ValueError se o texto não for
    um perfil válido.
    """
    usuario, erro = validar_instagram_manual(texto)
    if erro:
        raise ValueError(erro)
    atual = database.buscar_por_id(lead_id)
    if not atual:
        raise LookupError("Esse lead não existe mais no banco.")
    rejeitados = [u for u in lista_rejeitados(atual.get("instagram_rejeitados")) if u != usuario]
    database.atualizar_instagram(
        lead_id,
        {
            "instagram": usuario, "instagram_origem": ORIGEM_CONFIRMADO,
            "instagram_status": STATUS_ENCONTRADO, "instagram_sugerido": None,
            "instagram_confianca": None, "instagram_rejeitados": sorted(rejeitados),
        },
        atual,
    )
    return usuario


# ---------------------------------------------------------------------
# Ações da tela (confirmar, rejeitar, remover)
# ---------------------------------------------------------------------

def confirmar_sugestao(lead_id: int) -> str | None:
    """Move a sugestão para o campo instagram com origem 'confirmado'."""
    atual = database.buscar_por_id(lead_id)
    sugestao = normalizar_usuario((atual or {}).get("instagram_sugerido"))
    if not sugestao:
        return None
    database.atualizar_instagram(
        lead_id,
        {
            "instagram": sugestao, "instagram_origem": ORIGEM_CONFIRMADO,
            "instagram_sugerido": None, "instagram_status": STATUS_ENCONTRADO,
        },
        atual,
    )
    return sugestao


def marcar_correto(lead_id: int) -> str | None:
    """Revisão: o Instagram atual está certo -> vira origem 'confirmado'."""
    atual = database.buscar_por_id(lead_id)
    usuario = normalizar_usuario((atual or {}).get("instagram"))
    if not usuario:
        return None
    database.atualizar_instagram(
        lead_id,
        {"instagram_origem": ORIGEM_CONFIRMADO, "instagram_status": STATUS_ENCONTRADO},
        atual,
    )
    return usuario


def rejeitar_sugestao(lead_id: int) -> str | None:
    """Coloca a sugestão na lista de rejeitados e limpa a sugestão."""
    atual = database.buscar_por_id(lead_id)
    sugestao = normalizar_usuario((atual or {}).get("instagram_sugerido"))
    if not atual:
        return None
    rejeitados = _com_rejeitado(atual.get("instagram_rejeitados"), sugestao)
    mudancas = {"instagram_sugerido": None, "instagram_rejeitados": rejeitados}
    if not normalizar_usuario(atual.get("instagram")):
        mudancas["instagram_status"] = STATUS_NAO_ENCONTRADO
        mudancas["instagram_confianca"] = None
    database.atualizar_instagram(lead_id, mudancas, atual)
    return sugestao


def remover_instagram(lead_id: int) -> str | None:
    """
    Limpa o campo instagram e coloca o @ na lista de rejeitados, para ele
    não voltar (nem pelo Google, nem pelo site, nem pela busca).
    """
    atual = database.buscar_por_id(lead_id)
    if not atual:
        return None
    usuario = normalizar_usuario(atual.get("instagram"))
    mudancas = {
        "instagram": None,
        "instagram_origem": None,
        "instagram_confianca": None,
        "instagram_rejeitados": _com_rejeitado(atual.get("instagram_rejeitados"), usuario),
    }
    sugestao = normalizar_usuario(atual.get("instagram_sugerido"))
    if usuario and sugestao == usuario:
        mudancas["instagram_sugerido"] = None
        sugestao = None
    mudancas["instagram_status"] = STATUS_SUGERIDO if sugestao else STATUS_NAO_ENCONTRADO
    database.atualizar_instagram(lead_id, mudancas, atual)
    return usuario


def _com_rejeitado(lista, usuario: str | None) -> list[str]:
    """Devolve a lista de rejeitados com o @ novo no final (sem repetir)."""
    atual = [u for u in (normalizar_usuario(v) for v in (lista or [])) if u]
    if usuario and usuario not in atual:
        atual.append(usuario)
    return atual
