export const tokens = {
  colors: {
    background: {
      root: "bg-black",
      surface: "bg-neutral-950",
      surfaceHover: "bg-neutral-900",
      input: "bg-neutral-900/50",
      inputFocus: "bg-neutral-900",
    },
    text: {
      primary: "text-white",
      secondary: "text-neutral-200",
      tertiary: "text-neutral-400",
      muted: "text-neutral-500",
      accent: "text-blue-400",
    },
    border: {
      subtle: "border-neutral-800",
      hover: "border-neutral-700",
      active: "border-blue-600/50",
    },
    gradient: {
      brand: "bg-linear-to-tl from-blue-300 to-blue-800",
    },
  },
  typography: {
    family: {
      sans: "font-sans",
      serif: "font-serif",
    },
    size: {
      xs: "text-xs",
      sm: "text-sm",
      base: "text-base",
      lg: "text-lg",
      xl: "text-xl",
      display: "text-5xl",
    },
    weight: {
      light: "font-light",
      normal: "font-normal",
      medium: "font-medium",
      semibold: "font-semibold",
    },
  },
  components: {
    button: {
      base: "inline-flex items-center justify-center transition-all duration-200 cursor-pointer",
      primary:
        "bg-white text-black hover:bg-neutral-200 disabled:opacity-50 disabled:cursor-not-allowed",
      secondary:
        "border border-neutral-800 bg-neutral-900 text-neutral-400 hover:border-neutral-700 hover:bg-neutral-800 hover:text-white",
      icon: "h-8 w-8",
    },
    input: {
      container:
        "group relative flex w-full flex-col gap-2 border border-neutral-800 bg-neutral-900/50 p-3 shadow-2xl transition-all duration-200 focus-within:border-blue-600/50 hover:border-neutral-700",
      field:
        "w-full resize-none border-none bg-transparent px-2 py-2 text-base leading-snug text-white outline-none placeholder:text-neutral-500 focus:ring-0",
    },
  },
} as const;

export type DesignTokens = typeof tokens;
