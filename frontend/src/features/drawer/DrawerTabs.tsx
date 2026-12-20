import type { KeyboardEvent } from "react";

import { cx } from "@/lib/cx";

export const drawerTabs = [
  { id: "brief", label: "Brief" },
  { id: "live-log", label: "Live Log" },
  { id: "diff", label: "Git Diff" },
  { id: "handoff", label: "Handoff" },
] as const;

export type DrawerTabId = (typeof drawerTabs)[number]["id"];

interface DrawerTabsProps {
  activeTab: DrawerTabId;
  onChange: (tab: DrawerTabId) => void;
}

export function DrawerTabs({ activeTab, onChange }: DrawerTabsProps) {
  function handleKeyDown(event: KeyboardEvent<HTMLButtonElement>, index: number) {
    if (event.key !== "ArrowRight" && event.key !== "ArrowLeft") {
      return;
    }
    event.preventDefault();
    const direction = event.key === "ArrowRight" ? 1 : -1;
    const nextIndex = (index + direction + drawerTabs.length) % drawerTabs.length;
    const nextTab = drawerTabs[nextIndex];
    if (nextTab === undefined) {
      return;
    }
    onChange(nextTab.id);
    document.getElementById(`drawer-tab-${nextTab.id}`)?.focus();
  }

  return (
    <div
      role="tablist"
      aria-label="Card sections"
      className="flex shrink-0 items-center gap-1 border-b border-hairline bg-surface px-4"
    >
      {drawerTabs.map((tab, index) => {
        const selected = tab.id === activeTab;
        return (
          <button
            key={tab.id}
            id={`drawer-tab-${tab.id}`}
            type="button"
            role="tab"
            aria-selected={selected}
            aria-controls={`drawer-panel-${tab.id}`}
            tabIndex={selected ? 0 : -1}
            onClick={() => onChange(tab.id)}
            onKeyDown={(event) => handleKeyDown(event, index)}
            className={cx(
              "-mb-px border-b-2 px-3 py-2.5 text-[13px] font-medium transition-colors duration-150 ease-out focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-accent",
              selected
                ? "border-accent text-ink"
                : "border-transparent text-ink-secondary hover:text-ink",
            )}
          >
            {tab.label}
          </button>
        );
      })}
    </div>
  );
}
