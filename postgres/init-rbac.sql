-- PostgreSQL RBAC infrastructure for Phase 25.
--
-- PURPOSE: Creates the custom_access_token_hook function that GoTrue invokes
-- before every JWT issuance. The hook reads public.user_roles and injects
-- the user's role into app_metadata.user_role in the JWT claims.
--
-- ORDER: This script is mounted as 30-init-rbac.sql and runs AFTER:
--   10-init-databases.sql  (creates app_db)
--   20-init-gotrue-roles.sql  (creates supabase_auth_admin role)
--
-- NOTE: public.user_roles table is created via Alembic migration 0003.
-- This script only creates the function + grants (infrastructure, not schema).
-- Run Alembic AFTER GoTrue starts to avoid FK resolution failure on auth.users.
--
-- IDEMPOTENT: CREATE OR REPLACE makes this safe to re-run on container restart.

-- Ensure supabase_auth_admin has USAGE on public schema
-- (GoTrue migrations already grant this, but explicit for clarity)
GRANT USAGE ON SCHEMA public TO supabase_auth_admin;

-- Custom access token hook: injects user role into JWT app_metadata
-- SECURITY DEFINER: runs with the privileges of the function owner (postgres_admin)
-- STABLE: does not modify data (safe for read-only replica queries)
CREATE OR REPLACE FUNCTION public.custom_access_token_hook(event jsonb)
RETURNS jsonb
LANGUAGE plpgsql
STABLE
SECURITY DEFINER
AS $$
DECLARE
    claims  jsonb;
    v_role  text;
BEGIN
    claims := event->'claims';

    SELECT role INTO v_role
    FROM public.user_roles
    WHERE user_id = (event->>'user_id')::uuid;

    IF FOUND THEN
        -- Inject actual role from user_roles table
        claims := jsonb_set(claims, '{app_metadata,user_role}', to_jsonb(v_role));
    ELSE
        -- Default to 'agent' for users with no explicit role assignment
        claims := jsonb_set(claims, '{app_metadata,user_role}', '"agent"');
    END IF;

    RETURN jsonb_set(event, '{claims}', claims);
END;
$$;

-- Grant execute on hook to supabase_auth_admin (CRITICAL — hook silently skips without this)
GRANT EXECUTE ON FUNCTION public.custom_access_token_hook TO supabase_auth_admin;

-- Revoke execute from other roles (security: only GoTrue should call the hook)
REVOKE EXECUTE ON FUNCTION public.custom_access_token_hook FROM authenticated, anon, public;

-- Grant full access to user_roles table to supabase_auth_admin (hook needs SELECT)
GRANT ALL ON TABLE public.user_roles TO supabase_auth_admin;

-- Revoke access from other roles (user_roles is internal RBAC data)
REVOKE ALL ON TABLE public.user_roles FROM authenticated, anon, public;
