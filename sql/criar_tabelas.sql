-- =====================================================================
-- Tabela de leads do sistema de prospecção
-- Cole este arquivo inteiro no SQL Editor do Supabase e clique em "Run".
-- Pode ser executado mais de uma vez sem problemas (não apaga dados).
-- =====================================================================

-- 1) Tabela principal
create table if not exists public.leads (
    id                  bigint generated always as identity primary key,
    place_id            text not null unique,          -- ID único do Google Places
    nome                text,
    nicho               text,                          -- ex: advogado, barbearia
    cidade              text,                          -- ex: Curitiba
    uf                  text,                          -- ex: PR
    endereco            text,
    telefone            text,
    website             text,
    tem_site            boolean default false,
    nota_google         numeric,                       -- ex: 4.7
    total_avaliacoes    integer default 0,
    link_google_maps    text,
    score_oportunidade  integer default 0,             -- quanto maior, melhor o lead
    status              text not null default 'novo',  -- novo, contatado, fechado...
    observacoes         text,
    instagram           text,                          -- @usuario aceito, sem "@"
    instagram_origem    text,                          -- confirmado, google, site ou busca
    instagram_sugerido  text,                          -- sugestão da busca automática
    instagram_rejeitados text[] default '{}',          -- @ que você rejeitou/removeu
    instagram_buscado_em timestamptz,                  -- última busca automática
    instagram_status    text,                          -- encontrado, sugerido, nao_encontrado, pendente
    instagram_confianca integer,                       -- nota (0 a 100) da busca na Brave
    instagram_tentativas jsonb default '[]'::jsonb,    -- fontes/consultas tentadas e resultado
    categoria           text not null default 'favorito', -- favorito (para vender) ou referencia (inspiração)
    created_at          timestamptz not null default now(),
    updated_at          timestamptz not null default now()
);

-- 2) Função + trigger que atualizam "updated_at" sozinhos a cada alteração
create or replace function public.atualizar_updated_at()
returns trigger
language plpgsql
set search_path = ''
as $$
begin
    new.updated_at = now();
    return new;
end;
$$;

drop trigger if exists trg_leads_updated_at on public.leads;

create trigger trg_leads_updated_at
    before update on public.leads
    for each row
    execute function public.atualizar_updated_at();

-- 3) Índices para deixar os filtros mais rápidos
--    (a linha abaixo garante a coluna uf em tabelas criadas antes dela existir)
alter table public.leads add column if not exists uf text;
create index if not exists idx_leads_nicho  on public.leads (nicho);
create index if not exists idx_leads_cidade on public.leads (cidade);
create index if not exists idx_leads_uf     on public.leads (uf);
create index if not exists idx_leads_status on public.leads (status);
create index if not exists idx_leads_score  on public.leads (score_oportunidade desc);

-- 3b) Colunas do Instagram em tabelas criadas antes delas existirem
--     (o arquivo sql/adicionar_colunas_instagram.sql faz o mesmo, com mais detalhes)
alter table public.leads add column if not exists instagram text;
alter table public.leads add column if not exists instagram_origem text;
alter table public.leads add column if not exists instagram_sugerido text;
alter table public.leads add column if not exists instagram_rejeitados text[] default '{}';
alter table public.leads add column if not exists instagram_buscado_em timestamptz;
--     (colunas da cascata; o sql/adicionar_colunas_instagram_cascata.sql cria também as regras)
alter table public.leads add column if not exists instagram_status text;
alter table public.leads add column if not exists instagram_confianca integer;
alter table public.leads add column if not exists instagram_tentativas jsonb default '[]'::jsonb;

--     (categoria; o sql/adicionar_coluna_categoria.sql cria também a regra de valores)
alter table public.leads add column if not exists categoria text not null default 'favorito';
alter table public.leads drop constraint if exists leads_categoria_valida;
alter table public.leads
    add constraint leads_categoria_valida check (categoria in ('favorito', 'referencia'));
create index if not exists idx_leads_categoria on public.leads (categoria);

-- 4) Segurança: Row Level Security (RLS) ligado e SEM políticas públicas.
--    Resultado: as chaves públicas (anon / publishable) não conseguem ler
--    nem gravar nada. Só a chave secreta (secret / service_role), usada
--    apenas no seu computador, tem acesso.
alter table public.leads enable row level security;

-- Camada extra: remove permissões dos papéis públicos nesta tabela.
revoke all on public.leads from anon, authenticated;

-- 5) Tabela dos leads vistos nas últimas 48 horas (só place_id + data).
--    O sql/criar_tabela_leads_vistos.sql faz o mesmo, com mais explicações.
create table if not exists public.leads_vistos (
    place_id  text primary key,
    visto_em  timestamptz not null default now()
);
create index if not exists idx_leads_vistos_visto_em on public.leads_vistos (visto_em);
alter table public.leads_vistos enable row level security;
revoke all on public.leads_vistos from anon, authenticated;
grant usage on schema public to service_role;
grant all on table public.leads_vistos to service_role;
