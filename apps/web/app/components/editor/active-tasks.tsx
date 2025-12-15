import {
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  Circle,
  ListTodo,
} from "lucide-react";
import { useState } from "react";
import type { TodoItem } from "./types";
import { FEATURES } from "../../config/features";

interface ActiveTasksProps {
  tasks: TodoItem[];
}

export function ActiveTasks({ tasks }: ActiveTasksProps) {
  const [isTodoOpen, setIsTodoOpen] = useState(true);

  if (!FEATURES.showTodos || tasks.length === 0) return null;

  return (
    <div className="border-b border-neutral-800">
      <button
        onClick={() => setIsTodoOpen(!isTodoOpen)}
        className={`flex w-full items-center justify-between px-4 py-2 text-[10px] font-bold tracking-wider text-neutral-600 uppercase transition-colors hover:bg-neutral-900 ${
          isTodoOpen && "border-b border-neutral-800"
        }`}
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
                className="group flex items-center gap-3 px-2 py-1.5 transition-colors hover:bg-neutral-900"
              >
                {todo.status === "done" ? (
                  <CheckCircle2 className="h-3.5 w-3.5 text-green-500" />
                ) : (
                  <Circle className="h-3.5 w-3.5 animate-pulse text-neutral-600 group-hover:text-neutral-300" />
                )}
                <span
                  className={`text-xs font-light ${
                    todo.status === "done"
                      ? "text-neutral-600 line-through"
                      : "text-neutral-400 group-hover:text-neutral-300"
                  }`}
                >
                  {typeof todo.label === "string"
                    ? todo.label
                    : String(todo.label)}
                </span>
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}
