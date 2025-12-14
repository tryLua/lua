import { Check } from "lucide-react";
import { cn } from "~/lib/utils";
import { tokens } from "~/styles/tokens";

export default function Pricing() {
  return (
    <section
      className={cn("w-full px-4 py-20 pb-24", tokens.colors.background.root)}
    >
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
                "40 monthly credits",
                "Private projects",
                "Code export",
                "Custom domain",
                "Priority features",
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

            <button className="w-full cursor-pointer bg-blue-600 px-4 py-3 text-xs font-medium tracking-wider text-white uppercase transition-all hover:bg-blue-700">
              Upgrade Now
            </button>
          </div>

          {/* Free Card */}
          <div
            className={cn(
              "flex flex-col border p-6 md:order-1",
              tokens.colors.border.subtle,
              tokens.colors.background.root,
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
                10 credits. Public projects only.
              </p>
            </div>

            <ul className="mb-6 flex-1 space-y-3">
              {["10 credits", "Public projects only"].map((item) => (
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
