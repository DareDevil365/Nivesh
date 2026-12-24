import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "@/lib/api";

export interface StockResult {
  ticker: string;
  symbol: string;
  name: string;
  sector: string;
  industry: string;
}

const WAIT_MS = 120;

/** Search-as-you-type shared by both search boxes. Late answers to older text are ignored. */
export function useStockSearch(onPick: (stock: StockResult) => void, initialValue = "") {
  const [query, setQuery] = useState(initialValue);
  const [results, setResults] = useState<StockResult[]>([]);
  const [searched, setSearched] = useState("");
  const [error, setError] = useState(false);
  const [loading, setLoading] = useState(false);
  const [open, setOpen] = useState(false);
  const [selected, setSelected] = useState(0);
  const boxRef = useRef<HTMLDivElement>(null);
  const latest = useRef(0);
  const typed = useRef(false);

  const search = useCallback(async (text: string): Promise<StockResult[]> => {
    const mine = ++latest.current;
    setLoading(true);
    try {
      const data = await api.get<{ results: StockResult[] }>(`/api/companies/search?q=${encodeURIComponent(text)}`);
      if (mine === latest.current) {
        setResults(data.results);
        setSearched(text);
        setSelected(0);
        setError(false);
      }
      return mine === latest.current ? data.results : [];
    } catch {
      if (mine === latest.current) {
        setResults([]);
        setSearched(text);
        setError(true);
      }
      return [];
    } finally {
      if (mine === latest.current) setLoading(false);
    }
  }, []);

  useEffect(() => {
    if (!typed.current) return;
    const text = query.trim();
    if (!text) {
      latest.current++;
      setResults([]);
      setSearched("");
      setLoading(false);
      setOpen(false);
      return;
    }
    const timer = setTimeout(() => {
      search(text);
      setOpen(true);
    }, WAIT_MS);
    return () => clearTimeout(timer);
  }, [query, search]);

  useEffect(() => {
    const close = (event: MouseEvent) => {
      if (!boxRef.current?.contains(event.target as Node)) setOpen(false);
    };
    document.addEventListener("mousedown", close);
    return () => document.removeEventListener("mousedown", close);
  }, []);

  const change = (text: string) => {
    typed.current = true;
    setQuery(text);
  };

  const pick = (stock: StockResult, keep = "") => {
    typed.current = false;
    latest.current++;
    setLoading(false);
    setOpen(false);
    setResults([]);
    setSearched("");
    setQuery(keep);
    onPick(stock);
  };

  /** Enter and the button open the marked result, searching first if the answer for this text is not here yet. */
  const submit = async (keepSymbol = false) => {
    const text = query.trim();
    if (!text) return;
    const list = searched === text ? results : await search(text);
    const stock = searched === text ? list[selected] : list[0];
    if (stock) pick(stock, keepSymbol ? stock.symbol : "");
    else setOpen(true);
  };

  const onKeyDown = (event: React.KeyboardEvent) => {
    if (event.key === "Escape") setOpen(false);
    if (!open || results.length === 0) return;
    if (event.key === "ArrowDown" || event.key === "ArrowUp") {
      event.preventDefault();
      setSelected((now) => (now + (event.key === "ArrowDown" ? 1 : -1) + results.length) % results.length);
    }
  };

  const reopen = () => searched && setOpen(true);
  return { boxRef, query, change, results, searched, error, loading, open, selected, setSelected, pick, submit, onKeyDown, reopen };
}
