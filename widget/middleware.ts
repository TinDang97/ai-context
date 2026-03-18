import { createServerClient } from "@supabase/ssr";
import { NextResponse, type NextRequest } from "next/server";

export async function middleware(request: NextRequest) {
  let response = NextResponse.next({ request });

  const supabaseUrl = process.env.NEXT_PUBLIC_SUPABASE_URL;
  const supabaseAnonKey = process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY;

  // Skip auth check if Supabase is not configured (backward compatible with
  // existing deployments that do not have Supabase env vars set).
  if (!supabaseUrl || !supabaseAnonKey) {
    return response;
  }

  const supabase = createServerClient(supabaseUrl, supabaseAnonKey, {
    cookies: {
      getAll() {
        return request.cookies.getAll();
      },
      setAll(cookiesToSet) {
        cookiesToSet.forEach(({ name, value }) =>
          request.cookies.set(name, value)
        );
        response = NextResponse.next({ request });
        cookiesToSet.forEach(({ name, value, options }) =>
          response.cookies.set(name, value, options)
        );
      },
    },
  });

  // CRITICAL: getUser() NOT getSession()
  // getSession() reads from cookie without server-side validation —
  // a forged or expired token passes the check.
  // getUser() calls GoTrue /auth/v1/user for server-side token validation.
  const {
    data: { user },
  } = await supabase.auth.getUser();

  const pathname = request.nextUrl.pathname;

  // Protected routes: /dashboard/* and /manager/*
  const isProtected =
    pathname.startsWith("/dashboard") || pathname.startsWith("/manager");

  // Manager-only routes: /dashboard/manager/* (RBAC-05)
  const isManagerRoute = pathname.startsWith("/dashboard/manager");

  // Public auth routes: /login, /signup, /forgot-password, /auth/*, /mfa/*
  const isAuthRoute =
    pathname.startsWith("/login") ||
    pathname.startsWith("/signup") ||
    pathname.startsWith("/forgot-password") ||
    pathname.startsWith("/auth/") ||
    pathname.startsWith("/mfa/");

  // RBAC-04: Redirect unauthenticated users away from protected routes to login
  if (!user && isProtected) {
    const loginUrl = new URL("/login", request.url);
    loginUrl.searchParams.set("next", pathname);
    return NextResponse.redirect(loginUrl);
  }

  // RBAC-05: Restrict /dashboard/manager/* to manager/admin roles only
  // user.app_metadata.user_role is populated by the custom_access_token_hook (Phase 25, Plan 01).
  // getUser() fetches the full user object from GoTrue, so app_metadata is always current.
  if (user && isManagerRoute) {
    const userRole = (user.app_metadata?.user_role as string) ?? "agent";
    if (!["manager", "admin"].includes(userRole)) {
      return NextResponse.redirect(new URL("/dashboard", request.url));
    }
  }

  // Redirect authenticated users away from auth routes to dashboard
  // Prevents showing login page to already-authenticated users
  if (user && isAuthRoute) {
    return NextResponse.redirect(new URL("/dashboard", request.url));
  }

  return response;
}

export const config = {
  matcher: [
    // Match all routes except static files, images, and favicon
    // This avoids unnecessary auth checks for static assets
    "/((?!_next/static|_next/image|favicon\\.ico|.*\\.(?:svg|png|jpg|jpeg|gif|webp)$).*)",
  ],
};
