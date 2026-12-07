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
    cidade              text,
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
create index if not exists idx_leads_nicho  on public.leads (nicho);
create index if not exists idx_leads_cidade on public.leads (cidade);
create index if not exists idx_leads_status on public.leads (status);
create index if not exists idx_leads_score  on public.leads (score_oportunidade desc);

-- 4) Segurança: Row Level Security (RLS) ligado e SEM políticas públicas.
--    Resultado: as chaves públicas (anon / publishable) não conseguem ler
--    nem gravar nada. Só a chave secreta (secret / service_role), usada
--    apenas no seu computador, tem acesso.
alter table public.leads enable row level security;

-- Camada extra: remove permissões dos papéis públicos nesta tabela.
revoke all on public.leads from anon, authenticated;
