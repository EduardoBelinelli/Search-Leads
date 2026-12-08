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
    Quente  = 70 ou mais
    Morno   = 40 a 69
    Frio    = abaixo de 40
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


def explicar_score(lead: dict) -> list[tuple[str, int]]:
    """
    Cada regra que somou pontos, na ordem: [("Sem site", 50), ("Celular", 10)...].
    Regras que não somaram nada também aparecem, com 0, para a explicação
    mostrar o que faltou (ex: ("Tem site próprio", 0)).
    """
    itens: list[tuple[str, int]] = []

    # Site
    website = lead.get("website")
    if _vazio(website):
        itens.append(("Sem site", 50))
    elif e_rede_social(website):
        itens.append(("Só rede social no lugar do site", 40))
    else:
        itens.append(("Tem site próprio", 0))

    # Avaliações
    avaliacoes = _numero(lead.get("total_avaliacoes")) or 0
    if avaliacoes >= 200:
        itens.append(("200+ avaliações no Google", 25))
    elif avaliacoes >= 50:
        itens.append(("50 a 199 avaliações no Google", 20))
    elif avaliacoes >= 15:
        itens.append(("15 a 49 avaliações no Google", 12))
    elif avaliacoes >= 1:
        itens.append(("1 a 14 avaliações no Google", 5))
    else:
        itens.append(("Sem avaliações no Google", 0))

    # Nota
    nota = _numero(lead.get("nota_google")) or 0
    if nota >= 4.5:
        itens.append(("Nota 4,5 ou mais", 15))
    elif nota >= 4.0:
        itens.append(("Nota 4,0 a 4,4", 10))
    elif nota >= 3.5:
        itens.append(("Nota 3,5 a 3,9", 5))
    else:
        itens.append(("Nota abaixo de 3,5 (ou sem nota)", 0))

    # Telefone
    telefone = lead.get("telefone")
    if e_celular(telefone):
        itens.append(("Celular (WhatsApp)", 10))
    elif not _vazio(telefone):
        itens.append(("Telefone fixo", 5))
    else:
        itens.append(("Sem telefone", 0))

    # Instagram aceito + sem site próprio (sugestão pendente não conta)
    sem_site_proprio = _vazio(website) or e_rede_social(website)
    if sem_site_proprio and not _vazio(lead.get("instagram")):
        itens.append(("Instagram ativo e sem site", 10))

    return itens


def calcular_score(lead: dict) -> int:
    """Calcula o score (0 a 100). Campos vazios simplesmente não somam pontos."""
    return min(sum(pontos for _, pontos in explicar_score(lead)), 100)


def classificar(score) -> tuple[str, str]:
    """
    Devolve (chave do ícone, nome): ('quente', 'Quente'), ('morno', 'Morno')
    ou ('frio', 'Frio'). A chave aponta para o dicionário de src/icones.py.
    """
    valor = _numero(score) or 0
    if valor >= SCORE_QUENTE:
        return "quente", "Quente"
    if valor >= SCORE_MORNO:
        return "morno", "Morno"
    return "frio", "Frio"


def rotulo_score(score) -> str:
    """Texto curto, ex: 'Quente 85'."""
    if _numero(score) is None:
        return "-"
    return f"{classificar(score)[1]} {int(_numero(score))}"
