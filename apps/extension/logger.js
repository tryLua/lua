var __LUNA_EXTENSION_DEBUG_LOGS_ENABLED__ = function () {
  try {
    var root = typeof globalThis !== "undefined" ? globalThis : self;
    var value = root && root.config && root.config.DEBUG_LOGS;
    return value === true || value === "true";
  } catch (e) {
    return false;
  }
};

var logger = {
  debug: function () {
    if (!__LUNA_EXTENSION_DEBUG_LOGS_ENABLED__()) return;
    if (typeof console !== "undefined" && typeof console.debug === "function") {
      console.debug.apply(console, arguments);
    }
  },
  info: function () {
    if (!__LUNA_EXTENSION_DEBUG_LOGS_ENABLED__()) return;
    if (typeof console !== "undefined" && typeof console.info === "function") {
      console.info.apply(console, arguments);
    }
  },
  warn: function () {
    if (!__LUNA_EXTENSION_DEBUG_LOGS_ENABLED__()) return;
    if (typeof console !== "undefined" && typeof console.warn === "function") {
      console.warn.apply(console, arguments);
    }
  },
  error: function () {
    if (!__LUNA_EXTENSION_DEBUG_LOGS_ENABLED__()) return;
    if (typeof console !== "undefined" && typeof console.error === "function") {
      console.error.apply(console, arguments);
    }
  },
  log: function () {
    if (!__LUNA_EXTENSION_DEBUG_LOGS_ENABLED__()) return;
    if (typeof console !== "undefined" && typeof console.log === "function") {
      console.log.apply(console, arguments);
    }
  },
};

try {
  if (typeof globalThis !== "undefined") {
    globalThis.logger = logger;
  }
} catch (e) {
  // ignore
}
