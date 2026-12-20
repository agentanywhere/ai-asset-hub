import { Sidebar } from '@/components/Sidebar';
import { AppBar } from '@/components/AppBar';
import { VersionStamp } from '@/components/VersionStamp';

export default function DashboardLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <div className="app-shell">
      <Sidebar />
      <div className="main-wrap">
        <AppBar />
        <main className="main" aria-label="Main content">{children}</main>
        <VersionStamp />
      </div>
    </div>
  );
}
