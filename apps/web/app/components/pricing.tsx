import { Check } from "lucide-react";

export default function Pricing() {
  return (
    <section className="w-full bg-black px-4 py-20 pb-24">
      <div className="mx-auto max-w-5xl">
        <div className="mb-10 flex flex-col items-center text-center">
          <h2 className="font-serif text-4xl font-normal text-white italic md:text-5xl">
            Pricing
          </h2>
          <p className="text-bawse mt-4 max-w-md font-light text-neutral-400">
            Upgrade to premium for advanced features. <br /> Top up credits as
            needed.
          </p>
        </div>

        <div className="grid gap-6 md:grid-cols-2 md:items-start md:gap-4">
          {/* Premium Card */}
          <div className="relative flex flex-col border border-neutral-800 bg-neutral-900/50 p-6 md:order-2">
            <div className="absolute -top-3 left-1/2 -translate-x-1/2 overflow-hidden border border-neutral-700 bg-gradient-to-b from-neutral-800 to-neutral-950 px-6 py-2 text-[10px] font-medium tracking-widest text-white uppercase shadow-sm">
              Recommended
            </div>
            <div className="mb-6">
              <h3 className="text-base font-medium text-white">Premium</h3>
              <div className="mt-2 flex items-baseline gap-1">
                <span className="text-4xl font-light text-white">$40</span>
                <span className="text-sm text-neutral-500">/month</span>
              </div>
              <p className="mt-3 text-xs leading-relaxed text-neutral-400">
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
                  className="flex items-start gap-2 text-xs text-neutral-300"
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
          <div className="flex flex-col border border-neutral-800 bg-black p-6 md:order-1">
            <div className="mb-6">
              <h3 className="text-base font-medium text-white">Free</h3>
              <div className="mt-2 flex items-baseline gap-1">
                <span className="text-4xl font-light text-white">$0</span>
                <span className="text-sm text-neutral-500">/month</span>
              </div>
              <p className="mt-3 text-xs leading-relaxed text-neutral-400">
                10 credits. Public projects only.
              </p>
            </div>

            <ul className="mb-6 flex-1 space-y-3">
              {["10 credits", "Public projects only"].map((item) => (
                <li
                  key={item}
                  className="flex items-start gap-2 text-xs text-neutral-300"
                >
                  <Check className="mt-0.5 h-3.5 w-3.5 shrink-0 text-neutral-700" />
                  <span>{item}</span>
                </li>
              ))}
            </ul>

            <button className="w-full cursor-pointer border border-blue-800 px-4 py-3 text-xs font-medium tracking-wider text-white uppercase transition-all hover:bg-neutral-900">
              Get Started
            </button>
          </div>
        </div>
      </div>
    </section>
  );
}
