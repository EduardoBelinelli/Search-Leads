"""
Interface do sistema de prospecção de leads (Streamlit).

Telas (menu lateral em grupos que abrem e fecham):
    Prospecção     -> Início, Meus leads, Referências
    Análise        -> Dashboard
    Configurações  -> Mensagens, Configurações

Fluxo:
    1. Você busca no topo de "Meus leads". Os resultados ficam SÓ na memória
       da tela (não vão para o banco). Leads já salvos ou vistos nas últimas
       48 horas ficam escondidos.
    2. Em "Resultados da busca" você avalia cada um: Favoritar (lead para
       vender), Referência (inspiração para criar sites) ou Dispensar (some
       da lista, nada é gravado).
    3. Em "Meus leads" ficam só os favoritos, com status, observações,
       WhatsApp e exportação. As referências ficam na tela "Referências".

Ícones: todos vêm de src/icones.py (Material Symbols). Não use emojis.

Para abrir (com o ambiente virtual ativo):
    streamlit run app.py
"""

import html
import re
import unicodedata
from datetime import date, datetime
from urllib.parse import quote, urlparse

import pandas as pd
import streamlit as st

from src import database, instagram, localidades, mensagens, painel
from src.componentes import ROTULOS_STATUS, avatar, paginar, rotulo_status, tag_status
from src.estilo import CORES, FONTE, aplicar_estilo, selo
from src.icones import ICONES
from src.icones import html as icone
from src.busca_leads import LIMITE_MAXIMO_LEADS, MAX_PAGINAS_GOOGLE, ErroBusca, buscar_leads
from src.score import SCORE_QUENTE, calcular_score, classificar, e_rede_social, explicar_score

st.set_page_config(
    page_title="Prospecção de Leads",
    page_icon=ICONES["sistema"],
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

# Nome bonito de cada status: ROTULOS_STATUS e rotulo_status vêm de
# src/componentes.py (junto com a tag de status usada em todas as telas).

# Status que contam como "já foi contatado" no card do topo
STATUS_JA_CONTATADOS = ["contatado", "respondeu", "negociando", "fechado"]

# Todas as colunas da tabela "leads" (garante a tabela certa mesmo vazia)
COLUNAS = [
    "id", "place_id", "nome", "nicho", "cidade", "uf", "endereco", "telefone",
    "website", "tem_site", "nota_google", "total_avaliacoes",
    "link_google_maps", "score_oportunidade", "status", "observacoes",
    "instagram", "instagram_origem", "instagram_sugerido", "instagram_rejeitados",
    "instagram_buscado_em", "instagram_status", "instagram_confianca",
    "instagram_tentativas", "categoria", "created_at", "updated_at",
]

# Opções do filtro "Instagram" em Meus leads
FILTRO_IG_TEM = "Tem"
FILTRO_IG_NAO_TEM = "Não tem"
FILTRO_IG_SUGESTAO = "Sugestão pendente"
FILTRO_IG_NAO_ENCONTRADO = "Não encontrado"
FILTRO_IG_PENDENTE = "Pendente"

# Meus leads: proporção das colunas da lista de favoritos e leads por página
# (score, lead, local, contato, instagram, status, ação)
COLUNAS_FAVORITOS = [0.8, 3.0, 1.7, 1.0, 1.8, 1.35, 1.0]
TITULOS_FAVORITOS = ["Score", "Lead", "Local", "Contato", "Instagram", "Status", "Ação"]
FAVORITOS_POR_PAGINA = 20

# Proporção das colunas na lista de resultados da busca
# (score, negócio, telefone, site, instagram, avaliação, favoritar, referência, dispensar)
COLUNAS_RESULTADO = [0.75, 2.7, 1.35, 1.45, 1.45, 1.15, 1.15, 1.2, 1.15]

# Referências: quantos cards por linha na grade
CARDS_POR_LINHA = 3


# ---------------------------------------------------------------------
# Estilo visual: fica em src/estilo.py (tema escuro de painel de operações)
# ---------------------------------------------------------------------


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
    # Banco ainda sem a coluna categoria: tudo conta como favorito
    df["categoria"] = df["categoria"].fillna(database.CATEGORIA_FAVORITO).replace(
        "", database.CATEGORIA_FAVORITO
    )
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


def so_categoria(df: pd.DataFrame, categoria: str) -> pd.DataFrame:
    """Só os favoritos ('favorito') ou só as referências ('referencia')."""
    return df[df["categoria"] == categoria]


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
    if database.falta_coluna_categoria(erro):
        return (
            f"Não foi possível {acao}: falta a coluna 'categoria' no banco. Rode o arquivo "
            "sql/adicionar_coluna_categoria.sql no SQL Editor do Supabase (veja o aviso no topo)."
        )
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


def dominio(url: str) -> str:
    """'https://www.site.com.br/contato' -> 'site.com.br'."""
    host = urlparse(url if "://" in url else f"https://{url}").netloc
    return host.removeprefix("www.") or url


def formatar_nota(nota) -> str:
    return "-" if vazio(nota) else f"{float(nota):.1f}".replace(".", ",")


def formatar_inteiro(numero) -> str:
    """1163 -> '1.163'."""
    return "-" if vazio(numero) else f"{int(numero):,}".replace(",", ".")


def formatar_dia(valor) -> str:
    """Só a data (dd/mm/aaaa), sem a hora."""
    return "-" if vazio(valor) else pd.Timestamp(valor).strftime("%d/%m/%Y")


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


# A mensagem de abordagem do WhatsApp fica em src/mensagens.py (editável
# na tela Mensagens).


# ---------------------------------------------------------------------
# Pedaços de HTML reutilizados
# ---------------------------------------------------------------------

def html_score(score) -> str:
    """Etiqueta do score, ex: ícone de fogo + '95' em laranja."""
    if vazio(score):
        return '<span class="pill pill-frio">-</span>'
    chave, nome = classificar(score)
    return (
        f'<span class="pill pill-{nome.lower()}" title="{nome}: score {int(score)}">'
        f'{icone(chave)}{int(score)}</span>'
    )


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
    """'@usuario' clicável + ícone da origem, sugestão (lâmpada), 'não encontrado'..."""
    if not vazio(usuario):
        chave = instagram.ICONES_ORIGEM.get(origem)
        explicacao = instagram.EXPLICACAO_ORIGEM.get(origem, "")
        if origem == instagram.ORIGEM_BUSCA and not vazio(confianca):
            explicacao += f" · confiança {int(confianca)}"
        marca = icone(chave, "ig-origem", explicacao) if chave else ""
        return f'<div class="cel">{link_instagram(usuario)}{marca}</div>'
    if not vazio(sugerido):
        nota = f" · confiança {int(confianca)}" if not vazio(confianca) else ""
        return (
            f'<div class="cel">{icone("sugestao", "ambar")}{link_instagram(sugerido)}'
            f'<div class="cel-meta">sugestão{nota}, confirme ao favoritar</div></div>'
        )
    if status == instagram.STATUS_PENDENTE:
        return f'<div class="cel muted">{icone("pendente")}pendente</div>'
    if status == instagram.STATUS_NAO_ENCONTRADO:
        return '<div class="cel muted">não encontrado</div>'
    return '<div class="cel muted">—</div>'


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
# Menu lateral: grupos que abrem e fecham (st.expander) com links (st.page_link)
# ---------------------------------------------------------------------

# Páginas do sistema (preenchido em main): chave -> st.Page
PAGINAS: dict = {}

# (chave do grupo, título, chave do ícone, aberto ao entrar, páginas do grupo)
GRUPOS_MENU = [
    ("prospeccao", "Prospecção", "grupo_prospeccao", True, ["inicio", "leads", "referencias"]),
    ("analise", "Análise", "grupo_analise", True, ["dashboard"]),
    ("configuracoes", "Configurações", "grupo_configuracoes", False, ["mensagens", "configuracoes"]),
]


def ao_mudar_grupo(grupo: str, chave: str) -> None:
    """Callback: você abriu ou fechou um grupo do menu."""
    aberto = bool(st.session_state.get(chave))
    if not aberto and grupo == st.session_state.get("menu_grupo_atual"):
        # O grupo da página aberta não fecha: muda a "versão" para o menu ser
        # desenhado de novo, já com o grupo aberto.
        st.session_state["menu_versao"] = st.session_state.get("menu_versao", 0) + 1
        return
    st.session_state["menu_aberto"][grupo] = aberto


def menu_lateral(atual) -> None:
    """
    Nome do sistema + menu em grupos. O grupo da página aberta fica sempre
    aberto; os outros lembram se você abriu ou fechou (guardado na sessão,
    em "menu_aberto"). Ao entrar numa página, o grupo dela fica aberto.
    """
    memoria = st.session_state.setdefault(
        "menu_aberto", {grupo: aberto for grupo, _, _, aberto, _ in GRUPOS_MENU}
    )
    versao = st.session_state.get("menu_versao", 0)
    with st.sidebar:
        st.markdown(
            f'<div class="marca"><div class="marca-icone">{icone("sistema")}</div><div>'
            '<div class="marca-nome">Prospecção de Leads</div>'
            '<div class="marca-sub">Sites para pequenos negócios</div>'
            "</div></div>",
            unsafe_allow_html=True,
        )
        for grupo, titulo, chave_icone, _, paginas in GRUPOS_MENU:
            if any(PAGINAS[p].url_path == atual.url_path for p in paginas):
                memoria[grupo] = True  # o grupo da página aberta fica sempre aberto
                st.session_state["menu_grupo_atual"] = grupo
            # O Streamlit identifica o expander pelo "expanded" + key: quando o
            # estado desejado muda, ele é recriado já do jeito certo.
            chave = f"menu_grupo_{grupo}_{versao}"
            with st.expander(
                titulo, expanded=memoria[grupo], key=chave, icon=ICONES[chave_icone],
                on_change=ao_mudar_grupo, args=(grupo, chave),
            ):
                for p in paginas:
                    pagina = PAGINAS[p]
                    marcador = "menu_ativo" if pagina.url_path == atual.url_path else "menu_item"
                    with st.container(key=f"{marcador}_{p}"):
                        st.page_link(pagina, label=pagina.title, icon=pagina.icon, width="stretch")


# ---------------------------------------------------------------------
# Nova busca (painel no topo de Meus leads)
# ---------------------------------------------------------------------

def secao_nova_busca() -> None:
    """Formulário da busca em uma linha, com o resumo da última busca embaixo."""
    with st.container(key="painel_busca"):
        cabecalho_painel(
            "Nova busca",
            "Os resultados não são salvos. Quem aparece na lista fica escondido das próximas "
            f"buscas por {database.HORAS_LEADS_VISTOS} horas.",
        )
        c_nicho, c_uf, c_cidade, c_qtd, c_botao = st.columns(
            [1.5, 1.5, 1.7, 0.95, 1.05], vertical_alignment="bottom"
        )
        with c_nicho:
            escolha = st.selectbox("Nicho", NICHOS_SUGERIDOS + [OPCAO_OUTRO])
            if escolha == OPCAO_OUTRO:
                nicho = st.text_input("Digite o nicho", placeholder="ex: fisioterapeuta")
            else:
                nicho = escolha
        cidade, uf = campos_estado_cidade(c_uf, c_cidade)
        quantidade = c_qtd.number_input(
            "Quantidade",
            min_value=1,
            max_value=LIMITE_MAXIMO_LEADS,
            value=LIMITE_MAXIMO_LEADS,
            step=1,
            help=(
                f"De 1 a {LIMITE_MAXIMO_LEADS}. Leads já salvos ou vistos nas últimas "
                f"{database.HORAS_LEADS_VISTOS} horas ficam escondidos; para completar, a busca "
                f"pede mais páginas ao Google (até {MAX_PAGINAS_GOOGLE})."
            ),
        )
        if c_botao.button("Buscar leads", type="primary", icon=ICONES["buscar"], width="stretch"):
            if st.session_state.get("resultados"):
                # Ainda há resultados sem avaliar: pede confirmação antes
                st.session_state["busca_pendente"] = (nicho, cidade, uf, quantidade)
            else:
                executar_busca(nicho, cidade, uf, quantidade)

        confirmar_substituicao()
        mostrar_resumo_busca()


def limpar_cidade_escolhida() -> None:
    """Callback: ao trocar o estado, a cidade escolhida é apagada."""
    st.session_state["cidade_busca"] = None


def campos_estado_cidade(col_uf, col_cidade) -> tuple[str, str]:
    """
    Selects de Estado e Cidade com os dados do IBGE, cada um na sua coluna.
    Se o IBGE estiver fora do ar, troca por campos de digitação, para o
    sistema nunca travar. Devolve (cidade, uf).
    """
    try:
        estados = localidades.listar_estados()
    except localidades.ErroIBGE:
        st.warning(
            "Não consegui carregar os estados do IBGE. Escolha a UF e digite a cidade.",
            icon=ICONES["aviso"],
        )
        uf = col_uf.selectbox(
            "Estado", localidades.SIGLAS_UF, index=None,
            placeholder="Selecione a UF", key="uf_manual",
        )
        cidade = col_cidade.text_input("Cidade", placeholder="ex: Curitiba", key="cidade_manual")
        return cidade, uf or ""

    nomes = {estado["sigla"]: estado["nome"] for estado in estados}
    uf = col_uf.selectbox(
        "Estado",
        list(nomes),
        index=None,
        placeholder="Selecione o estado",
        format_func=lambda sigla: f"{nomes[sigla]} ({sigla})",
        key="uf_busca",
        on_change=limpar_cidade_escolhida,
    )

    if not uf:
        col_cidade.selectbox(
            "Cidade", [], index=None, disabled=True,
            placeholder="Escolha o estado primeiro", key="cidade_bloqueada",
        )
        return "", ""

    try:
        cidades = localidades.listar_municipios(uf)
    except localidades.ErroIBGE:
        st.warning(f"Não consegui carregar as cidades de {uf} pelo IBGE. Digite a cidade.", icon=ICONES["aviso"])
        cidade = col_cidade.text_input("Cidade", placeholder="ex: Curitiba", key="cidade_manual")
        return cidade, uf

    cidade = col_cidade.selectbox(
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
    contar_vistos_na_tela.clear()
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
        f"A busca por “{nicho}” em {local(cidade, uf)} vai substituir essa lista.",
        icon=ICONES["aviso"],
    )
    c1, c2, _ = st.columns([1, 1, 4])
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
        pedidos = conteudo.get("pedidos", 0)
        novos = conteudo.get("novos", 0)
        paginas = conteudo.get("paginas_google", 1)

        # Explica por que a lista pode ter menos leads do que o pedido
        notas = []
        if novos < pedidos:
            if conteudo.get("fim_do_google", True):
                notas.append("O Google não tinha mais resultados para esta busca.")
            elif paginas >= MAX_PAGINAS_GOOGLE:
                notas.append(
                    f"Parei no limite de {MAX_PAGINAS_GOOGLE} páginas do Google por busca."
                )
        if conteudo.get("instagram_favoritos"):
            notas.append(
                f"Instagram atualizado em {conteudo['instagram_favoritos']} favorito(s) já salvo(s)."
            )
        rodape = "".join(f'<div class="resumo-rodape">{esc(n)}</div>' for n in notas)

        horas = database.HORAS_LEADS_VISTOS
        itens = [
            ("Novos para avaliar", novos, " destaque"),
            ("Pedidos", pedidos, ""),
            (f"Ocultados · vistos {horas}h", conteudo.get("ocultados_vistos", 0), ""),
            ("Ocultados · já salvos", conteudo.get("ocultados_salvos", conteudo.get("ocultados", 0)), ""),
            ("Páginas do Google", f"{paginas} de {MAX_PAGINAS_GOOGLE}", ""),
        ]
        corpo = "".join(
            f'<div class="resumo-item{classe}"><span>{rotulo}</span><b>{valor}</b></div>'
            for rotulo, valor, classe in itens
        )
        resumo_ig = conteudo.get("instagram") or {}
        st.markdown(
            f'<div class="resumo"><div class="resumo-busca">{icone("buscar")}Última busca: '
            f'{esc(conteudo["busca"])}</div><div class="resumo-itens">{corpo}</div>'
            f"{html_resumo_instagram(resumo_ig)}{rodape}</div>",
            unsafe_allow_html=True,
        )
        for aviso in conteudo.get("avisos") or []:
            st.warning(aviso, icon=ICONES["aviso"])
        for aviso in instagram.avisos_do_resumo(resumo_ig):
            st.warning(aviso, icon=ICONES["aviso"])
    elif tipo == "aviso":
        st.warning(conteudo, icon=ICONES["aviso"])
    else:
        st.error(conteudo, icon=ICONES["erro"])


def html_resumo_instagram(resumo: dict) -> str:
    """Linha do Instagram no resumo da busca, com o ícone de cada fonte."""
    if not resumo or not resumo.get("total"):
        return ""
    o = resumo.get("por_origem") or {}
    partes = [
        f'{icone("instagram")}<b>{resumo["encontrados"]} de {resumo["total"]}</b> com Instagram',
        f'{icone("origem_google")}{o.get(instagram.ORIGEM_GOOGLE, 0)} Google',
        f'{icone("origem_site")}{o.get(instagram.ORIGEM_SITE, 0)} site',
        f'{icone("origem_busca")}{o.get(instagram.ORIGEM_BUSCA, 0)} busca',
    ]
    if o.get(instagram.ORIGEM_CONFIRMADO):
        partes.append(f'{icone("origem_confirmado")}{o[instagram.ORIGEM_CONFIRMADO]} confirmado')
    sug = resumo.get("sugestoes", 0)
    partes.append(f'{icone("sugestao")}{sug} sugest{"ão" if sug == 1 else "ões"}')
    nao = resumo.get("nao_encontrados", 0)
    partes.append(f'{icone("nao_encontrado")}{nao} não encontrado{"" if nao == 1 else "s"}')
    if resumo.get("pendentes"):
        pend = resumo["pendentes"]
        partes.append(f'{icone("pendente")}{pend} pendente{"" if pend == 1 else "s"}')
    usadas = resumo.get("consultas_brave", 0)
    partes.append(f'{usadas} consulta{"" if usadas == 1 else "s"} Brave')
    return '<div class="resumo-ig">' + "".join(f"<span>{p}</span>" for p in partes) + "</div>"


@st.cache_data(ttl=60, show_spinner=False)
def contar_vistos_na_tela() -> int | None:
    """
    Quantos leads estão em leads_vistos. None se a tabela não existir.
    Guardado por 1 minuto para não consultar o Supabase a cada clique.
    """
    try:
        return database.contar_vistos()
    except Exception as erro:  # noqa: BLE001
        if database.falta_tabela(erro):
            return None
        raise


def area_leads_vistos() -> None:
    """Configurações: quantos leads estão em leads_vistos + botão para esquecer."""
    horas = database.HORAS_LEADS_VISTOS
    cabecalho_painel(
        f"Leads vistos nas últimas {horas} horas",
        "Quem aparece numa busca fica escondido das próximas, para você não avaliar o mesmo lead duas vezes.",
    )
    try:
        qtd = contar_vistos_na_tela()
    except Exception as erro:  # noqa: BLE001
        st.caption(f"Não consegui contar no Supabase ({type(erro).__name__}).")
        return
    if qtd is None:
        st.caption(
            "A tabela leads_vistos ainda não existe. Rode o arquivo "
            "sql/criar_tabela_leads_vistos.sql no SQL Editor do Supabase."
        )
        return
    st.caption(
        f"**{formatar_inteiro(qtd)}** lead(s) escondido(s) das buscas. Eles voltam a aparecer "
        f"sozinhos {horas} horas depois de vistos, ou na hora, se você esquecê-los."
    )

    if not st.session_state.get("esquecer_vistos"):
        st.button(
            "Esquecer leads vistos", icon=ICONES["esquecer"],
            disabled=qtd == 0, key="btn_esquecer_vistos",
            on_click=lambda: st.session_state.update(esquecer_vistos=True),
        )
        return

    st.warning(
        f"Apagar a lista inteira ({formatar_inteiro(qtd)}) de leads vistos? Eles poderão "
        "aparecer de novo nas próximas buscas. Favoritos e referências não mudam.",
        icon=ICONES["aviso"],
    )
    c1, c2, _ = st.columns([1, 1, 2])
    c1.button("Sim, esquecer", key="btn_confirmar_esquecer", width="stretch", on_click=esquecer_leads_vistos)
    c2.button(
        "Cancelar", key="cancelar_esquecer", width="stretch",
        on_click=lambda: st.session_state.pop("esquecer_vistos", None),
    )


def esquecer_leads_vistos() -> None:
    """Callback: apaga a tabela leads_vistos inteira."""
    st.session_state.pop("esquecer_vistos", None)
    try:
        apagados = database.esquecer_vistos()
    except Exception as erro:  # noqa: BLE001
        st.session_state["erro_acao"] = (
            f"Não foi possível apagar os leads vistos no Supabase ({type(erro).__name__})."
        )
        return
    contar_vistos_na_tela.clear()
    st.session_state["aviso"] = f"{formatar_inteiro(apagados)} lead(s) visto(s) esquecido(s)."


def area_limpeza_antigos() -> None:
    """Configurações: apaga os leads do fluxo antigo que nunca foram trabalhados."""
    cabecalho_painel(
        "Limpar leads antigos não trabalhados",
        "Apaga os leads salvos pelo fluxo antigo que continuam com status Novo e sem "
        "observações. Leads com outro status, com observações ou favoritados agora são mantidos.",
    )
    if "limpeza_qtd" not in st.session_state:
        if st.button("Limpar leads antigos", icon=ICONES["limpar"], key="btn_limpar_antigos"):
            try:
                st.session_state["limpeza_qtd"] = database.contar_leads_antigos_nao_trabalhados()
            except Exception as erro:  # noqa: BLE001
                st.error(f"Não foi possível consultar o Supabase ({type(erro).__name__}).", icon=ICONES["erro"])
                return
            st.rerun()
        return

    qtd = st.session_state["limpeza_qtd"]
    if qtd == 0:
        st.info("Nenhum lead antigo para limpar.", icon=ICONES["info"])
        if st.button("OK", key="ok_limpeza"):
            st.session_state.pop("limpeza_qtd", None)
            st.rerun()
        return

    st.warning(f"**{qtd}** lead(s) serão apagados para sempre. Confirma?", icon=ICONES["aviso"])
    c1, c2, _ = st.columns([1, 1, 2])
    if c1.button("Sim, apagar", key="btn_confirmar_limpeza", width="stretch"):
        try:
            apagados = database.apagar_leads_antigos_nao_trabalhados()
        except Exception as erro:  # noqa: BLE001
            st.error(f"Não foi possível apagar no Supabase ({type(erro).__name__}).", icon=ICONES["erro"])
            return
        st.session_state.pop("limpeza_qtd", None)
        fechar_perfil()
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


def guardar_referencia(place_id: str) -> None:
    """Salva o lead como referência (inspiração, não é para vender) e tira da lista."""
    lead = next(
        (l for l in st.session_state.get("resultados") or [] if l["place_id"] == place_id),
        None,
    )
    if lead is None:
        return
    try:
        salvo = database.inserir_lead(
            {**lead, "status": "novo", "categoria": database.CATEGORIA_REFERENCIA}
        )
    except Exception as erro:  # noqa: BLE001
        st.session_state["erro_acao"] = mensagem_erro_supabase(
            erro, f"guardar “{lead['nome'] or 'o lead'}” como referência"
        )
        return
    _tirar_dos_resultados({place_id})
    limpar_cache()
    nome = lead["nome"] or "Lead"
    st.session_state["aviso"] = (
        f"“{nome}” guardado em Referências." if salvo else f"“{nome}” já estava salvo."
    )
    st.session_state["aviso_icone"] = ICONES["referencia"]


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
            "Não salvos. Favorite os leads para vender, guarde as referências e dispense o resto.",
            len(resultados),
        )
    if resultados:
        b1, b2 = acoes.columns([1.4, 1])
        b1.button(
            f"Favoritar todos os quentes ({SCORE_QUENTE}+) · {quentes}",
            icon=ICONES["favoritar"],
            on_click=favoritar_quentes,
            disabled=quentes == 0,
            width="stretch",
        )
        b2.button(
            "Dispensar todos os restantes",
            icon=ICONES["dispensar"],
            on_click=dispensar_todos,
            width="stretch",
        )

    if not resultados:
        estado_vazio("Tudo avaliado", "Faça uma nova busca no painel acima.")
        return

    with st.container(key="moldura_resultados"):
        with st.container(key="cabecalho_resultados"):
            titulos = ["Score", "Negócio", "Telefone", "Site", "Instagram", "Avaliação", "", "", ""]
            for coluna, titulo in zip(st.columns(COLUNAS_RESULTADO), titulos):
                coluna.markdown(f'<div class="th">{titulo}</div>', unsafe_allow_html=True)

        # Lista com rolagem própria, para "Meus leads" continuar perto
        altura = 520 if len(resultados) > 9 else "content"
        with st.container(height=altura, border=False, key="lista_resultados"):
            for lead in resultados:
                linha_resultado(lead)


def linha_resultado(lead: dict) -> None:
    """Uma linha da lista de resultados, com os botões Favoritar/Referência/Dispensar."""
    pid = lead["place_id"]
    with st.container(key=f"linha_{pid}"):
        cols = st.columns(COLUNAS_RESULTADO, vertical_alignment="center")

        maps = ""
        if url_segura(lead["link_google_maps"]):
            maps = (
                f' · <a class="link-ic" href="{esc(lead["link_google_maps"])}" target="_blank" '
                f'rel="noopener">{icone("maps")}Google Maps</a>'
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
            f'<div class="cel num nowrap">{icone("nota", "estrela")}{formatar_nota(lead["nota_google"])}'
            f' <span class="muted">· {formatar_inteiro(lead["total_avaliacoes"])}</span></div>',
            unsafe_allow_html=True,
        )

        cols[6].button(
            "Favoritar", key=f"fav_{pid}", icon=ICONES["favoritar"],
            help="Favoritar: lead para vender (vai para Meus leads)",
            on_click=favoritar, args=(pid,), type="primary", width="stretch",
        )
        cols[7].button(
            "Referência", key=f"ref_{pid}", icon=ICONES["referencia"],
            help="Referência: site ou Instagram bonito, guardado como inspiração (vai para Referências)",
            on_click=guardar_referencia, args=(pid,), width="stretch",
        )
        cols[8].button(
            "Dispensar", key=f"disp_{pid}", icon=ICONES["dispensar"],
            help="Dispensar: some da lista, nada é salvo",
            on_click=dispensar, args=(pid,), width="stretch",
        )


# ---------------------------------------------------------------------
# Meus leads (favoritos salvos no Supabase)
# ---------------------------------------------------------------------

def html_cards(cards: list[tuple], colunas: int = 4) -> None:
    """
    Cards de status: cada item é (chave do ícone, rótulo, valor, detalhe, delta_html).
    A chave do ícone vem de src/icones.py; delta_html é uma etiqueta pequena
    (html_delta) ou "" para nenhuma.
    """
    blocos = "".join(
        '<div class="kpi"><div class="kpi-topo">'
        f'<span class="kpi-rotulo"><span class="kpi-icone">{icone(chave)}</span>{esc(rotulo)}</span></div>'
        f'<div class="kpi-linha"><span class="kpi-valor">{formatar_inteiro(valor)}</span>{delta}</div>'
        f'<div class="kpi-detalhe">{esc(detalhe)}</div></div>'
        for chave, rotulo, valor, detalhe, delta in cards
    )
    st.markdown(f'<div class="kpis" style="--colunas:{colunas}">{blocos}</div>', unsafe_allow_html=True)


def cards_resumo(df: pd.DataFrame) -> None:
    """Os 4 números do topo de Meus leads (sempre sobre TODOS os favoritos)."""
    total = len(df)
    sem_site = int((~df["tem_site"]).sum())
    contatados = int(df["status"].isin(STATUS_JA_CONTATADOS).sum())
    fechados = int((df["status"] == "fechado").sum())
    html_cards([
        ("favoritos", "Favoritos", total, "leads no seu funil", ""),
        ("sem_site", "Sem site", sem_site, f"{porcentagem(sem_site, total)} dos favoritos", ""),
        ("contatados", "Contatados", contatados, f"{porcentagem(contatados, total)} já abordados", ""),
        ("fechados", "Fechados", fechados, f"{porcentagem(fechados, contatados)} dos contatados", ""),
    ])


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
        nome = d1.text_input("Buscar por nome", placeholder="ex: studio", icon=ICONES["buscar"])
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
    """Aplica os filtros e ordena (por dentro): score e depois número de avaliações."""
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


# ---------------------------------------------------------------------
# Listas em formato de tabela (Meus leads e Próximos passos do Início)
# ---------------------------------------------------------------------
# As duas listas usam as mesmas funções e o mesmo estilo (classes
# st-key-tcab_ e st-key-tl_ em src/estilo.py). O botão "Abrir" de cada
# linha abre o perfil do lead em pop-up.

def cabecalho_tabela(chave: str, proporcoes: list[float], titulos: list[str]) -> None:
    """Cabeçalho da lista: rótulos pequenos, em maiúsculas e cinza."""
    with st.container(key=f"tcab_{chave}"):
        for coluna, titulo in zip(st.columns(proporcoes, vertical_alignment="center"), titulos):
            coluna.markdown(f'<div class="th">{esc(titulo)}</div>', unsafe_allow_html=True)


def linha_tabela(chave: str, proporcoes: list[float], celulas: list[str], lead_id) -> None:
    """
    Uma linha da lista: as células (HTML, uma por coluna) e, na última
    coluna, o botão Abrir, que abre o perfil do lead em pop-up.
    """
    with st.container(key=f"tl_{chave}"):
        colunas = st.columns(proporcoes, vertical_alignment="center")
        for coluna, celula in zip(colunas, celulas):
            coluna.markdown(celula, unsafe_allow_html=True)
        colunas[-1].button(
            "Abrir", key=f"abrir_{chave}", icon=ICONES["abrir"], width="stretch",
            help="Abre o perfil do lead", on_click=abrir_perfil, args=(int(lead_id),),
        )


def html_contatos(lead: dict) -> str:
    """Ícones dos contatos que o lead tem: telefone e site (clicáveis)."""
    partes = []
    telefone = re.sub(r"[^\d+]", "", str(lead.get("telefone") or ""))
    if telefone:
        rotulo = esc(f"Telefone: {lead['telefone']}")
        partes.append(
            f'<a class="contato-ic" href="tel:{telefone}" title="{rotulo}" aria-label="{rotulo}">'
            f'{icone("telefone")}</a>'
        )
    if url_segura(lead.get("website")):
        rotulo = esc(f"Site: {dominio(lead['website'])}")
        partes.append(
            f'<a class="contato-ic" href="{esc(lead["website"])}" target="_blank" rel="noopener" '
            f'title="{rotulo}" aria-label="{rotulo}">{icone("site")}</a>'
        )
    if not partes:
        return '<span class="cel muted">—</span>'
    return f'<div class="contatos">{"".join(partes)}</div>'


def celulas_favorito(lead: dict) -> list[str]:
    """As células de uma linha da lista de favoritos (sem a coluna Ação)."""
    ig = link_instagram(lead["instagram"]) if lead.get("instagram") else '<span class="muted">—</span>'
    return [
        html_score(lead["score_oportunidade"]),
        f'<div class="cel-nome">{esc(lead["nome"] or "(sem nome)")}</div>'
        f'<div class="cel-meta">{esc(lead["nicho"] or "-")}</div>',
        f'<div class="cel">{esc(local(lead["cidade"], lead.get("uf")))}</div>',
        html_contatos(lead),
        f'<div class="cel">{ig}</div>',
        tag_status(lead["status"]),
    ]


def mudar_pagina_favoritos(passo: int) -> None:
    """Callback de Anterior (-1) / Próxima (+1)."""
    st.session_state["pagina_favoritos"] = st.session_state.get("pagina_favoritos", 1) + passo


def lista_favoritos(filtrado: pd.DataFrame, filtros: dict) -> None:
    """Lista dos favoritos em formato de tabela, 20 por página."""
    if filtrado.empty:
        estado_vazio(
            "Nenhum lead com esses filtros",
            "Ajuste ou limpe os filtros acima. Para achar leads novos, use o painel Nova busca no topo.",
        )
        return

    # Mudou algum filtro: volta para a primeira página
    assinatura = repr(sorted(filtros.items()))
    if st.session_state.get("pagina_favoritos_filtros") != assinatura:
        st.session_state["pagina_favoritos_filtros"] = assinatura
        st.session_state["pagina_favoritos"] = 1
    pag = paginar(len(filtrado), st.session_state.get("pagina_favoritos", 1), FAVORITOS_POR_PAGINA)
    st.session_state["pagina_favoritos"] = pag["pagina"]

    with st.container(key="moldura_favoritos"):
        cabecalho_tabela("favoritos", COLUNAS_FAVORITOS, TITULOS_FAVORITOS)
        for linha in filtrado.iloc[pag["inicio"]:pag["fim"]].to_dict("records"):
            lead = {k: (None if vazio(v) else v) for k, v in linha.items()}
            linha_tabela(f"fav_{lead['id']}", COLUNAS_FAVORITOS, celulas_favorito(lead), lead["id"])

        with st.container(key="rodape_favoritos"):
            texto, anterior, proxima = st.columns([5, 1, 1], vertical_alignment="center")
            texto.markdown(f'<div class="paginacao">{esc(pag["texto"])}</div>', unsafe_allow_html=True)
            if pag["paginas"] > 1:
                anterior.button(
                    "Anterior", key="pag_fav_anterior", icon=ICONES["anterior"], width="stretch",
                    disabled=pag["pagina"] <= 1, on_click=mudar_pagina_favoritos, args=(-1,),
                )
                proxima.button(
                    "Próxima", key="pag_fav_proxima", icon=ICONES["proxima"], width="stretch",
                    disabled=pag["pagina"] >= pag["paginas"], on_click=mudar_pagina_favoritos, args=(1,),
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
        "categoria": "Categoria",
    }
    saida = df[list(colunas)].rename(columns=colunas)
    saida["Categoria"] = saida["Categoria"].map(
        {database.CATEGORIA_FAVORITO: "Favorito", database.CATEGORIA_REFERENCIA: "Referência"}
    )
    saida["Tem site"] = saida["Tem site"].map({True: "Sim", False: "Não"})
    saida["Instagram"] = saida["Instagram"].map(lambda u: "" if vazio(u) else f"@{u}")
    saida["Status"] = saida["Status"].map(rotulo_status)
    return saida.to_csv(sep=";", decimal=",", index=False).encode("utf-8-sig")


# ---------------------------------------------------------------------
# Perfil do lead em pop-up (st.dialog), aberto pelo botão "Abrir"
# ---------------------------------------------------------------------
# O id do lead aberto fica em st.session_state["perfil_id"]. Enquanto ele
# existir, a tela (Meus leads ou Início) chama o pop-up a cada execução:
# assim ele continua aberto depois de salvar, e a lista atrás já aparece
# atualizada. Fechar (X, Esc ou clique fora) apaga o id.

def abrir_perfil(lead_id: int) -> None:
    """Callback do botão Abrir."""
    st.session_state["perfil_id"] = int(lead_id)
    st.session_state.pop("confirmar_remocao", None)
    st.session_state.pop("confirmar_remocao_ig", None)


def fechar_perfil() -> None:
    """Fecha o perfil (também roda quando você fecha o pop-up)."""
    for chave in ("perfil_id", "confirmar_remocao", "confirmar_remocao_ig"):
        st.session_state.pop(chave, None)


def mostrar_perfil_aberto(favoritos: pd.DataFrame) -> None:
    """Abre o pop-up do perfil, se algum lead estiver aberto e ainda for favorito."""
    lead_id = st.session_state.get("perfil_id")
    if lead_id is None:
        return
    if favoritos.empty or not (favoritos["id"] == lead_id).any():
        fechar_perfil()  # foi removido ou movido para Referências
        return
    perfil_lead(lead_id)


def lead_por_id(lead_id: int) -> dict | None:
    """O favorito com esse id, lido do cache (vazios viram None)."""
    df = so_categoria(carregar_leads(), database.CATEGORIA_FAVORITO)
    linha = df[df["id"] == lead_id]
    if linha.empty:
        return None
    return {k: (None if vazio(v) else v) for k, v in linha.iloc[0].to_dict().items()}


@st.dialog("Perfil do lead", width="large", on_dismiss=fechar_perfil)
def perfil_lead(lead_id: int) -> None:
    """O pop-up: topo, números, links, Instagram, score, acompanhamento e rodapé."""
    lead = lead_por_id(lead_id)
    if lead is None:
        st.info("Este lead não está mais nos seus favoritos.", icon=ICONES["info"])
        return
    topo_perfil(lead)
    links_perfil(lead)
    esquerda, direita = st.columns([1.15, 1], gap="medium")
    with esquerda:
        with st.container(key="perfil_sec_instagram"):
            bloco_instagram(lead)
        with st.container(key="perfil_sec_score"):
            bloco_score(lead)
    with direita:
        with st.container(key="perfil_sec_acompanhamento"):
            formulario_status(lead)
    rodape_perfil(lead)


def _bloco_numero(rotulo: str, valor: str, detalhe: str) -> str:
    return (
        f'<div class="perfil-stat"><div class="perfil-stat-rotulo">{esc(rotulo)}</div>'
        f'<div class="perfil-stat-valor">{valor}</div><div class="perfil-stat-detalhe">{esc(detalhe)}</div></div>'
    )


def topo_perfil(lead: dict) -> None:
    """Avatar, nome, nicho · cidade, tag de status, score e os 3 números."""
    score = lead["score_oportunidade"]
    chave_temp, temperatura = classificar(score)
    meta = " · ".join(p for p in (esc(lead["nicho"] or ""), esc(local(lead["cidade"], lead.get("uf")))) if p)
    endereco = (
        f'<div class="perfil-endereco">{icone("maps")}{esc(lead["endereco"])}</div>' if lead.get("endereco") else ""
    )
    numeros = "".join([
        _bloco_numero("Score", "-" if vazio(score) else f"{icone(chave_temp)}{int(score)}", f"{temperatura} · de 0 a 100"),
        _bloco_numero("Nota do Google", f'{icone("nota", "estrela")}{formatar_nota(lead["nota_google"])}', "de 5"),
        _bloco_numero("Avaliações", formatar_inteiro(lead["total_avaliacoes"]), "no Google"),
    ])
    st.markdown(
        f'<div class="perfil-topo">{avatar(lead["nome"], lead["nicho"])}<div class="perfil-topo-texto">'
        f'<div class="perfil-nome">{esc(lead["nome"] or "(sem nome)")}</div>'
        f'<div class="perfil-meta">{meta}</div>'
        f'<div class="perfil-tags">{tag_status(lead["status"], "md")}{html_score(score)}</div>'
        f"{endereco}</div></div>"
        f'<div class="perfil-stats">{numeros}</div>',
        unsafe_allow_html=True,
    )


def links_perfil(lead: dict) -> None:
    """Botões WhatsApp, Telefone, Site, Instagram e Google Maps (desativados quando faltam)."""
    numero = numero_whatsapp(lead["telefone"])
    chave_msg = f"perfil_msg_{lead['id']}"
    mensagem = st.session_state.get(chave_msg) or mensagens.montar(lead)
    telefone = re.sub(r"[^\d+]", "", str(lead["telefone"] or ""))
    botoes = [
        ("WhatsApp", f"https://wa.me/{numero}?text={quote(mensagem)}" if numero else "https://wa.me/",
         "whatsapp", numero is not None, "Sem telefone válido para WhatsApp", "primary"),
        ("Telefone", f"tel:{telefone}" if telefone else "tel:", "telefone", bool(telefone), "Sem telefone", "secondary"),
        ("Site", lead["website"] if url_segura(lead["website"]) else "https://google.com", "site",
         url_segura(lead["website"]), "Sem site", "secondary"),
        ("Instagram", instagram.link_perfil(lead["instagram"]) if lead["instagram"] else "https://www.instagram.com/",
         "instagram", bool(lead["instagram"]), "Sem Instagram", "secondary"),
        ("Google Maps", lead["link_google_maps"] if url_segura(lead["link_google_maps"]) else "https://maps.google.com",
         "maps", url_segura(lead["link_google_maps"]), "Sem link do Google Maps", "secondary"),
    ]
    for coluna, (rotulo, url, chave, ativo, ajuda, tipo) in zip(st.columns(len(botoes)), botoes):
        coluna.link_button(
            rotulo, url, icon=ICONES[chave], type=tipo, width="stretch",
            disabled=not ativo, help=None if ativo else ajuda,
        )
    with st.expander("Mensagem do WhatsApp", icon=ICONES["mensagens"]):
        st.text_area(
            "Mensagem de abordagem", value=mensagens.montar(lead), key=chave_msg, height=120,
            label_visibility="collapsed",
            help="Pode editar antes de clicar em WhatsApp. O texto padrão fica na tela Mensagens.",
        )
        st.caption("O botão WhatsApp acima abre a conversa já com este texto.")


def bloco_score(lead: dict) -> None:
    """Como o score foi calculado: cada regra com os seus pontos."""
    itens = explicar_score(lead)
    soma = sum(pontos for _, pontos in itens)
    linhas = "".join(
        f'<div class="score-item{" zero" if pontos == 0 else ""}"><span>{esc(regra)}</span>'
        f'<span class="score-pts">{"+" if pontos else ""}{pontos}</span></div>'
        for regra, pontos in itens
    )
    total = min(soma, 100)
    teto = " (o máximo é 100)" if soma > 100 else ""
    st.markdown(
        '<div class="rotulo-bloco">Como o score foi calculado</div>'
        f'<div class="score-lista">{linhas}<div class="score-item score-total"><span>Total{teto}</span>'
        f'<span class="score-pts">{total}</span></div></div>',
        unsafe_allow_html=True,
    )
    salvo = lead["score_oportunidade"]
    if not vazio(salvo) and int(salvo) != total:
        st.caption(f"O score salvo no banco é {int(salvo)}: as regras mudaram depois que ele foi calculado.")


def rodape_perfil(lead: dict) -> None:
    """Ações secundárias, discretas: mover para referências e remover (com confirmação)."""
    nome = lead["nome"] or "Lead"
    lead_id = int(lead["id"])
    with st.container(key="perfil_rodape"):
        if st.session_state.get("confirmar_remocao") == lead_id:
            st.warning(f"Remover “{nome}” dos favoritos? Status e observações serão apagados.", icon=ICONES["aviso"])
            c1, c2, _ = st.columns([1, 1, 2])
            if c1.button("Remover", key="btn_confirmar_remocao", width="stretch"):
                if remover_favorito(lead_id, nome):
                    st.rerun()
                st.error(st.session_state.pop("erro_acao", "Não foi possível remover."), icon=ICONES["erro"])
            if c2.button("Cancelar", key="cancelar_remocao", width="stretch"):
                st.session_state.pop("confirmar_remocao", None)
                st.rerun(scope="fragment")
            return

        c1, c2, _ = st.columns([1.4, 1.4, 2], vertical_alignment="center")
        if c1.button(
            "Mover para referências", key=f"mover_ref_{lead_id}", icon=ICONES["referencia"], type="tertiary",
            help="Guarda como inspiração em Referências (sai de Meus leads).",
        ):
            if mover_para_referencias(lead_id, nome):
                st.rerun()
            st.error(st.session_state.pop("erro_acao", "Não foi possível mover."), icon=ICONES["erro"])
        if c2.button("Remover dos favoritos", key=f"remover_{lead_id}", icon=ICONES["remover"], type="tertiary"):
            st.session_state["confirmar_remocao"] = lead_id
            st.rerun(scope="fragment")


# ---------------------------------------------------------------------
# Instagram no perfil do lead
# ---------------------------------------------------------------------

def _acao_instagram(funcao, lead_id: int, sucesso) -> bool:
    """Roda uma ação do Instagram e guarda o aviso (True) ou o erro (False)."""
    try:
        usuario = funcao(lead_id)
    except Exception as erro:  # noqa: BLE001
        st.session_state["erro_acao"] = mensagem_erro_supabase(erro, "atualizar o Instagram")
        return False
    st.session_state.pop("confirmar_remocao_ig", None)
    limpar_cache()
    st.session_state["aviso"] = sucesso(usuario)
    return True


def confirmar_instagram(lead_id: int) -> bool:
    return _acao_instagram(
        instagram.confirmar_sugestao, lead_id,
        lambda u: f"@{u} confirmado como Instagram do lead." if u else "Não havia sugestão para confirmar.",
    )


def rejeitar_instagram(lead_id: int) -> bool:
    return _acao_instagram(
        instagram.rejeitar_sugestao, lead_id,
        lambda u: f"Sugestão @{u} rejeitada. Ela não será sugerida de novo." if u else "Sugestão rejeitada.",
    )


def remover_instagram_do_lead(lead_id: int) -> bool:
    return _acao_instagram(
        instagram.remover_instagram, lead_id,
        lambda u: f"Instagram @{u} removido. Ele não volta automaticamente." if u else "Instagram removido.",
    )


def acao_no_perfil(funcao, lead_id: int) -> None:
    """Roda uma ação do Instagram dentro do perfil: deu certo, recarrega a tela toda."""
    if funcao(lead_id):
        st.rerun()  # a lista atrás do pop-up também é atualizada
    st.error(st.session_state.pop("erro_acao", "Não foi possível atualizar o Instagram."), icon=ICONES["erro"])


def bloco_instagram(lead: dict) -> None:
    """Seção Instagram do perfil: @ atual, sugestão, linha do tempo, busca manual e automática."""
    st.markdown('<div class="rotulo-bloco">Instagram</div>', unsafe_allow_html=True)
    colunas = colunas_do_banco()
    if colunas is not None and not colunas.get("instagram"):
        st.caption(
            "Para usar o Instagram, rode o arquivo sql/adicionar_colunas_instagram.sql "
            "no SQL Editor do Supabase (veja o aviso no topo)."
        )
        return
    lead_id = int(lead["id"])

    # @ atual, com a origem e a confiança
    if lead["instagram"]:
        explicacao = instagram.EXPLICACAO_ORIGEM.get(lead["instagram_origem"], "Origem desconhecida")
        if lead["instagram_origem"] == instagram.ORIGEM_BUSCA and lead.get("instagram_confianca") is not None:
            explicacao += f" · confiança {int(lead['instagram_confianca'])}"
        chave = instagram.ICONES_ORIGEM.get(lead["instagram_origem"], "info")
        st.markdown(
            f'<div class="ig-atual">{link_instagram(lead["instagram"])}</div>'
            f'<div class="cel-meta">{icone(chave)}{esc(explicacao)}</div>',
            unsafe_allow_html=True,
        )
    elif not lead["instagram_sugerido"]:
        situacao = instagram.NOMES_STATUS.get(lead.get("instagram_status"))
        st.markdown(
            f'<div class="cel muted">Sem Instagram{f" ({esc(situacao)})" if situacao else ""}</div>',
            unsafe_allow_html=True,
        )

    # Sugestão pendente da busca automática
    if lead["instagram_sugerido"]:
        confianca = (
            f" (confiança {int(lead['instagram_confianca'])})"
            if lead.get("instagram_confianca") is not None else ""
        )
        st.markdown(
            f'<div class="sugestao">{icone("sugestao", "ambar")}Sugestão: {link_instagram(lead["instagram_sugerido"])}'
            f'<div class="sugestao-nota">Encontrada pela busca automática{confianca}. Abra o '
            "perfil e confirme se é mesmo deste negócio.</div></div>",
            unsafe_allow_html=True,
        )
        c1, c2 = st.columns(2)
        if c1.button("Confirmar", key=f"confirmar_ig_{lead_id}", icon=ICONES["correto"], type="primary", width="stretch"):
            acao_no_perfil(confirmar_instagram, lead_id)
        if c2.button("Rejeitar", key=f"rejeitar_ig_{lead_id}", icon=ICONES["errado"], width="stretch"):
            acao_no_perfil(rejeitar_instagram, lead_id)

    # Remover o Instagram aceito (com confirmação)
    if lead["instagram"]:
        if st.session_state.get("confirmar_remocao_ig") != lead_id:
            if st.button("Remover Instagram", key=f"remover_ig_{lead_id}", icon=ICONES["remover_instagram"]):
                st.session_state["confirmar_remocao_ig"] = lead_id
                st.rerun(scope="fragment")
        else:
            st.warning(
                f"Remover @{lead['instagram']} deste lead? Ele vai para a lista de "
                "rejeitados e não volta pelo Google, pelo site nem pela busca.",
                icon=ICONES["aviso"],
            )
            c1, c2, _ = st.columns([1, 1, 1])
            if c1.button("Remover", key="btn_confirmar_remocao_ig", width="stretch"):
                acao_no_perfil(remover_instagram_do_lead, lead_id)
            if c2.button("Cancelar", key="cancelar_remocao_ig", width="stretch"):
                st.session_state.pop("confirmar_remocao_ig", None)
                st.rerun(scope="fragment")

    # Linha do tempo da última procura
    linha_do_tempo_instagram(lead)

    # Nada encontrado e nenhuma sugestão: procurar no Google e colar o @ à mão
    if instagram.pode_procurar_manual(lead):
        busca_manual_instagram(lead)

    # Buscar de novo: cascata completa só para este lead (ignora a data).
    # Nada automático muda um Instagram confirmado, então o botão some.
    if lead["instagram_origem"] == instagram.ORIGEM_CONFIRMADO:
        return
    sem_cascata = colunas is not None and not colunas.get("instagram_cascata")
    clicou = st.button(
        "Buscar Instagram de novo",
        key=f"buscar_ig_{lead_id}",
        icon=ICONES["reprocessar"],
        width="stretch",
        disabled=sem_cascata,
        help="Rode sql/adicionar_colunas_instagram_cascata.sql no Supabase para ativar." if sem_cascata
        else "Passa este lead por todas as fontes de novo: Google, site e busca na Brave "
        "(até 4 consultas da sua cota).",
    )
    if not instagram.brave_configurada():
        st.caption(
            f"{ICONES['info']} Busca na Brave desligada: {instagram.MENSAGEM_SEM_CHAVE_BRAVE} "
            "(BRAVE_SEARCH_API_KEY)."
        )
    if clicou:
        buscar_instagram_de_novo(lead_id)
        st.rerun()


def busca_manual_instagram(lead: dict) -> None:
    """
    "Procurar Instagram" (pesquisa do Google em nova aba) + campo para colar
    o @ ou o link do perfil. Só aparece no perfil, quando o lead não tem
    Instagram nem sugestão pendente.
    """
    lead_id = int(lead["id"])
    st.link_button(
        "Procurar Instagram",
        instagram.link_busca_google(lead["nome"], lead["cidade"]),
        icon=ICONES["buscar"],
        width="stretch",
        help="Abre a pesquisa do Google numa nova aba: \"nome do negócio\" cidade instagram",
    )
    with st.form(f"form_ig_manual_{lead_id}", border=False):
        campo, botao = st.columns([3, 1], vertical_alignment="bottom")
        texto = campo.text_input(
            "Colar @ ou link do perfil", placeholder="@perfil ou instagram.com/perfil",
            help="Aceita o @ ou o link do perfil. Link de post, reel ou story não vale.",
        )
        salvar = botao.form_submit_button("Salvar", icon=ICONES["salvar"], width="stretch")
    if not salvar:
        return
    try:
        usuario = instagram.salvar_instagram_manual(lead_id, texto)
    except (ValueError, LookupError) as erro:
        st.error(str(erro), icon=ICONES["erro"])
        return
    except Exception as erro:  # noqa: BLE001
        st.error(mensagem_erro_supabase(erro, "salvar o Instagram"), icon=ICONES["erro"])
        return
    limpar_cache()
    st.session_state["aviso"] = f"@{usuario} salvo como Instagram de “{lead['nome'] or 'Lead'}”."
    st.session_state["aviso_icone"] = ICONES["confirmado"]
    st.rerun()


# Ícone de cada fonte e de cada resultado na linha do tempo do Instagram
ICONE_FONTE = {"google": "origem_google", "site": "origem_site", "busca": "origem_busca"}
ICONE_ESTADO = {
    instagram.ESTADO_ACEITO: ("correto", "ok"),
    instagram.ESTADO_SUGESTAO: ("sugestao", "ambar"),
    instagram.ESTADO_PENDENTE: ("pendente", "muted"),
}


def html_linha_do_tempo(tentativas) -> str:
    """
    As tentativas da busca do Instagram em uma linha, com ícones:
    [pino] Google: não tinha  >  [globo] Site: 2 páginas, nada  >  [lupa] Busca: @x [ok]
    Devolve "" se não houver tentativas registradas.
    """
    etapas = instagram.etapas_da_linha_do_tempo(tentativas)
    if not etapas:
        return ""
    pedacos = []
    for e in etapas:
        fonte = icone(ICONE_FONTE.get(e["fonte"], "erro"), "ig-fonte")
        estado = ""
        if e["estado"] in ICONE_ESTADO:
            chave, classe = ICONE_ESTADO[e["estado"]]
            estado = icone(chave, f"ig-estado {classe}", instagram.PALAVRA_ESTADO[e["estado"]])
        pedacos.append(f'<span class="ig-etapa">{fonte}{esc(e["texto"])}{estado}{esc(e["detalhe"])}</span>')
    return icone("seta", "ig-seta").join(pedacos)


def linha_do_tempo_instagram(lead: dict) -> None:
    """A linha do tempo da última procura do Instagram, no painel do lead."""
    etapas = html_linha_do_tempo(lead.get("instagram_tentativas"))
    if not etapas:
        if not vazio(lead.get("instagram_buscado_em")):
            st.caption(f"Última busca automática: {formatar_data(lead['instagram_buscado_em'])}")
        return
    meta = []
    if not vazio(lead.get("instagram_buscado_em")):
        meta.append(f"Última procura: {formatar_data(lead['instagram_buscado_em'])}")
    status = lead.get("instagram_status")
    if status in instagram.NOMES_STATUS:
        meta.append(f"resultado: {instagram.NOMES_STATUS[status]}")
    st.markdown(
        f'<div class="ig-tempo">{etapas}'
        f'<div class="ig-tempo-meta">{esc(" · ".join(meta))}</div></div>',
        unsafe_allow_html=True,
    )


def buscar_instagram_de_novo(lead_id: int) -> None:
    """Roda o 'Buscar Instagram de novo' e guarda o aviso para depois do rerun."""
    with st.spinner("Procurando o Instagram: Google, site e busca na Brave..."):
        try:
            final, controle = instagram.buscar_de_novo(lead_id)
        except Exception as erro:  # noqa: BLE001
            st.session_state["erro_acao"] = mensagem_erro_supabase(erro, "buscar o Instagram de novo")
            return
    limpar_cache()
    if final.get("instagram") and final.get("instagram_origem") in instagram.ICONES_ORIGEM:
        origem = final["instagram_origem"]
        texto = f"Instagram: @{final['instagram']} ({instagram.NOMES_ORIGEM[origem]})."
        st.session_state["aviso_icone"] = ICONES[instagram.ICONES_ORIGEM[origem]]
    elif final.get("instagram_sugerido"):
        texto = f"Sugestão: @{final['instagram_sugerido']}. Confirme ou rejeite no painel."
        st.session_state["aviso_icone"] = ICONES["sugestao"]
    elif final.get("instagram_status") == instagram.STATUS_PENDENTE:
        texto = "A busca na Brave não rodou; o lead ficou pendente."
        st.session_state["aviso_icone"] = ICONES["pendente"]
    else:
        texto = "Nenhum Instagram encontrado para este lead."
        st.session_state["aviso_icone"] = ICONES["nao_encontrado"]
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
                f"{instagram.DIAS_PARA_REPROCESSAR} dias.",
                icon=ICONES["info"],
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
            f"Google, site e busca. {brave} Continuar?",
            icon=ICONES["reprocessar"],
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
        st.success(texto, icon=ICONES["sucesso"])
    else:
        st.warning(texto, icon=ICONES["aviso"])


def remover_favorito(lead_id: int, nome: str) -> bool:
    """Apaga o lead da tabela leads (True se deu certo)."""
    try:
        database.remover_lead(lead_id)
    except Exception as erro:  # noqa: BLE001
        st.session_state["erro_acao"] = (
            f"Não foi possível remover no Supabase ({type(erro).__name__}). Tente de novo."
        )
        return False
    fechar_perfil()
    limpar_cache()
    st.session_state["aviso"] = f"“{nome}” removido dos favoritos."
    return True


def mover_para_referencias(lead_id: int, nome: str) -> bool:
    """O favorito vira referência e sai de Meus leads (True se deu certo)."""
    try:
        database.mudar_categoria(lead_id, database.CATEGORIA_REFERENCIA)
    except Exception as erro:  # noqa: BLE001
        st.session_state["erro_acao"] = mensagem_erro_supabase(erro, f"mover “{nome}” para referências")
        return False
    fechar_perfil()
    limpar_cache()
    st.session_state["aviso"] = f"“{nome}” movido para Referências."
    st.session_state["aviso_icone"] = ICONES["referencia"]
    return True


def formulario_status(lead: dict) -> None:
    """Seletor de status + observações, com botão Salvar."""
    opcoes = database.STATUS_VALIDOS
    atual = lead["status"] if lead["status"] in opcoes else "novo"

    st.markdown('<div class="rotulo-bloco">Acompanhamento</div>', unsafe_allow_html=True)
    with st.form(f"form_lead_{lead['id']}", border=False):
        status = st.selectbox(
            "Status", opcoes, index=opcoes.index(atual), format_func=rotulo_status
        )
        observacoes = st.text_area(
            "Observações", value=lead["observacoes"] or "", height=140,
            placeholder="ex: falei com o dono, pediu para retornar na segunda",
        )
        salvar = st.form_submit_button("Salvar", type="primary", icon=ICONES["salvar"], width="stretch")

    if salvar:
        try:
            database.atualizar_lead(int(lead["id"]), status=status, observacoes=observacoes.strip())
        except Exception as erro:  # noqa: BLE001
            st.error(f"Não foi possível salvar no Supabase ({type(erro).__name__}). Tente de novo.", icon=ICONES["erro"])
            return
        limpar_cache()
        st.session_state["aviso"] = (
            f"“{lead['nome'] or 'Lead'}” salvo como {rotulo_status(status)}."
        )
        st.session_state["aviso_icone"] = ICONES["salvar"]
        st.rerun()  # recarrega a tela toda: a lista atrás do pop-up já mostra o novo status
    st.caption(
        f"Favoritado em {formatar_data(lead['created_at'])} · atualizado em {formatar_data(lead['updated_at'])}"
    )


def botao_reprocessar_instagram(df: pd.DataFrame, coluna) -> None:
    """Botão 'Reprocessar Instagram' (favoritos pendentes / não encontrados há tempo)."""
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
            "Passa pela cascata (Google, site e busca) os favoritos com Instagram pendente, "
            f"ou não encontrado há mais de {instagram.DIAS_PARA_REPROCESSAR} dias. "
            "Antes de começar, mostra quantos serão processados."
        )
    coluna.button(
        f"Reprocessar Instagram · {len(elegiveis)}",
        key="btn_lote_instagram",
        icon=ICONES["reprocessar"],
        width="stretch",
        disabled=sem_colunas or "reprocessar_ig" in st.session_state,
        help=ajuda,
        on_click=preparar_reprocessamento,
        args=(elegiveis,),
    )


# ---------------------------------------------------------------------
# Revisar Instagram (conferir um por um: Correto / Errado)
# ---------------------------------------------------------------------

FILTRO_REV_TODOS = "Tudo a revisar"
FILTRO_REV_SUGESTOES = "Sugestões"
FILTROS_REV_ORIGEM = {
    "Busca": instagram.ORIGEM_BUSCA,
    "Site": instagram.ORIGEM_SITE,
    "Google": instagram.ORIGEM_GOOGLE,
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
        f"Revisar Instagram · {total}",
        key="btn_revisar_ig",
        icon=ICONES["revisar"],
        width="stretch",
        type="primary" if aberto else "secondary",
        help="Confira um por um os Instagrams não confirmados e as sugestões: "
        "Correto confirma, Errado rejeita (o @ nunca mais volta para esse lead).",
        on_click=lambda: st.session_state.update(revisar_ig=not aberto),
    )


def revisao_correto(lead_id: int, tipo: str) -> None:
    funcao = instagram.confirmar_sugestao if tipo == "sugestao" else instagram.marcar_correto
    _acao_instagram(funcao, lead_id, lambda u: f"@{u} confirmado." if u else "Nada para confirmar.")


def revisao_errado(lead_id: int, tipo: str) -> None:
    funcao = instagram.rejeitar_sugestao if tipo == "sugestao" else instagram.remover_instagram
    _acao_instagram(
        funcao, lead_id,
        lambda u: f"@{u} rejeitado: não volta mais para esse lead." if u else "Instagram removido.",
    )
    st.session_state["aviso_icone"] = ICONES["errado"]


def secao_revisar_instagram(df: pd.DataFrame) -> None:
    """Lista para conferir os Instagrams: nome, cidade, @, origem, confiança e tentativas."""
    if not st.session_state.get("revisar_ig"):
        return
    with st.container(key="revisao_ig"):
        titulo, filtro_col, site_col, fechar = st.columns([2.2, 1.6, 1.9, 0.7], vertical_alignment="bottom")
        titulo.markdown(
            f'<div class="secao-titulo">{icone("revisar")}Revisar Instagram</div>'
            '<div class="secao-desc">Abra o perfil e diga se é mesmo do negócio. '
            "Errado coloca o @ na lista de rejeitados e limpa o campo.</div>",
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
        origem_txt = icone("sugestao", "ambar") + "Sugestão"
    else:
        origem = item["origem"]
        chave = instagram.ICONES_ORIGEM.get(origem, "info")
        origem_txt = icone(chave) + esc(instagram.NOMES_ORIGEM.get(origem, origem or "?"))
    if confianca is not None:
        origem_txt += f" · confiança {int(confianca)}"
    etapas = html_linha_do_tempo(lead.get("instagram_tentativas"))
    tempo = (
        f'<div class="ig-tempo compacto">{etapas}</div>'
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
            f'<div class="cel">{link_instagram(item["usuario"])}'
            f'<div class="cel-meta">{origem_txt}</div></div>',
            unsafe_allow_html=True,
        )
        cols[2].markdown(tempo, unsafe_allow_html=True)
        cols[3].button("Correto", key=f"rev_ok_{tipo}_{lead_id}", icon=ICONES["correto"],
                       width="stretch", on_click=revisao_correto, args=(lead_id, tipo))
        cols[4].button("Errado", key=f"rev_err_{tipo}_{lead_id}", icon=ICONES["errado"],
                       width="stretch", on_click=revisao_errado, args=(lead_id, tipo))


def ids_fonte_site(df: pd.DataFrame) -> list[int]:
    return [int(i) for i in df.loc[df["instagram_origem"] == instagram.ORIGEM_SITE, "id"]]


def botao_refazer_site(df: pd.DataFrame, coluna) -> None:
    colunas = colunas_do_banco()
    sem_colunas = colunas is not None and not colunas.get("instagram_cascata")
    ids = ids_fonte_site(df)
    coluna.button(
        f"Refazer fonte site · {len(ids)}",
        key="btn_refazer_site",
        icon=ICONES["reprocessar"],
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
        f"deles é tirado e só volta se as regras novas o aceitarem (ou como sugestão). {brave}",
        icon=ICONES["aviso"],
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
        # Meus leads mostra SÓ os favoritos (as referências têm tela própria)
        df = so_categoria(carregar_leads(), database.CATEGORIA_FAVORITO)
    except database.ErroConfiguracao as erro:
        cabecalho_secao("Meus leads")
        st.error(f"{erro} Confira o arquivo .env (veja o README).", icon=ICONES["erro"])
        return
    except Exception as erro:  # noqa: BLE001
        cabecalho_secao("Meus leads")
        st.error(
            "Não foi possível carregar seus leads do Supabase. Confira sua "
            f"internet e o arquivo .env. ({type(erro).__name__})",
            icon=ICONES["erro"],
        )
        return

    if df.empty:
        cabecalho_secao("Meus leads", "Seus favoritos, com status e acompanhamento.", 0)
        cards_resumo(df)
        estado_vazio(
            "Nenhum favorito ainda",
            "Faça uma busca no painel Nova busca e clique em Favoritar nos que interessarem.",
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

    descricao = "Seus favoritos, com os melhores para abordar primeiro."
    if len(filtrado) != len(df):
        descricao = f"Mostrando {len(filtrado)} de {len(df)} favoritos (filtros ativos)."
    with espaco_cabecalho:
        cabecalho_secao("Meus leads", descricao, len(filtrado))
    acao.download_button(
        "Exportar CSV",
        data=gerar_csv(filtrado),
        file_name=f"leads_{date.today():%Y-%m-%d}.csv",
        mime="text/csv",
        icon=ICONES["exportar"],
        width="stretch",
        disabled=filtrado.empty,
        help="Baixa os leads filtrados, pronto para abrir no Excel.",
    )

    lista_favoritos(filtrado, filtros)
    mostrar_perfil_aberto(df)


# ---------------------------------------------------------------------
# Referências (negócios com site/Instagram bonito, para inspiração)
# ---------------------------------------------------------------------

def html_links_referencia(ref: dict) -> str:
    """Links do card: site, Instagram e Google Maps (só os que existem)."""
    links = []
    if url_segura(ref["website"]):
        links.append(
            f'{icone("site")}<a href="{esc(ref["website"])}" target="_blank" rel="noopener">'
            f'{esc(dominio(ref["website"]))}</a>'
        )
    if ref["instagram"]:
        links.append(f'{icone("instagram")}{link_instagram(ref["instagram"])}')
    if url_segura(ref["link_google_maps"]):
        links.append(
            f'{icone("maps")}<a href="{esc(ref["link_google_maps"])}" target="_blank" rel="noopener">'
            "Google Maps</a>"
        )
    if not links:
        return '<div class="ref-links"><span class="muted">Sem links salvos</span></div>'
    return '<div class="ref-links">' + "".join(f"<span>{l}</span>" for l in links) + "</div>"


def salvar_anotacao_referencia(ref_id: int, nome: str) -> None:
    """Callback: grava a anotação ('o que eu gostei') no campo observacoes."""
    texto = (st.session_state.get(f"anotacao_ref_{ref_id}") or "").strip()
    try:
        database.atualizar_lead(ref_id, observacoes=texto)
    except Exception as erro:  # noqa: BLE001
        st.session_state["erro_acao"] = mensagem_erro_supabase(erro, f"salvar a anotação de “{nome}”")
        return
    limpar_cache()
    st.session_state["aviso"] = f"Anotação de “{nome}” salva."


def mover_para_favoritos(ref_id: int, nome: str) -> None:
    """Callback: a referência vira favorito, com status 'novo'."""
    try:
        database.mudar_categoria(ref_id, database.CATEGORIA_FAVORITO, status="novo")
    except Exception as erro:  # noqa: BLE001
        st.session_state["erro_acao"] = mensagem_erro_supabase(erro, f"mover “{nome}” para favoritos")
        return
    st.session_state.pop("confirmar_remocao_ref", None)
    limpar_cache()
    st.session_state["aviso"] = f"“{nome}” movido para Meus leads (status Novo)."
    st.session_state["aviso_icone"] = ICONES["favoritar"]


def remover_referencia(ref_id: int, nome: str) -> None:
    """Callback: apaga a referência do banco."""
    try:
        database.remover_lead(ref_id)
    except Exception as erro:  # noqa: BLE001
        st.session_state["erro_acao"] = (
            f"Não foi possível remover no Supabase ({type(erro).__name__}). Tente de novo."
        )
        return
    st.session_state.pop("confirmar_remocao_ref", None)
    limpar_cache()
    st.session_state["aviso"] = f"“{nome}” removido das referências."


def cartao_referencia(ref: dict) -> None:
    """Um card da grade de referências."""
    ref_id = int(ref["id"])
    nome = ref["nome"] or "(sem nome)"
    with st.container(key=f"cartao_ref_{ref_id}"):
        st.markdown(
            f'<div class="ref-nome">{esc(nome)}</div>'
            f'<div class="ref-meta">{esc((ref["nicho"] or "-").capitalize())} · '
            f'{esc(local(ref["cidade"], ref["uf"]))} · salvo em {formatar_dia(ref["created_at"])}</div>'
            f"{html_links_referencia(ref)}",
            unsafe_allow_html=True,
        )
        chave = f"anotacao_ref_{ref_id}"
        if chave not in st.session_state:
            st.session_state[chave] = ref["observacoes"] or ""
        st.text_area(
            "O que eu gostei",
            key=chave,
            height=90,
            placeholder="ex: paleta escura com dourado, fotos grandes no topo, menu fixo",
        )
        st.button(
            "Salvar anotação", key=f"salvar_ref_{ref_id}", icon=ICONES["salvar"], width="stretch",
            on_click=salvar_anotacao_referencia, args=(ref_id, nome),
        )

        if st.session_state.get("confirmar_remocao_ref") == ref_id:
            st.warning("Remover esta referência? A anotação também será apagada.", icon=ICONES["aviso"])
            c1, c2 = st.columns(2)
            c1.button(
                "Remover", key="btn_confirmar_remocao_ref", width="stretch",
                on_click=remover_referencia, args=(ref_id, nome),
            )
            c2.button(
                "Cancelar", key=f"cancelar_remocao_ref_{ref_id}", width="stretch",
                on_click=lambda: st.session_state.pop("confirmar_remocao_ref", None),
            )
            return

        c1, c2 = st.columns([1.65, 1])
        c1.button(
            "Mover para favoritos", key=f"mover_fav_{ref_id}", icon=ICONES["favoritar"], width="stretch",
            help="Vira um lead para vender em Meus leads, com status Novo.",
            on_click=mover_para_favoritos, args=(ref_id, nome),
        )
        c2.button(
            "Remover", key=f"remover_ref_{ref_id}", icon=ICONES["remover"], width="stretch",
            on_click=lambda: st.session_state.update(confirmar_remocao_ref=ref_id),
        )


def secao_referencias() -> None:
    try:
        df = so_categoria(carregar_leads(), database.CATEGORIA_REFERENCIA)
    except database.ErroConfiguracao as erro:
        cabecalho_secao("Referências")
        st.error(f"{erro} Confira o arquivo .env (veja o README).", icon=ICONES["erro"])
        return
    except Exception as erro:  # noqa: BLE001
        cabecalho_secao("Referências")
        st.error(
            "Não foi possível carregar suas referências do Supabase. Confira sua "
            f"internet e o arquivo .env. ({type(erro).__name__})",
            icon=ICONES["erro"],
        )
        return

    if df.empty:
        cabecalho_secao("Referências", "Sites e Instagrams bonitos, guardados como inspiração.", 0)
        estado_vazio(
            "Nenhuma referência ainda",
            "Nos resultados da busca, clique em Referência nos negócios com site ou "
            "Instagram bonito.",
        )
        return

    topo, acao = st.columns([4, 1], vertical_alignment="bottom")
    with topo:
        espaco_cabecalho = st.empty()

    with st.container(key="barra_filtros"):
        f1, f2 = st.columns([1, 2])
        nichos = sorted(df["nicho"].dropna().unique())
        nicho = f1.selectbox("Nicho", [TODOS] + nichos, key="filtro_ref_nicho",
                             format_func=lambda n: n if n == TODOS else n.capitalize())
        busca = f2.text_input("Buscar por nome", key="filtro_ref_nome",
                              placeholder="Digite parte do nome", icon=ICONES["buscar"])

    filtrado = df
    if nicho != TODOS:
        filtrado = filtrado[filtrado["nicho"] == nicho]
    if busca.strip():
        termo = sem_acento(busca.strip())
        filtrado = filtrado[filtrado["nome"].fillna("").map(sem_acento).str.contains(termo, regex=False)]
    filtrado = filtrado.sort_values("created_at", ascending=False)

    descricao = "Sites e Instagrams bonitos, guardados como inspiração. Mais recentes primeiro."
    if len(filtrado) != len(df):
        descricao = f"Mostrando {len(filtrado)} de {len(df)} referências (filtros ativos)."
    with espaco_cabecalho:
        cabecalho_secao("Referências", descricao, len(filtrado))
    acao.download_button(
        "Exportar CSV",
        data=gerar_csv(filtrado),
        file_name=f"referencias_{date.today():%Y-%m-%d}.csv",
        mime="text/csv",
        icon=ICONES["exportar"],
        width="stretch",
        disabled=filtrado.empty,
        help="Baixa as referências filtradas (com a categoria e a anotação), pronto para o Excel.",
        key="exportar_referencias",
    )

    if filtrado.empty:
        estado_vazio("Nada encontrado", "Nenhuma referência combina com os filtros.")
        return

    refs = [
        {k: (None if vazio(v) else v) for k, v in linha.items()}
        for linha in filtrado.to_dict("records")
    ]
    for inicio in range(0, len(refs), CARDS_POR_LINHA):
        colunas = st.columns(CARDS_POR_LINHA, gap="medium")
        for coluna, ref in zip(colunas, refs[inicio : inicio + CARDS_POR_LINHA]):
            with coluna:
                cartao_referencia(ref)


# ---------------------------------------------------------------------
# Início (números + próximos passos) e Dashboard (gráficos e tabelas)
# ---------------------------------------------------------------------

ROTULOS_FUNIL = {**ROTULOS_STATUS}


def cabecalho_painel(titulo: str, descricao: str = "", valor: str = "", delta: str = "") -> None:
    """Topo de um painel: título + descrição à esquerda, número de destaque à direita."""
    desc = f'<div class="painel-desc">{esc(descricao)}</div>' if descricao else ""
    lado = ""
    if valor:
        selo_delta = f'<div style="margin-top:0.25rem">{delta}</div>' if delta else ""
        lado = f'<div><div class="painel-valor num">{esc(valor)}</div>{selo_delta}</div>'
    st.markdown(
        f'<div class="painel-topo"><div><div class="painel-titulo">{esc(titulo)}</div>{desc}</div>{lado}</div>',
        unsafe_allow_html=True,
    )


def html_delta(texto: str, tom: str = "") -> str:
    """Etiqueta pequena ao lado de um número (verde, neutra ou âmbar)."""
    return f'<span class="delta {tom}">{esc(texto)}</span>'


def grafico_trajetoria(dados: pd.DataFrame):
    """Linha suave (spline) do total de favoritos, com área em degradê e cursor."""
    import altair as alt

    eixo_x = alt.X(
        "data:T",
        axis=alt.Axis(format="%d/%m", tickCount=6, grid=False, domain=False, ticks=False, title=None, labelPadding=8),
    )
    eixo_y = alt.Y(
        "acumulado:Q",
        axis=alt.Axis(tickCount=4, format="d", domain=False, ticks=False, title=None, labelPadding=8),
        scale=alt.Scale(zero=True, nice=True),
    )
    base = alt.Chart(dados).encode(x=eixo_x)
    degrade = alt.Gradient(
        gradient="linear",
        stops=[
            alt.GradientStop(color="rgba(16,185,129,0)", offset=0),
            alt.GradientStop(color="rgba(16,185,129,0.24)", offset=1),
        ],
        x1=1, x2=1, y1=1, y2=0,
    )
    area = base.mark_area(interpolate="monotone", color=degrade).encode(y=eixo_y)
    linha = base.mark_line(interpolate="monotone", strokeWidth=2, color=CORES["dado"]).encode(y=eixo_y)

    # Cursor: passa o mouse e aparece a linha vertical, o ponto e os números do dia
    cursor = alt.selection_point(fields=["data"], nearest=True, on="pointerover", clear="pointerout", empty=False)
    alvo = base.mark_point(opacity=0, size=400).encode(
        y=eixo_y,
        tooltip=[
            alt.Tooltip("data:T", title="Dia", format="%d/%m/%Y"),
            alt.Tooltip("acumulado:Q", title="Favoritos no total"),
            alt.Tooltip("novos:Q", title="Salvos no dia"),
        ],
    ).add_params(cursor)
    regua = base.mark_rule(color=CORES["borda"], strokeWidth=1).encode(
        opacity=alt.condition(cursor, alt.value(1), alt.value(0))
    )
    ponto = base.mark_point(filled=True, size=64, color=CORES["dado"], stroke=CORES["fundo"], strokeWidth=2).encode(
        y=eixo_y, opacity=alt.condition(cursor, alt.value(1), alt.value(0))
    )
    return (
        alt.layer(area, regua, linha, ponto, alvo)
        .properties(height=230)
        .configure(background="transparent", font=FONTE)
        .configure_view(stroke=None)
        .configure_axis(
            labelColor=CORES["texto_4"], labelFontSize=11, gridColor=CORES["grade"], gridWidth=1,
        )
    )


def painel_trajetoria(favoritos: pd.DataFrame) -> None:
    dados = painel.trajetoria(favoritos)
    no_periodo = int(dados["novos"].sum())
    with st.container(key="painel_trajetoria"):
        cabecalho_painel(
            "Trajetória do pipeline",
            f"Total de favoritos ao fim de cada dia · últimos {painel.DIAS_TRAJETORIA} dias",
            formatar_inteiro(int(dados["acumulado"].iloc[-1])),
            html_delta(f"+{no_periodo} em {painel.DIAS_TRAJETORIA} dias", "" if no_periodo else "neutro"),
        )
        if favoritos.empty:
            estado_vazio("Sem favoritos ainda", "O gráfico começa quando você favoritar o primeiro lead.")
            return
        st.altair_chart(grafico_trajetoria(dados), width="stretch", theme=None)


def painel_funil(favoritos: pd.DataFrame) -> None:
    linhas = painel.funil(favoritos)
    maior = max((l["qtd"] for l in linhas), default=0) or 1
    with st.container(key="painel_funil"):
        cabecalho_painel("Funil por status", "Onde estão seus favoritos agora")
        corpo = "".join(
            '<div class="funil-linha">'
            f'<span>{esc(ROTULOS_FUNIL.get(l["status"], l["status"]))}</span>'
            f'<div class="funil-trilho"><div class="funil-barra{" neutra" if l["status"] == "descartado" else ""}" '
            f'style="width:{100 * l["qtd"] / maior:.1f}%"></div></div>'
            f'<span class="funil-num">{l["qtd"]}</span>'
            f'<span class="funil-pct">{l["pct"]}%</span></div>'
            for l in linhas
        )
        st.markdown(f'<div class="funil">{corpo}</div>', unsafe_allow_html=True)


# Proporção das colunas de "Próximos passos" (etiqueta, negócio, informação, Abrir)
COLUNAS_PASSO = [0.9, 3.2, 1.5, 1]


def linha_passo(lead: dict, chave: str, lado: str) -> None:
    """Uma linha de 'Próximos passos': etiqueta, nome, informação e botão Abrir."""
    if chave == "abordar":
        etiqueta = html_score(lead["score_oportunidade"])
    else:
        etiqueta = tag_status(lead["status"])
    negocio = (
        f'<div class="cel-nome">{esc(lead["nome"] or "(sem nome)")}</div>'
        f'<div class="cel-meta">{esc(lead["nicho"] or "-")} · {esc(local(lead["cidade"], lead.get("uf")))}</div>'
    )
    linha_tabela(f"passo_{chave}_{lead['id']}", COLUNAS_PASSO,
                 [etiqueta, negocio, f'<div class="passo-num">{lado}</div>'], lead["id"])


def painel_proximos_passos(favoritos: pd.DataFrame) -> None:
    abordar = painel.abordar_agora(favoritos)
    retomar = painel.retomar_contato(favoritos)
    sugestoes = painel.sugestoes_instagram(favoritos)
    with st.container(key="painel_passos"):
        cabecalho_painel("Próximos passos", "O que fazer hoje, em ordem de prioridade")
        if not (abordar or retomar or sugestoes):
            estado_vazio(
                "Nada pendente",
                "Quando você favoritar leads, os melhores para abordar aparecem aqui.",
            )
            return

        if abordar:
            st.markdown(
                f'<div class="passos-grupo">Abordar agora <span class="contador num">{len(abordar)}</span></div>',
                unsafe_allow_html=True,
            )
            for lead in abordar:
                tem_zap = numero_whatsapp(lead["telefone"]) is not None
                lado = "WhatsApp pronto" if tem_zap else '<span class="muted">sem WhatsApp</span>'
                linha_passo(lead, "abordar", lado)

        if retomar:
            st.markdown(
                f'<div class="passos-grupo">Retomar contato <span class="contador num">{len(retomar)}</span></div>',
                unsafe_allow_html=True,
            )
            for lead in retomar:
                dias = lead.get("dias_parado") or 0
                lado = "atualizado hoje" if dias == 0 else f"parado há {dias} dia{'s' if dias != 1 else ''}"
                linha_passo(lead, "retomar", lado)

        if sugestoes:
            st.markdown('<div class="passos-grupo">Instagram</div>', unsafe_allow_html=True)
            texto, botao = st.columns([4.6, 1], vertical_alignment="center")
            texto.markdown(
                f'<div class="aviso-linha">{icone("sugestao", "ambar")}{sugestoes} sugest{"ões" if sugestoes != 1 else "ão"} de '
                "Instagram esperando você confirmar</div>",
                unsafe_allow_html=True,
            )
            if botao.button("Revisar", key="home_revisar_ig", icon=ICONES["revisar"], width="stretch"):
                st.session_state["revisar_ig"] = True
                st.switch_page(PAGINAS["leads"])


def painel_nichos(favoritos: pd.DataFrame) -> None:
    linhas = painel.por_nicho(favoritos)
    with st.container(key="painel_nichos"):
        cabecalho_painel("Desempenho por nicho", "Seus favoritos, agrupados pelo nicho da busca")
        if not linhas:
            estado_vazio("Sem dados", "Aparece quando houver favoritos.")
            return
        corpo = "".join(
            f'<tr><td>{esc(l["nicho"])}</td><td class="n">{l["leads"]}</td>'
            f'<td class="n">{l["sem_site_pct"]}%</td><td class="n">{l["contatados"]}</td>'
            f'<td class="n">{l["fechados"]}</td></tr>'
            for l in linhas
        )
        st.markdown(
            '<table class="tabela-mini"><thead><tr><th>Nicho</th><th class="n">Leads</th>'
            '<th class="n">Sem site</th><th class="n">Contat.</th><th class="n">Fech.</th></tr></thead>'
            f"<tbody>{corpo}</tbody></table>",
            unsafe_allow_html=True,
        )


def carregar_favoritos_e_referencias() -> tuple[pd.DataFrame, pd.DataFrame] | None:
    """Favoritos e referências do Supabase; None (com o erro na tela) se falhar."""
    try:
        df = carregar_leads()
    except database.ErroConfiguracao as erro:
        st.error(f"{erro} Confira o arquivo .env (veja o README).", icon=ICONES["erro"])
        return None
    except Exception as erro:  # noqa: BLE001
        st.error(
            "Não foi possível carregar seus dados do Supabase. Confira sua internet "
            f"e o arquivo .env. ({type(erro).__name__})",
            icon=ICONES["erro"],
        )
        return None
    return so_categoria(df, database.CATEGORIA_FAVORITO), so_categoria(df, database.CATEGORIA_REFERENCIA)


def secao_inicio() -> None:
    """Início: os números do funil e o que fazer hoje."""
    dados = carregar_favoritos_e_referencias()
    if dados is None:
        return
    favoritos, referencias = dados
    n = painel.numeros(favoritos, referencias)

    def delta_semana(qtd: int) -> str:
        return html_delta(f"+{qtd} em 7 dias", "") if qtd else html_delta("0 em 7 dias", "neutro")

    html_cards(
        [
            ("favoritos", "Favoritos", n["favoritos"], "leads no seu funil", delta_semana(n["favoritos_semana"])),
            ("sem_site", "Sem site", n["sem_site"], f"{n['sem_site_pct']}% dos favoritos", ""),
            ("contatados", "Contatados", n["contatados"], f"{n['contatados_pct']}% já abordados", ""),
            ("em_conversa", "Em conversa", n["em_conversa"], "respondeu ou negociando",
             html_delta("retomar", "atencao") if n["em_conversa"] else ""),
            ("fechados", "Fechados", n["fechados"], f"{n['conversao_pct']}% dos contatados", ""),
            ("referencias", "Referências", n["referencias"], "inspirações guardadas",
             delta_semana(n["referencias_semana"])),
        ],
        colunas=6,
    )
    painel_proximos_passos(favoritos)
    mostrar_perfil_aberto(favoritos)


def secao_dashboard() -> None:
    """Dashboard: trajetória do pipeline, funil e desempenho por nicho."""
    dados = carregar_favoritos_e_referencias()
    if dados is None:
        return
    favoritos, _ = dados
    painel_trajetoria(favoritos)
    esquerda, direita = st.columns([1, 1.25], gap="medium")
    with esquerda:
        painel_funil(favoritos)
    with direita:
        painel_nichos(favoritos)


# ---------------------------------------------------------------------
# Mensagens (modelo da mensagem de WhatsApp) e Configurações
# ---------------------------------------------------------------------

LEAD_EXEMPLO = {"nome": "Barbearia do Zé", "cidade": "Curitiba", "nicho": "barbearia"}
TITULOS_MODELO = {
    "sem_site": ("Para quem NÃO tem site", "Usada quando o lead não tem site (ou só tem rede social)."),
    "com_site": ("Para quem JÁ tem site", "Usada quando o lead já tem um site próprio."),
}


def salvar_mensagens() -> None:
    """Callback: grava os dois modelos no arquivo mensagens.json."""
    modelos = {tipo: st.session_state.get(f"modelo_{tipo}", "") for tipo in mensagens.PADRAO}
    if any(not texto.strip() for texto in modelos.values()):
        st.session_state["erro_acao"] = "As duas mensagens precisam de algum texto."
        return
    try:
        mensagens.salvar(modelos)
    except OSError as erro:
        st.session_state["erro_acao"] = f"Não foi possível salvar o arquivo ({type(erro).__name__})."
        return
    st.session_state["aviso"] = "Mensagens salvas. Os próximos leads abertos já usam o texto novo."
    st.session_state["aviso_icone"] = ICONES["salvar"]


def restaurar_mensagens() -> None:
    """Callback: volta os dois modelos para o texto original."""
    try:
        mensagens.restaurar_padrao()
    except OSError as erro:
        st.session_state["erro_acao"] = f"Não foi possível apagar o arquivo ({type(erro).__name__})."
        return
    for tipo, texto in mensagens.PADRAO.items():
        st.session_state[f"modelo_{tipo}"] = texto
    st.session_state["aviso"] = "Mensagens voltaram para o texto original."
    st.session_state["aviso_icone"] = ICONES["restaurar"]


def secao_mensagens() -> None:
    """Edição das duas mensagens de abordagem, com prévia ao lado."""
    salvas = mensagens.carregar()
    campos = " ".join(f"{{{c}}}" for c in mensagens.CAMPOS)
    for tipo in mensagens.PADRAO:
        chave = f"modelo_{tipo}"
        if chave not in st.session_state:
            st.session_state[chave] = salvas[tipo]
        titulo, descricao = TITULOS_MODELO[tipo]
        with st.container(key=f"painel_modelo_{tipo}"):
            cabecalho_painel(titulo, descricao)
            editar, previa = st.columns([1.2, 1], gap="large")
            editar.text_area(
                titulo, key=chave, height=170, label_visibility="collapsed",
                help=f"Campos que viram dados do lead: {campos}",
            )
            texto = mensagens.preencher(st.session_state[chave], LEAD_EXEMPLO)
            previa.markdown(
                f'<div class="previa"><div class="previa-rotulo">{icone("whatsapp")}Prévia com '
                f'“{esc(LEAD_EXEMPLO["nome"])}”</div><div class="previa-texto">{esc(texto)}</div></div>',
                unsafe_allow_html=True,
            )

    st.caption(
        f"{ICONES['info']} Escreva **{{nome}}** onde deve entrar o nome do negócio "
        "(também valem **{cidade}** e **{nicho}**). Você ainda pode ajustar o texto de cada "
        "lead antes de abrir o WhatsApp."
    )
    c1, c2, _ = st.columns([1, 1.2, 3])
    c1.button("Salvar mensagens", type="primary", icon=ICONES["salvar"], width="stretch",
              key="btn_salvar_mensagens", on_click=salvar_mensagens)
    c2.button("Restaurar padrão", icon=ICONES["restaurar"], width="stretch",
              key="btn_restaurar_mensagens", on_click=restaurar_mensagens)


def secao_configuracoes() -> None:
    with st.container(key="painel_vistos"):
        area_leads_vistos()
    with st.container(key="painel_limpeza"):
        area_limpeza_antigos()


# ---------------------------------------------------------------------
# Montagem da página
# ---------------------------------------------------------------------

def supabase_conectado() -> bool:
    """True se os dados do Supabase carregaram (usa o mesmo cache da tela)."""
    try:
        carregar_leads()
        return True
    except Exception:  # noqa: BLE001
        return False


def cabecalho_pagina(
    titulo: str = "Pipeline de leads",
    descricao: str = "",
    sobre: str = "Prospecção · Sites para pequenos negócios",
) -> None:
    """Topo de cada tela: selo com o status do Supabase, título e data de hoje."""
    hoje = datetime.now().strftime("%d/%m/%Y")
    conectado = supabase_conectado()
    texto_selo = esc(sobre) if conectado else f"{esc(sobre)} · Supabase desconectado"
    desc = f'<div class="topo-desc">{esc(descricao)}</div>' if descricao else ""
    st.markdown(
        f'<div class="topo"><div>{selo(texto_selo, atencao=not conectado)}'
        f'<div class="topo-titulo">{esc(titulo)}</div>{desc}</div>'
        f'<div class="topo-meta num">Hoje, {hoje}</div></div>',
        unsafe_allow_html=True,
    )


def mostrar_avisos() -> None:
    """Confirmações (toast) e erros guardados pelos botões."""
    aviso = st.session_state.pop("aviso", None)
    icone = st.session_state.pop("aviso_icone", None) or ":material/check_circle:"
    if aviso:
        st.toast(aviso, icon=icone)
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
            "categoria": database.coluna_categoria_existe(),
            "leads_vistos": database.tabela_vistos_existe(),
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
    if not colunas.get("categoria", True):
        faltando.append("`sql/adicionar_coluna_categoria.sql` (Referências)")
    if not colunas.get("leads_vistos", True):
        faltando.append("`sql/criar_tabela_leads_vistos.sql` (esconder leads vistos nas últimas 48 h)")
    if faltando:
        st.warning(
            "**Falta um passo no banco:** rode no SQL Editor do Supabase o(s) arquivo(s) "
            + " e ".join(faltando)
            + ". Até lá, as funções que dependem dele ficam desligadas. "
            "Depois de rodar, recarregue a página (F5).",
            icon=":material/database:",
        )


def pagina(titulo: str, descricao: str, sobre: str, conteudo) -> None:
    """Esqueleto comum de toda tela: topo, avisos do banco, toasts e conteúdo."""
    cabecalho_pagina(titulo, descricao, sobre)
    aviso_colunas_banco()
    mostrar_avisos()
    conteudo()


def pagina_inicio() -> None:
    pagina("Início", "Seus números e o que fazer hoje.", "Prospecção · Visão geral", secao_inicio)


def pagina_leads() -> None:
    def conteudo() -> None:
        secao_nova_busca()
        secao_resultados()
        secao_meus_leads()

    pagina("Meus leads", "Busque, avalie os resultados e acompanhe seus favoritos.",
           "Prospecção · Pipeline", conteudo)


def pagina_referencias() -> None:
    pagina("Referências", "Sites e Instagrams bonitos, guardados como inspiração.",
           "Prospecção · Inspiração", secao_referencias)


def pagina_dashboard() -> None:
    pagina("Dashboard", "Como seu pipeline está evoluindo.", "Análise · Painel de operações",
           secao_dashboard)


def pagina_mensagens() -> None:
    pagina("Mensagens", "O texto que abre a conversa no WhatsApp com cada lead.",
           "Configurações · Abordagem", secao_mensagens)


def pagina_configuracoes() -> None:
    pagina("Configurações", "Leads escondidos das buscas e limpeza do banco.",
           "Configurações · Sistema", secao_configuracoes)


def main() -> None:
    aplicar_estilo()
    PAGINAS.update({
        "inicio": st.Page(pagina_inicio, title="Início", icon=ICONES["inicio"], url_path="inicio", default=True),
        "leads": st.Page(pagina_leads, title="Meus leads", icon=ICONES["meus_leads"], url_path="leads"),
        "referencias": st.Page(pagina_referencias, title="Referências", icon=ICONES["referencias"],
                               url_path="referencias"),
        "dashboard": st.Page(pagina_dashboard, title="Dashboard", icon=ICONES["dashboard"], url_path="dashboard"),
        "mensagens": st.Page(pagina_mensagens, title="Mensagens", icon=ICONES["mensagens"], url_path="mensagens"),
        "configuracoes": st.Page(pagina_configuracoes, title="Configurações", icon=ICONES["configuracoes"],
                                 url_path="configuracoes"),
    })
    # O menu padrão do Streamlit fica escondido: o nosso (em grupos) é montado à mão
    atual = st.navigation(list(PAGINAS.values()), position="hidden")
    menu_lateral(atual)
    atual.run()


main()
