export default function Footer() {
  return (
    <footer className="w-full border-t border-neutral-800 bg-neutral-950 py-20 text-white">
      <div className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8">
        <div className="grid grid-cols-2 gap-8 md:grid-cols-4">
          <div>
            <span className="font-serif text-2xl">Lua</span>
          </div>
          <div>
            <h3 className="text-sm font-medium text-neutral-500">Resources</h3>
            <ul className="mt-4 space-y-2">
              <li>
                <a
                  href="#"
                  className="text-sm text-neutral-300 hover:text-white"
                >
                  Manifesto
                </a>
              </li>
              <li>
                <a
                  href="#"
                  className="text-sm text-neutral-300 hover:text-white"
                >
                  Careers
                </a>
              </li>
            </ul>
          </div>
          <div>
            <h3 className="text-sm font-medium text-neutral-500">Support</h3>
            <ul className="mt-4 space-y-2">
              <li>
                <a
                  href="#"
                  className="text-sm text-neutral-300 hover:text-white"
                >
                  Help Center
                </a>
              </li>
              <li>
                <a
                  href="#"
                  className="text-sm text-neutral-300 hover:text-white"
                >
                  Contact Us
                </a>
              </li>
            </ul>
          </div>
          <div>
            <h3 className="text-sm font-medium text-neutral-500">Legal</h3>
            <ul className="mt-4 space-y-2">
              <li>
                <a
                  href="#"
                  className="text-sm text-neutral-300 hover:text-white"
                >
                  Privacy Policy
                </a>
              </li>
              <li>
                <a
                  href="#"
                  className="text-sm text-neutral-300 hover:text-white"
                >
                  Terms of Service
                </a>
              </li>
            </ul>
          </div>
        </div>
        <div className="pt-24">
          <div className="flex flex-col items-center justify-between text-sm text-neutral-400 md:flex-row">
            <p className="text-sm">
              &copy; {new Date().getFullYear()} Work Lab. All rights reserved.
            </p>
          </div>
        </div>
      </div>
    </footer>
  );
}
