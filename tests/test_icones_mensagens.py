"""Testes dos ícones (src/icones.py) e das mensagens do WhatsApp (src/mensagens.py)."""

import re

import pytest

from src import icones, instagram, mensagens
from src.score import classificar


# ---------------------------------------------------------------------
# Ícones
# ---------------------------------------------------------------------

def test_todos_os_icones_no_formato_material():
    for chave, valor in icones.ICONES.items():
        assert re.fullmatch(r":material/[a-z0-9_]+:", valor), chave


def test_nome_e_html_do_icone():
    assert icones.nome("favoritar") == "star"
    assert icones.html("favoritar") == '<span class="ic" aria-hidden="true">star</span>'
    com_dica = icones.html("sugestao", "ambar", 'dica "x"')
    assert 'class="ic ambar"' in com_dica and 'title="dica &quot;x&quot;"' in com_dica


def test_chaves_usadas_por_outros_modulos_existem():
    # Origem do Instagram e temperatura do score apontam para chaves do dicionário
    for chave in instagram.ICONES_ORIGEM.values():
        assert chave in icones.ICONES
    for score in (95, 50, 10):
        assert classificar(score)[0] in icones.ICONES


# ---------------------------------------------------------------------
# Mensagens
# ---------------------------------------------------------------------

@pytest.fixture
def arquivo_temporario(tmp_path, monkeypatch):
    caminho = tmp_path / "mensagens.json"
    monkeypatch.setattr(mensagens, "ARQUIVO", caminho)
    return caminho


def test_preencher_troca_os_campos():
    lead = {"nome": "Barbearia do Zé", "cidade": "Curitiba", "nicho": "barbearia"}
    texto = mensagens.preencher("Oi {nome}, de {cidade} ({nicho})! {outro}", lead)
    assert texto == "Oi Barbearia do Zé, de Curitiba (barbearia)! {outro}"


def test_preencher_sem_dados_usa_textos_neutros():
    assert mensagens.preencher("Oi {nome}", {}) == "Oi vocês"


def test_tipo_do_lead():
    assert mensagens.tipo_do_lead({"tem_site": True, "website": "https://site.com.br"}) == "com_site"
    assert mensagens.tipo_do_lead({"tem_site": False}) == "sem_site"
    # Só rede social não conta como site
    assert mensagens.tipo_do_lead({"tem_site": True, "website": "https://instagram.com/x"}) == "sem_site"


def test_sem_arquivo_usa_o_padrao(arquivo_temporario):
    assert mensagens.carregar() == mensagens.PADRAO


def test_salvar_carregar_e_restaurar(arquivo_temporario):
    mensagens.salvar({"sem_site": "Oi {nome}!", "com_site": "  "})
    salvas = mensagens.carregar()
    assert salvas["sem_site"] == "Oi {nome}!"
    assert salvas["com_site"] == mensagens.PADRAO["com_site"]  # vazio volta ao padrão
    assert mensagens.montar({"nome": "Pet Amigo"}) == "Oi Pet Amigo!"

    mensagens.restaurar_padrao()
    assert not arquivo_temporario.exists()
    assert mensagens.carregar() == mensagens.PADRAO


def test_arquivo_estragado_usa_o_padrao(arquivo_temporario):
    arquivo_temporario.write_text("{isto não é json", encoding="utf-8")
    assert mensagens.carregar() == mensagens.PADRAO
