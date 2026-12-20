import { ArrowRightLeft } from "lucide-react";
import { useState } from "react";

import { cx } from "@/lib/cx";
import type { WorkflowColumn } from "@/lib/types";

interface MoveMenuProps {
  targets: WorkflowColumn[];
  onMove: (columnId: string) => void;
}

export function MoveMenu({ targets, onMove }: MoveMenuProps) {
  const [open, setOpen] = useState(false);

  return (
    <div className="relative">
      <button
        type="button"
        aria-label="Move card"
        aria-haspopup="menu"
        aria-expanded={open}
        onClick={() => setOpen((current) => !current)}
        className={cx(
          "rounded p-0.5 text-ink-muted transition-colors duration-150 ease-out hover:bg-hover hover:text-ink focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent sm:opacity-0 sm:group-hover:opacity-100 sm:focus-visible:opacity-100",
          open ? "sm:opacity-100" : null,
        )}
      >
        <ArrowRightLeft size={14} strokeWidth={1.75} aria-hidden="true" />
      </button>

      {open ? (
        <>
          <button
            type="button"
            tabIndex={-1}
            aria-hidden="true"
            onClick={() => setOpen(false)}
            className="fixed inset-0 z-10 cursor-default"
          />
          <div
            role="menu"
            aria-label="Move card to column"
            className="absolute bottom-7 right-0 z-20 w-44 rounded-md border border-hairline bg-surface p-1 shadow-quiet"
          >
            <p className="px-2 py-1 text-xs text-ink-muted">Move to</p>
            {targets.map((target) => (
              <button
                key={target.id}
                type="button"
                role="menuitem"
                onClick={() => {
                  setOpen(false);
                  onMove(target.id);
                }}
                className="block w-full rounded px-2 py-1.5 text-left text-xs text-ink transition-colors duration-150 ease-out hover:bg-hover focus-visible:bg-hover focus-visible:outline-none"
              >
                {target.label}
              </button>
            ))}
          </div>
        </>
      ) : null}
    </div>
  );
}
