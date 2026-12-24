import { NextRequest, NextResponse } from "next/server";

/**
 * Forwards every /api/* request to the Python backend.
 *
 * This route must never invent data. If the backend can't be reached it returns
 * an error, so pages show "unavailable" instead of plausible-looking numbers.
 *
 * Set BACKEND_URL to the hosted backend's origin in production.
 */

export const dynamic = "force-dynamic";
export const maxDuration = 60;

const BACKEND_URL = (
  process.env.BACKEND_URL ||
  (process.env.NODE_ENV === "development" ? "http://127.0.0.1:8000" : "")
).replace(/\/+$/, "");

// The first screener request loads every company's profile, which can be slow.
const TIMEOUT_MS = 55_000;

async function forward(req: NextRequest) {
  if (!BACKEND_URL) {
    return NextResponse.json(
      { detail: "BACKEND_URL is not set, so live data is unavailable." },
      { status: 503 }
    );
  }

  const headers = new Headers({ accept: "application/json" });
  const contentType = req.headers.get("content-type");
  if (contentType) headers.set("content-type", contentType);

  try {
    const res = await fetch(`${BACKEND_URL}${req.nextUrl.pathname}${req.nextUrl.search}`, {
      method: req.method,
      headers,
      body: req.method === "GET" ? undefined : await req.text(),
      cache: "no-store",
      signal: AbortSignal.timeout(TIMEOUT_MS),
    });
    return new NextResponse(await res.text(), {
      status: res.status,
      headers: { "content-type": res.headers.get("content-type") || "application/json" },
    });
  } catch (err) {
    console.error(`Backend request failed: ${req.method} ${req.nextUrl.pathname}`, err);
    const timedOut = err instanceof Error && err.name === "TimeoutError";
    return NextResponse.json(
      {
        detail: timedOut
          ? "The Nivesh backend took too long to respond."
          : "The Nivesh backend is not reachable.",
      },
      { status: timedOut ? 504 : 502 }
    );
  }
}

export { forward as GET, forward as POST, forward as DELETE };
