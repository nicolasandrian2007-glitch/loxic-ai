import { SOURCE_KINDS, type PaperSource } from "./api";
import { button } from "./ui";

const CATALOGS: Record<string, string> = { crossref: "Crossref", openalex: "OpenAlex", doaj: "DOAJ", doi: "doi.org" };

const CHECKS: Record<PaperSource["check"], string> = {
  verified: "DOI terdaftar dan datanya cocok",
  other_details: "DOI terdaftar, tetapi judul atau tahunnya berbeda",
  mismatch: "DOI ini milik karya lain",
  unregistered: "DOI tidak terdaftar",
  no_doi: "Tanpa DOI, hanya tercatat di katalog",
  unchecked: "DOI belum bisa diperiksa",
};

type Props = {
  source: PaperSource;
  disabled: boolean;
  onDecide: (source: PaperSource, state: PaperSource["state"]) => void;
};

export default function SourceCard({ source, disabled, onDecide }: Props) {
  const authors =
    source.authors.length > 4 ? `${source.authors.slice(0, 3).join("; ")}; dan lainnya` : source.authors.join("; ");
  const link = "underline underline-offset-2 hover:text-muted";
  // Something that came up after the user approved, such as a retraction.
  const fresh = source.issues.filter((issue) => !source.accepted.includes(issue));

  return (
    <li className="py-4 text-sm">
      <p className="text-base break-words">{source.title}</p>
      <p className="mt-1 break-words text-muted">
        {[authors || "Penulis tidak tercatat", source.year ?? "tahun tidak tercatat", source.venue, SOURCE_KINDS[source.kind]]
          .filter(Boolean)
          .join(" · ")}
      </p>
      <p className={`mt-1 ${source.check === "verified" ? "text-ok" : source.check === "no_doi" ? "text-muted" : "text-bad"}`}>
        {CHECKS[source.check]}
      </p>
      {source.registered_title && (
        <p className="mt-1 break-words">Judul di catatan DOI: {source.registered_title}</p>
      )}
      {source.state !== "approved" && source.issues.length > 0 && (
        <p className="mt-1 text-bad">Perlu persetujuan khusus: {source.issues.join("; ")}</p>
      )}
      {source.state === "approved" && source.accepted.length > 0 && (
        <p className="mt-1 text-muted">Anda setujui walaupun: {source.accepted.join("; ")}</p>
      )}
      {source.state === "approved" && fresh.length > 0 && (
        <p className="mt-1 text-bad">Perlu ditinjau lagi: {fresh.join("; ")}</p>
      )}
      {source.abstract ? (
        <details className="mt-2">
          <summary className="cursor-pointer text-muted">Abstrak</summary>
          <p className="mt-1 leading-relaxed break-words">{source.abstract}</p>
        </details>
      ) : (
        <p className="mt-2 text-muted">Abstraknya tidak ada di katalog.</p>
      )}
      <div className="mt-3 flex flex-wrap items-center gap-x-5 gap-y-2">
        {source.state !== "approved" && source.check !== "mismatch" && (
          <button
            className={button}
            aria-label={`Setujui ${source.title}`}
            disabled={disabled}
            onClick={() => onDecide(source, "approved")}
          >
            Setujui
          </button>
        )}
        {source.state !== "rejected" && (
          <button
            className={button}
            aria-label={`${source.state === "approved" ? "Batalkan persetujuan" : "Tolak"} ${source.title}`}
            disabled={disabled}
            onClick={() => onDecide(source, source.state === "approved" ? "found" : "rejected")}
          >
            {source.state === "approved" ? "Batalkan persetujuan" : "Tolak"}
          </button>
        )}
        {source.url && (
          <a className={link} href={source.url} target="_blank" rel="noopener noreferrer">
            Buka halamannya
          </a>
        )}
        {source.pdf_url && (
          <a className={link} href={source.pdf_url} target="_blank" rel="noopener noreferrer">
            Baca gratis
          </a>
        )}
        <span className="text-muted">Dari {source.found_in.map((name) => CATALOGS[name]).join(", ")}</span>
      </div>
    </li>
  );
}
