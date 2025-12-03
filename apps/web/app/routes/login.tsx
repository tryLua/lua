import { authClient } from "~/utils/auth-client";
import { useNavigate } from "react-router";

export default function Login() {
    const navigate = useNavigate();

    const handleGoogleLogin = async () => {
        await authClient.signIn.social({
            provider: "google",
            callbackURL: "/",
        });
    };

    return (
        <div className="relative flex min-h-screen items-center justify-center overflow-hidden bg-black">
            {/* Background Image with Dark Overlay */}
            <div className="absolute inset-0">
                <img
                    src="/hero.png"
                    alt="Background"
                    className="h-full w-full object-cover opacity-30"
                />
                <div className="absolute inset-0 bg-gradient-to-br from-black via-black/95 to-black/90" />
            </div>

            {/* Back Button */}
            <button
                onClick={() => navigate("/")}
                className="absolute left-8 top-8 z-10 text-white/60 transition-colors hover:text-white"
            >
                <svg
                    className="h-6 w-6"
                    fill="none"
                    stroke="currentColor"
                    viewBox="0 0 24 24"
                >
                    <path
                        strokeLinecap="round"
                        strokeLinejoin="round"
                        strokeWidth={2}
                        d="M10 19l-7-7m0 0l7-7m-7 7h18"
                    />
                </svg>
            </button>

            {/* Login Card with Glassmorphism */}
            <div className="relative z-10 w-full max-w-md px-6">
                <div className="rounded-3xl border border-white/10 bg-black/40 p-10 shadow-2xl backdrop-blur-xl">
                    {/* Logo/Title */}
                    <div className="mb-8 text-center">
                        <h1 className="font-serif text-4xl font-medium text-white">
                            Lua
                        </h1>
                        <p className="mt-3 text-base text-white/60">
                            Sign in to start building
                        </p>
                    </div>

                    {/* Google Sign-In Button */}
                    <button
                        onClick={handleGoogleLogin}
                        className="group relative flex w-full items-center justify-center gap-3 rounded-full border border-white/20 bg-white px-6 py-4 text-base font-semibold text-black transition-all hover:border-white/30 hover:bg-white/95 hover:shadow-lg hover:shadow-white/20 focus:outline-none focus:ring-2 focus:ring-white/30 focus:ring-offset-2 focus:ring-offset-black"
                    >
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
                        <span>Continue with Google</span>
                    </button>

                    {/* Divider */}
                    <div className="my-8 flex items-center">
                        <div className="flex-1 border-t border-white/10"></div>
                        <span className="px-4 text-sm text-white/40">or</span>
                        <div className="flex-1 border-t border-white/10"></div>
                    </div>

                    {/* Info Text */}
                    <p className="text-center text-sm text-white/50">
                        By continuing, you agree to our{" "}
                        <a href="#" className="text-white/70 underline hover:text-white">
                            Terms
                        </a>{" "}
                        and{" "}
                        <a href="#" className="text-white/70 underline hover:text-white">
                            Privacy Policy
                        </a>
                    </p>
                </div>

                {/* Bottom Text */}
                <p className="mt-6 text-center text-sm text-white/40">
                    New to Lua?{" "}
                    <button
                        onClick={() => navigate("/")}
                        className="text-white/70 underline hover:text-white"
                    >
                        Learn more
                    </button>
                </p>
            </div>
        </div>
    );
}
