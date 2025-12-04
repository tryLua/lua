import { Link } from "react-router";

export default function Footer() {
  return (
    <footer className="flex h-10 w-full items-center justify-between border-t border-neutral-800 bg-black text-white">
      <div className="flex h-full items-center justify-center divide-x divide-neutral-800 text-sm lowercase">
        <Link
          to="/"
          className="flex h-full items-center px-6 text-center transition-colors hover:bg-neutral-800"
        >
          Manifesto
        </Link>
        <Link
          to="/careers"
          className="flex h-full items-center px-6 text-center transition-colors hover:bg-neutral-800"
        >
          Careers
        </Link>
        <Link
          to="/help"
          className="flex h-full items-center px-6 text-center transition-colors hover:bg-neutral-800"
        >
          Help Center
        </Link>
        <Link
          to="/privacy"
          className="flex h-full items-center px-6 text-center transition-colors hover:bg-neutral-800"
        >
          Privacy Policy
        </Link>
        <Link
          to="/terms"
          className="flex h-full items-center px-6 text-center transition-colors hover:bg-neutral-800"
        >
          Terms of Service
        </Link>
      </div>
      <div className="flex h-full w-72 items-center gap-1 border-l border-neutral-800 px-4">
        <img src="/icon.svg" className="h-9 w-9" alt="" />
        <span className="text-lg text-white uppercase">Lua.</span>
      </div>
    </footer>
  );
}
