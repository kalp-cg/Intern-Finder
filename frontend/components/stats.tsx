"use client";

import { createContext, useContext, useState } from "react";
import { api, useApi } from "@/lib/api";
import type { Stats } from "@/lib/types";

type Value = {
  stats?: Stats;
  error?: string;
  reload: () => Promise<void>;
  search: () => Promise<void>;
  searchError?: string;
};

const StatsContext = createContext<Value | null>(null);

export function StatsProvider({ children }: { children: React.ReactNode }) {
  const [fast, setFast] = useState(false);
  const [searchError, setSearchError] = useState<string>();
  const { data: stats, error, reload } = useApi<Stats>("/stats", fast ? 3000 : 60_000);
  const searching = stats?.searching ?? false;
  if (stats && searching !== fast) setFast(searching);

  async function search() {
    setSearchError(undefined);
    try {
      await api("/search", "POST");
      setFast(true);
      setTimeout(reload, 800);
    } catch (e) {
      setSearchError((e as Error).message);
    }
  }

  return <StatsContext value={{ stats, error, reload, search, searchError }}>{children}</StatsContext>;
}

export function useStats(): Value {
  const value = useContext(StatsContext);
  if (!value) throw new Error("useStats must be used inside StatsProvider");
  return value;
}
