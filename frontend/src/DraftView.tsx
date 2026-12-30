import { useState, type FormEvent } from "react";
import {
  changeSentence,
  downloadDraft,
  rewriteSection,
  type CitationStyle,
  type CitedPlace,
  type Draft,
  type DraftSection,
  type DraftSentence,
  type DraftSource,
} from "./api";
import { button, field, placeOf } from "./ui";

const PROBLEMS: Record<NonNullable<DraftSentence["problem"]>, string> = {
  quote: "Perlu dicek: kutipannya tidak ditemukan di sumber.",
  number: "Perlu dicek: ada angka yang tidak ditemukan di sumber.",
  support: "Perlu dicek: sumbernya mungkin tidak mendukung kalimat ini.",
  no_source: "Belum ada sumber. Kalimat ini buatan AI atau Anda, bukan fakta dari sumber.",
  unchecked: "Belum diperiksa.",
  withdrawn: "Sumbernya tidak lagi boleh dipakai. Cari sumber lain, atau hapus kalimat ini.",
};
const NOTES: Record<DraftSentence["notes"][number], string> = {
  secondary: "Sumber ini mengutip karya lain. Sebaiknya cari dan kutip karya aslinya.",
  copied: "Susunan katanya hampir sama dengan sumber. Ubah dengan kata-kata Anda sendiri.",
};

type Props = {
  projectId: number;
  draft: Draft;
  disabled: boolean;
  ready: boolean;
  modeName: string;
  onRun: (action: () => Promise<unknown>) => Promise<boolean>;
  onOpen: (place: CitedPlace) => void;
  onDelete: () => void;
};

const isOpen = (sentence: DraftSentence) =>
  sentence.problem !== null && (!sentence.confirmed || sentence.problem === "withdrawn");

/** One drafted chapter. A click on a sentence shows its proof and what can be done with it. */
export default function DraftView({ projectId, draft, disabled, ready, modeName, onRun, onOpen, onDelete }: Props) {
  const [style, setStyle] = useState<CitationStyle>(() => (localStorage.getItem("citation-style") === "ieee" ? "ieee" : "apa"));
  const [selected, setSelected] = useState<number | null>(null);

  const choose = (next: CitationStyle) => {
    setStyle(next);
    localStorage.setItem("citation-style", next);
  };
  const act = (sentence: DraftSentence, action: "check" | "confirm" | "delete", text?: string) =>
    onRun(() => changeSentence(projectId, draft.id, sentence.id, action, text));

  return (
    <article className="mt-10">
      <div className="flex flex-wrap items-center gap-3 text-sm">
        <h2 className="mr-auto text-xl font-semibold">
          {draft.number !== null && `${draft.number}. `}
          {draft.title}
        </h2>
        <label>
          Gaya sitasi{" "}
          <select className={field} value={style} onChange={(event) => choose(event.target.value as CitationStyle)}>
            <option value="apa">APA</option>
            <option value="ieee">IEEE</option>
          </select>
        </label>
        <button className={button} disabled={disabled} onClick={() => onRun(() => downloadDraft(projectId, draft, style))}>
          Unduh Word
        </button>
        <button className={button} disabled={disabled} onClick={onDelete}>
          Hapus draf
        </button>
      </div>
      <p className="mt-2 text-sm break-words text-muted">
        Untuk “{draft.document}”. Mode sumber: {modeName.toLowerCase()}.
      </p>
      <p className={`mt-1 text-sm ${draft.open > 0 ? "text-bad" : "text-ok"}`}>
        {draft.open > 0
          ? `${draft.open} dari ${draft.sentences} kalimat belum terbukti dan digarisbawahi.`
          : `Semua ${draft.sentences} kalimat punya sumber atau sudah Anda periksa.`}{" "}
        <span className="text-muted">Klik sebuah kalimat untuk melihat buktinya.</span>
      </p>

      {draft.sections.map((section, position) => (
        <Section
          key={position}
          section={section}
          sources={draft.sources}
          style={style}
          selected={selected}
          disabled={disabled}
          ready={ready}
          onSelect={(id) => setSelected(selected === id ? null : id)}
          onAct={act}
          onOpen={onOpen}
          onRewrite={(wish) => onRun(() => rewriteSection(projectId, draft.id, position, wish))}
        />
      ))}

      {draft.references[style].length > 0 && (
        <>
          <h3 className="mt-8 font-medium">Daftar Pustaka</h3>
          <ol className="mt-2 space-y-2 text-sm">
            {draft.references[style].map((entry) => (
              <li key={entry} className="pl-6 -indent-6 break-words">
                {entry}
              </li>
            ))}
          </ol>
        </>
      )}
    </article>
  );
}

type SectionProps = {
  section: DraftSection;
  sources: DraftSource[];
  style: CitationStyle;
  selected: number | null;
  disabled: boolean;
  ready: boolean;
  onSelect: (id: number) => void;
  onAct: (sentence: DraftSentence, action: "check" | "confirm" | "delete", text?: string) => Promise<boolean>;
  onOpen: (place: CitedPlace) => void;
  onRewrite: (wish: string) => void;
};

function Section({ section, sources, style, selected, disabled, ready, onSelect, onAct, onOpen, onRewrite }: SectionProps) {
  const [wish, setWish] = useState("");
  const mark = (sentence: DraftSentence) => sources.find((source) => source.number === sentence.source)?.citation[style];

  return (
    <section className={section.level === 3 ? "mt-6" : "mt-8"}>
      {section.level > 1 && (
        <h3 className={section.level === 2 ? "text-lg font-medium" : "font-medium"}>
          {section.title}
          {section.by_ai && <span className="text-sm font-normal text-muted"> (subbab usulan AI)</span>}
        </h3>
      )}
      {section.state === "own" && (
        <div className="mt-1 text-sm text-muted">
          <p>Anda tulis sendiri, karena berisi keputusan atau data Anda.</p>
          {section.contents.length > 0 && <p className="mt-1">Yang perlu ada: {section.contents.join("; ")}.</p>}
        </div>
      )}
      {section.state === "empty" && (
        <p className="mt-1 text-sm text-bad">Belum ada sumber yang cocok, jadi bagian ini tidak ditulis.</p>
      )}

      {section.paragraphs.map((paragraph) => {
        const open = paragraph.find((sentence) => sentence.id === selected);
        return (
          <div key={paragraph[0].id} className="mt-3">
            <p className="leading-relaxed break-words">
              {paragraph.map((sentence) => {
                const cited = mark(sentence);
                return (
                  <span key={sentence.id}>
                    {/* Not a <button>: browsers do not let one flow along with the text. */}
                    <span
                      role="button"
                      tabIndex={0}
                      className={`cursor-pointer hover:bg-line ${sentence.id === selected ? "bg-line" : ""} ${
                        isOpen(sentence) ? "underline decoration-bad decoration-wavy underline-offset-4" : ""
                      }`}
                      aria-expanded={sentence.id === selected}
                      onClick={() => onSelect(sentence.id)}
                      onKeyDown={(event) => {
                        if (event.key !== "Enter" && event.key !== " ") return;
                        event.preventDefault();
                        onSelect(sentence.id);
                      }}
                    >
                      {cited ? `${sentence.text.replace(/[ .]+$/, "")} ${cited}.` : sentence.text}
                    </span>{" "}
                  </span>
                );
              })}
            </p>
            {open && (
              <Proof
                key={open.id}
                sentence={open}
                source={sources.find((source) => source.number === open.source)}
                disabled={disabled}
                ready={ready}
                onAct={onAct}
                onOpen={onOpen}
              />
            )}
          </div>
        );
      })}

      {section.missing.length > 0 && (
        <p className="mt-3 text-sm text-muted">Mungkin belum dibahas: {section.missing.join("; ")}.</p>
      )}
      {(section.state === "text" || section.state === "empty") && (
        <details className="mt-2 text-sm">
          <summary className="cursor-pointer text-muted">Tulis ulang bagian ini</summary>
          <form
            className="mt-2 flex gap-3"
            onSubmit={(event: FormEvent) => {
              event.preventDefault();
              if (section.state === "empty" || window.confirm("Tulis ulang bagian ini?\n\nPerubahan Anda di bagian ini akan diganti.")) onRewrite(wish);
            }}
          >
            <input
              className={`${field} min-w-0 flex-1`}
              aria-label={`Arahan untuk ${section.title}`}
              placeholder="Arahan, misalnya: bahas juga kalibrasi sensor"
              value={wish}
              maxLength={500}
              onChange={(event) => setWish(event.target.value)}
            />
            <button className={button} disabled={disabled || !ready}>
              Tulis ulang
            </button>
          </form>
        </details>
      )}
    </section>
  );
}

type ProofProps = {
  sentence: DraftSentence;
  source: DraftSource | undefined;
  disabled: boolean;
  ready: boolean;
  onAct: SectionProps["onAct"];
  onOpen: (place: CitedPlace) => void;
};

function Proof({ sentence, source, disabled, ready, onAct, onOpen }: ProofProps) {
  const [text, setText] = useState<string | null>(null);
  const place = source?.place;

  return (
    <div className="mt-2 rounded-lg bg-panel px-4 py-3 text-sm">
      {sentence.problem && (
        <p className={isOpen(sentence) ? "text-bad" : "text-muted"}>
          {PROBLEMS[sentence.problem]}
          {!isOpen(sentence) && " Sudah Anda periksa."}
        </p>
      )}
      {sentence.notes.map((note) => (
        <p key={note} className="mt-1">
          {NOTES[note]}
        </p>
      ))}
      {source && (
        <>
          {sentence.problem !== "quote" && sentence.quote && (
            <blockquote className="mt-2 border-l border-line pl-3 break-words whitespace-pre-line">{sentence.quote}</blockquote>
          )}
          <p className="mt-2 break-words text-muted">
            {place ? `${place.path}, ${placeOf(place)}` : `${source.title}, abstrak`}
          </p>
        </>
      )}

      {text !== null && (
        <form
          className="mt-3"
          onSubmit={async (event: FormEvent) => {
            event.preventDefault();
            if (await onAct(sentence, "check", text)) setText(null);
          }}
        >
          <textarea
            className={`${field} block h-24 w-full`}
            aria-label="Ubah kalimat"
            value={text}
            minLength={3}
            maxLength={1000}
            required
            onChange={(event) => setText(event.target.value)}
          />
          <button className={`${button} mt-2`} disabled={disabled || !ready}>
            Simpan dan periksa
          </button>
        </form>
      )}
      <div className="mt-3 flex flex-wrap gap-2">
        {place && (
          <button className={button} disabled={!place.available} onClick={() => onOpen(place)}>
            Buka sumber
          </button>
        )}
        {source && !place && source.url && (
          <a className={button} href={source.url} target="_blank" rel="noopener noreferrer">
            Buka halamannya
          </a>
        )}
        <button className={button} disabled={disabled} onClick={() => setText(text === null ? sentence.text : null)}>
          {text === null ? "Ubah kalimat" : "Batal mengubah"}
        </button>
        {isOpen(sentence) && (
          <>
            <button className={button} disabled={disabled || !ready} onClick={() => onAct(sentence, "check")}>
              Cari sumbernya
            </button>
            {sentence.problem !== "withdrawn" && (
              <button className={button} disabled={disabled} onClick={() => onAct(sentence, "confirm")}>
                Sudah saya periksa
              </button>
            )}
          </>
        )}
        <button className={button} disabled={disabled} onClick={() => onAct(sentence, "delete")}>
          Hapus kalimat
        </button>
      </div>
    </div>
  );
}
