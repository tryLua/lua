import { useEffect, useMemo, useRef, useState } from "react";
import { useNavigate } from "react-router";
import Navbar from "~/components/navbar";
import Footer from "~/components/footer";
import { authClient } from "~/utils/auth-client";
import { cn } from "~/lib/utils";
import { tokens } from "~/styles/tokens";

type ComponentRow = {
  id: string;
  variantName: string;
  category: string;
  layout: string;
  style: string;
  theme: string;
  visualDensity?: string;
  hasImage?: boolean;
  hasVideo?: boolean;
  hasForm?: boolean;
  hasBackgroundPattern?: boolean;
  screenshot?: string | null;
  tags: string[];
  tagsCount?: number;
  description?: string | null;
  hasDescription?: boolean;
  similarity?: number | null;
  userId?: string | null;
  createdAt: string;
};

type ComponentDetails = {
  id: string;
  offlineHtml: string;
  reactCode: string;
  category?: string | null;
  layout?: string | null;
  style?: string | null;
  theme?: string | null;
  variantName?: string | null;
  visualDensity?: string | null;
  hasImage?: boolean | null;
  hasVideo?: boolean | null;
  hasForm?: boolean | null;
  hasBackgroundPattern?: boolean | null;
  propsDefinition?: unknown;
  description?: string | null;
  tags?: string[];
  createdAt?: string | null;
  updatedAt?: string | null;
  userId?: string | null;
  screenshot?: string | null;
  sourceUrl?: string | null;
  capturedAt?: string | null;
};

type Stats = {
  totalComponents: number;
  userComponentsApprox: number;
  topCategories: { category: string; count: number }[];
  topLayouts: { layout: string; count: number }[];
};

export function meta() {
  return [{ title: "Admin Components - Lua" }];
}

export default function AdminComponents() {
  const navigate = useNavigate();
  const { data: session, isPending } = authClient.useSession();

  const [loading, setLoading] = useState(true);
  const [adminChecking, setAdminChecking] = useState(true);
  const [adminAllowed, setAdminAllowed] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [rows, setRows] = useState<ComponentRow[]>([]);
  const [stats, setStats] = useState<Stats | null>(null);

  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState<10 | 20 | 50 | 100>(20);
  const [total, setTotal] = useState(0);

  const [query, setQuery] = useState("");
  const [semanticQuery, setSemanticQuery] = useState("");
  const [useSemantic, setUseSemantic] = useState(false);
  const [tag, setTag] = useState("");
  const [category, setCategory] = useState("");
  const [layout, setLayout] = useState("");
  const [theme, setTheme] = useState("");
  const [style, setStyle] = useState("");
  const [visualDensity, setVisualDensity] = useState("");
  const [hasImage, setHasImage] = useState(false);
  const [hasVideo, setHasVideo] = useState(false);
  const [hasForm, setHasForm] = useState(false);
  const [hasBackgroundPattern, setHasBackgroundPattern] = useState(false);
  const [hasDescription, setHasDescription] = useState(false);

  const [sortBy, setSortBy] = useState<
    | "createdAt"
    | "variantName"
    | "category"
    | "layout"
    | "theme"
    | "style"
    | "visualDensity"
    | "hasImage"
    | "hasVideo"
    | "hasForm"
    | "hasBackgroundPattern"
    | "hasDescription"
    | "tagsCount"
  >("createdAt");
  const [sortDir, setSortDir] = useState<"desc" | "asc">("desc");

  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [details, setDetails] = useState<ComponentDetails | null>(null);
  const [detailsLoading, setDetailsLoading] = useState(false);

  const [listLoading, setListLoading] = useState(false);

  const listInFlightRef = useRef(false);
  const statsInFlightRef = useRef(false);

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
        const res = await fetch("/api/admin/library/components?limit=1");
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
      const res = await fetch("/api/admin/library/components/stats");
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
      if (tag.trim()) params.set("tag", tag.trim());
      if (category.trim()) params.set("category", category.trim());
      if (layout.trim()) params.set("layout", layout.trim());
      if (theme.trim()) params.set("theme", theme.trim());
      if (style.trim()) params.set("style", style.trim());
      if (visualDensity.trim())
        params.set("visual_density", visualDensity.trim());
      if (hasImage) params.set("has_image", "true");
      if (hasVideo) params.set("has_video", "true");
      if (hasForm) params.set("has_form", "true");
      if (hasBackgroundPattern) params.set("has_background_pattern", "true");
      if (hasDescription) params.set("has_description", "true");

      if (!useSemantic) {
        params.set("sort_by", sortBy);
        params.set("sort_dir", sortDir);
      }

      const res = await fetch(
        `/api/admin/library/components?${params.toString()}`,
      );
      if (!res.ok) {
        setError(await res.text());
        return;
      }
      const data = (await res.json()) as {
        items: ComponentRow[];
        total: number;
        page: number;
        pageSize: number;
      };
      setRows(data.items || []);
      setTotal(data.total || 0);

      if (selectedId) {
        const stillThere = (data.items || []).some((r) => r.id === selectedId);
        if (!stillThere) {
          setSelectedId(null);
          setDetails(null);
        }
      }
    } finally {
      listInFlightRef.current = false;
      setListLoading(false);
    }
  };

  const fetchDetails = async (componentId: string) => {
    setDetailsLoading(true);
    setError(null);
    try {
      const res = await fetch(
        `/api/admin/library/components/${componentId}/offline-html`,
      );
      if (!res.ok) {
        setError(await res.text());
        return;
      }
      const data = (await res.json()) as ComponentDetails;
      setDetails(data);
    } finally {
      setDetailsLoading(false);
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
      setDetails(null);
      return;
    }
    void fetchDetails(selectedId);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [selectedId]);

  if (loading || adminChecking) {
    return (
      <div
        className={cn(
          "flex min-h-screen items-center justify-center",
          tokens.colors.background.root,
        )}
      >
        <div className="h-8 w-8 animate-spin rounded-full border-2 border-white/20 border-t-white" />
      </div>
    );
  }

  if (!adminAllowed) {
    return (
      <div
        className={cn(
          "flex min-h-screen items-center justify-center",
          tokens.colors.background.root,
        )}
      >
        <div className="h-8 w-8 animate-spin rounded-full border-2 border-white/20 border-t-white" />
      </div>
    );
  }

  return (
    <div className="flex min-h-screen flex-col bg-black">
      <Navbar />

      <main className="mx-auto w-full max-w-7xl flex-1 px-6 py-16">
        <div className="mb-8">
          <h1 className="mb-2 text-4xl font-light text-white">
            Admin Components
          </h1>
          <p className="font-light text-neutral-500">
            User-captured components (extension) + system components.
          </p>
        </div>

        {error ? (
          <div className="mb-6 border border-red-500/30 bg-red-500/10 p-4 text-sm text-red-200">
            {error}
          </div>
        ) : null}

        <div className="mb-8 grid gap-4 border border-neutral-800 bg-neutral-900/50 p-6 md:grid-cols-4">
          <div>
            <div className="text-xs font-light text-neutral-400">
              Total components
            </div>
            <div className="mt-1 text-lg font-light text-white">
              {stats?.totalComponents ?? "—"}
            </div>
          </div>
          <div>
            <div className="text-xs font-light text-neutral-400">
              User components (sampled)
            </div>
            <div className="mt-1 text-lg font-light text-white">
              {stats?.userComponentsApprox ?? "—"}
            </div>
          </div>
          <div className="md:col-span-2">
            <div className="text-xs font-light text-neutral-400">
              Top categories (sample)
            </div>
            <div className="mt-2 flex flex-wrap gap-2">
              {(stats?.topCategories || []).slice(0, 8).map((c) => (
                <span
                  key={c.category}
                  className="border border-neutral-800 bg-black px-2 py-1 text-xs font-light text-neutral-300"
                >
                  {c.category} ({c.count})
                </span>
              ))}
              {!stats?.topCategories?.length ? (
                <span className="text-xs text-neutral-500">—</span>
              ) : null}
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
              className="w-full border border-neutral-800 bg-black px-3 py-2 text-sm text-white outline-none"
              placeholder="variant name / description"
            />
          </div>
          <div className="md:col-span-3">
            <label className="mb-2 block text-xs font-light text-neutral-400">
              Semantic search (embeddings)
            </label>
            <input
              value={semanticQuery}
              onChange={(e) => setSemanticQuery(e.target.value)}
              className="w-full border border-neutral-800 bg-black px-3 py-2 text-sm text-white outline-none"
              placeholder="e.g. bento hero with pricing"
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
          <div className="md:col-span-2">
            <label className="mb-2 block text-xs font-light text-neutral-400">
              Tag
            </label>
            <input
              value={tag}
              onChange={(e) => setTag(e.target.value)}
              className="w-full border border-neutral-800 bg-black px-3 py-2 text-sm text-white outline-none"
              placeholder="button"
            />
          </div>
          <div className="md:col-span-2">
            <label className="mb-2 block text-xs font-light text-neutral-400">
              Category
            </label>
            <input
              value={category}
              onChange={(e) => setCategory(e.target.value)}
              className="w-full border border-neutral-800 bg-black px-3 py-2 text-sm text-white outline-none"
              placeholder="hero"
            />
          </div>
          <div className="md:col-span-2">
            <label className="mb-2 block text-xs font-light text-neutral-400">
              Layout
            </label>
            <input
              value={layout}
              onChange={(e) => setLayout(e.target.value)}
              className="w-full border border-neutral-800 bg-black px-3 py-2 text-sm text-white outline-none"
              placeholder="grid"
            />
          </div>
          <div className="md:col-span-2">
            <label className="mb-2 block text-xs font-light text-neutral-400">
              Theme
            </label>
            <input
              value={theme}
              onChange={(e) => setTheme(e.target.value)}
              className="w-full border border-neutral-800 bg-black px-3 py-2 text-sm text-white outline-none"
              placeholder="dark"
            />
          </div>
          <div className="md:col-span-2">
            <label className="mb-2 block text-xs font-light text-neutral-400">
              Style
            </label>
            <input
              value={style}
              onChange={(e) => setStyle(e.target.value)}
              className="w-full border border-neutral-800 bg-black px-3 py-2 text-sm text-white outline-none"
              placeholder="minimal"
            />
          </div>
          <div className="md:col-span-2">
            <label className="mb-2 block text-xs font-light text-neutral-400">
              Visual density
            </label>
            <input
              value={visualDensity}
              onChange={(e) => setVisualDensity(e.target.value)}
              className="w-full border border-neutral-800 bg-black px-3 py-2 text-sm text-white outline-none"
              placeholder="compact"
            />
          </div>
          <div className="md:col-span-2">
            <label className="mb-2 block text-xs font-light text-neutral-400">
              Sort
            </label>
            <div className="grid grid-cols-2 gap-2">
              <select
                value={sortBy}
                onChange={(e) => setSortBy(e.target.value as typeof sortBy)}
                className="w-full border border-neutral-800 bg-black px-3 py-2 text-sm text-white outline-none"
                disabled={useSemantic}
              >
                <option value="createdAt">Created</option>
                <option value="variantName">Name</option>
                <option value="category">Category</option>
                <option value="layout">Layout</option>
                <option value="theme">Theme</option>
                <option value="style">Style</option>
                <option value="visualDensity">Visual density</option>
                <option value="hasImage">Has image</option>
                <option value="hasVideo">Has video</option>
                <option value="hasForm">Has form</option>
                <option value="hasBackgroundPattern">Has bg pattern</option>
                <option value="hasDescription">Has description</option>
                <option value="tagsCount">Tags count</option>
              </select>
              <select
                value={sortDir}
                onChange={(e) => setSortDir(e.target.value as typeof sortDir)}
                className="w-full border border-neutral-800 bg-black px-3 py-2 text-sm text-white outline-none"
                disabled={useSemantic}
              >
                <option value="desc">Desc</option>
                <option value="asc">Asc</option>
              </select>
            </div>
          </div>
          <div className="flex items-end md:col-span-2">
            <div className="flex flex-col gap-2">
              <label className="inline-flex items-center gap-2 text-xs font-light text-neutral-300">
                <input
                  type="checkbox"
                  checked={hasImage}
                  onChange={(e) => setHasImage(e.target.checked)}
                />
                Has image
              </label>
              <label className="inline-flex items-center gap-2 text-xs font-light text-neutral-300">
                <input
                  type="checkbox"
                  checked={hasVideo}
                  onChange={(e) => setHasVideo(e.target.checked)}
                />
                Has video
              </label>
              <label className="inline-flex items-center gap-2 text-xs font-light text-neutral-300">
                <input
                  type="checkbox"
                  checked={hasForm}
                  onChange={(e) => setHasForm(e.target.checked)}
                />
                Has form
              </label>
              <label className="inline-flex items-center gap-2 text-xs font-light text-neutral-300">
                <input
                  type="checkbox"
                  checked={hasBackgroundPattern}
                  onChange={(e) => setHasBackgroundPattern(e.target.checked)}
                />
                Has bg pattern
              </label>
              <label className="inline-flex items-center gap-2 text-xs font-light text-neutral-300">
                <input
                  type="checkbox"
                  checked={hasDescription}
                  onChange={(e) => setHasDescription(e.target.checked)}
                />
                Has description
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
                "w-full border border-neutral-800 bg-black px-4 py-2 text-sm font-light text-neutral-300 hover:border-neutral-600",
                listLoading ? "opacity-60" : "",
              )}
            >
              {listLoading ? "Loading…" : "Apply"}
            </button>
            <button
              onClick={() => {
                setQuery("");
                setSemanticQuery("");
                setUseSemantic(false);
                setTag("");
                setCategory("");
                setLayout("");
                setTheme("");
                setStyle("");
                setVisualDensity("");
                setHasImage(false);
                setHasVideo(false);
                setHasForm(false);
                setHasBackgroundPattern(false);
                setHasDescription(false);
                setSortBy("createdAt");
                setSortDir("desc");
                setPage(1);
                setPageSize(20);
              }}
              className="w-full border border-neutral-800 bg-neutral-900 px-4 py-2 text-sm font-light text-neutral-300 hover:border-neutral-600"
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
            <select
              value={pageSize}
              onChange={(e) => {
                setPage(1);
                setPageSize(Number(e.target.value) as 10 | 20 | 50 | 100);
              }}
              className="border border-neutral-800 bg-black px-3 py-2 text-xs text-white outline-none"
            >
              <option value={10}>10</option>
              <option value={20}>20</option>
              <option value={50}>50</option>
              <option value={100}>100</option>
            </select>
            <button
              onClick={() => setPage((p) => Math.max(1, p - 1))}
              disabled={listLoading || page <= 1}
              className={cn(
                "border border-neutral-800 bg-black px-3 py-2 text-xs font-light text-neutral-300 hover:border-neutral-600",
                listLoading || page <= 1 ? "opacity-60" : "",
              )}
            >
              Prev
            </button>
            <div className="text-xs font-light text-neutral-300">
              Page {page}
            </div>
            <button
              onClick={() => setPage((p) => p + 1)}
              disabled={listLoading || page * pageSize >= total}
              className={cn(
                "border border-neutral-800 bg-black px-3 py-2 text-xs font-light text-neutral-300 hover:border-neutral-600",
                listLoading || page * pageSize >= total ? "opacity-60" : "",
              )}
            >
              Next
            </button>
          </div>
        </div>

        <div className="grid gap-6 lg:grid-cols-2">
          <div className="border border-neutral-800 bg-neutral-900/50 p-6">
            <div className="mb-4 text-lg font-light tracking-wide text-white uppercase">
              Components
            </div>
            <div className="overflow-x-auto">
              <table className="w-full border-collapse text-left text-xs">
                <thead>
                  <tr className="border-b border-neutral-800 text-neutral-400">
                    <th className="py-2 pr-3 font-light">Preview</th>
                    <th className="py-2 pr-3 font-light">Name</th>
                    <th className="py-2 pr-3 font-light">Category</th>
                    <th className="py-2 pr-3 font-light">User</th>
                    <th className="py-2 pr-3 font-light">Desc</th>
                    <th className="py-2 pr-3 font-light">Created</th>
                  </tr>
                </thead>
                <tbody>
                  {rows.map((r) => (
                    <tr
                      key={r.id}
                      className={cn(
                        "border-b border-neutral-900 hover:bg-black/40",
                        selectedId === r.id ? "bg-black/60" : "",
                      )}
                    >
                      <td className="py-3 pr-3">
                        {r.screenshot ? (
                          <img
                            src={r.screenshot}
                            alt="preview"
                            className="h-10 w-16 rounded border border-neutral-800 object-cover"
                          />
                        ) : (
                          <div className="h-10 w-16 rounded border border-neutral-800 bg-black" />
                        )}
                      </td>
                      <td className="py-3 pr-3">
                        <button
                          onClick={() => setSelectedId(r.id)}
                          className="text-neutral-200 hover:text-white"
                        >
                          {r.variantName}
                        </button>
                        <div className="mt-1 text-neutral-500">
                          {r.layout} • {r.style} • {r.theme}
                        </div>
                      </td>
                      <td className="py-3 pr-3 text-neutral-300">
                        {r.category}
                      </td>
                      <td className="py-3 pr-3 text-neutral-300">
                        {r.userId ? "extension" : "system"}
                      </td>
                      <td className="py-3 pr-3 text-neutral-300">
                        {r.hasDescription ? "yes" : "no"}
                      </td>
                      <td className="py-3 pr-3 text-neutral-500">
                        {new Date(r.createdAt).toLocaleString()}
                      </td>
                    </tr>
                  ))}
                  {!rows.length ? (
                    <tr>
                      <td colSpan={6} className="py-6 text-neutral-500">
                        No components found.
                      </td>
                    </tr>
                  ) : null}
                </tbody>
              </table>
            </div>
          </div>

          <div className="border border-neutral-800 bg-neutral-900/50 p-6">
            <div className="mb-4 text-lg font-light tracking-wide text-white uppercase">
              Preview
            </div>

            {!selectedRow ? (
              <div className="text-sm text-neutral-500">
                Select a component to preview.
              </div>
            ) : (
              <div className="space-y-4">
                <div className="border border-neutral-800 bg-black p-3">
                  <div className="mb-2 flex items-center justify-between">
                    <div className="text-xs font-light text-neutral-300">
                      React code
                    </div>
                    {detailsLoading ? (
                      <div className="inline-flex items-center gap-2 text-xs text-neutral-500">
                        <span className="h-3 w-3 animate-spin rounded-full border-2 border-white/20 border-t-white" />
                        Loading…
                      </div>
                    ) : null}
                  </div>
                  <pre className="max-h-[360px] overflow-auto text-[11px] wrap-break-word whitespace-pre-wrap text-neutral-400">
                    {details?.reactCode || ""}
                  </pre>
                </div>

                <div className="border border-neutral-800 bg-black p-3">
                  <div className="mb-2 text-xs font-light text-neutral-300">
                    Metadata
                  </div>

                  <div className="grid gap-3 md:grid-cols-2">
                    <div>
                      <div className="text-[11px] text-neutral-500">Name</div>
                      <div className="text-xs text-neutral-200">
                        {details?.variantName || selectedRow.variantName}
                      </div>
                    </div>
                    <div>
                      <div className="text-[11px] text-neutral-500">Source</div>
                      <div className="truncate text-xs text-neutral-200">
                        {details?.sourceUrl || "—"}
                      </div>
                    </div>
                    <div>
                      <div className="text-[11px] text-neutral-500">
                        Category
                      </div>
                      <div className="text-xs text-neutral-200">
                        {details?.category || selectedRow.category}
                      </div>
                    </div>
                    <div>
                      <div className="text-[11px] text-neutral-500">
                        Layout / Style / Theme
                      </div>
                      <div className="text-xs text-neutral-200">
                        {(details?.layout || selectedRow.layout) +
                          " • " +
                          (details?.style || selectedRow.style) +
                          " • " +
                          (details?.theme || selectedRow.theme)}
                      </div>
                    </div>
                    <div>
                      <div className="text-[11px] text-neutral-500">
                        Visual density
                      </div>
                      <div className="text-xs text-neutral-200">
                        {details?.visualDensity ||
                          selectedRow.visualDensity ||
                          "—"}
                      </div>
                    </div>
                    <div>
                      <div className="text-[11px] text-neutral-500">
                        Captured
                      </div>
                      <div className="text-xs text-neutral-200">
                        {details?.capturedAt || details?.createdAt || "—"}
                      </div>
                    </div>
                    <div>
                      <div className="text-[11px] text-neutral-500">Flags</div>
                      <div className="mt-1 flex flex-wrap gap-2">
                        <span className="border border-neutral-800 bg-neutral-950 px-2 py-1 text-[11px] text-neutral-300">
                          image:{" "}
                          {(details?.hasImage ?? selectedRow.hasImage)
                            ? "yes"
                            : "no"}
                        </span>
                        <span className="border border-neutral-800 bg-neutral-950 px-2 py-1 text-[11px] text-neutral-300">
                          video:{" "}
                          {(details?.hasVideo ?? selectedRow.hasVideo)
                            ? "yes"
                            : "no"}
                        </span>
                        <span className="border border-neutral-800 bg-neutral-950 px-2 py-1 text-[11px] text-neutral-300">
                          form:{" "}
                          {(details?.hasForm ?? selectedRow.hasForm)
                            ? "yes"
                            : "no"}
                        </span>
                        <span className="border border-neutral-800 bg-neutral-950 px-2 py-1 text-[11px] text-neutral-300">
                          bg:{" "}
                          {(details?.hasBackgroundPattern ??
                          selectedRow.hasBackgroundPattern)
                            ? "yes"
                            : "no"}
                        </span>
                      </div>
                    </div>
                    <div>
                      <div className="text-[11px] text-neutral-500">Owner</div>
                      <div className="text-xs text-neutral-200">
                        {(details?.userId ?? selectedRow.userId)
                          ? "extension"
                          : "system"}
                      </div>
                    </div>
                  </div>

                  <div className="mt-4">
                    <div className="text-[11px] text-neutral-500">
                      Description
                    </div>
                    <div className="mt-1 text-xs whitespace-pre-wrap text-neutral-200">
                      {details?.description || "—"}
                    </div>
                  </div>

                  <div className="mt-4">
                    <div className="text-[11px] text-neutral-500">Tags</div>
                    <div className="mt-2 flex flex-wrap gap-2">
                      {(details?.tags || selectedRow.tags || []).length ? (
                        (details?.tags || selectedRow.tags || []).map((t) => (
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

                  <div className="mt-4">
                    <div className="text-[11px] text-neutral-500">
                      Props definition
                    </div>
                    <pre className="mt-2 max-h-[180px] overflow-auto text-[11px] wrap-break-word whitespace-pre-wrap text-neutral-400">
                      {details?.propsDefinition
                        ? JSON.stringify(details.propsDefinition, null, 2)
                        : "[]"}
                    </pre>
                  </div>
                </div>

                {details?.screenshot || selectedRow.screenshot ? (
                  <div className="border border-neutral-800 bg-black p-3">
                    <div className="mb-2 text-xs font-light text-neutral-300">
                      Screenshot
                    </div>
                    <img
                      src={details?.screenshot || selectedRow.screenshot || ""}
                      alt="preview"
                      className="w-full rounded border border-neutral-800"
                    />
                  </div>
                ) : null}

                <div className="border border-neutral-800 bg-black p-3">
                  <div className="mb-2 flex items-center justify-between">
                    <div className="text-xs font-light text-neutral-300">
                      Rendered offline HTML
                    </div>
                    {selectedRow?.id ? (
                      <a
                        href={`/admin/components/preview/${selectedRow.id}`}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="text-[10px] text-blue-400 hover:text-blue-300"
                      >
                        Open ↗
                      </a>
                    ) : null}
                  </div>
                  <iframe
                    title="component-preview"
                    sandbox="allow-same-origin"
                    className="h-[420px] w-full rounded border border-neutral-800 bg-white"
                    srcDoc={details?.offlineHtml || ""}
                  />
                </div>
              </div>
            )}
          </div>
        </div>
      </main>

      <Footer />
    </div>
  );
}
