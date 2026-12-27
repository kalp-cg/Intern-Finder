import { Shell } from "@/components/shell";
import { StatsProvider } from "@/components/stats";

export default function AppLayout({ children }: { children: React.ReactNode }) {
  return (
    <StatsProvider>
      <Shell>{children}</Shell>
    </StatsProvider>
  );
}
