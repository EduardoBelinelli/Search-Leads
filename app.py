"""
Interface do sistema de prospecção de leads (Streamlit).

Fluxo:
    1. Você busca na barra lateral. Os resultados ficam SÓ na memória da
       tela (não vão para o banco), já com o score calculado.
    2. Em "Resultados da busca" você avalia cada um: Favoritar (salva no
       Supabase) ou Dispensar (some da lista, nada é gravado).
    3. Em "Meus leads" ficam só os favoritos, com status, observações,
       WhatsApp e exportação.

Para abrir (com o ambiente virtual ativo):
    streamlit run app.py
"""

import html
import re
import unicodedata
from datetime import date, datetime
from functools import partial
from urllib.parse import quote, urlparse

import pandas as pd
import streamlit as st

from src import database, instagram, localidades
from src.busca_leads import LIMITE_MAXIMO_LEADS, ErroBusca, buscar_leads
from src.score import SCORE_QUENTE, calcular_score, classificar, e_rede_social

st.set_page_config(
    page_title="Prospecção de Leads",
    page_icon="📇",
    layout="wide",
)

# ---------------------------------------------------------------------
# Configurações da tela
# ---------------------------------------------------------------------

NICHOS_SUGERIDOS = [
    "advogado",
    "psicólogo",
    "barbearia",
    "hamburgueria",
    "dentista",
    "nutricionista",
    "personal trainer",
    "pet shop",
    "clínica de estética",
    "contador",
    "oficina mecânica",
    "academia",
    "pizzaria",
]
OPCAO_OUTRO = "Outro (digitar)"
TODOS = "Todos"

# Nome bonito de cada status (no banco eles ficam em minúsculas)
ROTULOS_STATUS = {
    "novo": "Novo",
    "contatado": "Contatado",
    "respondeu": "Respondeu",
    "negociando": "Negociando",
    "fechado": "Fechado",
    "descartado": "Descartado",
}
# Cor da etiqueta de cada status na tabela (mesma ordem de ROTULOS_STATUS)
CORES_STATUS = ["blue", "violet", "orange", "yellow", "green", "gray"]

# Status que contam como "já foi contatado" no card do topo
STATUS_JA_CONTATADOS = ["contatado", "respondeu", "negociando", "fechado"]

# Todas as colunas da tabela "leads" (garante a tabela certa mesmo vazia)
COLUNAS = [
    "id", "place_id", "nome", "nicho", "cidade", "uf", "endereco", "telefone",
    "website", "tem_site", "nota_google", "total_avaliacoes",
    "link_google_maps", "score_oportunidade", "status", "observacoes",
    "instagram", "instagram_origem", "instagram_sugerido", "instagram_rejeitados",
    "instagram_buscado_em", "instagram_status", "instagram_confianca",
    "instagram_tentativas", "created_at", "updated_at",
]

# Opções do filtro "Instagram" em Meus leads
FILTRO_IG_TEM = "Tem"
FILTRO_IG_NAO_TEM = "Não tem"
FILTRO_IG_SUGESTAO = "Sugestão pendente"
FILTRO_IG_NAO_ENCONTRADO = "Não encontrado"
FILTRO_IG_PENDENTE = "Pendente"

# Proporção das colunas na lista de resultados da busca
# (score, negócio, telefone, site, instagram, avaliação, favoritar, dispensar)
COLUNAS_RESULTADO = [0.8, 3.0, 1.45, 1.6, 1.6, 1.3, 1.2, 1.2]


# ---------------------------------------------------------------------
# Estilo visual (CSS)
# ---------------------------------------------------------------------
# Princípios: neutro e denso como um painel corporativo; números com
# largura fixa; sombras leves em vez de bordas pesadas; botões que
# "afundam" ao clicar (resposta imediata); nada de animação em coisas
# que você usa dezenas de vezes por dia.

CSS = """
:root {
  --ease-out: cubic-bezier(0.23, 1, 0.32, 1);
  --borda: #E3E7ED;
  --borda-suave: #EEF1F5;
  --texto: #0F172A;
  --texto-2: #475569;
  --texto-3: #64748B;
  --superficie: #FFFFFF;
  --fundo-suave: #F8FAFC;
  --azul: #2457E6;
  --sombra: 0 1px 2px rgba(15, 23, 42, 0.04), 0 1px 3px rgba(15, 23, 42, 0.06);
}

/* Estrutura da página */
[data-testid="stHeader"] { background: transparent; }
[data-testid="stMainBlockContainer"] { padding-top: 2rem; padding-bottom: 4rem; max-width: 1440px; }
.num, .pill, .kpi-valor, .resumo b { font-variant-numeric: tabular-nums; }

/* Cabeçalho da página */
.topo { display: flex; align-items: flex-end; justify-content: space-between; gap: 1rem;
        padding-bottom: 1.25rem; margin-bottom: 0.5rem; border-bottom: 1px solid var(--borda); }
.topo-sobre { font-size: 0.75rem; font-weight: 600; letter-spacing: 0.06em; text-transform: uppercase;
              color: var(--texto-3); margin-bottom: 0.25rem; }
.topo-titulo { font-size: 1.5rem; font-weight: 650; letter-spacing: -0.015em; color: var(--texto); line-height: 1.2; }
.topo-meta { font-size: 0.8125rem; color: var(--texto-3); }

/* Título de seção */
.secao { margin: 1rem 0 0.25rem; }
.secao-titulo { display: flex; align-items: center; gap: 0.5rem; font-size: 1rem; font-weight: 600; color: var(--texto); }
.secao-desc { font-size: 0.8125rem; color: var(--texto-3); margin-top: 0.125rem; }
.contador { font-size: 0.75rem; font-weight: 600; color: var(--texto-2); background: #E9EDF3;
            border-radius: 999px; padding: 0.0625rem 0.5rem; }
.rotulo-bloco { font-size: 0.6875rem; font-weight: 600; letter-spacing: 0.06em; text-transform: uppercase;
                color: var(--texto-3); margin-bottom: 0.25rem; }

/* Cards de números (KPIs) */
.kpis { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 0.75rem; margin: 0.5rem 0 0.25rem; }
@media (max-width: 900px) { .kpis { grid-template-columns: repeat(2, minmax(0, 1fr)); } }
.kpi { background: var(--superficie); border: 1px solid var(--borda); border-radius: 8px;
       box-shadow: var(--sombra); padding: 0.875rem 1rem; }
.kpi-rotulo { font-size: 0.75rem; font-weight: 500; color: var(--texto-3); }
.kpi-valor { font-size: 1.625rem; font-weight: 650; letter-spacing: -0.02em; color: var(--texto); line-height: 1.25; margin-top: 0.25rem; }
.kpi-detalhe { font-size: 0.75rem; color: var(--texto-3); margin-top: 0.125rem; }

/* Cartões (containers marcados com key) */
.st-key-barra_filtros, .st-key-painel_detalhes, .st-key-moldura_resultados {
  background: var(--superficie); border: 1px solid var(--borda); border-radius: 8px; box-shadow: var(--sombra);
}
.st-key-barra_filtros { padding: 0.75rem 1rem 0.875rem; }
.st-key-painel_detalhes { padding: 1.25rem 1.25rem 1rem; }
.st-key-moldura_resultados, .st-key-lista_resultados { gap: 0; overflow: hidden; }
.st-key-lista_resultados { overflow-y: auto; }

/* Lista de resultados da busca */
.st-key-cabecalho_resultados { background: var(--fundo-suave); padding: 0.5rem 1rem; border-bottom: 1px solid var(--borda); }
.th { font-size: 0.6875rem; font-weight: 600; letter-spacing: 0.05em; text-transform: uppercase; color: var(--texto-3); }
[class*="st-key-linha_"] { padding: 0.5rem 1rem; border-bottom: 1px solid var(--borda-suave);
                           transition: background-color 150ms ease; }
@media (hover: hover) and (pointer: fine) { [class*="st-key-linha_"]:hover { background: var(--fundo-suave); } }
[class*="st-key-linha_"] [data-testid="stMarkdownContainer"] p { margin: 0; }
.cel-nome { font-weight: 600; color: var(--texto); line-height: 1.3; }
.cel-meta { font-size: 0.75rem; color: var(--texto-3); margin-top: 0.125rem; }
.cel { font-size: 0.8125rem; color: var(--texto-2); line-height: 1.35; }
.cel a, .dl a, .cel-meta a { color: var(--azul); text-decoration: none; font-weight: 500; }
.cel a:hover, .dl a:hover, .cel-meta a:hover { text-decoration: underline; }
.cel a { display: inline-block; max-width: 100%; overflow: hidden; text-overflow: ellipsis;
         white-space: nowrap; vertical-align: bottom; }
.nowrap { white-space: nowrap; }
.estrela { color: #D97706; }
/* Telas menores: botões das linhas mostram só o ícone (o nome aparece ao passar o mouse) */
@media (max-width: 1440px) {
  [class*="st-key-fav_"] [data-testid="stMarkdownContainer"],
  [class*="st-key-disp_"] [data-testid="stMarkdownContainer"] { display: none; }
}
.muted { color: var(--texto-3); }

/* Etiquetas (pills) */
.pill { display: inline-flex; align-items: center; gap: 0.25rem; font-size: 0.75rem; font-weight: 600; line-height: 1;
        padding: 0.3125rem 0.5rem; border-radius: 999px; border: 1px solid transparent; white-space: nowrap; }
.pill-quente { background: #FFF4ED; color: #C2410C; border-color: #FED7AA; }
.pill-morno { background: #FEFCE8; color: #A16207; border-color: #FDE68A; }
.pill-frio { background: #F1F5F9; color: #475569; border-color: #E2E8F0; }
.pill-oportunidade { background: #ECFDF3; color: #067647; border-color: #ABEFC6; }
.pill-novo { background: #EFF4FF; color: #1D4ED8; border-color: #C7D7FE; }
.pill-contatado { background: #F4F3FF; color: #5925DC; border-color: #D9D6FE; }
.pill-respondeu { background: #FFF4ED; color: #C2410C; border-color: #FED7AA; }
.pill-negociando { background: #FEFCE8; color: #A16207; border-color: #FDE68A; }
.pill-fechado { background: #ECFDF3; color: #067647; border-color: #ABEFC6; }
.pill-descartado { background: #F1F5F9; color: #475569; border-color: #E2E8F0; }

/* Painel de detalhes */
.det-topo { display: flex; align-items: center; flex-wrap: wrap; gap: 0.5rem; }
.det-nome { font-size: 1.25rem; font-weight: 650; letter-spacing: -0.01em; color: var(--texto); margin-right: 0.25rem; }
.det-endereco { font-size: 0.8125rem; color: var(--texto-3); margin-top: 0.25rem; }
.dl { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 0.875rem 1.25rem; margin: 1rem 0 0.75rem; }
.dl dt { font-size: 0.6875rem; font-weight: 600; letter-spacing: 0.05em; text-transform: uppercase;
         color: var(--texto-3); margin-bottom: 0.125rem; }
.dl dd { margin: 0; font-size: 0.875rem; color: var(--texto); overflow-wrap: anywhere; }
.dl .largo { grid-column: 1 / -1; }
.dl .obs { white-space: pre-wrap; background: var(--fundo-suave); border: 1px solid var(--borda-suave);
           border-radius: 6px; padding: 0.5rem 0.625rem; }

/* Instagram */
.ig-origem { font-size: 0.8125rem; margin-left: 0.125rem; cursor: default; }
.sugestao { background: #FFFBEB; border: 1px solid #FDE68A; border-radius: 6px; padding: 0.5rem 0.75rem;
            font-size: 0.875rem; color: var(--texto); margin-bottom: 0.5rem; }
.sugestao a { color: var(--azul); font-weight: 600; text-decoration: none; }
.sugestao a:hover { text-decoration: underline; }
.sugestao-nota { font-size: 0.75rem; color: var(--texto-3); margin-top: 0.125rem; }
.ig-tempo { font-size: 0.8125rem; color: var(--texto-2); background: var(--fundo-suave);
  border: 1px solid var(--borda-suave); border-radius: 6px; padding: 0.5rem 0.75rem; margin: 0.25rem 0 0.5rem;
  line-height: 1.6; }
.ig-tempo .ig-seta { color: var(--texto-3); margin: 0 0.25rem; }
.ig-tempo-meta { font-size: 0.75rem; color: var(--texto-3); margin-top: 0.25rem; }
.ig-tempo.compacto { font-size: 0.75rem; padding: 0.375rem 0.5rem; margin: 0; }
.st-key-revisao_ig { border: 1px solid var(--borda); border-radius: 8px; background: var(--superficie);
  box-shadow: var(--sombra); padding: 0.875rem 1rem; margin: 0.5rem 0; }
.revisao-linha { border-top: 1px solid var(--borda-suave); }

/* Estado vazio */
.vazio { border: 1px dashed #CBD3DE; border-radius: 8px; padding: 1.75rem 1rem; text-align: center;
         background: var(--superficie); color: var(--texto-3); font-size: 0.875rem; }
.vazio b { display: block; color: var(--texto); font-size: 0.9375rem; margin-bottom: 0.25rem; }

/* Botões: resposta imediata ao clique */
[data-testid^="stBaseButton"], [data-testid^="stBaseLinkButton"] {
  font-weight: 500;
  transition: transform 160ms var(--ease-out), background-color 150ms ease, border-color 150ms ease, color 150ms ease;
}
[data-testid^="stBaseButton"]:active:not(:disabled), [data-testid^="stBaseLinkButton"]:active {
  transform: scale(0.97);
}
/* Remover dos favoritos: ação destrutiva em vermelho */
[class*="st-key-remover_"] button { color: #B42318; border-color: #FECDCA; }
@media (hover: hover) and (pointer: fine) {
  [class*="st-key-remover_"] button:hover { color: #912018; background: #FEF3F2; border-color: #FDA29B; }
}
.st-key-btn_confirmar_remocao button, .st-key-btn_confirmar_limpeza button,
.st-key-btn_confirmar_remocao_ig button {
  background: #D92D20; border-color: #D92D20; color: #FFFFFF;
}

/* Barra lateral */
.marca { display: flex; align-items: center; gap: 0.625rem; margin: -0.5rem 0 1.25rem; }
.marca-icone { width: 32px; height: 32px; border-radius: 8px; background: linear-gradient(135deg, #4C7DFF, #2457E6);
               color: #FFFFFF; display: grid; place-items: center; font-weight: 700; font-size: 0.9375rem; }
.marca-nome { font-weight: 650; color: #F8FAFC; font-size: 0.9375rem; line-height: 1.2; }
.marca-sub { font-size: 0.75rem; color: #7C8BA5; }
.lateral-rotulo { font-size: 0.6875rem; font-weight: 600; letter-spacing: 0.06em; text-transform: uppercase;
                  color: #7C8BA5; margin: 0.25rem 0 0.5rem; }
.lateral-nota { font-size: 0.75rem; color: #7C8BA5; line-height: 1.45; }
.resumo { border: 1px solid #25314A; background: #111A2B; border-radius: 8px; padding: 0.75rem 0.875rem; margin-top: 0.25rem; }
.resumo-busca { font-size: 0.8125rem; font-weight: 600; color: #F1F5F9; margin-bottom: 0.5rem; }
.resumo-linha { display: flex; justify-content: space-between; font-size: 0.8125rem; color: #A9B6CC; padding: 0.1875rem 0; }
.resumo-linha b { color: #F8FAFC; font-weight: 600; }
.resumo-linha.destaque { border-top: 1px solid #25314A; margin-top: 0.25rem; padding-top: 0.4375rem; color: #E2E8F0; }
.resumo-linha.destaque b { color: #8FB0FF; }
.resumo-rodape { font-size: 0.6875rem; color: #7C8BA5; margin-top: 0.375rem; line-height: 1.4; }
.resumo-ig { font-size: 0.75rem; color: #CBD5E1; margin-top: 0.5rem; padding-top: 0.4375rem; border-top: 1px solid #25314A; line-height: 1.5; }

/* Quem prefere menos movimento (configuração do sistema) */
@media (prefers-reduced-motion: reduce) {
  [data-testid^="stBaseButton"], [data-testid^="stBaseLinkButton"] { transition: background-color 150ms ease, border-color 150ms ease, color 150ms ease; }
  [data-testid^="stBaseButton"]:active:not(:disabled), [data-testid^="stBaseLinkButton"]:active { transform: none; }
}
"""


def aplicar_estilo() -> None:
    st.html(f"<style>{CSS}</style>")


# ---------------------------------------------------------------------
# Dados dos favoritos: leitura com cache
# ---------------------------------------------------------------------

@st.cache_data(ttl=600, show_spinner="Carregando seus leads...")
def carregar_leads() -> pd.DataFrame:
    """
    Lê todos os leads favoritos do Supabase e devolve uma tabela.
    O resultado fica guardado (cache) por até 10 minutos, ou até
    chamarmos limpar_cache() depois de favoritar, salvar ou remover.
    """
    df = pd.DataFrame(database.listar_todos_leads(), columns=COLUNAS)

    # Converte os tipos, aceitando valores vazios sem dar erro
    df["nota_google"] = pd.to_numeric(df["nota_google"], errors="coerce")
    for coluna in ("total_avaliacoes", "score_oportunidade"):
        df[coluna] = pd.to_numeric(df[coluna], errors="coerce").astype("Int64")
    df["tem_site"] = df["tem_site"].eq(True)
    df["status"] = df["status"].fillna("novo")
    for coluna in ("created_at", "updated_at", "instagram_buscado_em"):
        df[coluna] = pd.to_datetime(
            df[coluna], utc=True, errors="coerce", format="ISO8601"
        ).dt.tz_convert("America/Sao_Paulo")

    # Leads antigos sem score (vazio ou 0): calcula na hora, só para exibir
    if not df.empty:
        calculado = pd.Series(
            [calcular_score(linha) for linha in df.to_dict("records")],
            index=df.index, dtype="Int64",
        )
        sem_score = df["score_oportunidade"].fillna(0) <= 0
        df.loc[sem_score, "score_oportunidade"] = calculado[sem_score]
    return df


def limpar_cache() -> None:
    """Força a tela a buscar dados novos no Supabase na próxima vez."""
    carregar_leads.clear()
    # Muda a "versão" para a tabela recomeçar sem linha marcada
    st.session_state["versao_dados"] = st.session_state.get("versao_dados", 0) + 1


# ---------------------------------------------------------------------
# Funções de apoio
# ---------------------------------------------------------------------

def vazio(valor) -> bool:
    """True se o valor estiver vazio (None, NaN, texto em branco)."""
    if valor is None:
        return True
    if isinstance(valor, str):
        return not valor.strip()
    if isinstance(valor, (list, tuple, dict)):
        return len(valor) == 0
    try:
        return bool(pd.isna(valor))
    except (TypeError, ValueError):
        return False


def esc(texto) -> str:
    """Protege textos vindos do Google/banco antes de colocar no HTML."""
    return html.escape("" if texto is None else str(texto), quote=True)


def url_segura(url) -> bool:
    """Só aceita links http/https (evita links perigosos no HTML)."""
    return not vazio(url) and str(url).lower().startswith(("http://", "https://"))


def sem_acento(texto: str) -> str:
    """'Psicóloga São' -> 'psicologa sao' (para buscar sem ligar p/ acento)."""
    texto = unicodedata.normalize("NFKD", texto or "")
    return "".join(c for c in texto if not unicodedata.combining(c)).lower()


def local(cidade, uf) -> str:
    """'Curitiba', 'PR' -> 'Curitiba - PR' (só a cidade se não houver UF)."""
    cidade = "" if vazio(cidade) else str(cidade)
    uf = "" if vazio(uf) else str(uf)
    if cidade and uf:
        return f"{cidade} - {uf}"
    return cidade or uf or "-"


def mensagem_erro_supabase(erro: Exception, acao: str) -> str:
    """Mensagem amigável para erros ao gravar no Supabase."""
    if database.falta_coluna_cascata(erro) or database.violou_regra_origem(erro):
        return (
            f"Não foi possível {acao}: falta atualizar o banco para a cascata do Instagram. "
            "Rode o arquivo sql/adicionar_colunas_instagram_cascata.sql no SQL Editor do "
            "Supabase (veja o aviso no topo)."
        )
    if database.falta_coluna_uf(erro):
        return (
            f"Não foi possível {acao}: falta a coluna 'uf' no banco. Rode o arquivo "
            "sql/adicionar_coluna_uf.sql no SQL Editor do Supabase (veja o aviso no topo)."
        )
    if database.falta_coluna(erro):
        return (
            f"Não foi possível {acao}: faltam as colunas do Instagram no banco. Rode o "
            "arquivo sql/adicionar_colunas_instagram.sql no SQL Editor do Supabase "
            "(veja o aviso no topo)."
        )
    return f"Não foi possível {acao} no Supabase ({type(erro).__name__}). Tente de novo."


def rotulo_status(status: str) -> str:
    return ROTULOS_STATUS.get(status, str(status).capitalize())


def dominio(url: str) -> str:
    """'https://www.site.com.br/contato' -> 'site.com.br'."""
    host = urlparse(url if "://" in url else f"https://{url}").netloc
    return host.removeprefix("www.") or url


def formatar_nota(nota) -> str:
    return "-" if vazio(nota) else f"{float(nota):.1f}".replace(".", ",")


def formatar_inteiro(numero) -> str:
    """1163 -> '1.163'."""
    return "-" if vazio(numero) else f"{int(numero):,}".replace(",", ".")


def formatar_data(valor) -> str:
    return "-" if vazio(valor) else valor.strftime("%d/%m/%Y %H:%M")


def porcentagem(parte: int, total: int) -> str:
    return f"{round(100 * parte / total)}%" if total else "0%"


def numero_whatsapp(telefone) -> str | None:
    """
    Converte o telefone para o formato do WhatsApp: só dígitos e com 55
    (código do Brasil) na frente. Ex: '(41) 99282-2125' -> '5541992822125'.
    Devolve None se não houver telefone ou se ele estiver incompleto.
    """
    if vazio(telefone):
        return None
    digitos = re.sub(r"\D", "", str(telefone)).lstrip("0")
    if digitos.startswith("55") and len(digitos) >= 12:
        return digitos
    if len(digitos) in (10, 11):  # DDD + número
        return "55" + digitos
    return None


def mensagem_abordagem(lead: dict) -> str:
    """Monta uma primeira mensagem de WhatsApp com o nome do negócio."""
    nome = lead.get("nome") or "vocês"
    if lead.get("tem_site") and not e_rede_social(lead.get("website")):
        meio = (
            "vi que vocês já têm um site. Trabalho com criação de sites para "
            "pequenos negócios e tenho algumas ideias para deixá-lo mais "
            "moderno e trazer mais clientes pelo Google."
        )
    else:
        meio = (
            "notei que vocês ainda não têm um site. Eu crio sites "
            "profissionais para pequenos negócios, que ajudam a ser "
            "encontrado no Google e a atrair mais clientes."
        )
    return (
        f"Olá! Tudo bem? Vi o perfil de {nome} no Google Maps e {meio} "
        "Posso te mostrar uma ideia de como ficaria, sem compromisso?"
    )


# ---------------------------------------------------------------------
# Pedaços de HTML reutilizados
# ---------------------------------------------------------------------

def html_score(score) -> str:
    """Etiqueta do score, ex: '🔥 95' em laranja."""
    if vazio(score):
        return '<span class="pill pill-frio">-</span>'
    emoji, nome = classificar(score)
    return (
        f'<span class="pill pill-{nome.lower()}" title="{nome}">'
        f'{emoji} {int(score)}</span>'
    )


def html_status(status: str) -> str:
    classe = status if status in ROTULOS_STATUS else "novo"
    return f'<span class="pill pill-{classe}">{esc(rotulo_status(status))}</span>'


def html_site(url) -> str:
    """Link do site (só o domínio) ou a etiqueta verde 'Sem site'."""
    if vazio(url):
        return '<span class="pill pill-oportunidade">Sem site</span>'
    if not url_segura(url):
        return f'<span class="cel">{esc(url)}</span>'
    link = f'<a href="{esc(url)}" target="_blank" rel="noopener">{esc(dominio(url))}</a>'
    if e_rede_social(url):
        return f'<div class="cel">{link}<div class="cel-meta">só rede social</div></div>'
    return f'<div class="cel">{link}</div>'


def link_instagram(usuario: str) -> str:
    return (
        f'<a href="{esc(instagram.link_perfil(usuario))}" target="_blank" '
        f'rel="noopener">@{esc(usuario)}</a>'
    )


def html_instagram(usuario, origem, sugerido=None, status=None, confianca=None) -> str:
    """'@usuario' clicável + ícone da origem, '💡 @sugestão', 'não encontrado'..."""
    if not vazio(usuario):
        icone = instagram.ICONES_ORIGEM.get(origem, "")
        explicacao = instagram.EXPLICACAO_ORIGEM.get(origem, "")
        if origem == instagram.ORIGEM_BUSCA and not vazio(confianca):
            explicacao += f" · confiança {int(confianca)}"
        marca = f' <span class="ig-origem" title="{esc(explicacao)}">{icone}</span>' if icone else ""
        return f'<div class="cel">{link_instagram(usuario)}{marca}</div>'
    if not vazio(sugerido):
        nota = f" · confiança {int(confianca)}" if not vazio(confianca) else ""
        return (
            f'<div class="cel">💡 {link_instagram(sugerido)}'
            f'<div class="cel-meta">sugestão{nota}, confirme ao favoritar</div></div>'
        )
    if status == instagram.STATUS_PENDENTE:
        return '<div class="cel muted">⏳ pendente</div>'
    if status == instagram.STATUS_NAO_ENCONTRADO:
        return '<div class="cel muted">não encontrado</div>'
    return '<div class="cel muted">—</div>'


def rotulo_origem_instagram(usuario, origem, sugerido, status=None) -> str:
    """Texto curto para a tabela: '✅ confirmado', '🔎 busca', '💡 sugestão pendente'..."""
    partes = []
    if not vazio(usuario) and origem in instagram.ICONES_ORIGEM:
        partes.append(f"{instagram.ICONES_ORIGEM[origem]} {instagram.NOMES_ORIGEM[origem]}")
    if not vazio(sugerido):
        partes.append("💡 sugestão pendente" if not partes else "💡")
    if not partes and status == instagram.STATUS_PENDENTE:
        partes.append("⏳ pendente")
    elif not partes and status == instagram.STATUS_NAO_ENCONTRADO:
        partes.append("não encontrado")
    return " · ".join(partes)


def cabecalho_secao(titulo: str, descricao: str = "", contador: int | None = None) -> None:
    badge = f'<span class="contador num">{contador}</span>' if contador is not None else ""
    desc = f'<div class="secao-desc">{esc(descricao)}</div>' if descricao else ""
    st.markdown(
        f'<div class="secao"><div class="secao-titulo">{esc(titulo)}{badge}</div>{desc}</div>',
        unsafe_allow_html=True,
    )


def estado_vazio(titulo: str, texto: str) -> None:
    st.markdown(
        f'<div class="vazio"><b>{esc(titulo)}</b>{esc(texto)}</div>',
        unsafe_allow_html=True,
    )


# ---------------------------------------------------------------------
# Barra lateral: nova busca + configurações
# ---------------------------------------------------------------------

def barra_lateral() -> None:
    with st.sidebar:
        st.markdown(
            '<div class="marca"><div class="marca-icone">P</div><div>'
            '<div class="marca-nome">Prospecção</div>'
            '<div class="marca-sub">Leads para criação de sites</div>'
            "</div></div>",
            unsafe_allow_html=True,
        )
        st.markdown('<div class="lateral-rotulo">Nova busca</div>', unsafe_allow_html=True)

        escolha = st.selectbox("Nicho", NICHOS_SUGERIDOS + [OPCAO_OUTRO])
        if escolha == OPCAO_OUTRO:
            nicho = st.text_input("Digite o nicho", placeholder="ex: fisioterapeuta")
        else:
            nicho = escolha

        cidade, uf = campos_estado_cidade()

        quantidade = st.number_input(
            "Quantidade de leads",
            min_value=1,
            max_value=LIMITE_MAXIMO_LEADS,
            value=LIMITE_MAXIMO_LEADS,
            step=1,
            help=f"De 1 a {LIMITE_MAXIMO_LEADS}. Cada busca faz uma única consulta ao Google.",
        )

        if st.button("Buscar leads", type="primary", icon=":material/search:", width="stretch"):
            if st.session_state.get("resultados"):
                # Ainda há resultados sem avaliar: pede confirmação antes
                st.session_state["busca_pendente"] = (nicho, cidade, uf, quantidade)
            else:
                executar_busca(nicho, cidade, uf, quantidade)

        confirmar_substituicao()
        mostrar_resumo_busca()

        st.markdown(
            '<div class="lateral-nota">A busca não salva nada no banco. Só os '
            "leads que você favoritar vão para <b>Meus leads</b>.</div>",
            unsafe_allow_html=True,
        )
        st.divider()
        configuracoes()


def limpar_cidade_escolhida() -> None:
    """Callback: ao trocar o estado, a cidade escolhida é apagada."""
    st.session_state["cidade_busca"] = None


def campos_estado_cidade() -> tuple[str, str]:
    """
    Selects de Estado e Cidade com os dados do IBGE. Se o IBGE estiver fora
    do ar, troca por campos de digitação, para o sistema nunca travar.
    Devolve (cidade, uf).
    """
    try:
        estados = localidades.listar_estados()
    except localidades.ErroIBGE:
        st.warning("Não consegui carregar os estados do IBGE. Escolha a UF e digite a cidade.")
        uf = st.selectbox(
            "Estado", localidades.SIGLAS_UF, index=None,
            placeholder="Selecione a UF", key="uf_manual",
        )
        cidade = st.text_input("Cidade", placeholder="ex: Curitiba", key="cidade_manual")
        return cidade, uf or ""

    nomes = {estado["sigla"]: estado["nome"] for estado in estados}
    uf = st.selectbox(
        "Estado",
        list(nomes),
        index=None,
        placeholder="Selecione o estado",
        format_func=lambda sigla: f"{nomes[sigla]} ({sigla})",
        key="uf_busca",
        on_change=limpar_cidade_escolhida,
    )

    if not uf:
        st.selectbox(
            "Cidade", [], index=None, disabled=True,
            placeholder="Escolha o estado primeiro", key="cidade_bloqueada",
        )
        return "", ""

    try:
        cidades = localidades.listar_municipios(uf)
    except localidades.ErroIBGE:
        st.warning(f"Não consegui carregar as cidades de {uf} pelo IBGE. Digite a cidade.")
        cidade = st.text_input("Cidade", placeholder="ex: Curitiba", key="cidade_manual")
        return cidade, uf

    cidade = st.selectbox(
        "Cidade",
        cidades,
        index=None,
        placeholder="Digite para procurar",
        key="cidade_busca",
    )
    return cidade or "", uf


def executar_busca(nicho: str, cidade: str, uf: str, quantidade: int) -> None:
    """Busca no Google e guarda os resultados SÓ na memória da tela."""
    if not (nicho or "").strip():
        st.session_state["resumo_busca"] = ("aviso", "Preencha o nicho.")
        return
    if not (cidade or "").strip() or not uf:
        st.session_state["resumo_busca"] = ("aviso", "Escolha o estado e a cidade.")
        return

    barra = st.progress(0.0, text=f"Buscando “{nicho}” em {cidade} - {uf} no Google...")

    def ao_progredir(feitos: int, total: int) -> None:
        barra.progress(feitos / total, text=f"Procurando Instagram: {feitos} de {total}")

    try:
        resultado = buscar_leads(nicho, cidade, uf, quantidade, ao_progredir=ao_progredir)
    except ErroBusca as erro:
        # Mensagens já em português e sem chaves (vêm do módulo de busca)
        st.session_state["resumo_busca"] = ("erro", str(erro))
        return
    except Exception as erro:  # noqa: BLE001 - nunca deixar o app quebrar
        st.session_state["resumo_busca"] = (
            "erro",
            f"Erro inesperado durante a busca ({type(erro).__name__}). Tente de novo.",
        )
        return
    finally:
        barra.empty()

    st.session_state["resultados"] = resultado.pop("leads")
    st.session_state["resumo_busca"] = ("ok", resultado)
    if resultado.get("instagram_favoritos"):
        limpar_cache()  # algum favorito ganhou Instagram: Meus leads precisa recarregar


def confirmar_substituicao() -> None:
    """Aviso antes de trocar uma lista que ainda tem resultados sem avaliar."""
    pendente = st.session_state.get("busca_pendente")
    if not pendente:
        return
    restantes = len(st.session_state.get("resultados") or [])
    nicho, cidade, uf, quantidade = pendente

    st.warning(
        f"Você ainda tem **{restantes}** resultado(s) sem avaliar. "
        f"A busca por “{nicho}” em {local(cidade, uf)} vai substituir essa lista."
    )
    c1, c2 = st.columns(2)
    if c1.button("Substituir", type="primary", width="stretch"):
        st.session_state["busca_pendente"] = None
        executar_busca(nicho, cidade, uf, quantidade)
        st.rerun()
    if c2.button("Cancelar", width="stretch"):
        st.session_state["busca_pendente"] = None
        st.rerun()


def mostrar_resumo_busca() -> None:
    """Resumo (ou erro) da última busca."""
    resumo = st.session_state.get("resumo_busca")
    if not resumo:
        return
    tipo, conteudo = resumo
    if tipo == "ok":
        encontrados = conteudo.get("encontrados", 0)
        pedidos = conteudo.get("pedidos", encontrados)
        ocultados = conteudo.get("ocultados", 0)
        novos = conteudo.get("novos", 0)

        # Explica por que a lista pode ter menos leads do que o pedido
        notas = []
        if encontrados < pedidos:
            notas.append(f"O Google só tinha {encontrados} resultado(s) para esta busca.")
        if ocultados:
            notas.append(f"{ocultados} já estava(m) nos seus favoritos e foi(ram) ocultado(s).")
        if conteudo.get("instagram_favoritos"):
            notas.append(
                f"Instagram atualizado em {conteudo['instagram_favoritos']} favorito(s) já salvo(s)."
            )
        rodape = "".join(f'<div class="resumo-rodape">{esc(n)}</div>' for n in notas)

        linhas = [
            ("Pedidos", pedidos, ""),
            ("Encontrados no Google", encontrados, ""),
            ("Já nos favoritos (ocultados)", ocultados, ""),
            ("Novos para avaliar", novos, " destaque"),
        ]
        corpo = "".join(
            f'<div class="resumo-linha{classe}"><span>{rotulo}</span><b>{valor}</b></div>'
            for rotulo, valor, classe in linhas
        )
        resumo_ig = conteudo.get("instagram") or {}
        linha_ig = instagram.texto_resumo(resumo_ig)
        if linha_ig:
            rodape = f'<div class="resumo-ig">{esc(linha_ig)}</div>' + rodape
        st.markdown(
            f'<div class="resumo"><div class="resumo-busca">{esc(conteudo["busca"])}</div>'
            f"{corpo}{rodape}</div>",
            unsafe_allow_html=True,
        )
        for aviso in instagram.avisos_do_resumo(resumo_ig):
            st.warning(aviso)
    elif tipo == "aviso":
        st.warning(conteudo)
    else:
        st.error(conteudo)


def configuracoes() -> None:
    """Seção recolhível com a limpeza dos leads do fluxo antigo."""
    confirmando = "limpeza_qtd" in st.session_state
    with st.expander("Configurações", icon=":material/settings:", expanded=confirmando):
        st.markdown("**Limpar leads antigos não trabalhados**")
        st.caption(
            "Apaga os leads salvos pelo fluxo antigo que continuam com status "
            "Novo e sem observações. Leads com outro status, com observações "
            "ou favoritados agora são mantidos."
        )

        if not confirmando:
            if st.button("Limpar leads antigos não trabalhados", icon=":material/delete_sweep:", width="stretch"):
                try:
                    st.session_state["limpeza_qtd"] = database.contar_leads_antigos_nao_trabalhados()
                except Exception as erro:  # noqa: BLE001
                    st.error(f"Não foi possível consultar o Supabase ({type(erro).__name__}).")
                    return
                st.rerun()
            return

        qtd = st.session_state["limpeza_qtd"]
        if qtd == 0:
            st.info("Nenhum lead antigo para limpar.")
            if st.button("OK", width="stretch"):
                st.session_state.pop("limpeza_qtd", None)
                st.rerun()
            return

        st.warning(f"**{qtd}** lead(s) serão apagados para sempre. Confirma?")
        c1, c2 = st.columns(2)
        if c1.button("Sim, apagar", key="btn_confirmar_limpeza", width="stretch"):
            try:
                apagados = database.apagar_leads_antigos_nao_trabalhados()
            except Exception as erro:  # noqa: BLE001
                st.error(f"Não foi possível apagar no Supabase ({type(erro).__name__}).")
                return
            st.session_state.pop("limpeza_qtd", None)
            st.session_state["lead_id"] = None
            limpar_cache()
            st.session_state["aviso"] = f"{apagados} lead(s) antigo(s) apagado(s)."
            st.rerun()
        if c2.button("Cancelar", key="cancelar_limpeza", width="stretch"):
            st.session_state.pop("limpeza_qtd", None)
            st.rerun()


# ---------------------------------------------------------------------
# Resultados da busca (memória da tela): favoritar / dispensar
# ---------------------------------------------------------------------
# As funções abaixo são "callbacks": rodam assim que o botão é clicado,
# antes de a tela ser redesenhada. Por isso a lista já aparece atualizada.

def _tirar_dos_resultados(place_ids: set[str]) -> None:
    st.session_state["resultados"] = [
        lead for lead in st.session_state.get("resultados") or []
        if lead["place_id"] not in place_ids
    ]


def favoritar(place_id: str) -> None:
    """Salva o lead no Supabase (status 'novo') e tira da lista."""
    lead = next(
        (l for l in st.session_state.get("resultados") or [] if l["place_id"] == place_id),
        None,
    )
    if lead is None:
        return
    try:
        salvo = database.inserir_lead({**lead, "status": "novo"})
    except Exception as erro:  # noqa: BLE001
        st.session_state["erro_acao"] = mensagem_erro_supabase(
            erro, f"favoritar “{lead['nome'] or 'o lead'}”"
        )
        return
    _tirar_dos_resultados({place_id})
    limpar_cache()
    nome = lead["nome"] or "Lead"
    st.session_state["aviso"] = (
        f"“{nome}” adicionado a Meus leads." if salvo
        else f"“{nome}” já estava em Meus leads."
    )


def favoritar_quentes() -> None:
    """Favorita de uma vez todos os resultados com score 70 ou mais."""
    quentes = [
        l for l in st.session_state.get("resultados") or []
        if l["score_oportunidade"] >= SCORE_QUENTE
    ]
    if not quentes:
        return
    try:
        salvos = database.inserir_leads_em_lote([{**l, "status": "novo"} for l in quentes])
    except Exception as erro:  # noqa: BLE001
        st.session_state["erro_acao"] = mensagem_erro_supabase(erro, "favoritar os leads quentes")
        return
    _tirar_dos_resultados({l["place_id"] for l in quentes})
    limpar_cache()
    st.session_state["aviso"] = f"{salvos} lead(s) quente(s) adicionado(s) a Meus leads."


def dispensar(place_id: str) -> None:
    """Tira o lead da lista. Não grava nada no banco."""
    _tirar_dos_resultados({place_id})


def dispensar_todos() -> None:
    qtd = len(st.session_state.get("resultados") or [])
    st.session_state["resultados"] = []
    st.session_state["aviso"] = f"{qtd} resultado(s) dispensado(s)."


def secao_resultados() -> None:
    resultados = st.session_state.get("resultados")
    if resultados is None:
        return  # ainda não buscou nada nesta sessão

    quentes = sum(1 for l in resultados if l["score_oportunidade"] >= SCORE_QUENTE)

    topo, acoes = st.columns([1.5, 3], vertical_alignment="bottom")
    with topo:
        cabecalho_secao(
            "Resultados da busca",
            "Não salvos. Favorite os que interessam; dispense o resto.",
            len(resultados),
        )
    if resultados:
        b1, b2 = acoes.columns([1.4, 1])
        b1.button(
            f"Favoritar todos os quentes ({SCORE_QUENTE}+) · {quentes}",
            icon=":material/star:",
            on_click=favoritar_quentes,
            disabled=quentes == 0,
            width="stretch",
        )
        b2.button(
            "Dispensar todos os restantes",
            icon=":material/close:",
            on_click=dispensar_todos,
            width="stretch",
        )

    if not resultados:
        estado_vazio("Tudo avaliado", "Faça uma nova busca na barra lateral.")
        return

    with st.container(key="moldura_resultados"):
        with st.container(key="cabecalho_resultados"):
            titulos = ["Score", "Negócio", "Telefone", "Site", "Instagram", "Avaliação", "", ""]
            for coluna, titulo in zip(st.columns(COLUNAS_RESULTADO), titulos):
                coluna.markdown(f'<div class="th">{titulo}</div>', unsafe_allow_html=True)

        # Lista com rolagem própria, para "Meus leads" continuar perto
        altura = 520 if len(resultados) > 9 else "content"
        with st.container(height=altura, border=False, key="lista_resultados"):
            for lead in resultados:
                linha_resultado(lead)


def linha_resultado(lead: dict) -> None:
    """Uma linha da lista de resultados, com os botões Favoritar/Dispensar."""
    pid = lead["place_id"]
    with st.container(key=f"linha_{pid}"):
        cols = st.columns(COLUNAS_RESULTADO, vertical_alignment="center")

        maps = ""
        if url_segura(lead["link_google_maps"]):
            maps = (
                f' · <a href="{esc(lead["link_google_maps"])}" target="_blank" '
                'rel="noopener">Google Maps ↗</a>'
            )

        cols[0].markdown(html_score(lead["score_oportunidade"]), unsafe_allow_html=True)
        cols[1].markdown(
            f'<div class="cel-nome">{esc(lead["nome"] or "(sem nome)")}</div>'
            f'<div class="cel-meta">{esc(lead["nicho"])} · '
            f'{esc(local(lead["cidade"], lead.get("uf")))}{maps}</div>',
            unsafe_allow_html=True,
        )
        cols[2].markdown(
            f'<div class="cel num nowrap">{esc(lead["telefone"] or "—")}</div>', unsafe_allow_html=True
        )
        cols[3].markdown(html_site(lead["website"]), unsafe_allow_html=True)
        cols[4].markdown(
            html_instagram(
                lead.get("instagram"), lead.get("instagram_origem"), lead.get("instagram_sugerido"),
                lead.get("instagram_status"), lead.get("instagram_confianca"),
            ),
            unsafe_allow_html=True,
        )
        cols[5].markdown(
            f'<div class="cel num nowrap"><span class="estrela">★</span> {formatar_nota(lead["nota_google"])}'
            f' <span class="muted">· {formatar_inteiro(lead["total_avaliacoes"])}</span></div>',
            unsafe_allow_html=True,
        )

        cols[6].button(
            "Favoritar", key=f"fav_{pid}", icon=":material/star:", help="Favoritar",
            on_click=favoritar, args=(pid,), type="primary", width="stretch",
        )
        cols[7].button(
            "Dispensar", key=f"disp_{pid}", icon=":material/close:", help="Dispensar",
            on_click=dispensar, args=(pid,), width="stretch",
        )


# ---------------------------------------------------------------------
# Meus leads (favoritos salvos no Supabase)
# ---------------------------------------------------------------------

def cards_resumo(df: pd.DataFrame) -> None:
    """Os 4 números do topo (sempre sobre TODOS os favoritos)."""
    total = len(df)
    sem_site = int((~df["tem_site"]).sum())
    contatados = int(df["status"].isin(STATUS_JA_CONTATADOS).sum())
    fechados = int((df["status"] == "fechado").sum())

    cards = [
        ("Favoritos", total, "leads no seu funil"),
        ("Sem site", sem_site, f"{porcentagem(sem_site, total)} dos favoritos"),
        ("Contatados", contatados, f"{porcentagem(contatados, total)} já abordados"),
        ("Fechados", fechados, f"{porcentagem(fechados, contatados)} dos contatados"),
    ]
    blocos = "".join(
        f'<div class="kpi"><div class="kpi-rotulo">{rotulo}</div>'
        f'<div class="kpi-valor">{formatar_inteiro(valor)}</div>'
        f'<div class="kpi-detalhe">{detalhe}</div></div>'
        for rotulo, valor, detalhe in cards
    )
    st.markdown(f'<div class="kpis">{blocos}</div>', unsafe_allow_html=True)


def area_filtros(df: pd.DataFrame) -> dict:
    """Desenha os filtros e devolve o que foi escolhido."""
    nichos = sorted(df["nicho"].dropna().unique())
    ufs = sorted(df["uf"].dropna().unique())

    # Nome do estado (ex: "Paraná (PR)") quando o IBGE responde; senão, só a sigla
    try:
        nomes_uf = {e["sigla"]: e["nome"] for e in localidades.listar_estados()}
    except localidades.ErroIBGE:
        nomes_uf = {}

    def rotulo_uf(sigla: str) -> str:
        if sigla == TODOS:
            return sigla
        return f"{nomes_uf[sigla]} ({sigla})" if sigla in nomes_uf else sigla

    with st.container(key="barra_filtros"):
        c1, c2, c3, c4, c5 = st.columns([1.5, 1.7, 1.8, 1.5, 1.6], vertical_alignment="bottom")
        nicho = c1.selectbox("Nicho", [TODOS] + nichos)
        uf = c2.selectbox("Estado", [TODOS] + ufs, format_func=rotulo_uf)

        # Cidades: só as do estado escolhido (a chave muda junto com o
        # estado, então a cidade volta para "Todos" ao trocar de estado)
        base = df if uf == TODOS else df[df["uf"] == uf]
        cidades = sorted(base["cidade"].dropna().unique())
        cidade = c3.selectbox("Cidade", [TODOS] + cidades, key=f"filtro_cidade_{uf}")

        status = c4.selectbox(
            "Status", [TODOS] + database.STATUS_VALIDOS,
            format_func=lambda s: s if s == TODOS else rotulo_status(s),
        )
        filtro_instagram = c5.selectbox(
            "Instagram",
            [TODOS, FILTRO_IG_TEM, FILTRO_IG_NAO_TEM, FILTRO_IG_SUGESTAO,
             FILTRO_IG_NAO_ENCONTRADO, FILTRO_IG_PENDENTE],
            help="Tem: Instagram aceito · Sugestão pendente: achado pela busca com confiança "
            "média, esperando você confirmar · Não encontrado: nenhuma fonte achou · "
            "Pendente: a busca na Brave ainda não rodou (limite, cota ou erro).",
        )
        d1, d2, _ = st.columns([3.3, 1.5, 3.3], vertical_alignment="bottom")
        nome = d1.text_input("Buscar por nome", placeholder="ex: studio", icon=":material/search:")
        so_sem_site = d2.toggle("Só sem site")

    return {
        "nicho": nicho,
        "uf": uf,
        "cidade": cidade,
        "status": status,
        "instagram": filtro_instagram,
        "nome": nome.strip(),
        "so_sem_site": so_sem_site,
    }


def aplicar_filtros(df: pd.DataFrame, filtros: dict) -> pd.DataFrame:
    """Aplica os filtros e ordena: score e depois número de avaliações."""
    if filtros["nicho"] != TODOS:
        df = df[df["nicho"] == filtros["nicho"]]
    if filtros["uf"] != TODOS:
        df = df[df["uf"] == filtros["uf"]]
    if filtros["cidade"] != TODOS:
        df = df[df["cidade"] == filtros["cidade"]]
    if filtros["status"] != TODOS:
        df = df[df["status"] == filtros["status"]]
    if filtros["so_sem_site"]:
        df = df[~df["tem_site"]]
    tem_instagram = df["instagram"].map(lambda v: not vazio(v))
    if filtros["instagram"] == FILTRO_IG_TEM:
        df = df[tem_instagram]
    elif filtros["instagram"] == FILTRO_IG_NAO_TEM:
        df = df[~tem_instagram]
    elif filtros["instagram"] == FILTRO_IG_SUGESTAO:
        df = df[df["instagram_sugerido"].map(lambda v: not vazio(v))]
    elif filtros["instagram"] == FILTRO_IG_NAO_ENCONTRADO:
        df = df[~tem_instagram & (df["instagram_status"] == instagram.STATUS_NAO_ENCONTRADO)]
    elif filtros["instagram"] == FILTRO_IG_PENDENTE:
        df = df[~tem_instagram & (df["instagram_status"] == instagram.STATUS_PENDENTE)]
    if filtros["nome"]:
        termo = sem_acento(filtros["nome"])
        df = df[df["nome"].fillna("").map(sem_acento).str.contains(termo, regex=False)]

    return df.sort_values(
        ["score_oportunidade", "total_avaliacoes"],
        ascending=False,
        na_position="last",
    ).reset_index(drop=True)


def ao_selecionar_linha(chave_tabela: str, ids_exibidos: list[int]) -> None:
    """
    Chamada quando você marca/desmarca uma linha da tabela.
    Guarda o id do lead escolhido para o painel de detalhes.
    """
    linhas = st.session_state[chave_tabela].selection.rows
    if linhas and linhas[0] < len(ids_exibidos):
        st.session_state["lead_id"] = ids_exibidos[linhas[0]]
    else:
        st.session_state["lead_id"] = None
    st.session_state.pop("confirmar_remocao", None)
    st.session_state.pop("confirmar_remocao_ig", None)


def tabela_leads(filtrado: pd.DataFrame, filtros: dict) -> None:
    """A tabela de favoritos, com seleção de linha."""
    if filtrado.empty:
        estado_vazio("Nenhum lead com esses filtros", "Ajuste ou limpe os filtros acima.")
        return

    exibir = filtrado[[
        "score_oportunidade", "nome", "nicho", "cidade", "uf", "telefone", "website",
        "nota_google", "total_avaliacoes", "status",
    ]].copy()
    exibir.insert(
        0, "temperatura", exibir["score_oportunidade"].map(lambda s: [classificar(s)[1]])
    )
    exibir["status"] = exibir["status"].map(lambda s: [rotulo_status(s)])
    # Vazio em vez de "None"
    exibir["website"] = exibir["website"].fillna("")
    exibir["uf"] = exibir["uf"].fillna("")
    # Instagram: link do perfil (o "#@usuario" no fim só serve para a tabela
    # mostrar "@usuario"; o Instagram ignora essa parte) + origem
    exibir.insert(
        exibir.columns.get_loc("website") + 1,
        "instagram",
        filtrado["instagram"].map(
            lambda u: "" if vazio(u) else f"{instagram.link_perfil(u)}#@{u}"
        ),
    )
    exibir.insert(
        exibir.columns.get_loc("instagram") + 1,
        "origem_instagram",
        [
            rotulo_origem_instagram(u, o, s, st_)
            for u, o, s, st_ in zip(
                filtrado["instagram"], filtrado["instagram_origem"],
                filtrado["instagram_sugerido"], filtrado["instagram_status"],
            )
        ],
    )

    # A chave muda quando os filtros ou os dados mudam, para a linha
    # marcada nunca "pular" para outro lead.
    versao = st.session_state.get("versao_dados", 0)
    chave = f"tabela_{versao}_{abs(hash(repr(sorted(filtros.items()))))}"

    st.dataframe(
        exibir,
        key=chave,
        on_select=partial(ao_selecionar_linha, chave, filtrado["id"].tolist()),
        selection_mode="single-row",
        hide_index=True,
        width="stretch",
        height=min(440, 38 + 35 * len(exibir)),
        column_config={
            "temperatura": st.column_config.MultiselectColumn(
                "Temperatura", options=["Quente", "Morno", "Frio"],
                color=["orange", "yellow", "gray"], width="small",
                help="Quente: score 70+ · Morno: 40 a 69 · Frio: abaixo de 40",
            ),
            "score_oportunidade": st.column_config.ProgressColumn(
                "Score", min_value=0, max_value=100, format="%d", width="small",
            ),
            "nome": st.column_config.TextColumn("Nome", width="medium"),
            "nicho": st.column_config.TextColumn("Nicho"),
            "cidade": st.column_config.TextColumn("Cidade"),
            "uf": st.column_config.TextColumn("UF", width="small"),
            "telefone": st.column_config.TextColumn("Telefone"),
            "website": st.column_config.LinkColumn(
                "Site", display_text=r"https?://(?:www\.)?([^/?#]+).*"
            ),
            "instagram": st.column_config.LinkColumn(
                "Instagram", display_text=r".*#(@.+)$",
                help="Clique para abrir o perfil numa nova aba.",
            ),
            "origem_instagram": st.column_config.TextColumn(
                "Origem",
                help="✅ confirmado por você · 📍 veio do Google · 🌐 achado no site · "
                "🔎 achado pela busca (confiança 85+) · 💡 sugestão, esperando "
                "sua confirmação · ⏳ pendente: a busca na Brave ainda não rodou",
            ),
            "nota_google": st.column_config.NumberColumn("Nota", format="%.1f", width="small"),
            "total_avaliacoes": st.column_config.NumberColumn("Avaliações", format="%d", width="small"),
            "status": st.column_config.MultiselectColumn(
                "Status", options=list(ROTULOS_STATUS.values()), color=CORES_STATUS,
            ),
        },
    )


def gerar_csv(df: pd.DataFrame) -> bytes:
    """CSV que abre certinho no Excel em português (; e acentos)."""
    colunas = {
        "nome": "Nome",
        "nicho": "Nicho",
        "cidade": "Cidade",
        "uf": "UF",
        "endereco": "Endereço",
        "telefone": "Telefone",
        "website": "Site",
        "tem_site": "Tem site",
        "instagram": "Instagram",
        "instagram_origem": "Origem do Instagram",
        "nota_google": "Nota Google",
        "total_avaliacoes": "Avaliações",
        "score_oportunidade": "Score",
        "status": "Status",
        "observacoes": "Observações",
        "link_google_maps": "Google Maps",
    }
    saida = df[list(colunas)].rename(columns=colunas)
    saida["Tem site"] = saida["Tem site"].map({True: "Sim", False: "Não"})
    saida["Instagram"] = saida["Instagram"].map(lambda u: "" if vazio(u) else f"@{u}")
    saida["Status"] = saida["Status"].map(rotulo_status)
    return saida.to_csv(sep=";", decimal=",", index=False).encode("utf-8-sig")


# ---------------------------------------------------------------------
# Painel de detalhes do lead selecionado
# ---------------------------------------------------------------------

def painel_detalhes(filtrado: pd.DataFrame) -> None:
    lead_id = st.session_state.get("lead_id")
    linha = filtrado[filtrado["id"] == lead_id] if lead_id is not None else filtrado.iloc[0:0]
    if linha.empty:
        if not filtrado.empty:
            st.caption("Selecione um lead na tabela (caixinha à esquerda) para ver os detalhes.")
        return

    # Converte a linha em dicionário, trocando vazios (NaN) por None
    lead = {k: (None if vazio(v) else v) for k, v in linha.iloc[0].to_dict().items()}

    with st.container(key="painel_detalhes"):
        endereco = f'<div class="det-endereco">{esc(lead["endereco"])}</div>' if lead["endereco"] else ""
        st.markdown(
            f'<div class="det-topo"><span class="det-nome">{esc(lead["nome"] or "(sem nome)")}</span>'
            f'{html_status(lead["status"])}{html_score(lead["score_oportunidade"])}</div>{endereco}',
            unsafe_allow_html=True,
        )
        esquerda, direita = st.columns([3, 2], gap="large")
        with esquerda:
            dados_do_lead(lead)
        with direita:
            bloco_whatsapp(lead)
            formulario_status(lead)


def dados_do_lead(lead: dict) -> None:
    """Todos os dados do lead + ações (Maps, site, remover)."""
    _, temperatura = classificar(lead["score_oportunidade"])
    site = html_site(lead["website"]) if lead["website"] else "Sem site"
    if lead["instagram"]:
        explicacao = instagram.EXPLICACAO_ORIGEM.get(lead["instagram_origem"], "Origem desconhecida")
        if lead["instagram_origem"] == instagram.ORIGEM_BUSCA and lead.get("instagram_confianca") is not None:
            explicacao += f" · confiança {int(lead['instagram_confianca'])}"
        icone = instagram.ICONES_ORIGEM.get(lead["instagram_origem"], "")
        ig = f'{link_instagram(lead["instagram"])} ↗<div class="cel-meta">{icone} {esc(explicacao)}</div>'
    elif lead["instagram_sugerido"]:
        ig = '<span class="muted">💡 sugestão pendente</span>'
    elif lead.get("instagram_status") in instagram.NOMES_STATUS:
        ig = f'<span class="muted">{esc(instagram.NOMES_STATUS[lead["instagram_status"]])}</span>'
    else:
        ig = "-"
    itens = [
        ("Telefone", esc(lead["telefone"] or "-")),
        ("Site", site),
        ("Instagram", ig),
        ("Score", f'{esc(lead["score_oportunidade"])} · {temperatura}'),
        ("Nota no Google", f'<span class="estrela">★</span> {formatar_nota(lead["nota_google"])}'),
        ("Avaliações", formatar_inteiro(lead["total_avaliacoes"])),
        ("Nicho", esc(lead["nicho"] or "-")),
        ("Cidade", esc(local(lead["cidade"], lead["uf"]))),
        ("Favoritado em", formatar_data(lead["created_at"])),
        ("Atualizado em", formatar_data(lead["updated_at"])),
    ]
    blocos = "".join(f"<div><dt>{rotulo}</dt><dd>{valor}</dd></div>" for rotulo, valor in itens)
    if lead["observacoes"]:
        blocos += f'<div class="largo"><dt>Observações</dt><dd class="obs">{esc(lead["observacoes"])}</dd></div>'
    st.markdown(f'<dl class="dl">{blocos}</dl>', unsafe_allow_html=True)

    b1, b2 = st.columns(2)
    b1.link_button(
        "Google Maps",
        lead["link_google_maps"] or "https://maps.google.com",
        icon=":material/map:",
        width="stretch",
        disabled=not url_segura(lead["link_google_maps"]),
    )
    b2.link_button(
        "Abrir site",
        lead["website"] or "https://google.com",
        icon=":material/language:",
        width="stretch",
        disabled=not url_segura(lead["website"]),
    )
    bloco_instagram(lead)
    # Ação destrutiva separada das demais
    botao_remover_favorito(lead)


# ---------------------------------------------------------------------
# Instagram no painel do lead
# ---------------------------------------------------------------------

def _acao_instagram(funcao, lead_id: int, sucesso) -> None:
    """Roda uma ação do Instagram (callback) e guarda o aviso ou o erro."""
    try:
        usuario = funcao(lead_id)
    except Exception as erro:  # noqa: BLE001
        st.session_state["erro_acao"] = mensagem_erro_supabase(erro, "atualizar o Instagram")
        return
    st.session_state.pop("confirmar_remocao_ig", None)
    limpar_cache()
    st.session_state["aviso"] = sucesso(usuario)


def confirmar_instagram(lead_id: int) -> None:
    _acao_instagram(
        instagram.confirmar_sugestao, lead_id,
        lambda u: f"@{u} confirmado como Instagram do lead." if u else "Não havia sugestão para confirmar.",
    )


def rejeitar_instagram(lead_id: int) -> None:
    _acao_instagram(
        instagram.rejeitar_sugestao, lead_id,
        lambda u: f"Sugestão @{u} rejeitada. Ela não será sugerida de novo." if u else "Sugestão rejeitada.",
    )


def remover_instagram_do_lead(lead_id: int) -> None:
    _acao_instagram(
        instagram.remover_instagram, lead_id,
        lambda u: f"Instagram @{u} removido. Ele não volta automaticamente." if u else "Instagram removido.",
    )


def bloco_instagram(lead: dict) -> None:
    """Sugestão (confirmar/rejeitar), remover e busca automática do Instagram."""
    st.markdown('<div class="rotulo-bloco" style="margin-top:1rem">Instagram</div>', unsafe_allow_html=True)
    colunas = colunas_do_banco()
    if colunas is not None and not colunas.get("instagram"):
        st.caption(
            "Para usar o Instagram, rode o arquivo sql/adicionar_colunas_instagram.sql "
            "no SQL Editor do Supabase (veja o aviso no topo)."
        )
        return
    lead_id = int(lead["id"])

    # Sugestão pendente da busca automática
    if lead["instagram_sugerido"]:
        confianca = (
            f" (confiança {int(lead['instagram_confianca'])})"
            if lead.get("instagram_confianca") is not None else ""
        )
        st.markdown(
            f'<div class="sugestao">💡 Sugestão: {link_instagram(lead["instagram_sugerido"])} ↗'
            f'<div class="sugestao-nota">Encontrada pela busca automática{confianca}. Abra o '
            "perfil e confirme se é mesmo deste negócio.</div></div>",
            unsafe_allow_html=True,
        )
        c1, c2 = st.columns(2)
        c1.button(
            "✅ Confirmar", key=f"confirmar_ig_{lead_id}", type="primary", width="stretch",
            on_click=confirmar_instagram, args=(lead_id,),
        )
        c2.button(
            "❌ Rejeitar", key=f"rejeitar_ig_{lead_id}", width="stretch",
            on_click=rejeitar_instagram, args=(lead_id,),
        )

    # Remover o Instagram aceito (com confirmação)
    if lead["instagram"]:
        if st.session_state.get("confirmar_remocao_ig") != lead_id:
            st.button(
                "Remover Instagram", key=f"remover_ig_{lead_id}", icon=":material/link_off:",
                on_click=lambda: st.session_state.update(confirmar_remocao_ig=lead_id),
            )
        else:
            st.warning(
                f"Remover @{lead['instagram']} deste lead? Ele vai para a lista de "
                "rejeitados e não volta pelo Google, pelo site nem pela busca."
            )
            c1, c2, _ = st.columns([1, 1, 1])
            c1.button(
                "Remover", key="btn_confirmar_remocao_ig", width="stretch",
                on_click=remover_instagram_do_lead, args=(lead_id,),
            )
            c2.button(
                "Cancelar", key="cancelar_remocao_ig", width="stretch",
                on_click=lambda: st.session_state.pop("confirmar_remocao_ig", None),
            )

    # Linha do tempo da última procura
    linha_do_tempo_instagram(lead)

    # Buscar de novo: cascata completa só para este lead (ignora a data).
    # Nada automático muda um Instagram confirmado, então o botão some.
    if lead["instagram_origem"] == instagram.ORIGEM_CONFIRMADO:
        return
    sem_cascata = colunas is not None and not colunas.get("instagram_cascata")
    clicou = st.button(
        "🔁 Buscar Instagram de novo",
        key=f"buscar_ig_{lead_id}",
        width="stretch",
        disabled=sem_cascata,
        help="Rode sql/adicionar_colunas_instagram_cascata.sql no Supabase para ativar." if sem_cascata
        else "Passa este lead por todas as fontes de novo: Google → site → busca na Brave "
        "(até 4 consultas da sua cota).",
    )
    if not instagram.brave_configurada():
        st.caption(f"🔎 Busca na Brave desligada: {instagram.MENSAGEM_SEM_CHAVE_BRAVE} (BRAVE_SEARCH_API_KEY).")
    if clicou:
        buscar_instagram_de_novo(lead_id)
        st.rerun()


def linha_do_tempo_instagram(lead: dict) -> None:
    """Ex: 📍 Google: não tinha → 🌐 Site: 2 páginas, nada → 🔎 Busca 'nome + cidade': @x ✅"""
    etapas = instagram.linha_do_tempo(lead.get("instagram_tentativas"))
    if not etapas:
        if not vazio(lead.get("instagram_buscado_em")):
            st.caption(f"Última busca automática: {formatar_data(lead['instagram_buscado_em'])}")
        return
    seta = '<span class="ig-seta">→</span>'
    meta = []
    if not vazio(lead.get("instagram_buscado_em")):
        meta.append(f"Última procura: {formatar_data(lead['instagram_buscado_em'])}")
    status = lead.get("instagram_status")
    if status in instagram.NOMES_STATUS:
        meta.append(f"resultado: {instagram.NOMES_STATUS[status]}")
    st.markdown(
        f'<div class="ig-tempo">{seta.join(esc(e) for e in etapas)}'
        f'<div class="ig-tempo-meta">{esc(" · ".join(meta))}</div></div>',
        unsafe_allow_html=True,
    )


def buscar_instagram_de_novo(lead_id: int) -> None:
    """Roda o '🔁 Buscar Instagram de novo' e guarda o aviso para depois do rerun."""
    with st.spinner("Procurando o Instagram: Google → site → busca na Brave..."):
        try:
            final, controle = instagram.buscar_de_novo(lead_id)
        except Exception as erro:  # noqa: BLE001
            st.session_state["erro_acao"] = mensagem_erro_supabase(erro, "buscar o Instagram de novo")
            return
    limpar_cache()
    st.session_state["lead_id"] = lead_id
    if final.get("instagram") and final.get("instagram_origem") in instagram.ICONES_ORIGEM:
        origem = final["instagram_origem"]
        texto = f"{instagram.ICONES_ORIGEM[origem]} Instagram: @{final['instagram']} ({instagram.NOMES_ORIGEM[origem]})."
    elif final.get("instagram_sugerido"):
        texto = f"💡 Sugestão: @{final['instagram_sugerido']}. Confirme ou rejeite no painel."
    elif final.get("instagram_status") == instagram.STATUS_PENDENTE:
        texto = "⏳ A busca na Brave não rodou; o lead ficou pendente."
    else:
        texto = "Nenhum Instagram encontrado para este lead."
    if controle.usadas:
        texto += f" ({controle.usadas} consulta(s) Brave usada(s).)"
    st.session_state["aviso"] = texto
    if controle.erro:
        st.session_state["erro_acao"] = f"A busca na Brave parou: {controle.erro}"


# ---------------------------------------------------------------------
# Reprocessar Instagram (favoritos pendentes ou não encontrados há tempo)
# ---------------------------------------------------------------------

def preparar_reprocessamento(ids: list[int]) -> None:
    """Callback: guarda quais favoritos entram e abre a confirmação."""
    st.session_state["reprocessar_ig"] = ids


def area_reprocessar_instagram(df: pd.DataFrame) -> None:
    """Confirmação + execução do 'Reprocessar Instagram'."""
    ids = st.session_state.get("reprocessar_ig")
    if ids is None:
        return

    with st.container(key="confirmar_lote"):
        if not ids:
            st.info(
                "Nenhum favorito precisa ser reprocessado agora. Entram os favoritos com "
                "Instagram pendente, ou não encontrado há mais de "
                f"{instagram.DIAS_PARA_REPROCESSAR} dias."
            )
            if st.button("OK", key="ok_lote"):
                st.session_state.pop("reprocessar_ig", None)
                st.rerun()
            return

        limite = instagram.LIMITE_CONSULTAS_BRAVE
        brave = (
            f"A busca na Brave usa até 4 consultas por lead, no máximo **{limite}** nesta rodada "
            "(os que passarem do limite continuam pendentes)."
            if instagram.brave_configurada()
            else f"A busca na Brave está desligada ({instagram.MENSAGEM_SEM_CHAVE_BRAVE}): só Google e site."
        )
        st.warning(
            f"Serão processados **{len(ids)}** favorito(s) (Instagram pendente, ou não "
            f"encontrado há mais de {instagram.DIAS_PARA_REPROCESSAR} dias), passando por "
            f"Google → site → busca. {brave} Continuar?"
        )
        c1, c2, _ = st.columns([1, 1, 3])
        comecar = c1.button("Sim, reprocessar", key="btn_confirmar_lote", type="primary", width="stretch")
        if c2.button("Cancelar", key="cancelar_lote", width="stretch"):
            st.session_state.pop("reprocessar_ig", None)
            st.rerun()
        if comecar:
            executar_reprocessamento(ids, df)


def executar_reprocessamento(ids: list[int], df: pd.DataFrame) -> None:
    """Roda a cascata nos favoritos escolhidos, com barra de progresso."""
    linhas = [
        {k: (None if vazio(v) else v) for k, v in linha.items()}
        for linha in df[df["id"].isin(ids)].to_dict("records")
    ]
    barra = st.progress(0.0, text=f"Procurando Instagram: 0 de {len(linhas)}")

    def ao_progredir(feitos: int, total: int) -> None:
        barra.progress(feitos / total, text=f"Procurando Instagram: {feitos} de {total}")

    try:
        resumo = instagram.reprocessar_favoritos(linhas, ao_progredir)
    except Exception as erro:  # noqa: BLE001
        st.session_state["resultado_lote"] = ("aviso", mensagem_erro_supabase(erro, "reprocessar o Instagram"))
    else:
        texto = instagram.texto_resumo(resumo) or "Nada para processar."
        if resumo.get("falhas"):
            texto += f" | {resumo['falhas']} com erro ao gravar"
        avisos = instagram.avisos_do_resumo(resumo)
        if avisos:
            st.session_state["resultado_lote"] = ("aviso", f"Reprocessamento concluído. {texto}\n\n" + " ".join(avisos))
        else:
            st.session_state["resultado_lote"] = ("ok", f"Reprocessamento concluído. {texto}")
    st.session_state.pop("reprocessar_ig", None)
    limpar_cache()
    st.rerun()


def mostrar_resultado_lote() -> None:
    resultado = st.session_state.pop("resultado_lote", None)
    if not resultado:
        return
    tipo, texto = resultado
    if tipo == "ok":
        st.success(texto, icon=":material/check_circle:")
    else:
        st.warning(texto)


def remover_favorito(lead_id: int, nome: str) -> None:
    """Callback: apaga o lead da tabela leads."""
    try:
        database.remover_lead(lead_id)
    except Exception as erro:  # noqa: BLE001
        st.session_state["erro_acao"] = (
            f"Não foi possível remover no Supabase ({type(erro).__name__}). Tente de novo."
        )
        return
    st.session_state.pop("confirmar_remocao", None)
    st.session_state["lead_id"] = None
    limpar_cache()
    st.session_state["aviso"] = f"“{nome}” removido dos favoritos."


def botao_remover_favorito(lead: dict) -> None:
    """Botão 'Remover dos favoritos', com confirmação."""
    nome = lead["nome"] or "Lead"
    if st.session_state.get("confirmar_remocao") != lead["id"]:
        st.button(
            "Remover dos favoritos",
            key=f"remover_{lead['id']}",
            icon=":material/delete:",
            on_click=lambda: st.session_state.update(confirmar_remocao=lead["id"]),
        )
        return

    st.warning("Remover este lead? Status e observações serão apagados.")
    c1, c2, _ = st.columns([1, 1, 1])
    c1.button(
        "Remover", key="btn_confirmar_remocao", width="stretch",
        on_click=remover_favorito, args=(int(lead["id"]), nome),
    )
    c2.button(
        "Cancelar", key="cancelar_remocao", width="stretch",
        on_click=lambda: st.session_state.pop("confirmar_remocao", None),
    )


def bloco_whatsapp(lead: dict) -> None:
    """Mensagem editável + botão que abre a conversa no WhatsApp."""
    numero = numero_whatsapp(lead["telefone"])
    st.markdown('<div class="rotulo-bloco">Abordagem</div>', unsafe_allow_html=True)
    mensagem = st.text_area(
        "Mensagem de abordagem",
        value=mensagem_abordagem(lead),
        height=130,
        key=f"mensagem_{lead['id']}",
        help="Pode editar antes de abrir o WhatsApp.",
        label_visibility="collapsed",
    )
    link = f"https://wa.me/{numero}?text={quote(mensagem)}" if numero else "https://wa.me/"
    st.link_button(
        "Abrir WhatsApp",
        link,
        type="primary",
        icon=":material/chat:",
        width="stretch",
        disabled=numero is None,
        help=None if numero else "Este lead não tem telefone válido.",
    )
    if numero is None:
        st.caption("Sem telefone válido: botão desativado.")


def formulario_status(lead: dict) -> None:
    """Seletor de status + observações, com botão Salvar."""
    opcoes = database.STATUS_VALIDOS
    atual = lead["status"] if lead["status"] in opcoes else "novo"

    st.markdown('<div class="rotulo-bloco" style="margin-top:1rem">Acompanhamento</div>', unsafe_allow_html=True)
    with st.form(f"form_lead_{lead['id']}", border=False):
        status = st.selectbox(
            "Status", opcoes, index=opcoes.index(atual), format_func=rotulo_status
        )
        observacoes = st.text_area(
            "Observações", value=lead["observacoes"] or "", height=100,
            placeholder="ex: falei com o dono, pediu para retornar na segunda",
        )
        salvar = st.form_submit_button("Salvar", type="primary", icon=":material/save:", width="stretch")

    if salvar:
        try:
            database.atualizar_lead(int(lead["id"]), status=status, observacoes=observacoes.strip())
        except Exception as erro:  # noqa: BLE001
            st.error(f"Não foi possível salvar no Supabase ({type(erro).__name__}). Tente de novo.")
            return
        limpar_cache()
        st.session_state["aviso"] = (
            f"“{lead['nome'] or 'Lead'}” salvo como {rotulo_status(status)}."
        )
        st.rerun()


def botao_reprocessar_instagram(df: pd.DataFrame, coluna) -> None:
    """Botão '🔁 Reprocessar Instagram' (favoritos pendentes / não encontrados há tempo)."""
    colunas = colunas_do_banco()
    sem_colunas = colunas is not None and not (colunas.get("instagram") and colunas.get("instagram_cascata"))
    elegiveis = [
        int(linha["id"])
        for linha in df.to_dict("records")
        if instagram.precisa_reprocessar({k: (None if vazio(v) else v) for k, v in linha.items()})
    ]
    if sem_colunas:
        ajuda = "Rode sql/adicionar_colunas_instagram_cascata.sql no Supabase para ativar."
    else:
        ajuda = (
            "Passa pela cascata (Google → site → busca) os favoritos com Instagram pendente, "
            f"ou não encontrado há mais de {instagram.DIAS_PARA_REPROCESSAR} dias. "
            "Antes de começar, mostra quantos serão processados."
        )
    coluna.button(
        f"🔁 Reprocessar Instagram · {len(elegiveis)}",
        key="btn_lote_instagram",
        width="stretch",
        disabled=sem_colunas or "reprocessar_ig" in st.session_state,
        help=ajuda,
        on_click=preparar_reprocessamento,
        args=(elegiveis,),
    )


# ---------------------------------------------------------------------
# 🔍 Revisar Instagram (conferir um por um: ✅ Correto / ❌ Errado)
# ---------------------------------------------------------------------

FILTRO_REV_TODOS = "Tudo a revisar"
FILTRO_REV_SUGESTOES = "💡 Sugestões"
FILTROS_REV_ORIGEM = {
    "🔎 Busca": instagram.ORIGEM_BUSCA,
    "🌐 Site": instagram.ORIGEM_SITE,
    "📍 Google": instagram.ORIGEM_GOOGLE,
}
MAX_ITENS_REVISAO = 50


def itens_para_revisar(df: pd.DataFrame) -> list[dict]:
    """
    Cada Instagram ainda não confirmado (e cada sugestão) vira um item:
    {"tipo": "instagram"|"sugestao", "usuario", "origem", "lead"}.
    Os de menor confiança aparecem primeiro.
    """
    itens = []
    for linha in df.to_dict("records"):
        lead = {k: (None if vazio(v) else v) for k, v in linha.items()}
        if lead.get("instagram") and lead.get("instagram_origem") != instagram.ORIGEM_CONFIRMADO:
            itens.append({"tipo": "instagram", "usuario": lead["instagram"],
                          "origem": lead.get("instagram_origem"), "lead": lead})
        if lead.get("instagram_sugerido"):
            itens.append({"tipo": "sugestao", "usuario": lead["instagram_sugerido"],
                          "origem": None, "lead": lead})

    def ordem(item):
        confianca = item["lead"].get("instagram_confianca")
        return (confianca is not None, confianca if confianca is not None else 0)

    return sorted(itens, key=ordem)


def botao_revisar_instagram(df: pd.DataFrame, coluna) -> None:
    aberto = st.session_state.get("revisar_ig", False)
    total = len(itens_para_revisar(df))
    coluna.button(
        f"🔍 Revisar Instagram · {total}",
        key="btn_revisar_ig",
        width="stretch",
        type="primary" if aberto else "secondary",
        help="Confira um por um os Instagrams não confirmados e as sugestões: "
        "✅ Correto confirma, ❌ Errado rejeita (o @ nunca mais volta para esse lead).",
        on_click=lambda: st.session_state.update(revisar_ig=not aberto),
    )


def revisao_correto(lead_id: int, tipo: str) -> None:
    funcao = instagram.confirmar_sugestao if tipo == "sugestao" else instagram.marcar_correto
    _acao_instagram(funcao, lead_id, lambda u: f"✅ @{u} confirmado." if u else "Nada para confirmar.")


def revisao_errado(lead_id: int, tipo: str) -> None:
    funcao = instagram.rejeitar_sugestao if tipo == "sugestao" else instagram.remover_instagram
    _acao_instagram(
        funcao, lead_id,
        lambda u: f"❌ @{u} rejeitado: não volta mais para esse lead." if u else "Instagram removido.",
    )


def secao_revisar_instagram(df: pd.DataFrame) -> None:
    """Lista para conferir os Instagrams: nome, cidade, @, origem, confiança e tentativas."""
    if not st.session_state.get("revisar_ig"):
        return
    with st.container(key="revisao_ig"):
        titulo, filtro_col, site_col, fechar = st.columns([2.2, 1.6, 1.9, 0.7], vertical_alignment="bottom")
        titulo.markdown(
            '<div class="secao-titulo">🔍 Revisar Instagram</div>'
            '<div class="secao-desc">Abra o perfil e diga se é mesmo do negócio. '
            "❌ Errado coloca o @ na lista de rejeitados e limpa o campo.</div>",
            unsafe_allow_html=True,
        )
        escolha = filtro_col.selectbox(
            "Mostrar", [FILTRO_REV_TODOS, FILTRO_REV_SUGESTOES, *FILTROS_REV_ORIGEM], key="filtro_revisao_ig",
        )
        botao_refazer_site(df, site_col)
        fechar.button("Fechar", key="fechar_revisao_ig", width="stretch",
                      on_click=lambda: st.session_state.update(revisar_ig=False))
        area_refazer_site(df)

        itens = itens_para_revisar(df)
        if escolha == FILTRO_REV_SUGESTOES:
            itens = [i for i in itens if i["tipo"] == "sugestao"]
        elif escolha in FILTROS_REV_ORIGEM:
            itens = [i for i in itens if i["tipo"] == "instagram" and i["origem"] == FILTROS_REV_ORIGEM[escolha]]

        if not itens:
            estado_vazio("Nada para revisar aqui", "Todos os Instagrams deste filtro já foram confirmados.")
            return
        if len(itens) > MAX_ITENS_REVISAO:
            st.caption(f"Mostrando {MAX_ITENS_REVISAO} de {len(itens)} (os de menor confiança primeiro). "
                       "Resolva estes para ver os próximos.")
        altura = 560 if len(itens) > 6 else "content"
        with st.container(height=altura, border=False):
            for item in itens[:MAX_ITENS_REVISAO]:
                linha_revisao(item)


def linha_revisao(item: dict) -> None:
    lead = item["lead"]
    lead_id = int(lead["id"])
    tipo = item["tipo"]
    confianca = lead.get("instagram_confianca")
    if tipo == "sugestao":
        origem_txt = "💡 sugestão"
    else:
        origem = item["origem"]
        origem_txt = f"{instagram.ICONES_ORIGEM.get(origem, '')} {instagram.NOMES_ORIGEM.get(origem, origem or '?')}"
    if confianca is not None:
        origem_txt += f" · confiança {int(confianca)}"
    etapas = instagram.linha_do_tempo(lead.get("instagram_tentativas"))
    tempo = (
        '<div class="ig-tempo compacto">' + '<span class="ig-seta">→</span>'.join(esc(e) for e in etapas) + "</div>"
        if etapas else '<div class="cel muted">sem registro das tentativas</div>'
    )

    with st.container(key=f"rev_{tipo}_{lead_id}"):
        cols = st.columns([2.0, 1.8, 3.8, 0.95, 0.95], vertical_alignment="center")
        cols[0].markdown(
            f'<div class="cel-nome">{esc(lead.get("nome") or "(sem nome)")}</div>'
            f'<div class="cel-meta">{esc(local(lead.get("cidade"), lead.get("uf")))}'
            f'{" · " + esc(lead.get("nicho")) if lead.get("nicho") else ""}</div>',
            unsafe_allow_html=True,
        )
        cols[1].markdown(
            f'<div class="cel">{link_instagram(item["usuario"])} ↗'
            f'<div class="cel-meta">{esc(origem_txt)}</div></div>',
            unsafe_allow_html=True,
        )
        cols[2].markdown(tempo, unsafe_allow_html=True)
        cols[3].button("✅ Correto", key=f"rev_ok_{tipo}_{lead_id}", width="stretch",
                       on_click=revisao_correto, args=(lead_id, tipo))
        cols[4].button("❌ Errado", key=f"rev_err_{tipo}_{lead_id}", width="stretch",
                       on_click=revisao_errado, args=(lead_id, tipo))


def ids_fonte_site(df: pd.DataFrame) -> list[int]:
    return [int(i) for i in df.loc[df["instagram_origem"] == instagram.ORIGEM_SITE, "id"]]


def botao_refazer_site(df: pd.DataFrame, coluna) -> None:
    colunas = colunas_do_banco()
    sem_colunas = colunas is not None and not colunas.get("instagram_cascata")
    ids = ids_fonte_site(df)
    coluna.button(
        f"🔁 Refazer fonte site · {len(ids)}",
        key="btn_refazer_site",
        width="stretch",
        disabled=sem_colunas or not ids or "refazer_site_ig" in st.session_state,
        help="Roda a cascata de novo, com as regras novas, nos leads cujo Instagram veio do site. "
        "O @ antigo só fica se as regras novas o aceitarem (senão some ou vira sugestão).",
        on_click=lambda: st.session_state.update(refazer_site_ig=ids),
    )


def area_refazer_site(df: pd.DataFrame) -> None:
    ids = st.session_state.get("refazer_site_ig")
    if not ids:
        st.session_state.pop("refazer_site_ig", None)
        return
    brave = (
        f"Se o site não resolver, a busca na Brave é tentada (no máximo "
        f"{instagram.LIMITE_CONSULTAS_BRAVE} consultas nesta rodada)."
        if instagram.brave_configurada() else "A busca na Brave está desligada: só Google e site."
    )
    st.warning(
        f"Refazer **{len(ids)}** lead(s) da fonte site com as regras novas? O Instagram atual "
        f"deles é tirado e só volta se as regras novas o aceitarem (ou como sugestão). {brave}"
    )
    c1, c2, _ = st.columns([1, 1, 3])
    comecar = c1.button("Sim, refazer", key="btn_confirmar_refazer_site", type="primary", width="stretch")
    if c2.button("Cancelar", key="cancelar_refazer_site", width="stretch"):
        st.session_state.pop("refazer_site_ig", None)
        st.rerun()
    if not comecar:
        return

    linhas = [
        {k: (None if vazio(v) else v) for k, v in linha.items()}
        for linha in df[df["id"].isin(ids)].to_dict("records")
    ]
    barra = st.progress(0.0, text=f"Refazendo: 0 de {len(linhas)}")

    def ao_progredir(feitos: int, total: int) -> None:
        barra.progress(feitos / total, text=f"Refazendo: {feitos} de {total}")

    try:
        resumo = instagram.refazer_fonte_site(linhas, ao_progredir)
    except Exception as erro:  # noqa: BLE001
        st.session_state["resultado_lote"] = ("aviso", mensagem_erro_supabase(erro, "refazer a fonte site"))
    else:
        texto = instagram.texto_resumo(resumo) or "Nada para refazer."
        if resumo.get("falhas"):
            texto += f" | {resumo['falhas']} com erro ao gravar"
        avisos = instagram.avisos_do_resumo(resumo)
        tipo = "aviso" if avisos else "ok"
        st.session_state["resultado_lote"] = (tipo, f"Fonte site refeita. {texto}" + ("\n\n" + " ".join(avisos) if avisos else ""))
    st.session_state.pop("refazer_site_ig", None)
    limpar_cache()
    st.rerun()


def secao_meus_leads() -> None:
    try:
        df = carregar_leads()
    except database.ErroConfiguracao as erro:
        cabecalho_secao("Meus leads")
        st.error(f"{erro} Confira o arquivo .env (veja o README).")
        return
    except Exception as erro:  # noqa: BLE001
        cabecalho_secao("Meus leads")
        st.error(
            "Não foi possível carregar seus leads do Supabase. Confira sua "
            f"internet e o arquivo .env. ({type(erro).__name__})"
        )
        return

    if df.empty:
        cabecalho_secao("Meus leads", "Seus favoritos, com status e acompanhamento.", 0)
        cards_resumo(df)
        estado_vazio(
            "Nenhum favorito ainda",
            "Faça uma busca na barra lateral e clique em Favoritar nos que interessarem.",
        )
        return

    # O cabeçalho mostra quantos leads passaram nos filtros, que só são
    # conhecidos depois de desenhar os filtros: por isso o espaço reservado.
    topo, revisar, lote, acao = st.columns([2.4, 1.7, 1.9, 1], vertical_alignment="bottom")
    with topo:
        espaco_cabecalho = st.empty()
    botao_revisar_instagram(df, revisar)
    botao_reprocessar_instagram(df, lote)
    mostrar_resultado_lote()
    area_reprocessar_instagram(df)
    secao_revisar_instagram(df)
    cards_resumo(df)
    filtros = area_filtros(df)
    filtrado = aplicar_filtros(df, filtros)

    descricao = "Seus favoritos, do maior para o menor score."
    if len(filtrado) != len(df):
        descricao = f"Mostrando {len(filtrado)} de {len(df)} favoritos (filtros ativos)."
    with espaco_cabecalho:
        cabecalho_secao("Meus leads", descricao, len(filtrado))
    acao.download_button(
        "Exportar CSV",
        data=gerar_csv(filtrado),
        file_name=f"leads_{date.today():%Y-%m-%d}.csv",
        mime="text/csv",
        icon=":material/download:",
        width="stretch",
        disabled=filtrado.empty,
        help="Baixa os leads filtrados, pronto para abrir no Excel.",
    )

    tabela_leads(filtrado, filtros)
    painel_detalhes(filtrado)


# ---------------------------------------------------------------------
# Montagem da página
# ---------------------------------------------------------------------

def cabecalho_pagina() -> None:
    hoje = datetime.now().strftime("%d/%m/%Y")
    st.markdown(
        '<div class="topo"><div>'
        '<div class="topo-sobre">Prospecção · Sites para pequenos negócios</div>'
        '<div class="topo-titulo">Pipeline de leads</div>'
        f'</div><div class="topo-meta">Hoje, {hoje}</div></div>',
        unsafe_allow_html=True,
    )


def mostrar_avisos() -> None:
    """Confirmações (toast) e erros guardados pelos botões."""
    aviso = st.session_state.pop("aviso", None)
    if aviso:
        st.toast(aviso, icon=":material/check_circle:")
    erro = st.session_state.pop("erro_acao", None)
    if erro:
        st.error(erro)


@st.cache_data(ttl=20, show_spinner=False)
def colunas_do_banco() -> dict | None:
    """
    Quais colunas novas já existem no banco: {"uf": True, "instagram": False, ...}.
    None se não deu para conferir (erros de conexão aparecem em "Meus leads").
    """
    try:
        return {
            "uf": database.coluna_uf_existe(),
            "instagram": database.colunas_instagram_existem(),
            "instagram_cascata": database.colunas_cascata_existem(),
        }
    except Exception:  # noqa: BLE001
        return None


def aviso_colunas_banco() -> None:
    """Enquanto algum SQL de atualização não for rodado, avisa no topo da tela."""
    colunas = colunas_do_banco()
    if colunas is None:
        return
    faltando = []
    if not colunas["uf"]:
        faltando.append("`sql/adicionar_coluna_uf.sql` (estado/UF)")
    if not colunas["instagram"]:
        faltando.append("`sql/adicionar_colunas_instagram.sql` (Instagram)")
    if not colunas.get("instagram_cascata"):
        faltando.append("`sql/adicionar_colunas_instagram_cascata.sql` (cascata do Instagram)")
    if faltando:
        st.warning(
            "**Falta um passo no banco:** rode no SQL Editor do Supabase o(s) arquivo(s) "
            + " e ".join(faltando)
            + ". Até lá, não é possível favoritar nem usar os botões do Instagram. "
            "Depois de rodar, recarregue a página (F5).",
            icon=":material/database:",
        )


def main() -> None:
    aplicar_estilo()
    barra_lateral()  # primeiro, para uma busca nova já aparecer na tela
    cabecalho_pagina()
    aviso_colunas_banco()
    mostrar_avisos()
    secao_resultados()
    secao_meus_leads()


main()
