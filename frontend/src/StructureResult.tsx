import type { CheckedSection, CitedPlace, HeadingPlace, StructureCheck } from "./api";

type Props = { check: StructureCheck; onOpen: (place: CitedPlace) => void };

/** What a draft has, lacks and has in another place, compared with the template. */
export default function StructureResult({ check, onOpen }: Props) {
  const open = (heading: HeadingPlace) =>
    onOpen({
      folder_id: check.folder_id,
      path: check.path,
      start: heading.start,
      sheet: 0,
      page: heading.page,
      page_label: null,
      section: heading.title,
      sheet_name: null,
      first_row: null,
    });
  const required = check.items.filter((item) => item.required);
  const present = required.filter((item) => item.found);
  const missing = required.length - present.length;
  const empty = check.items.filter((item) => item.empty).length;
  const misplaced = check.items.filter((item) => item.misplaced).length;

  if (check.headings === 0) {
    return (
      <p className="mt-6 text-sm">
        Tidak ada judul bab yang terbaca di {check.path}. Di Word, beri gaya Heading 1 pada judul bab dan Heading 2 pada
        subbab, lalu periksa lagi. PDF hasil pindaian belum bisa dibaca.
      </p>
    );
  }
  return (
    <div className="mt-6 text-sm">
      <h3 className="font-medium break-words">Hasil untuk {check.path}</h3>
      {check.outdated && (
        <p className="mt-1 text-bad">Draf atau template berubah setelah pemeriksaan ini. Periksa lagi untuk hasil terbaru.</p>
      )}
      <p className="mt-1">
        {present.length} dari {required.length} bagian wajib ada.
        {missing > 0 && ` ${missing} belum ada.`}
        {empty > 0 && ` ${empty} masih kosong.`}
        {misplaced > 0 && ` ${misplaced} letaknya berbeda.`}
      </p>
      {check.note && <p className="mt-1 text-bad">{check.note}</p>}
      <ul className="mt-4 divide-y divide-line rounded-lg border border-line">
        {check.items.map((item, index) => (
          <li key={index} className="flex items-start justify-between gap-4 px-4 py-2">
            <span className={`break-words ${item.level === 2 ? "pl-6" : item.level === 3 ? "pl-12" : ""}`}>
              {item.title}
              {item.found && item.found.title.toLowerCase() !== item.title.toLowerCase() && (
                <span className="block text-muted">
                  Di draf: {item.found.title}
                  {item.by_ai && ". Dicocokkan AI, jadi periksa sendiri."}
                </span>
              )}
            </span>
            <span className="flex shrink-0 items-center gap-3">
              <span className={needsWork(item) ? "text-bad" : "text-muted"}>{stateOf(item)}</span>
              {item.found && (
                <button
                  className="cursor-pointer underline hover:text-white"
                  aria-label={`Buka ${item.found.title} di draf`}
                  onClick={() => open(item.found!)}
                >
                  Buka
                </button>
              )}
            </span>
          </li>
        ))}
      </ul>
      {check.extra.length > 0 && (
        <details className="mt-4">
          <summary className="cursor-pointer">{check.extra.length} judul di draf yang tidak ada di template</summary>
          <p className="mt-2 text-muted">Ini belum tentu salah. Pastikan saja letaknya memang Anda maksudkan.</p>
          <ul className="mt-2 space-y-1">
            {check.extra.map((heading, index) => (
              <li key={index}>
                <button className="cursor-pointer text-left break-words hover:underline" onClick={() => open(heading)}>
                  {heading.title}
                </button>
              </li>
            ))}
          </ul>
        </details>
      )}
    </div>
  );
}

const needsWork = (item: CheckedSection) => (item.found ? item.empty || item.misplaced : item.required);

function stateOf(item: CheckedSection): string {
  if (!item.found) return item.required ? "Belum ada" : "Tidak ada, bila perlu saja";
  if (item.misplaced) return item.empty ? "Letaknya berbeda, masih kosong" : "Letaknya berbeda";
  return item.empty ? "Masih kosong" : "Ada";
}
