"""
Deep Agent Core

Clean, focused agent wrapper for DeepAgents framework.
All configuration, prompts, and helpers are in separate modules.
"""

import json
import time
from typing import AsyncGenerator, List, Tuple, Union
from langchain_core.messages import HumanMessage
from deepagents import create_deep_agent
from deepagents.backends import StateBackend
from dotenv import load_dotenv

# Import from organized modules
from .config import setup_logging, create_llm, setup_langfuse_tracing
from .prompts import get_system_prompt_with_user_context
from .serialization import serialize_messages, json_safe
from .streaming import extract_token_usage, check_for_malformed_function_call, should_yield_chunk
from src.tools.langchain_tools import E2BToolSet
from src.sandbox.manager import SandboxManager
from src.utils.paths import is_hidden_path

# Load environment variables
load_dotenv()

# Setup logging
logger = setup_logging()

class DeepAgentWrapper:
    """
    Wrapper for DeepAgents framework with LangChain integration.
    
    Provides:
    - Model selection based on user tier
    - Streaming API with SSE
    - Tool integration (E2B sandbox + retrieval)
    - Token tracking
    - Error handling
    """
    
    def __init__(self, model_id: str = None, checkpointer=None, *, langfuse_trace_id: str | None = None):
        """
        Initialize the DeepAgent with optional model selection and checkpointer.
        
        Args:
            model_id: Optional model ID from config (e.g., 'gemini-flash-lite', 'gemini-2.5-pro')
                     If not provided, uses default from Config
            checkpointer: Optional LangGraph checkpointer for automatic state persistence
        """
        self.model_id = model_id or "default"
        self.llm, self.supports_thinking = create_llm(model_id=model_id)
        self.langfuse_handler = setup_langfuse_tracing(trace_id=langfuse_trace_id)
        self.checkpointer = checkpointer


    def run(self, prompt: str, mode: str = "cli") -> dict:
        """
        Run the agent in CLI mode (blocking, with interactive terminal).
        
        Args:
            prompt: User's prompt
            mode: 'cli' for interactive mode, 'api' for non-interactive
            
        Returns:
            Output dict with sandbox_url and interaction_log
        """
        sandbox, _ = SandboxManager.create_sandbox()
        url = SandboxManager.get_url(sandbox)
        logger.info("Sandbox URL", extra={"sandbox_url": url})

        # Initialize tools
        toolset = E2BToolSet(sandbox)
        tools = toolset.get_tools()
        
        # Add retrieval tools
        from src.tools.retrieval import RetrievalToolSet
        retrieval_toolset = RetrievalToolSet()
        tools.extend(retrieval_toolset.get_tools())

        logger.info(f"Initialized {len(tools)} tools")

        # Create agent with built-in tools (todos, file system, subagents)
        agent = create_deep_agent(
            model=self.llm,
            tools=tools,
            system_prompt=get_system_prompt_with_user_context(),
            backend=StateBackend
        )
        
        # Stream the agent execution
        interaction_log = []
        
        try:
            config = {}
            if self.langfuse_handler:
                config["callbacks"] = [self.langfuse_handler]
            
            for chunk in agent.stream(
                {"messages": [HumanMessage(content=prompt)]},
                config=config
            ):
                logger.debug(f"Chunk: {chunk}")
                interaction_log.append(str(chunk))
                
        except Exception as e:
            logger.error(f"Error during agent execution: {e}", exc_info=True)

        logger.info(f"Final Sandbox URL: {url}")
        
        # Save log to JSON
        output = {
            "sandbox_url": url,
            "interaction_log": interaction_log
        }
        
        with open("output.json", "w") as f:
            json.dump(output, f, indent=2, default=str)
            logger.info("Output saved to output.json")
        
        # Only wait for user in CLI mode
        if mode == "cli":
            logger.info("Press Ctrl+C to exit and close sandbox.")
            try:
                while True:
                    time.sleep(1)
            except KeyboardInterrupt:
                logger.info("Closing sandbox...")
                try:
                    sandbox.kill()
                except:
                    pass
        else:
            try:
                sandbox.kill()
            except:
                pass
        
        return output

    async def run_streaming(
        self, 
        messages: Union[str, List], 
        sandbox=None, 
        sandbox_url: str = None, 
        user_id: str = None,
        config: dict = None
    ) -> AsyncGenerator[Tuple[str, dict], None]:
        """
        Run the agent with streaming output for API.
        
        Yields tuples of (event_type, data) for Server-Sent Events.
        
        Args:
            messages: Either a string (legacy) or list of LangChain messages
            sandbox: Optional existing E2B sandbox to reuse
            sandbox_url: Optional existing sandbox URL (if sandbox provided)
            user_id: Optional user ID for accessing user's component library
            config: Optional LangGraph config (for checkpointer thread_id)
            
        Yields:
            Tuples of (event_type: str, data: dict)
        """
        # Use provided sandbox or create new one
        is_new_sandbox = False
        if sandbox:
            logger.info(f"♻️ Reusing existing sandbox: {sandbox.sandbox_id}")
            url = sandbox_url or SandboxManager.get_url(sandbox)
        else:
            logger.info("🆕 Creating new sandbox...")
            sandbox, _ = SandboxManager.create_sandbox()
            url = SandboxManager.get_url(sandbox)
            is_new_sandbox = True
        
        # Token tracking
        # NOTE: DeepAgents/LangGraph chunks often include the full message history so far.
        # `extract_token_usage()` returns a cumulative snapshot for the chunk, not a delta.
        # Track deltas against the last seen snapshot to avoid double-counting.
        total_input_tokens = 0
        total_output_tokens = 0
        last_seen_input_tokens = 0
        last_seen_output_tokens = 0
        
        # Yield sandbox URL with ID for persistence
        yield ("sandbox_url", {
            "url": url, 
            "sandbox_id": sandbox.sandbox_id,
            "is_new": is_new_sandbox
        })

        # Initialize tools
        toolset = E2BToolSet(sandbox)
        tools = toolset.get_tools()
        
        # Add retrieval tools
        from src.tools.retrieval import RetrievalToolSet
        retrieval_toolset = RetrievalToolSet()
        tools.extend(retrieval_toolset.get_tools())

        logger.debug(f"Available tools: {[t.name for t in tools]}")

        # Handle both string (legacy) and message list inputs
        if isinstance(messages, str):
            message_list = [HumanMessage(content=messages)]
        else:
            message_list = messages
        
        logger.info(f"Agent receiving {len(message_list)} messages")
        
        # Log message details for debugging MALFORMED_FUNCTION_CALL
        for i, msg in enumerate(message_list):
            content_preview = str(msg.content)[:100] if hasattr(msg, 'content') else str(msg)[:100]
            logger.debug(f"Message {i+1}: {type(msg).__name__} - {content_preview}...")
        
        # Create agent with user context
        system_prompt = get_system_prompt_with_user_context(user_id=user_id)

        # Create agent with checkpointer for automatic state persistence
        agent_kwargs = {
            "model": self.llm,
            "tools": tools,
            "system_prompt": system_prompt,
            "backend": lambda rt: StateBackend(rt)
        }

        if self.checkpointer:
            agent_kwargs["checkpointer"] = self.checkpointer
            logger.info("✅ Agent created with LangGraph checkpointer for automatic persistence")

        max_retries = 2

        try:
            # Merge provided config with langfuse callbacks
            agent_config = config or {}
            if self.langfuse_handler:
                agent_config["callbacks"] = agent_config.get("callbacks", []) + [self.langfuse_handler]

            if "configurable" in agent_config and "thread_id" in agent_config["configurable"]:
                logger.info(f"🔖 Using thread_id for checkpointing: {agent_config['configurable']['thread_id']}")

            for attempt_idx in range(max_retries + 1):
                attempt_no = attempt_idx + 1
                malformed = False

                agent = create_deep_agent(**agent_kwargs)

                logger.info(f"Starting agent.astream() loop (attempt {attempt_no}/{max_retries + 1})")

                try:
                    async for chunk in agent.astream({"messages": message_list}, config=agent_config):
                        logger.debug(
                            f"Chunk keys: {list(chunk.keys()) if isinstance(chunk, dict) else type(chunk)}"
                        )

                        # Check for malformed function call errors
                        error_msg = check_for_malformed_function_call(chunk)
                        if error_msg:
                            malformed = True
                            logger.warning(
                                "Malformed function call detected (attempt %s/%s): %s",
                                attempt_no,
                                max_retries + 1,
                                error_msg,
                            )
                            break

                        # Extract token usage
                        try:
                            snap_in, snap_out = extract_token_usage(chunk)
                            if snap_in > 0 or snap_out > 0:
                                # Treat extracted numbers as a snapshot of cumulative usage so far.
                                # Only count positive deltas to avoid regressions on partial chunks.
                                delta_in = max(0, snap_in - last_seen_input_tokens)
                                delta_out = max(0, snap_out - last_seen_output_tokens)
                                if delta_in or delta_out:
                                    total_input_tokens += delta_in
                                    total_output_tokens += delta_out
                                    logger.debug(
                                        "Tokens: +%s input, +%s output (Total: %s/%s)",
                                        delta_in,
                                        delta_out,
                                        total_input_tokens,
                                        total_output_tokens,
                                    )
                                last_seen_input_tokens = max(last_seen_input_tokens, snap_in)
                                last_seen_output_tokens = max(last_seen_output_tokens, snap_out)
                        except Exception as e:
                            logger.exception(f"Token tracking error: {e}")

                        # Process and yield relevant chunks
                        if not should_yield_chunk(chunk):
                            logger.debug("Skipping internal chunk")
                            continue

                        try:
                            if 'model' in chunk:
                                model_data = chunk.get('model', {})
                                # Safely handle potential LangGraph/DeepAgents state primitives
                                model_messages = model_data.get('messages', []) if isinstance(model_data, dict) else getattr(model_data, 'messages', [])

                                if model_messages:
                                    # Extract and emit thinking blocks BEFORE interaction_log
                                    for msg in model_messages:
                                        content = getattr(msg, 'content', None)
                                        if isinstance(content, list):
                                            for block in content:
                                                if isinstance(block, dict) and block.get('type') == 'thinking':
                                                    thinking_text = block.get('thinking', '')
                                                    if thinking_text:
                                                        yield ("thinking", {
                                                            "content": thinking_text,
                                                            "timestamp": None,
                                                            "signature": block.get('signature')
                                                        })

                                    # Extract and emit file operations from tool_calls
                                    # Note: _memory folder files are hidden from frontend but still saved to DB
                                    for msg in model_messages:
                                        tool_calls = getattr(msg, 'tool_calls', None) or []
                                        for tc in tool_calls:
                                            tc_name = tc.get('name') if isinstance(tc, dict) else getattr(tc, 'name', None)
                                            tc_args = tc.get('args', {}) if isinstance(tc, dict) else getattr(tc, 'args', {})

                                            if tc_name == 'createOrUpdateFiles' and tc_args.get('files'):
                                                for f in tc_args['files']:
                                                    if isinstance(f, dict) and f.get('path'):
                                                        path = f['path']
                                                        # Skip _memory files from frontend streaming
                                                        if is_hidden_path(path):
                                                            continue
                                                        yield ("file_create", {
                                                            "path": path,
                                                            "content": f.get('content', ''),
                                                            "action": "created"
                                                        })

                                            # Extract and emit file reads from readFiles tool
                                            if tc_name in ('readFiles', 'readFilesSandbox') and tc_args.get('paths'):
                                                paths = tc_args.get('paths')
                                                if isinstance(paths, list):
                                                    for p in paths:
                                                        # Skip _memory files from frontend streaming
                                                        if is_hidden_path(str(p) if p is not None else None):
                                                            continue
                                                        if p:
                                                            yield ("file_read", {
                                                                "path": str(p)
                                                            })

                                            # Extract and emit todo events from write_todos tool
                                            if tc_name == 'write_todos' and tc_args.get('todos'):
                                                todos = tc_args['todos']
                                                if isinstance(todos, list) and len(todos) > 0:
                                                    yield ("todo", {
                                                        "todos": [
                                                            {"task": str(t.get('content', t) if isinstance(t, dict) else t),
                                                             "status": t.get('status', 'pending') if isinstance(t, dict) else 'pending'}
                                                            for t in todos
                                                        ]
                                                    })

                                    # Serialize messages to JSON-safe format
                                    serialized = serialize_messages(model_messages)
                                    yield ("interaction_log", {"model": {"messages": serialized}})
                                else:
                                    yield ("interaction_log", {"model": json_safe(model_data)})

                            elif 'tools' in chunk:
                                yield ("interaction_log", {"tools": json_safe(chunk['tools'])})

                        except Exception as e:
                            logger.error(f"Serialization error: {e}", exc_info=True)
                            logger.warning("Skipping chunk due to serialization error")

                except Exception as e:
                    # If Postgres drops pooled connections (restart/network/idle timeout),
                    # LangGraph checkpointer can fail before the agent produces any chunks.
                    # Reset the checkpointer pool and retry.
                    try:
                        from psycopg import OperationalError as PsycopgOperationalError
                    except Exception:
                        PsycopgOperationalError = ()  # type: ignore

                    if PsycopgOperationalError and isinstance(e, PsycopgOperationalError) and attempt_idx < max_retries:
                        logger.warning(
                            "Checkpointer DB connection dropped (attempt %s/%s): %s",
                            attempt_no,
                            max_retries + 1,
                            str(e),
                        )
                        try:
                            from src.database.checkpointer import close_checkpointer, get_checkpointer

                            await close_checkpointer()
                            self.checkpointer = await get_checkpointer()
                            agent_kwargs["checkpointer"] = self.checkpointer
                        except Exception as reset_err:
                            logger.warning("Failed to reset checkpointer after DB disconnect: %s", reset_err)

                        yield (
                            "agent_retry",
                            {
                                "reason": "CHECKPOINTER_DB_DISCONNECT",
                                "attempt": attempt_no,
                                "max_attempts": max_retries + 1,
                            },
                        )
                        continue

                    raise

                if malformed:
                    # Retry if we have attempts left
                    if attempt_idx < max_retries:
                        # Construct a robust retry message
                        retry_content = (
                            "SYSTEM: The previous tool call was malformed (invalid JSON or missing arguments). "
                            "Please retry the tool call immediately. "
                            "Ensure all arguments are valid JSON and quotes are escaped."
                        )
                        # Append to message list for the next attempt
                        message_list.append(HumanMessage(content=retry_content))
                        
                        yield (
                            "agent_retry",
                            {
                                "reason": "MALFORMED_FUNCTION_CALL",
                                "attempt": attempt_idx + 1,
                                "max_attempts": max_retries,
                            },
                        )
                        continue

                    # Retries exhausted: bubble up so the job is marked FAILED and credits are refunded.
                    raise RuntimeError("MALFORMED_FUNCTION_CALL")

                # Success path: exit retry loop
                break

            logger.info("Agent stream completed successfully")
            
            # Flush Langfuse traces to ensure they're sent before the request ends
            # This is important in serverless environments like Cloud Run
            try:
                from langfuse import get_client
                langfuse_client = get_client()
                langfuse_client.flush()
                logger.debug("Langfuse traces flushed")
            except Exception as e:
                logger.debug(f"Langfuse flush skipped: {e}")

            # Yield final token usage
            if total_input_tokens > 0 or total_output_tokens > 0:
                yield ("token_usage", {
                    "input_tokens": total_input_tokens,
                    "output_tokens": total_output_tokens,
                    "model_id": self.model_id
                })

            yield ("complete", {"status": "finished", "sandbox_url": url})

        except GeneratorExit:
            logger.info("Agent stream closed (GeneratorExit)")
            # Do NOT yield anything after GeneratorExit
            return

        except Exception as e:
            logger.error(f"Agent error: {e}", exc_info=True)
            raise

# Alias for CLI compatibility
DeepAgent = DeepAgentWrapper
