import { CheckCircle2, ChevronDown, ChevronRight, Circle, ListTodo } from "lucide-react";
import { useState } from "react";
import { cn } from "~/lib/utils";
import { tokens } from "~/styles/tokens";
import type { TodoItem } from "./types";

interface ActiveTasksProps {
  tasks: TodoItem[];
}

export function ActiveTasks({ tasks }: ActiveTasksProps) {
  const [isTodoOpen, setIsTodoOpen] = useState(true);

  if (tasks.length === 0) return null;

  return (
    <div className={cn("border-b", tokens.colors.border.subtle)}>
      <button
        onClick={() => setIsTodoOpen(!isTodoOpen)}
        className={cn(
          "flex w-full items-center justify-between px-4 py-2 text-[10px] font-bold tracking-wider transition-colors uppercase cursor-pointer",
          tokens.colors.text.tertiary,
          "hover:bg-neutral-900",
          isTodoOpen && cn("border-b", tokens.colors.border.subtle)
        )}
      >
        <div className="flex items-center gap-2">
          <ListTodo className="h-3.5 w-3.5" />
          <span className="leading-none">Active Tasks</span>
        </div>
        {isTodoOpen ? (
          <ChevronDown className="h-3.5 w-3.5" />
        ) : (
          <ChevronRight className="h-3.5 w-3.5" />
        )}
      </button>

      {isTodoOpen && (
        <div className="px-2 py-1.5">
          <ul className="space-y-0.5">
            {tasks.map((todo) => (
              <li
                key={todo.id}
                className="group flex items-center gap-3 rounded-md px-2 py-1.5 hover:bg-neutral-900 transition-colors cursor-pointer"
              >
                {todo.status === "done" ? (
                  <CheckCircle2 className="h-3.5 w-3.5 text-green-500" />
                ) : (
                  <Circle className={cn("h-3.5 w-3.5 animate-pulse group-hover:text-neutral-300", tokens.colors.text.tertiary)} />
                )}
                <span
                  className={cn(
                    "text-xs",
                    todo.status === "done"
                      ? cn("line-through", tokens.colors.text.tertiary)
                      : cn("group-hover:text-neutral-300", tokens.colors.text.secondary)
                  )}
                >
                  {todo.label}
                </span>
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}
