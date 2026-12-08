"""
Testes do Instagram colado à mão no perfil do lead (src/instagram.py):
validação/normalização, quando o botão aparece, link da pesquisa e gravação.
Não usa banco nem internet (o banco é trocado por um falso).
"""

from urllib.parse import parse_qs, urlparse

import pytest

from src import instagram
from src.instagram import link_busca_google, pode_procurar_manual, validar_instagram_manual


# ---------------------------------------------------------------------
# Validação e normalização
# ---------------------------------------------------------------------

@pytest.mark.parametrize(
    "texto,usuario",
    [
        ("@Barbearia.X", "barbearia.x"),
        ("barbearia_do_ze", "barbearia_do_ze"),
        ("  @studio.ana  ", "studio.ana"),
        ("@studio.ana/", "studio.ana"),
        ("https://www.instagram.com/Barbearia.X/", "barbearia.x"),
        ("https://www.instagram.com/barbearia.x/?igshid=abc123", "barbearia.x"),
        ("https://instagram.com/barbearia.x?hl=pt-br", "barbearia.x"),
        ("instagram.com/barbearia.x", "barbearia.x"),
        ("www.instagram.com/barbearia.x/", "barbearia.x"),
        ("http://m.instagram.com/barbearia.x", "barbearia.x"),
        ("https://www.instagram.com/_u/barbearia.x/", "barbearia.x"),
        ("instagr.am/barbearia.x", "barbearia.x"),
    ],
)
def test_aceita_arroba_e_link_de_perfil(texto, usuario):
    assert validar_instagram_manual(texto) == (usuario, None)


@pytest.mark.parametrize(
    "texto",
    [
        "https://www.instagram.com/p/C1abcDEF/",
        "https://www.instagram.com/reel/C1abcDEF/",
        "https://www.instagram.com/reels/C1abcDEF/",
        "https://www.instagram.com/barbearia.x/p/C1abcDEF/",
        "https://www.instagram.com/stories/barbearia.x/123/",
        "instagram.com/tv/abc",
        "https://www.instagram.com/explore/tags/barbearia/",
    ],
)
def test_recusa_post_reel_e_story(texto):
    usuario, erro = validar_instagram_manual(texto)
    assert usuario is None
    assert "post, reel ou story" in erro


@pytest.mark.parametrize(
    "texto,trecho",
    [
        ("", "Cole o @"),
        ("   ", "Cole o @"),
        (None, "Cole o @"),
        ("https://www.facebook.com/barbearia.x", "não é do Instagram"),
        ("barbeariadoze.com.br", "parece o endereço de um site"),
        ("https://www.instagram.com/", "Não encontrei um perfil"),
        ("https://www.instagram.com/accounts/login/", "post, reel ou story"),
        ("@nome com espaço", "não é válido"),
        ("@" + "a" * 31, "não é válido"),
        ("@.comeca.com.ponto", "não é válido"),
        ("@login", "não é válido"),
    ],
)
def test_recusa_entradas_invalidas_com_mensagem(texto, trecho):
    usuario, erro = validar_instagram_manual(texto)
    assert usuario is None
    assert trecho in erro


def test_arroba_explicito_com_cara_de_site_e_aceito():
    # "@loja.com" é um @ possível no Instagram: com o @ na frente, vale
    assert validar_instagram_manual("@loja.com") == ("loja.com", None)


def test_mesma_normalizacao_das_fontes_automaticas():
    for texto in ("@Barbearia.X", "https://www.instagram.com/Barbearia.X/?igshid=1"):
        usuario, _ = validar_instagram_manual(texto)
        assert usuario == (instagram.normalizar_usuario(texto) or instagram.extrair_usuario(texto))


# ---------------------------------------------------------------------
# Quando o botão "Procurar Instagram" aparece
# ---------------------------------------------------------------------

@pytest.mark.parametrize(
    "lead,aparece",
    [
        ({"instagram_status": "nao_encontrado"}, True),
        ({"instagram_status": "pendente"}, True),
        ({"instagram_status": None}, True),
        ({"instagram": "barbearia.x", "instagram_status": "encontrado"}, False),
        ({"instagram_sugerido": "barbearia.x", "instagram_status": "sugerido"}, False),
        # sugestão pendente esconde o botão mesmo com status "não encontrado"
        ({"instagram_sugerido": "barbearia.x", "instagram_status": "nao_encontrado"}, False),
        ({"instagram": "barbearia.x", "instagram_status": "nao_encontrado"}, False),
        ({"instagram_status": "encontrado"}, False),
        ({"instagram_status": "sugerido"}, False),
    ],
)
def test_pode_procurar_manual(lead, aparece):
    assert pode_procurar_manual(lead) is aparece


# ---------------------------------------------------------------------
# Link da pesquisa do Google
# ---------------------------------------------------------------------

def test_link_busca_google_tem_nome_entre_aspas_cidade_e_instagram():
    url = link_busca_google("Barbearia do Zé", "Curitiba")
    partes = urlparse(url)
    assert partes.netloc == "www.google.com" and partes.path == "/search"
    assert parse_qs(partes.query)["q"] == ['"Barbearia do Zé" Curitiba instagram']


def test_link_busca_google_sem_cidade():
    url = link_busca_google("Studio Ana", None)
    assert parse_qs(urlparse(url).query)["q"] == ['"Studio Ana" instagram']


# ---------------------------------------------------------------------
# Gravação (banco falso)
# ---------------------------------------------------------------------

class BancoFalso:
    def __init__(self, lead):
        self.lead = lead
        self.gravado = None

    def buscar_por_id(self, lead_id):
        return dict(self.lead) if self.lead else None

    def atualizar_instagram(self, lead_id, mudancas, atual=None):
        self.gravado = (lead_id, mudancas)
        return {**(atual or {}), **mudancas}


def test_salvar_manual_grava_como_confirmado_e_encontrado(monkeypatch):
    banco = BancoFalso({
        "id": 7, "instagram": None, "instagram_status": "nao_encontrado",
        "instagram_rejeitados": ["barbearia.x", "outro"],
    })
    monkeypatch.setattr(instagram, "database", banco)
    usuario = instagram.salvar_instagram_manual(7, "https://www.instagram.com/Barbearia.X/?igshid=1")
    assert usuario == "barbearia.x"
    lead_id, mudancas = banco.gravado
    assert lead_id == 7
    assert mudancas["instagram"] == "barbearia.x"
    assert mudancas["instagram_origem"] == instagram.ORIGEM_CONFIRMADO == "confirmado"
    assert mudancas["instagram_status"] == instagram.STATUS_ENCONTRADO == "encontrado"
    assert mudancas["instagram_sugerido"] is None
    # você disse que é o certo: sai da lista de rejeitados
    assert mudancas["instagram_rejeitados"] == ["outro"]


def test_salvar_manual_invalido_nao_grava(monkeypatch):
    banco = BancoFalso({"id": 7})
    monkeypatch.setattr(instagram, "database", banco)
    with pytest.raises(ValueError, match="post, reel ou story"):
        instagram.salvar_instagram_manual(7, "https://www.instagram.com/p/abc/")
    assert banco.gravado is None


def test_salvar_manual_lead_inexistente(monkeypatch):
    monkeypatch.setattr(instagram, "database", BancoFalso(None))
    with pytest.raises(LookupError):
        instagram.salvar_instagram_manual(7, "@barbearia.x")
