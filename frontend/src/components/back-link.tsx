import { ArrowLeft } from "lucide-react";
import type { ReactNode } from "react";
import { Link } from "@/lib/router";

/** The one way back to the screen you came from: an arrow and a short plain label, the same on every screen. */
export function BackLink({ to, children }: { to: string; children: ReactNode }) {
  return (
    <Link to={to} className="link-target inline-flex items-center gap-1 text-sm font-medium text-brand underline-offset-2 hover:underline">
      <ArrowLeft aria-hidden className="h-4 w-4" />
      {children}
    </Link>
  );
}
