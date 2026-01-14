import {
  isRouteErrorResponse,
  Links,
  Meta,
  Outlet,
  Scripts,
  ScrollRestoration,
  useLocation,
} from "react-router";
import { useEffect } from "react";

import type { Route } from "./+types/root";
import "./app.css";
import { ToastProvider, Toaster } from "~/components/ui/toast";
import NotFound from "./routes/not-found";
import { identifyUser, trackPageView } from "~/lib/posthog";
import { authClient } from "~/utils/auth-client";

export const links: Route.LinksFunction = () => [
  { rel: "preconnect", href: "https://fonts.googleapis.com" },
  {
    rel: "preconnect",
    href: "https://fonts.gstatic.com",
    crossOrigin: "anonymous",
  },
  {
    rel: "stylesheet",
    href: "https://fonts.googleapis.com/css2?family=Instrument+Serif:ital@0;1&family=Inter:ital,opsz,wght@0,14..32,100..900;1,14..32,100..900&display=swap",
  },
];

export function Layout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <head>
        <meta charSet="utf-8" />
        <meta name="viewport" content="width=device-width, initial-scale=1" />
        <Meta />
        <Links />
      </head>
      <body>
        <ToastProvider>
          {children}
          <Toaster />
        </ToastProvider>
        <ScrollRestoration />
        <Scripts />
      </body>
    </html>
  );
}

export default function App() {
  const location = useLocation();
  const { data: session } = authClient.useSession();
  const userId = session?.user?.id;

  // Identify user when session is available
  useEffect(() => {
    if (userId) {
      identifyUser(userId, {
        email: session?.user?.email,
        name: session?.user?.name,
        // Add any other user properties you want to track
      });
    }
  }, [userId]);

  // Track page views with PostHog
  useEffect(() => {
    trackPageView({
      path: location.pathname,
      // You can add custom properties here
      logged_in: !!userId,
    });
  }, [location.pathname, userId]);

  return <Outlet />;
}

export function ErrorBoundary({ error }: Route.ErrorBoundaryProps) {
  if (isRouteErrorResponse(error) && error.status === 404) {
    return <NotFound />;
  }

  let message = "Oops!";
  let details = "An unexpected error occurred.";
  let stack: string | undefined;

  if (isRouteErrorResponse(error)) {
    message = "Error";
    details = error.statusText || details;
  } else if (import.meta.env.DEV && error && error instanceof Error) {
    details = error.message;
    stack = error.stack;
  }

  return (
    <main className="flex min-h-screen flex-col items-center justify-center bg-black px-6 text-center text-white">
      <div className="mb-6 rounded-full border border-red-500/20 bg-red-500/5 px-4 py-1 text-[10px] font-medium tracking-[0.2em] text-red-400 uppercase">
        System Error
      </div>
      <h1 className="mb-4 text-4xl font-light tracking-tight">{message}</h1>
      <p className="mb-12 max-w-md text-sm leading-relaxed font-light text-neutral-500">
        {details}
      </p>
      <a
        href="/"
        className="rounded-full border border-white/10 bg-white/5 px-8 py-3 text-xs font-medium tracking-widest transition-all hover:bg-white/10"
      >
        RETURN HOME
      </a>
      {stack && (
        <pre className="mt-12 max-w-2xl overflow-x-auto rounded border border-white/5 bg-white/5 p-4 text-left text-[10px] text-neutral-500">
          <code>{stack}</code>
        </pre>
      )}
    </main>
  );
}
