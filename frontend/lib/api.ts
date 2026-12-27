"use client";

import { useCallback, useEffect, useState } from "react";

export async function api<T>(path: string, method = "GET", body?: unknown): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`/api${path}`, {
      method,
      headers: body ? { "Content-Type": "application/json" } : undefined,
      body: body ? JSON.stringify(body) : undefined,
    });
  } catch {
    throw new Error("Could not reach JobPilot. Check your connection.");
  }
  if (response.status === 401) {
    window.location.href = "/login";
    throw new Error("Please log in");
  }
  const data = await response.json().catch(() => null);
  if (!response.ok) {
    throw new Error(typeof data?.detail === "string" ? data.detail : `Something went wrong (error ${response.status})`);
  }
  return data as T;
}

/** Loads data, and loads it again every `every` ms if given. */
export function useApi<T>(path: string | null, every?: number) {
  const [state, setState] = useState<{ path: string | null; data?: T; error?: string }>({ path });

  const reload = useCallback(async () => {
    if (!path) return;
    try {
      const data = await api<T>(path);
      setState({ path, data });
    } catch (e) {
      setState((old) => ({ path, data: old.path === path ? old.data : undefined, error: (e as Error).message }));
    }
  }, [path]);

  useEffect(() => {
    let stale = false;
    if (path) {
      api<T>(path).then(
        (data) => !stale && setState({ path, data }),
        (e: Error) => !stale && setState({ path, error: e.message }),
      );
    }
    const timer = every ? setInterval(reload, every) : undefined;
    return () => {
      stale = true;
      clearInterval(timer);
    };
  }, [path, every, reload]);

  // Never show the previous page's data under a new address.
  const current = state.path === path;
  return { data: current ? state.data : undefined, error: current ? state.error : undefined, reload };
}
