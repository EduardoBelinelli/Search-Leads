# Sistema de Prospecção de Leads

Sistema pessoal para encontrar pequenos negócios (advogados, psicólogos,
barbearias, hamburguerias etc.) e organizar a venda de criação de sites.

**Tecnologias:** Python 3 · Streamlit (tela) · Supabase (banco de dados) ·
Google Places API (dados dos negócios).

---

## O que tem em cada arquivo

```
My_Lead/
├── app.py               → a tela do sistema (Streamlit)
├── testar_conexao.py    → testa se o Supabase está conectado
├── requirements.txt     → lista de bibliotecas que o projeto usa
├── .env.example         → modelo do arquivo de chaves
├── .env                 → SUAS chaves (você cria; nunca compartilhe)
├── .gitignore           → diz ao Git para não salvar .env e venv
├── sql/
│   └── criar_tabelas.sql → comando que cria a tabela no Supabase
├── src/
│   └── database.py      → funções para salvar e ler leads no banco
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
```

**Onde achar as chaves do Supabase:**

- Abra seu projeto em https://supabase.com/dashboard
- **SUPABASE_URL**: clique em **Connect** (botão no topo) ou vá em
  **Project Settings → Data API**. É o endereço `https://xxxx.supabase.co`.
- **SUPABASE_KEY**: vá em **Project Settings → API Keys**. Use a
  **Secret key** (começa com `sb_secret_`). Se o seu projeto mostrar as
  chaves antigas, use a **service_role** (não a `anon`).

> ⚠️ A chave secreta dá acesso total ao seu banco. Use só no seu computador,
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

### 8. Abrir a tela do sistema

```powershell
streamlit run app.py
```

O navegador abre sozinho em `http://localhost:8501`. Para fechar, volte ao
terminal e aperte **Ctrl + C**.

---

## Dia a dia (depois da primeira vez)

```powershell
.\venv\Scripts\Activate.ps1
streamlit run app.py
```

---

## Segurança

- A tabela `leads` tem **Row Level Security (RLS)** ligado e nenhuma
  política pública. Ou seja: ninguém consegue ler seus leads usando a chave
  pública do projeto. Só a chave secreta (que fica no seu `.env`) acessa.
- O programa nunca mostra o valor das chaves na tela nem em logs.
