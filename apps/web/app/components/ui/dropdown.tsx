import React, { useEffect, useId, useMemo, useRef, useState } from "react";

import { cn } from "~/lib/utils";
import { tokens } from "~/styles/tokens";

export type DropdownOption<T extends string | number> = {
  value: T;
  label: string;
};

type DropdownSize = "sm" | "md";

export function Dropdown<T extends string | number>({
  label,
  value,
  options,
  onChange,
  disabled,
  size = "md",
  containerClassName,
  triggerClassName,
  menuClassName,
}: {
  label?: string;
  value: T;
  options: DropdownOption<T>[];
  onChange: (value: T) => void;
  disabled?: boolean;
  size?: DropdownSize;
  containerClassName?: string;
  triggerClassName?: string;
  menuClassName?: string;
}) {
  const id = useId();
  const listboxId = `${id}-listbox`;

  const [open, setOpen] = useState(false);
  const [activeIndex, setActiveIndex] = useState<number>(-1);
  const wrapperRef = useRef<HTMLDivElement | null>(null);
  const buttonRef = useRef<HTMLButtonElement | null>(null);
  const listRef = useRef<HTMLDivElement | null>(null);

  const selected = useMemo(() => {
    return options.find((o) => o.value === value) || null;
  }, [options, value]);

  const baseTriggerClassName =
    size === "sm"
      ? "flex h-9 w-full items-center justify-between border border-neutral-800 bg-black px-3 text-xs text-white outline-none"
      : "flex h-10 w-full items-center justify-between border border-neutral-800 bg-black px-3 text-sm text-white outline-none";

  const baseMenuClassName =
    "absolute z-50 mt-2 w-full border border-neutral-800 bg-black p-1 outline-none";

  useEffect(() => {
    if (!open) return;

    // Focus the listbox so arrow keys work immediately.
    queueMicrotask(() => {
      listRef.current?.focus();
    });
  }, [open]);

  useEffect(() => {
    if (!open) return;

    const onDocMouseDown = (e: MouseEvent) => {
      const el = wrapperRef.current;
      if (!el) return;
      if (e.target instanceof Node && !el.contains(e.target)) {
        setOpen(false);
      }
    };

    const onDocKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        e.preventDefault();
        setOpen(false);
        buttonRef.current?.focus();
      }
    };

    document.addEventListener("mousedown", onDocMouseDown);
    document.addEventListener("keydown", onDocKeyDown);
    return () => {
      document.removeEventListener("mousedown", onDocMouseDown);
      document.removeEventListener("keydown", onDocKeyDown);
    };
  }, [open]);

  const openWithActiveSelection = () => {
    const idx = options.findIndex((o) => o.value === value);
    setActiveIndex(idx);
    setOpen(true);
  };

  const onButtonKeyDown = (e: React.KeyboardEvent<HTMLButtonElement>) => {
    if (disabled) return;

    if (e.key === "ArrowDown" || e.key === "Enter" || e.key === " ") {
      e.preventDefault();
      openWithActiveSelection();
    }
  };

  const onListKeyDown = (e: React.KeyboardEvent<HTMLDivElement>) => {
    if (e.key === "ArrowDown") {
      e.preventDefault();
      setActiveIndex((i) => Math.min(options.length - 1, (i < 0 ? 0 : i) + 1));
      return;
    }
    if (e.key === "ArrowUp") {
      e.preventDefault();
      setActiveIndex((i) => Math.max(0, (i < 0 ? 0 : i) - 1));
      return;
    }
    if (e.key === "Home") {
      e.preventDefault();
      setActiveIndex(0);
      return;
    }
    if (e.key === "End") {
      e.preventDefault();
      setActiveIndex(options.length - 1);
      return;
    }
    if (e.key === "Enter") {
      e.preventDefault();
      const opt = options[activeIndex];
      if (opt) {
        onChange(opt.value);
        setOpen(false);
        buttonRef.current?.focus();
      }
      return;
    }
  };

  return (
    <div ref={wrapperRef} className={cn("relative", containerClassName)}>
      {label ? (
        <div className="mb-2 block text-xs font-light text-neutral-400">
          {label}
        </div>
      ) : null}

      <button
        ref={buttonRef}
        type="button"
        aria-haspopup="listbox"
        aria-expanded={open}
        aria-controls={listboxId}
        disabled={disabled}
        onClick={() => {
          if (disabled) return;
          if (open) {
            setOpen(false);
          } else {
            openWithActiveSelection();
          }
        }}
        onKeyDown={onButtonKeyDown}
        className={cn(
          baseTriggerClassName,
          open ? "border-neutral-600" : "",
          disabled ? "opacity-60" : "",
          triggerClassName,
        )}
      >
        <span className="truncate">{selected?.label ?? String(value)}</span>
        <span className="text-neutral-500">▾</span>
      </button>

      {open ? (
        <div
          id={listboxId}
          ref={listRef}
          role="listbox"
          tabIndex={0}
          onKeyDown={onListKeyDown}
          className={cn(
            baseMenuClassName,
            tokens.colors.background.root,
            menuClassName,
          )}
        >
          {options.map((opt, idx) => {
            const isSelected = opt.value === value;
            const isActive = idx === activeIndex;
            return (
              <button
                key={String(opt.value)}
                type="button"
                role="option"
                aria-selected={isSelected}
                onMouseEnter={() => setActiveIndex(idx)}
                onClick={() => {
                  onChange(opt.value);
                  setOpen(false);
                  buttonRef.current?.focus();
                }}
                className={cn(
                  "w-full px-3 py-2 text-left text-sm text-neutral-200",
                  size === "sm" ? "text-xs" : "text-sm",
                  isActive ? "bg-neutral-900" : "bg-transparent",
                  isSelected ? "text-white" : "",
                )}
              >
                {opt.label}
              </button>
            );
          })}
        </div>
      ) : null}
    </div>
  );
}
