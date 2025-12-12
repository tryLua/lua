import { auth } from "~/utils/auth";
import { prisma } from "~/utils/auth";
import { type ActionFunctionArgs } from "react-router";
import { parseSseEnvelope } from "~/components/editor/streaming/sse";
import { extractToolCallsFromModelMessages } from "~/components/editor/streaming/model-messages";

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

  // 1. Create Project
  const project = await prisma.project.create({
    data: {
      name: "New Project",
      userId: session.user.id,
    },
  });

  // 2. Create Conversation
  const conversation = await prisma.conversation.create({
    data: {
      projectId: project.id,
    },
  });

  // 3. Create User Message
  await prisma.message.create({
    data: {
      conversationId: conversation.id,
      role: "user",
      content: prompt,
    },
  });

  // 4. Proxy to Python Backend
  const engineUrl = process.env.LUA_ENGINE_URL || "http://localhost:8000";

  const assistantMessage = await prisma.message.create({
    data: {
      conversationId: conversation.id,
      role: "assistant",
      content: "",
    },
  });

  try {
    const pythonResponse = await fetch(`${engineUrl}/api/generate`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ prompt, conversation_history: [] }),
    });

    if (!pythonResponse.body) {
      throw new Error("No response body from Python backend");
    }

    const { readable, writable } = new TransformStream();
    const writer = writable.getWriter();
    const encoder = new TextEncoder();
    const decoder = new TextDecoder();

    (async () => {
      try {
        const reader = pythonResponse.body!.getReader();
        let buffer = "";
        let fullContent = "";

        while (true) {
          const { done, value } = await reader.read();
          if (done) break;

          const chunk = decoder.decode(value, { stream: true });
          buffer += chunk;
          await writer.write(encoder.encode(chunk));

          const lines = buffer.split("\n");
          buffer = lines.pop() || "";

          for (const line of lines) {
            if (!line.trim() || !line.startsWith("data: ")) continue;

            try {
              const jsonStr = line.slice(6);
              const parsed = parseSseEnvelope(jsonStr);
              if (!parsed.ok) throw new Error(parsed.error);
              const event = parsed.value;
              const payload: any = event.data;

              // (Intentionally quiet) stream events are forwarded as-is

              // Handle interaction logs (todos, file updates)
              if (event.type === "interaction_log" && event.data) {
                // event.data is the single log item (chunk)
                await processInteractionLog(
                  [event.data],
                  project.id,
                  assistantMessage.id,
                );

                // Also extract text content if present in the model message
                const modelMsg = payload?.model?.messages?.[0];
                if (modelMsg?.content && typeof modelMsg.content === "string") {
                  fullContent += modelMsg.content;
                  // Update the message in DB periodically or at the end
                  // For now we update at the end, but we could stream it here if we wanted
                }
              }
              // Handle explicit content events if we add them later
              else if (event.type === "content" && payload?.text) {
                fullContent += String(payload.text);
              }
            } catch (e) {
              console.error("Error parsing event:", e);
            }
          }
        }

        if (fullContent) {
          await prisma.message.update({
            where: { id: assistantMessage.id },
            data: { content: fullContent },
          });
        }

        await writer.close();
      } catch (error) {
        console.error("Stream processing error:", error);
        await writer.abort(error);
      }
    })();

    return new Response(readable, {
      headers: {
        "Content-Type": "text/event-stream",
        "Cache-Control": "no-cache",
        Connection: "keep-alive",
      },
    });
  } catch (error) {
    console.error("Backend proxy error:", error);
    return new Response("Internal server error", { status: 500 });
  }
}

async function processInteractionLog(
  logs: any[],
  projectId: string,
  messageId: string,
) {
  for (const log of logs) {
    const messages = log.model?.messages;
    const toolCalls = extractToolCallsFromModelMessages(messages);

    for (const tc of toolCalls) {
      const args: any = tc.args;

      try {
        if (tc.name === "write_todos" && args?.todos) {
          for (const todo of args.todos) {
            await prisma.activity.create({
              data: {
                messageId,
                type: "todo",
                content: JSON.stringify(todo),
              },
            });
          }
        }

        if (tc.name === "createOrUpdateFiles" && args?.files) {
          for (const file of args.files) {
            await prisma.projectFile.create({
              data: {
                projectId,
                path: file.path,
                content: file.content,
              },
            });

            await prisma.activity.create({
              data: {
                messageId,
                type: "file_update",
                content: JSON.stringify({ path: file.path }),
              },
            });
          }
        }
      } catch (e) {
        console.error("Error processing tool call:", e);
      }
    }
  }
}
