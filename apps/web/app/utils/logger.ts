type LogArgs = unknown[];

type Level = "debug" | "info" | "warn" | "error";

function shouldLog(): boolean {
  // Keep production/browser console clean by default.
  // Enable explicitly via VITE_DEBUG_LOGS=true.
  //
  // Note: import.meta.env is Vite-only; this file is used in the web app bundle.
  return import.meta.env.VITE_DEBUG_LOGS === "true";
}

function log(level: Level, ...args: LogArgs) {
  if (!shouldLog()) return;

  // Use the underlying console methods so logs still show proper stack/formatting in dev.
  // This centralizes the enable/disable decision.
  switch (level) {
    case "debug":
      console.debug(...args);
      break;
    case "info":
      console.info(...args);
      break;
    case "warn":
      console.warn(...args);
      break;
    case "error":
      console.error(...args);
      break;
    default:
      console.log(...args);
  }
}

export const logger = {
  debug: (...args: LogArgs) => log("debug", ...args),
  info: (...args: LogArgs) => log("info", ...args),
  warn: (...args: LogArgs) => log("warn", ...args),
  error: (...args: LogArgs) => log("error", ...args),
};
