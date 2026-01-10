from typing import List, Optional
from pydantic import BaseModel, Field
from langchain_core.tools import StructuredTool
from e2b_code_interpreter import Sandbox
from src.tools.actions import save_content, read_content, run_command

class CreateOrUpdateFilesInput(BaseModel):
    files: List[dict] = Field(..., description="List of files to create or update. Each item must have 'path' (relative) and 'content'.")

    class Config:
        arbitrary_types_allowed = True

class ReadFilesInput(BaseModel):
    paths: List[str] = Field(..., description="List of relative paths to read.")

    class Config:
        arbitrary_types_allowed = True

class TerminalInput(BaseModel):
    command: str = Field(..., description="Shell command to execute.")

    class Config:
        arbitrary_types_allowed = True

class E2BToolSet:
    def __init__(self, sandbox: Sandbox):
        self.sandbox = sandbox

    def create_or_update_files(self, files: List[dict]) -> str:
        results = []
        for f in files:
            path = f.get("path")
            content = f.get("content")
            if not path or content is None:
                results.append(f"Error: Missing path or content for file {f}")
                continue
            res = save_content(self.sandbox, path, content)
            results.append(res)
        return "\n".join(results)

    def read_files_sandbox(self, paths: List[str]) -> str:
        results = []
        for p in paths:
            content = read_content(self.sandbox, p)
            results.append(f"File: {p}\nContent:\n{content}")
        return "\n".join(results)

    def terminal(self, command: str) -> str:
        return run_command(self.sandbox, command)

    def get_tools(self) -> List[StructuredTool]:
        return [
            StructuredTool.from_function(
                func=self.create_or_update_files,
                name="createOrUpdateFiles",
                description="Create or update files in the sandbox. Use this to write code.",
                args_schema=CreateOrUpdateFilesInput
            ),
            StructuredTool.from_function(
                func=self.read_files_sandbox,
                name="readFilesSandbox",
                description="Read files from the sandbox.",
                args_schema=ReadFilesInput
            ),
            StructuredTool.from_function(
                func=self.terminal,
                name="terminal",
                description="Run shell commands in the sandbox.",
                args_schema=TerminalInput
            )
        ]
