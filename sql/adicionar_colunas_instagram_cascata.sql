-- =====================================================================
-- Cascata do Instagram: colunas novas na tabela leads.
-- Cole este arquivo inteiro no SQL Editor do Supabase e clique em "Run".
-- Pode ser executado mais de uma vez sem problemas (não apaga dados).
-- Rode DEPOIS do sql/adicionar_colunas_instagram.sql.
-- =====================================================================

-- Situação da procura: 'encontrado', 'sugerido', 'nao_encontrado' ou 'pendente'
alter table public.leads add column if not exists instagram_status text;

-- Nota de confiança (0 a 100) do @ que veio da busca na Brave
alter table public.leads add column if not exists instagram_confianca integer;

-- Lista das fontes e consultas tentadas na última rodada, com o resultado
alter table public.leads add column if not exists instagram_tentativas jsonb default '[]'::jsonb;

-- Origens válidas: agora inclui 'busca' (aceita pela nota de confiança alta)
alter table public.leads drop constraint if exists leads_instagram_origem_valida;
alter table public.leads
    add constraint leads_instagram_origem_valida
    check (instagram_origem is null or instagram_origem in ('confirmado', 'google', 'site', 'busca'));

-- Status válidos
alter table public.leads drop constraint if exists leads_instagram_status_valido;
alter table public.leads
    add constraint leads_instagram_status_valido
    check (instagram_status is null or instagram_status in ('encontrado', 'sugerido', 'nao_encontrado', 'pendente'));

-- Confiança sempre entre 0 e 100
alter table public.leads drop constraint if exists leads_instagram_confianca_valida;
alter table public.leads
    add constraint leads_instagram_confianca_valida
    check (instagram_confianca is null or instagram_confianca between 0 and 100);

-- Favoritos que já existiam ganham um status inicial.
-- Os sem Instagram e sem sugestão ficam 'pendente': o botão
-- "🔁 Reprocessar Instagram" passa a cascata completa neles.
update public.leads
set instagram_status = case
        when coalesce(btrim(instagram), '') <> '' then 'encontrado'
        when coalesce(btrim(instagram_sugerido), '') <> '' then 'sugerido'
        else 'pendente'
    end
where instagram_status is null;

-- Índice para o filtro por status ficar rápido
create index if not exists idx_leads_instagram_status on public.leads (instagram_status);

-- Avisa a API do Supabase que a tabela mudou
notify pgrst, 'reload schema';
