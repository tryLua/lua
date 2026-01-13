import { authClient } from "~/utils/auth-client";
import { Link, useNavigate } from "react-router";
import { useState } from "react";
import Footer from "~/components/footer";
import Navbar from "~/components/navbar";
import { Loader2 } from "lucide-react";

export default function Login() {
  const navigate = useNavigate();
  const [loading, setLoading] = useState(false);

  const handleGoogleLogin = async () => {
    setLoading(true);
    try {
      const urlParams = new URLSearchParams(window.location.search);
      const redirect = urlParams.get("redirect");
      const callbackURL = redirect === "extension" ? "/extension-success" : "/";

      await authClient.signIn.social({
        provider: "google",
        callbackURL,
      });
    } catch (error) {
      console.error("Login failed:", error);
      setLoading(false);
    }
  };

  return (
    <div className="flex min-h-screen flex-col bg-black text-white">
      <Navbar />
      <main className="flex flex-1 items-center justify-center px-6">
        <div className="w-full max-w-sm text-center">
          {/* Logo/Title */}
          <div className="mb-10 flex flex-col items-center justify-center">
            <div className="mt-px flex items-center gap-1 border-neutral-800 px-4 py-2.5">
              <img src="/icon.svg" className="h-11 w-11" alt="" />
              <Link
                to="/"
                className="text-2xl tracking-wide text-white uppercase"
              >
                Lua.
              </Link>
            </div>
            <p className="text-base text-neutral-300">
              Sign in to start building
            </p>
          </div>

          {/* Google Sign-In Button */}
          <button
            onClick={handleGoogleLogin}
            disabled={loading}
            className="group relative flex w-full cursor-pointer items-center justify-center gap-3 border border-neutral-700 bg-white px-6 py-4 text-base font-semibold text-black transition-all hover:bg-gray-100 focus:ring focus:ring-blue-500 focus:ring-offset-2 focus:ring-offset-black focus:outline-none disabled:cursor-not-allowed disabled:opacity-70"
          >
            {loading ? (
              <Loader2 className="h-5 w-5 animate-spin text-black" />
            ) : (
              <svg className="h-5 w-5" viewBox="0 0 24 24">
                <path
                  d="M22.56 12.25c0-.78-.07-1.53-.2-2.25H12v4.26h5.92c-.26 1.37-1.04 2.53-2.21 3.31v2.77h3.57c2.08-1.92 3.28-4.74 3.28-8.09z"
                  fill="#4285F4"
                />
                <path
                  d="M12 23c2.97 0 5.46-.98 7.28-2.66l-3.57-2.77c-.98.66-2.23 1.06-3.71 1.06-2.86 0-5.29-1.93-6.16-4.53H2.18v2.84C3.99 20.53 7.7 23 12 23z"
                  fill="#34A853"
                />
                <path
                  d="M5.84 14.09c-.22-.66-.35-1.36-.35-2.09s.13-1.43.35-2.09V7.07H2.18C1.43 8.55 1 10.22 1 12s.43 3.45 1.18 4.93l2.85-2.22.81-.62z"
                  fill="#FBBC05"
                />
                <path
                  d="M12 5.38c1.62 0 3.06.56 4.21 1.64l3.15-3.15C17.45 2.09 14.97 1 12 1 7.7 1 3.99 3.47 2.18 7.07l3.66 2.84c.87-2.6 3.3-4.53 6.16-4.53z"
                  fill="#EA4335"
                />
              </svg>
            )}
            <span>{loading ? "Signing in..." : "Continue with Google"}</span>
          </button>

          {/* Info Text */}
          <p className="mt-8 mb-8 text-center text-sm text-neutral-500">
            By continuing, you agree to our{" "}
            <a href="#" className="text-neutral-400 underline hover:text-white">
              Terms
            </a>{" "}
            and{" "}
            <a href="#" className="text-neutral-400 underline hover:text-white">
              Privacy Policy
            </a>
          </p>
        </div>
      </main>
      <Footer />
    </div>
  );
}
