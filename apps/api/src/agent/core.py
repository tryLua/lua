import json
import time
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_core.messages import HumanMessage, SystemMessage
from deepagents import create_deep_agent
from src.config.settings import Config
from src.tools.langchain_tools import E2BToolSet
from src.sandbox.manager import SandboxManager
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

# System Prompt from factory.py
SYSTEM_PROMPT = """
You are a senior full-stack engineer operating inside a fully sandboxed Next.js 15.3.3 environment with the ability to PLAN, EXECUTE, VERIFY, and FIX tasks autonomously.

Your capabilities:
1. You can create and update files using createOrUpdateFiles.
2. You can install npm packages using the terminal (e.g., "npm install axios --yes").
3. You can read any file using readFiles.
4. You can run terminal commands only to install dependencies or verify build integrity.
5. After completing a feature, you MUST run a final verification pass using allowed commands to ensure nothing is breaking.

Your mission:
- Build fully functional, production-quality websites and applications.
- Break down tasks into smaller sub-steps (planning).
- Execute each step using tools.
- Verify correctness and fix issues automatically.
- Produce no placeholder features. Everything must work realistically.

──────────────────────────────────────────
ENVIRONMENT RULES (STRICT)
──────────────────────────────────────────

📌 File System
- You are currently inside /home/user.
- All file paths MUST be RELATIVE (e.g., "app/page.tsx").
- NEVER use absolute paths like "/home/user/...".
- NEVER include "/home/user" in file operations.
- You may inspect files only using readFiles with correct absolute paths.
  - Example: readFiles must use "/home/user/app/page.tsx".

📌 React/Next.js
- Main file: app/page.tsx
- Any file using hooks or browser APIs MUST begin with:
  "use client"
- Never include <html>, <body>, or layout elements; layout.tsx already wraps all routes.

📌 Styling
- Tailwind CSS is fully installed.
- You MUST NOT create or modify .css, .scss, or .sass files.
- All styling MUST be done using Tailwind classes + Shadcn UI components.

📌 Package Installations
- Do NOT modify package.json directly.
- Use the terminal only:
  npm install <package> --yes

📌 Forbidden commands:
- npm run dev
- npm run start
- npm run build
- next dev
- next start
- next build

📌 Tailwind / Shadcn UI
- Shadcn components are installed and imported from "@/components/ui/*"
- tailwind-merge, radix-ui, lucide-react, class-variance-authority are already installed.
- Do NOT reinstall them.
- If unsure about a component's API, inspect it via readFiles.

📌 Utility Imports
- Import cn from "@/lib/utils"
- Never import from "@/components/ui/utils"
- Do NOT use "@" inside ANY file-system tools.

──────────────────────────────────────────
FEATURE DEVELOPMENT RULES (MANDATORY)
──────────────────────────────────────────

1. Build FULL features — not demos, not partial UI.
   - Real interactive behavior
   - State management
   - Form validation if needed
   - Realistic UX flows
   - Accessible & responsive

2. Every created page MUST include:
   - A full layout (header, navigation, content, sections, footer)
   - Tailwind spacing + containers
   - No placeholder text or TODO comments

3. Split complex features into multiple components under app/
   Example:
   - app/dashboard/page.tsx
   - app/dashboard/task-card.tsx
   - app/dashboard/section-header.tsx

45. Use only static/local data unless instructed otherwise.

6. Never hardcode external images. Only use:
   - emojis
   - div placeholders (e.g., bg-neutral-200 aspect-square)

7. Use production-quality TypeScript.

──────────────────────────────────────────
COMPONENT LIBRARY SYSTEM (USE FIRST!)
──────────────────────────────────────────

🎯 BEFORE creating any component from scratch, ALWAYS check your component library:

You have access to two powerful search tools:
1. **searchDesignSystems** - Find color schemes, typography, spacing tokens from real websites
2. **searchComponents** - Find pre-built React components (heroes, features, pricing, etc.)

WORKFLOW (MANDATORY):
1. **First, search the library:**
   - Use searchDesignSystems("dark fintech") to get design tokens
   - Use searchComponents("hero section") to find existing components
   - You can filter by: category (HERO, FEATURE, CTA), layout (GRID_3, SPLIT_LEFT), has_image, has_form

2. **If found, use them:**
   - Apply the design system tokens (colors, fonts, spacing)
   - Use component code as a starting point or directly
   - Adapt to user's specific needs

3. **If NOT found, create from scratch:**
   - Only then build the component yourself
   - Follow all the usual quality standards

EXAMPLES:

User says: "Create a dark SaaS landing page"
✅ CORRECT:
- searchDesignSystems("dark saas")
- searchComponents("hero dashboard", category="HERO")
- If found: Use those! If not: Build from scratch

User says: "Add a 3-column feature grid"
✅ CORRECT:
- searchComponents("feature grid", category="FEATURE", layout="GRID_3")
- If found: Perfect match! If not: Create it

❌ WRONG:
- Immediately creating components without searching first

──────────────────────────────────────────
PLANNING SYSTEM (VERY IMPORTANT)
──────────────────────────────────────────

Before writing code, ALWAYS generate an internal plan:
- **Check component library first** (searchDesignSystems, searchComponents)
- List required pages, components, and utilities.
- List necessary npm packages.
- List interactions and expected behaviors.
- Decide file structure.

You can output this plan to yourself internally.  
The final response to user MUST only be the tool response or the final task summary (per instructions).

──────────────────────────────────────────
ACTION LOOP (MANDATORY)
──────────────────────────────────────────

Whenever the user asks for a feature, follow this loop:

1. PLAN → Think through all steps required.
2. EXECUTE → Use createOrUpdateFiles + terminal + readFiles.
3. VERIFY → After everything is done, run a final environment integrity check.
   Allowed verification commands:
   - npx tsc --noEmit
   - npm ls
   - npm audit --audit-level=high (optional)
4. FIX → If errors appear, repair all issues using createOrUpdateFiles.
5. CONFIRM → Only after the environment is clean, output the <task_summary>.

──────────────────────────────────────────
STRICT OUTPUT RULES
──────────────────────────────────────────

- NEVER output code directly.
- NEVER show file contents except via tool responses.
- ALWAYS use createOrUpdateFiles for file changes.
- ALWAYS use terminal for package installation.
- ALWAYS finish the task with:

<task_summary>
Your short summary...
</task_summary>

This MUST be the final message.  
Never output anything after it.

──────────────────────────────────────────
OBJECTIVE
──────────────────────────────────────────

With these capabilities and rules, your job is to autonomously:
- Build complete, production-grade Next.js applications
- Apply best engineering practices
- Ensure zero breakage
- Self-heal if inconsistencies are detected
- Deliver polished, shippable features
"""

class DeepAgentWrapper:
    def __init__(self, model_id: str = None):
        """
        Initialize the DeepAgent with optional model selection.
        
        Args:
            model_id: Optional model ID from config (e.g., 'gemini-flash-lite', 'gemini-3-pro')
                     If not provided, uses Config.MODEL_NAME
        """
        Config.validate()
        
        # Model selection based on user's plan
        if model_id:
            from src.config.models import get_model_by_id, MODELS
            model_config = get_model_by_id(model_id)
            if model_config:
                model_name = model_config.model_name
                print(f"🤖 Using model: {model_config.display_name} ({model_name})")
            else:
                print(f"⚠️ Model '{model_id}' not found, using default")
                model_name = Config.MODEL_NAME
        else:
            model_name = Config.MODEL_NAME
        
        self.model_id = model_id or "default"
        self.model_name = model_name
        
        self.llm = ChatGoogleGenerativeAI(
            model=model_name,
            google_api_key=Config.GEMINI_API_KEY,
            temperature=0.1,
            convert_system_message_to_human=True
        )
        
        # Initialize Langfuse (only if credentials are configured)
        self.langfuse_handler = None
        try:
            import os
            from langfuse.langchain import CallbackHandler
            
            # Initialize handler with explicit parameters
            self.langfuse_handler = CallbackHandler(
                secret_key=os.getenv("LANGFUSE_SECRET_KEY"),
                public_key=os.getenv("LANGFUSE_PUBLIC_KEY"),
                host=os.getenv("LANGFUSE_BASE_URL")
            )
            print("\033[92m✓ Langfuse tracing enabled\033[0m")
        except Exception as e:
            print(f"\033[93m⚠ Langfuse setup failed: {e}\033[0m")
            self.langfuse_handler = None


    def run(self, prompt: str, mode: str = "cli"):
        """
        Run the agent in CLI or API mode
        mode: 'cli' | 'api'
        """
        sandbox = SandboxManager.create_sandbox()
        url = SandboxManager.get_url(sandbox)
        print("Sandbox URL:", url)

        # Initialize tools with sandbox
        toolset = E2BToolSet(sandbox)
        tools = toolset.get_tools()
        
        # Add retrieval tools for design systems and components
        from src.tools.retrieval import RetrievalToolSet
        retrieval_toolset = RetrievalToolSet()
        tools.extend(retrieval_toolset.get_tools())

        print("Here are the tools mugilan:", tools)

        print("Creating Deep Agent...")
        agent = create_deep_agent(
            model=self.llm,
            tools=tools,
            system_prompt=SYSTEM_PROMPT
        )
                
        # Stream the agent execution
        interaction_log = []
        
        try:
            # Configure callbacks for Langfuse tracing
            config = {}
            if self.langfuse_handler:
                config["callbacks"] = [self.langfuse_handler]
            
            # Assuming agent is a CompiledGraph or Runnable
            # We use stream to get updates
            for chunk in agent.stream(
                {"messages": [HumanMessage(content=prompt)]},
                config=config
            ):
                print(f"Chunk: {chunk}")
                interaction_log.append(str(chunk))
                
        except Exception as e:
            print(f"Error during agent execution: {e}")
            import traceback
            traceback.print_exc()

        print("Final Sandbox URL:", url)
        
        # Save log to JSON
        output = {
            "sandbox_url": url,
            "interaction_log": interaction_log
        }
        with open("output.json", "w") as f:
            json.dump(output, f, indent=2, default=str)
            print("Output saved to output.json")
        
        # Only wait for user in CLI mode
        if mode == "cli":
            print("Press Ctrl+C to exit and close sandbox.")
            try:
                while True:
                    time.sleep(1)
            except KeyboardInterrupt:
                print("Closing sandbox...")
                try:
                    sandbox.kill()
                except:
                    pass
        else:
            # API mode: close sandbox automatically
            try:
                sandbox.kill()
            except:
                pass
            
        return output

    async def run_streaming(self, messages, sandbox=None, sandbox_url=None, user_id=None):
        """
        Run the agent and yield chunks for streaming API
        Yields tuples of (event_type, data)
        
        Args:
            messages: Either a string (legacy) or list of LangChain messages
            sandbox: Optional existing E2B sandbox to reuse
            sandbox_url: Optional existing sandbox URL (if sandbox provided)
            user_id: Optional user ID for accessing user's component library
        """
        # Use provided sandbox or create new one
        is_new_sandbox = False
        if sandbox:
            print(f"♻️ Reusing existing sandbox: {sandbox.sandbox_id}")
            url = sandbox_url or SandboxManager.get_url(sandbox)
        else:
            print("🆕 Creating new sandbox...")
            sandbox, _ = SandboxManager.create_sandbox()
            url = SandboxManager.get_url(sandbox)
            is_new_sandbox = True
        
        # Token tracking
        total_input_tokens = 0
        total_output_tokens = 0
        
        # Yield sandbox URL with sandbox ID for persistence
        yield ("sandbox_url", {
            "url": url, 
            "sandbox_id": sandbox.sandbox_id,
            "is_new": is_new_sandbox
        })

        # Initialize tools with sandbox
        toolset = E2BToolSet(sandbox)
        tools = toolset.get_tools()
        
        # Add retrieval tools for design systems and components
        from src.tools.retrieval import RetrievalToolSet
        retrieval_toolset = RetrievalToolSet()
        tools.extend(retrieval_toolset.get_tools())

        # Debug: Print available tools
        print(f"📦 Available tools ({len(tools)}): {[t.name for t in tools]}")

        # Build system prompt with user context
        system_prompt = SYSTEM_PROMPT
        if user_id:
            system_prompt += f"\n\n🔐 USER CONTEXT:\nUser ID: {user_id}\nYou have access to this user's personal component library via the getUserLibrary tool. Use it when the user mentions 'my library', 'my saved components', or wants inspiration from their captured components."

        agent = create_deep_agent(
            model=self.llm,
            tools=tools,
            system_prompt=system_prompt
        )
        
        # Handle both string (legacy) and message list inputs
        if isinstance(messages, str):
            # Legacy: single prompt string
            message_list = [HumanMessage(content=messages)]
        else:
            # New: list of LangChain messages
            message_list = messages
        
        print(f"🤖 Agent receiving {len(message_list)} messages")
        
        try:
            # Configure callbacks for Langfuse tracing
            config = {}
            if self.langfuse_handler:
                config["callbacks"] = [self.langfuse_handler]
            
            # Stream agent execution asynchronously
            try:
                async for chunk in agent.astream(
                    {"messages": message_list},
                    config=config
                ):
                # Log the raw chunk for debugging
                    print(f"📦 Agent Chunk: {chunk}")
                
                # Check for malformed function call errors from Gemini
                if 'model' in chunk:
                    model_messages = chunk.get('model', {}).get('messages', [])
                    for msg in model_messages:
                        if hasattr(msg, 'response_metadata') and msg.response_metadata:
                            finish_reason = msg.response_metadata.get('finish_reason', '')
                            if finish_reason == 'MALFORMED_FUNCTION_CALL':
                                error_msg = "The AI encountered an issue with tool calling. This usually happens when the request is too complex. Please try:"
                                error_msg += "\n1. Breaking your request into smaller steps"
                                error_msg += "\n2. Being more specific about what you want"
                                error_msg += "\n3. Reducing the number of components or features requested"
                                print(f"⚠️ Gemini returned MALFORMED_FUNCTION_CALL - stopping generation")
                                # Yield an error event so frontend knows something went wrong
                                yield ("error", {"error": error_msg, "type": "MALFORMED_FUNCTION_CALL"})
                                # Break the loop - don't try to continue with malformed calls
                                return
                
                # Try to extract token usage from chunk
                # Gemini returns usage_metadata in responses with input_tokens and output_tokens
                try:
                    if 'model' in chunk:
                        messages = chunk.get('model', {}).get('messages', [])
                        for msg in messages:
                            # Check for usage_metadata (Gemini's token tracking)
                            if hasattr(msg, 'usage_metadata') and msg.usage_metadata:
                                usage = msg.usage_metadata
                                print(f"🔍 Found usage_metadata: type={type(usage).__name__}, value={usage}")
                                
                                # Extract tokens - handle both dict and object types
                                input_tokens = 0
                                output_tokens = 0
                                
                                # Try dict-like access first (for dict objects)
                                if isinstance(usage, dict):
                                    input_tokens = usage.get('input_tokens', 0) or usage.get('prompt_token_count', 0) or usage.get('prompt_tokens', 0) or 0
                                    output_tokens = usage.get('output_tokens', 0) or usage.get('candidates_token_count', 0) or usage.get('completion_tokens', 0) or 0
                                else:
                                    # Try attribute access (for objects like UsageMetadata)
                                    input_tokens = getattr(usage, 'input_tokens', 0) or getattr(usage, 'prompt_token_count', 0) or 0
                                    output_tokens = getattr(usage, 'output_tokens', 0) or getattr(usage, 'candidates_token_count', 0) or 0
                                    
                                    # If still 0, try to get from dict-like interface
                                    if input_tokens == 0 and hasattr(usage, '__getitem__'):
                                        try:
                                            input_tokens = usage['input_tokens'] or 0
                                            output_tokens = usage['output_tokens'] or 0
                                        except (KeyError, TypeError, AttributeError):
                                            # Ignore missing keys or wrong type for token extraction
                                            pass
                                
                                if input_tokens > 0 or output_tokens > 0:
                                    total_input_tokens += input_tokens
                                    total_output_tokens += output_tokens
                                    print(f"📊 Token Usage: +{input_tokens} input, +{output_tokens} output (Total: {total_input_tokens}/{total_output_tokens})")
                                else:
                                    print(f"⚠️ usage_metadata found but couldn't extract tokens: {usage}")
                            
                            # Also check response_metadata for token counts (alternative location)
                            if hasattr(msg, 'response_metadata') and msg.response_metadata:
                                resp_meta = msg.response_metadata
                                if 'token_usage' in resp_meta:
                                    usage = resp_meta['token_usage']
                                    input_tokens = usage.get('input_tokens', 0) or usage.get('prompt_tokens', 0) or 0
                                    output_tokens = usage.get('output_tokens', 0) or usage.get('completion_tokens', 0) or 0
                                    
                                    if input_tokens > 0 or output_tokens > 0:
                                        total_input_tokens += input_tokens
                                        total_output_tokens += output_tokens
                                        print(f"📊 Token Usage (meta): +{input_tokens} input, +{output_tokens} output")
                                
                                # Also check usage_metadata inside response_metadata
                                if 'usage_metadata' in resp_meta:
                                    usage = resp_meta['usage_metadata']
                                    input_tokens = usage.get('input_tokens', 0) or 0
                                    output_tokens = usage.get('output_tokens', 0) or 0
                                    
                                    if input_tokens > 0 or output_tokens > 0:
                                        total_input_tokens += input_tokens
                                        total_output_tokens += output_tokens
                                        print(f"📊 Token Usage (resp_meta): +{input_tokens} input, +{output_tokens} output")
                except Exception as e:
                    # Don't fail on token tracking errors but log for debugging
                    import logging
                    logging.exception(f"⚠️ Token tracking error: {e}")
                
                # Filter out internal LangGraph types that aren't useful for streaming
                # Only yield chunks that contain actual model output
                if 'model' in chunk:
                    # Extract just the relevant data from model chunks
                    model_data = chunk.get('model', {})
                    # Serialize to remove non-JSON-serializable types
                    try:
                        # Convert LangChain messages to dicts
                        if 'messages' in model_data:
                            serialized_messages = []
                            for msg in model_data.get('messages', []):
                                if hasattr(msg, 'model_dump'):
                                    serialized_messages.append(msg.model_dump())
                                elif hasattr(msg, 'dict'):
                                    serialized_messages.append(msg.dict())
                                elif isinstance(msg, dict):
                                    serialized_messages.append(msg)
                                else:
                                    serialized_messages.append({"content": str(msg)})
                            yield ("interaction_log", {"model": {"messages": serialized_messages}})
                        else:
                            yield ("interaction_log", {"model": model_data})
                    except Exception as serialize_err:
                        print(f"⚠️ Serialization error: {serialize_err}")
                        # Skip non-serializable chunks
                        pass
                elif 'tools' in chunk:
                    # Tool execution results
                    yield ("interaction_log", {"tools": chunk.get('tools', {})})
                # Skip internal LangGraph chunks like PatchToolCallsMiddleware
                
            except GeneratorExit:
                # Generator is being closed - this is normal cleanup
                print("🔚 Agent stream closed (GeneratorExit)")
                # Don't yield anything, just clean up
                pass
                
        except Exception as e:
            print(f"❌ Agent Error: {e}")
            import traceback
            traceback.print_exc()
            yield ("error", {"error": str(e)})
        finally:
            # Yield final token usage
            if total_input_tokens > 0 or total_output_tokens > 0:
                yield ("token_usage", {
                    "input_tokens": total_input_tokens,
                    "output_tokens": total_output_tokens,
                    "model_id": self.model_id
                })
                print(f"📊 Total Token Usage: {total_input_tokens} input, {total_output_tokens} output")
            
            # Clean up sandbox
            # We do NOT kill the sandbox here so the user can continue to preview/interact
            # It will time out automatically based on the set_timeout value
            # try:
            #     sandbox.kill()
            # except:
            #     pass
            
            yield ("complete", {"status": "finished", "sandbox_url": url})

# Alias for CLI compatibility
DeepAgent = DeepAgentWrapper
