import asyncio
import os
import sys
from dotenv import load_dotenv

# Load env vars
load_dotenv()

# Force Vertex AI provider
os.environ["AI_PROVIDER"] = "vertexai"
os.environ["AI_MODEL_NAME"] = "gemini-2.5-pro"

# Add src to path
sys.path.append(os.path.join(os.getcwd(), "apps", "api"))

from src.database.client import db
from src.agent.clone_agent import CloneAgent, CloneAgentContext

async def test_clone_agent_real():
    print("Connecting to database...")
    await db.connect()
    
    try:
        # 1. Find a template to test with
        template = await db.websitetemplate.find_first()
        if not template:
            print("No templates found in database to test with.")
            return
        
        template_id = template.id
        print(f"Testing CloneAgent with Template ID: {template_id} ({template.label})")
        
        # 2. Setup Context
        context = CloneAgentContext(
            template_id=template_id,
            run_id="test-run",
            task_id="test-task"
        )
        
        agent = CloneAgent(context)
        
        # 3. Sample HTML (very small for testing)
        html = f"""
        <html>
            <body>
                <nav>
                    <a href="/">Home</a>
                    <a href="/about">About</a>
                </nav>
                <main>
                    <h1>Hello from Test</h1>
                    <p>This is a test of the Clone Agent integration with Vertex AI.</p>
                    <button style="background-color: blue; color: white;">Click Me</button>
                </main>
            </body>
        </html>
        """
        
        print("\nStarting Clone Agent streaming...")
        print("-" * 30)
        
        # 4. Run Streaming
        async for event_type, data in agent.run_streaming(
            html=html,
            url="https://test.com",
            title="Test Page"
        ):
            if event_type == "status":
                print(f"[STATUS] Phase: {data.get('phase')}")
            elif event_type == "thinking":
                print(f"[THINKING] {len(data.get('content', ''))} chars")
            elif event_type == "thinking_chunk":
                # Just print a snippet of text output
                content = data.get('content', '')
                if len(content) > 50:
                    content = content[:50] + "..."
                print(f"[TEXT] {content}")
            elif event_type == "file_stored":
                print(f"[FILE] Saved: {data.get('file_path')} ({data.get('size')} chars)")
            elif event_type == "complete":
                print(f"\n🎉 SUCCESS: Created {len(data.get('stored_files', []))} files")
                print(f"Tokens: {data.get('total_tokens')}")
            elif event_type == "error":
                print(f"\n❌ ERROR: {data.get('message')}")
                
        print("-" * 30)
        
    finally:
        print("Disconnecting from database...")
        await db.disconnect()

if __name__ == "__main__":
    asyncio.run(test_clone_agent_real())
