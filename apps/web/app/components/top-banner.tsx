import { cn } from "~/lib/utils";

interface TopBannerProps {
  text: string;
}

export default function TopBanner({ text }: TopBannerProps) {
  if (!text) return null;

  return (
    <div
      className={cn(
        "gradient-noise relative flex h-9 w-full items-center justify-center overflow-hidden text-[13px] font-normal tracking-normal text-white/90",
      )}
      style={{
        background: `
    linear-gradient(
      90deg,
      #1e40af 0%,
      #2563eb 40%,
      #3b82f6 70%,
      #60a5fa 100%
    ),
    radial-gradient(
      120% 120% at 65% 50%,
      rgba(255,255,255,0.18),
      rgba(255,255,255,0)
    )
  `,
      }}
    >
      {" "}
      {/* Grain texture overlay using CSS noise pattern */}
      <svg className="pointer-events-none absolute inset-0 h-full w-full opacity-30 mix-blend-overlay">
        <filter id="bannerNoise">
          <feTurbulence
            type="fractalNoise"
            baseFrequency="0.8"
            numOctaves="4"
            stitchTiles="stitch"
          />
        </filter>
        <rect width="100%" height="100%" filter="url(#bannerNoise)" />
      </svg>
      {/* Text content */}
      <span className="relative z-10">{text}</span>
    </div>
  );
}
