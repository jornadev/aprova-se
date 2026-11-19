-- Reset entre rodadas: remove o que o JMeter criou (content = 'jmeter')
-- e mantém a massa do seed.py (content = 'seed').
--
-- Uso (da VM do JMeter):
--   PGPASSWORD=... psql -h <host-do-banco> -U <usuario> -d postgres -f reset.sql

\echo 'Antes:'
SELECT content, count(*) AS sessoes FROM study_sessions GROUP BY content ORDER BY content;

BEGIN;
DELETE FROM revisions
 WHERE study_session_id IN (SELECT id FROM study_sessions WHERE content = 'jmeter');
DELETE FROM study_sessions WHERE content = 'jmeter';
COMMIT;

-- Recolhe as linhas mortas e atualiza as estatísticas, para cada rodada começar igual
VACUUM ANALYZE study_sessions;
VACUUM ANALYZE revisions;

\echo 'Depois (esperado com a massa padrão: 12500 sessões seed e 62500 revisões):'
SELECT content, count(*) AS sessoes FROM study_sessions GROUP BY content ORDER BY content;
SELECT count(*) AS revisoes FROM revisions;
