import io
import json
import re
import tarfile
import time
from typing import Dict, Iterable, Tuple, Set

from src.database.client import db


def _safe_relpath(path: str) -> str:
    # Normalize and prevent traversal.
    p = (path or "").strip().lstrip("/")
    if not p:
        raise ValueError("Empty file path")
    parts = [seg for seg in p.split("/") if seg not in ("", ".")]
    if any(seg == ".." for seg in parts):
        raise ValueError(f"Unsafe path: {path}")
    return "/".join(parts)


def _tar_add_text(tar: tarfile.TarFile, arcname: str, content: str) -> None:
    data = (content or "").encode("utf-8")
    info = tarfile.TarInfo(name=arcname)
    info.size = len(data)
    info.mtime = int(time.time())
    info.mode = 0o644
    tar.addfile(info, io.BytesIO(data))


def _default_next_package_json(app_name: str) -> str:
    pkg = {
        "name": app_name,
        "private": True,
        "version": "0.0.0",
        "scripts": {
            "dev": "next dev -p 3000",
            "build": "next build",
            "start": "next start -p 3000",
            "lint": "next lint",
        },
        "dependencies": {
            "next": "14.2.35",
            "react": "18.2.0",
            "react-dom": "18.2.0",
            "clsx": "^2.1.1",
            "tailwind-merge": "^2.4.0",
            "class-variance-authority": "^0.7.0",
            "lucide-react": "^0.469.0",
            "tailwindcss-animate": "^1.0.7",
            "@radix-ui/react-slot": "^1.1.1",
        },
        "devDependencies": {
            "typescript": "^5.6.3",
            "@types/node": "^20.11.30",
            "@types/react": "^18.3.12",
            "@types/react-dom": "^18.3.1",
            "tailwindcss": "^3.4.14",
            "postcss": "^8.4.49",
            "autoprefixer": "^10.4.20",
            "eslint": "8.57.1",
            "eslint-config-next": "14.2.35",
        },
    }
    return json.dumps(pkg, indent=2) + "\n"


def _default_tsconfig() -> str:
    return (
        "{\n"
        "  \"compilerOptions\": {\n"
        "    \"target\": \"ES2022\",\n"
        "    \"lib\": [\"dom\", \"dom.iterable\", \"esnext\"],\n"
        "    \"allowJs\": true,\n"
        "    \"skipLibCheck\": true,\n"
        "    \"strict\": true,\n"
        "    \"noEmit\": true,\n"
        "    \"esModuleInterop\": true,\n"
        "    \"module\": \"esnext\",\n"
        "    \"moduleResolution\": \"bundler\",\n"
        "    \"resolveJsonModule\": true,\n"
        "    \"isolatedModules\": true,\n"
        "    \"jsx\": \"preserve\",\n"
        "    \"incremental\": true,\n"
        "    \"plugins\": [{ \"name\": \"next\" }],\n"
        "    \"baseUrl\": \".\",\n"
        "    \"paths\": {\n"
        "      \"@/*\": [\"./*\"]\n"
        "    }\n"
        "  },\n"
        "  \"include\": [\"next-env.d.ts\", \"**/*.ts\", \"**/*.tsx\", \".next/types/**/*.ts\"],\n"
        "  \"exclude\": [\"node_modules\"]\n"
        "}\n"
    )


def _default_next_config() -> str:
    return (
        "/** @type {import('next').NextConfig} */\n"
        "const nextConfig = {\n"
        "  reactStrictMode: true,\n"
        "};\n\n"
        "module.exports = nextConfig;\n"
    )


def _default_postcss_config() -> str:
    return "module.exports = {\n  plugins: {\n    tailwindcss: {},\n    autoprefixer: {},\n  },\n};\n"


def _default_tailwind_config() -> str:
    return (
        "import type { Config } from 'tailwindcss';\n\n"
        "const config: Config = {\n"
        "  darkMode: ['class'],\n"
        "  content: [\n"
        "    './app/**/*.{ts,tsx}',\n"
        "    './components/**/*.{ts,tsx}',\n"
        "    './src/**/*.{ts,tsx}',\n"
        "  ],\n"
        "  theme: {\n"
        "    extend: {},\n"
        "  },\n"
        "  plugins: [require('tailwindcss-animate')],\n"
        "};\n\n"
        "export default config;\n"
    )


def _default_globals_css() -> str:
    return "@tailwind base;\n@tailwind components;\n@tailwind utilities;\n"


def _default_layout_tsx(app_name: str) -> str:
    return (
        "import './globals.css';\n\n"
        "export const metadata = {\n"
        f"  title: '{app_name}',\n"
        "};\n\n"
        "export default function RootLayout({\n"
        "  children,\n"
        "}: {\n"
        "  children: React.ReactNode;\n"
        "}) {\n"
        "  return (\n"
        "    <html lang=\"en\">\n"
        "      <body>{children}</body>\n"
        "    </html>\n"
        "  );\n"
        "}\n"
    )


def _default_page_tsx() -> str:
    return (
        "export default function Page() {\n"
        "  return (\n"
        "    <main className=\"min-h-screen p-8\">\n"
        "      <h1 className=\"text-2xl font-semibold\">Preview</h1>\n"
        "      <p className=\"mt-2 text-sm text-neutral-500\">No app/page.tsx was generated.</p>\n"
        "    </main>\n"
        "  );\n"
        "}\n"
    )


def _default_readme(template_id: str) -> str:
    return (
        "# Template Preview (Next.js)\n\n"
        "This folder was generated from stored clone-agent component files.\n\n"
        "## Run locally\n\n"
        "1. Extract the tarball\n"
        "2. `npm install`\n"
        "3. `npm run dev`\n\n"
        "Then open http://localhost:3000\n\n"
        f"Template ID: {template_id}\n"
    )


def _to_pascal_case(name: str) -> str:
    parts = [p for p in re.split(r"[^a-zA-Z0-9]+", name) if p]
    if not parts:
        return "Component"
    return "".join(p[:1].upper() + p[1:] for p in parts)


def _default_lib_utils_ts() -> str:
    # Minimal cn helper (matches common shadcn usage).
    return (
        "import { type ClassValue, clsx } from 'clsx';\n"
        "import { twMerge } from 'tailwind-merge';\n\n"
        "export function cn(...inputs: ClassValue[]) {\n"
        "  return twMerge(clsx(inputs));\n"
        "}\n"
    )


def _default_ui_component_stub(file_slug: str) -> str:
    component_name = _to_pascal_case(file_slug)
    # Very permissive props to avoid TS strict issues.
    if file_slug == "skeleton":
        return (
            "import * as React from 'react';\n"
            "import { cn } from '@/lib/utils';\n\n"
            "export function Skeleton({\n"
            "  className,\n"
            "  ...props\n"
            "}: any) {\n"
            "  return (\n"
            "    <div\n"
            "      className={cn('animate-pulse rounded-md bg-neutral-200/60 dark:bg-neutral-800/50', className)}\n"
            "      {...props}\n"
            "    />\n"
            "  );\n"
            "}\n"
        )

    # Generic stub: renders a div; callers can pass children/className.
    return (
        "import * as React from 'react';\n"
        "import { cn } from '@/lib/utils';\n\n"
        f"export function {component_name}({{ className, children, ...props }}: any) {{\n"
        "  return (\n"
        "    <div className={cn(className)} {...props}>\n"
        "      {children}\n"
        "    </div>\n"
        "  );\n"
        "}\n"
    )


async def build_next_app_tar_gz_for_template(template_id: str) -> Tuple[bytes, str]:
    template = await db.websitetemplate.find_unique(where={"id": template_id})
    if not template:
        raise ValueError("Template not found")

    rows = await db.websitetemplatecomponent.find_many(
        where={"websiteTemplateId": template_id},
        order=[{"order": "asc"}, {"filePath": "asc"}],
    )

    # Map stored files
    files: Dict[str, str] = {}
    for r in rows:
        path = _safe_relpath(getattr(r, "filePath", None) or r.filePath)
        files[path] = getattr(r, "content", None) or r.content

    # If clone output references shadcn-like imports but doesn't include the files,
    # generate minimal stubs so the exported project compiles.
    ui_slugs: Set[str] = set()
    needs_utils = False
    ui_import_re = re.compile(r"@/components/ui/([a-zA-Z0-9_-]+)")
    utils_import_re = re.compile(r"@/lib/utils")
    for p, c in list(files.items()):
        if not (p.endswith(".ts") or p.endswith(".tsx") or p.endswith(".js") or p.endswith(".jsx")):
            continue
        if c:
            for m in ui_import_re.finditer(c):
                ui_slugs.add(m.group(1))
            if utils_import_re.search(c):
                needs_utils = True

    # Always include lib/utils.ts when exporting (many shadcn-style components assume it).
    if "lib/utils.ts" not in files and "src/lib/utils.ts" not in files:
        files["lib/utils.ts"] = _default_lib_utils_ts()

    # Always include a Skeleton stub since it's a very common generated dependency.
    if "components/ui/skeleton.tsx" not in files and "src/components/ui/skeleton.tsx" not in files:
        files["components/ui/skeleton.tsx"] = _default_ui_component_stub("skeleton")

    for slug in sorted(ui_slugs):
        target = f"components/ui/{slug}.tsx"
        if target not in files and f"src/{target}" not in files:
            files[target] = _default_ui_component_stub(slug)

    # Scaffold missing essentials
    app_name = (getattr(template, "label", None) or "template-preview").strip() or "template-preview"
    # Avoid spaces in npm name
    safe_name = "-".join([seg for seg in app_name.lower().replace("/", " ").split() if seg])
    safe_name = safe_name[:60] if safe_name else "template-preview"

    if "package.json" not in files:
        files["package.json"] = _default_next_package_json(safe_name)
    if "next.config.js" not in files and "next.config.mjs" not in files:
        files["next.config.js"] = _default_next_config()
    if "tsconfig.json" not in files:
        files["tsconfig.json"] = _default_tsconfig()
    if "next-env.d.ts" not in files:
        files["next-env.d.ts"] = "/// <reference types=\"next\" />\n/// <reference types=\"next/image-types\" />\n\n// NOTE: This file should not be edited\n\n"
    if "postcss.config.js" not in files:
        files["postcss.config.js"] = _default_postcss_config()
    if "tailwind.config.ts" not in files and "tailwind.config.js" not in files:
        files["tailwind.config.ts"] = _default_tailwind_config()

    if "app/globals.css" not in files and "src/app/globals.css" not in files:
        files["app/globals.css"] = _default_globals_css()

    if "app/layout.tsx" not in files and "src/app/layout.tsx" not in files:
        files["app/layout.tsx"] = _default_layout_tsx(app_name)

    if "app/page.tsx" not in files and "src/app/page.tsx" not in files:
        files["app/page.tsx"] = _default_page_tsx()

    if "README.md" not in files:
        files["README.md"] = _default_readme(template_id)

    # Build tarball
    folder_name = f"template-{template_id[:8]}-next"
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tar:
        for rel_path, content in files.items():
            arcname = f"{folder_name}/{rel_path}"
            _tar_add_text(tar, arcname, content)

    filename = f"{folder_name}.tar.gz"
    return buf.getvalue(), filename
