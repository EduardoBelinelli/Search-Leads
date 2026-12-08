"""
Score de oportunidade: de 0 a 100, quanto maior, melhor o lead para
vender um site.

Regras (fáceis de ajustar, mude os números abaixo se quiser):

    Site (o mais importante)
        sem site nenhum ...................... +50
        só rede social (Instagram, Linktree) . +40
        tem site próprio .....................  +0
    Avaliações no Google (negócio movimentado = tem clientes e dinheiro)
        200 ou mais .......................... +25
        50 a 199 ............................. +20
        15 a 49 .............................. +12
        1 a 14 ...............................  +5
    Nota no Google (negócio bem cuidado = dono que investe)
        4.5 ou mais .......................... +15
        4.0 a 4.4 ............................ +10
        3.5 a 3.9 ............................  +5
    Telefone (dá para chamar no WhatsApp)
        celular .............................. +10
        fixo .................................  +5
    Instagram (negócio ativo nas redes, mas sem site = cliente ideal)
        tem Instagram aceito e NÃO tem site .. +10
        (só conta o campo "instagram" preenchido; sugestões pendentes
        da busca automática não contam. "Sem site" = sem site nenhum ou
        só rede social.)

O total nunca passa de 100.

Classificação:
    🔥 Quente  = 70 ou mais
    🟡 Morno   = 40 a 69
    ⚪ Frio    = abaixo de 40
"""

import re

SCORE_QUENTE = 70
SCORE_MORNO = 40

# Endereços que contam como "rede social", e não como site próprio
REDES_SOCIAIS = (
    "instagram.com",
    "facebook.com",
    "fb.com",
    "linktr.ee",
    "wa.me",
    "whatsapp.com",
    "tiktok.com",
    "linkin.bio",
    "beacons.ai",
    "bio.link",
)


def _vazio(valor) -> bool:
    """None, texto em branco ou NaN (valor vazio vindo de tabelas)."""
    if valor is None:
        return True
    if isinstance(valor, str):
        return not valor.strip()
    return valor != valor  # NaN é o único valor diferente de si mesmo


def _numero(valor) -> float | None:
    if _vazio(valor):
        return None
    try:
        return float(valor)
    except (TypeError, ValueError):
        return None


def e_rede_social(website) -> bool:
    """True se o 'site' for na verdade um Instagram, Linktree etc."""
    if _vazio(website):
        return False
    texto = str(website).lower()
    return any(rede in texto for rede in REDES_SOCIAIS)


def e_celular(telefone) -> bool:
    """True se o número parecer um celular brasileiro (DDD + 9 + 8 dígitos)."""
    if _vazio(telefone):
        return False
    digitos = re.sub(r"\D", "", str(telefone)).lstrip("0")
    if digitos.startswith("55") and len(digitos) == 13:
        digitos = digitos[2:]
    return len(digitos) == 11 and digitos[2] == "9"


def calcular_score(lead: dict) -> int:
    """Calcula o score (0 a 100). Campos vazios simplesmente não somam pontos."""
    pontos = 0

    # Site
    website = lead.get("website")
    if _vazio(website):
        pontos += 50
    elif e_rede_social(website):
        pontos += 40

    # Avaliações
    avaliacoes = _numero(lead.get("total_avaliacoes")) or 0
    if avaliacoes >= 200:
        pontos += 25
    elif avaliacoes >= 50:
        pontos += 20
    elif avaliacoes >= 15:
        pontos += 12
    elif avaliacoes >= 1:
        pontos += 5

    # Nota
    nota = _numero(lead.get("nota_google")) or 0
    if nota >= 4.5:
        pontos += 15
    elif nota >= 4.0:
        pontos += 10
    elif nota >= 3.5:
        pontos += 5

    # Telefone
    telefone = lead.get("telefone")
    if e_celular(telefone):
        pontos += 10
    elif not _vazio(telefone):
        pontos += 5

    # Instagram aceito + sem site próprio (sugestão pendente não conta)
    sem_site_proprio = _vazio(website) or e_rede_social(website)
    if sem_site_proprio and not _vazio(lead.get("instagram")):
        pontos += 10

    return min(pontos, 100)


def classificar(score) -> tuple[str, str]:
    """Devolve (emoji, nome): ('🔥', 'Quente'), ('🟡', 'Morno') ou ('⚪', 'Frio')."""
    valor = _numero(score) or 0
    if valor >= SCORE_QUENTE:
        return "🔥", "Quente"
    if valor >= SCORE_MORNO:
        return "🟡", "Morno"
    return "⚪", "Frio"


def rotulo_score(score) -> str:
    """Texto curto para a tela, ex: '🔥 85'."""
    if _numero(score) is None:
        return "-"
    return f"{classificar(score)[0]} {int(_numero(score))}"
