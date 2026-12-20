import { useCallback, useEffect, useState } from "react";

function readParam(name: string): string | null {
  return new URLSearchParams(window.location.search).get(name);
}

export function useSearchParam(name: string): [string | null, (value: string | null) => void] {
  const [value, setValue] = useState<string | null>(() => readParam(name));

  useEffect(() => {
    const handlePopState = () => setValue(readParam(name));
    window.addEventListener("popstate", handlePopState);
    return () => window.removeEventListener("popstate", handlePopState);
  }, [name]);

  const setParam = useCallback(
    (next: string | null) => {
      const params = new URLSearchParams(window.location.search);
      if (next === null || next.length === 0) {
        params.delete(name);
      } else {
        params.set(name, next);
      }
      const query = params.toString();
      window.history.replaceState(
        null,
        "",
        `${window.location.pathname}${query.length > 0 ? `?${query}` : ""}${window.location.hash}`,
      );
      setValue(next === null || next.length === 0 ? null : next);
    },
    [name],
  );

  return [value, setParam];
}
