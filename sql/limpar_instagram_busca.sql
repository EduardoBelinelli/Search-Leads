-- =====================================================================
-- Limpeza: Instagrams aceitos pela BUSCA (Brave) voltam a ser SUGESTÃO,
-- para você revisar um por um em "Meus leads" -> "🔍 Revisar Instagram".
--
-- Cole este arquivo inteiro no SQL Editor do Supabase e clique em "Run".
-- Só mexe nos de origem 'busca'. Os de origem 'confirmado', 'google' e
-- 'site' NÃO são tocados (os do site têm um botão próprio para refazer).
-- Pode ser executado mais de uma vez sem problemas.
-- =====================================================================

-- 0) Antes de mudar: quantos serão movidos (aparece no resultado)
select count(*) as instagrams_da_busca_que_viram_sugestao
from public.leads
where instagram_origem = 'busca'
  and coalesce(btrim(instagram), '') <> '';

-- 1) Move o @ para a sugestão e recalcula o score sem os +10 do Instagram.
--    (A conta do score é a mesma de src/score.py, sem a parte do Instagram,
--    que agora fica vazio.)
with calculo as (
    select
        id,
        -- telefone só com números, sem zeros à esquerda e sem o 55 do Brasil
        case
            when ltrim(regexp_replace(coalesce(telefone, ''), '\D', '', 'g'), '0') like '55%'
             and length(ltrim(regexp_replace(coalesce(telefone, ''), '\D', '', 'g'), '0')) = 13
            then substr(ltrim(regexp_replace(coalesce(telefone, ''), '\D', '', 'g'), '0'), 3)
            else ltrim(regexp_replace(coalesce(telefone, ''), '\D', '', 'g'), '0')
        end as digitos
    from public.leads
    where instagram_origem = 'busca'
      and coalesce(btrim(instagram), '') <> ''
)
update public.leads as l
set instagram_sugerido = l.instagram,
    instagram          = null,
    instagram_origem   = null,
    instagram_status   = 'sugerido',
    score_oportunidade = least(100,
        -- site
        case
            when coalesce(btrim(l.website), '') = '' then 50
            when lower(l.website) ~ '(instagram\.com|facebook\.com|fb\.com|linktr\.ee|wa\.me|whatsapp\.com|tiktok\.com|linkin\.bio|beacons\.ai|bio\.link)' then 40
            else 0
        end
        -- avaliações
        + case
            when coalesce(l.total_avaliacoes, 0) >= 200 then 25
            when coalesce(l.total_avaliacoes, 0) >= 50 then 20
            when coalesce(l.total_avaliacoes, 0) >= 15 then 12
            when coalesce(l.total_avaliacoes, 0) >= 1 then 5
            else 0
          end
        -- nota no Google
        + case
            when coalesce(l.nota_google, 0) >= 4.5 then 15
            when coalesce(l.nota_google, 0) >= 4.0 then 10
            when coalesce(l.nota_google, 0) >= 3.5 then 5
            else 0
          end
        -- telefone: celular 10, fixo 5
        + case
            when length(c.digitos) = 11 and substr(c.digitos, 3, 1) = '9' then 10
            when coalesce(btrim(l.telefone), '') <> '' then 5
            else 0
          end
    )
from calculo as c
where l.id = c.id;

-- 2) Avisa a API do Supabase que os dados mudaram
notify pgrst, 'reload schema';
