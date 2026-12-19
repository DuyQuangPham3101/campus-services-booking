"""Desktop GUI application for searching Shopee shipping label images."""

from __future__ import annotations

import json
import os
import subprocess
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox

import customtkinter as ctk
from PIL import Image

from indexer import LabelIndexer, LabelRecord

APP_DIR = Path(__file__).resolve().parent
DATA_DIR = APP_DIR / "data"
CONFIG_PATH = DATA_DIR / "config.json"
DEFAULT_FOLDER = Path.home() / "Downloads" / "file in đơn"


def load_config() -> dict:
    if CONFIG_PATH.exists():
        try:
            return json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {"folder": str(DEFAULT_FOLDER)}


def save_config(cfg: dict) -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    CONFIG_PATH.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")


class ShopeeLabelFinderApp(ctk.CTk):
    """Main desktop window for Shopee shipping label search."""

    def __init__(self) -> None:
        super().__init__()
        ctk.set_appearance_mode("light")
        ctk.set_default_color_theme("blue")

        self.title("Tra cứu Phiếu In Đơn Shopee")
        self.geometry("1240x800")
        self.minsize(980, 640)

        self.cfg = load_config()
        self.folder_path = self.cfg.get("folder", str(DEFAULT_FOLDER))
        self.indexer = LabelIndexer(DATA_DIR)
        self.filtered_records: list[LabelRecord] = []
        self.selected_record: LabelRecord | None = None
        self.card_widgets: list[ctk.CTkFrame] = []
        self.show_full_image = tk.BooleanVar(value=False)
        self._current_pil_image: Image.Image | None = None
        self._current_ctk_image: ctk.CTkImage | None = None
        self._is_scanning = False

        self._build_ui()
        self._refresh_results()
        self.after(200, lambda: self.start_scan(force=False))
        self.search_entry.focus_set()

    def _build_ui(self) -> None:
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(2, weight=1)

        # --- Row 0: Folder & Scan Toolbar ---
        top_bar = ctk.CTkFrame(self, corner_radius=8)
        top_bar.grid(row=0, column=0, padx=12, pady=(12, 6), sticky="ew")
        top_bar.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(
            top_bar, text="Thư mục ảnh:", font=ctk.CTkFont(size=13, weight="bold")
        ).grid(row=0, column=0, padx=(12, 6), pady=10)

        self.folder_var = tk.StringVar(value=self.folder_path)
        self.folder_entry = ctk.CTkEntry(
            top_bar, textvariable=self.folder_var, state="readonly", height=32
        )
        self.folder_entry.grid(row=0, column=1, padx=4, pady=10, sticky="ew")

        ctk.CTkButton(
            top_bar, text="Đổi thư mục", width=105, height=32, command=self._choose_folder
        ).grid(row=0, column=2, padx=4, pady=10)

        self.scan_btn = ctk.CTkButton(
            top_bar,
            text="Quét ảnh mới",
            width=115,
            height=32,
            fg_color="#ee4d2d",
            hover_color="#d73211",
            command=lambda: self.start_scan(force=False),
        )
        self.scan_btn.grid(row=0, column=3, padx=4, pady=10)

        self.rescan_btn = ctk.CTkButton(
            top_bar,
            text="Quét lại tất cả",
            width=115,
            height=32,
            fg_color="#64748b",
            hover_color="#475569",
            command=lambda: self.start_scan(force=True),
        )
        self.rescan_btn.grid(row=0, column=4, padx=(4, 12), pady=10)

        # --- Row 1: Search Bar ---
        search_bar = ctk.CTkFrame(self, corner_radius=8)
        search_bar.grid(row=1, column=0, padx=12, pady=6, sticky="ew")
        search_bar.grid_columnconfigure(0, weight=1)

        self.search_var = tk.StringVar()
        self.search_var.trace_add("write", lambda *_: self._refresh_results())

        self.search_entry = ctk.CTkEntry(
            search_bar,
            textvariable=self.search_var,
            placeholder_text="Nhập hoặc dán Mã vận đơn (SPXVN...), Mã đơn hàng (2612...), hoặc tên người nhận...",
            height=42,
            font=ctk.CTkFont(size=15),
        )
        self.search_entry.grid(row=0, column=0, padx=(12, 6), pady=10, sticky="ew")
        self.search_entry.bind("<Return>", lambda _: self._select_first_result())

        ctk.CTkButton(
            search_bar,
            text="Xóa",
            width=70,
            height=42,
            fg_color="#e2e8f0",
            text_color="#1e293b",
            hover_color="#cbd5e1",
            command=self._clear_search,
        ).grid(row=0, column=1, padx=4, pady=10)

        self.status_label = ctk.CTkLabel(
            search_bar,
            text="0 phiếu",
            font=ctk.CTkFont(size=13, weight="bold"),
            text_color="#334155",
            width=210,
            anchor="e",
        )
        self.status_label.grid(row=0, column=2, padx=(6, 14), pady=10)

        # --- Row 2: Main Split View ---
        main_frame = ctk.CTkFrame(self, fg_color="transparent")
        main_frame.grid(row=2, column=0, padx=12, pady=(6, 12), sticky="nsew")
        main_frame.grid_columnconfigure(0, weight=0)
        main_frame.grid_columnconfigure(1, weight=1)
        main_frame.grid_rowconfigure(0, weight=1)

        # Left list
        self.list_frame = ctk.CTkScrollableFrame(
            main_frame, width=410, corner_radius=8, label_text="Danh sách đơn hàng"
        )
        self.list_frame.grid(row=0, column=0, padx=(0, 8), sticky="ns")
        self.list_frame.grid_columnconfigure(0, weight=1)

        # Right preview
        preview_panel = ctk.CTkFrame(main_frame, corner_radius=8)
        preview_panel.grid(row=0, column=1, sticky="nsew")
        preview_panel.grid_columnconfigure(0, weight=1)
        preview_panel.grid_rowconfigure(1, weight=1)

        # Preview action buttons
        action_bar = ctk.CTkFrame(preview_panel, fg_color="transparent")
        action_bar.grid(row=0, column=0, padx=10, pady=(10, 4), sticky="ew")

        self.copy_track_btn = ctk.CTkButton(
            action_bar, text="Copy Mã vận đơn", width=130, height=30, command=self._copy_tracking
        )
        self.copy_track_btn.pack(side="left", padx=(0, 6))

        self.copy_order_btn = ctk.CTkButton(
            action_bar, text="Copy Mã đơn hàng", width=135, height=30, command=self._copy_order
        )
        self.copy_order_btn.pack(side="left", padx=(0, 6))

        self.save_crop_btn = ctk.CTkButton(
            action_bar,
            text="Lưu ảnh phiếu này",
            width=130,
            height=30,
            fg_color="#16a34a",
            hover_color="#15803d",
            command=self._save_cropped_label,
        )
        self.save_crop_btn.pack(side="left", padx=(0, 6))

        self.open_orig_btn = ctk.CTkButton(
            action_bar,
            text="Mở ảnh gốc",
            width=95,
            height=30,
            fg_color="#475569",
            hover_color="#334155",
            command=self._open_original,
        )
        self.open_orig_btn.pack(side="left", padx=(0, 6))

        self.open_dir_btn = ctk.CTkButton(
            action_bar,
            text="Mở thư mục",
            width=95,
            height=30,
            fg_color="#475569",
            hover_color="#334155",
            command=self._open_folder,
        )
        self.open_dir_btn.pack(side="left", padx=(0, 6))

        self.full_img_switch = ctk.CTkSwitch(
            action_bar,
            text="Xem cả ảnh gốc",
            variable=self.show_full_image,
            command=self._render_selected_preview,
        )
        self.full_img_switch.pack(side="right", padx=6)

        # Preview image area
        self.preview_container = ctk.CTkFrame(preview_panel, fg_color="#f8fafc", corner_radius=6)
        self.preview_container.grid(row=1, column=0, padx=10, pady=(4, 10), sticky="nsew")
        self.preview_container.grid_columnconfigure(0, weight=1)
        self.preview_container.grid_rowconfigure(0, weight=1)
        self.preview_container.bind("<Configure>", lambda _: self._rescale_preview())

        self.preview_label = ctk.CTkLabel(
            self.preview_container,
            text="Chọn một đơn hàng bên trái hoặc nhập mã để xem phiếu in đơn",
            font=ctk.CTkFont(size=14),
            text_color="#64748b",
        )
        self.preview_label.grid(row=0, column=0, sticky="nsew")

    def _choose_folder(self) -> None:
        chosen = filedialog.askdirectory(initialdir=self.folder_path, title="Chọn thư mục chứa ảnh phiếu in đơn")
        if chosen:
            self.folder_path = chosen
            self.folder_var.set(chosen)
            self.cfg["folder"] = chosen
            save_config(self.cfg)
            self.start_scan(force=False)

    def start_scan(self, force: bool = False) -> None:
        if self._is_scanning:
            return
        if not Path(self.folder_path).exists():
            messagebox.showwarning(
                "Không tìm thấy thư mục",
                f"Thư mục không tồn tại:\n{self.folder_path}\n\nVui lòng bấm 'Đổi thư mục' để chọn đúng nơi lưu ảnh.",
            )
            return

        self._is_scanning = True
        self.scan_btn.configure(state="disabled")
        self.rescan_btn.configure(state="disabled")
        self.status_label.configure(text="Đang kiểm tra ảnh...")

        def worker() -> None:
            try:
                def on_progress(cur: int, tot: int, name: str) -> None:
                    self.after(
                        0,
                        lambda c=cur, t=tot, n=name: self.status_label.configure(
                            text=f"Đang quét {c}/{t}: {n[:16]}..."
                        ),
                    )

                updated, total = self.indexer.scan_folder(
                    self.folder_path, force_rescan=force, progress_cb=on_progress
                )
                self.after(0, lambda: self._on_scan_done(updated, total))
            except Exception as exc:
                self.after(0, lambda e=exc: self._on_scan_error(str(e)))

        threading.Thread(target=worker, daemon=True).start()

    def _on_scan_done(self, updated: int, total: int) -> None:
        self._is_scanning = False
        self.scan_btn.configure(state="normal")
        self.rescan_btn.configure(state="normal")
        self._refresh_results()
        if updated > 0:
            self.status_label.configure(
                text=f"Đã quét +{updated} ảnh | Tổng {total} phiếu"
            )

    def _on_scan_error(self, err: str) -> None:
        self._is_scanning = False
        self.scan_btn.configure(state="normal")
        self.rescan_btn.configure(state="normal")
        self.status_label.configure(text="Lỗi khi quét ảnh")
        messagebox.showerror("Lỗi", err)

    def _clear_search(self) -> None:
        self.search_var.set("")
        self.search_entry.focus_set()

    def _select_first_result(self) -> None:
        if self.filtered_records:
            self._select_record(self.filtered_records[0])

    def _refresh_results(self) -> None:
        query = self.search_var.get()
        self.filtered_records = self.indexer.search(query)

        total = len(self.indexer.records)
        matched = len(self.filtered_records)
        if not self._is_scanning:
            self.status_label.configure(text=f"Tìm thấy {matched} / {total} phiếu")

        for w in self.card_widgets:
            w.destroy()
        self.card_widgets.clear()

        # Show up to 100 cards for smooth UI
        for rec in self.filtered_records[:100]:
            is_sel = self.selected_record and self.selected_record.record_id == rec.record_id
            card = ctk.CTkFrame(
                self.list_frame,
                corner_radius=6,
                fg_color="#dbeafe" if is_sel else "#ffffff",
                border_width=1,
                border_color="#3b82f6" if is_sel else "#e2e8f0",
                cursor="hand2",
            )
            card.grid(sticky="ew", padx=4, pady=4)
            card.grid_columnconfigure(0, weight=1)

            t_text = rec.tracking_id or "(Chưa đọc được mã vận đơn)"
            o_text = rec.order_id or "(Chưa rõ mã đơn)"
            b_text = rec.buyer_name or ""

            lbl_track = ctk.CTkLabel(
                card,
                text=f"Vận đơn: {t_text}",
                font=ctk.CTkFont(size=13, weight="bold"),
                text_color="#0f172a",
                anchor="w",
            )
            lbl_track.grid(row=0, column=0, padx=10, pady=(6, 0), sticky="ew")

            lbl_order = ctk.CTkLabel(
                card,
                text=f"Đơn hàng: {o_text}" + (f"  |  {b_text}" if b_text else ""),
                font=ctk.CTkFont(size=12),
                text_color="#334155",
                anchor="w",
            )
            lbl_order.grid(row=1, column=0, padx=10, pady=(1, 0), sticky="ew")

            lbl_file = ctk.CTkLabel(
                card,
                text=f"File: {rec.image_name} (Phiếu {rec.label_index}/{rec.total_labels_in_image})",
                font=ctk.CTkFont(size=11),
                text_color="#64748b",
                anchor="w",
            )
            lbl_file.grid(row=2, column=0, padx=10, pady=(1, 6), sticky="ew")

            for widget in (card, lbl_track, lbl_order, lbl_file):
                widget.bind("<Button-1>", lambda _e, r=rec: self._select_record(r))

            self.card_widgets.append(card)

        # Auto-select first match when user typed a query
        if query.strip() and self.filtered_records:
            if not self.selected_record or self.selected_record not in self.filtered_records:
                self._select_record(self.filtered_records[0])

    def _select_record(self, rec: LabelRecord) -> None:
        self.selected_record = rec
        self._render_selected_preview()
        # Update card highlight without rebuilding whole list if possible
        for card, item in zip(self.card_widgets, self.filtered_records[:100]):
            is_sel = item.record_id == rec.record_id
            card.configure(
                fg_color="#dbeafe" if is_sel else "#ffffff",
                border_color="#3b82f6" if is_sel else "#e2e8f0",
            )

    def _get_cropped_pil(self, rec: LabelRecord) -> Image.Image:
        img = Image.open(rec.image_path)
        if not self.show_full_image.get() and rec.total_labels_in_image > 1:
            x1, y1, x2, y2 = rec.bbox
            img = img.crop((x1, y1, x2, y2))
        return img

    def _render_selected_preview(self) -> None:
        if not self.selected_record:
            return
        try:
            self._current_pil_image = self._get_cropped_pil(self.selected_record)
            self._rescale_preview()
        except Exception as exc:
            self.preview_label.configure(image=None, text=f"Không mở được ảnh: {exc}")

    def _rescale_preview(self) -> None:
        if self._current_pil_image is None:
            return
        cw = max(200, self.preview_container.winfo_width() - 20)
        ch = max(200, self.preview_container.winfo_height() - 20)
        iw, ih = self._current_pil_image.size
        scale = min(cw / iw, ch / ih, 1.5)
        new_w = max(1, int(iw * scale))
        new_h = max(1, int(ih * scale))

        self._current_ctk_image = ctk.CTkImage(
            light_image=self._current_pil_image,
            dark_image=self._current_pil_image,
            size=(new_w, new_h),
        )
        self.preview_label.configure(image=self._current_ctk_image, text="")

    def _copy_text(self, value: str, btn: ctk.CTkButton, orig_text: str) -> None:
        if not value:
            return
        self.clipboard_clear()
        self.clipboard_append(value)
        btn.configure(text="Đã copy!")
        self.after(1200, lambda: btn.configure(text=orig_text))

    def _copy_tracking(self) -> None:
        if self.selected_record:
            self._copy_text(
                self.selected_record.tracking_id, self.copy_track_btn, "Copy Mã vận đơn"
            )

    def _copy_order(self) -> None:
        if self.selected_record:
            self._copy_text(
                self.selected_record.order_id, self.copy_order_btn, "Copy Mã đơn hàng"
            )

    def _open_original(self) -> None:
        if self.selected_record and os.path.exists(self.selected_record.image_path):
            os.startfile(self.selected_record.image_path)

    def _open_folder(self) -> None:
        if self.selected_record and os.path.exists(self.selected_record.image_path):
            subprocess.Popen(["explorer", "/select,", self.selected_record.image_path])

    def _save_cropped_label(self) -> None:
        if not self.selected_record:
            return
        rec = self.selected_record
        default_name = f"{rec.tracking_id or 'phieu'}_{rec.order_id or rec.label_index}.jpg"
        save_path = filedialog.asksaveasfilename(
            defaultextension=".jpg",
            initialfile=default_name,
            filetypes=[("JPEG Image", "*.jpg"), ("PNG Image", "*.png")],
            title="Lưu ảnh phiếu in đơn này",
        )
        if save_path:
            img = Image.open(rec.image_path)
            if rec.total_labels_in_image > 1:
                img = img.crop(tuple(rec.bbox))
            img.save(save_path)
            messagebox.showinfo("Đã lưu", f"Đã lưu ảnh phiếu tại:\n{save_path}")


if __name__ == "__main__":
    app = ShopeeLabelFinderApp()
    app.mainloop()
