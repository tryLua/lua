
================================================================================
TOOLS DOCUMENTATION - All Available Agent Tools & Schemas
================================================================================

## 1. E2B SANDBOX TOOLS (File & Terminal Operations)
------------------------------------------------------------

### createOrUpdateFiles
Description: Create or update files in the sandbox. Use this to write code.
Schema:
{
  "properties": {
    "files": {
      "description": "List of files to create or update. Each item must have 'path' (relative) and 'content'.",
      "items": {
        "additionalProperties": true,
        "type": "object"
      },
      "title": "Files",
      "type": "array"
    }
  },
  "required": [
    "files"
  ],
  "title": "CreateOrUpdateFilesInput",
  "type": "object"
}

### readFilesSandbox
Description: Read files from the sandbox.
Schema:
{
  "properties": {
    "paths": {
      "description": "List of relative paths to read.",
      "items": {
        "type": "string"
      },
      "title": "Paths",
      "type": "array"
    }
  },
  "required": [
    "paths"
  ],
  "title": "ReadFilesInput",
  "type": "object"
}

### terminal
Description: Run shell commands in the sandbox.
Schema:
{
  "properties": {
    "command": {
      "description": "Shell command to execute.",
      "title": "Command",
      "type": "string"
    }
  },
  "required": [
    "command"
  ],
  "title": "TerminalInput",
  "type": "object"
}


## 2. RETRIEVAL TOOLS (Template & Component Search)
------------------------------------------------------------

### searchComponents
Description: Search for specific React components (hero, nav, cards) from the global database.
Schema:
{
  "properties": {
    "query": {
      "description": "Semantic query for the component (e.g., 'Bento grid hero', '3-column feature grid').",
      "title": "Query",
      "type": "string"
    },
    "category": {
      "anyOf": [
        {
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "description": "Filter by category (HERO, FEATURE, CTA, etc.)",
      "title": "Category"
    },
    "layout": {
      "anyOf": [
        {
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "description": "Filter by layout (GRID_3, SPLIT_LEFT, etc.)",
      "title": "Layout"
    },
    "visual_density": {
      "anyOf": [
        {
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "description": "Filter by density (LOW, MEDIUM, HIGH)",
      "title": "Visual Density"
    },
    "has_image": {
      "anyOf": [
        {
          "type": "boolean"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "description": "Filter components with images",
      "title": "Has Image"
    },
    "has_form": {
      "anyOf": [
        {
          "type": "boolean"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "description": "Filter components with forms",
      "title": "Has Form"
    },
    "limit": {
      "default": 3,
      "description": "Max candidates to consider (top N). One result is returned, randomly picked from these candidates.",
      "title": "Limit",
      "type": "integer"
    }
  },
  "required": [
    "query"
  ],
  "title": "SearchComponentInput",
  "type": "object"
}

### findWebsiteTemplate
Description: Find the best matching WebsiteTemplate with stored React/Next.js component files.
Schema:
{
  "properties": {
    "query": {
      "description": "Semantic query describing the landing page/template you want.",
      "title": "Query",
      "type": "string"
    },
    "theme": {
      "anyOf": [
        {
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "description": "Theme filter (e.g., 'dark', 'light', 'minimal').",
      "title": "Theme"
    },
    "design": {
      "anyOf": [
        {
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "description": "Design filter (e.g., 'bento', 'editorial', 'split hero').",
      "title": "Design"
    },
    "style": {
      "anyOf": [
        {
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "description": "Style filter (e.g., 'modern', 'playful', 'corporate').",
      "title": "Style"
    },
    "industries": {
      "anyOf": [
        {
          "items": {
            "type": "string"
          },
          "type": "array"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "description": "Industries filter (e.g., ['fintech','saas']). Matches any overlap.",
      "title": "Industries"
    },
    "tags": {
      "anyOf": [
        {
          "items": {
            "type": "string"
          },
          "type": "array"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "description": "Tags filter (e.g., ['landing','pricing','waitlist']). Matches any overlap.",
      "title": "Tags"
    },
    "filter_limit": {
      "default": 10,
      "description": "First-stage filter size (apply hard filters, then consider up to this many for semantic ranking).",
      "title": "Filter Limit",
      "type": "integer"
    },
    "top_k": {
      "default": 3,
      "description": "Randomly pick one from the top K semantically-ranked templates (after filtering).",
      "title": "Top K",
      "type": "integer"
    },
    "seed": {
      "anyOf": [
        {
          "type": "integer"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "description": "Optional seed to make the random choice reproducible.",
      "title": "Seed"
    }
  },
  "required": [
    "query"
  ],
  "title": "FindWebsiteTemplateInput",
  "type": "object"
}

### getWebsiteTemplateFile
Description: Fetch a single stored file for a WebsiteTemplate by template_id + file_path.
Schema:
{
  "properties": {
    "template_id": {
      "description": "WebsiteTemplate ID.",
      "title": "Template Id",
      "type": "string"
    },
    "file_path": {
      "description": "Relative file path (e.g., 'app/page.tsx', 'components/Hero.tsx').",
      "title": "File Path",
      "type": "string"
    }
  },
  "required": [
    "template_id",
    "file_path"
  ],
  "title": "GetWebsiteTemplateFileInput",
  "type": "object"
}


## 3. DEEPAGENTS BUILT-IN TOOLS (Planning & File System)
------------------------------------------------------------

### write_todos
Description: Use this tool to create and manage a structured task list for your current work session. This helps you track progress, organize complex tasks, and demonstrate thoroughness to the user.

Only use this...
Schema:
{
  "$defs": {
    "Todo": {
      "description": "A single todo item with content and status.",
      "properties": {
        "content": {
          "title": "Content",
          "type": "string"
        },
        "status": {
          "enum": [
            "pending",
            "in_progress",
            "completed"
          ],
          "title": "Status",
          "type": "string"
        }
      },
      "required": [
        "content",
        "status"
      ],
      "title": "Todo",
      "type": "object"
    }
  },
  "description": "Create and manage a structured task list for your current work session.",
  "properties": {
    "todos": {
      "items": {
        "$ref": "#/$defs/Todo"
      },
      "title": "Todos",
      "type": "array"
    },
    "tool_call_id": {
      "title": "Tool Call Id",
      "type": "string"
    }
  },
  "required": [
    "todos",
    "tool_call_id"
  ],
  "title": "write_todos",
  "type": "object"
}


### Built-in File Tools (from StateBackend)
DeepAgents also provides these file tools via StateBackend:
- ls: List directory contents
- read_file: Read a file
- write_file: Write a file
- edit_file: Edit a file
- glob: Find files by pattern
- grep: Search file contents
- execute: Run shell commands (if sandbox backend)
(.venv) mugilansakthivel@Mugilans-MacBook-Pro api % 