from e2b_code_interpreter import Sandbox
from src.config.settings import Config

class SandboxManager:
    @staticmethod
    def create_sandbox():
        print("Starting E2B Sandbox...")
        try:
            sandbox = Sandbox.create(Config.TEMPLATE_NAME)
            print(f"Sandbox created. ID: {sandbox.sandbox_id}")
        except Exception as e:
            print(f"Error creating sandbox: {e}")
            print("Trying default sandbox...")
            sandbox = Sandbox.create()
        
        sandbox.set_timeout(1800) # 30 minutes
        return sandbox

    @staticmethod
    def get_url(sandbox: Sandbox, port: int = 3000):
        return f"https://{sandbox.get_host(port)}"
