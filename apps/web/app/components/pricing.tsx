import { Check } from "lucide-react";
import clsx from "clsx";

export type TierVariant = "featured" | "muted";

function PricingCard({
  title,
  price,
  priceLabel,
  features,
  buttonLabel,
  badgeLabel,
  tierVariant = "muted",
}: {
  title: string;
  price: string;
  priceLabel?: string;
  features: string[];
  buttonLabel: string;
  badgeLabel?: string;
  tierVariant?: TierVariant;
}) {
  const featured = tierVariant === "featured";

  return (
    <div
      className={clsx(
        "relative flex flex-col gap-3 px-5 py-5 text-left shadow-sm transition-all duration-150 ease-in-out",
        featured
          ? "bg-linear-to-bl from-purple-700/20 to-neutral-900 shadow-lg"
          : "bg-neutral-900",
      )}
    >
      {badgeLabel && (
        <div className="absolute top-4 right-4 z-10 flex items-center">
          <span
            className={clsx(
              "inline-flex items-center gap-2 rounded-full border px-2 py-1 text-[11px] font-medium text-white transition-all duration-150 ease-in-out",
              featured
                ? "border-transparent bg-black/40"
                : "border-neutral-700/40 bg-neutral-800/70",
            )}
          >
            {badgeLabel}
          </span>
        </div>
      )}

      <div className="flex flex-col gap-0">
        <h3 className="text-sm font-semibold text-white">{title}</h3>
        <div className="mt-2 flex items-baseline gap-2">
          <span
            className={clsx(
              "text-2xl font-bold transition-all duration-150 ease-in-out",
              featured ? "text-white" : "text-white",
            )}
          >
            {price}
          </span>
          <span className="text-sm text-neutral-400">{priceLabel}</span>
        </div>
      </div>

      <div className="mt-2 flex-1 lg:mb-6">
        <ul className="flex flex-col gap-3 text-xs text-neutral-300">
          {features.map((f) => (
            <li key={f} className="flex items-center gap-3">
              <span
                className={clsx(
                  "flex h-4 w-4 items-center justify-center rounded-full border text-white transition-all duration-150 ease-in-out",
                  "border-neutral-700/40",
                  "bg-neutral-800",
                )}
              >
                <Check className="mt-px h-2.5 w-2.5" />
              </span>
              <span className="leading-tight text-neutral-200">{f}</span>
            </li>
          ))}
        </ul>
      </div>

      <div className="mt-4">
        <button
          className={clsx(
            "w-full cursor-pointer rounded-full py-2 text-sm font-semibold transition-all duration-150 ease-in-out hover:brightness-95 focus:outline-none focus-visible:ring-2 focus-visible:ring-white/25",
            featured
              ? "bg-linear-to-b from-purple-400 to-purple-700 text-white shadow-md"
              : "bg-linear-to-b from-white/95 to-neutral-200 text-black shadow-sm",
          )}
        >
          {buttonLabel}
        </button>
      </div>
    </div>
  );
}

export default function Pricing() {
  return (
    <div className="mt-28 mb-36 w-full px-4">
      <h2 className="mb-8 text-center text-2xl font-semibold text-white">
        Pricing
      </h2>
      <div className="mx-auto w-fit overflow-hidden rounded-4xl bg-linear-to-br from-purple-300/20 to-neutral-900 p-1.5 shadow-lg">
        <div className="w-fit overflow-hidden rounded-[28px] border border-neutral-700/40">
          <div className="grid max-w-5xl grid-cols-1 sm:grid-cols-2 md:grid-cols-3 lg:grid-cols-3">
            <PricingCard
              title="Free"
              price="$0"
              priceLabel="per week"
              features={[
                "1 workspace",
                "2 credits per week",
                "1 public project",
                "Public project share links",
                "Basic AI model",
              ]}
              buttonLabel="Get started"
              tierVariant="muted"
            />

            <PricingCard
              title="Pro"
              price="$40"
              priceLabel="per month"
              features={[
                "1 workspace (individual use)",
                "Up to 5 projects — public or private",
                "50 credits per month",
                "Premium AI model for better results",
                "Unlimited private/public share links",
                "Vercel & Cloudflare deployment integrations",
                "Buy additional credits anytime ($10 = 10 credits)",
              ]}
              buttonLabel="Get started"
              badgeLabel="Best value"
              tierVariant="featured"
            />

            <PricingCard
              title="Team"
              price="$50"
              priceLabel="per month"
              features={[
                "Everything in Pro",
                "Team management: invites, roles & permissions",
                "Shared workspaces & shared projects",
                "Centralized billing & usage reporting",
                "Seat-based pricing and admin tools",
              ]}
              buttonLabel="Get demo"
              badgeLabel="Popular"
              tierVariant="muted"
            />
          </div>
        </div>
      </div>
    </div>
  );
}
