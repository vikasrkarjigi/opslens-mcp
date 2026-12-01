"use client";

import clsx from "clsx";

/**
 * Accessible tab bar. `tabs` is [{ id, label, Icon, count?, live?, disabled? }].
 * Arrow keys move between tabs, matching the WAI-ARIA tabs pattern.
 */
export default function Tabs({ tabs, active, onChange }) {
  function onKeyDown(e) {
    if (e.key !== "ArrowRight" && e.key !== "ArrowLeft") return;
    const enabled = tabs.filter((t) => !t.disabled);
    const idx = enabled.findIndex((t) => t.id === active);
    const next = enabled[(idx + (e.key === "ArrowRight" ? 1 : -1) + enabled.length) % enabled.length];
    onChange(next.id);
    document.getElementById(`tab-${next.id}`)?.focus();
  }

  return (
    <div
      role="tablist"
      aria-label="Investigation views"
      onKeyDown={onKeyDown}
      className="flex gap-1 overflow-x-auto rounded-2xl border border-border bg-white/80 p-1.5 shadow-card backdrop-blur"
    >
      {tabs.map(({ id, label, Icon, count, live, disabled }) => {
        const selected = id === active;
        return (
          <button
            key={id}
            id={`tab-${id}`}
            role="tab"
            aria-selected={selected}
            aria-controls={`panel-${id}`}
            tabIndex={selected ? 0 : -1}
            disabled={disabled}
            onClick={() => onChange(id)}
            className={clsx(
              "relative flex flex-1 min-w-fit items-center justify-center gap-2 whitespace-nowrap rounded-xl px-4 py-2.5 text-sm font-semibold transition-all",
              "focus:outline-none focus-visible:ring-4 focus-visible:ring-indigo-500/25",
              selected
                ? "bg-gradient-to-b from-indigo-500 to-indigo-600 text-white shadow-sm shadow-indigo-600/30"
                : "text-slate-600 hover:bg-indigo-50 hover:text-indigo-700",
              disabled && "opacity-40 cursor-not-allowed hover:bg-transparent hover:text-slate-600"
            )}
          >
            <Icon size={15} />
            {label}
            {count != null && (
              <span
                className={clsx(
                  "rounded-md px-1.5 py-0.5 font-mono text-[11px] leading-none",
                  selected ? "bg-white/20 text-white" : "bg-slate-100 text-slate-600"
                )}
              >
                {count}
              </span>
            )}
            {live && (
              <span
                className={clsx(
                  "h-1.5 w-1.5 rounded-full pulse-dot",
                  selected ? "bg-white" : "bg-amber-500"
                )}
              />
            )}
          </button>
        );
      })}
    </div>
  );
}
