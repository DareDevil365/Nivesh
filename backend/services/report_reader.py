"""
Shared by the annual report and prospectus readers: turns a long PDF into page texts, picks the
passages worth sending to the AI, checks its quotes and figures against the pages, and runs the
slow reading in the background, one document at a time.
"""
import io
import logging
import re
import threading
import time
import zipfile
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from typing import Any, Callable, Dict, List, Optional, Pattern, Tuple

from pypdf import PdfReader

from services import local_store

logger = logging.getLogger(__name__)

MAX_REPORT_BYTES = 80 * 1024 * 1024
BEFORE, AFTER = 350, 750
RETRY_AFTER = 120

Signs = List[Tuple[int, Pattern[str]]]
Passage = Tuple[int, str]

_jobs: Dict[Tuple[str, str], Dict[str, Any]] = {}
_lock = threading.Lock()
_reading = defaultdict(lambda: threading.Semaphore(1))  # one document of each kind at a time, so a list of IPOs cannot hold up a stock page


def signs(*pairs: Tuple[int, str]) -> Signs:
    """How strongly each phrase suggests that the text around it is about the topic."""
    return [(weight, re.compile(pattern, re.I)) for weight, pattern in pairs]


def plain(text: str) -> str:
    return re.sub(r"[^a-z0-9]", "", text.lower())


def tidy(value: Any, limit: int = 400) -> str:
    return re.sub(r"\s+", " ", str(value or "")).strip()[:limit]


def drop_printed_numbers(pages: List[str]) -> List[str]:
    """
    Removes the page numbers printed at the top or bottom. They differ from the PDF's own page numbers
    whenever a document has unnumbered pages in front, and the AI would mix the two up.
    """
    def edges(text: str) -> List[int]:
        return [int(m[1]) for m in (re.match(r"(\d{1,4})\b", text), re.search(r"\b(\d{1,4})$", text)) if m]

    shifts = Counter(index - printed for index, text in enumerate(pages, 1) for printed in set(edges(text)))
    if not shifts or shifts.most_common(1)[0][1] < len(pages) / 3:
        return pages
    shift = shifts.most_common(1)[0][0]
    return [re.sub(rf"^{index - shift}\b\s*|\s*\b{index - shift}$", "", text) if index > shift else text for index, text in enumerate(pages, 1)]


def read_pages(content: bytes) -> List[str]:
    """Runs in a process of its own: a long PDF takes a minute of computing, which would slow every page down."""
    with ProcessPoolExecutor(1) as pool:
        return pool.submit(extract_pages, content).result()


def extract_pages(content: bytes) -> List[str]:
    if content[:2] == b"PK":  # prospectuses and older reports come zipped
        with zipfile.ZipFile(io.BytesIO(content)) as archive:
            pdfs = [i for i in archive.infolist() if i.filename.lower().endswith(".pdf")]
            if not pdfs:
                raise ValueError("The document could not be opened here. Open it on the NSE website.")
            largest = max(pdfs, key=lambda i: i.file_size)
            if largest.file_size > MAX_REPORT_BYTES:
                raise ValueError("The document is too large to read here. Open it on the NSE website.")
            content = archive.read(largest)
    pages = []
    for page in PdfReader(io.BytesIO(content)).pages:
        try:
            pages.append(tidy(page.extract_text(), 100_000))
        except Exception:  # one damaged page should not lose the rest
            pages.append("")
    if sum(map(len, pages)) < 200 * len(pages):
        raise ValueError("This document is a scan without readable text. Open it on the NSE website.")
    return drop_printed_numbers(pages)


def passages(pages: List[str], topic: Signs, limit: int) -> List[Passage]:
    """The parts of the document most likely to be about the topic, in page order."""
    found = []
    for number, text in enumerate(pages, 1):
        spans = [[max(0, m.start() - BEFORE), min(len(text), m.end() + AFTER), weight] for weight, sign in topic for m in sign.finditer(text)]
        merged: List[List[int]] = []
        for start, stop, weight in sorted(spans):
            if merged and start <= merged[-1][1]:
                merged[-1][1] = max(merged[-1][1], stop)
                merged[-1][2] += weight
            else:
                merged.append([start, stop, weight])
        found += [(weight / (stop - start + 1500), number, start, text[start:stop]) for start, stop, weight in merged]
    chosen, used = [], 0
    for item in sorted(found, reverse=True):
        if used + len(item[3]) <= limit:
            chosen.append(item)
            used += len(item[3])
    return [(number, text) for _, number, _, text in sorted(chosen, key=lambda i: (i[1], i[2]))]


def as_prompt(parts: List[Passage]) -> str:
    return "\n\n".join(f"[page {number}] {text}" for number, text in parts)


def quoted_page(quote: Any, page: Any, pages: List[str]) -> Optional[int]:
    """The page that really holds the quote: the one named, or one beside it."""
    wanted = plain(str(quote or ""))
    if len(wanted) < 15 or not isinstance(page, int):
        return None
    return next((n for n in (page, page - 1, page + 1) if 1 <= n <= len(pages) and wanted in plain(pages[n - 1])), None)


def to_number(value: Any) -> Optional[float]:
    """Reads 1234.5, "1,234.50" and "(1,234.50)", which stands for a minus."""
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    text = re.sub(r"[\s,%₹]", "", str(value))
    match = re.fullmatch(r"(\(|-)?(\d+(?:\.\d+)?)\)?", text)
    return None if not match else -float(match[2]) if match[1] else float(match[2])


def printed_on(value: Any, page: Any, pages: List[str]) -> bool:
    """Is this number printed on the page? Brackets and minus signs are ignored, the digits must be the same."""
    number = to_number(value)
    if number is None or not isinstance(page, int) or not 1 <= page <= len(pages):
        return False
    printed = {float(n.replace(",", "")) for n in re.findall(r"(?<![\d.,])\d[\d,]*(?:\.\d+)?", pages[page - 1])}
    return abs(number) in printed


def saved_or_started(kind: str, item_id: str, source: str, build: Callable[[], Dict[str, Any]]) -> Dict[str, Any]:
    """
    {"status": "ready", ...} when this document was read before. Otherwise the reading is started, and the
    status is "reading" until it is done or "unavailable" with the reason.
    """
    saved, job_id = local_store.get(kind, item_id), (kind, item_id)
    if saved and saved.get("source") == source:
        return {**saved, "status": "ready"}

    def run() -> None:
        try:
            with _reading[kind]:
                local_store.put(kind, {**build(), "source": source}, item_id)
            _jobs.pop(job_id, None)
        except ValueError as error:
            _jobs[job_id] = {"error": str(error), "at": time.time()}
        except Exception as error:
            logger.warning("%s %s could not be read: %s", kind, item_id, type(error).__name__)
            _jobs[job_id] = {"error": "The document could not be read. Open it on the NSE website.", "at": time.time()}

    with _lock:
        job = _jobs.get(job_id)
        if job and "error" in job and time.time() - job["at"] < RETRY_AFTER:
            return {"status": "unavailable", "message": job["error"]}
        if not job or "error" in job:
            _jobs[job_id] = {}
            threading.Thread(target=run, daemon=True).start()
    return {"status": "reading"}
