"""
CLI interface for Lua AI Builder
"""
import argparse
import asyncio
import logging
import sys
from src.functions.generate_v2 import generate_code
from src.database.client import connect_db, disconnect_db
from src.utils.logging import configure_logging


logger = logging.getLogger(__name__)

async def run_cli_async(prompt: str):
    """Run the AI agent with the given prompt"""
    configure_logging()
    logger.info("Running Lua AI Builder", extra={"prompt": prompt})
    sys.stdout.write(f"🤖 Running Lua AI Builder with prompt: {prompt}\n\n")
    sys.stdout.flush()
    
    # Ensure DB is connected (for persistence)
    await connect_db()
    
    try:
        async for event in generate_code(prompt=prompt):
            event_type = event.get("type")
            data = event.get("data")
            
            if event_type == "content":
                # Print content chunks directly
                if data and "text" in data:
                    sys.stdout.write(str(data["text"]))
                    sys.stdout.flush()
            elif event_type == "interaction_log":
                # Print tool calls or other logs nicely
                if data:
                    # Simplified log printing
                    pass
            elif event_type == "error":
                err = data.get("error") if isinstance(data, dict) else data
                logger.error("CLI event error", extra={"error": str(err)})
                sys.stdout.write(f"\n❌ Error: {err}")
                sys.stdout.flush()
                
        logger.info("CLI completed successfully")
        sys.stdout.write("\n\n✅ Done!\n")
        sys.stdout.flush()
        
    except Exception as e:
        logger.error("CLI error", exc_info=True)
        sys.stdout.write(f"\n❌ CLI Error: {e}\n")
        sys.stdout.flush()
    finally:
        await disconnect_db()

def main():
    """Entry point for standalone CLI usage"""
    parser = argparse.ArgumentParser(description="AI Web Builder CLI")
    parser.add_argument("prompt", nargs="?", help="The prompt for the AI agent", default="Create a simple landing page")
    
    args = parser.parse_args()
    
    # Run async main
    try:
        asyncio.run(run_cli_async(args.prompt))
    except KeyboardInterrupt:
        logger.info("CLI interrupted by user")
        sys.stdout.write("\n👋 Exiting...\n")
        sys.stdout.flush()
        sys.exit(0)

if __name__ == "__main__":
    main()
