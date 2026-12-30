export type Health = { status: string; version: string; python: string };

export async function getHealth(signal?: AbortSignal): Promise<Health> {
  const response = await fetch("/api/health", { signal });
  if (!response.ok) throw new Error(`HTTP ${response.status}`);
  return response.json();
}
