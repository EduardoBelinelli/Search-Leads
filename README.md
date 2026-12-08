# Sistema de Prospecção de Leads

Sistema pessoal para encontrar pequenos negócios (advogados, psicólogos,
barbearias, hamburguerias etc.) e organizar a venda de criação de sites.

**Tecnologias:** Python 3 · Streamlit (tela) · Supabase (banco de dados) ·
Google Places API (dados dos negócios) · Brave Search API (opcional, para
achar o Instagram).

---

## O que tem em cada arquivo

```
My_Lead/
├── app.py               → a tela do sistema (Streamlit)
├── testar_conexao.py    → testa se o Supabase está conectado
├── testar_busca.py      → testa a busca no Google e salva os leads
├── requirements.txt     → lista de bibliotecas que o projeto usa
├── requirements-dev.txt → bibliotecas extras para rodar os testes (pytest)
├── pytest.ini           → configuração dos testes automáticos
├── tests/
│   ├── test_instagram.py → testes automáticos do Instagram
│   ├── test_busca_vistos.py → testes dos leads vistos (48 h) e das páginas do Google
│   ├── test_painel.py    → testes das contas das telas Início e Dashboard
│   ├── test_icones_mensagens.py → testes dos ícones e das mensagens do WhatsApp
│   ├── test_componentes.py → testes da tag de status, do avatar e da paginação
│   ├── test_instagram_manual.py → testes do Instagram colado à mão no perfil
│   └── test_score_explicacao.py → testes da explicação do score
├── .env.example         → modelo do arquivo de chaves
├── .env                 → SUAS chaves (você cria; nunca compartilhe)
├── .gitignore           → diz ao Git para não salvar .env e venv
├── mensagens.json       → (criado ao salvar na tela Mensagens) seus textos do WhatsApp
├── .streamlit/
│   └── config.toml      → cores dos widgets nativos (tema escuro)
├── sql/
│   ├── criar_tabelas.sql → comando que cria a tabela no Supabase
│   ├── adicionar_coluna_uf.sql → adiciona a coluna de estado (UF)
│   ├── adicionar_colunas_instagram.sql → adiciona as colunas do Instagram
│   ├── adicionar_colunas_instagram_cascata.sql → colunas da cascata do Instagram
│   ├── limpar_instagram_busca.sql → devolve para "sugestão" os @ aceitos pela busca
│   ├── criar_tabela_leads_vistos.sql → tabela dos leads vistos nas últimas 48 horas
│   ├── limpeza_automatica_opcional.sql → (opcional) limpa os vistos a cada hora com pg_cron
│   └── adicionar_coluna_categoria.sql → coluna "categoria" (favorito ou referência)
├── src/
│   ├── estilo.py        → padrão visual (CSS do tema escuro e do menu) usado por todas as telas
│   ├── icones.py        → dicionário central de ícones (Material Symbols)
│   ├── componentes.py   → pedaços de HTML reutilizados (tag de status, avatar, paginação)
│   ├── mensagens.py     → modelos da mensagem do WhatsApp (tela Mensagens)
│   ├── painel.py        → contas das telas Início e Dashboard (números, trajetória, funil, próximos passos)
│   ├── database.py      → funções para salvar e ler leads no banco
│   ├── busca_leads.py   → busca negócios na Google Places API (New)
│   ├── localidades.py   → estados e cidades (API do IBGE)
│   ├── instagram.py     → acha o Instagram dos leads (cascata automática)
│   └── score.py         → calcula o score de oportunidade (0 a 100)
└── venv/                → ambiente virtual (bibliotecas instaladas)
```

---

## Passo a passo (primeira vez)

### 1. Abrir o terminal na pasta do projeto

No VS Code: menu **Terminal → New Terminal**. Ele já abre na pasta certa.

Ou no Windows: abra a pasta `My_Lead` no Explorador de Arquivos, clique na
barra de endereço, digite `powershell` e aperte **Enter**.

### 2. Criar o ambiente virtual (já foi feito)

O ambiente virtual é uma "caixinha" onde ficam as bibliotecas só deste
projeto. Se a pasta `venv` não existir, crie com:

```powershell
python -m venv venv
```

### 3. Ativar o ambiente virtual

```powershell
.\venv\Scripts\Activate.ps1
```

Vai aparecer `(venv)` no começo da linha do terminal. Faça isso **toda vez**
que abrir um terminal novo.

> **Deu erro vermelho falando de "execution policy"?** Rode este comando
> uma única vez e tente ativar de novo:
>
> ```powershell
> Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
> ```
>
> (Responda `S` ou `Y` se ele perguntar.)

### 4. Instalar as bibliotecas (já foi feito)

```powershell
pip install -r requirements.txt
```

### 5. Criar o arquivo `.env` com suas chaves

1. Na pasta do projeto, copie o arquivo `.env.example`.
2. Renomeie a cópia para `.env` (exatamente assim, com o ponto na frente).
   Ou pelo terminal: `Copy-Item .env.example .env`
3. Abra o `.env` e cole as chaves **logo depois do `=`**, sem espaços e sem
   aspas:

```
GOOGLE_PLACES_API_KEY=AIzaSy...sua_chave_do_google
SUPABASE_URL=https://abcdefgh.supabase.co
SUPABASE_KEY=sb_secret_...sua_chave_secreta
BRAVE_SEARCH_API_KEY=BSA...sua_chave_da_brave
```

A `BRAVE_SEARCH_API_KEY` é **opcional**: sem ela, a etapa de busca na
Brave da cascata do Instagram fica desligada (Google e site continuam
funcionando) e os leads sem Instagram ficam como "pendente". Todo o resto
funciona.

**Onde achar as chaves do Supabase:**

- Abra seu projeto em https://supabase.com/dashboard
- **SUPABASE_URL**: clique em **Connect** (botão no topo) ou vá em
  **Project Settings → Data API**. É o endereço `https://xxxx.supabase.co`.
- **SUPABASE_KEY**: vá em **Project Settings → API Keys**. Use a
  **Secret key** (começa com `sb_secret_`). Se o seu projeto mostrar as
  chaves antigas, use a **service_role** (não a `anon`).

**Onde achar a chave da Brave (BRAVE_SEARCH_API_KEY):**

1. Acesse https://api-dashboard.search.brave.com e crie uma conta (ou entre).
2. Em **Plans** (ou **Subscriptions**), escolha um plano de **Search**. Há
   opção gratuita com limite mensal de consultas; confira na página os
   valores atuais. Pode ser pedido um cartão de crédito mesmo no gratuito.
3. Vá em **API Keys** → **Add API Key**, dê um nome (ex: `prospeccao`) e
   copie a chave.
4. Cole no `.env`, depois de `BRAVE_SEARCH_API_KEY=`, e salve o arquivo.
   Não precisa reiniciar o sistema: é só recarregar a página (**F5**).

> **Custo:** A busca na Brave roda **sozinha** em toda busca de leads, para os
> resultados que Google e site não resolveram: até 4 consultas por lead,
> parando na primeira que achar. Há um limite de segurança de **60
> consultas por busca** (constante `LIMITE_CONSULTAS_BRAVE` em
> `src/instagram.py`); os leads que passarem do limite ficam "pendentes".

> **Atenção:** A chave secreta dá acesso total ao seu banco. Use só no seu computador,
> nunca mande para ninguém e nunca coloque em sites públicos ou no GitHub.
> O `.gitignore` já impede que o `.env` vá para o Git.

### 6. Criar a tabela no Supabase (executar o SQL)

1. No VS Code, abra o arquivo `sql/criar_tabelas.sql`.
2. Selecione tudo (**Ctrl + A**) e copie (**Ctrl + C**).
3. Abra seu projeto em https://supabase.com/dashboard
4. No menu da esquerda, clique em **SQL Editor** (ícone parecido com `>_`).
5. Clique em **+ New query** (ou no **+** no topo) para abrir uma consulta
   em branco.
6. Clique na área de texto e cole (**Ctrl + V**).
7. Clique no botão verde **Run** (canto inferior direito), ou aperte
   **Ctrl + Enter**.
8. Deve aparecer **"Success. No rows returned"**. Isso é bom!
9. Para conferir: clique em **Table Editor** no menu da esquerda. A tabela
   `leads` deve aparecer na lista.

> Se o Supabase mostrar um aviso sobre "operação destrutiva", pode confirmar:
> o script não apaga dados. Ele pode ser rodado de novo sem problemas.

**Atualização (coluna de estado):** se a sua tabela foi criada antes da
coluna `uf` existir, rode também o arquivo `sql/adicionar_coluna_uf.sql`,
do mesmo jeito (copiar, colar no SQL Editor, **Run**). Ele cria a coluna e
separa a UF dos leads antigos (ex: "Curitiba PR" vira cidade "Curitiba" e
UF "PR"). Enquanto isso não for feito, a tela mostra um aviso amarelo e não
deixa favoritar.

**Atualização (Instagram):** rode também o arquivo
`sql/adicionar_colunas_instagram.sql`, do mesmo jeito. Ele cria as colunas
`instagram`, `instagram_origem`, `instagram_sugerido`,
`instagram_rejeitados` e `instagram_buscado_em`. Enquanto isso não for
feito, a tela mostra um aviso amarelo e não deixa favoritar.

**Atualização (cascata do Instagram):** depois do anterior, rode
`sql/adicionar_colunas_instagram_cascata.sql`. Ele cria `instagram_status`,
`instagram_confianca` e `instagram_tentativas`, libera a origem `busca` e
marca os favoritos antigos sem Instagram como "pendente" (para o botão
**Reprocessar Instagram**). Enquanto isso não for feito, a tela mostra o
aviso amarelo.

**Atualização (leads vistos nas últimas 48 horas):** rode
`sql/criar_tabela_leads_vistos.sql`. Ele cria a tabela `leads_vistos` (só
`place_id` e `visto_em`), com RLS ligado e permissão só para a chave secreta
(`service_role`). Enquanto isso não for feito, a busca funciona, mas não
esconde os leads já vistos (o resumo da busca avisa).

**Atualização (Referências):** rode `sql/adicionar_coluna_categoria.sql`.
Ele cria a coluna `categoria` (`'favorito'` ou `'referencia'`); todos os
leads que já existem ficam como `'favorito'`. Enquanto isso não for feito,
o botão **Referência** mostra um erro pedindo para rodar o arquivo.

### 7. Testar a conexão

Com o `(venv)` ativo:

```powershell
python testar_conexao.py
```

Se tudo estiver certo, aparece:

```
[OK] Conexão com o Supabase funcionando!
  A tabela 'leads' tem 0 lead(s) cadastrado(s).
```

Se aparecer `[ERRO]`, leia a mensagem: ela diz o que falta (arquivo `.env`,
chave errada, tabela não criada etc.).

### 8. Testar a busca no Google

```powershell
python testar_busca.py
```

Digite a cidade (ex: `Curitiba`) e a UF (ex: `PR`). O script busca até 20
barbearias **sem salvar nada** e mostra:

- o resumo (pedidos / encontrados / já favoritados / novos para avaliar);
- os 5 primeiros resultados, com o score;
- quais campos a sua chave do Google está liberando.

Para favoritar leads, use a tela (passo 9).

> **Custo:** Cada página do Google (até 20 resultados) é **uma chamada cobrada**.
> Normalmente uma busca usa uma página; só pede mais (até 3) quando
> precisa completar a quantidade porque alguns leads estavam escondidos.
> Telefone, site e nota ficam na faixa de preço "Enterprise" do Text
> Search, que é a mais cara.

### 9. Abrir a tela do sistema

```powershell
streamlit run app.py
```

O navegador abre sozinho em `http://localhost:8501`. Se não abrir, copie
esse endereço e cole no navegador. Para fechar o sistema, volte ao terminal
e aperte **Ctrl + C**.

> Na primeira vez, o Streamlit pode pedir um e-mail no terminal. É opcional:
> só aperte **Enter**.

---

## Como usar a tela

**A ideia:** a busca traz candidatos, você escolhe os bons. Só os leads que
você **favoritar** são salvos no banco e aparecem em **Meus leads**. Os que
você marcar como **referência** (site ou Instagram bonito, para inspiração)
vão para a tela **Referências**.

### Menu lateral

No alto da barra lateral fica o nome do sistema. Embaixo, o menu é dividido
em **grupos que abrem e fecham** (clique no título do grupo; a setinha à
direita gira):

| Grupo | Telas | Começa |
|---|---|---|
| **Prospecção** | Início · Meus leads · Referências | aberto |
| **Análise** | Dashboard | aberto |
| **Configurações** | Mensagens · Configurações | fechado |

- A tela aberta fica destacada em verde, e o grupo dela **nunca fecha**.
- Os outros grupos lembram se você abriu ou fechou enquanto a aba do
  navegador estiver aberta.
- O **Início** abre primeiro.

### Padrão visual (tema escuro)

Todas as telas seguem o mesmo estilo de "painel de operações": fundo quase
preto, cartões com borda fina, textos em cinza neutro e **um** destaque em
verde-esmeralda (botão principal, números positivos, links). O ponto verde
pulsando no topo de cada tela indica que o **Supabase está conectado**; se
ficar âmbar e parado, a conexão falhou.

- As cores e classes ficam em `src/estilo.py`; as cores dos campos, menus e
  da tabela ficam em `.streamlit/config.toml`. Toda tela nova usa essas
  variáveis, para tudo continuar combinando.
- Movimento só onde ajuda: botões "afundam" de leve ao clicar, a setinha
  do menu gira rápido (200 ms) e nada anima nas ações que você repete o dia
  todo. Se o Windows estiver com "efeitos de animação" desligados, o pulso,
  o clique e a setinha ficam parados.
- **Ícones em vez de emojis:** todos os ícones são do Google (Material
  Symbols) e ficam num só lugar: `src/icones.py`. Para trocar um ícone em
  todas as telas, mude só o valor lá (ex: `"favoritar": ":material/star:"`).
  A mesma ação usa sempre o mesmo ícone: Favoritar = estrela, Referência =
  marcador, Dispensar = X, WhatsApp = balão, Remover = lixeira, Sugestão =
  lâmpada, Reprocessar = setas girando.

### Início

Conta **só os favoritos** (referências aparecem num card à parte).

- **Cards de status**: Favoritos (com quantos entraram nos últimos 7 dias),
  Sem site, Contatados, Em conversa (respondeu ou negociando), Fechados (com
  a taxa de conversão sobre os contatados) e Referências.
- **Próximos passos**, em ordem de prioridade:
  - **Abordar agora**: favoritos ainda "Novo", os melhores primeiro (com a
    etiqueta do score), avisando se já dá para abrir o WhatsApp;
  - **Retomar contato**: quem respondeu ou está negociando, depois quem foi
    contatado e não respondeu, dos mais parados para os menos;
  - **Instagram**: quantas sugestões esperam confirmação.

  As linhas usam o mesmo formato da lista de Meus leads. O botão **Abrir**
  abre o **perfil do lead** em pop-up ali mesmo (veja "Perfil do lead"
  mais abaixo); **Revisar** abre a revisão do Instagram.

### Dashboard

- **Trajetória do pipeline**: linha com o total de favoritos ao fim de cada
  dia, nos últimos 30 dias. Passe o mouse para ver o número de cada dia.
- **Funil por status**: quantos favoritos estão em cada etapa.
- **Desempenho por nicho**: leads, % sem site, contatados e fechados de cada
  nicho.

### Nova busca (no topo de Meus leads)

Os campos ficam todos numa linha, no painel **Nova busca**:


1. Escolha o **nicho** na lista. Se não estiver lá, escolha
   **"Outro (digitar)"** e escreva (ex: `fisioterapeuta`).
2. Escolha o **Estado** (ex: `Paraná (PR)`) e depois a **Cidade**. A lista
   de cidades só libera depois do estado; digite para procurar. As listas
   vêm do IBGE. Se o IBGE estiver fora do ar, aparecem campos para digitar.
3. Em **Quantidade de leads**, escolha de 1 a 20 (o limite fica na
   constante `LIMITE_MAXIMO_LEADS`, em `src/busca_leads.py`).
4. Clique em **Buscar leads**. Em alguns segundos aparece o resumo:
   **pedidos**, **ocultados · vistos nas últimas 48h**, **ocultados · já
   salvos** (favoritos e referências), **páginas do Google usadas** e
   **novos para avaliar**, mais uma linha do Instagram (com o ícone de
   cada fonte).

   **Leads vistos nas últimas 48 horas:** todo lead que aparece na lista
   fica escondido das próximas buscas por 48 horas, mesmo que você só o
   dispense. Assim cada busca traz gente nova. O banco guarda **só** o
   `place_id` (o ID do Google) e a data, na tabela `leads_vistos`. No começo
   de cada busca, os registros com mais de 48 horas são apagados. O prazo
   fica na constante `HORAS_LEADS_VISTOS`, em `src/database.py`.

   **Completar a quantidade:** se, depois de esconder os vistos e os salvos,
   sobrar menos do que você pediu, a busca pede a **próxima página** ao
   Google (cada página traz até 20 e é cobrada à parte), até no máximo
   **3 páginas** por busca (constante `MAX_PAGINAS_GOOGLE`, em
   `src/busca_leads.py`). Ela para assim que completa. Se mesmo assim faltar,
   o resumo explica: "o Google não tinha mais resultados" ou "parei no
   limite de 3 páginas".
5. Se você ainda tiver resultados sem avaliar, aparece um aviso perguntando
   se quer **Substituir** a lista ou **Cancelar**.
6. Se algo der errado (chave do Google, cota, internet, Supabase), aparece
   uma mensagem vermelha explicando o motivo.

### Resultados da busca

Aparecem logo abaixo da Nova busca, do maior para o menor **score**. A
etiqueta do score tem um ícone: fogo = **Quente** (70 ou mais), termômetro =
**Morno** (40 a 69), floco de neve = **Frio** (abaixo de 40). Cada linha tem
três botões (passe o mouse para ver o nome):

- **Favoritar** (estrela): salva o lead em Meus leads (status "Novo") e tira da lista.
- **Referência** (marcador): salva o negócio como **inspiração** (não é um
  lead para vender) e tira da lista. Ele vai para a tela Referências.
  Aparece uma confirmação no canto da tela.
- **Dispensar** (X): só tira da lista. Nada é gravado; ele volta a poder
  aparecer em buscas depois de 48 horas.
- **Favoritar todos os quentes** e **Dispensar todos os restantes** fazem
  isso de uma vez.

> Os resultados ficam só na memória da tela: se você fechar a aba ou
> recarregar a página, eles somem (os favoritos continuam salvos).

A coluna **Instagram** mostra o @ (clique para abrir numa nova aba) e de
onde ele veio (ícone de pino = Google, globo = site, lupa = busca). Quando a
busca achou um perfil só "provável", aparece a **lâmpada com o @sugestão**:
ao favoritar, ela vai junto
e você confirma no perfil do lead (veja a seção **Instagram** mais abaixo).

**Como o score é calculado** (de 0 a 100, regras em `src/score.py`):
sem site vale 50 pontos (só Instagram/Linktree vale 40); muitas avaliações
até 25; nota alta até 15; telefone celular 10 (fixo 5); **Instagram aceito
e sem site, mais 10**. Sugestões de Instagram ainda não confirmadas não
contam. O total nunca passa de 100.

### Meus leads

#### Cards (topo)

- **Favoritos**: todos os favoritos (referências não entram em nenhum
  número, filtro ou lista de Meus leads).
- **Sem site**: negócios sem site, os melhores para oferecer seu serviço.
- **Contatados**: leads com status Contatado, Respondeu, Negociando ou Fechado.
- **Fechados**: vendas fechadas.

#### Filtros

Escolha **nicho**, **estado**, **cidade** (só as do estado escolhido),
**status** e **Instagram** (todos / tem / não tem / sugestão pendente /
não encontrado / pendente),
digite parte do **nome** (não precisa de acento nem de maiúsculas) ou marque
**Só sem site**. A tabela muda na hora.

#### Lista de favoritos

Uma lista em formato de tabela, com as colunas **Score · Lead · Local ·
Contato · Instagram · Status · Ação**:

- **Score**: a etiqueta com a cor da temperatura (quente, morno, frio);
- **Lead**: o nome em negrito e o nicho embaixo, em cinza;
- **Local**: cidade - UF;
- **Contato**: ícones do que o lead tem. O telefone liga (no celular) e o
  globo abre o site numa nova aba. Sem nenhum dos dois aparece "—";
- **Instagram**: o @ (clique para abrir o perfil) ou "—";
- **Status**: a tag de status (veja abaixo);
- **Ação**: o botão **Abrir**, que abre o perfil do lead em pop-up.

Os melhores leads aparecem primeiro (score e, depois, número de
avaliações). São **20 por página**, com **Anterior / Próxima** e o texto
"Mostrando 1–20 de 57". Ao mudar um filtro, a lista volta para a página 1.

#### Tag de status

Cada status tem uma cor fixa, igual em todas as telas (lista, Próximos
passos e perfil): **Novo** cinza, **Contatado** azul, **Respondeu** âmbar,
**Negociando** violeta (com o pontinho pulsando devagar, o único que
anima), **Fechado** verde e **Descartado** vermelho. Quem ativou "reduzir
movimento" no sistema não vê o pulso. A função fica em
`src/componentes.py` (`tag_status`).

#### Perfil do lead (pop-up)

Abre ao clicar em **Abrir** (na lista ou nos Próximos passos do Início),
entrando de baixo para cima por cima da tela, que fica escurecida. Para
fechar: **X**, tecla **Esc** ou clique fora. Tem:

- **Topo**: as iniciais do negócio num círculo (a cor depende do nicho),
  o nome, nicho · cidade, a tag de status e o score;
- **Números**: Score, Nota do Google e Avaliações;
- **Links**: **WhatsApp**, **Telefone**, **Site**, **Instagram** e
  **Google Maps**. Os que o lead não tem ficam desativados. O WhatsApp abre
  a conversa com a mensagem pronta; em **Mensagem do WhatsApp** (logo
  abaixo) você pode editar o texto só para este lead;
- **Instagram**: o @ com a origem e a confiança, a sugestão com
  **Confirmar / Rejeitar**, a linha do tempo das tentativas e, quando nada
  foi encontrado, a busca manual (veja "Instagram" mais abaixo);
- **Como o score foi calculado**: cada regra e os pontos que ela deu;
- **Acompanhamento**: status e observações, com **Salvar** (aparece uma
  confirmação no canto da tela e a lista atrás já mostra a mudança);
- **Rodapé**, discreto: **Mover para referências** (sai de Meus leads e vai
  para Referências, mantendo status e observações) e **Remover dos
  favoritos** (pede confirmação e apaga o lead do banco).

#### Exportar CSV

O botão **Exportar CSV** (acima da lista) baixa os leads que estão
aparecendo, já com os filtros aplicados. O arquivo abre direto no Excel,
com acentos e colunas separadas certinho. Ele inclui a coluna
**Categoria** (Favorito ou Referência); a tela Referências tem o mesmo botão.

### Referências

Negócios com site ou Instagram bonito que você guardou para se inspirar ao
criar sites. Ficam na mesma tabela `leads`, com `categoria = 'referencia'`
(os favoritos têm `categoria = 'favorito'`).

- **Cards em grade**, dos mais recentes para os mais antigos: nome, nicho,
  cidade e os links do **site**, do **Instagram** e do **Google Maps**.
- **Filtro por nicho** e **busca por nome** (sem ligar para acento).
- **O que eu gostei**: anotação livre por referência (cores, layout, fotos,
  textos...). Clique em **Salvar anotação**. Fica no campo `observacoes`.
- **Mover para favoritos**: vira lead para vender, em Meus leads, com
  status "Novo".
- **Remover**: pede confirmação e apaga a referência do banco.

### Instagram (cascata automática)

Todo lead que chega **sem Instagram** passa sozinho pelas fontes abaixo,
**em ordem**, parando na primeira que encontrar. Isso acontece na busca de
leads, **antes** da lista aparecer, com a barra "Procurando Instagram: 7 de
20" (5 leads ao mesmo tempo).

1. **Google** (grátis): o "site" que o Google informa é um perfil do
   Instagram. Origem `google`, e o lead conta como **sem site**.
2. **Site** (grátis): se o negócio tem site de verdade, o sistema junta
   **todos** os links de Instagram da página inicial, de até 3 páginas
   internas (links com "contato", "contact", "sobre", "about",
   "fale-conosco") e de agregadores (**linktr.ee**, **linkin.bio**,
   **beacons.ai**, **bio.link**). Depois:
   - **descarta** links perto de textos de crédito ("desenvolvido por",
     "criado por", "made by", "powered by", "site por", "agência",
     "design by"...): são da agência que fez o site;
   - **descarta** contas que nunca são do lead (iFood, Doctoralia, Wix,
     Hostinger, Booksy, Trinks, Google, Linktree...). A lista fica em
     `CONTAS_NUNCA_DO_LEAD`, no topo de `src/instagram.py`: complete à vontade;
   - compara cada @ que sobrou com o nome do negócio (nota de 0 a 100).
     **Aceita** (origem `site`) só se a nota for 60 ou mais **e** não houver
     outro candidato a menos de 10 pontos. Senão, o melhor vira
     **sugestão** e a busca na Brave ainda é tentada.

   Até 5 segundos por página; uma página com erro não atrapalha as outras.
   Em páginas de plataforma (iFood, Doctoralia...) as páginas internas não
   são abertas.
3. **Busca na Brave** (gasta cota): tenta até 4 consultas, **uma por vez**,
   parando na primeira com resultado bom:
   1. `site:instagram.com "nome" cidade`
   2. `site:instagram.com "nome" nicho cidade`
   3. `site:instagram.com nome-sem-palavras-genéricas cidade` (sem
      "barbearia", "clínica", "studio", "central", "top", "ltda", "de"...)
   4. `site:instagram.com "nome"`

   Consultas repetidas são puladas. Cada perfil ganha uma **nota de
   confiança de 0 a 100**, comparando o nome do negócio (sem acentos) com o
   @, com o título e com a descrição do resultado, mais pontos se a cidade
   ou o nicho aparecem. Regras (bem rígidas):
   - **aceito sozinho** (origem `busca`) só com nota **85 ou mais** E
     (a cidade aparece no título/descrição OU o @ contém a parte distintiva
     do nome, ou seja, o nome sem as palavras genéricas, com 4+ letras);
   - **nome genérico** (sem as palavras genéricas sobra menos de 4 letras,
     ex: "Barbearia Central", "Pizzaria Top"): nunca aceito, só sugerido;
   - **outra cidade** no título/descrição (ou no @, ex: `_sp`) e não a do
     lead: descartado;
   - **dois perfis com notas próximas** (diferença menor que 10): nenhum é
     aceito, o melhor vira sugestão;
   - contas de plataforma (mesma lista do site): ignoradas;
   - nota **50 ou mais** sem aceite: **sugestão**; abaixo de 50: descartado.

   Os pesos e limites ficam no topo de `src/instagram.py`, com comentários.
4. **Não encontrado**: nenhuma fonte achou. O lead fica com status "não
   encontrado" e a data da procura é guardada.

**Status do Instagram** de cada lead: `encontrado`, `sugerido`,
`nao_encontrado` ou `pendente` (a busca na Brave não pôde rodar: limite de
consultas atingido, cota acabou, erro ou chave não configurada).

**Quem vence quando há conflito** (a mais confiável sempre ganha):
confirmado por você > Google > site > busca > sugestão.

- Nada automático muda um Instagram que você confirmou.
- Nenhuma fonte usa um @ que você rejeitou ou removeu.
- Os favoritos que reaparecem numa busca também passam pela cascata quando
  estão pendentes (ou "não encontrado" há mais de 30 dias). Só os campos do
  Instagram mudam; status e observações nunca são tocados.

**Resumo da busca** (no painel Nova busca), por exemplo:
"14 de 20 com Instagram · 4 Google · 5 site · 5 busca · 2 sugestões ·
4 não encontrados · 47 consultas Brave", cada parte com o ícone da fonte. Se o limite de consultas
for atingido ou a Brave der erro / ficar sem cota, aparece um aviso: só a
etapa da Brave para, Google e site continuam.

**Revisar Instagram** (no topo de Meus leads): lista os Instagrams
ainda não confirmados e as sugestões, com nome, cidade, @, origem,
confiança e a linha do tempo das tentativas (os de menor confiança
primeiro). **Correto** confirma; **Errado** coloca o @ na lista de
rejeitados e limpa o campo. Ali também fica **Refazer fonte site**, que
roda a cascata de novo, com as regras atuais, nos leads cujo Instagram veio
do site (o @ antigo só fica se as regras novas o aceitarem).

**Limpeza dos aceites antigos da busca:** rode
`sql/limpar_instagram_busca.sql` no SQL Editor do Supabase. Ele devolve
para **sugestão** todos os Instagrams de origem `busca` (sem mexer nos
`confirmado`, `google` e `site`) e recalcula o score. Depois revise um por
um em **Revisar Instagram**.

**Reprocessar Instagram** (ao lado de "Exportar CSV"): roda a cascata
nos favoritos com status "pendente", ou "não encontrado" há mais de 30
dias. Antes de começar, mostra quantos serão processados e pede
confirmação.

**No perfil do lead (pop-up):**

- **Linha do tempo** da última procura, uma etapa depois da outra, cada uma
  com o ícone da fonte, por exemplo: "Google: não tinha > Site: 2 páginas,
  nada > Busca 'nome + cidade': @fulano (confiança 82)" e, no fim, um ícone
  verde de aceito, a lâmpada de sugestão ou o relógio de pendente.
- **Sugestão: @usuario** (com a lâmpada): abra o perfil e clique em
  **Confirmar** (vira o Instagram do lead, origem "confirmado") ou **Rejeitar** (a
  sugestão some e esse @ nunca mais volta para esse lead).
- **Remover Instagram** (pede confirmação): tira o @ do lead e coloca na
  lista de rejeitados, para ele não voltar por nenhuma fonte.
- **Buscar Instagram de novo**: roda a cascata completa só para esse
  lead, ignorando a data da última procura.
- **Procurar Instagram** (lupa): só aparece no perfil, e só quando o lead
  **não tem Instagram nem sugestão pendente** (status "não encontrado" ou
  "pendente"). Abre numa nova aba a pesquisa do Google
  `"nome do negócio" cidade instagram`. Achou? Cole o **@** ou o **link do
  perfil** no campo **Colar @ ou link do perfil** e clique em **Salvar**: o
  @ é normalizado do mesmo jeito que nas fontes automáticas e gravado como
  **confirmado** (status "encontrado"). Links de post, reel ou story são
  recusados, com uma mensagem explicando. Se esse @ estava na lista de
  rejeitados, ele sai de lá (você disse que é o certo).

### Testes automáticos

Para conferir a normalização do @ (inclusive o colado à mão no perfil), a
remoção de palavras genéricas, a nota de confiança, os leads vistos (48 h),
as páginas do Google, os ícones, as mensagens do WhatsApp, a tag de status,
a paginação e a explicação do score (não usa internet nem o banco):

```powershell
.\venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt   # só na primeira vez
python -m pytest
```

### Mensagens (grupo Configurações)

Aqui você escreve a **primeira mensagem de WhatsApp**. São dois textos: um
para quem **não tem site** (ou só tem rede social) e outro para quem **já
tem site**. O sistema escolhe sozinho o texto certo para cada lead.

- Escreva **{nome}** onde deve entrar o nome do negócio. Também valem
  **{cidade}** e **{nicho}**.
- Ao lado de cada texto aparece uma **prévia** com um negócio de exemplo.
- **Salvar mensagens** grava os textos no arquivo `mensagens.json`, na pasta
  do projeto (não mexe no banco). **Restaurar padrão** volta ao texto
  original.
- No perfil do lead (Mensagem do WhatsApp) você ainda pode ajustar o texto só daquela conversa.

### Configurações (grupo Configurações)

**Leads vistos nas últimas 48 horas**: mostra quantos leads estão
escondidos das buscas agora. O botão **Esquecer leads vistos** (pede
confirmação) apaga a tabela `leads_vistos` inteira, para todos poderem
aparecer de novo já na próxima busca. Favoritos e referências não mudam.

**Limpeza automática (opcional):** o programa já limpa os vistos antigos a
cada busca. Se quiser que o Supabase limpe sozinho a cada hora, mesmo com o
programa fechado:

1. No Supabase, abra **Database → Extensions**, procure **pg_cron** e ligue
   a chave (**Enable**).
2. Abra o **SQL Editor**, cole o arquivo `sql/limpeza_automatica_opcional.sql`
   e clique em **Run**.
3. Para desligar depois: `select cron.unschedule('limpar_leads_vistos');`

**Limpar leads antigos não trabalhados**: apaga os leads salvos pela versão
antiga do sistema (que gravava todos os resultados) que continuam com status
"Novo" e sem observações. Antes de apagar, mostra quantos serão apagados e
pede confirmação. Leads com outro status, com observações ou favoritados
na versão nova nunca são apagados por esse botão.

---

## Dia a dia (depois da primeira vez)

```powershell
.\venv\Scripts\Activate.ps1
streamlit run app.py
```

---

## Segurança

- As tabelas `leads` e `leads_vistos` têm **Row Level Security (RLS)**
  ligado e nenhuma política pública. Ou seja: ninguém consegue ler seus leads usando a chave
  pública do projeto. Só a chave secreta (que fica no seu `.env`) acessa.
- O programa nunca mostra o valor das chaves na tela nem em logs.
