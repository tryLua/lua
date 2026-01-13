import { Link } from "react-router";
import { MoveLeft } from "lucide-react";

export function meta() {
  return [{ title: "404 - Page Not Found" }];
}

export default function NotFound() {
  return (
    <div className="flex min-h-screen flex-col items-center justify-center bg-black px-6 text-white selection:bg-blue-500/30">
      {/* Background Ambient Glow */}
      <div className="absolute top-1/2 left-1/2 -z-10 h-[400px] w-[400px] -translate-x-1/2 -translate-y-1/2 rounded-full bg-blue-500/5 blur-[120px]" />

      <div className="relative flex flex-col items-center">
        {/* Large Decorative Number */}
        <h1 className="font-serif text-[15rem] leading-none font-bold tracking-tighter text-white/5 select-none sm:text-[20rem]">
          404
        </h1>

        {/* Content Overlay */}
        <div className="absolute inset-0 flex flex-col items-center justify-center text-center">
          <div className="mb-4 flex items-center gap-2 rounded-full border border-white/10 bg-white/5 px-3 py-1 backdrop-blur-sm">
            <span className="relative flex h-2 w-2">
              <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-blue-400 opacity-75"></span>
              <span className="relative inline-flex h-2 w-2 rounded-full bg-blue-500"></span>
            </span>
            <span className="text-[10px] font-medium tracking-[0.2em] text-blue-400 uppercase">
              Lost in space
            </span>
          </div>

          <h2 className="mb-4 text-3xl font-light tracking-tight sm:text-4xl">
            This page has vanished.
          </h2>

          <p className="max-w-[320px] text-sm leading-relaxed font-light text-neutral-500 sm:max-w-md sm:text-base">
            The path you followed seems to have disappeared into the digital
            void. Let's get you back to where things make sense.
          </p>

          <Link
            to="/"
            className="group mt-10 flex items-center gap-3 overflow-hidden rounded-full border border-white/10 bg-white/5 px-8 py-3 text-xs font-medium tracking-widest text-white transition-all hover:border-white/20 hover:bg-white/10 active:scale-95"
          >
            <MoveLeft className="h-4 w-4 transition-transform group-hover:-translate-x-1" />
            <span>RETURN HOME</span>
          </Link>
        </div>
      </div>

      {/* Footer Branding */}
      <div className="absolute bottom-12 flex items-center gap-2 opacity-20">
        <img src="/icon.svg" className="h-5 w-5 grayscale" alt="" />
        <span className="text-sm font-light tracking-widest uppercase">
          Lua AI
        </span>
      </div>
    </div>
  );
}
