import { useEffect, useMemo, useRef, useState } from "react";
import { useNavigate } from "react-router";
import Navbar from "~/components/navbar";
import Footer from "~/components/footer";
import { authClient } from "~/utils/auth-client";
import { cn } from "~/lib/utils";
import { tokens } from "~/styles/tokens";

type Run = {
  id: string;
  status: string;
  concurrency: number;
  totalTasks: number;
  succeededTasks: number;
  failedTasks: number;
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
  const [selectedRunId, setSelectedRunId] = useState<string | null>(null);
  const [selectedRun, setSelectedRun] = useState<Run | null>(null);
  const [tasks, setTasks] = useState<Task[]>([]);
  const [selectedTaskId, setSelectedTaskId] = useState<string | null>(null);
  const [taskLogs, setTaskLogs] = useState<LogRow[]>([]);

  const [urlsText, setUrlsText] = useState("");
  const [concurrency, setConcurrency] = useState(5);
  const [error, setError] = useState<string | null>(null);

  const runsInFlightRef = useRef(false);
  const runDetailsInFlightRef = useRef(false);
  const taskLogsInFlightRef = useRef(false);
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
      const res = await fetch("/api/admin/template-scrapes/runs?limit=50", {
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
      const data = (await res.json()) as { runs: Run[] };
      setRuns(data.runs || []);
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
        body: JSON.stringify({ urls, concurrency }),
      });

      if (!res.ok) {
        setError(await res.text());
        return;
      }

      const data = (await res.json()) as { run_id: string };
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
    return runs.some(
      (r) =>
        r.status === "RUNNING" ||
        r.status === "PENDING" ||
        r.status === "QUEUED",
    );
  }, [runs]);

  const shouldPollFast = useMemo(() => {
    if (!selectedRunId) return false;
    if (selectedRun?.status?.startsWith("CANCEL")) return false;
    if (selectedRun?.status === "RUNNING") return true;
    return tasks.some(
      (t) =>
        t.status === "RUNNING" ||
        t.status === "PENDING" ||
        t.status === "QUEUED",
    );
  }, [selectedRunId, selectedRun?.status, tasks]);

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

      <main className="mx-auto w-full max-w-6xl flex-1 px-6 py-16">
        <div className="mb-8">
          <h1 className="mb-2 text-4xl font-light text-white">Admin Scrapes</h1>
          <p className="font-light text-neutral-500">
            Create runs to capture full webpages into the template library.
          </p>
        </div>

        {error ? (
          <div className="mb-6 border border-red-500/30 bg-red-500/10 p-4 text-sm text-red-200">
            {error}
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
                className="w-full border border-neutral-800 bg-black px-3 py-2 text-sm text-white outline-none"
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
                className="w-full border border-neutral-800 bg-black px-3 py-2 text-sm text-white outline-none"
              />
              <button
                onClick={createRun}
                disabled={createLoading}
                className={cn(
                  "mt-4 w-full border border-neutral-800 bg-neutral-900 px-4 py-2 text-sm font-light text-neutral-200 transition hover:border-neutral-600",
                  createLoading ? "opacity-60" : "",
                )}
              >
                <span className="inline-flex items-center gap-2">
                  {createLoading ? (
                    <span className="h-4 w-4 animate-spin rounded-full border-2 border-white/20 border-t-white" />
                  ) : null}
                  Start Run
                </span>
              </button>
              <button
                onClick={() => void fetchRuns()}
                disabled={runsLoading}
                className={cn(
                  "mt-2 w-full border border-neutral-800 bg-black px-4 py-2 text-sm font-light text-neutral-400 transition hover:border-neutral-600",
                  runsLoading ? "opacity-60" : "",
                )}
              >
                <span className="inline-flex items-center gap-2">
                  {runsLoading ? (
                    <span className="h-4 w-4 animate-spin rounded-full border-2 border-white/20 border-t-white" />
                  ) : null}
                  Refresh
                </span>
              </button>
            </div>
          </div>
        </div>

        <div className="grid gap-6 lg:grid-cols-2">
          <div className="border border-neutral-800 bg-neutral-900/50 p-6">
            <div className="mb-4 text-lg font-light tracking-wide text-white uppercase">
              Runs
            </div>
            <div className="space-y-3">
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
                    <div className="text-sm text-white">{r.id}</div>
                    <div className="text-xs text-neutral-400">{r.status}</div>
                  </div>
                  <div className="mt-2 text-xs text-neutral-500">
                    total={r.totalTasks} ok={r.succeededTasks} fail=
                    {r.failedTasks} concurrency={r.concurrency}
                  </div>
                </button>
              ))}
              {runs.length === 0 ? (
                <div className="text-sm text-neutral-500">No runs yet.</div>
              ) : null}
            </div>
          </div>

          <div className="border border-neutral-800 bg-neutral-900/50 p-6">
            <div className="mb-4 flex items-center justify-between">
              <div className="text-lg font-light tracking-wide text-white uppercase">
                Tasks
              </div>
              {selectedRunId ? (
                <button
                  onClick={() => cancelRun(selectedRunId)}
                  disabled={cancelLoading}
                  className="border border-neutral-800 bg-black px-3 py-2 text-xs font-light text-neutral-300 transition hover:border-neutral-600"
                >
                  <span className="inline-flex items-center gap-2">
                    {cancelLoading ? (
                      <span className="h-3 w-3 animate-spin rounded-full border-2 border-white/20 border-t-white" />
                    ) : null}
                    Cancel Run
                  </span>
                </button>
              ) : null}
            </div>

            {selectedRun ? (
              <div className="mb-4">
                <div className="mb-2 flex items-center justify-between text-xs text-neutral-500">
                  <span>{selectedRun.status}</span>
                  <span>
                    {selectedRun.succeededTasks + selectedRun.failedTasks}/
                    {selectedRun.totalTasks || 0}
                  </span>
                </div>
                <div className="h-1 w-full overflow-hidden bg-neutral-800">
                  <div
                    className="h-1 bg-neutral-200"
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
            ) : null}

            {selectedRunId ? (
              <div className="space-y-3">
                {runDetailsLoading ? (
                  <div className="flex items-center gap-2 text-xs text-neutral-500">
                    <span className="h-3 w-3 animate-spin rounded-full border-2 border-white/20 border-t-white" />
                    Loading tasks…
                  </div>
                ) : null}
                {tasks.map((t) => (
                  <div
                    key={t.id}
                    className="border border-neutral-800 bg-black p-4"
                  >
                    <div className="flex items-start justify-between gap-4">
                      <div>
                        <div className="text-sm break-all text-white">
                          {t.url}
                        </div>
                        <div className="mt-1 text-xs text-neutral-500">
                          {t.status} • attempts={t.attemptCount}
                          {t.websiteTemplateId
                            ? ` • template=${t.websiteTemplateId}`
                            : ""}
                        </div>
                        {t.error ? (
                          <div className="mt-2 text-xs break-all text-red-300">
                            {t.error}
                          </div>
                        ) : null}
                      </div>
                      <div className="flex flex-col gap-2">
                        <button
                          onClick={() => fetchTaskLogs(t.id)}
                          className={cn(
                            "border px-3 py-2 text-xs font-light transition",
                            selectedTaskId === t.id
                              ? "border-neutral-600 bg-neutral-900 text-white"
                              : "border-neutral-800 bg-black text-neutral-300 hover:border-neutral-600",
                          )}
                        >
                          Logs
                        </button>
                        {t.status === "FAILED" ? (
                          <button
                            onClick={() => retryTask(t.id)}
                            className="border border-neutral-800 bg-neutral-900 px-3 py-2 text-xs font-light text-neutral-200 transition hover:border-neutral-600"
                          >
                            Retry
                          </button>
                        ) : null}
                      </div>
                    </div>

                    {selectedTaskId === t.id ? (
                      <div className="mt-3 border-t border-neutral-800 pt-3">
                        {taskLogsLoading ? (
                          <div className="mb-2 flex items-center gap-2 text-xs text-neutral-500">
                            <span className="h-3 w-3 animate-spin rounded-full border-2 border-white/20 border-t-white" />
                            Loading logs…
                          </div>
                        ) : null}
                        {taskLogs.length ? (
                          <div className="space-y-2">
                            {taskLogs.map((l) => (
                              <div
                                key={l.id}
                                className="text-xs text-neutral-400"
                              >
                                <span className="text-neutral-500">
                                  [{l.level}]
                                </span>{" "}
                                {l.message}
                              </div>
                            ))}
                          </div>
                        ) : (
                          <div className="text-xs text-neutral-500">
                            No logs.
                          </div>
                        )}
                      </div>
                    ) : null}
                  </div>
                ))}
                {tasks.length === 0 ? (
                  <div className="text-sm text-neutral-500">
                    No tasks for this run.
                  </div>
                ) : null}
              </div>
            ) : (
              <div className="text-sm text-neutral-500">
                Select a run to view tasks.
              </div>
            )}
          </div>
        </div>
      </main>

      <Footer />
    </div>
  );
}
