"""
Padrão visual do sistema (tema escuro de "painel de operações").

Adaptado de um dashboard React/Tailwind (estilo TraceRocket) para Streamlit:
    - fundo quase preto (#08090c), cartões um tom acima, bordas finas;
    - textos em tons de cinza neutro (neutral-100/300/400/500);
    - UM acento: esmeralda (emerald-400 nos textos, emerald-500 nos dados);
    - botões compactos (altura 32px, texto 12-13px, cantos de 8px);
      o principal é "tingido" (fundo esmeralda 10% + borda 30%);
    - ponto pulsando = status ao vivo (ex: Supabase conectado).

Princípios de movimento (Emil Kowalski):
    - nada anima nas ações repetidas o dia todo (linhas, filtros, tabela);
    - botões "afundam" 3% ao clicar (160ms, ease-out forte): resposta imediata;
    - só animamos transform/opacity (rodam na placa de vídeo);
    - hover só em mouse de verdade (@media hover), nunca no toque;
    - quem pede "menos movimento" no sistema não vê pulso nem escala.

COMO USAR DAQUI PARA FRENTE: toda tela nova usa as variáveis (--fundo,
--superficie, --texto-2, --acento...) e as classes daqui. Não crie cores
soltas no app.py. As cores dos widgets nativos (campos, tabela, menus)
ficam em .streamlit/config.toml e precisam combinar com estas.
"""

import streamlit as st

# Cores usadas fora do CSS (gráficos do Altair, por exemplo)
CORES = {
    "fundo": "#08090c",
    "superficie": "#0e0f13",
    "borda": "#22252b",
    "grade": "#1a1c21",
    "texto": "#f5f5f5",
    "texto_2": "#d4d4d4",
    "texto_3": "#a3a3a3",
    "texto_4": "#737373",
    "acento": "#34d399",        # textos e destaques (emerald-400)
    "dado": "#10b981",          # linhas e barras de gráficos (emerald-500, validado no fundo escuro)
    "dado_neutro": "#3f434b",   # barras "fora do funil" (descartado)
}
FONTE = "Inter, system-ui, -apple-system, Segoe UI, sans-serif"

CSS = """
:root {
  --ease-out: cubic-bezier(0.23, 1, 0.32, 1);
  --fundo: #08090c;
  --superficie: #0e0f13;
  --superficie-2: #13151a;
  --superficie-3: #1a1c22;
  --borda: #22252b;
  --borda-forte: #2e3138;
  --borda-suave: #17191e;
  --texto: #f5f5f5;
  --texto-2: #d4d4d4;
  --texto-3: #a3a3a3;
  --texto-4: #737373;
  --acento: #34d399;
  --acento-claro: #6ee7b7;
  --acento-forte: #10b981;
  --acento-fundo: rgba(16, 185, 129, 0.10);
  --acento-fundo-2: rgba(16, 185, 129, 0.18);
  --acento-borda: rgba(16, 185, 129, 0.30);
  --ambar: #fbbf24;
  --ambar-fundo: rgba(245, 158, 11, 0.10);
  --ambar-borda: rgba(245, 158, 11, 0.30);
  --perigo: #f87171;
  --perigo-fundo: rgba(239, 68, 68, 0.10);
  --perigo-borda: rgba(239, 68, 68, 0.32);
  --sombra: inset 0 1px 0 rgba(255, 255, 255, 0.03), 0 1px 2px rgba(0, 0, 0, 0.45);
  --raio: 8px;
}

/* ------------------------------------------------------------------ */
/* Estrutura da página                                                 */
/* ------------------------------------------------------------------ */
[data-testid="stHeader"] { background: rgba(8, 9, 12, 0.85); backdrop-filter: blur(8px);
  border-bottom: 1px solid var(--borda-suave); }
[data-testid="stMainBlockContainer"] { padding-top: 4.25rem; padding-bottom: 4rem; max-width: 1440px; }
.num, .pill, .tag, .kpi-valor, .resumo b, .funil-num, .passo-num { font-variant-numeric: tabular-nums; }
[data-testid="stMarkdownContainer"] a { color: var(--acento); }

/* Cabeçalho da página: selo de status + título + data */
.topo { display: flex; align-items: flex-end; justify-content: space-between; flex-wrap: wrap; gap: 0.75rem 1rem;
        padding-bottom: 1.125rem; margin-bottom: 0.5rem; border-bottom: 1px solid var(--borda); }
.topo-titulo { font-size: 1.5rem; font-weight: 650; letter-spacing: -0.02em; color: var(--texto); line-height: 1.2;
               margin-top: 0.5rem; }
.topo-desc { font-size: 0.8125rem; color: var(--texto-3); margin-top: 0.25rem; }
.topo-meta { display: inline-flex; align-items: center; height: 2rem; padding: 0 0.75rem; font-size: 0.75rem;
             font-weight: 500; color: var(--texto-2); background: var(--superficie); border: 1px solid var(--borda);
             border-radius: var(--raio); }

/* Selo com ponto de status (verde pulsando = ao vivo; âmbar = atenção) */
.selo { display: inline-flex; align-items: center; gap: 0.5rem; font-size: 0.75rem; font-weight: 500; color: var(--texto-2); }
.ponto { position: relative; width: 8px; height: 8px; border-radius: 999px; background: var(--acento); flex: none; }
.ponto::after { content: ""; position: absolute; inset: 0; border-radius: inherit; background: inherit;
                animation: pulso 2s cubic-bezier(0.4, 0, 0.6, 1) infinite; }
.ponto.atencao { background: var(--ambar); }
.ponto.atencao::after { animation: none; }
@keyframes pulso { 0% { transform: scale(1); opacity: 0.55; } 70%, 100% { transform: scale(2.4); opacity: 0; } }

/* Título de seção */
.secao { margin: 1rem 0 0.25rem; }
.secao-titulo { display: flex; align-items: center; gap: 0.5rem; font-size: 0.9375rem; font-weight: 600; color: var(--texto); }
.secao-desc { font-size: 0.8125rem; color: var(--texto-3); margin-top: 0.125rem; }
.contador { font-size: 0.6875rem; font-weight: 600; color: var(--texto-2); background: var(--superficie-3);
            border: 1px solid var(--borda); border-radius: 999px; padding: 0.0625rem 0.5rem; }
.rotulo-bloco { font-size: 0.6875rem; font-weight: 600; letter-spacing: 0.06em; text-transform: uppercase;
                color: var(--texto-4); margin-bottom: 0.375rem; }

/* ------------------------------------------------------------------ */
/* Cards de status (números)                                           */
/* ------------------------------------------------------------------ */
.kpis { display: grid; grid-template-columns: repeat(var(--colunas, 4), minmax(0, 1fr)); gap: 0.75rem; margin: 0.75rem 0 1rem; }
@media (max-width: 1280px) { .kpis[style*="--colunas:6"] { grid-template-columns: repeat(3, minmax(0, 1fr)); } }
@media (max-width: 1100px) { .kpis, .kpis[style*="--colunas:6"] { grid-template-columns: repeat(2, minmax(0, 1fr)); } }
.kpi { background: var(--superficie); border: 1px solid var(--borda); border-radius: var(--raio);
       box-shadow: var(--sombra); padding: 0.875rem 1rem 0.9375rem; min-width: 0; }
.kpi-topo { display: flex; align-items: center; justify-content: space-between; gap: 0.5rem; }
.kpi-rotulo { display: inline-flex; align-items: center; gap: 0.4375rem; font-size: 0.75rem; font-weight: 500; color: var(--texto-3);
              min-width: 0; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.kpi-icone { display: grid; place-items: center; width: 22px; height: 22px; border-radius: 6px; font-size: 0.75rem;
             background: var(--superficie-3); border: 1px solid var(--borda); }
.kpi-linha { display: flex; align-items: center; justify-content: space-between; gap: 0.5rem; margin-top: 0.625rem; min-width: 0; }
.kpi-valor { font-size: 1.75rem; font-weight: 650; letter-spacing: -0.03em; color: var(--texto); line-height: 1.15; }
.kpi-detalhe { font-size: 0.75rem; color: var(--texto-4); margin-top: 0.25rem; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.delta { display: inline-flex; align-items: center; height: 1.25rem; padding: 0 0.4375rem; border-radius: 999px; font-size: 0.6875rem;
         font-weight: 600; white-space: nowrap; color: var(--acento); background: var(--acento-fundo); border: 1px solid var(--acento-borda); }
.delta.neutro { color: var(--texto-3); background: var(--superficie-3); border-color: var(--borda); }
.delta.atencao { color: var(--ambar); background: var(--ambar-fundo); border-color: var(--ambar-borda); }

/* ------------------------------------------------------------------ */
/* Painéis (containers marcados com key)                               */
/* ------------------------------------------------------------------ */
.st-key-barra_filtros, .st-key-moldura_resultados, .st-key-moldura_favoritos, [class*="st-key-painel_"],
.st-key-revisao_ig {
  background: var(--superficie); border: 1px solid var(--borda); border-radius: var(--raio); box-shadow: var(--sombra);
}
.st-key-barra_filtros { padding: 0.75rem 1rem 0.875rem; }
[class*="st-key-painel_"] { padding: 1rem 1.125rem 1.125rem; }
.st-key-moldura_resultados, .st-key-lista_resultados, .st-key-moldura_favoritos { gap: 0; overflow: hidden; }
.st-key-lista_resultados { overflow-y: auto; }
.painel-topo { display: flex; align-items: flex-start; justify-content: space-between; gap: 0.75rem; }
.painel-titulo { font-size: 0.875rem; font-weight: 600; color: var(--texto); }
.painel-desc { font-size: 0.75rem; color: var(--texto-4); margin-top: 0.125rem; }
.painel-valor { font-size: 1.375rem; font-weight: 650; letter-spacing: -0.02em; color: var(--texto); text-align: right; line-height: 1.2; }

/* ------------------------------------------------------------------ */
/* Lista de resultados da busca                                        */
/* ------------------------------------------------------------------ */
.st-key-cabecalho_resultados { background: var(--superficie-2); padding: 0.5rem 1rem; border-bottom: 1px solid var(--borda); }
.th { font-size: 0.6875rem; font-weight: 600; letter-spacing: 0.05em; text-transform: uppercase; color: var(--texto-4); }
[class*="st-key-linha_"] { padding: 0.5rem 1rem; border-bottom: 1px solid var(--borda-suave); transition: background-color 150ms ease; }
@media (hover: hover) and (pointer: fine) { [class*="st-key-linha_"]:hover { background: var(--superficie-2); } }
[class*="st-key-linha_"] [data-testid="stMarkdownContainer"] p { margin: 0; }
.cel-nome { font-weight: 600; color: var(--texto); line-height: 1.3; }
.cel-meta { font-size: 0.75rem; color: var(--texto-4); margin-top: 0.125rem; }
.cel { font-size: 0.8125rem; color: var(--texto-2); line-height: 1.35; }
.cel a, .cel-meta a { color: var(--acento); text-decoration: none; font-weight: 500; }
.cel a:hover, .cel-meta a:hover { text-decoration: underline; }
.cel a { display: inline-block; max-width: 100%; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; vertical-align: bottom; }
.nowrap { white-space: nowrap; }
.estrela { color: var(--ambar); }
.muted { color: var(--texto-4); }
/* Telas menores: botões das linhas mostram só o ícone (o nome aparece ao passar o mouse) */
@media (max-width: 1440px) {
  [class*="st-key-fav_"] [data-testid="stMarkdownContainer"],
  [class*="st-key-ref_"] [data-testid="stMarkdownContainer"],
  [class*="st-key-disp_"] [data-testid="stMarkdownContainer"] { display: none; }
}

/* ------------------------------------------------------------------ */
/* Etiquetas (pills): fundo tingido 10% + borda 30% + texto claro      */
/* ------------------------------------------------------------------ */
.pill { display: inline-flex; align-items: center; gap: 0.25rem; font-size: 0.6875rem; font-weight: 600; line-height: 1;
        padding: 0.3125rem 0.5rem; border-radius: 999px; border: 1px solid transparent; white-space: nowrap; }
.pill-quente { background: rgba(249, 115, 22, 0.10); color: #fb923c; border-color: rgba(249, 115, 22, 0.30); }
.pill-morno { background: var(--ambar-fundo); color: var(--ambar); border-color: var(--ambar-borda); }
.pill-frio { background: var(--superficie-3); color: var(--texto-3); border-color: var(--borda); }
.pill-oportunidade { background: var(--acento-fundo); color: var(--acento); border-color: var(--acento-borda); }
/* ------------------------------------------------------------------ */
/* Tag de status (adaptada do AnimatedBadge): pill com pontinho         */
/* Uso: src/componentes.py, tag_status(status, "sm" ou "md")            */
/* --tag = cor do estado em "r, g, b" (fundo 10%, borda 30%, ponto 100%) */
/* ------------------------------------------------------------------ */
.tag { display: inline-flex; align-items: center; gap: 0.375rem; border-radius: 999px; border: 1px solid rgba(var(--tag), 0.30);
       background: rgba(var(--tag), 0.10); color: var(--tag-texto); font-weight: 500; line-height: 1; white-space: nowrap;
       font-variant-numeric: tabular-nums; vertical-align: middle; }
.tag-sm { height: 1.375rem; padding: 0 0.5rem; font-size: 0.6875rem; }
.tag-md { height: 1.75rem; padding: 0 0.75rem; font-size: 0.8125rem; gap: 0.5rem; }
.tag-ponto { position: relative; width: 6px; height: 6px; border-radius: 999px; background: rgb(var(--tag)); flex: none; }
.tag-md .tag-ponto { width: 7px; height: 7px; }
.tag-neutral { --tag: 163, 163, 163; --tag-texto: #d4d4d4; }
.tag-info    { --tag: 96, 165, 250;  --tag-texto: #93c5fd; }
.tag-warning { --tag: 245, 158, 11;  --tag-texto: #fcd34d; }
.tag-loading { --tag: 167, 139, 250; --tag-texto: #c4b5fd; }
.tag-success { --tag: 16, 185, 129;  --tag-texto: #6ee7b7; }
.tag-danger  { --tag: 239, 68, 68;   --tag-texto: #fca5a5; }
/* Só "negociando" (loading) anima: anel que expande e some (transform + opacity) */
.tag-loading .tag-ponto::after { content: ""; position: absolute; inset: 0; border-radius: inherit; background: inherit;
                                 animation: tag-pulso 1.6s cubic-bezier(0.23, 1, 0.32, 1) infinite; }
@keyframes tag-pulso { 0% { transform: scale(1); opacity: 0.6; } 100% { transform: scale(2.6); opacity: 0; } }

/* ------------------------------------------------------------------ */
/* Listas em formato de tabela (Próximos passos e Meus leads)           */
/* Cabeçalho: container key="tcab_..." · linhas: key="tl_..."            */
/* ------------------------------------------------------------------ */
[class*="st-key-tcab_"] { background: var(--superficie-2); padding: 0.5rem 1rem; border-bottom: 1px solid var(--borda); }
[class*="st-key-tl_"] { min-height: 3.5rem; justify-content: center; padding: 0.5rem 1rem; border-bottom: 1px solid var(--borda-suave);
                        transition: background-color 150ms ease; }
[class*="st-key-painel_"] [class*="st-key-tl_"] { padding: 0.4375rem 0.5rem; }
@media (hover: hover) and (pointer: fine) { [class*="st-key-tl_"]:hover { background: rgba(255, 255, 255, 0.025); } }
[class*="st-key-tl_"] [data-testid="stMarkdownContainer"] p { margin: 0; }
[class*="st-key-tl_"] .cel-nome, [class*="st-key-tl_"] .cel-meta, [class*="st-key-tl_"] .cel {
  overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
[class*="st-key-tl_"] .cel-nome { font-size: 0.8125rem; }
.contatos { display: flex; align-items: center; gap: 0.375rem; }
.contato-ic { display: inline-grid; place-items: center; width: 26px; height: 26px; border-radius: 6px; text-decoration: none;
              background: var(--superficie-3); border: 1px solid var(--borda); color: var(--texto-3); }
.contato-ic .ic { margin: 0; font-size: 0.9375rem; vertical-align: 0; }
[data-testid="stMarkdownContainer"] a.contato-ic { color: var(--acento); text-decoration: none; }
@media (hover: hover) and (pointer: fine) {
  a.contato-ic { transition: border-color 150ms ease, background-color 150ms ease; }
  a.contato-ic:hover { border-color: var(--acento-borda); background: var(--acento-fundo); }
}
.paginacao { font-size: 0.75rem; color: var(--texto-4); font-variant-numeric: tabular-nums; }
.paginacao b { color: var(--texto-2); font-weight: 600; }
.st-key-rodape_favoritos { padding: 0.5rem 1rem; }

/* Instagram */
.sugestao { background: var(--ambar-fundo); border: 1px solid var(--ambar-borda); border-radius: 6px; padding: 0.5rem 0.75rem;
            font-size: 0.875rem; color: var(--texto); margin-bottom: 0.5rem; }
.sugestao a { color: var(--acento); font-weight: 600; text-decoration: none; }
.sugestao a:hover { text-decoration: underline; }
.sugestao-nota { font-size: 0.75rem; color: var(--texto-3); margin-top: 0.125rem; }
.ig-tempo { font-size: 0.8125rem; color: var(--texto-2); background: var(--superficie-2); border: 1px solid var(--borda-suave);
            border-radius: 6px; padding: 0.5rem 0.75rem; margin: 0.25rem 0 0.5rem; line-height: 1.6; }
.ig-tempo-meta { font-size: 0.75rem; color: var(--texto-4); margin-top: 0.25rem; }
.ig-tempo.compacto { font-size: 0.75rem; padding: 0.375rem 0.5rem; margin: 0; }
.st-key-revisao_ig { padding: 0.875rem 1rem; margin: 0.5rem 0; }
.revisao-linha { border-top: 1px solid var(--borda-suave); }

/* ------------------------------------------------------------------ */
/* Início e Dashboard: trajetória, funil, próximos passos, nichos       */
/* ------------------------------------------------------------------ */
.funil { display: grid; gap: 0.625rem; margin-top: 0.875rem; }
.funil-linha { display: grid; grid-template-columns: 6.5rem minmax(0, 1fr) 2.25rem 2.75rem; align-items: center; gap: 0.625rem;
               font-size: 0.8125rem; color: var(--texto-2); }
.funil-trilho { height: 6px; border-radius: 999px; background: var(--superficie-3); overflow: hidden; }
.funil-barra { height: 100%; border-radius: 999px; background: var(--acento-forte); }
.funil-barra.neutra { background: #3f434b; }
.funil-num { text-align: right; font-weight: 600; color: var(--texto); }
.funil-pct { text-align: right; font-size: 0.75rem; color: var(--texto-4); }

.passos-grupo { font-size: 0.6875rem; font-weight: 600; letter-spacing: 0.06em; text-transform: uppercase; color: var(--texto-4);
                margin: 0.875rem 0 0.25rem; display: flex; align-items: center; gap: 0.5rem; }
.passo-num { font-size: 0.75rem; color: var(--texto-3); white-space: nowrap; }
.aviso-linha { display: flex; align-items: center; gap: 0.5rem; font-size: 0.8125rem; color: var(--texto-2); }

[data-testid="stMarkdownContainer"] table.tabela-mini { width: 100%; border-collapse: collapse; margin: 0.75rem 0 0;
  font-size: 0.8125rem; border: none; display: table; }
[data-testid="stMarkdownContainer"] .tabela-mini tr,
[data-testid="stMarkdownContainer"] .tabela-mini th,
[data-testid="stMarkdownContainer"] .tabela-mini td { background: transparent; border: none; }
[data-testid="stMarkdownContainer"] .tabela-mini th { text-align: left; font-size: 0.6875rem; font-weight: 600; letter-spacing: 0.05em; text-transform: uppercase;
                  color: var(--texto-4); padding: 0 0 0.375rem; border-bottom: 1px solid var(--borda); }
[data-testid="stMarkdownContainer"] .tabela-mini td { padding: 0.4375rem 0; color: var(--texto-2); border-bottom: 1px solid var(--borda-suave); }
[data-testid="stMarkdownContainer"] .tabela-mini th.n,
[data-testid="stMarkdownContainer"] .tabela-mini td.n { text-align: right; font-variant-numeric: tabular-nums; padding-left: 0.75rem; }
[data-testid="stMarkdownContainer"] .tabela-mini tr:last-child td { border-bottom: none; }
[data-testid="stMarkdownContainer"] .tabela-mini td:first-child { color: var(--texto); font-weight: 500; text-transform: capitalize; }

/* Referências: cards em grade */
[class*="st-key-cartao_ref_"] { background: var(--superficie); border: 1px solid var(--borda); border-radius: var(--raio);
  box-shadow: var(--sombra); padding: 1rem 1rem 0.875rem; margin-bottom: 0.75rem; gap: 0.625rem; }
[class*="st-key-cartao_ref_"] [data-testid="stMarkdownContainer"] p { margin: 0; }
.ref-nome { font-weight: 650; font-size: 0.9375rem; letter-spacing: -0.01em; color: var(--texto); line-height: 1.3; overflow-wrap: anywhere; }
.ref-meta { font-size: 0.75rem; color: var(--texto-4); margin-top: 0.125rem; }
.ref-links { display: flex; flex-wrap: wrap; gap: 0.25rem 0.875rem; margin: 0.625rem 0 0.375rem; font-size: 0.8125rem; }
.ref-links span { min-width: 0; max-width: 100%; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.ref-links a { color: var(--acento); text-decoration: none; font-weight: 500; }
.ref-links a:hover { text-decoration: underline; }

/* Estado vazio */
.vazio { border: 1px dashed var(--borda-forte); border-radius: var(--raio); padding: 1.75rem 1rem; text-align: center;
         background: transparent; color: var(--texto-4); font-size: 0.8125rem; }
.vazio b { display: block; color: var(--texto-2); font-size: 0.875rem; font-weight: 600; margin-bottom: 0.25rem; }

/* ------------------------------------------------------------------ */
/* Botões: compactos, resposta imediata ao clique                      */
/* ------------------------------------------------------------------ */
[data-testid^="stBaseButton"], [data-testid^="stBaseLinkButton"] {
  min-height: 2rem; font-size: 0.8125rem; font-weight: 500; border-radius: var(--raio);
  transition: transform 160ms var(--ease-out), background-color 150ms ease, border-color 150ms ease, color 150ms ease;
}
[data-testid^="stBaseButton"]:active:not(:disabled), [data-testid^="stBaseLinkButton"]:active { transform: scale(0.97); }
/* Secundário: cinza neutro (neutral-900 + borda neutral-800) */
[data-testid="stBaseButton-secondary"], [data-testid="stBaseButton-secondaryFormSubmit"],
[data-testid="stBaseLinkButton-secondary"] {
  background: rgba(23, 23, 23, 0.9); border: 1px solid var(--borda); color: var(--texto-2);
}
/* Principal: tingido de esmeralda, como o botão de destaque do design */
[data-testid="stBaseButton-primary"], [data-testid="stBaseButton-primaryFormSubmit"],
[data-testid="stBaseLinkButton-primary"] {
  background: var(--acento-fundo); border: 1px solid var(--acento-borda); color: var(--acento);
}
@media (hover: hover) and (pointer: fine) {
  [data-testid="stBaseButton-secondary"]:hover:not(:disabled), [data-testid="stBaseButton-secondaryFormSubmit"]:hover:not(:disabled),
  [data-testid="stBaseLinkButton-secondary"]:hover {
    background: #1c1d21; border-color: var(--borda-forte); color: #ffffff;
  }
  [data-testid="stBaseButton-primary"]:hover:not(:disabled), [data-testid="stBaseButton-primaryFormSubmit"]:hover:not(:disabled),
  [data-testid="stBaseLinkButton-primary"]:hover {
    background: var(--acento-fundo-2); border-color: rgba(16, 185, 129, 0.45); color: var(--acento-claro);
  }
}
[data-testid^="stBaseButton"]:disabled { opacity: 0.45; }
[data-testid^="stBaseButton"]:focus-visible, [data-testid^="stBaseLinkButton"]:focus-visible {
  outline: 2px solid var(--acento-borda); outline-offset: 2px;
}
/* Ações destrutivas em vermelho */
[class*="st-key-remover_"] button { color: var(--perigo); border-color: var(--perigo-borda); background: transparent; }
@media (hover: hover) and (pointer: fine) {
  [class*="st-key-remover_"] button:hover:not(:disabled) { color: #fca5a5; background: var(--perigo-fundo); border-color: rgba(239, 68, 68, 0.5); }
}
.st-key-btn_confirmar_remocao button, .st-key-btn_confirmar_limpeza button,
.st-key-btn_confirmar_remocao_ig button, .st-key-btn_confirmar_remocao_ref button,
.st-key-btn_confirmar_esquecer button {
  background: #dc2626; border-color: #dc2626; color: #ffffff;
}

/* ------------------------------------------------------------------ */
/* Ícones (Material Symbols, a mesma fonte que o Streamlit já carrega)  */
/* Uso: src/icones.py, função html("chave") (gera um span com a classe .ic)  */
/* ------------------------------------------------------------------ */
.ic { font-family: "Material Symbols Rounded"; font-weight: normal; font-style: normal; font-size: 1.15em;
      line-height: 1; letter-spacing: normal; text-transform: none; white-space: nowrap; word-wrap: normal;
      direction: ltr; display: inline-block; vertical-align: -0.2em; margin-right: 0.3em;
      -webkit-font-smoothing: antialiased; font-feature-settings: "liga"; user-select: none; }
.ic.ambar { color: var(--ambar); }
.ic.ok { color: var(--acento); }
.ic.estrela { color: var(--ambar); margin-right: 0.2em; }
.pill .ic { font-size: 1.05em; margin-right: 0.2em; }
.kpi-icone .ic { margin: 0; font-size: 0.9375rem; color: var(--texto-3); }
.ig-origem { margin: 0 0 0 0.3em; color: var(--texto-4); cursor: default; }
.ig-etapa { white-space: normal; }
.ig-etapa .ig-fonte { color: var(--texto-4); }
.ig-etapa .ig-estado { margin: 0 0 0 0.25em; }
.ig-etapa .ig-estado.muted { color: var(--texto-4); }
.ig-tempo .ic.ig-seta { color: var(--texto-4); margin: 0 0.25rem; }
.link-ic { white-space: nowrap; }
.link-ic .ic { margin-right: 0.2em; }
.ref-links .ic { color: var(--texto-4); }

/* ------------------------------------------------------------------ */
/* Barra lateral: marca + menu em grupos (st.expander + st.page_link)   */
/* ------------------------------------------------------------------ */
.marca { display: flex; align-items: center; gap: 0.625rem; margin: -0.5rem 0 1rem; padding: 0 0.25rem; }
.marca-icone { width: 32px; height: 32px; flex: none; border-radius: var(--raio); background: var(--acento-fundo);
               border: 1px solid var(--acento-borda); color: var(--acento); display: grid; place-items: center; }
.marca-icone .ic { margin: 0; font-size: 1.125rem; vertical-align: 0; }
.marca-nome { font-weight: 650; color: var(--texto); font-size: 0.9375rem; line-height: 1.2; }
.marca-sub { font-size: 0.75rem; color: var(--texto-4); }

/* Grupo: sem borda e sem fundo, título text-sm (14px) peso 500 */
[data-testid="stSidebar"] [data-testid="stExpander"] details {
  border: none; background: transparent; border-radius: var(--raio);
}
[data-testid="stSidebar"] [data-testid="stExpander"] { margin-bottom: 0.125rem; }
[data-testid="stSidebar"] [data-testid="stExpander"] summary {
  position: relative; padding: 0.4375rem 2rem 0.4375rem 0.5rem; border-radius: var(--raio);
  font-size: 1rem; font-weight: 500; color: var(--texto-2); background-color: transparent;
}
/* (a base do sistema é 14px: 1rem = 14px = text-sm do Tailwind) */
[data-testid="stSidebar"] [data-testid="stExpander"] summary p { font-size: 1rem; font-weight: 500; }
[data-testid="stSidebar"] [data-testid="stExpander"] summary [data-testid="stExpanderIcon"]:not(:first-child),
[data-testid="stSidebar"] [data-testid="stExpander"] summary [data-testid="stIconMaterial"] { color: var(--texto-3); }
/* Esconde a setinha padrão (esquerda) e desenha um chevron à direita que gira */
[data-testid="stSidebar"] [data-testid="stExpander"] summary [data-testid="stExpanderToggleIcon"] { display: none; }
[data-testid="stSidebar"] [data-testid="stExpander"] summary::after {
  content: "chevron_right"; font-family: "Material Symbols Rounded"; font-feature-settings: "liga";
  font-size: 1.125rem; line-height: 1; color: var(--texto-4);
  position: absolute; right: 0.5rem; top: 50%; margin-top: -0.5625rem;
  transition: transform 200ms cubic-bezier(0.23, 1, 0.32, 1);
}
[data-testid="stSidebar"] [data-testid="stExpander"] details:has(> [data-testid="stExpanderDetails"]:not([inert])) > summary::after,
[data-testid="stSidebar"] [data-testid="stExpander"] details[open]:not(:has([data-testid="stExpanderDetails"])) > summary::after {
  transform: rotate(90deg);
}
/* Itens: linha fina à esquerda, recuados para dentro do grupo */
[data-testid="stSidebar"] [data-testid="stExpanderDetails"] {
  margin-left: 1.0625rem; padding: 0.125rem 0 0.375rem 0.5rem; border-top: none; border-left: 1px solid var(--borda);
}
[data-testid="stSidebar"] [data-testid="stExpanderDetails"] [data-testid="stVerticalBlock"] { gap: 0.125rem; }
[data-testid="stSidebar"] [data-testid="stPageLink-NavLink"] {
  padding: 0.3125rem 0.5rem; margin: 0; border-radius: 6px; background: transparent;
}
[data-testid="stSidebar"] [data-testid="stPageLink-NavLink"] p { font-size: 0.9286rem; color: var(--texto-3); }
[data-testid="stSidebar"] [data-testid="stPageLink-NavLink"] [data-testid="stIconMaterial"] { color: var(--texto-4); }
/* Página aberta: fundo esmeralda bem suave + texto claro */
[data-testid="stSidebar"] [class*="st-key-menu_ativo_"] [data-testid="stPageLink-NavLink"] { background: var(--acento-fundo); }
[data-testid="stSidebar"] [class*="st-key-menu_ativo_"] [data-testid="stPageLink-NavLink"] p { color: var(--texto); font-weight: 500; }
[data-testid="stSidebar"] [class*="st-key-menu_ativo_"] [data-testid="stPageLink-NavLink"] [data-testid="stIconMaterial"] { color: var(--acento); }
/* Hover só com mouse de verdade, rápido e só na cor */
@media (hover: hover) and (pointer: fine) {
  [data-testid="stSidebar"] [data-testid="stExpander"] summary,
  [data-testid="stSidebar"] [data-testid="stPageLink-NavLink"],
  [data-testid="stSidebar"] [data-testid="stPageLink-NavLink"] p {
    transition: background-color 120ms ease, color 120ms ease;
  }
  [data-testid="stSidebar"] [data-testid="stExpander"] summary:hover { background: rgba(255, 255, 255, 0.04); color: var(--texto); }
  [data-testid="stSidebar"] [class*="st-key-menu_item_"] [data-testid="stPageLink-NavLink"]:hover { background: rgba(255, 255, 255, 0.04); }
  [data-testid="stSidebar"] [class*="st-key-menu_item_"] [data-testid="stPageLink-NavLink"]:hover p { color: var(--texto); }
}
[data-testid="stSidebar"] [data-testid="stExpander"] summary:focus-visible,
[data-testid="stSidebar"] [data-testid="stPageLink-NavLink"]:focus-visible { outline: 2px solid var(--acento-borda); outline-offset: 1px; }

/* ------------------------------------------------------------------ */
/* Nova busca (painel no topo de Meus leads) + resumo                   */
/* ------------------------------------------------------------------ */
.resumo { border: 1px solid var(--borda); background: var(--superficie-2); border-radius: var(--raio); padding: 0.75rem 0.875rem; margin-top: 0.75rem; }
.resumo-busca { font-size: 0.8125rem; font-weight: 600; color: var(--texto); margin-bottom: 0.625rem; }
.resumo-busca .ic { color: var(--texto-4); }
.resumo-itens { display: flex; flex-wrap: wrap; gap: 0.5rem 1.75rem; }
.resumo-item { display: flex; flex-direction: column; gap: 0.0625rem; font-size: 0.75rem; color: var(--texto-4); }
.resumo-item b { font-size: 1.0625rem; color: var(--texto); font-weight: 600; white-space: nowrap; }
.resumo-item.destaque b { color: var(--acento); }
.resumo-rodape { font-size: 0.75rem; color: var(--texto-4); margin-top: 0.375rem; line-height: 1.4; }
.resumo-ig { display: flex; flex-wrap: wrap; gap: 0.25rem 1rem; font-size: 0.75rem; color: var(--texto-3);
             margin-top: 0.625rem; padding-top: 0.5rem; border-top: 1px solid var(--borda); line-height: 1.5; }
.resumo-ig .ic { color: var(--texto-4); }
.resumo-ig b { color: var(--texto); font-weight: 600; }

/* Mensagens: prévia da mensagem do WhatsApp */
.previa { background: var(--superficie-2); border: 1px solid var(--borda-suave); border-radius: var(--raio); padding: 0.75rem 0.875rem; }
.previa-rotulo { font-size: 0.6875rem; font-weight: 600; letter-spacing: 0.05em; text-transform: uppercase; color: var(--texto-4); margin-bottom: 0.375rem; }
.previa-rotulo .ic { color: var(--acento); }
.previa-texto { font-size: 0.875rem; color: var(--texto-2); white-space: pre-wrap; line-height: 1.55; }

/* ------------------------------------------------------------------ */
/* Perfil do lead em pop-up (st.dialog), adaptado do                    */
/* GlassmorphismPortfolioBlock: vidro escuro, borda 8%, brilho no topo   */
/* O pop-up do Streamlit marca a entrada com data-entering: animamos     */
/* só transform + opacity. Escopo: só o pop-up que tem .perfil-topo.     */
/* ------------------------------------------------------------------ */
div.stDialog:has(.perfil-topo) { background-color: rgba(3, 4, 6, 0.62); backdrop-filter: blur(6px); }
div.stDialog:has(.perfil-topo)[data-entering] { animation: perfil-fundo-entra 240ms var(--ease-out) both; }
div.stDialog:has(.perfil-topo)[data-exiting] { animation: perfil-fundo-sai 180ms var(--ease-out) both; }
div.stDialog:has(.perfil-topo) div:has(> [role="dialog"]) {
  background:
    radial-gradient(120% 70% at 50% -20%, rgba(16, 185, 129, 0.13), transparent 60%),
    linear-gradient(180deg, rgba(255, 255, 255, 0.05), rgba(255, 255, 255, 0.02) 30%),
    rgba(12, 13, 17, 0.78);
  backdrop-filter: blur(16px) saturate(140%);
  border: 1px solid rgba(255, 255, 255, 0.08);
  border-radius: 20px;
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.07), 0 24px 64px rgba(0, 0, 0, 0.55), 0 2px 8px rgba(0, 0, 0, 0.35);
  transform-origin: center;
}
div.stDialog:has(.perfil-topo) div:has(> [role="dialog"])[data-entering] { animation: perfil-entra 240ms var(--ease-out) both; }
div.stDialog:has(.perfil-topo) div:has(> [role="dialog"])[data-exiting] { animation: perfil-sai 180ms var(--ease-out) both; }
@keyframes perfil-entra { from { opacity: 0; transform: translateY(12px) scale(0.97); } to { opacity: 1; transform: none; } }
@keyframes perfil-sai { from { opacity: 1; transform: none; } to { opacity: 0; transform: translateY(8px) scale(0.98); } }
@keyframes perfil-fundo-entra { from { opacity: 0; } to { opacity: 1; } }
@keyframes perfil-fundo-sai { from { opacity: 1; } to { opacity: 0; } }
/* Título padrão do pop-up: discreto (o nome grande fica no topo do perfil) */
div.stDialog:has(.perfil-topo) [role="dialog"] > :is(h1, h2, h3, h4) {
  font-size: 0.75rem; font-weight: 600; letter-spacing: 0.06em; text-transform: uppercase; color: var(--texto-4); padding-bottom: 0.25rem; }

.perfil-topo { display: flex; align-items: center; gap: 1rem; }
.perfil-topo-texto { min-width: 0; }
.perfil-nome { font-size: 1.375rem; font-weight: 650; letter-spacing: -0.02em; color: var(--texto); line-height: 1.2; overflow-wrap: anywhere; }
.perfil-meta { font-size: 0.8125rem; color: var(--texto-3); margin-top: 0.25rem; }
.perfil-tags { display: flex; flex-wrap: wrap; align-items: center; gap: 0.375rem; margin-top: 0.5rem; }
.perfil-endereco { font-size: 0.75rem; color: var(--texto-4); margin-top: 0.375rem; }
.perfil-stats { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 0.625rem; margin: 1rem 0 0.25rem; }
.perfil-stat { background: rgba(255, 255, 255, 0.03); border: 1px solid rgba(255, 255, 255, 0.07); border-radius: 12px; padding: 0.75rem 0.875rem; }
.perfil-stat-rotulo { font-size: 0.6875rem; font-weight: 600; letter-spacing: 0.06em; text-transform: uppercase; color: var(--texto-4); }
.perfil-stat-valor { font-size: 1.5rem; font-weight: 650; letter-spacing: -0.02em; color: var(--texto); margin-top: 0.25rem;
                     font-variant-numeric: tabular-nums; line-height: 1.2; }
.perfil-stat-valor .ic { font-size: 1.125rem; vertical-align: -0.1em; }
.perfil-stat-detalhe { font-size: 0.75rem; color: var(--texto-4); margin-top: 0.125rem; }
[class*="st-key-perfil_sec_"] { background: rgba(255, 255, 255, 0.025); border: 1px solid rgba(255, 255, 255, 0.06);
                                border-radius: 12px; padding: 0.875rem 1rem 1rem; }
[class*="st-key-perfil_sec_"] .rotulo-bloco { margin-bottom: 0.125rem; }
.ig-atual { font-size: 0.9375rem; color: var(--texto); }
.ig-atual a { color: var(--acento); font-weight: 600; text-decoration: none; }
.ig-atual a:hover { text-decoration: underline; }
.score-lista { display: grid; gap: 0.375rem; font-size: 0.8125rem; margin-top: 0.375rem; }
.score-item { display: flex; justify-content: space-between; gap: 0.75rem; color: var(--texto-2); }
.score-item.zero { color: var(--texto-4); }
.score-pts { font-variant-numeric: tabular-nums; font-weight: 600; white-space: nowrap; }
.score-item:not(.zero) .score-pts { color: var(--acento); }
.score-total { border-top: 1px solid rgba(255, 255, 255, 0.08); padding-top: 0.5rem; margin-top: 0.125rem; font-weight: 600; color: var(--texto); }
.st-key-perfil_rodape { border-top: 1px solid rgba(255, 255, 255, 0.07); padding-top: 0.75rem; margin-top: 0.25rem; }
.st-key-perfil_rodape [data-testid="stBaseButton-tertiary"] { color: var(--texto-4); font-size: 0.75rem; }
@media (hover: hover) and (pointer: fine) {
  .st-key-perfil_rodape [data-testid="stBaseButton-tertiary"]:hover:not(:disabled) { color: var(--texto-2); }
}
.st-key-perfil_rodape [class*="st-key-remover_"] button { background: transparent; border-color: transparent; }

/* Avatar com as iniciais (cor tirada do nicho; --av = "r, g, b") */
.avatar { width: 56px; height: 56px; border-radius: 999px; display: grid; place-items: center; flex: none;
          font-weight: 650; font-size: 1.125rem; letter-spacing: 0.02em; color: rgb(var(--av));
          background: rgba(var(--av), 0.14); border: 1px solid rgba(var(--av), 0.32); box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.08); }
.avatar-esmeralda { --av: 52, 211, 153; }
.avatar-azul { --av: 96, 165, 250; }
.avatar-violeta { --av: 167, 139, 250; }
.avatar-ambar { --av: 251, 191, 36; }
.avatar-rosa { --av: 244, 114, 182; }
.avatar-ciano { --av: 34, 211, 238; }
.avatar-laranja { --av: 251, 146, 60; }
.avatar-cinza { --av: 163, 163, 163; }

/* ------------------------------------------------------------------ */
/* Quem prefere menos movimento (configuração do sistema)              */
/* ------------------------------------------------------------------ */
@media (prefers-reduced-motion: reduce) {
  [data-testid^="stBaseButton"], [data-testid^="stBaseLinkButton"] { transition: background-color 150ms ease, border-color 150ms ease, color 150ms ease; }
  [data-testid^="stBaseButton"]:active:not(:disabled), [data-testid^="stBaseLinkButton"]:active { transform: none; }
  .ponto::after { animation: none; }
  .tag-loading .tag-ponto::after { animation: none; opacity: 0; }
  div.stDialog:has(.perfil-topo) div:has(> [role="dialog"])[data-entering] { animation: perfil-fundo-entra 200ms ease both; }
  div.stDialog:has(.perfil-topo) div:has(> [role="dialog"])[data-exiting] { animation: perfil-fundo-sai 150ms ease both; }
  [data-testid="stSidebar"] [data-testid="stExpander"] summary::after { transition: none; }
}
"""


def aplicar_estilo() -> None:
    """
    Coloca o CSS do padrão visual na página (chame no começo de cada execução).
    ATENÇÃO: nunca escreva o sinal de "menor que" seguido de letra no CSS (nem em
    comentários, ex: uma tag HTML de exemplo): o Streamlit apaga o bloco inteiro.
    """
    assert "<" not in CSS, "CSS com '<': o Streamlit descartaria o estilo inteiro"
    st.html(f"<style>{CSS}</style>")


def selo(texto: str, atencao: bool = False) -> str:
    """Selo com ponto de status: verde pulsando (ao vivo) ou âmbar parado (atenção)."""
    classe = "ponto atencao" if atencao else "ponto"
    return f'<span class="selo"><span class="{classe}"></span>{texto}</span>'
