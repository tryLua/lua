import { useEffect } from "react";
import { authClient } from "~/utils/auth-client";
import { useNavigate } from "react-router";

export default function ExtensionSuccess() {
    const { data: session, isPending } = authClient.useSession();
    const navigate = useNavigate();

    useEffect(() => {
        console.log("Extension success page - session data:", session);

        // If session is loaded and user is NOT authenticated, redirect to login
        if (!isPending && !session?.user) {
            console.log("No valid session found, redirecting to login");
            navigate("/login?redirect=extension");
            return;
        }

        // Store user data in localStorage when session is available
        if (session?.user) {
            console.log("Storing user data in localStorage:", session.user);
            localStorage.setItem('luna_user_id', session.user.id);
            localStorage.setItem('luna_user_name', session.user.name || '');
            localStorage.setItem('luna_user_email', session.user.email || '');
            localStorage.setItem('luna_auth_timestamp', Date.now().toString());

            // Also send postMessage as backup
            window.postMessage({
                type: 'EXTENSION_USER_DATA',
                user: {
                    name: session.user.name,
                    email: session.user.email,
                    id: session.user.id
                }
            }, '*');
        }
    }, [session, isPending, navigate]);

    return (
        <div className="flex min-h-screen flex-col items-center justify-center bg-black text-white">
            {/* Hidden element for extension to scrape */}
            {session?.user && (
                <div
                    id="user-data"
                    data-name={session.user.name}
                    data-email={session.user.email}
                    className="hidden"
                />
            )}

            <div className="rounded-2xl border border-white/10 bg-white/5 p-8 text-center backdrop-blur-lg">
                <div className="mb-4 flex justify-center">
                    <div className="rounded-full bg-green-500/20 p-3">
                        <svg
                            className="h-8 w-8 text-green-500"
                            fill="none"
                            stroke="currentColor"
                            viewBox="0 0 24 24"
                        >
                            <path
                                strokeLinecap="round"
                                strokeLinejoin="round"
                                strokeWidth={2}
                                d="M5 13l4 4L19 7"
                            />
                        </svg>
                    </div>
                </div>
                <h1 className="mb-2 text-2xl font-bold">Login Successful</h1>
                <p className="mb-6 text-white/60">
                    You have successfully logged in to Lua.
                    <br />
                    You can now close this tab and return to the extension.
                </p>
                <button
                    onClick={() => {
                        window.close();
                        // If window.close() is blocked, it won't throw but won't work.
                        // We can't easily detect if it worked, so we just provide a fallback UI hint.
                        const btn = document.getElementById("close-btn");
                        if (btn) btn.innerText = "Please close manually";
                    }}
                    id="close-btn"
                    className="rounded-full bg-white px-6 py-2 text-sm font-medium text-black transition-colors hover:bg-gray-200"
                >
                    Close Tab
                </button>
                <p className="mt-4 text-xs text-white/40">
                    If the button doesn't work, please close this tab manually.
                </p>
            </div>
        </div>
    );
}
