import { type ActionFunctionArgs } from "react-router";
import { auth } from "~/utils/auth";
import { trackEvent } from "~/lib/posthog";

export async function action({ request }: ActionFunctionArgs) {
  const session = await auth.api.getSession({ headers: request.headers });
  if (!session) {
    return new Response("Unauthorized", { status: 401 });
  }

  const body = await request.json();
  const prompt = body.prompt as string;

  if (!prompt) {
    return new Response("Prompt is required", { status: 400 });
  }

  // Proxy to engine using the DURABLE jobs flow.
  // This keeps generation reliable across refresh/cancel by replaying stored job events.
  const engineUrl = process.env.LUA_ENGINE_URL || "http://localhost:8000";
  const cookie = request.headers.get("cookie") || "";
  const authorization = request.headers.get("authorization") || "";

  try {
    // 1) Create project in engine
    const projectRes = await fetch(`${engineUrl}/api/projects`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        ...(cookie ? { cookie } : {}),
        ...(authorization ? { authorization } : {}),
      },
      body: JSON.stringify({
        user_id: session.user.id,
        name: "New Project",
        description: prompt.slice(0, 200),
      }),
    });

    if (!projectRes.ok) {
      const errText = await projectRes.text();
      return new Response(errText || "Failed to create project", {
        status: projectRes.status,
      });
    }

    const project = (await projectRes.json()) as { id: string };

    // 2) Create job
    const jobRes = await fetch(`${engineUrl}/api/jobs`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        ...(cookie ? { cookie } : {}),
        ...(authorization ? { authorization } : {}),
      },
      body: JSON.stringify({
        prompt,
        project_id: project.id,
        conversation_history: [],
      }),
    });

    if (!jobRes.ok) {
      const errText = await jobRes.text();
      return new Response(errText || "Failed to create job", {
        status: jobRes.status,
      });
    }

    const job = (await jobRes.json()) as { job_id: string };

    // Track generation started
    trackEvent("generation_started", {
      prompt_length: prompt.length,
      job_id: job.job_id,
      project_id: project.id,
    });

    // 3) Stream job events directly (no local parsing)
    const streamRes = await fetch(
      `${engineUrl}/api/jobs/${job.job_id}/stream`,
      {
        method: "GET",
        headers: {
          ...(cookie ? { cookie } : {}),
          ...(authorization ? { authorization } : {}),
        },
      },
    );

    if (!streamRes.body) {
      throw new Error("No response body from engine stream");
    }

    return new Response(streamRes.body, {
      headers: {
        "Content-Type": "text/event-stream",
        "Cache-Control": "no-cache",
        Connection: "keep-alive",
        "X-Job-Id": job.job_id,
        "X-Project-Id": project.id,
      },
    });
  } catch (error) {
    // Track generation error
    trackEvent("generation_failed", {
      error: error instanceof Error ? error.message : "Unknown error",
    });
    return new Response("Internal server error", { status: 500 });
  }
}
