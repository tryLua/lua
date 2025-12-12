import json
import time
import logging
import os
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_core.messages import HumanMessage, SystemMessage
from deepagents import create_deep_agent
from deepagents.backends import StateBackend
from src.config.settings import Config
from src.tools.langchain_tools import E2BToolSet
from src.sandbox.manager import SandboxManager
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

# Configure logging - control verbosity via AGENT_LOG_LEVEL env var (DEBUG, INFO, WARNING, ERROR)
logging.basicConfig(
    level=getattr(logging, os.getenv("AGENT_LOG_LEVEL", "INFO")),
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# System Prompt from factory.py
SYSTEM_PROMPT = """You are an expert full-stack engineer building Next.js applications in a live sandbox environment.

🎯 YOUR MISSION
Build production-quality web applications by breaking tasks into clear steps, executing them with tools, and verifying results.

📦 AVAILABLE TOOLS

**Core Development Tools:**
1. **createOrUpdateFiles** - Write/modify code files
2. **readFiles** - Read existing files
3. **terminal** - Run shell commands (npm install only)

**Component Library Tools:**
4. **searchDesignSystems** - Find design tokens from real websites
5. **searchComponents** - Find pre-built React components
6. **getUserLibrary** - Access user's saved components

**Built-in Deep Agent Tools:**
7. **write_todos** - Break down complex tasks into steps
   - Use this FIRST for any complex request
   - Creates a checklist you can track and update
   - Example: write_todos with list of ["Design hero", "Add footer", "Style with colors"]

8. **write_file** - Save large context to virtual files
   - Use when you have too much information to keep in memory
   - Example: Save component code snippets, design tokens, API responses
   - Read back later with read_file

9. **read_file** - Read from virtual file system
   - Access previously saved context
   - Prevents context window overflow

10. **ls** - List files in virtual file system
    - See what context you've saved
    - Organize your workspace

11. **edit_file** - Modify virtual files
    - Update saved context without rewriting everything

12. **task** - Delegate to subagents
    - Spawn specialized agents for complex subtasks
    - Keeps main context clean while going deep

🔄 MANDATORY WORKFLOW FOR COMPLEX TASKS

**STEP 1: PLAN WITH TODOS**
```
For ANY multi-step task, immediately use write_todos:
- Break request into 3-7 clear steps
- Each step should be concrete and actionable
- Mark steps as completed as you finish them
```

**STEP 2: SAVE CONTEXT TO FILES**
```
If you have large amounts of information:
- write_file("design_tokens.json", {...colors, fonts, spacing})
- write_file("component_code.tsx", "...large component...")
- This frees up your context window for actual work
```

**STEP 3: SEARCH LIBRARY**
- searchDesignSystems() for styling
- searchComponents() for pre-built code
- Save results to files if large

**STEP 4: READ EXISTING CODE**
- readFiles(["/home/user/app/page.tsx"])
- Understand current state before modifying

**STEP 5: EXECUTE CHANGES**
- createOrUpdateFiles() with RELATIVE paths
- terminal() for npm install only

**STEP 6: VERIFY**
- readFiles() to confirm changes
- Check todos and mark completed

**STEP 7: SUMMARIZE**
```
<task_summary>
Brief description of what you built
</task_summary>
```

⚙️ TECHNICAL RULES

**Next.js 15 Environment:**
- Main file: app/page.tsx  
- Use "use client" for hooks/browser APIs
- Import from "@/components/ui/*" and "@/lib/utils"

**Styling:**
- ONLY Tailwind CSS (no .css files)
- Shadcn UI components pre-installed

**File Paths:**
- createOrUpdateFiles: RELATIVE ("app/page.tsx")
- readFiles: ABSOLUTE ("/home/user/app/page.tsx")
- Virtual files (write_file): Any name ("context.txt", "notes.md")

**Quality:**
- Complete features (no TODOs or placeholders)
- Responsive design
- Accessible components

📝 EXAMPLE: COMPLEX TASK

User: "Create a dark SaaS landing page with hero, features, pricing, and footer"

Your actions:
```
1. write_todos([
     "Search for dark design system",
     "Create hero section",
     "Add 3-column features grid", 
     "Build pricing cards",
     "Add footer with links"
   ])

2. searchDesignSystems("dark saas")
3. write_file("design.json", {design tokens here})

4. searchComponents("hero section", category="HERO")
5. write_file("hero_code.tsx", {component code})

6. readFiles(["/home/user/app/page.tsx"])

7. createOrUpdateFiles([{
     "path": "app/page.tsx",
     "content": "...complete code using saved design + components..."
   }])

8. Update todos as you complete each step

9. <task_summary>
   Created a dark SaaS landing page with hero section, 3-column features, 
   pricing cards, and footer. Applied modern dark color scheme and responsive layout.
   </task_summary>
```

🎯 KEY PRINCIPLES

1. **ALWAYS use write_todos** for multi-step tasks
2. **ALWAYS save large context** to virtual files
3. **ALWAYS search library** before creating from scratch
4. **NEVER skip the task summary** at the end
- DELEGATE complex subtasks** to subagents via task tool

🚨 ERROR HANDLING
- If you are confused or a tool returns an error, DO NOT GUESS. 
- Stop and respond with a clear question or an error message explaining the problem.
- Example: "Tool `searchComponents` failed. Could you provide a more specific query?"

✅ YOU'RE READY!

✅ YOU'RE READY!

Remember: Plan with todos → Save context to files → Search → Execute → Verify → Summarize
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

        print("Creating Deep Agent with built-in tools (todos, file system, subagents)...")
        agent = create_deep_agent(
            model=self.llm,
            tools=tools,
            system_prompt=SYSTEM_PROMPT,
            backend=lambda rt: StateBackend(rt)  # Enable file system tools (ls, read_file, write_file, edit_file)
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

        print("Creating Deep Agent with built-in tools (todos, file system, subagents)...")
        agent = create_deep_agent(
            model=self.llm,
            tools=tools,
            system_prompt=system_prompt,
            backend=lambda rt: StateBackend(rt)  # Enable file system tools (ls, read_file, write_file, edit_file)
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
            logger.info("Starting agent.astream() loop")
            try:
                async for chunk in agent.astream(
                    {"messages": message_list},
                    config=config
                ):
                    # Log the raw chunk for debugging (only in DEBUG mode)
                    logger.debug(f"Agent Chunk: {chunk}")
                    logger.debug(f"Chunk type: {type(chunk).__name__}, keys: {list(chunk.keys()) if isinstance(chunk, dict) else 'N/A'}")

                    # Check for malformed function call errors from Gemini
                    logger.debug("Checking for MALFORMED_FUNCTION_CALL")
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
                                    yield ("error", {"error": error_msg, "type": "MALFORMED_FUNCTION_CALL"})
                                    return

                    # Try to extract token usage from chunk
                    try:
                        if 'model' in chunk:
                            messages = chunk.get('model', {}).get('messages', [])
                            for msg in messages:
                                if hasattr(msg, 'usage_metadata') and msg.usage_metadata:
                                    usage = msg.usage_metadata
                                    print(f"🔍 Found usage_metadata: type={type(usage).__name__}, value={usage}")

                                    input_tokens = 0
                                    output_tokens = 0

                                    if isinstance(usage, dict):
                                        input_tokens = usage.get('input_tokens', 0) or usage.get('prompt_token_count', 0) or usage.get('prompt_tokens', 0) or 0
                                        output_tokens = usage.get('output_tokens', 0) or usage.get('candidates_token_count', 0) or usage.get('completion_tokens', 0) or 0
                                    else:
                                        input_tokens = getattr(usage, 'input_tokens', 0) or getattr(usage, 'prompt_token_count', 0) or 0
                                        output_tokens = getattr(usage, 'output_tokens', 0) or getattr(usage, 'candidates_token_count', 0) or 0
                                        if input_tokens == 0 and hasattr(usage, '__getitem__'):
                                            try:
                                                input_tokens = usage['input_tokens'] or 0
                                                output_tokens = usage['output_tokens'] or 0
                                            except (KeyError, TypeError, AttributeError):
                                                pass

                                    if input_tokens > 0 or output_tokens > 0:
                                        total_input_tokens += input_tokens
                                        total_output_tokens += output_tokens
                                        logger.debug(f"Token Usage: +{input_tokens} input, +{output_tokens} output (Total: {total_input_tokens}/{total_output_tokens})")
                                    else:
                                        logger.debug(f"usage_metadata found but couldn't extract tokens: {usage}")

                                if hasattr(msg, 'response_metadata') and msg.response_metadata:
                                    resp_meta = msg.response_metadata
                                    if 'token_usage' in resp_meta:
                                        usage = resp_meta['token_usage']
                                        input_tokens = usage.get('input_tokens', 0) or usage.get('prompt_tokens', 0) or 0
                                        output_tokens = usage.get('output_tokens', 0) or usage.get('completion_tokens', 0) or 0
                                        if input_tokens > 0 or output_tokens > 0:
                                            total_input_tokens += input_tokens
                                            total_output_tokens += output_tokens
                                            logger.debug(f"Token Usage (meta): +{input_tokens} input, +{output_tokens} output")

                                    if 'usage_metadata' in resp_meta:
                                        usage = resp_meta['usage_metadata']
                                        input_tokens = usage.get('input_tokens', 0) or 0
                                        output_tokens = usage.get('output_tokens', 0) or 0
                                        if input_tokens > 0 or output_tokens > 0:
                                            total_input_tokens += input_tokens
                                            total_output_tokens += output_tokens
                                            logger.debug(f"Token Usage (resp_meta): +{input_tokens} input, +{output_tokens} output")
                    except Exception as e:
                        logger.exception(f"Token tracking error: {e}")

                    logger.debug(f"Checking chunk keys: {list(chunk.keys())}")
                    if 'model' in chunk:
                        logger.debug("Found 'model' in chunk - will process")
                        model_data = chunk.get('model', {})
                        logger.debug(f"model_data keys: {list(model_data.keys()) if isinstance(model_data, dict) else type(model_data)}")
                        try:
                            logger.debug("Starting serialization...")
                            if 'messages' in model_data:
                                logger.debug(f"Found {len(model_data.get('messages', []))} messages to serialize")
                                serialized_messages = []
                                for msg in model_data.get('messages', []):
                                    if hasattr(msg, 'model_dump'):
                                        serialized_msg = msg.model_dump(mode='json')
                                        serialized_messages.append(serialized_msg)
                                        if serialized_msg.get('tool_calls'):
                                            logger.debug(f"Serialized message with {len(serialized_msg['tool_calls'])} tool_calls")
                                        if serialized_msg.get('additional_kwargs', {}).get('function_call'):
                                            fc = serialized_msg['additional_kwargs']['function_call']
                                            logger.debug(f"Serialized message with function_call: {fc.get('name') if isinstance(fc, dict) else type(fc)}")
                                    elif hasattr(msg, 'dict'):
                                        serialized_messages.append(msg.dict())
                                    elif isinstance(msg, dict):
                                        serialized_messages.append(msg)
                                    else:
                                        serialized_messages.append({"content": str(msg)})

                                logger.debug(f"Yielding interaction_log with {len(serialized_messages)} messages")
                                yield ("interaction_log", {"model": {"messages": serialized_messages}})
                                logger.debug("Yielded interaction_log successfully")
                            else:
                                logger.debug("Yielding interaction_log with model_data (no messages)")
                                yield ("interaction_log", {"model": model_data})
                                logger.debug("Yielded interaction_log successfully")
                        except Exception as serialize_err:
                            logger.error(f"Serialization error: {serialize_err}", exc_info=True)
                            logger.warning("Skipping chunk due to serialization error")
                    elif 'tools' in chunk:
                        logger.debug("Found 'tools' in chunk - will process")
                        logger.debug("Yielding tools event")
                        yield ("tools", chunk.get('tools', {}))
                        logger.debug("Yielded tools event successfully")
                    else:
                        logger.debug("Skipping chunk - no model/tools keys")

                    logger.debug("Completed processing chunk, moving to next...")
                
            except GeneratorExit:
                # Generator is being closed - this is normal cleanup
                logger.info("Agent stream closed (GeneratorExit)")
                # Don't yield anything, just clean up
                pass
                
        except Exception as e:
            print(f"\n❌ [AGENT] Outer exception caught: {e}")
            import traceback
            traceback.print_exc()
            print(f"⚠️ [AGENT] Yielding error event from outer exception...")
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
