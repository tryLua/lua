import { useEffect, useMemo, useRef, useState } from "react";
import { useNavigate } from "react-router";
import { authClient } from "~/utils/auth-client";
import { cn } from "~/lib/utils";
import { Dropdown } from "~/components/ui/dropdown";
import { AdminShell } from "~/components/admin/admin-shell";

type Run = {
  id: string;
  status: string;
  concurrency: number;
  totalTasks: number;
  succeededTasks: number;
  failedTasks: number;
  includeMedia?: boolean;
  createdAt: string;
  startedAt?: string | null;
  completedAt?: string | null;
};

type Task = {
  id: string;
  runId: string;
  url: string;
  status: string;
  attemptCount: number;
  error?: string | null;
  websiteTemplateId?: string | null;
  createdAt: string;
  startedAt?: string | null;
  completedAt?: string | null;
};

type LogRow = {
  id: string;
  level: string;
  message: string;
  createdAt: string;
};

type CloneSummary = {
  summary: {
    total: number;
    pending: number;
    running: number;
    completed: number;
    failed: number;
    not_started: number;
  };
};

export function meta() {
  return [{ title: "Admin Scrapes - Lua" }];
}

export default function AdminScrapes() {
  const navigate = useNavigate();
  const { data: session, isPending } = authClient.useSession();

  const [loading, setLoading] = useState(true);
  const [adminChecking, setAdminChecking] = useState(true);
  const [adminAllowed, setAdminAllowed] = useState(false);
  const [runsLoading, setRunsLoading] = useState(false);
  const [runDetailsLoading, setRunDetailsLoading] = useState(false);
  const [taskLogsLoading, setTaskLogsLoading] = useState(false);
  const [createLoading, setCreateLoading] = useState(false);
  const [cancelLoading, setCancelLoading] = useState(false);
  const [runs, setRuns] = useState<Run[]>([]);
  const [runsTotal, setRunsTotal] = useState<number | null>(null);
  const [runsLimit, setRunsLimit] = useState(50);
  const [runsOffset, setRunsOffset] = useState(0);
  const [runsStatusFilter, setRunsStatusFilter] = useState<
    "ALL" | "ACTIVE" | "COMPLETED" | "FAILED" | "CANCELLED"
  >("ALL");
  const [runsSort, setRunsSort] = useState<
    | "CREATED_DESC"
    | "CREATED_ASC"
    | "MOST_URLS"
    | "MOST_SUCCEEDED"
    | "MOST_FAILED"
  >("CREATED_DESC");
  const [selectedRunId, setSelectedRunId] = useState<string | null>(null);
  const [selectedRun, setSelectedRun] = useState<Run | null>(null);
  const [tasks, setTasks] = useState<Task[]>([]);
  const [selectedTaskId, setSelectedTaskId] = useState<string | null>(null);
  const [taskLogs, setTaskLogs] = useState<LogRow[]>([]);

  const [cloneSummary, setCloneSummary] = useState<CloneSummary | null>(null);
  const [cloneSummaryLoading, setCloneSummaryLoading] = useState(false);

  const [urlsText, setUrlsText] = useState("");
  const [concurrency, setConcurrency] = useState(5);
  const [includeMedia, setIncludeMedia] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const runsInFlightRef = useRef(false);
  const runDetailsInFlightRef = useRef(false);
  const taskLogsInFlightRef = useRef(false);
  const cloneSummaryInFlightRef = useRef(false);
  const pollRunsTickRef = useRef(0);
  const pollBackoffMsRef = useRef(0);
  const pollStateRef = useRef({
    anyRunActive: false,
    shouldPollFast: false,
    shouldPollLogs: false,
    shouldPollAnything: false,
    selectedRunId: null as string | null,
    selectedTaskId: null as string | null,
  });

  const isPageLoading =
    loading ||
    adminChecking ||
    runsLoading ||
    runDetailsLoading ||
    taskLogsLoading ||
    createLoading ||
    cancelLoading ||
    cloneSummaryLoading;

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

    let cancelled = false;
    const controller = new AbortController();

    const verifyAdmin = async () => {
      setAdminChecking(true);
      setAdminAllowed(false);
      setError(null);
      try {
        // Use an admin-only endpoint as the source of truth.
        const res = await fetch("/api/admin/template-scrapes/runs?limit=1", {
          signal: controller.signal,
        });
        if (res.status === 403) {
          navigate("/");
          return;
        }
        if (res.status === 401) {
          navigate("/login");
          return;
        }
        if (!res.ok) {
          setError(await res.text());
          return;
        }
        if (!cancelled) setAdminAllowed(true);
      } finally {
        if (!cancelled) setAdminChecking(false);
      }
    };

    void verifyAdmin();

    return () => {
      cancelled = true;
      controller.abort();
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [loading]);

  const urls = useMemo(() => {
    return urlsText
      .split("\n")
      .map((u) => u.trim())
      .filter(Boolean);
  }, [urlsText]);

  const fetchRuns = async (signal?: AbortSignal): Promise<boolean> => {
    if (runsInFlightRef.current) return false;
    runsInFlightRef.current = true;
    setRunsLoading(true);
    setError(null);
    try {
      let statusParam: string | undefined;
      if (runsStatusFilter === "ACTIVE") statusParam = "PENDING,RUNNING";
      if (runsStatusFilter === "COMPLETED") statusParam = "COMPLETED";
      if (runsStatusFilter === "FAILED") statusParam = "FAILED";
      if (runsStatusFilter === "CANCELLED") statusParam = "CANCELLED";

      let sortBy = "createdAt";
      let sortDir: "asc" | "desc" = "desc";
      if (runsSort === "CREATED_ASC") {
        sortBy = "createdAt";
        sortDir = "asc";
      } else if (runsSort === "MOST_URLS") {
        sortBy = "totalTasks";
        sortDir = "desc";
      } else if (runsSort === "MOST_SUCCEEDED") {
        sortBy = "succeededTasks";
        sortDir = "desc";
      } else if (runsSort === "MOST_FAILED") {
        sortBy = "failedTasks";
        sortDir = "desc";
      }

      const params = new URLSearchParams();
      params.set("limit", String(runsLimit));
      params.set("offset", String(runsOffset));
      params.set("sort_by", sortBy);
      params.set("sort_dir", sortDir);
      if (statusParam) params.set("status", statusParam);

      const res = await fetch(
        `/api/admin/template-scrapes/runs?${params.toString()}`,
        {
          signal,
        },
      );
      if (res.status === 401) {
        setAdminAllowed(false);
        navigate("/login");
        return false;
      }
      if (res.status === 403) {
        setAdminAllowed(false);
        navigate("/");
        return false;
      }
      if (!res.ok) {
        setError(await res.text());
        return false;
      }
      const data = (await res.json()) as {
        runs: Run[];
        total?: number | null;
        limit?: number;
        offset?: number;
      };
      setRuns(data.runs || []);
      setRunsTotal(typeof data.total === "number" ? data.total : null);
      if (selectedRunId) {
        const updatedSelected =
          (data.runs || []).find((r) => r.id === selectedRunId) || null;
        setSelectedRun(updatedSelected);
      }
      return true;
    } catch (err) {
      if (err instanceof DOMException && err.name === "AbortError") {
        return false;
      }
      setError(String(err));
      return false;
    } finally {
      setRunsLoading(false);
      runsInFlightRef.current = false;
    }
  };

  const fetchRunDetails = async (
    runId: string,
    signal?: AbortSignal,
  ): Promise<boolean> => {
    if (runDetailsInFlightRef.current) return false;
    runDetailsInFlightRef.current = true;
    setRunDetailsLoading(true);
    setError(null);
    setSelectedRunId(runId);
    setSelectedTaskId(null);
    setTaskLogs([]);
    setCloneSummary(null);

    try {
      const res = await fetch(`/api/admin/template-scrapes/runs/${runId}`, {
        signal,
      });
      if (res.status === 401) {
        setAdminAllowed(false);
        navigate("/login");
        return false;
      }
      if (res.status === 403) {
        setAdminAllowed(false);
        navigate("/");
        return false;
      }
      if (!res.ok) {
        setError(await res.text());
        return false;
      }

      const data = (await res.json()) as { run: Run; tasks: Task[] };
      setSelectedRun(data.run || null);
      setTasks(data.tasks || []);

      void fetchCloneSummary(runId, signal);
      return true;
    } catch (err) {
      if (err instanceof DOMException && err.name === "AbortError") {
        return false;
      }
      setError(String(err));
      return false;
    } finally {
      setRunDetailsLoading(false);
      runDetailsInFlightRef.current = false;
    }
  };

  const refreshRunDetails = async (
    runId: string,
    signal?: AbortSignal,
  ): Promise<boolean> => {
    if (runDetailsInFlightRef.current) return false;
    runDetailsInFlightRef.current = true;
    setRunDetailsLoading(true);
    setError(null);

    try {
      const res = await fetch(`/api/admin/template-scrapes/runs/${runId}`, {
        signal,
      });
      if (res.status === 401) {
        setAdminAllowed(false);
        navigate("/login");
        return false;
      }
      if (res.status === 403) {
        setAdminAllowed(false);
        navigate("/");
        return false;
      }
      if (!res.ok) {
        setError(await res.text());
        return false;
      }

      const data = (await res.json()) as { run: Run; tasks: Task[] };
      setSelectedRun(data.run || null);
      setTasks(data.tasks || []);

      void fetchCloneSummary(runId, signal);
      return true;
    } catch (err) {
      if (err instanceof DOMException && err.name === "AbortError") {
        return false;
      }
      setError(String(err));
      return false;
    } finally {
      setRunDetailsLoading(false);
      runDetailsInFlightRef.current = false;
    }
  };

  const fetchTaskLogs = async (
    taskId: string,
    signal?: AbortSignal,
  ): Promise<boolean> => {
    if (taskLogsInFlightRef.current) return false;
    taskLogsInFlightRef.current = true;
    setTaskLogsLoading(true);
    setError(null);
    setSelectedTaskId(taskId);
    try {
      const res = await fetch(
        `/api/admin/template-scrapes/tasks/${taskId}/logs?limit=200`,
        { signal },
      );
      if (res.status === 401) {
        setAdminAllowed(false);
        navigate("/login");
        return false;
      }
      if (res.status === 403) {
        setAdminAllowed(false);
        navigate("/");
        return false;
      }
      if (!res.ok) {
        setError(await res.text());
        return false;
      }
      const data = (await res.json()) as { logs: LogRow[] };
      setTaskLogs(data.logs || []);
      return true;
    } catch (err) {
      if (err instanceof DOMException && err.name === "AbortError") {
        return false;
      }
      setError(String(err));
      return false;
    } finally {
      setTaskLogsLoading(false);
      taskLogsInFlightRef.current = false;
    }
  };

  const fetchCloneSummary = async (
    runId: string,
    signal?: AbortSignal,
  ): Promise<boolean> => {
    if (!runId) return false;
    if (cloneSummaryInFlightRef.current) return false;
    cloneSummaryInFlightRef.current = true;
    setCloneSummaryLoading(true);
    try {
      const res = await fetch(
        `/api/admin/template-scrapes/runs/${runId}/clone-summary`,
        {
          signal,
        },
      );
      if (res.status === 401) {
        setAdminAllowed(false);
        navigate("/login");
        return false;
      }
      if (res.status === 403) {
        setAdminAllowed(false);
        navigate("/");
        return false;
      }
      if (!res.ok) {
        return false;
      }
      const data = (await res.json()) as CloneSummary;
      setCloneSummary(data || null);
      return true;
    } catch (err) {
      if (err instanceof DOMException && err.name === "AbortError") {
        return false;
      }
      return false;
    } finally {
      setCloneSummaryLoading(false);
      cloneSummaryInFlightRef.current = false;
    }
  };

  const refreshTaskLogs = async (
    taskId: string,
    signal?: AbortSignal,
  ): Promise<boolean> => {
    if (taskLogsInFlightRef.current) return false;
    taskLogsInFlightRef.current = true;
    setTaskLogsLoading(true);
    setError(null);
    try {
      const res = await fetch(
        `/api/admin/template-scrapes/tasks/${taskId}/logs?limit=200`,
        { signal },
      );
      if (res.status === 401) {
        setAdminAllowed(false);
        navigate("/login");
        return false;
      }
      if (res.status === 403) {
        setAdminAllowed(false);
        navigate("/");
        return false;
      }
      if (!res.ok) {
        setError(await res.text());
        return false;
      }
      const data = (await res.json()) as { logs: LogRow[] };
      setTaskLogs(data.logs || []);
      return true;
    } catch (err) {
      if (err instanceof DOMException && err.name === "AbortError") {
        return false;
      }
      setError(String(err));
      return false;
    } finally {
      setTaskLogsLoading(false);
      taskLogsInFlightRef.current = false;
    }
  };

  const createRun = async () => {
    setError(null);
    if (urls.length === 0) {
      setError("Enter at least one URL.");
      return;
    }

    setCreateLoading(true);
    try {
      const res = await fetch("/api/admin/template-scrapes/runs", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          urls,
          concurrency,
          include_media: includeMedia,
        }),
      });

      if (!res.ok) {
        setError(await res.text());
        return;
      }

      const data = (await res.json()) as { run_id: string };
      setRunsOffset(0);
      await fetchRuns();
      if (data.run_id) {
        await fetchRunDetails(data.run_id);
      }
    } finally {
      setCreateLoading(false);
    }
  };

  const cancelRun = async (runId: string) => {
    setError(null);
    setCancelLoading(true);
    try {
      const res = await fetch(
        `/api/admin/template-scrapes/runs/${runId}/cancel`,
        {
          method: "POST",
        },
      );
      if (!res.ok) {
        setError(await res.text());
        return;
      }

      // Cancelling a run should stop log streaming/polling immediately.
      setSelectedTaskId(null);
      setTaskLogs([]);

      await fetchRuns();
      if (selectedRunId === runId) {
        await refreshRunDetails(runId);
      }
    } finally {
      setCancelLoading(false);
    }
  };

  const retryTask = async (taskId: string) => {
    setError(null);
    const res = await fetch(
      `/api/admin/template-scrapes/tasks/${taskId}/retry`,
      {
        method: "POST",
      },
    );
    if (!res.ok) {
      setError(await res.text());
      return;
    }
    if (selectedRunId) {
      await refreshRunDetails(selectedRunId);
    }
  };

  const selectedTask = useMemo(() => {
    if (!selectedTaskId) return null;
    return tasks.find((t) => t.id === selectedTaskId) || null;
  }, [tasks, selectedTaskId]);

  const anyRunActive = useMemo(() => {
    const inList = runs.some(
      (r) => r.status === "RUNNING" || r.status === "PENDING",
    );
    const selectedActive =
      selectedRun?.status === "RUNNING" || selectedRun?.status === "PENDING";
    return inList || Boolean(selectedActive);
  }, [runs, selectedRun?.status]);

  const shouldPollFast = useMemo(() => {
    if (!selectedRunId) return false;
    if (selectedRun?.status?.startsWith("CANCEL")) return false;
    if (selectedRun?.status === "RUNNING") return true;
    if (cloneSummary?.summary.running || cloneSummary?.summary.pending)
      return true;
    return tasks.some(
      (t) =>
        t.status === "RUNNING" ||
        t.status === "PENDING" ||
        t.status === "QUEUED",
    );
  }, [
    selectedRunId,
    selectedRun?.status,
    tasks,
    cloneSummary?.summary.running,
    cloneSummary?.summary.pending,
  ]);

  const shouldPollLogs = useMemo(() => {
    if (!selectedTaskId || !selectedTask) return false;
    if (selectedRun?.status?.startsWith("CANCEL")) return false;
    return (
      selectedTask.status === "RUNNING" ||
      selectedTask.status === "PENDING" ||
      selectedTask.status === "QUEUED"
    );
  }, [selectedTaskId, selectedTask, selectedRun?.status]);

  const shouldPollAnything = useMemo(() => {
    return anyRunActive || shouldPollFast || shouldPollLogs;
  }, [anyRunActive, shouldPollFast, shouldPollLogs]);

  useEffect(() => {
    if (loading || adminChecking || !adminAllowed) return;
    void fetchRuns();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [loading, adminChecking, adminAllowed]);

  // Keep the runs list in sync with filters/sort/pagination.
  // (Avoid calling fetchRuns immediately inside onChange handlers; that can
  // read stale state and show the wrong results for the selected filter.)
  useEffect(() => {
    if (loading || adminChecking || !adminAllowed) return;
    void fetchRuns();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [
    loading,
    adminChecking,
    adminAllowed,
    runsStatusFilter,
    runsSort,
    runsLimit,
    runsOffset,
  ]);

  useEffect(() => {
    pollStateRef.current = {
      anyRunActive,
      shouldPollFast,
      shouldPollLogs,
      shouldPollAnything,
      selectedRunId,
      selectedTaskId,
    };
  }, [
    anyRunActive,
    shouldPollFast,
    shouldPollLogs,
    shouldPollAnything,
    selectedRunId,
    selectedTaskId,
  ]);

  // Live polling so RUNNING -> COMPLETED updates without manual refresh.
  useEffect(() => {
    if (loading || adminChecking || !adminAllowed) return;

    let cancelled = false;
    let timeout: number | null = null;
    let controller: AbortController | null = null;

    const tick = async () => {
      if (cancelled) return;
      pollRunsTickRef.current += 1;

      const {
        anyRunActive: anyActive,
        shouldPollFast: pollFast,
        shouldPollLogs: pollLogs,
        shouldPollAnything: pollAnything,
        selectedRunId: runId,
        selectedTaskId: taskId,
      } = pollStateRef.current;

      // If nothing is active, stop hitting the API (but keep a slow timer alive).
      if (!pollAnything) {
        pollBackoffMsRef.current = 0;
        timeout = window.setTimeout(tick, 15000);
        return;
      }

      controller?.abort();
      controller = new AbortController();

      let ok = true;

      // Keep the runs list fresh while something is running.
      if (anyActive || !runId || pollRunsTickRef.current % 6 === 1) {
        ok = (await fetchRuns(controller.signal)) && ok;
      }

      if (runId && (pollFast || pollLogs)) {
        ok = (await refreshRunDetails(runId, controller.signal)) && ok;
      }

      if (taskId && pollLogs) {
        ok = (await refreshTaskLogs(taskId, controller.signal)) && ok;
      }

      const baseDelayMs = pollFast || pollLogs ? 2500 : 7500;
      if (!ok) {
        const prev = pollBackoffMsRef.current || baseDelayMs;
        pollBackoffMsRef.current = Math.min(prev * 2, 60000);
      } else {
        pollBackoffMsRef.current = 0;
      }

      const nextDelayMs = pollBackoffMsRef.current || baseDelayMs;
      timeout = window.setTimeout(tick, nextDelayMs);
    };

    void tick();

    return () => {
      cancelled = true;
      controller?.abort();
      if (timeout) window.clearTimeout(timeout);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [loading, adminChecking, adminAllowed]);

  if (loading || adminChecking) {
    return (
      <AdminShell isLoading={true}>
        <div className="flex h-full items-center justify-center">
          <div className="h-8 w-8 animate-spin rounded-full border-2 border-white/20 border-t-white" />
        </div>
      </AdminShell>
    );
  }

  if (!adminAllowed) {
    return (
      <AdminShell isLoading={false}>
        <div className="flex h-full items-center justify-center">
          <div className="text-center">
            <h2 className="mb-2 text-xl font-light text-white">
              Access Restricted
            </h2>
            <p className="text-sm text-neutral-500">
              You do not have permission to view this page.
            </p>
          </div>
        </div>
      </AdminShell>
    );
  }

  return (
    <AdminShell isLoading={isPageLoading}>
      <div className="mb-8">
        <h1 className="mb-2 text-4xl font-light text-white">Admin Scrapes</h1>
        <p className="font-light text-neutral-500">
          Create runs to capture full webpages into the template library.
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

      <div className="mb-10 border border-neutral-800 bg-neutral-900/50 p-6">
        <div className="mb-4 text-lg font-light tracking-wide text-white uppercase">
          New Run
        </div>

        <div className="grid gap-4 md:grid-cols-3">
          <div className="md:col-span-2">
            <label className="mb-2 block text-xs font-light text-neutral-400">
              URLs (one per line)
            </label>
            <textarea
              value={urlsText}
              onChange={(e) => setUrlsText(e.target.value)}
              rows={8}
              className="w-full border border-neutral-800 bg-black px-3 py-2 text-sm text-white transition-colors outline-none focus:border-neutral-600"
              placeholder="https://example.com\nhttps://example.com/pricing"
            />
          </div>
          <div>
            <label className="mb-2 block text-xs font-light text-neutral-400">
              Concurrency
            </label>
            <input
              type="number"
              min={1}
              max={25}
              value={concurrency}
              onChange={(e) => setConcurrency(Number(e.target.value))}
              className="w-full border border-neutral-800 bg-black px-3 py-2 text-sm text-white transition-colors outline-none focus:border-neutral-600"
            />

            <label className="mt-4 flex items-center gap-2 text-xs font-light text-neutral-400">
              <input
                type="checkbox"
                checked={includeMedia}
                onChange={(e) => setIncludeMedia(e.target.checked)}
                className="h-4 w-4 border border-neutral-700 bg-black"
              />
              Include images/videos (base64 data is always stripped)
            </label>
            <button
              onClick={createRun}
              disabled={createLoading}
              className={cn(
                "mt-4 w-full border border-neutral-800 bg-neutral-900 px-4 py-2 text-sm font-light text-neutral-200 transition hover:border-neutral-600",
                createLoading
                  ? "cursor-not-allowed opacity-60"
                  : "hover:bg-neutral-800",
              )}
            >
              <span className="inline-flex items-center gap-2">Start Run</span>
            </button>
            <button
              onClick={() => void fetchRuns()}
              disabled={runsLoading}
              className={cn(
                "mt-2 w-full border border-neutral-800 bg-black px-4 py-2 text-sm font-light text-neutral-400 transition hover:border-neutral-600",
                runsLoading
                  ? "cursor-not-allowed opacity-60"
                  : "hover:bg-neutral-900",
              )}
            >
              <span className="inline-flex items-center gap-2">Refresh</span>
            </button>
          </div>
        </div>
      </div>

      <div className="grid gap-6 lg:grid-cols-2">
        <div className="flex h-full flex-col border border-neutral-800 bg-neutral-900/50 p-6">
          <div className="mb-4 text-lg font-light tracking-wide text-white uppercase">
            Runs
          </div>

          <div className="mb-4 grid gap-3 md:grid-cols-3">
            <Dropdown
              label="Status"
              value={runsStatusFilter}
              options={[
                { value: "ALL", label: "All" },
                { value: "ACTIVE", label: "Active" },
                { value: "COMPLETED", label: "Completed" },
                { value: "FAILED", label: "Failed" },
                { value: "CANCELLED", label: "Cancelled" },
              ]}
              onChange={(v) => {
                setRunsStatusFilter(v);
                setRunsOffset(0);
              }}
            />

            <Dropdown
              label="Sort"
              value={runsSort}
              options={[
                { value: "CREATED_DESC", label: "Newest" },
                { value: "CREATED_ASC", label: "Oldest" },
                { value: "MOST_URLS", label: "Most URLs" },
                { value: "MOST_SUCCEEDED", label: "Most Succeeded" },
                { value: "MOST_FAILED", label: "Most Failed" },
              ]}
              onChange={(v) => {
                setRunsSort(v);
                setRunsOffset(0);
              }}
            />

            <Dropdown
              label="Page Size"
              value={runsLimit}
              options={[
                { value: 20, label: "20" },
                { value: 50, label: "50" },
                { value: 100, label: "100" },
              ]}
              onChange={(v) => {
                setRunsLimit(v);
                setRunsOffset(0);
              }}
            />
          </div>

          <div className="mb-4 flex items-center justify-between text-xs text-neutral-500">
            <div>
              {runsTotal !== null
                ? `Showing ${runsOffset + 1}-${Math.min(runsOffset + runsLimit, runsTotal)} of ${runsTotal}`
                : `Showing ${runsOffset + 1}-${runsOffset + runs.length}`}
            </div>
            <div className="flex items-center gap-2">
              <button
                onClick={() => {
                  const next = Math.max(0, runsOffset - runsLimit);
                  setRunsOffset(next);
                }}
                disabled={runsLoading || runsOffset === 0}
                className={cn(
                  "border border-neutral-800 bg-black px-3 py-1 text-neutral-300 transition hover:border-neutral-600",
                  runsLoading || runsOffset === 0
                    ? "cursor-not-allowed opacity-60"
                    : "",
                )}
              >
                Prev
              </button>
              <button
                onClick={() => {
                  const next = runsOffset + runsLimit;
                  setRunsOffset(next);
                }}
                disabled={
                  runsLoading ||
                  (runsTotal !== null
                    ? runsOffset + runs.length >= runsTotal
                    : runs.length < runsLimit)
                }
                className={cn(
                  "border border-neutral-800 bg-black px-3 py-1 text-neutral-300 transition hover:border-neutral-600",
                  runsLoading ||
                    (runsTotal !== null
                      ? runsOffset + runs.length >= runsTotal
                      : runs.length < runsLimit)
                    ? "cursor-not-allowed opacity-60"
                    : "",
                )}
              >
                Next
              </button>
            </div>
          </div>

          <div className="custom-scrollbar max-h-[600px] flex-1 space-y-3 overflow-y-auto">
            {runs.map((r) => (
              <button
                key={r.id}
                onClick={() => fetchRunDetails(r.id)}
                className={cn(
                  "w-full border px-4 py-3 text-left transition",
                  selectedRunId === r.id
                    ? "border-neutral-600 bg-black"
                    : "border-neutral-800 bg-neutral-950 hover:border-neutral-700",
                )}
              >
                <div className="flex items-center justify-between">
                  <div className="font-mono text-sm text-white">
                    {r.id.slice(0, 8)}...
                  </div>
                  <div
                    className={cn(
                      "rounded-full px-2 py-0.5 text-xs font-medium",
                      r.status === "COMPLETED"
                        ? "bg-green-500/10 text-green-400"
                        : r.status === "FAILED"
                          ? "bg-red-500/10 text-red-400"
                          : r.status === "RUNNING"
                            ? "bg-blue-500/10 text-blue-400"
                            : "bg-neutral-800 text-neutral-400",
                    )}
                  >
                    {r.status}
                  </div>
                </div>
                <div className="mt-2 flex gap-3 text-xs text-neutral-500">
                  <span>Total: {r.totalTasks}</span>
                  <span className="text-green-500/70">
                    OK: {r.succeededTasks}
                  </span>
                  <span className="text-red-500/70">Fail: {r.failedTasks}</span>
                </div>
                <div className="mt-1 flex justify-between text-xs text-neutral-600">
                  <span>{new Date(r.createdAt).toLocaleString()}</span>
                  <span>{r.concurrency}x</span>
                </div>
              </button>
            ))}
            {runs.length === 0 ? (
              <div className="py-8 text-center text-sm text-neutral-500">
                No runs found matching filters.
              </div>
            ) : null}
          </div>
        </div>

        <div className="flex h-full flex-col border border-neutral-800 bg-neutral-900/50 p-6">
          <div className="mb-4 flex items-center justify-between">
            <div className="text-lg font-light tracking-wide text-white uppercase">
              Tasks
            </div>
            {selectedRunId ? (
              <div className="flex items-center gap-2">
                <button
                  onClick={() =>
                    navigate(`/admin/clone-monitor/${selectedRunId}`)
                  }
                  className="border border-neutral-800 bg-black px-3 py-2 text-xs font-light text-blue-400 transition hover:border-blue-600 hover:text-blue-300"
                >
                  Clone Monitor
                </button>
                <button
                  onClick={() => cancelRun(selectedRunId)}
                  disabled={
                    cancelLoading ||
                    (selectedRun?.status !== "PENDING" &&
                      selectedRun?.status !== "RUNNING")
                  }
                  className={cn(
                    "border border-neutral-800 bg-black px-3 py-2 text-xs font-light text-neutral-300 transition hover:border-neutral-600",
                    cancelLoading ||
                      (selectedRun?.status !== "PENDING" &&
                        selectedRun?.status !== "RUNNING")
                      ? "cursor-not-allowed opacity-50"
                      : "hover:text-white",
                  )}
                >
                  <span className="inline-flex items-center gap-2">
                    Cancel Run
                  </span>
                </button>
              </div>
            ) : null}
          </div>

          {selectedRun ? (
            <div className="mb-4 space-y-3">
              <div className="flex items-center justify-between text-xs text-neutral-500">
                <span className="font-mono text-neutral-300">
                  {selectedRun.id}
                </span>
                <span>
                  {selectedRun.succeededTasks + selectedRun.failedTasks} /{" "}
                  {selectedRun.totalTasks || 0}
                </span>
              </div>

              {cloneSummary ? (
                <div className="mt-2 flex items-center gap-4 border-t border-neutral-800 pt-2 text-xs">
                  <span className="text-neutral-400">Clone Status:</span>
                  <span className="text-yellow-500">
                    Pending: {cloneSummary.summary.pending}
                  </span>
                  <span className="text-blue-400">
                    Running: {cloneSummary.summary.running}
                  </span>
                  <span className="text-green-400">
                    Done: {cloneSummary.summary.completed}
                  </span>
                  <span className="text-red-400">
                    Fail: {cloneSummary.summary.failed}
                  </span>
                  {cloneSummaryLoading && (
                    <span className="animate-pulse text-neutral-600">...</span>
                  )}
                </div>
              ) : cloneSummaryLoading ? (
                <div className="mb-2 animate-pulse text-xs text-neutral-600">
                  Loading clone summary...
                </div>
              ) : null}

              <div className="h-1.5 w-full overflow-hidden rounded-full bg-neutral-800">
                <div
                  className={cn(
                    "h-full transition-all duration-500",
                    selectedRun.status === "FAILED"
                      ? "bg-red-500"
                      : "bg-blue-500",
                  )}
                  style={{
                    width: `${
                      selectedRun.totalTasks
                        ? Math.min(
                            100,
                            Math.round(
                              ((selectedRun.succeededTasks +
                                selectedRun.failedTasks) /
                                selectedRun.totalTasks) *
                                100,
                            ),
                          )
                        : 0
                    }%`,
                  }}
                />
              </div>
            </div>
          ) : (
            <div className="mb-4 border-b border-neutral-800 pb-4 text-sm text-neutral-500">
              Select a run to view details and tasks.
            </div>
          )}

          {selectedRunId ? (
            <div className="custom-scrollbar max-h-[600px] flex-1 space-y-3 overflow-y-auto pr-1">
              {tasks.map((t) => (
                <div
                  key={t.id}
                  className="border border-neutral-800 bg-black p-4 transition-colors hover:border-neutral-700"
                >
                  <div className="flex items-start justify-between gap-4">
                    <div className="min-w-0 flex-1">
                      <div
                        className="truncate text-sm text-white"
                        title={t.url}
                      >
                        {t.url}
                      </div>
                      <div className="mt-1 flex flex-wrap items-center gap-2 text-xs text-neutral-500">
                        <span
                          className={cn(
                            "rounded px-1.5 py-0.5",
                            t.status === "SUCCEEDED"
                              ? "bg-green-500/10 text-green-400"
                              : t.status === "FAILED"
                                ? "bg-red-500/10 text-red-400"
                                : "bg-neutral-800 text-neutral-400",
                          )}
                        >
                          {t.status}
                        </span>
                        <span>Attempts: {t.attemptCount}</span>
                        {t.websiteTemplateId && (
                          <span className="rounded bg-neutral-900 px-1 font-mono text-neutral-600">
                            TPL: {t.websiteTemplateId.slice(0, 8)}
                          </span>
                        )}
                      </div>
                      {t.error ? (
                        <div className="mt-2 rounded border border-red-900/30 bg-red-950/20 p-2 font-mono text-xs break-all text-red-400">
                          {t.error}
                        </div>
                      ) : null}
                    </div>
                    <div className="flex shrink-0 flex-col gap-2">
                      <button
                        onClick={() => fetchTaskLogs(t.id)}
                        className={cn(
                          "rounded border px-3 py-1.5 text-xs font-light transition",
                          selectedTaskId === t.id
                            ? "border-neutral-600 bg-neutral-800 text-white"
                            : "border-neutral-800 bg-black text-neutral-300 hover:border-neutral-600",
                        )}
                      >
                        Logs
                      </button>
                      {t.status === "FAILED" && (
                        <button
                          onClick={() => retryTask(t.id)}
                          className="rounded border border-neutral-800 bg-neutral-900 px-3 py-1.5 text-xs font-light text-neutral-200 transition hover:border-neutral-600"
                        >
                          Retry
                        </button>
                      )}
                    </div>
                  </div>

                  {selectedTaskId === t.id ? (
                    <div className="mt-3 border-t border-neutral-800 pt-3">
                      <div className="mb-2 flex items-center justify-between">
                        <span className="text-xs font-medium text-neutral-500">
                          Task Logs
                        </span>
                        <button
                          onClick={() => setSelectedTaskId(null)}
                          className="text-[10px] text-neutral-600 hover:text-neutral-400"
                        >
                          Close
                        </button>
                      </div>
                      {taskLogsLoading ? (
                        <div className="flex items-center gap-2 py-2 text-xs text-neutral-500">
                          <span className="h-3 w-3 animate-spin rounded-full border-2 border-white/20 border-t-white" />
                          Loading logs…
                        </div>
                      ) : null}
                      {taskLogs.length ? (
                        <div className="custom-scrollbar max-h-40 space-y-1 overflow-y-auto rounded bg-neutral-950 p-2">
                          {taskLogs.map((l) => (
                            <div
                              key={l.id}
                              className="font-mono text-[10px] text-neutral-400"
                            >
                              <span
                                className={cn(
                                  "mr-1",
                                  l.level === "ERROR"
                                    ? "text-red-400"
                                    : l.level === "WARN"
                                      ? "text-yellow-400"
                                      : "text-blue-400",
                                )}
                              >
                                [{l.level}]
                              </span>
                              <span className="mr-2 text-neutral-600">
                                {new Date(l.createdAt).toLocaleTimeString()}
                              </span>
                              <span className="text-neutral-300">
                                {l.message}
                              </span>
                            </div>
                          ))}
                        </div>
                      ) : (
                        <div className="py-2 text-xs text-neutral-500 italic">
                          No logs found.
                        </div>
                      )}
                    </div>
                  ) : null}
                </div>
              ))}
              {tasks.length === 0 ? (
                <div className="rounded border border-dashed border-neutral-800 bg-neutral-900/30 py-8 text-center text-sm text-neutral-500">
                  No tasks for this run.
                </div>
              ) : null}
            </div>
          ) : (
            <div className="flex flex-1 items-center justify-center text-sm text-neutral-600">
              &larr; Select a run from the list
            </div>
          )}
        </div>
      </div>
    </AdminShell>
  );
}
