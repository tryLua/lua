import { useNavigate } from "react-router";
import { Check } from "lucide-react";
import { cn } from "~/lib/utils";
import { tokens } from "~/styles/tokens";
import { authClient } from "~/utils/auth-client";
import { billingApi } from "~/api/endpoints/billing";
import { logger } from "~/utils/logger";

export default function Pricing() {
  const navigate = useNavigate();
  const { data: session } = authClient.useSession();

  const handleUpgrade = async () => {
    if (!session) {
      navigate("/login?redirectTo=/#pricing");
      return;
    }

    try {
      const { checkout_url } = await billingApi.createProCheckout({
        user_id: session.user.id,
      });
      if (checkout_url) {
        window.location.href = checkout_url;
      }
    } catch (err) {
      logger.error("Failed to create checkout", { error: err });
      // Redirect to billing page as fallback if direct checkout fails
      navigate("/billing");
    }
  };

  const handleFreeStart = () => {
    if (!session) {
      navigate("/login");
    } else {
      navigate("/");
      window.scrollTo({ top: 0, behavior: "smooth" });
    }
  };

  return (
    <section className={cn("w-full px-4 py-20 pb-24")}>
      <div className="mx-auto max-w-5xl">
        <div className="mb-10 flex flex-col items-center text-center">
          <h2
            className={cn(
              "font-serif text-4xl font-normal italic md:text-5xl",
              tokens.colors.text.primary,
            )}
          >
            Pricing
          </h2>
          <p
            className={cn(
              "text-bawse mt-4 max-w-md font-light",
              tokens.colors.text.secondary,
            )}
          >
            Upgrade to premium for advanced features. <br /> Top up credits as
            needed.
          </p>
        </div>

        <div className="grid gap-6 md:grid-cols-2 md:items-start md:gap-4">
          {/* Premium Card */}
          <div
            className={cn(
              "relative flex flex-col border p-6 md:order-2",
              tokens.colors.border.subtle,
              tokens.colors.background.surface,
            )}
          >
            <div
              className={cn(
                "absolute -top-3 left-1/2 -translate-x-1/2 overflow-hidden border px-6 py-2 text-[10px] font-medium tracking-widest uppercase shadow-sm",
                tokens.colors.border.subtle,
                tokens.colors.background.input,
                tokens.colors.text.primary,
              )}
            >
              Recommended
            </div>
            <div className="mb-6">
              <h3
                className={cn(
                  "text-base font-medium",
                  tokens.colors.text.primary,
                )}
              >
                Premium
              </h3>
              <div className="mt-2 flex items-baseline gap-1">
                <span
                  className={cn(
                    "text-4xl font-light",
                    tokens.colors.text.primary,
                  )}
                >
                  $40
                </span>
                <span className={cn("text-sm", tokens.colors.text.tertiary)}>
                  /month
                </span>
              </div>
              <p
                className={cn(
                  "mt-3 text-xs leading-relaxed",
                  tokens.colors.text.secondary,
                )}
              >
                Additional credits can be purchased only after upgrading.
              </p>
            </div>

            <ul className="mb-6 flex-1 space-y-3">
              {[
                "50 credits per month",
                "Premium AI model",
                "Private projects",
                "Code export",
                "Unlimited projects",
                "Priority support",
                "Buy more credits",
              ].map((item) => (
                <li
                  key={item}
                  className={cn(
                    "flex items-start gap-2 text-xs",
                    tokens.colors.text.secondary,
                  )}
                >
                  <Check className="mt-0.5 h-3.5 w-3.5 shrink-0 text-blue-500" />
                  <span>{item}</span>
                </li>
              ))}
            </ul>

            <button
              onClick={handleUpgrade}
              className="w-full cursor-pointer bg-blue-600 px-4 py-3 text-xs font-medium tracking-wider text-white uppercase transition-all hover:bg-blue-700"
            >
              Upgrade Now
            </button>
          </div>

          {/* Free Card */}
          <div
            className={cn(
              "flex flex-col border p-6 md:order-1",
              tokens.colors.border.subtle,
            )}
          >
            <div className="mb-6">
              <h3
                className={cn(
                  "text-base font-medium",
                  tokens.colors.text.primary,
                )}
              >
                Free
              </h3>
              <div className="mt-2 flex items-baseline gap-1">
                <span
                  className={cn(
                    "text-4xl font-light",
                    tokens.colors.text.primary,
                  )}
                >
                  $0
                </span>
                <span className={cn("text-sm", tokens.colors.text.tertiary)}>
                  /month
                </span>
              </div>
              <p
                className={cn(
                  "mt-3 text-xs leading-relaxed",
                  tokens.colors.text.secondary,
                )}
              >
                2 credits per week. Public projects only.
              </p>
            </div>

            <ul className="mb-6 flex-1 space-y-3">
              {[
                "2 credits per week",
                "Basic AI model",
                "1 project",
                "Community support",
              ].map((item) => (
                <li
                  key={item}
                  className={cn(
                    "flex items-start gap-2 text-xs",
                    tokens.colors.text.secondary,
                  )}
                >
                  <Check
                    className={cn(
                      "mt-0.5 h-3.5 w-3.5 shrink-0",
                      tokens.colors.text.tertiary,
                    )}
                  />
                  <span>{item}</span>
                </li>
              ))}
            </ul>

            <button
              onClick={handleFreeStart}
              className={cn(
                "w-full cursor-pointer border px-4 py-3 text-xs font-medium tracking-wider uppercase transition-all",
                tokens.colors.border.subtle,
                tokens.colors.text.primary,
                "hover:bg-neutral-900",
              )}
            >
              Get Started
            </button>
          </div>
        </div>
      </div>
    </section>
  );
}
