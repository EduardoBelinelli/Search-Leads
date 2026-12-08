"""
Testes da busca com "leads vistos nas últimas 48 horas" e paginação do Google.
Nada aqui acessa a internet: Google, Supabase e a cascata do Instagram são
trocados por versões falsas.
"""

import pytest

from src import busca_leads, database


def lugar(numero: int) -> dict:
    """Um lugar no formato do Google."""
    return {
        "id": f"p{numero}",
        "displayName": {"text": f"Negócio {numero}"},
        "websiteUri": None,
        "rating": 4.5,
        "userRatingCount": 10 + numero,
        "googleMapsUri": f"https://maps.google.com/?cid={numero}",
    }


class GoogleFalso:
    """Entrega páginas de 20 lugares, numerados em sequência."""

    def __init__(self, total_paginas: int = 5, falhar_na_pagina: int | None = None):
        self.total_paginas = total_paginas
        self.falhar_na_pagina = falhar_na_pagina
        self.pedidas = 0

    def __call__(self, nicho, cidade, uf="", token=None):
        self.pedidas += 1
        pagina = 0 if token is None else int(token)
        if self.falhar_na_pagina == pagina + 1:
            raise busca_leads.ErroBusca("O Google está com instabilidade no momento.")
        lugares = [lugar(pagina * 20 + i) for i in range(20)]
        proximo = str(pagina + 1) if pagina + 1 < self.total_paginas else None
        return lugares, proximo


class BancoFalso:
    """Guarda os salvos e os vistos em memória."""

    def __init__(self, salvos=(), vistos=(), sem_tabela_vistos=False):
        self.salvos = set(salvos)
        self.vistos = set(vistos)
        self.sem_tabela_vistos = sem_tabela_vistos
        self.marcados: list[str] = []
        self.limpezas = 0

    def _conferir_tabela(self):
        if self.sem_tabela_vistos:
            raise Exception(
                "{'code': 'PGRST205', 'message': \"Could not find the table "
                "'public.leads_vistos' in the schema cache\"}"
            )

    def favoritos(self, place_ids):
        return {pid: {"id": 1, "place_id": pid} for pid in place_ids if pid in self.salvos}

    def limpar(self):
        self._conferir_tabela()
        self.limpezas += 1
        return 0

    def recentes(self, place_ids):
        self._conferir_tabela()
        return {pid for pid in place_ids if pid in self.vistos}

    def marcar(self, place_ids):
        self._conferir_tabela()
        self.marcados.extend(place_ids)
        return len(place_ids)


@pytest.fixture
def ambiente(monkeypatch):
    """Liga o Google e o banco falsos; desliga a cascata do Instagram."""

    def montar(google: GoogleFalso, banco: BancoFalso):
        monkeypatch.setattr(busca_leads, "buscar_pagina_google", google)
        monkeypatch.setattr(database, "buscar_favoritos_por_place_ids", banco.favoritos)
        monkeypatch.setattr(database, "limpar_vistos_antigos", banco.limpar)
        monkeypatch.setattr(database, "buscar_vistos_recentes", banco.recentes)
        monkeypatch.setattr(database, "marcar_como_vistos", banco.marcar)
        monkeypatch.setattr(busca_leads.instagram, "processar_varios", lambda *a, **k: None)
        monkeypatch.setattr(busca_leads.instagram, "ControleBrave", lambda: None)
        monkeypatch.setattr(busca_leads.instagram, "resumir", lambda leads, controle: {})
        return google, banco

    return montar


def ids(resultado) -> set[str]:
    return {lead["place_id"] for lead in resultado["leads"]}


def test_uma_pagina_basta_quando_nada_esta_escondido(ambiente):
    google, banco = ambiente(GoogleFalso(), BancoFalso())
    resultado = busca_leads.buscar_leads("barbearia", "Curitiba", "PR", 10)
    assert resultado["novos"] == 10
    assert resultado["paginas_google"] == 1
    assert google.pedidas == 1
    assert banco.limpezas == 1  # limpeza dos vistos antigos no começo


def test_esconde_vistos_e_salvos_e_pede_a_proxima_pagina(ambiente):
    salvos = {f"p{i}" for i in range(0, 5)}     # 5 já salvos
    vistos = {f"p{i}" for i in range(5, 17)}    # 12 vistos nas últimas 48h
    google, banco = ambiente(GoogleFalso(), BancoFalso(salvos, vistos))
    resultado = busca_leads.buscar_leads("barbearia", "Curitiba", "PR", 10)

    assert resultado["novos"] == 10
    assert resultado["ocultados_salvos"] == 5
    assert resultado["ocultados_vistos"] == 12
    assert resultado["paginas_google"] == 2     # página 1 só tinha 3 novos
    assert not ids(resultado) & (salvos | vistos)


def test_para_assim_que_completa(ambiente):
    vistos = {f"p{i}" for i in range(0, 15)}
    google, _ = ambiente(GoogleFalso(), BancoFalso(vistos=vistos))
    resultado = busca_leads.buscar_leads("barbearia", "Curitiba", "PR", 20)
    assert resultado["novos"] == 20
    assert google.pedidas == 2  # 5 novos na 1ª + 15 na 2ª: não pede a 3ª


def test_limite_de_tres_paginas(ambiente):
    vistos = {f"p{i}" for i in range(0, 100)}   # tudo visto
    google, _ = ambiente(GoogleFalso(total_paginas=10), BancoFalso(vistos=vistos))
    resultado = busca_leads.buscar_leads("barbearia", "Curitiba", "PR", 20)
    assert google.pedidas == busca_leads.MAX_PAGINAS_GOOGLE == 3
    assert resultado["novos"] == 0
    assert resultado["ocultados_vistos"] == 60
    assert resultado["fim_do_google"] is False


def test_google_sem_mais_paginas(ambiente):
    vistos = {f"p{i}" for i in range(0, 15)}
    google, _ = ambiente(GoogleFalso(total_paginas=1), BancoFalso(vistos=vistos))
    resultado = busca_leads.buscar_leads("barbearia", "Curitiba", "PR", 20)
    assert google.pedidas == 1
    assert resultado["novos"] == 5
    assert resultado["fim_do_google"] is True


def test_grava_como_vistos_so_os_que_aparecem(ambiente):
    salvos = {"p0", "p1"}
    _, banco = ambiente(GoogleFalso(), BancoFalso(salvos=salvos))
    resultado = busca_leads.buscar_leads("barbearia", "Curitiba", "PR", 5)
    assert set(banco.marcados) == ids(resultado) == {"p2", "p3", "p4", "p5", "p6"}


def test_sem_tabela_de_vistos_a_busca_continua_com_aviso(ambiente):
    _, banco = ambiente(GoogleFalso(), BancoFalso(salvos={"p0"}, sem_tabela_vistos=True))
    resultado = busca_leads.buscar_leads("barbearia", "Curitiba", "PR", 5)
    assert resultado["novos"] == 5
    assert resultado["ocultados_salvos"] == 1
    assert len(resultado["avisos"]) == 1
    assert "criar_tabela_leads_vistos.sql" in resultado["avisos"][0]


def test_falha_numa_pagina_extra_mantem_o_que_veio(ambiente):
    vistos = {f"p{i}" for i in range(0, 18)}
    google, _ = ambiente(GoogleFalso(falhar_na_pagina=2), BancoFalso(vistos=vistos))
    resultado = busca_leads.buscar_leads("barbearia", "Curitiba", "PR", 10)
    assert resultado["novos"] == 2
    assert any("página 2" in aviso for aviso in resultado["avisos"])


def test_falha_na_primeira_pagina_vira_erro(ambiente):
    ambiente(GoogleFalso(falhar_na_pagina=1), BancoFalso())
    with pytest.raises(busca_leads.ErroBusca):
        busca_leads.buscar_leads("barbearia", "Curitiba", "PR", 10)


def test_identifica_erro_de_tabela_faltando():
    erro_tabela = Exception("Could not find the table 'public.leads_vistos' in the schema cache (PGRST205)")
    erro_coluna = Exception("Could not find the 'categoria' column of 'leads' in the schema cache (PGRST204)")
    assert database.falta_tabela_vistos(erro_tabela)
    assert not database.falta_coluna(erro_tabela)
    assert database.falta_coluna(erro_coluna)
    assert database.falta_coluna_categoria(erro_coluna)
    assert not database.falta_tabela(erro_coluna)


def test_limite_das_48_horas(monkeypatch):
    from datetime import datetime, timezone

    agora = datetime(2026, 12, 8, 15, 0, tzinfo=timezone.utc)
    monkeypatch.setattr(database, "_agora_utc", lambda: agora)
    assert database.HORAS_LEADS_VISTOS == 48
    assert database._limite_vistos() == "2026-12-06T15:00:00Z"
