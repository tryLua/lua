"""
CLI interface for Lua AI Builder
"""
import argparse
import asyncio
import sys
from src.functions.generate_v2 import generate_code
from src.database.client import connect_db, disconnect_db

async def run_cli_async(prompt: str):
    """Run the AI agent with the given prompt"""
    print(f"🤖 Running Lua AI Builder with prompt: {prompt}\n")
    
    # Ensure DB is connected (for persistence)
    await connect_db()
    
    try:
        async for event in generate_code(prompt=prompt):
            event_type = event.get("type")
            data = event.get("data")
            
            if event_type == "content":
                # Print content chunks directly
                if data and "text" in data:
                    print(data["text"], end="", flush=True)
            elif event_type == "interaction_log":
                # Print tool calls or other logs nicely
                if data:
                    # Simplified log printing
                    pass
            elif event_type == "error":
                print(f"\n❌ Error: {data.get('error')}")
                
        print("\n\n✅ Done!")
        
    except Exception as e:
        print(f"\n❌ CLI Error: {e}")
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
        print("\n👋 Exiting...")
        sys.exit(0)

if __name__ == "__main__":
    main()
