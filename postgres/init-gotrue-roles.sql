-- PostgreSQL role pre-flight for GoTrue (supabase/auth).
--
-- PURPOSE: GoTrue migration SQL files hardcode "postgres" role names and require
-- specific supporting roles (supabase_auth_admin, authenticator, anon, authenticated,
-- service_role). This script creates all required roles idempotently before GoTrue
-- starts for the first time.
--
-- ORDER: This script is mounted as 20-init-gotrue-roles.sql and runs AFTER
-- 10-init-databases.sql (which creates app_db). The numeric prefix enforces order.
--
-- PASSWORDS: Replace the ${...} placeholders with actual passwords before running.
-- These are also configured as environment variables in docker-compose.yml:
--   AUTH_DB_PASSWORD          → password for supabase_auth_admin
--   POSTGRES_ROLE_PASSWORD    → password for postgres superuser alias
--   AUTHENTICATOR_PASSWORD    → password for authenticator role
--
-- NOTE: pgjwt extension is NOT required. GoTrue signs JWTs in Go using
-- GOTRUE_JWT_SECRET. The pgjwt extension is only needed for PostgREST's
-- auth.jwt() function — PostgREST is not deployed in this stack.

-- postgres superuser alias (GoTrue migration files hardcode "postgres" role)
-- Our container uses POSTGRES_USER=postgres_admin; this creates a non-conflicting alias.
DO $$
BEGIN
  IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'postgres') THEN
    CREATE ROLE postgres SUPERUSER LOGIN PASSWORD 'CHANGEME_POSTGRES_ROLE_PASSWORD';
  END IF;
END
$$;

-- supabase_auth_admin: owns auth schema, runs GoTrue migrations
DO $$
BEGIN
  IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'supabase_auth_admin') THEN
    CREATE ROLE supabase_auth_admin NOINHERIT CREATEROLE LOGIN PASSWORD 'CHANGEME_AUTH_DB_PASSWORD';
  END IF;
END
$$;

-- authenticator: connection pooler role (PostgREST pattern; required by GoTrue internals)
DO $$
BEGIN
  IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'authenticator') THEN
    CREATE ROLE authenticator NOINHERIT LOGIN PASSWORD 'CHANGEME_AUTHENTICATOR_PASSWORD';
  END IF;
END
$$;

-- anon: unauthenticated requests role
DO $$
BEGIN
  IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'anon') THEN
    CREATE ROLE anon NOLOGIN NOINHERIT;
  END IF;
END
$$;

-- authenticated: logged-in user requests role
DO $$
BEGIN
  IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'authenticated') THEN
    CREATE ROLE authenticated NOLOGIN NOINHERIT;
  END IF;
END
$$;

-- service_role: full-access service key role (bypasses RLS)
DO $$
BEGIN
  IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'service_role') THEN
    CREATE ROLE service_role NOLOGIN NOINHERIT BYPASSRLS;
  END IF;
END
$$;

-- Grant role memberships
-- authenticator must be able to SET ROLE to anon or authenticated
GRANT anon, authenticated TO authenticator;

-- postgres_admin (our superuser) needs supabase_auth_admin membership to manage auth schema
GRANT supabase_auth_admin TO postgres_admin;

-- supabase_auth_admin needs full access to app_db to create auth schema and tables
GRANT ALL ON DATABASE app_db TO supabase_auth_admin;
