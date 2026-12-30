-- Manual psql only. Obtain database owner approval before running.
\set ON_ERROR_STOP on
SELECT current_database(), current_user, inet_server_addr();
\prompt 'Type APPROVE to register AccessTwin Demo Tech in accesstwin: ' answer
SELECT :'answer' = 'APPROVE' AS approved \gset
\if :approved
BEGIN;
SET LOCAL lock_timeout = '3s';
SET LOCAL statement_timeout = '10s';
DO $onboard$
BEGIN
    IF current_database() <> 'accesstwin'
       OR session_user <> 'accesstwin_app' OR current_user <> 'accesstwin_app'
       OR current_setting('is_superuser') <> 'off' THEN
        RAISE EXCEPTION 'Wrong database or application account';
    END IF;

    INSERT INTO public.organizations (slug, keycloak_realm, name)
    VALUES ('accesstwin-demo-tech', 'accesstwin-demo-tech', 'AccessTwin Demo Tech')
    ON CONFLICT DO NOTHING;

    PERFORM 1 FROM public.organizations
    WHERE slug = 'accesstwin-demo-tech'
      AND keycloak_realm = 'accesstwin-demo-tech'
      AND name = 'AccessTwin Demo Tech'
    FOR UPDATE;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'Conflicting organization mapping. Review manually.';
    END IF;
END;
$onboard$;
COMMIT;
\else
\echo No approval. No changes made.
\endif
