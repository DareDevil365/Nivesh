"use client";

import { useEffect } from "react";
import { usePathname } from "next/navigation";
import { api } from "@/lib/api";

/** Counts which page was opened, in the user's own backend. Only the page's name is sent, never which stock. */
export default function PageCounter() {
  const page = usePathname().split("/")[1] || "home";
  useEffect(() => {
    api.post(`/api/record/visit/${page}`).catch(() => undefined); // counting must never disturb the page
  }, [page]);
  return null;
}
