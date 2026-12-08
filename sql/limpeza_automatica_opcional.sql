-- =====================================================================
-- OPCIONAL: limpeza automática da tabela leads_vistos a cada hora,
-- feita pelo próprio Supabase (mesmo com o programa fechado).
--
-- Você NÃO precisa disto: o programa já apaga os registros com mais de
-- 48 horas no começo de cada busca. Isto só deixa a tabela sempre
-- enxuta, mesmo nos dias em que você não faz buscas.
--
-- ANTES de rodar: ative a extensão pg_cron no Supabase:
--   Database -> Extensions -> procure "pg_cron" -> ligue a chave (Enable).
--
-- Depois cole este arquivo inteiro no SQL Editor e clique em "Run".
-- Pode ser executado mais de uma vez (a tarefa é recriada, não duplicada).
--
-- Se mudar as 48 horas no programa (HORAS_LEADS_VISTOS em
-- src/database.py), mude também o '48 hours' abaixo.
-- =====================================================================

-- 1) Remove a tarefa antiga com o mesmo nome, se existir (evita duplicar)
select cron.unschedule(jobid)
from cron.job
where jobname = 'limpar_leads_vistos';

-- 2) Agenda a limpeza: minuto 0 de toda hora ('0 * * * *')
select cron.schedule(
    'limpar_leads_vistos',
    '0 * * * *',
    $$ delete from public.leads_vistos where visto_em < now() - interval '48 hours' $$
);

-- =====================================================================
-- Para conferir se está agendada:
--   select jobid, jobname, schedule, active from cron.job;
--
-- Para ver as últimas execuções:
--   select status, start_time, return_message
--   from cron.job_run_details order by start_time desc limit 10;
--
-- Para DESLIGAR a limpeza automática:
--   select cron.unschedule('limpar_leads_vistos');
-- =====================================================================
