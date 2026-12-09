-- Removal (not a value correction): FMDQ NIBOR rates (fmdq_nibor_on,
-- fmdq_nibor_1m, fmdq_nibor_3m, fmdq_nibor_6m) must stop being redistributed
-- by this project -- audit #92.
--
-- Verified live on 2026-12-07 directly against FMDQ Group's own site
-- (fmdqgroup.com, Nigeria's debt/FX exchange and NIBOR's benchmark
-- administrator):
--   https://fmdqgroup.com/exchange/market-data/  -- "Data Redistribution"
--     table lists "The Nigerian Inter-Bank Offered Rate (\"NIBOR\")" as
--     available "for redistribution upon obtaining a licence from FMDQ
--     Exchange." No licence has been obtained by this project.
--   https://fmdqgroup.com/terms-of-use/  -- site content generally "may not
--     be copied, reproduced, transmitted, displayed, performed, distributed
--     ... without the prior written consent of FMDQ Group ... except [fair
--     use]."
--
-- This project's public dashboard + Open API republish every observation it
-- stores (that's the product), so storing FMDQ's licensed NIBOR data at all
-- means redistributing it without the required licence. The fix is to stop
-- collecting it (done in code: collectors/runner.py no longer registers
-- FMDQNIBORConnector, main.py no longer registers the 4 indicators) AND to
-- remove what's already stored and already being served out to anyone who
-- queries observations/observation_vintages directly with the public anon
-- key, licence or not.
--
-- This intentionally DELETEs from observation_vintages, which is normally
-- append-only/never-deleted (see setup.sql LOCKDOWN) -- that rule protects
-- the audit trail for VALUE corrections. This isn't a value correction: the
-- data must not be redistributed at all, so the trail itself has to go too.
-- If FMDQ licensing is ever obtained, the connector can simply be
-- re-registered and will re-collect going forward; nothing here needs to be
-- "undone" for that.
--
-- NOT APPLIED by living in the repo. Per CLAUDE.md Hard Rule #1, run this
-- yourself in the Supabase SQL Editor after review.
--
-- Pre-flight (read-only): confirm the row counts this script expects to
-- remove, so nothing unexpected happens:
--   SELECT indicator_id, count(*) FROM observations
--    WHERE indicator_id LIKE 'fmdq_nibor_%' GROUP BY indicator_id;
--   -- expect 4 rows, ~1052 each (verified live 2026-12-07)
--   SELECT indicator_id, count(*) FROM observation_vintages
--    WHERE indicator_id LIKE 'fmdq_nibor_%' GROUP BY indicator_id;
--   -- expect 4 rows, ~1080 each

BEGIN;

DELETE FROM observation_vintages WHERE indicator_id LIKE 'fmdq_nibor_%';
DELETE FROM observations WHERE indicator_id LIKE 'fmdq_nibor_%';
DELETE FROM indicators WHERE id LIKE 'fmdq_nibor_%';

-- Review the row counts in the transaction output before COMMIT (should
-- roughly match the pre-flight counts above). Anything wildly different
-- (e.g. 0 rows, meaning the ids changed) -- ROLLBACK and recheck.
COMMIT;

-- Post-apply verification:
--   SELECT * FROM indicators WHERE id LIKE 'fmdq_nibor_%';
--   -- expect 0 rows
--   SELECT count(*) FROM observations WHERE indicator_id LIKE 'fmdq_nibor_%';
--   -- expect 0
