import { useState } from "react";
import {
  errorMessage,
  FONTS,
  NUMBERINGS,
  suggestSections,
  type Template,
  type TemplateFormat,
  type TemplateSection,
} from "./api";
import { button, field, primaryButton } from "./ui";

const INDENT = { 1: "", 2: "pl-6", 3: "pl-12" } as const;
const MARGINS = { left: "Kiri", top: "Atas", right: "Kanan", bottom: "Bawah" } as const;

const roman = (number: number) => {
  let text = "";
  for (const [value, sign] of [[50, "L"], [40, "XL"], [10, "X"], [9, "IX"], [5, "V"], [4, "IV"], [1, "I"]] as const) {
    while (number >= value) {
      text += sign;
      number -= value;
    }
  }
  return text;
};

/** The numbers Word will give each section. */
function numbersOf(template: Template): string[] {
  const counts = [0, 0, 0];
  return template.sections.map((section) => {
    if (template.numbering === "tanpa" || !section.numbered) return "";
    counts[section.level - 1]++;
    counts.fill(0, section.level);
    if (section.level > 1) return counts.slice(0, section.level).join(".");
    return template.numbering === "bab" ? `BAB ${roman(counts[0])}` : `${counts[0]}.`;
  });
}

function Guidance({ section }: { section: TemplateSection }) {
  return (
    <div className="space-y-2 text-sm text-muted">
      {section.purpose && <p>{section.purpose}</p>}
      {section.contents.length > 0 && (
        <ul className="list-disc space-y-1 pl-5">
          {section.contents.map((item, index) => (
            <li key={index}>{item}</li>
          ))}
        </ul>
      )}
      {section.example && <p>Contoh: {section.example}</p>}
      {!section.purpose && section.contents.length === 0 && !section.example && <p>Belum ada panduan untuk bagian ini.</p>}
    </div>
  );
}

/** A template to look at, not to change. */
export function SectionList({ template }: { template: Template }) {
  const numbers = numbersOf(template);
  return (
    <ul className="mt-4 divide-y divide-line rounded-lg border border-line">
      {template.sections.map((section, index) => (
        <li key={index} className="px-4 py-2 text-sm">
          <details className={INDENT[section.level]}>
            <summary className="cursor-pointer break-words">
              {numbers[index]} {section.title}
            </summary>
            <div className="mt-2">
              <Guidance section={section} />
            </div>
          </details>
        </li>
      ))}
    </ul>
  );
}

type Props = {
  projectId: number;
  template: Template;
  dirty: boolean;
  disabled: boolean;
  aiReady: boolean;
  onChange: (template: Template) => void;
  onSave: () => void;
  onCancel: () => void;
};

export default function TemplateEditor(props: Props) {
  const { template, dirty, disabled, onChange } = props;
  const [open, setOpen] = useState<number | null>(null);
  const sections = template.sections;
  const numbers = numbersOf(template);

  const setSections = (next: TemplateSection[]) => {
    // A subsection needs a section above it, as the backend also requires.
    let above = 0;
    onChange({
      ...template,
      sections: next.map((section) => {
        above = Math.min(section.level, above + 1);
        return above === section.level ? section : { ...section, level: above as TemplateSection["level"] };
      }),
    });
  };
  const change = (index: number, part: Partial<TemplateSection>) =>
    setSections(sections.map((section, n) => (n === index ? { ...section, ...part } : section)));
  const add = (index: number, titles: string[], level: TemplateSection["level"]) => {
    const made = titles.map((title) => ({
      title,
      level,
      required: true,
      numbered: sections[index].numbered,
      open: false,
      purpose: "",
      contents: [],
      example: "",
      aliases: [],
    }));
    setSections([...sections.slice(0, index + 1), ...made, ...sections.slice(index + 1)]);
  };
  /** The section and everything below it, which move and disappear together. */
  const endOf = (index: number) => {
    const next = sections.findIndex((section, n) => n > index && section.level <= sections[index].level);
    return next === -1 ? sections.length : next;
  };
  const move = (index: number, down: boolean) => {
    const end = endOf(index);
    const block = sections.slice(index, end);
    if (down) {
      const after = endOf(end);
      setSections([...sections.slice(0, index), ...sections.slice(end, after), ...block, ...sections.slice(after)]);
      setOpen(index + after - end);
    } else {
      let before = index - 1;
      while (sections[before].level > sections[index].level) before--;
      setSections([...sections.slice(0, before), ...block, ...sections.slice(before, index), ...sections.slice(end)]);
      setOpen(before);
    }
  };
  const canMove = (index: number, down: boolean) => {
    const neighbour = down ? sections[endOf(index)] : sections[index - 1];
    return neighbour !== undefined && (down ? neighbour.level === sections[index].level : neighbour.level >= sections[index].level);
  };
  const remove = (index: number) => {
    const count = endOf(index) - index - 1;
    if (count > 0 && !window.confirm(`Hapus "${sections[index].title}" beserta ${count} subbabnya dari template?`)) return;
    setOpen(null);
    setSections([...sections.slice(0, index), ...sections.slice(index + count + 1)]);
  };

  return (
    <>
      <label className="mt-4 block text-sm">
        Judul dokumen
        <input
          className={`${field} mt-1 w-full`}
          placeholder="Contoh: Sistem Pemantauan Kualitas Air Berbasis IoT"
          value={template.title}
          maxLength={300}
          onChange={(event) => onChange({ ...template, title: event.target.value })}
        />
      </label>

      <ul className="mt-4 divide-y divide-line rounded-lg border border-line">
        {sections.map((section, index) => (
          <li key={index} className="px-4 py-2 text-sm">
            <button
              className={`w-full cursor-pointer text-left break-words ${INDENT[section.level]}`}
              aria-expanded={open === index}
              onClick={() => setOpen(open === index ? null : index)}
            >
              {numbers[index]} {section.title}
              {!section.required && <span className="text-muted"> (bila perlu)</span>}
            </button>
            {open === index && (
              <SectionEditor
                {...props}
                section={section}
                position={index}
                last={sections.length === 1}
                canMove={(down) => canMove(index, down)}
                onEdit={(part) => change(index, part)}
                onMove={(down) => move(index, down)}
                onRemove={() => remove(index)}
                onAdd={(titles, level) => add(index, titles, level)}
              />
            )}
          </li>
        ))}
      </ul>

      <details className="mt-4 text-sm">
        <summary className="cursor-pointer">Format halaman</summary>
        <FormatEditor template={template} onChange={onChange} />
      </details>

      {dirty && (
        <div className="mt-4 flex items-center gap-3">
          <button
            className={primaryButton}
            onClick={props.onSave}
            disabled={disabled || sections.some((section) => !section.title.trim())}
          >
            Simpan perubahan
          </button>
          <button className={button} onClick={props.onCancel} disabled={disabled}>
            Batalkan
          </button>
        </div>
      )}
    </>
  );
}

function SectionEditor(
  props: Props & {
    section: TemplateSection;
    position: number;
    last: boolean;
    canMove: (down: boolean) => boolean;
    onEdit: (part: Partial<TemplateSection>) => void;
    onMove: (down: boolean) => void;
    onRemove: () => void;
    onAdd: (titles: string[], level: TemplateSection["level"]) => void;
  },
) {
  const { section, position } = props;
  const [ideas, setIdeas] = useState<string[] | null>(null);
  const [asking, setAsking] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const below = Math.min(section.level + 1, 3) as TemplateSection["level"];

  const suggest = async () => {
    setAsking(true);
    setError(null);
    try {
      setIdeas(await suggestSections(props.projectId, position));
    } catch (e) {
      setError(errorMessage(e));
    }
    setAsking(false);
  };

  return (
    <div className="mt-3 mb-2 space-y-3">
      <Guidance section={section} />
      <div className="flex flex-wrap items-center gap-3">
        <input
          className={`${field} min-w-0 flex-1`}
          aria-label="Judul bagian"
          value={section.title}
          maxLength={300}
          onChange={(event) => props.onEdit({ title: event.target.value })}
        />
        <select
          className={field}
          aria-label="Tingkat"
          value={section.level}
          onChange={(event) => props.onEdit({ level: Number(event.target.value) as TemplateSection["level"] })}
        >
          <option value={1}>Bab</option>
          <option value={2}>Subbab</option>
          <option value={3}>Sub-subbab</option>
        </select>
        <label className="flex items-center gap-2">
          <input
            type="checkbox"
            checked={section.required}
            onChange={(event) => props.onEdit({ required: event.target.checked })}
          />
          Wajib ada
        </label>
        <label className="flex items-center gap-2">
          <input
            type="checkbox"
            checked={section.numbered}
            onChange={(event) => props.onEdit({ numbered: event.target.checked })}
          />
          Diberi nomor
        </label>
      </div>
      <div className="flex flex-wrap gap-2">
        <button className={button} onClick={() => props.onMove(false)} disabled={!props.canMove(false)}>
          Naikkan
        </button>
        <button className={button} onClick={() => props.onMove(true)} disabled={!props.canMove(true)}>
          Turunkan
        </button>
        <button className={button} onClick={() => props.onAdd(["Bagian baru"], section.level)}>
          Tambah di bawahnya
        </button>
        {section.level < 3 && section.numbered && (
          <button className={button} onClick={suggest} disabled={asking || props.disabled || props.dirty || !props.aiReady || !props.template.title}>
            {asking ? "Mencari saran…" : "Sarankan subbab"}
          </button>
        )}
        <button className={button} onClick={props.onRemove} disabled={props.last}>
          Hapus
        </button>
      </div>
      {section.level < 3 && section.numbered && (props.dirty || !props.template.title) && (
        <p className="text-muted">Untuk meminta saran subbab, isi judul dokumen dan simpan perubahan dahulu.</p>
      )}
      {error && <p role="alert" className="text-bad">{error}</p>}
      {ideas && (
        <div>
          <p className="text-muted">
            {ideas.length ? "Saran AI dari judul dokumen Anda. Pilih yang cocok:" : "Tidak ada saran baru untuk bagian ini."}
          </p>
          <ul className="mt-2 space-y-1">
            {ideas.map((title) => (
              <li key={title} className="flex items-center justify-between gap-4">
                <span className="break-words">{title}</span>
                <button
                  className={button}
                  aria-label={`Tambahkan ${title}`}
                  onClick={() => {
                    props.onAdd([title], below);
                    setIdeas(ideas.filter((idea) => idea !== title));
                  }}
                >
                  Tambahkan
                </button>
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}

function FormatEditor({ template, onChange }: { template: Template; onChange: (template: Template) => void }) {
  const set = (part: Partial<TemplateFormat>) => onChange({ ...template, format: { ...template.format, ...part } });
  return (
    <div className="mt-3 grid grid-cols-2 gap-3 sm:grid-cols-4">
      <label>
        Huruf
        <select className={`${field} mt-1 w-full`} value={template.format.font} onChange={(event) => set({ font: event.target.value as TemplateFormat["font"] })}>
          {FONTS.map((font) => (
            <option key={font}>{font}</option>
          ))}
        </select>
      </label>
      <label>
        Ukuran
        <select className={`${field} mt-1 w-full`} value={template.format.size} onChange={(event) => set({ size: Number(event.target.value) })}>
          {[10, 11, 12, 13, 14].map((size) => (
            <option key={size}>{size}</option>
          ))}
        </select>
      </label>
      <label>
        Spasi
        <select className={`${field} mt-1 w-full`} value={template.format.spacing} onChange={(event) => set({ spacing: Number(event.target.value) })}>
          {[1, 1.15, 1.5, 2].map((spacing) => (
            <option key={spacing} value={spacing}>
              {String(spacing).replace(".", ",")}
            </option>
          ))}
        </select>
      </label>
      <label>
        Nomor bab
        <select className={`${field} mt-1 w-full`} value={template.numbering} onChange={(event) => onChange({ ...template, numbering: event.target.value as Template["numbering"] })}>
          {Object.entries(NUMBERINGS).map(([key, name]) => (
            <option key={key} value={key}>
              {name}
            </option>
          ))}
        </select>
      </label>
      {(Object.keys(MARGINS) as (keyof typeof MARGINS)[]).map((side) => (
        <label key={side}>
          {MARGINS[side]} (cm)
          <select className={`${field} mt-1 w-full`} value={template.format[side]} onChange={(event) => set({ [side]: Number(event.target.value) })}>
            {[1, 1.5, 2, 2.5, 2.54, 3, 3.5, 4, 4.5, 5].map((size) => (
              <option key={size} value={size}>
                {String(size).replace(".", ",")}
              </option>
            ))}
          </select>
        </label>
      ))}
      <label className="col-span-full flex items-center gap-2">
        <input type="checkbox" checked={template.cover} onChange={(event) => onChange({ ...template, cover: event.target.checked })} />
        Halaman sampul, dan setiap bab mulai di halaman baru
      </label>
    </div>
  );
}
