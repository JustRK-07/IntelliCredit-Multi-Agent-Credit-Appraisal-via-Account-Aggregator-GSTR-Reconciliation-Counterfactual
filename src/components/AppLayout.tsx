import { Link, Outlet, useLocation } from "react-router-dom";
import { AppSidebar } from "./AppSidebar";
import { AppHeader } from "./AppHeader";
import { MetricsFooter } from "./MetricsFooter";
import { AiChatWidget } from "./AiChatWidget";
import { DemoTourOverlay } from "./DemoTourOverlay";
import { SidebarProvider, SidebarTrigger } from "@/components/ui/sidebar";
import { TooltipProvider } from "@/components/ui/tooltip";
import { DemoTourProvider } from "@/contexts/DemoTourContext";

export function AppLayout() {
  const live = useLocation().pathname === "/live";
  return (
    <TooltipProvider>
      <DemoTourProvider>
        <SidebarProvider>
          <div className="flex min-h-screen w-full">
            <AppSidebar />
            <div className="flex-1 flex flex-col min-w-0">
              <AppHeader />
              {!live && (
                <p className="border-b border-border/50 bg-secondary px-6 py-1.5 text-xs text-muted-foreground">
                  Interface demo with prepared data.{" "}
                  <Link to="/live" className="text-primary underline">Run the real pipeline</Link>
                </p>
              )}
              <main data-tour-content className="flex-1 p-6 pb-2">
                <Outlet />
              </main>
              {!live && <MetricsFooter />}
            </div>
            {!live && <AiChatWidget />}
            <DemoTourOverlay />
          </div>
        </SidebarProvider>
      </DemoTourProvider>
    </TooltipProvider>
  );
}
