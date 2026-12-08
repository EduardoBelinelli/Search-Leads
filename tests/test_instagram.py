"""
Testes automáticos do Instagram (não acessam internet nem o banco).

Como rodar (com o ambiente virtual ativo, na pasta do projeto):
    python -m pytest
"""

import pytest

from src import instagram
from src.instagram import (
    CONFIANCA_ALTA,
    CONFIANCA_MEDIA,
    ResultadoCascata,
    extrair_usuario,
    montar_consultas,
    mudancas_da_cascata,
    normalizar_usuario,
    nota_confianca,
    remover_palavras_genericas,
)

# ---------------------------------------------------------------------
# Normalização do @
# ---------------------------------------------------------------------


@pytest.mark.parametrize(
    "entrada, esperado",
    [
        ("@Barbearia.X", "barbearia.x"),
        ("barbearia.x/", "barbearia.x"),
        ("  @FULANO_123  ", "fulano_123"),
        ("fulano?igshid=abc123", "fulano"),
        ("fulano#bio", "fulano"),
    ],
)
def test_normalizar_usuario_limpa_o_arroba(entrada, esperado):
    assert normalizar_usuario(entrada) == esperado


@pytest.mark.parametrize(
    "entrada",
    [None, "", "   ", "@", ".fulano", "fulano.", "ful..ano", "com espaço", "a" * 31, "login", "instagram"],
)
def test_normalizar_usuario_recusa_o_que_nao_e_perfil(entrada):
    assert normalizar_usuario(entrada) is None


@pytest.mark.parametrize(
    "url, esperado",
    [
        ("https://www.instagram.com/Barbearia.X/?igshid=abc", "barbearia.x"),
        ("instagram.com/fulano", "fulano"),
        ("https://m.instagram.com/_u/fulano/", "fulano"),
        ("https://instagram.com/p/C1abc/", None),        # post, não perfil
        ("https://www.instagram.com/reel/xyz/", None),   # reel, não perfil
        ("https://www.site.com.br", None),               # não é Instagram
        ("https://www.instagram.com/explore/", None),    # página do Instagram
    ],
)
def test_extrair_usuario_de_links(url, esperado):
    assert extrair_usuario(url) == esperado


# ---------------------------------------------------------------------
# Remoção de palavras genéricas
# ---------------------------------------------------------------------


@pytest.mark.parametrize(
    "nome, esperado",
    [
        ("Barbearia do João", "João"),
        ("Barbearia do João Ltda.", "João"),
        ("Clínica Sorriso Feliz", "Sorriso Feliz"),
        ("CONSULTÓRIO DA DRA. Ana", "Ana"),
        ("Espaço Zen e Pilates", "Zen Pilates"),
        ("Studio K & Cia", "K"),
        ("Hamburgueria dos Amigos ME", "Amigos"),
        ("Barbearia", ""),  # só palavra genérica: sobra nada
    ],
)
def test_remover_palavras_genericas(nome, esperado):
    assert remover_palavras_genericas(nome) == esperado


def test_consultas_nao_se_repetem():
    consultas = montar_consultas("Barbearia do João", "Curitiba", "barbearia")
    textos = [c for _, c in consultas]
    assert textos == [
        'site:instagram.com "Barbearia do João" Curitiba',
        'site:instagram.com "Barbearia do João" barbearia Curitiba',
        "site:instagram.com João Curitiba",
        'site:instagram.com "Barbearia do João"',
    ]
    assert len(set(textos)) == len(textos)

    # Sem cidade, "nome + cidade" e "só o nome" ficam iguais: uma é pulada
    sem_cidade = [c for _, c in montar_consultas("Barbearia do João", "", "")]
    assert sem_cidade.count('site:instagram.com "Barbearia do João"') == 1


# ---------------------------------------------------------------------
# Nota de confiança
# ---------------------------------------------------------------------

TITULO_INSTAGRAM = "{nome} (@{usuario}) • Instagram photos and videos"


def nota(nome, usuario, nome_titulo=None, descricao="", cidade="Curitiba", nicho="barbearia"):
    titulo = TITULO_INSTAGRAM.format(nome=nome_titulo or nome, usuario=usuario)
    return nota_confianca(nome, usuario, titulo, descricao, cidade, nicho)


def test_nota_fica_entre_0_e_100():
    for args in [
        ("Barbearia do João", "barbeariadojoao", None, "Barbearia em Curitiba"),
        ("X", "y"),
        ("Barbearia do João", "pizzaria"),
    ]:
        assert 0 <= nota(*args) <= 100


def test_perfil_identico_com_cidade_tem_confianca_alta():
    n = nota("Barbearia do João", "barbeariadojoao", descricao="Barbearia em Curitiba")
    assert n >= CONFIANCA_ALTA


def test_perfil_abreviado_com_cidade_vira_ao_menos_sugestao():
    # Com o corte de 85, um @ abreviado sem o nome na descrição fica como sugestão
    n = nota(
        "Clínica Sorriso Feliz", "sorrisofeliz.cwb", "Sorriso Feliz Odontologia",
        descricao="Consultório odontológico em Curitiba", nicho="dentista",
    )
    assert CONFIANCA_MEDIA <= n < CONFIANCA_ALTA


def test_perfil_sem_relacao_tem_confianca_baixa():
    n = nota(
        "Barbearia do João", "pizzariabellanapoli", "Pizzaria Bella Napoli",
        descricao="Pizzaria em Curitiba",
    )
    assert n < CONFIANCA_MEDIA


def test_so_a_palavra_generica_nao_basta():
    # "barbearia" + cidade batem, mas "João" (o que identifica o negócio) não
    n = nota(
        "Barbearia do João", "barbeariacuritiba", "Barbearia Curitiba",
        descricao="Barbearia em Curitiba",
    )
    assert n < CONFIANCA_MEDIA


def test_parecido_mas_incompleto_vira_sugestao():
    n = nota(
        "Espaço Zen Yoga e Pilates", "zenyoga.cwb", "Zen Yoga",
        descricao="Aulas de yoga", nicho="yoga",
    )
    assert CONFIANCA_MEDIA <= n < CONFIANCA_ALTA


def test_mesmo_nome_em_outra_cidade_nao_e_aceito_sozinho():
    n = nota(
        "Barbearia do João", "barbeariadojoao_sp", "Barbearia do João SP",
        descricao="Barbearia em São Paulo",
    )
    assert n < CONFIANCA_ALTA


def test_cidade_aumenta_a_nota():
    com_cidade = nota("Barbearia do João", "barbeariadojoao", descricao="Atendemos em Curitiba")
    sem_cidade = nota("Barbearia do João", "barbeariadojoao", descricao="Atendemos em Londrina")
    assert com_cidade == sem_cidade + instagram.BONUS_CIDADE


def test_nota_ignora_acentos_e_maiusculas():
    com = nota_confianca("Café São Jorge", "cafesaojorge", "CAFÉ SÃO JORGE (@cafesaojorge)", "", "Londrina", "")
    sem = nota_confianca("cafe sao jorge", "cafesaojorge", "cafe sao jorge (@cafesaojorge)", "", "londrina", "")
    assert com == sem > 0


def test_nome_so_com_palavras_genericas_nunca_e_aceito_sozinho():
    n = nota("Studio", "studio", descricao="Studio em Curitiba", nicho="studio")
    assert n < CONFIANCA_ALTA


def test_nota_ignora_marcacoes_html_da_brave():
    limpa = nota("Barbearia do João", "barbeariadojoao", descricao="Barbearia em Curitiba")
    com_html = nota("Barbearia do João", "barbeariadojoao", descricao="<strong>Barbearia</strong> em <strong>Curitiba</strong>")
    assert limpa == com_html


# ---------------------------------------------------------------------
# Prioridade e rejeitados (resultado da cascata -> o que é gravado)
# ---------------------------------------------------------------------


def test_busca_nao_passa_por_cima_do_site():
    atual = {"instagram": "dosite", "instagram_origem": "site"}
    res = ResultadoCascata(usuario="dabusca", origem="busca", confianca=90)
    mudancas = mudancas_da_cascata(atual, res)
    assert "instagram" not in mudancas
    assert mudancas["instagram_status"] == "encontrado"


def test_nada_automatico_muda_o_confirmado():
    atual = {"instagram": "certo", "instagram_origem": "confirmado"}
    res = ResultadoCascata(usuario="outro", origem="google")
    assert "instagram" not in mudancas_da_cascata(atual, res)


def test_google_passa_por_cima_da_busca():
    atual = {"instagram": "dabusca", "instagram_origem": "busca"}
    res = ResultadoCascata(usuario="dogoogle", origem="google")
    mudancas = mudancas_da_cascata(atual, res)
    assert mudancas["instagram"] == "dogoogle"
    assert mudancas["instagram_origem"] == "google"


def test_sugestao_rejeitada_nunca_volta():
    atual = {"instagram_rejeitados": ["fulano"]}
    res = ResultadoCascata(sugestao="fulano", confianca=60)
    mudancas = mudancas_da_cascata(atual, res)
    assert "instagram_sugerido" not in mudancas
    assert mudancas["instagram_status"] == "nao_encontrado"


def test_confianca_media_vira_sugestao():
    res = ResultadoCascata(sugestao="fulano", confianca=62)
    mudancas = mudancas_da_cascata({}, res)
    assert mudancas["instagram_sugerido"] == "fulano"
    assert mudancas["instagram_status"] == "sugerido"
    assert mudancas["instagram_confianca"] == 62


def test_brave_sem_cota_deixa_pendente():
    res = ResultadoCascata(pendente=True)
    assert mudancas_da_cascata({}, res)["instagram_status"] == "pendente"


def test_cascata_para_no_google_sem_abrir_site():
    lead = {"nome": "Barbearia X", "website": "https://www.instagram.com/barbeariax/"}
    res = instagram.rodar_cascata(lead, controle=None)
    assert (res.usuario, res.origem) == ("barbeariax", "google")
    assert [t["fonte"] for t in res.tentativas] == ["google"]


def test_cascata_ignora_rejeitado_do_google_e_sem_chave_fica_pendente():
    lead = {
        "nome": "Barbearia X",
        "website": "https://www.instagram.com/barbeariax/",
        "instagram_rejeitados": ["barbeariax"],
    }
    controle = instagram.ControleBrave(chave="")  # sem chave da Brave
    res = instagram.rodar_cascata(lead, controle)
    assert res.usuario is None
    assert res.pendente is True
    assert [t["resultado"] for t in res.tentativas] == ["rejeitado", "sem_site", "sem_chave"]


def test_limite_de_consultas_deixa_pendente():
    controle = instagram.ControleBrave(limite=0, chave="qualquer")
    lead = {"nome": "Barbearia do João", "cidade": "Curitiba", "website": None}
    res = instagram.rodar_cascata(lead, controle)
    assert res.pendente is True
    assert res.tentativas[-1]["resultado"] == "limite"
    assert controle.limite_atingido is True


# ---------------------------------------------------------------------
# Etapa do site (páginas simuladas, sem internet)
# ---------------------------------------------------------------------


def _site_falso(monkeypatch, paginas: dict):
    """Troca o download de páginas por um dicionário {endereço: html}."""
    abertas = []

    def baixar(url):
        abertas.append(url)
        return paginas.get(url), url

    monkeypatch.setattr(instagram, "baixar_pagina_com_endereco", baixar)
    return abertas


def test_site_acha_na_pagina_de_contato(monkeypatch):
    abertas = _site_falso(monkeypatch, {
        "https://loja.com.br/": '<a href="/sobre-nos">Sobre</a> <a href="/fale-conosco">Contato</a>'
                                '<a href="/produtos">Produtos</a>',
        "https://loja.com.br/sobre-nos": "<p>Nossa história</p>",
        "https://loja.com.br/fale-conosco": '<a href="https://instagram.com/loja.oficial">IG</a>',
    })
    achado = instagram.procurar_no_site("https://loja.com.br/", lead={"nome": "Loja Oficial"})
    assert achado["resultado"] == "encontrado"
    assert achado["usuario"] == "loja.oficial"
    assert achado["paginas"] == 3
    assert "https://loja.com.br/produtos" not in abertas


def test_site_abre_o_linktree(monkeypatch):
    _site_falso(monkeypatch, {
        "https://loja.com.br/": '<a href="https://linktr.ee/lojax">Links</a>',
        "https://linktr.ee/lojax": r'{"url":"https:\/\/www.instagram.com\/lojax_ig\/"}'
                                   '<a href="https://instagram.com/linktree_">Linktree</a>',
    })
    achado = instagram.procurar_no_site("https://loja.com.br/", lead={"nome": "Loja X"})
    assert achado["resultado"] == "encontrado"
    assert achado["usuario"] == "lojax_ig"
    assert achado["onde"] == "linktr.ee"
    assert ("linktree_", "plataforma") in achado["ignorados"]


def test_site_fora_do_ar_nao_quebra(monkeypatch):
    _site_falso(monkeypatch, {})
    achado = instagram.procurar_no_site("https://fora-do-ar.com.br/")
    assert achado["resultado"] == "nada"
    assert (achado["paginas"], achado["abriu"]) == (1, False)


def test_site_respeita_o_limite_de_paginas_extras(monkeypatch):
    links = "".join(f'<a href="/contato-{i}">c</a>' for i in range(10))
    abertas = _site_falso(monkeypatch, {"https://loja.com.br/": links})
    instagram.procurar_no_site("https://loja.com.br/")
    assert len(abertas) == 1 + instagram.MAX_PAGINAS_EXTRAS


def test_consultas_contadas_sao_as_feitas_mesmo_em_paralelo(monkeypatch):
    """Com 5 leads ao mesmo tempo, a cota acabando para tudo e a conta bate."""
    chamadas = []

    def brave_falso(consulta, chave):
        chamadas.append(consulta)
        if len(chamadas) >= 3:
            raise instagram.ErroBrave("A cota da Brave Search acabou.", interromper=True)
        return []

    monkeypatch.setattr(instagram, "_consultar_brave", brave_falso)
    monkeypatch.setattr(instagram, "PAUSA_ENTRE_CONSULTAS", 0)
    controle = instagram.ControleBrave(chave="qualquer")
    leads = [{"nome": f"Barbearia Numero {i}", "cidade": "Curitiba"} for i in range(8)]
    resultados = instagram.processar_varios(leads, controle)

    assert controle.usadas == len(chamadas) == 3
    assert controle.parada
    assert all(r.pendente for r in resultados)


# ---------------------------------------------------------------------
# Exemplos reais de erro: NUNCA podem virar aceite automático
# ---------------------------------------------------------------------
# Cada caso roda a cascata inteira (site e/ou busca simulados) e confere
# que o resultado é "sugestão" ou "não encontrado".


def _brave_falso(monkeypatch, resultados_por_consulta):
    """Brave simulada: devolve a mesma lista para qualquer consulta."""
    monkeypatch.setattr(instagram, "_consultar_brave", lambda consulta, chave: resultados_por_consulta)
    monkeypatch.setattr(instagram, "PAUSA_ENTRE_CONSULTAS", 0)
    return instagram.ControleBrave(chave="qualquer")


def _perfil(usuario, titulo, descricao=""):
    return {"url": f"https://www.instagram.com/{usuario}/", "title": titulo, "description": descricao}


def _nao_aceitou(res):
    assert res.usuario is None, f"aceitou @{res.usuario} automaticamente ({res.origem})"
    mudancas = mudancas_da_cascata({}, res)
    assert mudancas["instagram_status"] in ("sugerido", "nao_encontrado")
    return mudancas


@pytest.mark.parametrize("nome", ["Barbearia Central", "Pizzaria Top", "Studio", "Bar do Zé"])
def test_erro_real_nome_generico_nunca_e_aceito(monkeypatch, nome):
    usuario = instagram._compacto(nome)
    controle = _brave_falso(monkeypatch, [
        _perfil(usuario, f"{nome} (@{usuario}) • Instagram photos and videos",
                f"Mais de 2 mil seguidores. {nome} em Curitiba"),
    ])
    lead = {"nome": nome, "cidade": "Curitiba", "uf": "PR", "nicho": "barbearia"}
    res = instagram.rodar_cascata(lead, controle)
    mudancas = _nao_aceitou(res)
    assert mudancas["instagram_sugerido"] == usuario
    assert "nome genérico" in res.tentativas[-1]["motivo"]


def test_erro_real_perfil_de_outra_cidade_e_descartado(monkeypatch):
    controle = _brave_falso(monkeypatch, [
        _perfil("barbeariadojoao", "Barbearia do João (@barbeariadojoao) • Instagram",
                "Barbearia do João · Atendimento em São Paulo"),
    ])
    lead = {"nome": "Barbearia do João", "cidade": "Curitiba", "uf": "PR", "nicho": "barbearia"}
    res = instagram.rodar_cascata(lead, controle)
    mudancas = _nao_aceitou(res)
    assert mudancas["instagram_status"] == "nao_encontrado"
    assert {t["resultado"] for t in res.tentativas if t["fonte"] == "busca"} == {"outra_cidade"}


@pytest.mark.parametrize("perfil", [
    _perfil("barbeariadojoao_sp", "Barbearia do João (@barbeariadojoao_sp)", "Barbearia do João"),
    _perfil("barbeariadojoao", "Barbearia do João - SP (@barbeariadojoao)", "Barbearia do João"),
    _perfil("barbeariadojoao", "Barbearia do João (@barbeariadojoao)", "Barbearia do João #sampa"),
])
def test_erro_real_outra_cidade_pela_uf_ou_apelido(monkeypatch, perfil):
    controle = _brave_falso(monkeypatch, [perfil])
    lead = {"nome": "Barbearia do João", "cidade": "Curitiba", "uf": "PR", "nicho": "barbearia"}
    _nao_aceitou(instagram.rodar_cascata(lead, controle))


def test_cidade_no_nome_do_negocio_nao_conta_como_outra_cidade(monkeypatch):
    # "Rio Branco" é capital, mas aqui é o nome da barbearia (de Curitiba)
    lead = {"nome": "Barbearia Rio Branco", "cidade": "Curitiba", "uf": "PR"}
    assert instagram.outra_cidade(lead, "barbeariariobranco", "Barbearia Rio Branco (@barbeariariobranco)") is None


def test_erro_real_link_de_agencia_no_rodape(monkeypatch):
    _site_falso(monkeypatch, {
        "https://clinicasorriso.com.br/": (
            "<header><h1>Clínica Sorriso</h1></header>"
            "<footer><p>© 2024 Clínica Sorriso. Desenvolvido por "
            '<a href="https://www.instagram.com/agenciapixel/">Agência Pixel</a></p></footer>'
        ),
    })
    lead = {"nome": "Clínica Sorriso", "website": "https://clinicasorriso.com.br/",
            "cidade": "Curitiba", "uf": "PR"}
    res = instagram.rodar_cascata(lead, _brave_falso(monkeypatch, []))
    mudancas = _nao_aceitou(res)
    assert "instagram_sugerido" not in mudancas  # a agência nem vira sugestão
    site = next(t for t in res.tentativas if t["fonte"] == "site")
    assert "@agenciapixel (crédito)" in site["ignorados"]


def test_link_de_agencia_nao_atrapalha_o_instagram_certo(monkeypatch):
    _site_falso(monkeypatch, {
        "https://clinicasorriso.com.br/": (
            '<nav><a href="https://instagram.com/clinicasorriso">Siga</a></nav>'
            '<footer><p>Site feito por <a href="https://instagram.com/agenciapixel">Pixel</a></p></footer>'
        ),
    })
    lead = {"nome": "Clínica Sorriso", "website": "https://clinicasorriso.com.br/"}
    res = instagram.rodar_cascata(lead, controle=None)
    assert (res.usuario, res.origem) == ("clinicasorriso", "site")


def test_erro_real_dois_candidatos_parecidos_no_site(monkeypatch):
    _site_falso(monkeypatch, {
        "https://espacobella.com.br/": (
            '<a href="https://instagram.com/bellaestetica">Estética</a>'
            '<a href="https://instagram.com/bellaesteticacwb">Unidade 2</a>'
        ),
    })
    lead = {"nome": "Bella Estética", "website": "https://espacobella.com.br/"}
    res = instagram.rodar_cascata(lead, _brave_falso(monkeypatch, []))
    mudancas = _nao_aceitou(res)
    assert mudancas["instagram_sugerido"] in ("bellaestetica", "bellaesteticacwb")
    site = next(t for t in res.tentativas if t["fonte"] == "site")
    assert site["motivo"].startswith("candidatos parecidos")


def test_erro_real_dois_candidatos_parecidos_na_busca(monkeypatch):
    controle = _brave_falso(monkeypatch, [
        _perfil("sorrisofeliz.odonto", "Sorriso Feliz Odonto (@sorrisofeliz.odonto)", "Clínica Sorriso Feliz em Curitiba"),
        _perfil("sorrisofeliz.cwb", "Sorriso Feliz (@sorrisofeliz.cwb)", "Clínica Sorriso Feliz em Curitiba"),
    ])
    lead = {"nome": "Clínica Sorriso Feliz", "cidade": "Curitiba", "uf": "PR", "nicho": "dentista"}
    res = instagram.rodar_cascata(lead, controle)
    _nao_aceitou(res)
    assert res.tentativas[-1]["resultado"] == "sugerido"
    assert res.tentativas[-1]["motivo"].startswith("candidatos parecidos")


@pytest.mark.parametrize("conta", ["ifood", "doctoralia", "ifoodbrasil", "wix.br", "trinks_oficial", "getninjas"])
def test_erro_real_conta_de_plataforma_no_site(monkeypatch, conta):
    _site_falso(monkeypatch, {
        "https://www.doctoralia.com.br/ana-souza": (
            f'<footer><a href="https://www.instagram.com/{conta}/">Siga a gente</a></footer>'
        ),
    })
    lead = {"nome": "Dra. Ana Souza", "website": "https://www.doctoralia.com.br/ana-souza"}
    res = instagram.rodar_cascata(lead, _brave_falso(monkeypatch, []))
    mudancas = _nao_aceitou(res)
    assert "instagram_sugerido" not in mudancas


def test_erro_real_conta_de_plataforma_na_busca(monkeypatch):
    controle = _brave_falso(monkeypatch, [
        _perfil("ifood", "iFood (@ifood) • Instagram", "Pizzaria do Zeca no iFood em Curitiba"),
    ])
    lead = {"nome": "Pizzaria do Zeca", "cidade": "Curitiba", "uf": "PR", "nicho": "pizzaria"}
    res = instagram.rodar_cascata(lead, controle)
    mudancas = _nao_aceitou(res)
    assert mudancas["instagram_status"] == "nao_encontrado"


def test_lista_de_plataformas():
    for conta in ["ifood", "iFood.BR", "ubereats", "linktree_", "hostingerbrasil", "Wix"]:
        assert instagram.conta_nunca_do_lead(conta), conta
    for conta in ["uberbarber", "pizzariadozeca", "wixel.studio"]:
        assert not instagram.conta_nunca_do_lead(conta), conta


# ---------------------------------------------------------------------
# E o caso certo continua sendo aceito
# ---------------------------------------------------------------------


def test_busca_aceita_perfil_certo_com_cidade(monkeypatch):
    controle = _brave_falso(monkeypatch, [
        _perfil("barbeariadojoao", "Barbearia do João (@barbeariadojoao) • Instagram photos and videos",
                "Barbearia do João · Barbearia em Curitiba"),
    ])
    lead = {"nome": "Barbearia do João", "cidade": "Curitiba", "uf": "PR", "nicho": "barbearia"}
    res = instagram.rodar_cascata(lead, controle)
    assert (res.usuario, res.origem) == ("barbeariadojoao", "busca")
    assert res.confianca >= CONFIANCA_ALTA


def test_sugestao_do_site_e_mantida_quando_a_busca_nao_acha(monkeypatch):
    _site_falso(monkeypatch, {"https://zeca.com.br/": '<a href="https://instagram.com/zecapizzas">ig</a>'})
    controle = _brave_falso(monkeypatch, [])
    lead = {"nome": "Pizzaria do Zeca Napolitana", "website": "https://zeca.com.br/", "cidade": "Curitiba"}
    res = instagram.rodar_cascata(lead, controle)
    assert res.usuario is None
    assert res.sugestao == "zecapizzas"


# ---------------------------------------------------------------------
# Ações da revisão e "refazer fonte site" (banco simulado na memória)
# ---------------------------------------------------------------------


@pytest.fixture
def banco_falso(monkeypatch):
    linhas: dict[int, dict] = {}

    def buscar_por_id(lead_id):
        linha = linhas.get(int(lead_id))
        return dict(linha) if linha else None

    def atualizar_instagram(lead_id, mudancas, atual=None):
        linhas[int(lead_id)].update(mudancas)

    monkeypatch.setattr(instagram.database, "buscar_por_id", buscar_por_id)
    monkeypatch.setattr(instagram.database, "atualizar_instagram", atualizar_instagram)
    return linhas


def test_revisao_correto_vira_confirmado(banco_falso):
    banco_falso[1] = {"id": 1, "instagram": "fulano", "instagram_origem": "busca"}
    assert instagram.marcar_correto(1) == "fulano"
    assert banco_falso[1]["instagram_origem"] == "confirmado"


def test_revisao_errado_rejeita_e_limpa(banco_falso):
    banco_falso[1] = {"id": 1, "instagram": "fulano", "instagram_origem": "site", "instagram_rejeitados": []}
    instagram.remover_instagram(1)
    assert banco_falso[1]["instagram"] is None
    assert banco_falso[1]["instagram_rejeitados"] == ["fulano"]


def test_refazer_fonte_site_tira_o_instagram_da_agencia(monkeypatch, banco_falso):
    _site_falso(monkeypatch, {
        "https://clinicasorriso.com.br/": (
            '<footer><p>Desenvolvido por <a href="https://instagram.com/agenciapixel">Pixel</a></p></footer>'
        ),
    })
    _brave_falso(monkeypatch, [])
    monkeypatch.setattr(instagram, "_chave_brave", lambda: "qualquer")
    lead = {"id": 7, "nome": "Clínica Sorriso", "website": "https://clinicasorriso.com.br/",
            "cidade": "Curitiba", "uf": "PR", "instagram": "agenciapixel", "instagram_origem": "site"}
    banco_falso[7] = dict(lead)
    resumo = instagram.refazer_fonte_site([lead])
    assert banco_falso[7]["instagram"] is None
    assert banco_falso[7]["instagram_origem"] is None
    assert banco_falso[7]["instagram_status"] == "nao_encontrado"
    assert resumo["nao_encontrados"] == 1


def test_refazer_fonte_site_nao_mexe_em_quem_voce_confirmou(monkeypatch, banco_falso):
    _site_falso(monkeypatch, {})
    _brave_falso(monkeypatch, [])
    lead = {"id": 8, "nome": "Pet Amigo", "website": "https://petamigo.com.br/",
            "instagram": "petamigo", "instagram_origem": "site"}
    banco_falso[8] = {**lead, "instagram_origem": "confirmado"}  # confirmado enquanto rodava
    instagram.refazer_fonte_site([lead])
    assert banco_falso[8]["instagram"] == "petamigo"
    assert banco_falso[8]["instagram_origem"] == "confirmado"
