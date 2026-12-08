-- =====================================================================
-- Adiciona as colunas do Instagram na tabela leads.
-- Cole este arquivo inteiro no SQL Editor do Supabase e clique em "Run".
-- Pode ser executado mais de uma vez sem problemas (não apaga dados).
-- =====================================================================

-- O @usuario aceito, sem o "@" (ex: barbeariadojoao)
alter table public.leads add column if not exists instagram text;

-- De onde veio o Instagram aceito: 'confirmado', 'google', 'site' ou 'busca'
alter table public.leads add column if not exists instagram_origem text;

-- Sugestão da busca automática (Brave), esperando você confirmar
alter table public.leads add column if not exists instagram_sugerido text;

-- Lista de @ que você rejeitou ou removeu para esse lead (nunca voltam)
alter table public.leads add column if not exists instagram_rejeitados text[] default '{}';

-- Quando a busca automática foi feita pela última vez
alter table public.leads add column if not exists instagram_buscado_em timestamptz;

-- Só aceita as origens válidas (ou vazio)
do $$
begin
    alter table public.leads
        add constraint leads_instagram_origem_valida
        check (instagram_origem is null or instagram_origem in ('confirmado', 'google', 'site', 'busca'));
exception
    when duplicate_object then null;  -- já existia: tudo certo
end;
$$;

-- Avisa a API do Supabase que a tabela mudou
notify pgrst, 'reload schema';
