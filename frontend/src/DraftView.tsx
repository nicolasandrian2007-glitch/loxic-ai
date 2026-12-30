import { useState, type FormEvent } from "react";
import { Download, Trash2 } from "lucide-react";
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
  type Writing,
} from "./api";
import { button, field, placeOf, quietButton } from "./ui";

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
  numbering: Writing["numbering"];
  font: Writing["font"];
  disabled: boolean;
  ready: boolean;
  modeName: string;
  onRun: (action: () => Promise<unknown>) => Promise<boolean>;
  onOpen: (place: CitedPlace) => void;
  onDelete: () => void;
};

const isOpen = (sentence: DraftSentence) =>
  sentence.problem !== null && (!sentence.confirmed || sentence.problem === "withdrawn");

const roman = (number: number) =>
  ["", "I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX"][number % 10].replace(/^/, "X".repeat(Math.floor(number / 10)));

/** "2.1" for each section below the chapter title, as Word will number them. */
function numbersOf(draft: Draft, numbering: Props["numbering"]): string[] {
  let second = 0;
  let third = 0;
  return draft.sections.map((section) => {
    if (section.level === 1 || !section.numbered || draft.number === null || numbering === "tanpa") return "";
    if (section.level === 2) {
      third = 0;
      return `${draft.number}.${++second} `;
    }
    return `${draft.number}.${second}.${++third} `;
  });
}

/** One drafted chapter, on a page as Word will show it. A click on a sentence shows its proof and what can be done with it. */
export default function DraftView(props: Props) {
  const { projectId, draft, numbering, disabled, ready, onRun, onOpen } = props;
  const [style, setStyle] = useState<CitationStyle>(() => (localStorage.getItem("citation-style") === "ieee" ? "ieee" : "apa"));
  const [selected, setSelected] = useState<number | null>(null);

  const numbers = numbersOf(draft, numbering);

  const choose = (next: CitationStyle) => {
    setStyle(next);
    localStorage.setItem("citation-style", next);
  };
  const act = (sentence: DraftSentence, action: "check" | "confirm" | "delete", text?: string) =>
    onRun(() => changeSentence(projectId, draft.id, sentence.id, action, text));

  return (
    <article className="mt-10">
      <div className="flex flex-wrap items-center gap-x-3 gap-y-2 text-sm">
        <h2 className="mr-auto text-xl">Draf {draft.title}</h2>
        <label>
          Gaya sitasi{" "}
          <select className={`${field} ml-1`} value={style} onChange={(event) => choose(event.target.value as CitationStyle)}>
            <option value="apa">APA</option>
            <option value="ieee">IEEE</option>
          </select>
        </label>
        <button className={button} disabled={disabled} onClick={() => onRun(() => downloadDraft(projectId, draft, style))}>
          <Download aria-hidden="true" className="size-4" strokeWidth={1.5} />
          Unduh Word
        </button>
        <button className={quietButton} disabled={disabled} onClick={props.onDelete}>
          <Trash2 aria-hidden="true" className="size-4" strokeWidth={1.5} />
          Hapus draf
        </button>
      </div>
      <p className="mt-1 text-sm break-words text-muted">
        Untuk “{draft.document}”. Mode sumber: {props.modeName.toLowerCase()}.
      </p>
      <p className={`mt-1 text-sm ${draft.open > 0 ? "text-bad" : "text-ok"}`}>
        {draft.open > 0
          ? `${draft.open} dari ${draft.sentences} kalimat belum terbukti dan digarisbawahi merah.`
          : `Semua ${draft.sentences} kalimat punya sumber atau sudah Anda periksa.`}{" "}
        <span className="text-muted">Klik sebuah kalimat untuk melihat buktinya.</span>
      </p>

      {/* As wide as A4 on screen, with the wider left margin of a bound thesis. */}
      <div
        className="paper mt-6 max-w-[794px] rounded-sm px-6 py-12 font-paper text-[17px] leading-7 sm:py-20 sm:pr-16 sm:pl-24"
        style={{ fontFamily: `"${props.font}", var(--font-paper)` }}
      >
        <h3 className="text-center leading-7 font-bold uppercase">
          {draft.number !== null && numbering === "bab" && <span className="block">Bab {roman(draft.number)}</span>}
          {draft.number !== null && numbering === "angka" && `${draft.number}. `}
          {draft.title}
        </h3>
        {draft.sections.map((section, position) => (
          <Section
            key={position}
            section={section}
            number={numbers[position]}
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
            <h3 className="mt-16 text-center font-bold uppercase">Daftar Pustaka</h3>
            <ol className="mt-6 space-y-3 leading-6">
              {draft.references[style].map((entry) => (
                <li key={entry} className="pl-8 -indent-8 break-words">
                  {entry}
                </li>
              ))}
            </ol>
          </>
        )}
      </div>
    </article>
  );
}

type SectionProps = {
  section: DraftSection;
  number: string;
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

function Section({ section, number, sources, style, selected, disabled, ready, onSelect, onAct, onOpen, onRewrite }: SectionProps) {
  const [wish, setWish] = useState("");
  const mark = (sentence: DraftSentence) => sources.find((source) => source.number === sentence.source)?.citation[style];

  return (
    <section className={section.level === 3 ? "mt-6" : "mt-8"}>
      {section.level > 1 && (
        <h3 className="font-bold text-pretty">
          {number}
          {section.title}
          {section.by_ai && <span className="font-sans text-sm font-normal text-muted"> (subbab usulan AI)</span>}
        </h3>
      )}
      {section.state === "own" && (
        <div className="mt-2 font-sans text-sm text-muted">
          <p>Anda tulis sendiri, karena berisi keputusan atau data Anda.</p>
          {section.contents.length > 0 && <p className="mt-1">Yang perlu ada: {section.contents.join("; ")}.</p>}
        </div>
      )}
      {section.state === "empty" && (
        <p className="mt-2 font-sans text-sm text-bad">Belum ada sumber yang cocok, jadi bagian ini tidak ditulis.</p>
      )}

      {section.paragraphs.map((paragraph) => {
        const open = paragraph.find((sentence) => sentence.id === selected);
        return (
          <div key={paragraph[0].id} className="relative mt-3">
            <p className="indent-10 break-words">
              {paragraph.map((sentence) => {
                const cited = mark(sentence);
                return (
                  <span key={sentence.id}>
                    {/* Not a <button>: browsers do not let one flow along with the text. */}
                    <span
                      role="button"
                      tabIndex={0}
                      className={`cursor-pointer rounded-xs box-decoration-clone py-1 transition-colors ${sentence.id === selected ? (isOpen(sentence) ? "bg-raised" : "bg-mark") : "hover:bg-raised"} ${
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
        <p className="mt-4 font-sans text-sm text-muted">Mungkin belum dibahas: {section.missing.join("; ")}.</p>
      )}
      {(section.state === "text" || section.state === "empty") && (
        <details className="mt-3 font-sans text-sm">
          <summary className="text-muted">Tulis ulang bagian ini</summary>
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
    // Beside the sentence, like a note in the margin; below it when the window is too narrow.
    <div className="paper z-10 my-3 rounded-lg border border-line p-4 font-sans text-sm min-[1480px]:absolute min-[1480px]:top-0 min-[1480px]:left-[calc(100%+88px)] min-[1480px]:my-0 min-[1480px]:w-[288px]">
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
            <blockquote className="mt-2 leading-6 break-words whitespace-pre-line first:mt-0">
              <span className="marked">{sentence.quote}</span>
            </blockquote>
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
