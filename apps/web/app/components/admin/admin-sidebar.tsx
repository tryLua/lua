import { Link, useLocation } from "react-router";
import {
  LayoutDashboard,
  Database,
  Files,
  Component,
  Settings,
  MonitorPlay,
  Hammer,
} from "lucide-react";
import { cn } from "~/lib/utils";
import { adminPath } from "~/lib/admin-path";

const NAV_ITEMS = [
  {
    label: "Overview",
    href: adminPath(),
    icon: LayoutDashboard,
  },
  {
    label: "Scrapes",
    href: adminPath("scrapes"),
    icon: Database,
  },
  {
    label: "Templates",
    href: adminPath("templates"),
    icon: Files,
  },
  {
    label: "Components",
    href: adminPath("components"),
    icon: Component,
  },
];

export function AdminSidebar() {
  const location = useLocation();
  const adminRoot = adminPath();

  return (
    <aside className="fixed top-0 bottom-0 left-0 z-40 hidden w-64 border-r border-neutral-800 bg-black pt-16 lg:block">
      <div className="flex h-full flex-col justify-between px-4 py-4">
        <div className="space-y-6">
          <div>
            <div className="mb-2 px-2 text-[10px] font-bold tracking-wider text-neutral-500 uppercase">
              Data Ingestion
            </div>
            <nav className="space-y-1">
              {NAV_ITEMS.map((item) => {
                const isActive =
                  item.href === adminRoot
                    ? location.pathname === adminRoot
                    : location.pathname.startsWith(item.href);
                const Icon = item.icon;

                return (
                  <Link
                    key={item.href}
                    to={item.href}
                    className={cn(
                      "flex items-center gap-3 rounded-md px-3 py-2 text-sm font-medium transition-colors",
                      isActive
                        ? "bg-neutral-900 text-white"
                        : "text-neutral-400 hover:bg-neutral-900/50 hover:text-white",
                    )}
                  >
                    <Icon className="h-4 w-4" />
                    {item.label}
                  </Link>
                );
              })}
            </nav>
          </div>

          <div>
            <div className="mb-2 px-2 text-[10px] font-bold tracking-wider text-neutral-500 uppercase">
              System
            </div>
            <nav className="space-y-1">
              <Link
                to="/settings"
                className="flex items-center gap-3 rounded-md px-3 py-2 text-sm font-medium text-neutral-400 transition-colors hover:bg-neutral-900/50 hover:text-white"
              >
                <Settings className="h-4 w-4" />
                Settings
              </Link>
            </nav>
          </div>
        </div>

        <div className="rounded-lg border border-neutral-800 bg-neutral-900/30 p-4">
          <div className="mb-2 flex items-center gap-2 text-xs font-medium text-neutral-300">
            <Hammer className="h-3.5 w-3.5" />
            <span>Admin Tools</span>
          </div>
          <p className="text-[10px] leading-relaxed text-neutral-500">
            Use these tools to manage the scraper pipeline, library content, and
            system configuration.
          </p>
        </div>
      </div>
    </aside>
  );
}
