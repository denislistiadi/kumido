import { Check, Copy, GitBranch } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import { cn } from "@/lib/utils";

type CopyState = "idle" | "copied" | "failed";

interface BranchCopyButtonProps {
  branchName: string;
  className?: string;
  copiedClassName?: string;
}

export function BranchCopyButton({
  branchName,
  className,
  copiedClassName,
}: BranchCopyButtonProps) {
  const [copyState, setCopyState] = useState<CopyState>("idle");
  const copyTimerRef = useRef<number | null>(null);

  useEffect(() => {
    return () => {
      if (copyTimerRef.current !== null) {
        window.clearTimeout(copyTimerRef.current);
      }
    };
  }, []);

  async function copyBranch() {
    try {
      if (typeof navigator.clipboard?.writeText !== "function") {
        throw new Error("Clipboard unavailable");
      }
      await navigator.clipboard.writeText(branchName);
      setCopyState("copied");
      toast.success("Branch copied", { description: branchName });
    } catch {
      setCopyState("failed");
      toast.error("Copy failed");
    }
    if (copyTimerRef.current !== null) {
      window.clearTimeout(copyTimerRef.current);
    }
    copyTimerRef.current = window.setTimeout(() => {
      setCopyState("idle");
      copyTimerRef.current = null;
    }, 1600);
  }

  const copyTitle =
    copyState === "copied"
      ? "Copied"
      : copyState === "failed"
        ? "Copy failed"
        : "Copy branch name";

  return (
    <Tooltip>
      <TooltipTrigger asChild>
        <Button
          type="button"
          variant="ghost"
          size="sm"
          onClick={() => void copyBranch()}
          aria-label={`Copy branch name ${branchName}`}
          title={copyTitle}
          className={cn(
            "h-6 max-w-full min-w-0 justify-start gap-1 px-1.5 font-mono text-xs font-normal text-ink-secondary hover:text-foreground",
            className,
          )}
        >
          <GitBranch size={12} strokeWidth={1.75} aria-hidden="true" className="shrink-0" />
          <span className="truncate">{branchName}</span>
          {copyState === "copied" ? (
            <Check
              size={12}
              strokeWidth={1.75}
              aria-hidden="true"
              className={cn("shrink-0 text-status-pass-fg", copiedClassName)}
            />
          ) : (
            <Copy size={12} strokeWidth={1.75} aria-hidden="true" className="shrink-0" />
          )}
          <span className="sr-only" aria-live="polite">
            {copyState === "copied"
              ? "Branch name copied"
              : copyState === "failed"
                ? "Copy failed"
                : ""}
          </span>
        </Button>
      </TooltipTrigger>
      <TooltipContent>{copyTitle}</TooltipContent>
    </Tooltip>
  );
}
