-- =====================================================================
-- Tabela "leads_vistos": lembra quais leads apareceram nos resultados
-- das buscas, para não mostrá-los de novo por 48 horas.
--
-- Guarda SÓ o place_id (ID do Google) e quando ele foi visto. Nenhum
-- outro dado do lead (nome, telefone etc.) fica salvo aqui.
--
-- Cole este arquivo inteiro no SQL Editor do Supabase e clique em "Run".
-- Pode ser executado mais de uma vez sem problemas (não apaga dados).
-- =====================================================================

-- 1) A tabela
create table if not exists public.leads_vistos (
    place_id  text primary key,                   -- ID único do Google Places
    visto_em  timestamptz not null default now()  -- última vez que apareceu numa busca
);

-- 2) Índice para a limpeza (apagar os com mais de 48 horas) ser rápida
create index if not exists idx_leads_vistos_visto_em on public.leads_vistos (visto_em);

-- 3) Segurança: RLS ligado e SEM políticas públicas.
--    As chaves públicas (anon / publishable) não leem nem gravam nada.
--    Só a chave secreta (service_role), usada no seu computador, tem acesso.
alter table public.leads_vistos enable row level security;
revoke all on public.leads_vistos from anon, authenticated;

-- 4) Permissões da chave secreta (service_role)
grant usage on schema public to service_role;
grant all on table public.leads_vistos to service_role;

-- 5) Avisa a API do Supabase que existe uma tabela nova
notify pgrst, 'reload schema';
