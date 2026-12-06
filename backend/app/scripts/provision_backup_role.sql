-- Provision a dedicated logical-backup role (run once as a database administrator).
-- Supply secrets through the operator environment, never command-line arguments:
-- BACKUP_ROLE_NAME=sovereign_backup BACKUP_ROLE_PASSWORD=... DB_OBJECT_OWNER=sovereign_owner psql "$MIGRATION_DATABASE_URL" -f backend/app/scripts/provision_backup_role.sql
-- BYPASSRLS is required for complete institution-wide pg_dump when tenant RLS is enabled.
-- This role is NOT a superuser and has no write privileges; it can read all tenant data.
\set ON_ERROR_STOP on
\getenv backup_role BACKUP_ROLE_NAME
\getenv backup_password BACKUP_ROLE_PASSWORD
\getenv object_owner DB_OBJECT_OWNER
\if :{?backup_role}
\else
  \echo 'BACKUP_ROLE_NAME environment variable is required'
  \quit 3
\endif
\if :{?backup_password}
\else
  \echo 'BACKUP_ROLE_PASSWORD environment variable is required'
  \quit 3
\endif
\if :{?object_owner}
\else
  \echo 'DB_OBJECT_OWNER environment variable is required'
  \quit 3
\endif

CREATE ROLE :"backup_role" LOGIN PASSWORD :'backup_password' NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT BYPASSRLS;
GRANT CONNECT ON DATABASE :"DBNAME" TO :"backup_role";
GRANT USAGE ON SCHEMA public TO :"backup_role";
GRANT SELECT ON ALL TABLES IN SCHEMA public TO :"backup_role";
GRANT SELECT ON ALL SEQUENCES IN SCHEMA public TO :"backup_role";
ALTER DEFAULT PRIVILEGES FOR ROLE :"object_owner" IN SCHEMA public GRANT SELECT ON TABLES TO :"backup_role";
ALTER DEFAULT PRIVILEGES FOR ROLE :"object_owner" IN SCHEMA public GRANT SELECT ON SEQUENCES TO :"backup_role";
\echo 'Dedicated backup role created. Verify role attributes and grants before use.'
