import type { CitedPlace } from "./api";

export const button =
  "cursor-pointer rounded-md border border-line px-3 py-2 text-sm hover:bg-line disabled:cursor-default disabled:opacity-50";
export const primaryButton =
  "cursor-pointer rounded-md bg-text px-4 py-2 text-sm font-medium text-ink hover:bg-white disabled:cursor-default disabled:opacity-50";
export const field = "rounded-md border border-line bg-ink px-3 py-2 text-sm";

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
