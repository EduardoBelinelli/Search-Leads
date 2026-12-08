-- =====================================================================
-- Adiciona a coluna "uf" (estado) na tabela leads.
-- Cole este arquivo inteiro no SQL Editor do Supabase e clique em "Run".
-- Pode ser executado mais de uma vez sem problemas.
-- =====================================================================

-- 1) A coluna nova
alter table public.leads add column if not exists uf text;

-- 2) Índice para o filtro por estado ficar rápido
create index if not exists idx_leads_uf on public.leads (uf);

-- 3) Leads antigos com a cidade escrita junto da UF (ex: "Curitiba PR" ou
--    "Curitiba - PR"): separa em cidade = "Curitiba" e uf = "PR".
--    Só mexe em quem ainda não tem uf e termina com uma sigla de estado válida.
update public.leads
set uf     = upper(substring(cidade from '\s-?\s*([A-Za-z]{2})$')),
    cidade = btrim(regexp_replace(cidade, '\s*-?\s*[A-Za-z]{2}$', ''))
where uf is null
  and upper(substring(cidade from '\s-?\s*([A-Za-z]{2})$')) in (
      'AC','AL','AP','AM','BA','CE','DF','ES','GO','MA','MT','MS','MG','PA',
      'PB','PR','PE','PI','RJ','RN','RS','RO','RR','SC','SP','SE','TO'
  );

-- 4) Avisa a API do Supabase que a tabela mudou
notify pgrst, 'reload schema';
