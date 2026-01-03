import { useEffect, useRef, useState } from "react";
import { useNavigate, useParams } from "react-router";
import { authClient } from "~/utils/auth-client";
import { cn } from "~/lib/utils";
import { AdminShell } from "~/components/admin/admin-shell";

function sanitizeLogMessage(message: string): string | null {
  // Hide orchestration-only tags from the UI.
  const stripped = message
    .replace(/<template_id>[^<]*<\/template_id>/g, "")
    .trim();
  return stripped.length > 0 ? stripped : null;
}

type CloneStatus = {
  template_id: string;
  status: string;
  started_at: string | null;
  completed_at: string | null;
  error: string | null;
  components_count: number;
  components: {
    id: string;
    file_path: string;
    file_type: string;
    order: number;
    description: string | null;
  }[];
};

type ComponentFile = {
  id: string;
  file_path: string;
  content: string;
  file_type: string;
  order: number;
  description: string | null;
};

type RunCloneSummary = {
  templates: {
    id: string;
    label: string;
    clone_status: string;
    clone_error: string | null;
    components_count: number;
    task_id?: string | null;
    // New fields for detailed info
    has_html: boolean;
    html_size_bytes: number;
    component_types: Record<string, number>; // e.g. {"tsx": 5, "css": 1}
  }[];
  summary: {
    total: number;
    pending: number;
    running: number;
    completed: number;
    failed: number;
    not_started: number;
    total_components: number;
  };
  scrape_tasks_summary?: {
    total_tasks: number;
    pending: number;
    running: number;
    completed: number;
    failed: number;
    cancelled: number;
    succeeded_templates: number;
  };
};

type LiveLog = {
  id: string;
  level: string;
  message: string;
  createdAt: string;
  taskId?: string | null;
};

type DisplayLogItem =
  | { type: "log"; log: LiveLog; message: string }
  | { type: "thinking"; id: string; logs: { log: LiveLog; message: string }[] };

export function meta() {
  return [{ title: "Clone Agent Monitor - Lua Admin" }];
}

export default function AdminCloneMonitor() {
  const navigate = useNavigate();
  const { runId } = useParams<{ runId?: string }>();
  const { data: session, isPending } = authClient.useSession();

  const [loading, setLoading] = useState(true);
  const [adminAllowed, setAdminAllowed] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Clone summary for a run
  const [cloneSummary, setCloneSummary] = useState<RunCloneSummary | null>(
    null,
  );
  const [summaryLoading, setSummaryLoading] = useState(false);

  // Live logs
  const [liveLogs, setLiveLogs] = useState<LiveLog[]>([]);
  const [lastLogId, setLastLogId] = useState<string | null>(null);
  const [liveLogsLoading, setLiveLogsLoading] = useState(false);
  const [runStatus, setRunStatus] = useState<string | null>(null);

  // Collapse noisy "thinking" debug lines by default.
  const [expandedThinkingGroups, setExpandedThinkingGroups] = useState<
    Record<string, boolean>
  >({});

  // Allow expanding long single log messages.
  const [expandedLogMessages, setExpandedLogMessages] = useState<
    Record<string, boolean>
  >({});

  // Keep the latest cursor available to the polling interval.
  // Otherwise, setInterval() captures a stale `lastLogId` and re-fetches the same logs forever.
  const lastLogIdRef = useRef<string | null>(null);
  useEffect(() => {
    lastLogIdRef.current = lastLogId;
  }, [lastLogId]);

  // Selected template for detailed view
  const [selectedTemplateId, setSelectedTemplateId] = useState<string | null>(
    null,
  );
  const [selectedCloneStatus, setSelectedCloneStatus] =
    useState<CloneStatus | null>(null);
  const [components, setComponents] = useState<ComponentFile[]>([]);
  const [componentsLoading, setComponentsLoading] = useState(false);

  // Selected component code view
  const [selectedComponentId, setSelectedComponentId] = useState<string | null>(
    null,
  );

  // Polling control
  const pollIntervalRef = useRef<ReturnType<typeof setInterval> | null>(null);
  const isPollingRef = useRef(false);

  // Check auth
  useEffect(() => {
    if (isPending) return;
    if (!session?.user) {
      navigate("/login");
      return;
    }
    setLoading(false);
  }, [session, isPending, navigate]);

  // Verify admin access
  useEffect(() => {
    if (loading) return;

    const verifyAdmin = async () => {
      try {
        const res = await fetch("/api/admin/template-scrapes/runs?limit=1");
        if (res.status === 403) {
          navigate("/");
          return;
        }
        if (res.status === 401) {
          navigate("/login");
          return;
        }
        setAdminAllowed(true);
      } catch {
        setError("Failed to verify admin access");
      }
    };

    void verifyAdmin();
  }, [loading, navigate]);

  // Fetch clone summary for a run
  const fetchCloneSummary = async () => {
    if (!runId) return;
    setSummaryLoading(true);
    try {
      const res = await fetch(
        `/api/admin/template-scrapes/runs/${runId}/clone-summary`,
      );
      if (!res.ok) {
        setError(await res.text());
        return;
      }
      const data = (await res.json()) as RunCloneSummary;
      setCloneSummary(data);
    } catch (err) {
      setError(String(err));
    } finally {
      setSummaryLoading(false);
    }
  };

  // Fetch live logs (incremental)
  const fetchLiveLogs = async () => {
    if (!runId) return;
    if (isPollingRef.current) return;
    isPollingRef.current = true;
    setLiveLogsLoading(true);
    try {
      const params = new URLSearchParams();
      params.set("limit", "50");
      const cursor = lastLogIdRef.current;
      if (cursor) params.set("since_id", cursor);

      const res = await fetch(
        `/api/admin/template-scrapes/runs/${runId}/live?${params}`,
      );
      if (!res.ok) return;

      const data = (await res.json()) as {
        logs: LiveLog[];
        run_status: string | null;
        last_log_id: string | null;
      };

      if (data.logs.length > 0) {
        setLiveLogs((prev) => [...prev, ...data.logs]);
        setLastLogId(data.last_log_id);
      }
      setRunStatus(data.run_status);
    } catch {
      // Ignore polling errors
    } finally {
      setLiveLogsLoading(false);
      isPollingRef.current = false;
    }
  };

  // Fetch template clone status
  const fetchTemplateCloneStatus = async (templateId: string) => {
    setComponentsLoading(true);
    setSelectedTemplateId(templateId);
    setSelectedComponentId(null);
    setComponents([]);
    try {
      const res = await fetch(
        `/api/admin/template-scrapes/templates/${templateId}/clone-status`,
      );
      if (!res.ok) {
        setError(await res.text());
        return;
      }
      const data = (await res.json()) as CloneStatus;
      setSelectedCloneStatus(data);

      // Fetch component contents for terminal states (COMPLETED or FAILED may have partial components)
      if (data.status === "COMPLETED" || data.status === "FAILED") {
        await fetchComponents(templateId);
      }
    } catch (err) {
      setError(String(err));
    } finally {
      setComponentsLoading(false);
    }
  };

  // Refresh the currently selected template status (used by polling).
  // This avoids the "clicked while RUNNING" problem where the right panel never updates.
  const refreshSelectedTemplate = async () => {
    if (!selectedTemplateId) return;
    try {
      const res = await fetch(
        `/api/admin/template-scrapes/templates/${selectedTemplateId}/clone-status`,
      );
      if (!res.ok) return;
      const data = (await res.json()) as CloneStatus;
      setSelectedCloneStatus(data);

      // Load file contents for terminal states (FAILED may have partial components)
      if (
        (data.status === "COMPLETED" || data.status === "FAILED") &&
        components.length === 0
      ) {
        await fetchComponents(selectedTemplateId);
      }
    } catch {
      // ignore
    }
  };

  // Fetch component files
  const fetchComponents = async (templateId: string) => {
    setComponentsLoading(true);
    try {
      const res = await fetch(
        `/api/admin/template-scrapes/templates/${templateId}/components`,
      );
      if (!res.ok) {
        setError(await res.text());
        return;
      }
      const data = (await res.json()) as { components: ComponentFile[] };
      setComponents(data.components);
    } catch (err) {
      setError(String(err));
    } finally {
      setComponentsLoading(false);
    }
  };

  // Start clone agent manually
  const startClone = async (templateId: string) => {
    try {
      const res = await fetch(
        `/api/admin/template-scrapes/templates/${templateId}/clone-start`,
        {
          method: "POST",
        },
      );
      if (!res.ok) {
        setError(await res.text());
        return;
      }
      // Refresh status
      await fetchTemplateCloneStatus(templateId);
      await fetchCloneSummary();
    } catch (err) {
      setError(String(err));
    }
  };

  // Retry failed clone
  const retryClone = async (templateId: string) => {
    try {
      const taskIdForTemplate =
        cloneSummary?.templates.find((t) => t.id === templateId)?.task_id ??
        null;
      const res = await fetch(
        `/api/admin/template-scrapes/templates/${templateId}/clone-retry`,
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ run_id: runId, task_id: taskIdForTemplate }),
        },
      );
      if (!res.ok) {
        setError(await res.text());
        return;
      }
      // Refresh status
      await fetchTemplateCloneStatus(templateId);
      await fetchCloneSummary();
    } catch (err) {
      setError(String(err));
    }
  };

  // Continue failed clone from last checkpoint (no delete)
  const continueClone = async (templateId: string) => {
    try {
      const taskIdForTemplate =
        cloneSummary?.templates.find((t) => t.id === templateId)?.task_id ??
        null;
      const res = await fetch(
        `/api/admin/template-scrapes/templates/${templateId}/clone-continue`,
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ run_id: runId, task_id: taskIdForTemplate }),
        },
      );
      if (!res.ok) {
        setError(await res.text());
        return;
      }
      await fetchTemplateCloneStatus(templateId);
      await fetchCloneSummary();
    } catch (err) {
      setError(String(err));
    }
  };

  // Initial load
  useEffect(() => {
    if (!adminAllowed || !runId) return;

    void fetchCloneSummary();
    void fetchLiveLogs();
  }, [adminAllowed, runId]);

  // Polling for live updates
  useEffect(() => {
    if (!adminAllowed || !runId) return;

    // Poll every 5 seconds while run is active
    pollIntervalRef.current = setInterval(() => {
      // Check if there's anything still running that needs polling
      const hasActiveWork =
        runStatus === "RUNNING" ||
        runStatus === "PENDING" ||
        cloneSummary?.summary.running ||
        cloneSummary?.summary.pending;

      if (!hasActiveWork) {
        // All work is in terminal state - stop polling
        return;
      }

      void fetchLiveLogs();
      void fetchCloneSummary();

      // Keep the right panel live for the selected template.
      void refreshSelectedTemplate();
    }, 5000);

    return () => {
      if (pollIntervalRef.current) {
        clearInterval(pollIntervalRef.current);
      }
    };
  }, [
    adminAllowed,
    runId,
    runStatus,
    cloneSummary?.summary.running,
    cloneSummary?.summary.pending,
    selectedTemplateId,
    components.length,
  ]);

  // Auto-scroll logs
  const logsEndRef = useRef<HTMLDivElement>(null);
  useEffect(() => {
    logsEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [liveLogs]);

  const isPageLoading =
    loading || summaryLoading || liveLogsLoading || componentsLoading;

  if (loading || isPending) {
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

  const selectedComponent = components.find(
    (c) => c.id === selectedComponentId,
  );

  return (
    <AdminShell isLoading={isPageLoading}>
      <div className="mb-8 flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-light tracking-wide">
            Clone Agent Monitor
          </h1>
          {runId && (
            <p className="mt-1 text-sm text-neutral-500">Run: {runId}</p>
          )}
        </div>
        <div className="flex items-center gap-4">
          {runStatus && (
            <span
              className={cn(
                "px-3 py-1 text-xs font-medium tracking-wider uppercase",
                runStatus === "RUNNING" && "bg-blue-500/20 text-blue-400",
                runStatus === "COMPLETED" && "bg-green-500/20 text-green-400",
                runStatus === "FAILED" && "bg-red-500/20 text-red-400",
                runStatus === "PENDING" && "bg-yellow-500/20 text-yellow-400",
              )}
            >
              {runStatus}
            </span>
          )}
          <button
            onClick={() => navigate("/admin/scrapes")}
            className="border border-neutral-800 bg-black px-4 py-2 text-sm text-neutral-300 transition hover:border-neutral-600"
          >
            ← Back to Scrapes
          </button>
        </div>
      </div>

      {error && (
        <div className="mb-6 flex items-center justify-between border border-red-500/30 bg-red-500/10 p-4 text-sm text-red-400">
          <span>{error}</span>
          <button
            onClick={() => setError(null)}
            className="text-red-400 hover:text-red-300"
          >
            ✕
          </button>
        </div>
      )}

      {/* Summary Stats */}
      {cloneSummary && (
        <div className="mb-8 grid grid-cols-2 gap-4 md:grid-cols-4 lg:grid-cols-6">
          <div className="border border-neutral-800 bg-neutral-900/50 p-4">
            <div className="text-2xl font-light">
              {cloneSummary.summary.total}
            </div>
            <div className="text-xs text-neutral-500">Clonable Templates</div>
          </div>
          <div className="border border-neutral-800 bg-neutral-900/50 p-4">
            <div className="text-2xl font-light text-blue-300">
              {cloneSummary.summary.total_components}
            </div>
            <div className="text-xs text-neutral-500">Total Components</div>
          </div>

          {cloneSummary.scrape_tasks_summary && (
            <>
              <div className="border border-neutral-800 bg-neutral-900/50 p-4">
                <div className="text-2xl font-light">
                  {cloneSummary.scrape_tasks_summary.total_tasks}
                </div>
                <div className="text-xs text-neutral-500">
                  Total Scrape Tasks
                </div>
              </div>
              <div className="border border-neutral-800 bg-neutral-900/50 p-4">
                <div className="text-2xl font-light text-yellow-400">
                  {cloneSummary.scrape_tasks_summary.pending}
                </div>
                <div className="text-xs text-neutral-500">Pending Scrapes</div>
              </div>
              <div className="border border-neutral-800 bg-neutral-900/50 p-4">
                <div className="text-2xl font-light text-blue-400">
                  {cloneSummary.scrape_tasks_summary.running}
                </div>
                <div className="text-xs text-neutral-500">Running Scrapes</div>
              </div>
              <div className="border border-neutral-800 bg-neutral-900/50 p-4">
                <div className="text-2xl font-light text-green-400">
                  {cloneSummary.scrape_tasks_summary.succeeded_templates}
                </div>
                <div className="text-xs text-neutral-500">
                  Succeeded Scrapes
                </div>
              </div>
              <div className="border border-neutral-800 bg-neutral-900/50 p-4">
                <div className="text-2xl font-light text-red-400">
                  {cloneSummary.scrape_tasks_summary.failed}
                </div>
                <div className="text-xs text-neutral-500">Failed Scrapes</div>
              </div>
            </>
          )}

          <div className="border border-neutral-800 bg-neutral-900/50 p-4">
            <div className="text-2xl font-light text-yellow-400">
              {cloneSummary.summary.pending}
            </div>
            <div className="text-xs text-neutral-500">Pending Clones</div>
          </div>
          <div className="border border-neutral-800 bg-neutral-900/50 p-4">
            <div className="text-2xl font-light text-blue-400">
              {cloneSummary.summary.running}
            </div>
            <div className="text-xs text-neutral-500">Running Clones</div>
          </div>
          <div className="border border-neutral-800 bg-neutral-900/50 p-4">
            <div className="text-2xl font-light text-green-400">
              {cloneSummary.summary.completed}
            </div>
            <div className="text-xs text-neutral-500">Completed Clones</div>
          </div>
          <div className="border border-neutral-800 bg-neutral-900/50 p-4">
            <div className="text-2xl font-light text-red-400">
              {cloneSummary.summary.failed}
            </div>
            <div className="text-xs text-neutral-500">Failed Clones</div>
          </div>
          <div className="border border-neutral-800 bg-neutral-900/50 p-4">
            <div className="text-2xl font-light text-neutral-500">
              {cloneSummary.summary.not_started}
            </div>
            <div className="text-xs text-neutral-500">Not Started Clones</div>
          </div>
        </div>
      )}
      <div className="grid gap-6 lg:grid-cols-2">
        {/* Left: Templates List */}
        <div className="flex h-[600px] flex-col border border-neutral-800 bg-neutral-900/50 p-6">
          <h2 className="mb-4 text-lg font-light">Templates</h2>

          <div className="custom-scrollbar flex-1 space-y-2 overflow-y-auto pr-2">
            {cloneSummary?.templates.map((t) => {
              // Format HTML size
              const formatBytes = (bytes: number) => {
                if (bytes < 1024) return `${bytes} B`;
                if (bytes < 1024 * 1024)
                  return `${(bytes / 1024).toFixed(1)} KB`;
                return `${(bytes / 1024 / 1024).toFixed(1)} MB`;
              };

              // Get component type summary
              const componentTypes = t.component_types || {};
              const tsxCount = componentTypes["tsx"] || 0;
              const cssCount = componentTypes["css"] || 0;
              const otherCount =
                Object.values(componentTypes).reduce((a, b) => a + b, 0) -
                tsxCount -
                cssCount;

              return (
                <div
                  key={t.id}
                  onClick={() => fetchTemplateCloneStatus(t.id)}
                  className={cn(
                    "cursor-pointer border p-3 transition",
                    selectedTemplateId === t.id
                      ? "border-neutral-600 bg-black"
                      : "border-neutral-800 bg-neutral-950 hover:border-neutral-700",
                  )}
                >
                  <div className="flex items-center justify-between">
                    <div className="truncate text-sm font-medium text-neutral-300">
                      {t.label}
                    </div>
                    <span
                      className={cn(
                        "ml-2 shrink-0 rounded px-2 py-0.5 text-[10px] font-medium uppercase",
                        t.clone_status === "COMPLETED" &&
                          "bg-green-500/10 text-green-400",
                        t.clone_status === "RUNNING" &&
                          "bg-blue-500/10 text-blue-400",
                        t.clone_status === "PENDING" &&
                          "bg-yellow-500/10 text-yellow-400",
                        t.clone_status === "FAILED" &&
                          "bg-red-500/10 text-red-400",
                        t.clone_status === "NOT_STARTED" &&
                          "bg-neutral-800 text-neutral-400",
                      )}
                    >
                      {t.clone_status}
                    </span>
                  </div>

                  {/* Source Info Row */}
                  <div className="mt-2 flex items-center gap-3 text-[10px]">
                    {t.has_html ? (
                      <span className="flex items-center gap-1 text-green-500">
                        <span>✓ HTML</span>
                        <span className="text-neutral-600">
                          ({formatBytes(t.html_size_bytes)})
                        </span>
                      </span>
                    ) : (
                      <span className="text-red-400">✗ No HTML</span>
                    )}
                  </div>

                  {/* Components Info Row */}
                  <div className="mt-1 flex items-center gap-2 text-[10px]">
                    {t.components_count > 0 ? (
                      <>
                        <span className="font-medium text-blue-400">
                          {t.components_count} components
                        </span>
                        <span className="text-neutral-600">
                          ({tsxCount > 0 && `${tsxCount} tsx`}
                          {cssCount > 0 && `, ${cssCount} css`}
                          {otherCount > 0 && `, ${otherCount} other`})
                        </span>
                      </>
                    ) : (
                      <span className="text-neutral-500">
                        No components yet
                      </span>
                    )}
                  </div>

                  {/* Error Row */}
                  {t.clone_error && (
                    <div className="mt-1 text-[10px]">
                      <span
                        className="block max-w-full truncate text-red-400"
                        title={t.clone_error}
                      >
                        ⚠{" "}
                        {t.clone_error.length > 80
                          ? t.clone_error.slice(0, 80) + "..."
                          : t.clone_error}
                      </span>
                    </div>
                  )}
                </div>
              );
            })}
            {cloneSummary?.templates.length === 0 && (
              <div className="px-4 py-8 text-center text-sm text-neutral-500">
                {runStatus === "RUNNING" || runStatus === "PENDING" ? (
                  <div className="flex flex-col items-center gap-2">
                    <div className="h-4 w-4 animate-spin rounded-full border-2 border-neutral-600 border-t-neutral-400" />
                    <p>Scraping in progress...</p>
                    <p className="text-xs text-neutral-600">
                      Templates will appear here once analysis is complete.
                    </p>
                  </div>
                ) : (
                  "No templates found for this run."
                )}
              </div>
            )}
          </div>
        </div>
        {/* Right: Template Details / Components */}
        <div className="flex h-[600px] flex-col border border-neutral-800 bg-neutral-900/50 p-6">
          <h2 className="mb-4 text-lg font-light">
            {selectedTemplateId ? "Template Details" : "Select a Template"}
          </h2>

          <div className="custom-scrollbar flex-1 overflow-y-auto pr-2">
            {selectedCloneStatus ? (
              <div className="space-y-6">
                <div className="flex items-center justify-between border border-neutral-800 bg-black p-4">
                  <div className="flex items-center gap-4">
                    <span
                      className={cn(
                        "rounded px-3 py-1 text-xs font-medium uppercase",
                        selectedCloneStatus.status === "COMPLETED" &&
                          "bg-green-500/10 text-green-400",
                        selectedCloneStatus.status === "RUNNING" &&
                          "bg-blue-500/10 text-blue-400",
                        selectedCloneStatus.status === "PENDING" &&
                          "bg-yellow-500/10 text-yellow-400",
                        selectedCloneStatus.status === "FAILED" &&
                          "bg-red-500/10 text-red-400",
                      )}
                    >
                      {selectedCloneStatus.status}
                    </span>

                    {selectedCloneStatus.status === "FAILED" && (
                      <div className="flex items-center gap-2">
                        <button
                          onClick={() =>
                            continueClone(selectedCloneStatus.template_id)
                          }
                          className="border border-blue-500/30 bg-blue-500/10 px-3 py-1 text-xs text-blue-300 transition-colors hover:border-blue-400/60"
                        >
                          Continue
                        </button>
                        <button
                          onClick={() =>
                            retryClone(selectedCloneStatus.template_id)
                          }
                          className="border border-red-500/30 bg-red-500/10 px-3 py-1 text-xs text-red-400 transition-colors hover:border-red-400/60"
                        >
                          Restart
                        </button>
                      </div>
                    )}

                    {selectedCloneStatus.status === "NOT_STARTED" && (
                      <button
                        onClick={() =>
                          startClone(selectedCloneStatus.template_id)
                        }
                        className="border border-neutral-700 bg-black px-3 py-1 text-xs transition-colors hover:border-neutral-500"
                      >
                        Start Clone
                      </button>
                    )}
                  </div>

                  <div className="space-y-1 text-right text-xs text-neutral-500">
                    {selectedCloneStatus.started_at && (
                      <div>
                        Started:{" "}
                        {new Date(
                          selectedCloneStatus.started_at,
                        ).toLocaleTimeString()}
                      </div>
                    )}
                    {selectedCloneStatus.completed_at && (
                      <div>
                        Completed:{" "}
                        {new Date(
                          selectedCloneStatus.completed_at,
                        ).toLocaleTimeString()}
                      </div>
                    )}
                  </div>
                </div>

                {selectedCloneStatus.error && (
                  <div className="border border-red-500/30 bg-red-500/10 p-3 font-mono text-xs break-words text-red-400">
                    {selectedCloneStatus.error}
                  </div>
                )}

                {/* Component Files */}
                {components.length > 0 && (
                  <div className="mt-6">
                    <div className="mb-3 flex items-center justify-between">
                      <h3 className="text-sm font-medium text-neutral-300">
                        Generated Files ({components.length})
                      </h3>
                      <div className="flex items-center gap-2">
                        <button
                          onClick={async () => {
                            if (!selectedTemplateId) return;
                            try {
                              const res = await fetch(
                                `/api/admin/template-scrapes/templates/${selectedTemplateId}/download-next-app`,
                              );
                              if (!res.ok) {
                                setError(await res.text());
                                return;
                              }
                              const blob = await res.blob();
                              const url = URL.createObjectURL(blob);

                              const contentDisposition =
                                res.headers.get("content-disposition") || "";
                              const match =
                                contentDisposition.match(/filename=([^;]+)/i);
                              const filename = match?.[1]
                                ? match[1].replace(/(^\"|\"$)/g, "")
                                : `template-${selectedTemplateId.slice(-8)}-next.tar.gz`;

                              const a = document.createElement("a");
                              a.href = url;
                              a.download = filename;
                              a.click();
                              URL.revokeObjectURL(url);
                            } catch (err) {
                              setError(String(err));
                            }
                          }}
                          className="border border-neutral-700 bg-black px-2 py-1 text-xs transition-colors hover:border-neutral-500"
                        >
                          ⬇️ Next.js App
                        </button>
                      </div>
                    </div>
                    <div className="grid grid-cols-1 gap-1">
                      {components.map((c) => (
                        <button
                          key={c.id}
                          onClick={() => setSelectedComponentId(c.id)}
                          className={cn(
                            "group flex items-center justify-between border p-2 text-left text-sm transition",
                            selectedComponentId === c.id
                              ? "border-blue-500/50 bg-blue-500/10"
                              : "border-neutral-800 bg-black hover:border-neutral-700",
                          )}
                        >
                          <div className="flex items-center gap-2 overflow-hidden">
                            <span
                              className={cn(
                                "rounded px-1.5 py-0.5 text-[10px]",
                                c.file_type === "tsx"
                                  ? "bg-blue-500/10 text-blue-400"
                                  : "bg-neutral-800 text-neutral-400",
                              )}
                            >
                              {c.file_type}
                            </span>
                            <span className="truncate font-mono text-xs text-neutral-300">
                              {c.file_path}
                            </span>
                          </div>
                          <span className="text-[10px] text-neutral-600 group-hover:text-neutral-500">
                            #{c.order}
                          </span>
                        </button>
                      ))}
                    </div>
                  </div>
                )}
              </div>
            ) : (
              <div className="flex h-full items-center justify-center text-sm text-neutral-500">
                Select a template from the list on the left
              </div>
            )}
          </div>
        </div>
      </div>

      {/* Full-Width Code Viewer */}
      {selectedComponent && (
        <div className="mx-auto mt-6 max-w-7xl border border-neutral-800">
          <div className="flex items-center justify-between border-b border-neutral-800 bg-neutral-900/50 px-4 py-3">
            <div className="flex items-center gap-3">
              <span className="font-mono text-sm font-medium text-white">
                {selectedComponent.file_path}
              </span>
              <span className="ml-1 border-l border-neutral-700 pl-3 text-xs text-neutral-500">
                {selectedComponent.content.length.toLocaleString()} chars
              </span>
              {selectedComponent.description && (
                <span className="max-w-md truncate text-xs text-neutral-500 italic">
                  — {selectedComponent.description}
                </span>
              )}
            </div>
            <div className="flex items-center gap-3">
              <button
                onClick={() => {
                  navigator.clipboard.writeText(selectedComponent.content);
                }}
                className="border border-neutral-700 bg-black px-3 py-1.5 text-xs transition-colors hover:border-neutral-500"
              >
                📋 Copy
              </button>
              <button
                onClick={() => setSelectedComponentId(null)}
                className="p-1 text-neutral-500 hover:text-white"
              >
                ✕
              </button>
            </div>
          </div>
          <div className="relative">
            <pre className="custom-scrollbar max-h-[500px] overflow-auto bg-[#0d1117] p-4 text-sm leading-relaxed">
              <code className="font-mono text-neutral-300">
                {selectedComponent.content}
              </code>
            </pre>
          </div>
        </div>
      )}

      {/* Live Logs */}
      <div className="mx-auto mt-8 max-w-7xl border border-neutral-800 bg-neutral-900/30 p-6">
        <div className="mb-4 flex items-center justify-between">
          <h2 className="text-lg font-light">Live Logs</h2>
          <div className="flex items-center gap-4">
            {liveLogsLoading && (
              <span className="flex items-center gap-2 text-xs text-neutral-500">
                <span className="h-2 w-2 animate-pulse rounded-full bg-green-500" />
                Streaming…
              </span>
            )}
            <button
              onClick={() => {
                setLiveLogs([]);
                setLastLogId(null);
              }}
              className="text-xs text-neutral-500 transition-colors hover:text-white"
            >
              Clear Logs
            </button>
          </div>
        </div>

        <div className="custom-scrollbar max-h-[400px] overflow-y-auto rounded border border-neutral-800 bg-black p-4 font-mono text-xs">
          {liveLogs.length === 0 ? (
            <div className="py-8 text-center text-neutral-600">
              Waiting for logs...
            </div>
          ) : (
            (() => {
              const isThinkingLine = (msg: string, level: string) => {
                if (!msg) return false;
                // Clone agent emits "💭 MODEL_THINKING ..." debug lines with actual thinking content.
                return (
                  level === "DEBUG" &&
                  (msg.includes("💭 MODEL_THINKING") ||
                    msg.includes("💭 MODEL_THOUGHTS"))
                );
              };

              const items: DisplayLogItem[] = [];
              let pendingThinking: {
                id: string;
                logs: { log: LiveLog; message: string }[];
              } | null = null;

              const flushThinking = () => {
                if (pendingThinking && pendingThinking.logs.length > 0) {
                  items.push({
                    type: "thinking",
                    id: pendingThinking.id,
                    logs: pendingThinking.logs,
                  });
                }
                pendingThinking = null;
              };

              for (const log of liveLogs) {
                const message = sanitizeLogMessage(log.message);
                if (!message) continue;

                if (isThinkingLine(message, log.level)) {
                  if (!pendingThinking) {
                    pendingThinking = { id: log.id, logs: [] };
                  }
                  pendingThinking.logs.push({ log, message });
                  continue;
                }

                flushThinking();
                items.push({ type: "log", log, message });
              }

              flushThinking();

              return items.map((item) => {
                if (item.type === "thinking") {
                  const expanded = !!expandedThinkingGroups[item.id];
                  const first = item.logs[0];
                  const last = item.logs[item.logs.length - 1];
                  const label = expanded ? "▾" : "▸";
                  const time = first
                    ? new Date(first.log.createdAt).toLocaleTimeString()
                    : "";

                  return (
                    <div
                      key={item.id}
                      className="border-b border-neutral-900/50 py-1"
                    >
                      <button
                        type="button"
                        onClick={() =>
                          setExpandedThinkingGroups((prev) => ({
                            ...prev,
                            [item.id]: !prev[item.id],
                          }))
                        }
                        className="flex w-full items-center gap-2 rounded px-1 py-0.5 text-left transition-colors hover:bg-neutral-900/50"
                      >
                        <span className="w-16 text-[10px] text-neutral-600">
                          {time}
                        </span>
                        <span className="w-12 text-[10px] font-bold text-neutral-500">
                          [DEBUG]
                        </span>
                        <span className="flex-1 truncate text-neutral-400">
                          {label} Thinking Process ({item.logs.length} steps)
                        </span>
                      </button>

                      {expanded && (
                        <div className="mt-1 ml-28 space-y-2 border-l-2 border-neutral-800 py-2 pl-3">
                          {item.logs.map(({ log, message }) => {
                            // Extract thinking content after the prefix
                            const thinkingMatch = message.match(
                              /💭 MODEL_THINKING \((\d+) chars\)(?:\s*\[sig=[^\]]+\])?:\s*(.*)/s,
                            );
                            const charCount = thinkingMatch?.[1] || "";
                            const thinkingContent =
                              thinkingMatch?.[2] || message;
                            const isExpandedMsg = !!expandedLogMessages[log.id];

                            return (
                              <div
                                key={log.id}
                                className="rounded border border-neutral-800/50 bg-neutral-900/30 px-3 py-2"
                              >
                                <button
                                  type="button"
                                  onClick={() =>
                                    setExpandedLogMessages((prev) => ({
                                      ...prev,
                                      [log.id]: !prev[log.id],
                                    }))
                                  }
                                  className="block w-full text-left"
                                >
                                  <pre
                                    className={cn(
                                      "font-mono text-xs leading-relaxed whitespace-pre-wrap text-neutral-300",
                                      !isExpandedMsg && "line-clamp-3",
                                    )}
                                  >
                                    {thinkingContent}
                                  </pre>
                                  {!isExpandedMsg && (
                                    <span className="mt-1 block cursor-pointer text-[10px] text-blue-500 hover:text-blue-400">
                                      Show more ({charCount} chars)
                                    </span>
                                  )}
                                  {isExpandedMsg && (
                                    <span className="mt-1 block cursor-pointer text-[10px] text-blue-500 hover:text-blue-400">
                                      Show less
                                    </span>
                                  )}
                                </button>
                              </div>
                            );
                          })}
                        </div>
                      )}
                    </div>
                  );
                }

                return (
                  <div
                    key={item.log.id}
                    className="border-b border-neutral-900/50 px-1 py-1 transition-colors hover:bg-neutral-900/20"
                  >
                    <div className="flex gap-2">
                      <span className="w-16 shrink-0 text-[10px] text-neutral-600">
                        {new Date(item.log.createdAt).toLocaleTimeString()}
                      </span>
                      <span
                        className={cn(
                          "w-12 shrink-0 text-[10px] font-bold",
                          item.log.level === "ERROR" && "text-red-500",
                          item.log.level === "WARN" && "text-yellow-500",
                          item.log.level === "INFO" && "text-blue-500",
                          item.log.level === "DEBUG" && "text-neutral-500",
                        )}
                      >
                        [{item.log.level}]
                      </span>
                      <span className="flex-1 break-words text-neutral-300">
                        {item.message}
                      </span>
                    </div>
                  </div>
                );
              });
            })()
          )}
          <div ref={logsEndRef} />
        </div>
      </div>
    </AdminShell>
  );
}
