import { Zap, ExternalLink } from "lucide-react";
import { useState, useEffect } from "react";
import { motion, AnimatePresence } from "framer-motion";

const ANIMATION_DURATION = 0.2;

export default function ExtensionBanner() {
  const [showBanner, setShowBanner] = useState(true);
  const extensionUrl = "https://chrome.google.com/webstore"; // replace with your extension page

  useEffect(() => {
    try {
      if (typeof window === "undefined") return;

      const hidden = localStorage.getItem("extensionBannerHidden") === "true";

      setShowBanner(!hidden);
    } catch (err) {
      // ignore localStorage errors
    }
  }, []);

  return (
    <AnimatePresence>
      {showBanner ? (
        <motion.div
          key="banner"
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          exit={{ opacity: 0 }}
          transition={{ duration: ANIMATION_DURATION }}
          className="fixed right-4 bottom-4 z-50 md:right-6 md:bottom-6"
        >
          <div className="flex w-72 flex-col items-start overflow-hidden border border-neutral-700 bg-black p-0 text-sm text-white shadow-lg">
            <div className="relative h-28 w-full md:h-32">
              <img
                src="https://pbs.twimg.com/media/G5YQDATbcAARkN2?format=jpg&name=4096x4096"
                alt="extension cover"
                className="absolute inset-0 h-full w-full object-cover"
              />
              <button
                type="button"
                aria-label="Dismiss banner"
                onClick={() => {
                  setShowBanner(false);
                  try {
                    localStorage.setItem("extensionBannerHidden", "true");
                  } catch {}
                }}
                className="absolute top-2 right-2 z-10 cursor-pointer bg-black/50 p-1 text-neutral-200 hover:text-white"
              >
                ✕
              </button>
            </div>

            <div className="w-full border-t border-neutral-700 px-3 pt-3 pb-5">
              <div className="flex items-center justify-between pb-2.5">
                <span className="mt-auto text-sm font-medium">
                  Capture inspirations
                </span>
                <a
                  href={extensionUrl}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="inline-flex cursor-pointer items-center gap-1 border border-blue-600 bg-blue-600 px-2 py-1 pr-2.5 text-[10px] font-medium text-white transition-all duration-150 ease-in-out hover:bg-blue-700 focus-visible:ring-2 focus-visible:ring-blue-500"
                >
                  <ExternalLink className="h-3 w-3" />
                  <span className="hidden sm:inline">Get it</span>
                </a>
              </div>
              <p className="text-xs text-neutral-400">
                Use our extension to capture ideas and attach them as context
                when building.
              </p>
            </div>
          </div>
        </motion.div>
      ) : (
        <motion.button
          key="button"
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          exit={{ opacity: 0 }}
          transition={{ duration: ANIMATION_DURATION }}
          aria-label="Open extension info"
          onClick={() => {
            setShowBanner(true);
            try {
              localStorage.removeItem("extensionBannerHidden");
            } catch {}
          }}
          className="fixed right-4 bottom-4 z-30 flex cursor-pointer items-center justify-center border border-blue-600 bg-black px-3 py-1.5 text-white shadow-lg transition-all duration-150 ease-in-out hover:bg-blue-600 hover:brightness-95 focus:outline-none focus-visible:ring-2 focus-visible:ring-blue-500"
        >
          <Zap className="h-3.5 w-3.5" />
          <span className="ml-1.5 text-sm font-normal">Extension</span>
        </motion.button>
      )}
    </AnimatePresence>
  );
}
