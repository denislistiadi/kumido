export type DiffLineKind = "add" | "delete" | "context" | "meta";

export interface DiffLine {
  kind: DiffLineKind;
  oldLine: number | null;
  newLine: number | null;
  content: string;
}

export interface DiffHunk {
  header: string;
  lines: DiffLine[];
}

export interface DiffFile {
  path: string;
  hunks: DiffHunk[];
  additions: number;
  deletions: number;
  isBinary: boolean;
}

function pathFromDiffHeader(line: string): string {
  const match = /^diff --git a\/(.+) b\/(.+)$/.exec(line);
  if (match === null) {
    return "Changes";
  }
  const right = match[2];
  const left = match[1];
  if (right !== undefined && right.length > 0) {
    return right;
  }
  if (left !== undefined && left.length > 0) {
    return left;
  }
  return "Changes";
}

function cleanDiffPath(rawPath: string): string | null {
  const value = (rawPath.split("\t")[0] ?? "").trim();
  if (value.length === 0 || value === "/dev/null") {
    return null;
  }
  if (value.startsWith("a/") || value.startsWith("b/")) {
    return value.slice(2);
  }
  return value;
}

function parseHunkHeader(header: string): { oldStart: number; newStart: number } | null {
  const match = /^@@ -(\d+)(?:,\d+)? \+(\d+)(?:,\d+)? @@/.exec(header);
  if (match === null) {
    return null;
  }
  const oldRaw = match[1];
  const newRaw = match[2];
  if (oldRaw === undefined || newRaw === undefined) {
    return null;
  }
  const oldStart = Number(oldRaw);
  const newStart = Number(newRaw);
  if (!Number.isFinite(oldStart) || !Number.isFinite(newStart)) {
    return null;
  }
  return { oldStart, newStart };
}

function isMetadataLine(line: string): boolean {
  return (
    line.startsWith("index ") ||
    line.startsWith("new file mode ") ||
    line.startsWith("deleted file mode ") ||
    line.startsWith("old mode ") ||
    line.startsWith("new mode ") ||
    line.startsWith("similarity index ") ||
    line.startsWith("dissimilarity index ") ||
    line.startsWith("rename from ") ||
    line.startsWith("rename to ") ||
    line.startsWith("copy from ") ||
    line.startsWith("copy to ")
  );
}

export function parseUnifiedDiff(diffText: string): DiffFile[] {
  if (diffText.trim().length === 0) {
    return [];
  }

  const files: DiffFile[] = [];
  let currentFile: DiffFile | null = null;
  let currentHunk: DiffHunk | null = null;
  let oldLine = 0;
  let newLine = 0;
  let hasLineNumbers = false;

  const ensureFile = (): DiffFile => {
    if (currentFile === null) {
      const created: DiffFile = {
        path: "Changes",
        hunks: [],
        additions: 0,
        deletions: 0,
        isBinary: false,
      };
      currentFile = created;
      files.push(created);
    }
    return currentFile;
  };

  const ensureHunk = (): DiffHunk => {
    const file = ensureFile();
    if (currentHunk === null) {
      currentHunk = { header: "", lines: [] };
      file.hunks.push(currentHunk);
    }
    return currentHunk;
  };

  for (const raw of diffText.split(/\r?\n/)) {
    if (raw.startsWith("diff --git ")) {
      const file: DiffFile = {
        path: pathFromDiffHeader(raw),
        hunks: [],
        additions: 0,
        deletions: 0,
        isBinary: false,
      };
      files.push(file);
      currentFile = file;
      currentHunk = null;
      hasLineNumbers = false;
      oldLine = 0;
      newLine = 0;
      continue;
    }

    if (currentFile?.isBinary === true) {
      continue;
    }

    if (raw.startsWith("--- ") && (currentFile === null || currentFile.hunks.length === 0)) {
      const path = cleanDiffPath(raw.slice(4));
      if (path !== null) {
        ensureFile().path = path;
      }
      continue;
    }

    if (raw.startsWith("+++ ") && (currentFile === null || currentFile.hunks.length === 0)) {
      const path = cleanDiffPath(raw.slice(4));
      if (path !== null) {
        ensureFile().path = path;
      }
      continue;
    }

    if (raw.startsWith("@@")) {
      const file = ensureFile();
      const parsed = parseHunkHeader(raw);
      currentHunk = { header: raw, lines: [] };
      file.hunks.push(currentHunk);
      hasLineNumbers = parsed !== null;
      oldLine = parsed?.oldStart ?? 0;
      newLine = parsed?.newStart ?? 0;
      continue;
    }

    if (raw.startsWith("Binary files ") || raw === "GIT binary patch") {
      ensureFile().isBinary = true;
      continue;
    }

    if (isMetadataLine(raw)) {
      continue;
    }

    if (raw.startsWith("\\ No newline at end of file")) {
      ensureHunk().lines.push({
        kind: "meta",
        oldLine: null,
        newLine: null,
        content: raw,
      });
      continue;
    }

    if (raw.length === 0) {
      continue;
    }

    const prefix = raw.charAt(0);
    const content = raw.slice(1);
    const file = ensureFile();
    const hunk = ensureHunk();

    if (prefix === "+") {
      file.additions += 1;
      hunk.lines.push({
        kind: "add",
        oldLine: null,
        newLine: hasLineNumbers ? newLine : null,
        content,
      });
      if (hasLineNumbers) {
        newLine += 1;
      }
      continue;
    }

    if (prefix === "-") {
      file.deletions += 1;
      hunk.lines.push({
        kind: "delete",
        oldLine: hasLineNumbers ? oldLine : null,
        newLine: null,
        content,
      });
      if (hasLineNumbers) {
        oldLine += 1;
      }
      continue;
    }

    if (prefix === " ") {
      hunk.lines.push({
        kind: "context",
        oldLine: hasLineNumbers ? oldLine : null,
        newLine: hasLineNumbers ? newLine : null,
        content,
      });
      if (hasLineNumbers) {
        oldLine += 1;
        newLine += 1;
      }
      continue;
    }

    hunk.lines.push({
      kind: "meta",
      oldLine: null,
      newLine: null,
      content: raw,
    });
  }

  return files.filter((file) => file.hunks.length > 0 || file.isBinary);
}
