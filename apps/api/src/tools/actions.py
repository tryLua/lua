import json
from e2b_code_interpreter import Sandbox

def save_content(sandbox: Sandbox, path: str, content: str):
    """
    Save content to a file in the sandbox.
    """
    try:
        sandbox.files.write(path, content)
        return f"Successfully saved file to {path}"
    except Exception as e:
        return f"Error saving file {path}: {str(e)}"

def read_content(sandbox: Sandbox, path: str):
    """
    Read content from a file in the sandbox.
    """
    try:
        content = sandbox.files.read(path)
        return content
    except Exception as e:
        return f"Error reading file {path}: {str(e)}"

def run_command(sandbox: Sandbox, command: str):
    """
    Run a shell command in the sandbox.
    """
    try:
        exec_result = sandbox.commands.run(command)
        output = ""
        if exec_result.stdout:
            output += f"STDOUT:\n{exec_result.stdout}\n"
        if exec_result.stderr:
            output += f"STDERR:\n{exec_result.stderr}\n"
        if not output:
            output = "Command executed successfully with no output."
        return output
    except Exception as e:
        return f"Error executing command '{command}': {str(e)}"

def list_files(sandbox: Sandbox, path: str = "."):
    """
    List files in a directory.
    """
    try:
        files = sandbox.files.list(path)
        return json.dumps([f.name for f in files], indent=2)
    except Exception as e:
        return f"Error listing files in {path}: {str(e)}"
