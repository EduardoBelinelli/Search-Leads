-- =====================================================================
-- Adiciona a coluna "categoria" na tabela leads.
--   'favorito'   = lead para vender (aparece em Meus leads)
--   'referencia' = negócio com site/Instagram bonito, guardado como
--                  inspiração (aparece em Referências)
--
-- Os registros que já existem ficam como 'favorito'.
-- Cole este arquivo inteiro no SQL Editor do Supabase e clique em "Run".
-- Pode ser executado mais de uma vez sem problemas (não apaga dados).
-- =====================================================================

-- 1) A coluna nova (os leads atuais recebem 'favorito' automaticamente)
alter table public.leads
    add column if not exists categoria text not null default 'favorito';

-- 2) Por segurança, garante 'favorito' em qualquer valor vazio
update public.leads set categoria = 'favorito' where categoria is null or categoria = '';

-- 3) Regra: só aceita 'favorito' ou 'referencia'
alter table public.leads drop constraint if exists leads_categoria_valida;
alter table public.leads
    add constraint leads_categoria_valida check (categoria in ('favorito', 'referencia'));

-- 4) Índice para separar favoritos e referências rapidamente
create index if not exists idx_leads_categoria on public.leads (categoria);

-- 5) Avisa a API do Supabase que a tabela mudou
notify pgrst, 'reload schema';
