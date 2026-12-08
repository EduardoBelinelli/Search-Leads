"""
Pedaços de HTML reutilizados em várias telas (tag de status e avatar).

Adaptados de componentes React/Tailwind para Streamlit:
    - tag_status: inspirado no "AnimatedBadge" (pill com pontinho de
      estado + texto, fundo tingido, borda e texto na cor do estado);
    - avatar: círculo com as iniciais do negócio, cor tirada do nicho
      (usado no topo do perfil do lead).

Aqui só montamos texto HTML: nada de Streamlit nem de banco, para poder
testar sem abrir a tela. O CSS das classes (.tag, .avatar...) fica em
src/estilo.py.
"""

import html as _html
import unicodedata
import zlib

# Nome bonito de cada status do lead (no banco eles ficam em minúsculas)
ROTULOS_STATUS = {
    "novo": "Novo",
    "contatado": "Contatado",
    "respondeu": "Respondeu",
    "negociando": "Negociando",
    "fechado": "Fechado",
    "descartado": "Descartado",
}

# Status do lead -> estado visual do badge (mesmos nomes do AnimatedBadge)
ESTADO_DO_STATUS = {
    "novo": "neutral",       # cinza
    "contatado": "info",     # azul
    "respondeu": "warning",  # âmbar
    "negociando": "loading", # violeta, com o pontinho pulsando
    "fechado": "success",    # verde
    "descartado": "danger",  # vermelho
}
ESTADOS = ("neutral", "info", "warning", "loading", "success", "danger")
TAMANHOS = ("sm", "md")

# Só este estado anima (pulso no pontinho). Os outros são estáticos.
ESTADO_ANIMADO = "loading"

# Cores do avatar (fundo tingido + texto), escolhidas pelo nicho.
# Tons frios e neutros, que combinam com o tema escuro e o acento esmeralda.
CORES_AVATAR = (
    "esmeralda", "azul", "violeta", "ambar", "rosa", "ciano", "laranja", "cinza",
)


def rotulo_status(status) -> str:
    """'negociando' -> 'Negociando' (fora da lista: só a primeira letra maiúscula)."""
    texto = "" if status is None else str(status)
    return ROTULOS_STATUS.get(texto, texto.capitalize() or "Novo")


def estado_do_status(status) -> str:
    """Estado visual do badge para um status do lead (desconhecido = neutral)."""
    return ESTADO_DO_STATUS.get("" if status is None else str(status), "neutral")


def tag_status(status, tamanho: str = "sm") -> str:
    """
    Badge do status do lead: <span class="tag tag-info tag-sm">...</span>.
    Pontinho de estado à esquerda + texto. Só "negociando" (estado loading)
    tem animação: um anel que expande e some no pontinho.
    """
    tamanho = tamanho if tamanho in TAMANHOS else "sm"
    estado = estado_do_status(status)
    texto = _html.escape(rotulo_status(status), quote=True)
    return (
        f'<span class="tag tag-{estado} tag-{tamanho}" data-estado="{estado}">'
        f'<span class="tag-ponto" aria-hidden="true"></span>{texto}</span>'
    )


def _sem_acento(texto: str) -> str:
    texto = unicodedata.normalize("NFKD", texto)
    return "".join(c for c in texto if not unicodedata.combining(c))


# Palavras que não entram nas iniciais ("Barbearia do Zé" -> "BZ")
PALAVRAS_PEQUENAS = {"de", "da", "do", "das", "dos", "e", "a", "o", "&", "-", "|"}


def iniciais(nome) -> str:
    """'Barbearia do Zé' -> 'BZ'; 'Studio' -> 'ST'; vazio -> '?'."""
    texto = "" if nome is None else str(nome).strip()
    palavras = [
        p for p in texto.replace("&", " ").replace("-", " ").replace("|", " ").split()
        if p.lower() not in PALAVRAS_PEQUENAS and any(c.isalnum() for c in p)
    ]
    if not palavras:
        return "?"
    if len(palavras) == 1:
        letras = [c for c in palavras[0] if c.isalnum()][:2]
    else:
        letras = [next(c for c in p if c.isalnum()) for p in palavras[:2]]
    return "".join(letras).upper()


def cor_avatar(nicho) -> str:
    """Cor fixa para cada nicho (o mesmo nicho tem sempre a mesma cor)."""
    chave = _sem_acento("" if nicho is None else str(nicho)).strip().lower()
    if not chave:
        return "cinza"
    return CORES_AVATAR[zlib.crc32(chave.encode("utf-8")) % len(CORES_AVATAR)]


def paginar(total: int, pagina: int, por_pagina: int = 20) -> dict:
    """
    Conta da paginação simples. A página é corrigida para ficar entre 1 e a
    última (ex: depois de filtrar, a página 3 pode não existir mais).
        paginar(57, 1) -> {"pagina": 1, "paginas": 3, "inicio": 0, "fim": 20,
                           "texto": "Mostrando 1–20 de 57"}
    "inicio" e "fim" servem para fatiar a lista: lista[inicio:fim].
    """
    total = max(int(total), 0)
    paginas = max(1, -(-total // por_pagina))
    pagina = min(max(int(pagina), 1), paginas)
    inicio = (pagina - 1) * por_pagina
    fim = min(inicio + por_pagina, total)
    texto = f"Mostrando {inicio + 1}–{fim} de {total}" if total else "Nenhum lead"
    return {"pagina": pagina, "paginas": paginas, "inicio": inicio, "fim": fim, "texto": texto}


def avatar(nome, nicho) -> str:
    """Círculo com as iniciais do negócio, na cor do nicho."""
    return (
        f'<div class="avatar avatar-{cor_avatar(nicho)}" aria-hidden="true">'
        f"{_html.escape(iniciais(nome))}</div>"
    )
