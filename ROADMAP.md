# Roadmap: My Leads

Sistema pessoal de prospecção de leads para venda de sites para pequenos negócios
(advogados, psicólogos, barbearias, hamburguerias etc.).

**Stack:** Python · Streamlit · Supabase (PostgreSQL) · Google Places API (New) · API do IBGE · Brave Search API

**Legenda:** ✅ feito · 🟡 em andamento / parcial · ⬜ a fazer

> Status conferido no código em 08/12/2026. Atualize este arquivo sempre que terminar uma etapa.

---

## Fase 0: Fundação ✅

- ✅ Estrutura de pastas (`app.py`, `src/`, `sql/`, `tests/`)
- ✅ Ambiente virtual (venv) e `requirements.txt`
- ✅ `.env` com as chaves (Google, Supabase, Brave) e `.env.example`
- ✅ `.gitignore` protegendo `.env` e `venv`
- ✅ Projeto no Supabase com a tabela `leads`, RLS ativado e permissões da `service_role`
- ✅ Teste de conexão com o Supabase (`testar_conexao.py`)
- ✅ Repositório privado no GitHub

## Fase 1: Busca de leads ✅

- ✅ Busca no Google Places (Text Search) por nicho e cidade
- ✅ Só os campos necessários são pedidos (FieldMask), para economizar custo
- ✅ Funciona mesmo com campos vazios (compatível com a chave de demonstração)
- ✅ Quantidade livre de **1 a 20** leads por busca
- ✅ Estado e cidade em listas dependentes (API do IBGE, com cache)
- ✅ Coluna `uf` separada da cidade

## Fase 2: Score de oportunidade ✅

- ✅ Nota de 0 a 100 (sem site, só rede social, avaliações, nota, telefone, Instagram sem site)
- ✅ Pesos centralizados em `src/score.py`
- ✅ Temperatura: Quente (70+), Morno (40 a 69), Frio (abaixo de 40)
- ✅ Explicação do cálculo no perfil do lead ("Como o score foi calculado", `explicar_score` em `src/score.py`)
- ✅ Botão para recalcular todos os scores

## Fase 3: Fluxo de avaliação ✅

- ✅ Resultados da busca ficam só na tela (não vão direto para o banco)
- ✅ Três ações: **Favoritar**, **Referência** e **Dispensar**
- ✅ O lead some da tela na hora, em qualquer uma das três ações
- ✅ Ações em lote (favoritar quentes, dispensar restantes)
- ✅ Leads vistos ficam ocultos por **48h** (tabela `leads_vistos`, só com place_id e data)
- ✅ Limpeza automática dos registros com mais de 48h (+ SQL opcional com pg_cron)
- ✅ Páginas extras do Google (até 3) para completar a quantidade pedida
- ✅ Coluna `categoria` (favorito ou referência)

## Fase 4: Instagram dos leads 🟡

- ✅ Cascata automática: **Google → site do lead → busca Brave**
- ✅ Site: home, páginas de contato/sobre e agregadores (Linktree etc.)
- ✅ Brave: várias consultas diferentes, parando na primeira que encontra
- ✅ Nota de confiança: aceita (alta), sugere (média) ou descarta (baixa)
- ✅ Prioridade entre as fontes e lista de rejeitados (o @ rejeitado não volta)
- ✅ Linha do tempo das tentativas no perfil do lead
- ✅ Limite de consultas à Brave por busca e reprocessamento
- ✅ Tela de revisão (Correto / Errado)
- ✅ Busca manual só no perfil do lead (sem Instagram e sem sugestão): **Procurar Instagram** abre a pesquisa do Google e o campo **Colar @ ou link do perfil** grava como confirmado (recusa links de post/reel/story)
- 🟡 **Precisão:** às vezes ainda retorna o Instagram errado (deixado como está por enquanto, ver Fase 8)

## Fase 5: Interface 🟡

- ✅ Telas: **Início**, **Meus leads**, **Referências** e **Dashboard**
- ✅ Busca e resultados na tela Início, com "próximos passos"
- ✅ Meus leads: filtros, status, observações, WhatsApp, exportar CSV
- ✅ Lista dos favoritos em formato de tabela (Score · Lead · Local · Contato · Instagram · Status · Ação), 20 por página, mesmo padrão dos Próximos passos
- ✅ Tag de status em `src/componentes.py` (adaptada do AnimatedBadge): cor fixa por status, pulso só em "negociando", usada em todas as telas
- ✅ Perfil do lead em pop-up (`st.dialog`, visual glassmorphism escuro), aberto pelo botão **Abrir** na lista e nos Próximos passos; o painel de detalhes antigo foi removido
- ✅ Dashboard: cards, funil por status, nicho, cidade, origem do Instagram
- ✅ Estilo centralizado (`src/estilo.py`) com princípios de design do Emil Kowalski
- ✅ Ícones Material no lugar dos emojis (`src/icones.py`)
- 🟡 Menu lateral em grupos recolhíveis (Prospecção, Análise, Configurações): conferir se está completo

## Fase 6: Fechamento da versão 1 ⬜ (próximo passo)

Prompt pronto: "Melhorias finais da versão 1" (mensagens, configurações e backup).

- ⬜ Tabela `modelos_mensagem` e tela **Mensagens** (modelos por nicho com variáveis `{nome}`, `{cidade}`, `{nicho}`, `{instagram}`)
- ⬜ WhatsApp usando o modelo do nicho, com a mensagem editável antes de abrir
- ⬜ Status muda para "contatado" sozinho ao abrir o WhatsApp + coluna `data_contato`
- ⬜ Gráfico "contatos por semana" no Dashboard passa a ter dados
- ⬜ Tela **Configurações** reunindo os botões administrativos
- ⬜ **Backup** em CSV/JSON na pasta `backups/`
- ⬜ `iniciar.bat` (abrir o sistema com dois cliques)
- ⬜ Limpeza do código: remover `testar_busca.py`, `testar_conexao.py` e `package-lock.json` se não forem mais usados
- ⬜ README completo com todos os SQLs em ordem

## Fase 7: Manutenção e segurança ⬜ (contínuo)

- ⬜ **Fazer commit e push** do trabalho atual (há muitas alterações ainda não salvas no GitHub)
- ⬜ Trocar (girar) as chaves do Google e do Supabase que apareceram em prints
- ⬜ Conferir se a chave do Google está restrita à Places API (New)
- ⬜ Alerta de orçamento no Google Cloud (ex: R$ 10)
- ⬜ Juntar os arquivos SQL num único `sql/README` com a ordem de execução
- ⬜ Commit ao final de cada etapa ("salvar jogo")

---

## Versão 2: Vender mais e com menos esforço ⬜

Ordem sugerida, da mais útil para a menos útil:

1. ⬜ **Funil Kanban:** arrastar os leads entre as colunas (novo → contatado → respondeu → negociando → fechado)
2. ⬜ **Lembretes de follow-up:** "falar de novo com X em 3 dias", com a lista de pendências do dia na tela Início
3. ⬜ **Precisão do Instagram:** revisar as regras com exemplos reais de erro (nome, cidade, @, origem)
4. ⬜ **Análise do site existente:** nota de velocidade e de versão para celular (Google PageSpeed Insights, gratuita). Site ruim também é oportunidade de venda
5. ⬜ **Mensagem com IA:** gerar uma abordagem personalizada para cada lead (nicho, avaliações, Instagram) usando a API do Claude
6. ⬜ **Histórico de interações:** registrar cada contato (data, canal, o que foi dito)
7. ⬜ **Gerador de proposta:** PDF com orçamento e escopo do site, a partir do lead

## Versão 3: Do lead ao cliente ⬜ (ideias)

- ⬜ **Prévia do site do lead:** gerar uma página de demonstração com o nome, a cor e as fotos do negócio para mandar na abordagem
- ⬜ **Acesso pelo celular:** publicar o sistema com senha (ex: Streamlit Community Cloud)
- ⬜ **Nova fonte de leads:** dados abertos do CNPJ da Receita Federal (empresas recém-abertas)
- ⬜ **Clientes e financeiro:** valor fechado, pagamentos, renovação de hospedagem/domínio
- ⬜ **Portfólio:** galeria com os sites já entregues, para usar nas abordagens

---

## Histórico de decisões

| Decisão | Motivo |
|---|---|
| Streamlit em vez de React | Mais simples para iniciante; tudo em Python |
| Supabase em vez de SQLite | Banco na nuvem com painel visual |
| API oficial do Google (sem scraping) | Scraping viola os termos e pode bloquear a conta |
| Máximo de 20 leads por busca | Controle de custo e de cota |
| Só favoritos e referências ficam no banco | Banco limpo, só com o que importa |
| Leads vistos ocultos por 48h no banco (não no navegador) | O Streamlit roda no servidor e não acessa o cache do navegador com segurança |
| Busca manual de Instagram só no perfil, e só sem Instagram nem sugestão | As fontes automáticas continuam primeiro; o manual cobre os casos que elas não acham |
| Ícones Material em vez de emojis | Visual mais profissional; suporte nativo do Streamlit |
| Menu recriado no Streamlit (sem o componente React) | O componente era React/shadcn, incompatível com o projeto |
| Tabela, badge e perfil adaptados de React/shadcn para Streamlit + CSS | Mesmo motivo: nada de Node/Tailwind; só o visual e o comportamento foram copiados |
| Perfil em `st.dialog` (sempre centralizado) | O Streamlit não abre pop-up a partir do ponto clicado; a entrada vem de baixo para cima |
