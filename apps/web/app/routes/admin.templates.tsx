import { useEffect, useMemo, useRef, useState } from "react";
import { useNavigate } from "react-router";
import { authClient } from "~/utils/auth-client";
import { cn } from "~/lib/utils";
import { adminPath } from "~/lib/admin-path";
import { Dropdown } from "~/components/ui/dropdown";
import { AdminShell } from "~/components/admin/admin-shell";

type TemplateRow = {
  id: string;
  label: string;
  sourceUrl?: string | null;
  domain: string;
  screenshot?: string | null;
  htmlStorageKey?: string | null;
  htmlSha256?: string | null;
  htmlSizeBytes?: number | null;
  htmlPreview?: string | null;
  description?: string | null;
  theme?: string | null;
  design?: string | null;
  style?: string | null;
  industries: string[];
  tags: string[];
  colorPalette?: unknown;
  typography?: unknown;
  vectorHints?: unknown;
  aiDone: boolean;
  hasDescription: boolean;
  hasColorPalette: boolean;
  hasTypography: boolean;
  hasVectorHints: boolean;
  tagsCount: number;
  industriesCount: number;
  componentsCount: number;
  cloneInputTokens: number;
  cloneOutputTokens: number;
  cloneCostUsd: number;
  similarity?: number | null;
  createdAt: string;
};

type Stats = {
  totalTemplates: number;
  totalInputTokens?: number;
  totalOutputTokens?: number;
  totalCostUsd?: number;
  distinctDomainsApprox: number;
  topDomains: { domain: string; count: number }[];
  topThemes: { theme: string; count: number }[];
  topStyles: { style: string; count: number }[];
  topTags: { tag: string; count: number }[];
  topIndustries: { industry: string; count: number }[];
};

export function meta() {
  return [{ title: "Admin Templates - Lua" }];
}

export default function AdminTemplates() {
  const navigate = useNavigate();
  const { data: session, isPending } = authClient.useSession();

  const [loading, setLoading] = useState(true);
  const [adminChecking, setAdminChecking] = useState(true);
  const [adminAllowed, setAdminAllowed] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [rows, setRows] = useState<TemplateRow[]>([]);
  const [stats, setStats] = useState<Stats | null>(null);

  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState<10 | 20 | 50 | 100>(20);
  const [total, setTotal] = useState(0);

  const [query, setQuery] = useState("");
  const [semanticQuery, setSemanticQuery] = useState("");
  const [useSemantic, setUseSemantic] = useState(false);
  const [domain, setDomain] = useState("");
  const [theme, setTheme] = useState("");
  const [design, setDesign] = useState("");
  const [style, setStyle] = useState("");
  const [tag, setTag] = useState("");
  const [industry, setIndustry] = useState("");
  const [hasAi, setHasAi] = useState(false);
  const [hasDescription, setHasDescription] = useState(false);
  const [hasColorPalette, setHasColorPalette] = useState(false);
  const [hasTypography, setHasTypography] = useState(false);
  const [hasVectorHints, setHasVectorHints] = useState(false);

  const [sortBy, setSortBy] = useState<
    | "createdAt"
    | "label"
    | "sourceUrl"
    | "theme"
    | "design"
    | "style"
    | "htmlSizeBytes"
    | "aiDone"
    | "hasDescription"
    | "hasColorPalette"
    | "hasTypography"
    | "hasVectorHints"
    | "tagsCount"
    | "industriesCount"
  >("createdAt");
  const [sortDir, setSortDir] = useState<"desc" | "asc">("desc");

  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [selectedIds, setSelectedIds] = useState<Set<string>>(new Set());
  const [selectedHtml, setSelectedHtml] = useState<string>("");
  const [htmlLoading, setHtmlLoading] = useState(false);

  const [embeddingDoc, setEmbeddingDoc] = useState<string>("");
  const [embeddingDocLoading, setEmbeddingDocLoading] = useState(false);

  const [listLoading, setListLoading] = useState(false);

  const listInFlightRef = useRef(false);
  const statsInFlightRef = useRef(false);

  const isPageLoading =
    loading ||
    adminChecking ||
    listLoading ||
    htmlLoading ||
    embeddingDocLoading ||
    statsInFlightRef.current;

  useEffect(() => {
    if (isPending) return;
    if (!session?.user) {
      navigate("/login");
      return;
    }
    setLoading(false);
  }, [session, isPending, navigate]);

  useEffect(() => {
    if (loading) return;

    const verifyAdmin = async () => {
      setAdminChecking(true);
      setError(null);
      try {
        const res = await fetch("/api/admin/library/website-templates?limit=1");
        if (res.status === 403) {
          navigate("/");
          return;
        }
        if (!res.ok) {
          setError(await res.text());
          return;
        }
        setAdminAllowed(true);
      } finally {
        setAdminChecking(false);
      }
    };

    void verifyAdmin();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [loading]);

  const selectedRow = useMemo(() => {
    if (!selectedId) return null;
    return rows.find((r) => r.id === selectedId) || null;
  }, [rows, selectedId]);

  const fetchStats = async () => {
    if (statsInFlightRef.current) return;
    statsInFlightRef.current = true;
    try {
      const res = await fetch("/api/admin/library/website-templates/stats");
      if (!res.ok) return;
      const data = (await res.json()) as Stats;
      setStats(data);
    } finally {
      statsInFlightRef.current = false;
    }
  };

  const fetchList = async () => {
    if (listInFlightRef.current) return;
    listInFlightRef.current = true;
    setListLoading(true);
    setError(null);
    try {
      const params = new URLSearchParams();
      params.set("page", String(page));
      params.set("page_size", String(pageSize));

      if (useSemantic) {
        if (semanticQuery.trim())
          params.set("semantic_query", semanticQuery.trim());
      } else {
        if (query.trim()) params.set("query", query.trim());
      }
      if (domain.trim()) params.set("domain", domain.trim());
      if (theme.trim()) params.set("theme", theme.trim());
      if (design.trim()) params.set("design", design.trim());
      if (style.trim()) params.set("style", style.trim());
      if (tag.trim()) params.set("tag", tag.trim());
      if (industry.trim()) params.set("industry", industry.trim());
      if (hasAi) params.set("has_ai", "true");
      if (hasDescription) params.set("has_description", "true");
      if (hasColorPalette) params.set("has_color_palette", "true");
      if (hasTypography) params.set("has_typography", "true");
      if (hasVectorHints) params.set("has_vector_hints", "true");

      if (!useSemantic) {
        params.set("sort_by", sortBy);
        params.set("sort_dir", sortDir);
      }

      const res = await fetch(
        `/api/admin/library/website-templates?${params.toString()}`,
      );
      if (!res.ok) {
        setError(await res.text());
        return;
      }
      const data = (await res.json()) as {
        items: TemplateRow[];
        total: number;
        page: number;
        pageSize: number;
      };
      setRows(data.items || []);
      setTotal(data.total || 0);

      // Keep multi-select scoped to currently visible rows.
      const visibleIds = new Set((data.items || []).map((r) => r.id));
      setSelectedIds((prev) => {
        const next = new Set<string>();
        for (const id of prev) {
          if (visibleIds.has(id)) next.add(id);
        }
        return next;
      });

      if (selectedId) {
        const stillThere = (data.items || []).some((r) => r.id === selectedId);
        if (!stillThere) {
          setSelectedId(null);
          setSelectedHtml("");
        }
      }
    } finally {
      listInFlightRef.current = false;
      setListLoading(false);
    }
  };

  const toggleSelectedId = (templateId: string) => {
    setSelectedIds((prev) => {
      const next = new Set(prev);
      if (next.has(templateId)) next.delete(templateId);
      else next.add(templateId);
      return next;
    });
  };

  const setAllVisibleSelected = (checked: boolean) => {
    if (!checked) {
      setSelectedIds(new Set());
      return;
    }
    setSelectedIds(new Set(rows.map((r) => r.id)));
  };

  const deleteSingleTemplate = async (templateId: string) => {
    const ok = window.confirm("Delete this template? This cannot be undone.");
    if (!ok) return;

    setError(null);
    try {
      const res = await fetch(
        `/api/admin/library/website-templates/${templateId}`,
        { method: "DELETE" },
      );
      if (!res.ok) {
        setError(await res.text());
        return;
      }

      setSelectedIds((prev) => {
        const next = new Set(prev);
        next.delete(templateId);
        return next;
      });

      if (selectedId === templateId) {
        setSelectedId(null);
        setSelectedHtml("");
        setEmbeddingDoc("");
      }

      await fetchList();
      await fetchStats();
    } catch (err) {
      setError(String(err));
    }
  };

  const deleteSelectedTemplates = async () => {
    const ids = Array.from(selectedIds);
    if (ids.length === 0) return;

    const ok = window.confirm(
      `Delete ${ids.length} template${ids.length === 1 ? "" : "s"}? This cannot be undone.`,
    );
    if (!ok) return;

    setError(null);
    try {
      const res = await fetch(
        "/api/admin/library/website-templates/bulk-delete",
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ template_ids: ids }),
        },
      );
      if (!res.ok) {
        setError(await res.text());
        return;
      }

      if (selectedId && selectedIds.has(selectedId)) {
        setSelectedId(null);
        setSelectedHtml("");
        setEmbeddingDoc("");
      }
      setSelectedIds(new Set());

      await fetchList();
      await fetchStats();
    } catch (err) {
      setError(String(err));
    }
  };

  const fetchHtml = async (templateId: string) => {
    setHtmlLoading(true);
    setError(null);
    try {
      const res = await fetch(
        `/api/admin/library/website-templates/${templateId}/html`,
      );
      if (!res.ok) {
        setError(await res.text());
        return;
      }
      const data = (await res.json()) as { html: string };
      setSelectedHtml(data.html || "");
    } finally {
      setHtmlLoading(false);
    }
  };

  const fetchEmbeddingDoc = async (templateId: string) => {
    setEmbeddingDocLoading(true);
    setError(null);
    try {
      const res = await fetch(
        `/api/admin/library/website-templates/${templateId}/embedding-document`,
      );
      if (!res.ok) {
        setError(await res.text());
        return;
      }
      const data = (await res.json()) as { document: string };
      setEmbeddingDoc(data.document || "");
    } finally {
      setEmbeddingDocLoading(false);
    }
  };

  useEffect(() => {
    if (loading || adminChecking || !adminAllowed) return;
    void fetchStats();
    void fetchList();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [loading, adminChecking, adminAllowed]);

  useEffect(() => {
    if (loading || adminChecking || !adminAllowed) return;
    void fetchList();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [page, pageSize]);

  useEffect(() => {
    if (!selectedId) {
      setSelectedHtml("");
      setEmbeddingDoc("");
      return;
    }
    void fetchHtml(selectedId);
    void fetchEmbeddingDoc(selectedId);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [selectedId]);

  if (loading || adminChecking) {
    return (
      <div className="flex h-screen w-screen items-center justify-center bg-black">
        <div className="h-6 w-6 animate-spin rounded-full border-2 border-white/10 border-t-white/40" />
      </div>
    );
  }

  if (!adminAllowed) {
    return null;
  }

  return (
    <AdminShell isLoading={isPageLoading}>
      <div className="mb-8">
        <h1 className="mb-2 text-4xl font-light text-white">Admin Templates</h1>
        <p className="font-light text-neutral-500">
          Full-page website templates (admin scraper). Use filters to find and
          preview HTML and AI metadata.
        </p>
      </div>

      {error ? (
        <div className="mb-6 flex items-center justify-between border border-red-500/30 bg-red-500/10 p-4 text-sm text-red-200">
          <span>{error}</span>
          <button
            onClick={() => setError(null)}
            className="text-red-400 hover:text-red-300"
          >
            ✕
          </button>
        </div>
      ) : null}

      <div className="mb-8 grid gap-4 border border-neutral-800 bg-neutral-900/50 p-6 md:grid-cols-5">
        <div>
          <div className="text-xs font-light text-neutral-400">
            Total templates
          </div>
          <div className="mt-1 text-lg font-light text-white">
            {stats?.totalTemplates ?? "—"}
          </div>
        </div>
        <div>
          <div className="text-xs font-light text-neutral-400">
            Total Input Tokens
          </div>
          <div className="mt-1 text-lg font-light text-green-400">
            {stats?.totalInputTokens
              ? `${(stats.totalInputTokens / 1000).toFixed(1)}k`
              : "—"}
          </div>
        </div>
        <div>
          <div className="text-xs font-light text-neutral-400">
            Total Output Tokens
          </div>
          <div className="mt-1 text-lg font-light text-blue-400">
            {stats?.totalOutputTokens
              ? `${(stats.totalOutputTokens / 1000).toFixed(1)}k`
              : "—"}
          </div>
        </div>
        <div>
          <div className="text-xs font-light text-neutral-400">
            Total Clone Cost
          </div>
          <div className="mt-1 text-lg font-light text-yellow-400">
            {stats?.totalCostUsd ? `$${stats.totalCostUsd.toFixed(2)}` : "—"}
          </div>
        </div>
        <div>
          <div className="text-xs font-light text-neutral-400">
            Distinct domains
          </div>
          <div className="mt-1 text-lg font-light text-white">
            {stats?.distinctDomainsApprox ?? "—"}
          </div>
        </div>
      </div>

      <div className="mb-8 grid gap-4 border border-neutral-800 bg-neutral-900/50 p-6 md:grid-cols-12">
        <div className="md:col-span-3">
          <label className="mb-2 block text-xs font-light text-neutral-400">
            Search
          </label>
          <input
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            className="w-full border border-neutral-800 bg-black px-3 py-2 text-sm text-white transition-colors outline-none focus:border-neutral-600"
            placeholder="label / url / description"
          />
        </div>
        <div className="md:col-span-3">
          <label className="mb-2 block text-xs font-light text-neutral-400">
            Semantic search (embeddings)
          </label>
          <input
            value={semanticQuery}
            onChange={(e) => setSemanticQuery(e.target.value)}
            className="w-full border border-neutral-800 bg-black px-3 py-2 text-sm text-white transition-colors outline-none focus:border-neutral-600"
            placeholder="e.g. premium dark SaaS hero with bento"
          />
          <label className="mt-2 inline-flex items-center gap-2 text-xs font-light text-neutral-300">
            <input
              type="checkbox"
              checked={useSemantic}
              onChange={(e) => setUseSemantic(e.target.checked)}
            />
            Use semantic search
          </label>
        </div>
        <div>
          <label className="mb-2 block text-xs font-light text-neutral-400">
            Domain
          </label>
          <input
            value={domain}
            onChange={(e) => setDomain(e.target.value)}
            className="w-full border border-neutral-800 bg-black px-3 py-2 text-sm text-white transition-colors outline-none focus:border-neutral-600"
            placeholder="example.com"
          />
        </div>
        <div>
          <label className="mb-2 block text-xs font-light text-neutral-400">
            Theme
          </label>
          <input
            value={theme}
            onChange={(e) => setTheme(e.target.value)}
            className="w-full border border-neutral-800 bg-black px-3 py-2 text-sm text-white transition-colors outline-none focus:border-neutral-600"
            placeholder="dark"
          />
        </div>
        <div>
          <label className="mb-2 block text-xs font-light text-neutral-400">
            Design
          </label>
          <input
            value={design}
            onChange={(e) => setDesign(e.target.value)}
            className="w-full border border-neutral-800 bg-black px-3 py-2 text-sm text-white transition-colors outline-none focus:border-neutral-600"
            placeholder="bento"
          />
        </div>
        <div>
          <label className="mb-2 block text-xs font-light text-neutral-400">
            Style
          </label>
          <input
            value={style}
            onChange={(e) => setStyle(e.target.value)}
            className="w-full border border-neutral-800 bg-black px-3 py-2 text-sm text-white transition-colors outline-none focus:border-neutral-600"
            placeholder="minimal"
          />
        </div>
        <div>
          <label className="mb-2 block text-xs font-light text-neutral-400">
            Tag
          </label>
          <input
            value={tag}
            onChange={(e) => setTag(e.target.value)}
            className="w-full border border-neutral-800 bg-black px-3 py-2 text-sm text-white transition-colors outline-none focus:border-neutral-600"
            placeholder="saas"
          />
        </div>
        <div>
          <label className="mb-2 block text-xs font-light text-neutral-400">
            Industry
          </label>
          <input
            value={industry}
            onChange={(e) => setIndustry(e.target.value)}
            className="w-full border border-neutral-800 bg-black px-3 py-2 text-sm text-white transition-colors outline-none focus:border-neutral-600"
            placeholder="fintech"
          />
        </div>
        <div>
          <label className="mb-2 block text-xs font-light text-neutral-400">
            Sort by
          </label>
          <Dropdown
            label=""
            value={sortBy}
            disabled={useSemantic}
            options={[
              { value: "createdAt", label: "Created" },
              { value: "label", label: "Label" },
              { value: "sourceUrl", label: "URL" },
              { value: "theme", label: "Theme" },
              { value: "design", label: "Design" },
              { value: "style", label: "Style" },
              { value: "htmlSizeBytes", label: "HTML size" },
              { value: "aiDone", label: "AI metadata" },
              { value: "hasDescription", label: "Has description" },
              { value: "hasColorPalette", label: "Has colorPalette" },
              { value: "hasTypography", label: "Has typography" },
              { value: "hasVectorHints", label: "Has vectorHints" },
              { value: "tagsCount", label: "Tags count" },
              { value: "industriesCount", label: "Industries count" },
            ]}
            onChange={(v) => setSortBy(v as typeof sortBy)}
          />
        </div>
        <div>
          <label className="mb-2 block text-xs font-light text-neutral-400">
            Direction
          </label>
          <Dropdown
            label=""
            value={sortDir}
            disabled={useSemantic}
            options={[
              { value: "desc", label: "Desc" },
              { value: "asc", label: "Asc" },
            ]}
            onChange={(v) => setSortDir(v as typeof sortDir)}
          />
        </div>
        <div className="flex items-end">
          <div className="flex flex-col gap-2">
            <label className="inline-flex items-center gap-2 text-xs font-light text-neutral-300">
              <input
                type="checkbox"
                checked={hasAi}
                onChange={(e) => setHasAi(e.target.checked)}
              />
              Has AI metadata
            </label>
            <label className="inline-flex items-center gap-2 text-xs font-light text-neutral-300">
              <input
                type="checkbox"
                checked={hasDescription}
                onChange={(e) => setHasDescription(e.target.checked)}
              />
              Has description
            </label>
            <label className="inline-flex items-center gap-2 text-xs font-light text-neutral-300">
              <input
                type="checkbox"
                checked={hasColorPalette}
                onChange={(e) => setHasColorPalette(e.target.checked)}
              />
              Has colorPalette
            </label>
            <label className="inline-flex items-center gap-2 text-xs font-light text-neutral-300">
              <input
                type="checkbox"
                checked={hasTypography}
                onChange={(e) => setHasTypography(e.target.checked)}
              />
              Has typography
            </label>
            <label className="inline-flex items-center gap-2 text-xs font-light text-neutral-300">
              <input
                type="checkbox"
                checked={hasVectorHints}
                onChange={(e) => setHasVectorHints(e.target.checked)}
              />
              Has vectorHints
            </label>
          </div>
        </div>
        <div className="flex items-end gap-2">
          <button
            onClick={() => {
              setPage(1);
              void fetchList();
            }}
            disabled={listLoading}
            className={cn(
              "w-full border border-neutral-800 bg-black px-4 py-2 text-sm font-light text-neutral-300 transition-colors hover:border-neutral-600",
              listLoading
                ? "cursor-not-allowed opacity-60"
                : "hover:bg-neutral-900",
            )}
          >
            {listLoading ? "Loading…" : "Apply"}
          </button>
          <button
            onClick={() => {
              setQuery("");
              setSemanticQuery("");
              setUseSemantic(false);
              setDomain("");
              setTheme("");
              setDesign("");
              setStyle("");
              setTag("");
              setIndustry("");
              setHasAi(false);
              setHasDescription(false);
              setHasColorPalette(false);
              setHasTypography(false);
              setHasVectorHints(false);
              setSortBy("createdAt");
              setSortDir("desc");
              setPage(1);
              setPageSize(20);
            }}
            className="w-full border border-neutral-800 bg-neutral-900 px-4 py-2 text-sm font-light text-neutral-300 transition-colors hover:border-neutral-600"
          >
            Reset
          </button>
        </div>
      </div>

      <div className="mb-6 flex flex-wrap items-center justify-between gap-3 border border-neutral-800 bg-neutral-900/50 px-6 py-4">
        <div className="text-xs font-light text-neutral-400">
          Total: <span className="text-neutral-200">{total}</span>
        </div>
        <div className="flex items-center gap-3">
          <label className="text-xs font-light text-neutral-400">
            Page size
          </label>
          <Dropdown
            containerClassName="w-auto"
            size="sm"
            value={pageSize}
            options={[
              { value: 10, label: "10" },
              { value: 20, label: "20" },
              { value: 50, label: "50" },
              { value: 100, label: "100" },
            ]}
            onChange={(v) => {
              setPage(1);
              setPageSize(v as 10 | 20 | 50 | 100);
            }}
          />
          <button
            onClick={() => setPage((p) => Math.max(1, p - 1))}
            disabled={listLoading || page <= 1}
            className={cn(
              "border border-neutral-800 bg-black px-3 py-2 text-xs font-light text-neutral-300 transition-colors hover:border-neutral-600",
              listLoading || page <= 1
                ? "cursor-not-allowed opacity-60"
                : "hover:bg-neutral-900",
            )}
          >
            Prev
          </button>
          <div className="text-xs font-light text-neutral-300">Page {page}</div>
          <button
            onClick={() => setPage((p) => p + 1)}
            disabled={listLoading || page * pageSize >= total}
            className={cn(
              "border border-neutral-800 bg-black px-3 py-2 text-xs font-light text-neutral-300 transition-colors hover:border-neutral-600",
              listLoading || page * pageSize >= total
                ? "cursor-not-allowed opacity-60"
                : "hover:bg-neutral-900",
            )}
          >
            Next
          </button>
        </div>
      </div>

      <div className="grid gap-6 lg:grid-cols-2">
        <div className="flex h-full flex-col border border-neutral-800 bg-neutral-900/50 p-6">
          <div className="mb-4 flex items-center justify-between">
            <div className="text-lg font-light tracking-wide text-white uppercase">
              Templates
            </div>
            <div className="flex items-center gap-3">
              {selectedIds.size > 0 ? (
                <button
                  onClick={() => void deleteSelectedTemplates()}
                  className="border border-red-900/40 bg-black px-3 py-2 text-xs font-light text-red-300 hover:border-red-700"
                >
                  Delete selected ({selectedIds.size})
                </button>
              ) : null}
            </div>
          </div>
          <div className="custom-scrollbar flex-1 overflow-x-auto">
            <table className="w-full border-collapse text-left text-xs">
              <thead>
                <tr className="border-b border-neutral-800 text-neutral-400">
                  <th className="py-2 pr-3 font-light">
                    <input
                      type="checkbox"
                      aria-label="Select all"
                      checked={
                        rows.length > 0 && selectedIds.size === rows.length
                      }
                      onChange={(e) => setAllVisibleSelected(e.target.checked)}
                    />
                  </th>
                  <th className="py-2 pr-3 font-light">Preview</th>
                  <th className="py-2 pr-3 font-light">Label</th>
                  <th className="py-2 pr-3 font-light">Domain</th>
                  <th className="py-2 pr-3 font-light">AI</th>
                  <th className="py-2 pr-3 font-light">Desc</th>
                  <th className="py-2 pr-3 font-light">Cost</th>
                  <th className="py-2 pr-3 font-light">Tokens</th>
                  <th className="py-2 pr-3 font-light">Components</th>
                  <th className="py-2 pr-3 font-light">Created</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((r) => (
                  <tr
                    key={r.id}
                    className={cn(
                      "cursor-pointer border-b border-neutral-900 transition-colors hover:bg-black/40",
                      selectedId === r.id ? "bg-black/60" : "",
                    )}
                    onClick={() => setSelectedId(r.id)}
                  >
                    <td className="py-3 pr-3">
                      <input
                        type="checkbox"
                        aria-label={`Select ${r.label}`}
                        checked={selectedIds.has(r.id)}
                        onChange={() => toggleSelectedId(r.id)}
                        onClick={(e) => e.stopPropagation()}
                      />
                    </td>
                    <td className="py-3 pr-3">
                      {r.screenshot ? (
                        <img
                          src={r.screenshot}
                          alt="preview"
                          className="h-10 w-16 rounded border border-neutral-800 object-cover"
                        />
                      ) : (
                        <div className="flex h-10 w-16 items-center justify-center rounded border border-neutral-800 bg-black text-neutral-700">
                          ?
                        </div>
                      )}
                    </td>
                    <td className="py-3 pr-3">
                      <div className="font-medium text-neutral-200">
                        {r.label}
                      </div>
                      <div className="mt-1 max-w-md truncate text-neutral-500">
                        {r.sourceUrl}
                      </div>
                    </td>
                    <td className="py-3 pr-3 text-neutral-300">{r.domain}</td>
                    <td className="py-3 pr-3 text-neutral-300">
                      {r.aiDone ? "yes" : "no"}
                    </td>
                    <td className="py-3 pr-3 text-neutral-300">
                      {r.hasDescription ? "yes" : "no"}
                    </td>
                    <td className="py-3 pr-3 text-neutral-300">
                      {r.cloneCostUsd > 0 ? (
                        <span className="text-yellow-400">
                          ${r.cloneCostUsd.toFixed(3)}
                        </span>
                      ) : (
                        "-"
                      )}
                    </td>
                    <td className="py-3 pr-3 text-neutral-400">
                      {r.cloneInputTokens + r.cloneOutputTokens > 0 ? (
                        <span>
                          {(
                            (r.cloneInputTokens + r.cloneOutputTokens) /
                            1000
                          ).toFixed(1)}
                          k
                        </span>
                      ) : (
                        "-"
                      )}
                    </td>
                    <td className="py-3 pr-3">
                      {r.componentsCount > 0 ? (
                        <span className="font-medium text-green-400">
                          {r.componentsCount}
                        </span>
                      ) : (
                        <span className="text-neutral-600">0</span>
                      )}
                    </td>
                    <td className="py-3 pr-3 text-neutral-500">
                      {new Date(r.createdAt).toLocaleDateString()}
                    </td>
                  </tr>
                ))}
                {!rows.length ? (
                  <tr>
                    <td
                      colSpan={10}
                      className="py-6 text-center text-neutral-500"
                    >
                      No templates found.
                    </td>
                  </tr>
                ) : null}
              </tbody>
            </table>
          </div>
        </div>

        <div className="flex h-full flex-col overflow-hidden border border-neutral-800 bg-neutral-900/50 p-6">
          <div className="mb-4 flex items-center justify-between">
            <div className="text-lg font-light tracking-wide text-white uppercase">
              Preview
            </div>
            <div className="flex items-center gap-3">
              {selectedRow?.sourceUrl ? (
                <a
                  className="text-xs font-light text-neutral-400 hover:text-neutral-200"
                  href={selectedRow.sourceUrl}
                  target="_blank"
                  rel="noreferrer"
                >
                  open source
                </a>
              ) : null}
              {selectedRow?.id ? (
                <button
                  onClick={() => void deleteSingleTemplate(selectedRow.id)}
                  className="text-xs font-light text-red-300 hover:text-red-200"
                >
                  delete
                </button>
              ) : null}
            </div>
          </div>

          {!selectedRow ? (
            <div className="flex flex-1 items-center justify-center text-sm text-neutral-500">
              &larr; Select a template to preview.
            </div>
          ) : (
            <div className="custom-scrollbar flex-1 space-y-4 overflow-y-auto pr-2">
              <div className="border border-neutral-800 bg-black p-3">
                <div className="mb-2 text-xs font-light text-neutral-300">
                  Metadata
                </div>

                <div className="grid gap-3 md:grid-cols-3">
                  <div className="border border-neutral-800 bg-neutral-950 p-3">
                    <div className="text-[11px] text-neutral-500">Theme</div>
                    <div className="mt-1 text-xs text-neutral-200">
                      {selectedRow.theme || "—"}
                    </div>
                  </div>
                  <div className="border border-neutral-800 bg-neutral-950 p-3">
                    <div className="text-[11px] text-neutral-500">Design</div>
                    <div className="mt-1 text-xs text-neutral-200">
                      {selectedRow.design || "—"}
                    </div>
                  </div>
                  <div className="border border-neutral-800 bg-neutral-950 p-3">
                    <div className="text-[11px] text-neutral-500">Style</div>
                    <div className="mt-1 text-xs text-neutral-200">
                      {selectedRow.style || "—"}
                    </div>
                  </div>
                </div>

                <div className="mt-3 grid gap-3 md:grid-cols-3">
                  <div className="border border-neutral-800 bg-neutral-950 p-3">
                    <div className="text-[11px] text-neutral-500">Domain</div>
                    <div className="mt-1 text-xs text-neutral-200">
                      {selectedRow.domain}
                    </div>
                  </div>
                  <div className="border border-neutral-800 bg-neutral-950 p-3">
                    <div className="text-[11px] text-neutral-500">
                      AI metadata
                    </div>
                    <div className="mt-1 text-xs text-neutral-200">
                      {selectedRow.aiDone ? "yes" : "no"}
                    </div>
                  </div>
                  <div className="border border-neutral-800 bg-neutral-950 p-3">
                    <div className="text-[11px] text-neutral-500">
                      Has description
                    </div>
                    <div className="mt-1 text-xs text-neutral-200">
                      {selectedRow.hasDescription ? "yes" : "no"}
                    </div>
                  </div>
                </div>

                <div className="mt-3">
                  <div className="text-[11px] text-neutral-500">Tags</div>
                  <div className="mt-2 flex flex-wrap gap-2">
                    {(selectedRow.tags || []).length ? (
                      (selectedRow.tags || []).slice(0, 16).map((t) => (
                        <span
                          key={t}
                          className="border border-neutral-800 bg-neutral-950 px-2 py-1 text-[11px] text-neutral-300"
                        >
                          {t}
                        </span>
                      ))
                    ) : (
                      <span className="text-xs text-neutral-500">—</span>
                    )}
                  </div>
                </div>

                <div className="mt-3">
                  <div className="text-[11px] text-neutral-500">Industries</div>
                  <div className="mt-2 flex flex-wrap gap-2">
                    {(selectedRow.industries || []).length ? (
                      (selectedRow.industries || []).slice(0, 16).map((t) => (
                        <span
                          key={t}
                          className="border border-neutral-800 bg-neutral-950 px-2 py-1 text-[11px] text-neutral-300"
                        >
                          {t}
                        </span>
                      ))
                    ) : (
                      <span className="text-xs text-neutral-500">—</span>
                    )}
                  </div>
                </div>

                <details className="mt-3 border border-neutral-800 bg-neutral-950 p-3">
                  <summary className="cursor-pointer text-xs font-light text-neutral-300">
                    AI structured metadata (raw JSON)
                  </summary>
                  <pre className="custom-scrollbar mt-3 overflow-auto text-[11px] text-neutral-400">
                    {JSON.stringify(
                      {
                        description: selectedRow.description,
                        industries: selectedRow.industries,
                        tags: selectedRow.tags,
                        colorPalette: selectedRow.colorPalette,
                        typography: selectedRow.typography,
                        vectorHints: selectedRow.vectorHints,
                      },
                      null,
                      2,
                    )}
                  </pre>
                </details>

                <details className="mt-3 border border-neutral-800 bg-neutral-950 p-3">
                  <summary className="cursor-pointer text-xs font-light text-neutral-300">
                    Embedding document (stored)
                  </summary>
                  {embeddingDocLoading ? (
                    <div className="mt-3 inline-flex items-center gap-2 text-xs text-neutral-500">
                      <span className="h-3 w-3 animate-spin rounded-full border-2 border-white/20 border-t-white" />
                      Loading…
                    </div>
                  ) : (
                    <pre className="custom-scrollbar mt-3 max-h-[260px] overflow-auto text-[11px] whitespace-pre-wrap text-neutral-400">
                      {embeddingDoc || "—"}
                    </pre>
                  )}
                </details>
              </div>

              <div className="border border-neutral-800 bg-black p-3">
                <div className="mb-2 flex items-center justify-between">
                  <div className="text-xs font-light text-neutral-300">
                    Rendered HTML
                  </div>
                  {selectedRow?.id ? (
                    <a
                      href={adminPath(`templates/preview/${selectedRow.id}`)}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="text-[10px] text-blue-400 hover:text-blue-300"
                    >
                      Open ↗
                    </a>
                  ) : null}
                  {htmlLoading ? (
                    <div className="inline-flex items-center gap-2 text-xs text-neutral-500">
                      <span className="h-3 w-3 animate-spin rounded-full border-2 border-white/20 border-t-white" />
                      Loading…
                    </div>
                  ) : null}
                </div>
                <iframe
                  title="template-preview"
                  sandbox="allow-same-origin"
                  className="h-[420px] w-full rounded border border-neutral-800 bg-white"
                  srcDoc={selectedHtml || selectedRow.htmlPreview || ""}
                />
              </div>

              {selectedRow.screenshot ? (
                <div className="border border-neutral-800 bg-black p-3">
                  <div className="mb-2 text-xs font-light text-neutral-300">
                    Screenshot
                  </div>
                  <img
                    src={selectedRow.screenshot}
                    alt="preview"
                    className="w-full rounded border border-neutral-800"
                  />
                </div>
              ) : null}
            </div>
          )}
        </div>
      </div>
    </AdminShell>
  );
}
