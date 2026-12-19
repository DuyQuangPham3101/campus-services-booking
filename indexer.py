"""Core indexer, label splitter, and search engine for Shopee shipping labels."""

from __future__ import annotations

import json
import os
import re
import time
import unicodedata
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Callable

import cv2
import numpy as np
import zxingcpp
from rapidocr_onnxruntime import RapidOCR

SUPPORTED_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".bmp"}
CACHE_FILENAME = "shopee_labels_index.json"


@dataclass
class LabelRecord:
    """Represents one shipping label (possibly cropped from a multi-label image)."""

    record_id: str
    image_path: str
    image_name: str
    label_index: int
    total_labels_in_image: int
    bbox: list[int]  # [x1, y1, x2, y2]
    tracking_id: str
    order_id: str
    buyer_name: str
    order_date: str
    cod_amount: str
    items_summary: str
    full_text: str
    search_blob: str


def strip_accents(text: str) -> str:
    """Remove Vietnamese diacritics for accent-insensitive matching."""
    text = text.replace("đ", "d").replace("Đ", "D")
    nfkd = unicodedata.normalize("NFKD", text)
    return "".join(ch for ch in nfkd if not unicodedata.combining(ch))


def read_image_unicode(path: str) -> np.ndarray | None:
    """Read image supporting Unicode Windows file paths."""
    try:
        data = np.fromfile(path, dtype=np.uint8)
        if data.size == 0:
            return None
        return cv2.imdecode(data, cv2.IMREAD_COLOR)
    except Exception:
        return None


def _find_whitest_row(gray: np.ndarray, y_start: int, y_end: int) -> int:
    """Find the horizontal row with the highest mean brightness in [y_start, y_end]."""
    h = gray.shape[0]
    y1 = max(0, min(h - 1, int(y_start)))
    y2 = max(y1 + 1, min(h, int(y_end)))
    row_means = gray[y1:y2, :].mean(axis=1)
    best_offset = int(np.argmax(row_means))
    return y1 + best_offset


def _group_barcodes_by_label(barcodes: list, img_h: int) -> list[dict]:
    """Group detected barcodes/QRs belonging to the same label."""
    if not barcodes:
        return []

    # Sort top-to-bottom
    sorted_bc = sorted(barcodes, key=lambda b: b.position.top_left.y)
    groups: list[dict] = []

    for bc in sorted_bc:
        text = (bc.text or "").strip()
        y_center = (bc.position.top_left.y + bc.position.bottom_right.y) / 2.0
        fmt = bc.format.name

        matched_group = None
        for g in groups:
            # Same tracking text within reasonable vertical distance (e.g. < 900px)
            if text and text == g["text"] and abs(y_center - g["y_ref"]) < max(900, img_h * 0.25):
                matched_group = g
                break

        if matched_group is not None:
            if fmt == "QRCode":
                matched_group["qr_y"] = y_center
            matched_group["y_min"] = min(matched_group["y_min"], y_center)
            matched_group["y_max"] = max(matched_group["y_max"], y_center)
        else:
            groups.append(
                {
                    "text": text,
                    "qr_y": y_center if fmt == "QRCode" else None,
                    "y_ref": y_center,
                    "y_min": y_center,
                    "y_max": y_center,
                }
            )

    return groups


def split_label_bboxes(img: np.ndarray, barcodes: list) -> list[tuple[list[int], str]]:
    """Split an image into individual label bounding boxes [x1, y1, x2, y2] + barcode text."""
    h, w = img.shape[:2]
    groups = _group_barcodes_by_label(barcodes, h)

    # Single label or no barcodes detected -> treat as 1 label unless very tall
    if len(groups) <= 1:
        bc_text = groups[0]["text"] if groups else ""
        return [([0, 0, w, h], bc_text)]

    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)

    # Use QR y-position if available (typically ~40% from top of each label), else y_max
    anchors = [g["qr_y"] if g["qr_y"] is not None else g["y_max"] for g in groups]

    cuts = [0]
    for i in range(len(anchors) - 1):
        step = anchors[i + 1] - anchors[i]
        # Boundary between label i and i+1 is roughly 55%-72% of the step below QR i
        search_y1 = anchors[i] + 0.45 * step
        search_y2 = anchors[i] + 0.72 * step
        cut_y = _find_whitest_row(gray, search_y1, search_y2)
        cuts.append(cut_y)
    cuts.append(h)

    results: list[tuple[list[int], str]] = []
    for i, g in enumerate(groups):
        y1 = max(0, cuts[i])
        y2 = min(h, cuts[i + 1])
        if y2 - y1 < 50:
            continue
        results.append(([0, y1, w, y2], g["text"]))

    return results if results else [([0, 0, w, h], "")]


def _extract_header_fields(lines: list[str], barcode_text: str) -> tuple[str, str]:
    """Extract tracking_id and order_id from the top-right header OCR lines."""
    joined = "\n".join(lines)

    tracking_id = barcode_text.strip().upper()
    if not tracking_id:
        m_track = re.search(
            r"(?:M[aã]\s*v[aậ]n\s*[dđ][oơ]n|SPXVN)\s*[:：]?\s*([A-Z0-9]{8,28})",
            joined,
            re.IGNORECASE,
        )
        if m_track:
            candidate = m_track.group(1).upper()
            if m_track.group(0).upper().startswith("SPXVN") and not candidate.startswith("SPXVN"):
                candidate = m_track.group(0).upper()
            tracking_id = candidate

    if not tracking_id:
        m_spx = re.search(r"\b(SPXVN[A-Z0-9]{8,20})\b", joined, re.IGNORECASE)
        if m_spx:
            tracking_id = m_spx.group(1).upper()

    order_id = ""
    m_order = re.search(
        r"M[aã]\s*[dđ][oơ]n\s*h\w{1,5}\s*[:：]?\s*([A-Z0-9]{8,24})",
        joined,
        re.IGNORECASE,
    )
    if m_order:
        order_id = m_order.group(1).upper()
    else:
        # Fallback: Shopee order IDs start with YYMMDD (e.g. 261219AETH6Q0R)
        m_fallback = re.search(r"\b(2\d{5}[A-Z0-9]{6,12})\b", joined.upper())
        if m_fallback and m_fallback.group(1) != tracking_id:
            order_id = m_fallback.group(1)

    return tracking_id, order_id


def _extract_buyer_name(lines: list[str]) -> str:
    """Extract buyer name from the top-right 'Đến:' section."""
    cleaned = [ln.strip() for ln in lines if ln.strip()]
    for idx, line in enumerate(cleaned):
        m_to = re.search(r"^[DĐ][eế]n\s*[:：]\s*(.*)$", line, re.IGNORECASE)
        if m_to:
            rest = m_to.group(1).strip()
            if rest:
                return rest
            if idx + 1 < len(cleaned):
                return cleaned[idx + 1]
    # If 'Đến:' wasn't matched cleanly, return first non-label line
    for line in cleaned:
        if not re.match(r"^[DĐ][eế]n\s*[:：]?$", line, re.IGNORECASE):
            return line
    return ""


class LabelIndexer:
    """Indexes a folder of Shopee shipping label images with persistent JSON caching."""

    def __init__(self, cache_dir: str | Path) -> None:
        self.cache_dir = Path(cache_dir)
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.cache_path = self.cache_dir / CACHE_FILENAME
        self._ocr: RapidOCR | None = None
        self.records: list[LabelRecord] = []
        self._file_sigs: dict[str, dict] = {}
        self._load_cache()

    def _get_ocr(self) -> RapidOCR:
        if self._ocr is None:
            self._ocr = RapidOCR()
        return self._ocr

    def _load_cache(self) -> None:
        if not self.cache_path.exists():
            return
        try:
            data = json.loads(self.cache_path.read_text(encoding="utf-8"))
            self._file_sigs = data.get("files", {})
            self.records = [LabelRecord(**r) for r in data.get("records", [])]
        except Exception:
            self._file_sigs = {}
            self.records = []

    def _save_cache(self) -> None:
        payload = {
            "updated_at": time.time(),
            "files": self._file_sigs,
            "records": [asdict(r) for r in self.records],
        }
        self.cache_path.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    def scan_folder(
        self,
        folder_path: str | Path,
        force_rescan: bool = False,
        progress_cb: Callable[[int, int, str], None] | None = None,
    ) -> tuple[int, int]:
        """Scan folder incrementally. Returns (new_or_updated_files, total_labels)."""
        folder = Path(folder_path)
        if not folder.exists() or not folder.is_dir():
            return 0, len(self.records)

        image_files = sorted(
            [
                p
                for p in folder.iterdir()
                if p.is_file() and p.suffix.lower() in SUPPORTED_EXTENSIONS
            ],
            key=lambda p: p.stat().st_mtime,
            reverse=True,
        )

        current_paths = {str(p.resolve()) for p in image_files}

        # Remove records for deleted files
        if force_rescan:
            self.records = []
            self._file_sigs = {}
        else:
            self.records = [r for r in self.records if r.image_path in current_paths]
            self._file_sigs = {
                k: v for k, v in self._file_sigs.items() if k in current_paths
            }

        to_process: list[Path] = []
        for p in image_files:
            resolved = str(p.resolve())
            stat = p.stat()
            sig = {"size": stat.st_size, "mtime": stat.st_mtime}
            if force_rescan or self._file_sigs.get(resolved) != sig:
                to_process.append(p)

        total_todo = len(to_process)
        if total_todo == 0:
            self._save_cache()
            return 0, len(self.records)

        ocr = self._get_ocr()

        for idx, p in enumerate(to_process, start=1):
            resolved = str(p.resolve())
            if progress_cb:
                progress_cb(idx, total_todo, p.name)

            # Remove stale records for this file before re-adding
            self.records = [r for r in self.records if r.image_path != resolved]

            img = read_image_unicode(resolved)
            if img is None:
                continue

            barcodes = zxingcpp.read_barcodes(img)
            splits = split_label_bboxes(img, barcodes)
            total_in_img = len(splits)

            for l_idx, (bbox, bc_text) in enumerate(splits, start=1):
                x1, y1, x2, y2 = bbox
                crop = img[y1:y2, x1:x2]
                ch, cw = crop.shape[:2]

                # Targeted OCR on top-right header (tracking ID + order ID) for ~15x speed
                header_crop = crop[0 : max(40, int(ch * 0.15)), int(cw * 0.40) : cw]
                hdr_res, _ = ocr(header_crop)
                hdr_lines = [item[1] for item in hdr_res] if hdr_res else []
                tracking_id, order_id = _extract_header_fields(hdr_lines, bc_text)

                # Fallback to top 25% full width if order_id wasn't found in top-right
                if not order_id:
                    top_crop = crop[0 : max(60, int(ch * 0.25)), :]
                    top_res, _ = ocr(top_crop)
                    top_lines = [item[1] for item in top_res] if top_res else []
                    t2, o2 = _extract_header_fields(top_lines, tracking_id)
                    tracking_id = tracking_id or t2
                    order_id = o2

                # Targeted OCR on buyer section ("Đến:")
                buyer_crop = crop[int(ch * 0.11) : int(ch * 0.26), int(cw * 0.48) : cw]
                buyer_res, _ = ocr(buyer_crop)
                buyer_lines = [item[1] for item in buyer_res] if buyer_res else []
                buyer_name = _extract_buyer_name(buyer_lines)

                full_text = "\n".join(hdr_lines + buyer_lines)
                search_raw = " | ".join(
                    [tracking_id, order_id, buyer_name, full_text]
                )
                search_blob = strip_accents(search_raw).lower()

                self.records.append(
                    LabelRecord(
                        record_id=f"{p.name}#{l_idx}",
                        image_path=resolved,
                        image_name=p.name,
                        label_index=l_idx,
                        total_labels_in_image=total_in_img,
                        bbox=bbox,
                        tracking_id=tracking_id,
                        order_id=order_id,
                        buyer_name=buyer_name,
                        order_date="",
                        cod_amount="",
                        items_summary="",
                        full_text=full_text,
                        search_blob=search_blob,
                    )
                )

            stat = p.stat()
            self._file_sigs[resolved] = {"size": stat.st_size, "mtime": stat.st_mtime}

        self._save_cache()
        return total_todo, len(self.records)

    def process_image_file(self, image_path: str | Path, image_name: str | None = None) -> list[LabelRecord]:
        """Process a single image file, append its labels to records, and save cache."""
        p = Path(image_path)
        resolved = str(p.resolve())
        name = image_name or p.name
        img = read_image_unicode(resolved)
        if img is None:
            return []

        ocr = self._get_ocr()
        barcodes = zxingcpp.read_barcodes(img)
        splits = split_label_bboxes(img, barcodes)
        total_in_img = len(splits)

        self.records = [r for r in self.records if r.image_path != resolved]
        created: list[LabelRecord] = []

        for l_idx, (bbox, bc_text) in enumerate(splits, start=1):
            x1, y1, x2, y2 = bbox
            crop = img[y1:y2, x1:x2]
            ch, cw = crop.shape[:2]

            header_crop = crop[0 : max(40, int(ch * 0.15)), int(cw * 0.40) : cw]
            hdr_res, _ = ocr(header_crop)
            hdr_lines = [item[1] for item in hdr_res] if hdr_res else []
            tracking_id, order_id = _extract_header_fields(hdr_lines, bc_text)

            if not order_id:
                top_crop = crop[0 : max(60, int(ch * 0.25)), :]
                top_res, _ = ocr(top_crop)
                top_lines = [item[1] for item in top_res] if top_res else []
                t2, o2 = _extract_header_fields(top_lines, tracking_id)
                tracking_id = tracking_id or t2
                order_id = o2

            buyer_crop = crop[int(ch * 0.11) : int(ch * 0.26), int(cw * 0.48) : cw]
            buyer_res, _ = ocr(buyer_crop)
            buyer_lines = [item[1] for item in buyer_res] if buyer_res else []
            buyer_name = _extract_buyer_name(buyer_lines)

            full_text = "\n".join(hdr_lines + buyer_lines)
            search_raw = " | ".join([tracking_id, order_id, buyer_name, full_text])
            search_blob = strip_accents(search_raw).lower()

            rec = LabelRecord(
                record_id=f"{name}#{l_idx}",
                image_path=resolved,
                image_name=name,
                label_index=l_idx,
                total_labels_in_image=total_in_img,
                bbox=bbox,
                tracking_id=tracking_id,
                order_id=order_id,
                buyer_name=buyer_name,
                order_date="",
                cod_amount="",
                items_summary="",
                full_text=full_text,
                search_blob=search_blob,
            )
            self.records.insert(0, rec)
            created.append(rec)

        stat = p.stat()
        self._file_sigs[resolved] = {"size": stat.st_size, "mtime": stat.st_mtime}
        self._save_cache()
        return created

    def search(self, query: str) -> list[LabelRecord]:
        """Search labels by tracking ID, order ID, buyer name, or any text."""
        q = strip_accents(query).strip().lower()
        if not q:
            return list(self.records)

        q_compact = q.replace(" ", "")
        exact_matches: list[LabelRecord] = []
        prefix_matches: list[LabelRecord] = []
        partial_matches: list[LabelRecord] = []

        for r in self.records:
            t_low = r.tracking_id.lower()
            o_low = r.order_id.lower()
            if q_compact == t_low or q_compact == o_low:
                exact_matches.append(r)
            elif t_low.startswith(q_compact) or o_low.startswith(q_compact):
                prefix_matches.append(r)
            elif q_compact in t_low or q_compact in o_low or q in r.search_blob:
                partial_matches.append(r)

        return exact_matches + prefix_matches + partial_matches
