-- Provision a dedicated logical-backup role (run once as a database administrator).
-- Invoke with psql variables; never commit credentials:
-- psql "$MIGRATION_DATABASE_URL" -v backup_role=sovereign_backup -v backup_password="$BACKUP_ROLE_PASSWORD" -f backend/app/scripts/provision_backup_role.sql
--
-- BYPASSRLS is required for a complete institution-wide pg_dump when tenant RLS
-- is enabled. This role is NOT a superuser and has no write privileges. Protect
-- its credential as a high-impact read-only credential and rotate it regularly.
\set ON_ERROR_STOP on
\if :{?backup_role}
\else
  \echo 'backup_role psql variable is required'
  \quit 3
\endif
\if :{?backup_password}
\else
  \echo 'backup_password psql variable is required'
  \quit 3
\endif

CREATE ROLE :"backup_role" LOGIN PASSWORD :'backup_password' NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT BYPASSRLS;
GRANT CONNECT ON DATABASE :DBNAME TO :"backup_role";
GRANT USAGE ON SCHEMA public TO :"backup_role";
GRANT SELECT ON ALL TABLES IN SCHEMA public TO :"backup_role";
GRANT SELECT ON ALL SEQUENCES IN SCHEMA public TO :"backup_role";

-- Apply as the object-owning migration role so future objects are covered.
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT SELECT ON TABLES TO :"backup_role";
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT SELECT ON SEQUENCES TO :"backup_role";

\echo 'Dedicated backup role created. Verify membership, attributes and grants before use.'
