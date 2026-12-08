"""Testes de src/componentes.py (tag de status, avatar e paginação). Sem banco nem internet."""

import re

import pytest

from src import componentes
from src.componentes import avatar, cor_avatar, iniciais, paginar, tag_status

MAPA_ESPERADO = {
    "novo": "neutral",
    "contatado": "info",
    "respondeu": "warning",
    "negociando": "loading",
    "fechado": "success",
    "descartado": "danger",
}


# ---------------------------------------------------------------------
# tag_status
# ---------------------------------------------------------------------

@pytest.mark.parametrize("status,estado", MAPA_ESPERADO.items())
def test_tag_status_mapeia_cada_status_para_o_estado_certo(status, estado):
    html = tag_status(status)
    assert f"tag-{estado}" in html
    assert f'data-estado="{estado}"' in html
    assert componentes.ROTULOS_STATUS[status] in html


def test_tag_status_cobre_todos_os_status_do_banco():
    from src import database

    for status in database.STATUS_VALIDOS:
        assert status in componentes.ESTADO_DO_STATUS


def test_tag_status_tem_pontinho_e_texto():
    html = tag_status("contatado")
    assert html.startswith('<span class="tag ')
    assert '<span class="tag-ponto" aria-hidden="true"></span>Contatado</span>' in html


def test_so_negociando_usa_o_estado_animado():
    animados = [s for s in MAPA_ESPERADO if f"tag-{componentes.ESTADO_ANIMADO}" in tag_status(s)]
    assert animados == ["negociando"]


@pytest.mark.parametrize("tamanho", ["sm", "md"])
def test_tag_status_tamanhos(tamanho):
    assert f"tag-{tamanho}" in tag_status("fechado", tamanho)


def test_tag_status_tamanho_padrao_e_invalido_viram_sm():
    assert "tag-sm" in tag_status("fechado")
    assert "tag-sm" in tag_status("fechado", "xl")
    assert "tag-xl" not in tag_status("fechado", "xl")


@pytest.mark.parametrize("status", [None, "", "qualquer"])
def test_tag_status_desconhecido_vira_neutral(status):
    assert "tag-neutral" in tag_status(status)


def test_tag_status_protege_html():
    html = tag_status('<script>"x"</script>')
    assert "<script>" not in html
    assert "&lt;script&gt;" in html


def test_css_tem_as_classes_da_tag_e_respeita_menos_movimento():
    from src.estilo import CSS

    for estado in componentes.ESTADOS:
        assert f".tag-{estado}" in CSS
    assert "@keyframes tag-pulso" in CSS
    # o pulso só existe no estado loading...
    assert ".tag-loading .tag-ponto::after" in CSS
    assert re.search(r"\.tag-(neutral|info|warning|success|danger) \.tag-ponto::after", CSS) is None
    # ...e é desligado com prefers-reduced-motion
    reduzido = CSS[CSS.index("@media (prefers-reduced-motion: reduce)"):]
    assert ".tag-loading .tag-ponto::after { animation: none" in reduzido


# ---------------------------------------------------------------------
# Avatar
# ---------------------------------------------------------------------

@pytest.mark.parametrize(
    "nome,esperado",
    [
        ("Barbearia do Zé", "BZ"),
        ("Studio", "ST"),
        ("Dra. Ana Souza", "DA"),
        ("Pizza & Cia", "PC"),
        ("  ", "?"),
        (None, "?"),
        ("123 Burger", "1B"),
    ],
)
def test_iniciais(nome, esperado):
    assert iniciais(nome) == esperado


def test_cor_avatar_e_fixa_por_nicho_e_ignora_acento_e_maiusculas():
    assert cor_avatar("psicólogo") == cor_avatar("Psicologo ")
    assert cor_avatar("barbearia") in componentes.CORES_AVATAR
    assert cor_avatar(None) == "cinza"


def test_avatar_protege_html():
    html = avatar("<b>X</b> Y", "barbearia")
    assert "<b>" not in html
    assert 'class="avatar avatar-' in html


# ---------------------------------------------------------------------
# Paginação
# ---------------------------------------------------------------------

def test_paginar_primeira_pagina():
    p = paginar(57, 1)
    assert (p["pagina"], p["paginas"], p["inicio"], p["fim"]) == (1, 3, 0, 20)
    assert p["texto"] == "Mostrando 1–20 de 57"


def test_paginar_ultima_pagina_incompleta():
    p = paginar(57, 3)
    assert (p["inicio"], p["fim"]) == (40, 57)
    assert p["texto"] == "Mostrando 41–57 de 57"


def test_paginar_corrige_pagina_fora_do_intervalo():
    assert paginar(57, 9)["pagina"] == 3
    assert paginar(57, 0)["pagina"] == 1
    assert paginar(5, 2)["pagina"] == 1


def test_paginar_lista_vazia():
    p = paginar(0, 1)
    assert (p["pagina"], p["paginas"], p["inicio"], p["fim"]) == (1, 1, 0, 0)
