import type { ReactNode } from "react";
import { Cpu, Files, type LucideIcon } from "lucide-react";
import type { Connection } from "./useHealth";

const STATUS = {
  connecting: { label: "Menghubungkan…", dot: "bg-muted" },
  online: { label: "Terhubung", dot: "bg-ok" },
  offline: { label: "Tidak terhubung", dot: "bg-bad" },
} as const;

const ROW =
  "flex h-9 shrink-0 cursor-pointer items-center gap-3 rounded-lg px-3 text-left text-sm whitespace-nowrap transition-colors";

export function NavItem(props: { icon: LucideIcon; label: string; active: boolean; href?: string; onClick?: () => void }) {
  const Icon = props.icon;
  const shared = {
    className: `${ROW} ${props.active ? "bg-panel font-medium shadow-[inset_0_0_0_1px_var(--color-line)]" : "text-soft hover:bg-raised hover:text-text"}`,
    "aria-current": props.active ? ("page" as const) : undefined,
    onClick: props.onClick,
  };
  const content = (
    <>
      <Icon aria-hidden="true" className="size-4 shrink-0" strokeWidth={1.5} />
      {props.label}
    </>
  );
  return props.href ? (
    <a href={props.href} {...shared}>
      {content}
    </a>
  ) : (
    <button {...shared}>{content}</button>
  );
}

type Props = { connection: Connection; page: "projects" | "ai" | "project"; nav?: ReactNode; wide?: boolean; children: ReactNode };

/** The frame around every page: where you are on the left, the work on the right. */
export default function Shell({ connection, page, nav, wide = false, children }: Props) {
  const status = STATUS[connection.state];
  return (
    <div className="min-h-screen lg:grid lg:grid-cols-[248px_minmax(0,1fr)]">
      <aside className="flex flex-col border-b border-line bg-side px-3 py-4 lg:sticky lg:top-0 lg:h-screen lg:overflow-y-auto lg:border-r lg:border-b-0">
        <div className="flex items-center justify-between px-3">
          <a href="#/" className="text-[17px] leading-6 font-semibold">
            <span className="bg-[linear-gradient(transparent_60%,var(--color-mark)_60%)]">LOXIC.AI</span>
          </a>
        </div>
        <nav aria-label="Aplikasi" className="mt-4 flex gap-1 overflow-x-auto lg:flex-col">
          <NavItem icon={Files} label="Semua proyek" href="#/" active={page === "projects"} />
          <NavItem icon={Cpu} label="Model AI" href="#/ai" active={page === "ai"} />
        </nav>
        {nav}
        <p role="status" className="mt-4 flex items-center gap-3 px-3 text-sm text-muted lg:mt-auto lg:pt-6">
          <span aria-hidden="true" className="flex w-4 justify-center">
            <span className={`size-2 rounded-full ${status.dot}`} />
          </span>
          {status.label}
        </p>
      </aside>
      <main className={`mx-auto w-full min-w-0 px-4 py-8 sm:px-8 lg:py-10 ${wide ? "max-w-[1180px]" : "max-w-[944px]"}`}>
        {children}
      </main>
    </div>
  );
}
