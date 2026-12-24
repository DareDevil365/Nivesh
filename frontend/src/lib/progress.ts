/** Which requests of a page have been answered, so that a page can show when everything has arrived. */
type State = "loading" | "reading" | "done" | "failed";

const parts = new Map<string, State>();
const listeners = new Set<() => void>();

function set(path: string, state: State) {
  parts.set(path, state);
  listeners.forEach((tell) => tell());
}

/** Asking again for something that already arrived, as a page does while a document is read, does not count as loading. */
export async function track<T>(path: string, request: Promise<T>): Promise<T> {
  const before = parts.get(path);
  if (before !== "done" && before !== "reading") set(path, "loading");
  try {
    const answer = await request;
    set(path, (answer as { status?: string } | null)?.status === "reading" ? "reading" : "done");
    return answer;
  } catch (error) {
    if (before !== "done") set(path, "failed");
    throw error;
  }
}

export const subscribe = (tell: () => void) => {
  listeners.add(tell);
  return () => void listeners.delete(tell);
};

const mine = (about: string) => Array.from(parts).filter(([path]) => path.includes(about));

/** A text, because React compares it to see whether anything changed. */
export const counts = (about: string) => {
  const states = mine(about).map(([, state]) => state);
  return (["loading", "reading", "done", "failed"] as State[]).map((s) => states.filter((x) => x === s).length).join(",");
};

export const forget = (about: string) => mine(about).forEach(([path]) => parts.delete(path));
