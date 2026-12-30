import type { ReactNode } from "react";
import { AI_SERVICES, type CitedPlace, type CloudChoice, type IndexStatus } from "./api";

export const button = "btn";
export const primaryButton = "btn btn-primary";
export const quietButton = "btn btn-quiet";
export const field = "field";

/** The title of a page, with what it is for and at most a few actions. */
export function PageHead({ title, children, action }: { title: string; children?: ReactNode; action?: ReactNode }) {
  return (
    <header className="mb-6 flex flex-wrap items-start justify-between gap-x-6 gap-y-3">
      <div className="min-w-0">
        <h1 className="text-[28px] leading-8 break-words">{title}</h1>
        {children && <p className="mt-2 max-w-[65ch] text-soft">{children}</p>}
      </div>
      {action}
    </header>
  );
}

export function Problem({ children }: { children: ReactNode }) {
  return (
    <p role="alert" className="mt-4 text-sm break-words text-bad">
      {children}
    </p>
  );
}

/** What the user must do before the local AI can work. Shows nothing when it is ready. */
export function AiNotice({ ai, model }: { ai: IndexStatus["ai"]; model: string }) {
  if (ai === "ready") return null;
  return (
    <p className="mt-3 text-sm text-bad">
      {ai === "no_ollama" ? (
        <>
          Ollama belum berjalan. Buka Ollama dari menu Start, atau{" "}
          <a className="link" href="#/ai">
            lihat cara memasangnya
          </a>
        </>
      ) : (
        <>
          Model AI {model} belum ada.{" "}
          <a className="link" href="#/ai">
            Unduh di halaman Model AI
          </a>
        </>
      )}
    </p>
  );
}

/** What is being done right now, with a way to stop it. */
export function Working({ children, onStop }: { children: ReactNode; onStop: () => void }) {
  return (
    <div className="card mt-6 flex items-center justify-between gap-4 py-3 pr-3 pl-4 text-sm">
      <p role="status" className="min-w-0 break-words">
        <span className="marked">{children}</span>
      </p>
      <button type="button" className={button} onClick={onStop}>
        Hentikan
      </button>
    </div>
  );
}

export const whereMade = (cloud: CloudChoice | null) =>
  cloud ? `dengan bantuan ${AI_SERVICES[cloud.service].name} di internet` : "di komputer ini";

/** The page, row or heading to cite. */
export function placeOf(place: CitedPlace): string {
  if (place.page !== null) {
    return `Halaman ${place.page}${place.page_label ? ` (tercetak: ${place.page_label})` : ""}`;
  }
  if (place.first_row !== null) {
    return `${place.sheet_name ? `${place.sheet_name}, ` : ""}mulai baris ${place.first_row}`;
  }
  return place.section ?? "Bagian awal";
}
