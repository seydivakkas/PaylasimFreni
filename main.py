"""PaylaşımFreni desktop GUI (Tkinter) — multi-format local image privacy inspector & cleaner."""
from __future__ import annotations

from pathlib import Path
import sys

from dnd import enable_file_drop
from i18n import normalize_lang, t
from metadata import (
    DEFAULT_JPEG_QUALITY,
    Field,
    MetadataError,
    clean_batch,
    clean_image,
    create_thumbnail,
    format_bytes,
    inspect_image,
    supported_extensions,
)
from reporting import BatchResult, CleanResult, export_comparison_report


def filter_and_sort_fields(
    fields: list[Field],
    only_risk: bool = False,
    search_query: str = "",
    sort_col: str | None = None,
    sort_desc: bool = False,
) -> list[Field]:
    """Filter inspected fields by review status/search query and sort by column."""
    query = search_query.strip().casefold() if search_query else ""
    result: list[Field] = []
    for field in fields:
        if only_risk and not field.review:
            continue
        if query and query not in f"{field.name} {field.value}".casefold():
            continue
        result.append(field)

    if sort_col == "name":
        result.sort(key=lambda f: f.name.casefold(), reverse=sort_desc)
    elif sort_col == "value":
        result.sort(key=lambda f: f.value.casefold(), reverse=sort_desc)
    elif sort_col == "status":
        result.sort(key=lambda f: (0 if f.review else 1, f.name.casefold()), reverse=sort_desc)

    return result


def build_summary_text(
    fields: list[Field],
    has_file: bool,
    error_message: str | None = None,
    visible_count: int | None = None,
    lang: str = "tr",
) -> str:
    """Build status headline while preserving error state across filter changes."""
    if error_message:
        return t(lang, "summary_error")
    if not has_file:
        return t(lang, "summary_empty")
    review_n = sum(f.review for f in fields)
    tech_n = len(fields) - review_n
    if visible_count is not None and visible_count != len(fields):
        return t(lang, "summary_filtered", visible=visible_count, total=len(fields), review=review_n, tech=tech_n)
    return t(lang, "summary_full", total=len(fields), review=review_n, tech=tech_n)


def build_report_text(file_name: str, fields: list[Field], lang: str = "tr") -> str:
    """Format inspected metadata fields as a readable plain-text summary."""
    lines = [t(lang, "report_header", name=file_name)]
    for field in fields:
        status = t(lang, "status_review") if field.review else t(lang, "status_tech")
        lines.append(f"[{status}] {field.name}: {field.value}")
    return "\n".join(lines)


def format_column_heading(column: str, sort_col: str | None, sort_desc: bool, lang: str = "tr") -> str:
    """Return localized column title with an active sort direction indicator."""
    title_key = {"name": "col_name", "value": "col_value", "status": "col_status"}.get(column, column)
    title = t(lang, title_key)
    if column != sort_col:
        return title
    arrow = "▼" if sort_desc else "▲"
    return f"{title} {arrow}"


def truncate_filename(name: str, max_len: int = 44) -> str:
    """Shorten overly long filenames in the middle while preserving extension."""
    if len(name) <= max_len:
        return name
    keep = max_len - 1
    head = keep // 2
    tail = keep - head
    return f"{name[:head]}…{name[-tail:]}"


def _resource_path(relative: str) -> Path:
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    return base / relative


def _enable_windows_dpi_awareness() -> None:
    if sys.platform != "win32":
        return
    try:
        import ctypes

        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        pass


def _create_app_class():
    import tkinter as tk
    from tkinter import filedialog, messagebox, ttk
    from PIL import ImageTk

    class BatchDialog(tk.Toplevel):
        """Modal dialog for folder / batch cleaning with progress and report export."""

        def __init__(self, parent: "App", initial_source: Path | None = None):
            super().__init__(parent)
            self.parent_app = parent
            self.lang = parent.lang
            self.batch_result: BatchResult | None = None

            self.title(t(self.lang, "batch_title"))
            self.geometry("760x500")
            self.minsize(640, 420)
            self.configure(bg="#f1f5f9")
            self.transient(parent)
            self.grab_set()

            outer = ttk.Frame(self, padding=16)
            outer.pack(fill="both", expand=True)

            ttk.Label(outer, text=t(self.lang, "batch_desc"), wraplength=700).pack(anchor="w", pady=(0, 10))

            # Source folder row
            src_row = ttk.Frame(outer)
            src_row.pack(fill="x", pady=3)
            ttk.Label(src_row, text=t(self.lang, "batch_src"), width=15).pack(side="left")
            self.src_var = tk.StringVar(value=str(initial_source) if initial_source else "")
            ttk.Entry(src_row, textvariable=self.src_var).pack(side="left", fill="x", expand=True, padx=6)
            ttk.Button(src_row, text=t(self.lang, "batch_browse"), command=self._pick_src).pack(side="right")

            # Destination folder row
            dst_row = ttk.Frame(outer)
            dst_row.pack(fill="x", pady=3)
            ttk.Label(dst_row, text=t(self.lang, "batch_dst"), width=15).pack(side="left")
            default_dst = str(initial_source.parent / f"{initial_source.name}_temiz") if initial_source else ""
            self.dst_var = tk.StringVar(value=default_dst)
            ttk.Entry(dst_row, textvariable=self.dst_var).pack(side="left", fill="x", expand=True, padx=6)
            ttk.Button(dst_row, text=t(self.lang, "batch_browse"), command=self._pick_dst).pack(side="right")

            # Options row
            opt_row = ttk.Frame(outer)
            opt_row.pack(fill="x", pady=(6, 8))
            self.recursive_var = tk.BooleanVar(value=False)
            ttk.Checkbutton(opt_row, text=t(self.lang, "batch_recursive"), variable=self.recursive_var).pack(side="left")
            self.lossless_var = tk.BooleanVar(value=parent.lossless_var.get())
            ttk.Checkbutton(opt_row, text=t(self.lang, "chk_lossless"), variable=self.lossless_var).pack(side="left", padx=(14, 0))
            self.copyright_var = tk.BooleanVar(value=parent.keep_copyright_var.get())
            ttk.Checkbutton(opt_row, text=t(self.lang, "chk_keep_copyright"), variable=self.copyright_var).pack(side="left", padx=(14, 0))

            # Progress bar
            self.progress = ttk.Progressbar(outer, mode="determinate", maximum=100)
            self.progress.pack(fill="x", pady=(2, 6))

            # Bottom buttons packed before expanding table
            btn_row = ttk.Frame(outer)
            btn_row.pack(side="bottom", fill="x", pady=(8, 0))
            ttk.Button(btn_row, text=t(self.lang, "batch_close"), command=self.destroy).pack(side="right", padx=(8, 0))
            self.export_btn = ttk.Button(
                btn_row,
                text=t(self.lang, "batch_export_report"),
                command=self._export_report,
                state="disabled",
            )
            self.export_btn.pack(side="right", padx=(8, 0))
            self.run_btn = ttk.Button(
                btn_row,
                text=t(self.lang, "batch_start"),
                style="Primary.TButton",
                command=self._run_batch,
            )
            self.run_btn.pack(side="right")

            self.status_lbl = ttk.Label(btn_row, text=t(self.lang, "batch_ready"))
            self.status_lbl.pack(side="left", fill="x", expand=True)

            # Results table
            tbl_frame = ttk.Frame(outer)
            tbl_frame.pack(fill="both", expand=True, pady=(4, 4))
            self.tree = ttk.Treeview(
                tbl_frame,
                columns=("file", "status", "size", "removed"),
                show="headings",
                height=8,
            )
            for col, key, w in (
                ("file", "batch_col_file", 210),
                ("status", "batch_col_status", 95),
                ("size", "batch_col_size", 170),
                ("removed", "batch_col_removed", 190),
            ):
                self.tree.heading(col, text=t(self.lang, key))
                self.tree.column(col, width=w, minwidth=70, stretch=col in ("file", "removed"))
            self.tree.tag_configure("ok", foreground="#166534", background="#f0fdf4")
            self.tree.tag_configure("err", foreground="#991b1b", background="#fef2f2")

            sy = ttk.Scrollbar(tbl_frame, orient="vertical", command=self.tree.yview)
            self.tree.configure(yscrollcommand=sy.set)
            self.tree.grid(row=0, column=0, sticky="nsew")
            sy.grid(row=0, column=1, sticky="ns")
            tbl_frame.rowconfigure(0, weight=1)
            tbl_frame.columnconfigure(0, weight=1)

        def _pick_src(self) -> None:
            folder = filedialog.askdirectory(parent=self)
            if folder:
                self.src_var.set(folder)
                if not self.dst_var.get().strip():
                    p = Path(folder)
                    self.dst_var.set(str(p.parent / f"{p.name}_temiz"))

        def _pick_dst(self) -> None:
            folder = filedialog.askdirectory(parent=self)
            if folder:
                self.dst_var.set(folder)

        def _run_batch(self) -> None:
            src = self.src_var.get().strip()
            dst = self.dst_var.get().strip()
            if not src or not dst:
                messagebox.showwarning(t(self.lang, "batch_title"), t(self.lang, "batch_select_dirs"), parent=self)
                return

            for item in self.tree.get_children():
                self.tree.delete(item)
            self.progress["value"] = 0
            self.export_btn.configure(state="disabled")
            self.run_btn.configure(state="disabled")
            self.update_idletasks()

            def _on_progress(done: int, total: int, item) -> None:
                pct = int((done / total) * 100) if total else 100
                self.progress["value"] = pct
                if item.ok and item.result:
                    size_txt = f"{format_bytes(item.result.before_bytes)} → {format_bytes(item.result.after_bytes)}"
                    rem_txt = f"-{len(item.result.removed_fields)} / {item.result.after_review_count}"
                    self.tree.insert(
                        "",
                        "end",
                        values=(item.source.name, t(self.lang, "batch_status_cleaned"), size_txt, rem_txt),
                        tags=("ok",),
                    )
                else:
                    self.tree.insert(
                        "",
                        "end",
                        values=(item.source.name, t(self.lang, "batch_status_error"), "—", item.error or ""),
                        tags=("err",),
                    )
                self.update_idletasks()

            try:
                quality = int(self.parent_app.quality_var.get())
                self.batch_result = clean_batch(
                    src,
                    dst,
                    recursive=self.recursive_var.get(),
                    quality=quality,
                    lossless=self.lossless_var.get(),
                    keep_copyright=self.copyright_var.get(),
                    progress_callback=_on_progress,
                )
            except MetadataError as exc:
                messagebox.showerror(t(self.lang, "err_save_title"), str(exc), parent=self)
                self.run_btn.configure(state="normal")
                return

            self.progress["value"] = 100
            self.run_btn.configure(state="normal")
            self.export_btn.configure(state="normal")
            self.status_lbl.configure(
                text=t(
                    self.lang,
                    "batch_done",
                    cleaned=self.batch_result.cleaned_count,
                    errors=self.batch_result.failed_count,
                    before=format_bytes(self.batch_result.total_before_bytes),
                    after=format_bytes(self.batch_result.total_after_bytes),
                )
            )

        def _export_report(self) -> None:
            if not self.batch_result:
                return
            target = filedialog.asksaveasfilename(
                parent=self,
                defaultextension=".html",
                initialdir=self.batch_result.dest_dir,
                initialfile="paylasimfreni_toplu_rapor.html",
                filetypes=[
                    ("HTML", "*.html"),
                    ("Markdown", "*.md"),
                ],
            )
            if not target:
                return
            try:
                out = export_comparison_report(self.batch_result, target, lang=self.lang)
                self.status_lbl.configure(text=t(self.lang, "status_report_exported", name=out.name))
            except (OSError, ValueError) as exc:
                messagebox.showerror(t(self.lang, "err_report_title"), str(exc), parent=self)

    class App(tk.Tk):
        def __init__(self, initial_image: str | Path | None = None, lang: str = "tr"):
            super().__init__()
            self.lang = normalize_lang(lang)
            self.title(t(self.lang, "app_title"))
            self.geometry("1080x770")
            self.minsize(860, 620)

            icon_path = _resource_path("assets/icon.ico")
            if icon_path.is_file():
                try:
                    self.iconbitmap(str(icon_path))
                except Exception:
                    pass

            self.path: Path | None = None
            self.current_format: str | None = None
            self.last_clean_result: CleanResult | None = None
            self.last_saved_path: Path | None = None
            self.fields: list[Field] = []
            self.last_error: str | None = None
            self.sort_col: str | None = "status"
            self.sort_desc: bool = False
            self._thumb_photo: ImageTk.PhotoImage | None = None
            self._dnd_enabled = False

            bg_color = "#f1f5f9"
            card_bg = "#ffffff"
            border_color = "#cbd5e1"
            self.configure(bg=bg_color)

            style = ttk.Style(self)
            style.theme_use("clam")
            style.configure("TFrame", background=bg_color)
            style.configure("Card.TFrame", background=card_bg)
            style.configure("TLabel", background=bg_color, foreground="#0f172a", font=("Segoe UI", 10))
            style.configure("Muted.TLabel", background=bg_color, foreground="#475569", font=("Segoe UI", 9))
            style.configure("Card.TLabel", background=card_bg, foreground="#0f172a", font=("Segoe UI", 10))
            style.configure("CardMuted.TLabel", background=card_bg, foreground="#475569", font=("Segoe UI", 9))
            style.configure("TCheckbutton", background=bg_color, foreground="#0f172a", font=("Segoe UI", 10))
            style.configure("TButton", font=("Segoe UI", 10), padding=(9, 5))
            style.configure(
                "Primary.TButton",
                font=("Segoe UI", 10, "bold"),
                background="#0f766e",
                foreground="#ffffff",
                padding=(13, 6),
            )
            style.map(
                "Primary.TButton",
                background=[("disabled", "#94a3b8"), ("active", "#115e59"), ("!disabled", "#0f766e")],
                foreground=[("disabled", "#f8fafc"), ("!disabled", "#ffffff")],
            )
            style.configure(
                "Treeview",
                rowheight=28,
                font=("Segoe UI", 10),
                background="#ffffff",
                fieldbackground="#ffffff",
                foreground="#0f172a",
            )
            style.configure(
                "Treeview.Heading",
                font=("Segoe UI", 10, "bold"),
                background="#e2e8f0",
                foreground="#0f172a",
                padding=(6, 5),
            )
            style.map("Treeview", background=[("selected", "#dbeafe")], foreground=[("selected", "#0f172a")])

            outer = ttk.Frame(self, padding=18)
            outer.pack(fill="both", expand=True)

            # Header (pack right-side action buttons first so subtitle never clips them)
            header = ttk.Frame(outer)
            header.pack(fill="x", pady=(0, 10))
            controls_right = ttk.Frame(header)
            controls_right.pack(side="right", anchor="s")
            self.choose_btn = ttk.Button(controls_right, command=self.choose)
            self.choose_btn.pack(side="left", padx=(0, 6))
            self.batch_btn = ttk.Button(controls_right, command=self.open_batch_dialog)
            self.batch_btn.pack(side="left", padx=(0, 6))
            self.lang_btn = ttk.Button(controls_right, width=6, command=self.toggle_language)
            self.lang_btn.pack(side="left")

            title_col = ttk.Frame(header)
            title_col.pack(side="left", fill="x", expand=True, padx=(0, 12))
            ttk.Label(title_col, text="PaylaşımFreni", font=("Segoe UI", 20, "bold")).pack(anchor="w")
            self.subtitle_lbl = ttk.Label(title_col, text="", style="Muted.TLabel")
            self.subtitle_lbl.pack(anchor="w")

            # Preview & file summary card
            card_border = tk.Frame(outer, bg=border_color, bd=1)
            card_border.pack(fill="x", pady=(0, 10))
            card = ttk.Frame(card_border, style="Card.TFrame", padding=12)
            card.pack(fill="x")

            self.thumb_box = tk.Label(
                card,
                text="",
                bg="#e2e8f0",
                fg="#64748b",
                font=("Segoe UI", 9),
                width=20,
                height=5,
                relief="flat",
                anchor="center",
            )
            self.thumb_box.pack(side="left", padx=(0, 14))

            info_col = ttk.Frame(card, style="Card.TFrame")
            info_col.pack(side="left", fill="both", expand=True)

            self.filename = ttk.Label(info_col, style="Card.TLabel", font=("Segoe UI", 12, "bold"))
            self.filename.pack(anchor="w")
            self.file_meta = ttk.Label(info_col, style="CardMuted.TLabel")
            self.file_meta.pack(anchor="w", pady=(2, 8))

            self.badge = tk.Label(
                info_col,
                bg="#e2e8f0",
                fg="#334155",
                font=("Segoe UI", 9, "bold"),
                padx=10,
                pady=4,
            )
            self.badge.pack(anchor="w")

            # Cleaning options strip (quality, lossless JPEG, selective copyright)
            opts_bar = ttk.Frame(outer)
            opts_bar.pack(fill="x", pady=(0, 8))
            self.summary = ttk.Label(opts_bar, font=("Segoe UI", 11, "bold"))
            self.summary.pack(side="left", fill="x", expand=True)

            self.keep_copyright_var = tk.BooleanVar(value=False)
            self.keep_copyright_chk = ttk.Checkbutton(opts_bar, variable=self.keep_copyright_var)
            self.keep_copyright_chk.pack(side="right", padx=(10, 0))

            self.lossless_var = tk.BooleanVar(value=False)
            self.lossless_chk = ttk.Checkbutton(
                opts_bar,
                variable=self.lossless_var,
                command=self._sync_option_states,
            )
            self.lossless_chk.pack(side="right", padx=(10, 0))

            self.quality_var = tk.StringVar(value=str(DEFAULT_JPEG_QUALITY))
            self.quality_combo = ttk.Combobox(
                opts_bar,
                textvariable=self.quality_var,
                values=("95", "90", "85"),
                state="readonly",
                width=4,
            )
            self.quality_combo.pack(side="right")
            self.quality_lbl = ttk.Label(opts_bar)
            self.quality_lbl.pack(side="right", padx=(0, 5))

            # Filter & search toolbar
            toolbar = ttk.Frame(outer)
            toolbar.pack(fill="x")
            self.only_risk = tk.BooleanVar(value=False)
            self.only_risk_chk = ttk.Checkbutton(toolbar, variable=self.only_risk, command=self.render)
            self.only_risk_chk.pack(side="left")

            self.search_lbl = ttk.Label(toolbar)
            self.search_lbl.pack(side="left", padx=(14, 4))
            self.search_var = tk.StringVar(value="")
            self.search_var.trace_add("write", lambda *_: self.render())
            self.search_entry = ttk.Entry(toolbar, textvariable=self.search_var, width=26)
            self.search_entry.pack(side="left")
            ttk.Button(toolbar, text="✕", width=3, command=self.clear_search).pack(side="left", padx=(4, 0))

            self.copy_btn = ttk.Button(toolbar, command=self.copy_report, state="disabled")
            self.copy_btn.pack(side="right")

            # Bottom disclaimer & footer packed before expanding table so they never clip.
            self.disclaimer_lbl = ttk.Label(outer, style="Muted.TLabel", wraplength=1000)
            self.disclaimer_lbl.pack(side="bottom", anchor="w", pady=(8, 0))

            footer = ttk.Frame(outer)
            footer.pack(side="bottom", fill="x", pady=(6, 0))

            self.export_report_btn = ttk.Button(
                footer,
                command=self.export_single_report,
                state="disabled",
            )
            self.export_report_btn.pack(side="right", padx=(6, 0))

            self.open_clean_btn = ttk.Button(
                footer,
                command=self.open_last_saved,
                state="disabled",
            )
            self.open_clean_btn.pack(side="right", padx=(6, 0))

            self.save = ttk.Button(
                footer,
                style="Primary.TButton",
                command=self.export,
                state="disabled",
            )
            self.save.pack(side="right", padx=(10, 0))

            self.status = ttk.Label(footer)
            self.status.pack(side="left", fill="x", expand=True)

            # Metadata table (expands to fill remaining space)
            frame = ttk.Frame(outer)
            frame.pack(fill="both", expand=True, pady=(8, 4))
            self.tree = ttk.Treeview(
                frame,
                columns=("name", "value", "status"),
                show="headings",
                height=6,
                selectmode="browse",
            )
            for key, width in (("name", 260), ("value", 540), ("status", 130)):
                self.tree.heading(key, command=lambda c=key: self.sort_by(c))
                self.tree.column(key, width=width, minwidth=90, stretch=key != "status")

            self.tree.tag_configure("review", foreground="#92400e", background="#fef3c7")
            self.tree.tag_configure("none", foreground="#334155", background="#ffffff")

            sy = ttk.Scrollbar(frame, orient="vertical", command=self.tree.yview)
            sx = ttk.Scrollbar(frame, orient="horizontal", command=self.tree.xview)
            self.tree.configure(yscrollcommand=sy.set, xscrollcommand=sx.set)
            self.tree.grid(row=0, column=0, sticky="nsew")
            sy.grid(row=0, column=1, sticky="ns")
            sx.grid(row=1, column=0, sticky="ew")
            frame.rowconfigure(0, weight=1)
            frame.columnconfigure(0, weight=1)

            # Row context menu
            self.row_menu = tk.Menu(self, tearoff=0)
            self.row_menu.add_command(command=lambda: self.copy_selected(only_value=True))
            self.row_menu.add_command(command=lambda: self.copy_selected(only_value=False))
            self.tree.bind("<Button-3>", self._show_row_menu)
            self.tree.bind("<Control-c>", lambda _: self.copy_selected(only_value=False))
            self.tree.bind("<Control-C>", lambda _: self.copy_selected(only_value=False))

            self.bind("<Control-o>", lambda _: self.choose())
            self.bind("<Control-O>", lambda _: self.choose())
            self.bind("<Control-s>", lambda _: self.export())
            self.bind("<Control-S>", lambda _: self.export())
            self.bind("<Escape>", lambda _: self.clear_search())

            self.apply_language()
            self._dnd_enabled = enable_file_drop(self, self.handle_dropped_paths)

            if initial_image:
                self.open_image(initial_image)

        def toggle_language(self) -> None:
            self.lang = "en" if self.lang == "tr" else "tr"
            self.apply_language()

        def apply_language(self) -> None:
            lang = self.lang
            self.title(t(lang, "app_title"))
            self.subtitle_lbl.configure(text=t(lang, "subtitle"))
            self.choose_btn.configure(text=t(lang, "btn_choose"))
            self.batch_btn.configure(text=t(lang, "btn_batch"))
            self.lang_btn.configure(text="EN" if lang == "tr" else "TR")
            self.quality_lbl.configure(text=t(lang, "lbl_quality"))
            self.lossless_chk.configure(text=t(lang, "chk_lossless"))
            self.keep_copyright_chk.configure(text=t(lang, "chk_keep_copyright"))
            self.only_risk_chk.configure(text=t(lang, "chk_only_risk"))
            self.search_lbl.configure(text=t(lang, "lbl_search"))
            self.copy_btn.configure(text=t(lang, "btn_copy_report"))
            self.save.configure(text=t(lang, "btn_save_clean"))
            self.open_clean_btn.configure(text=t(lang, "btn_open_clean"))
            self.export_report_btn.configure(text=t(lang, "btn_export_report"))
            self.disclaimer_lbl.configure(text=t(lang, "disclaimer"))
            self.row_menu.entryconfigure(0, label=t(lang, "menu_copy_value"))
            self.row_menu.entryconfigure(1, label=t(lang, "menu_copy_row"))

            for key in ("name", "value", "status"):
                self.tree.heading(key, text=format_column_heading(key, self.sort_col, self.sort_desc, lang))

            if self.last_error:
                self.filename.configure(text=t(lang, "file_unreadable"))
                self._set_badge(t(lang, "badge_error"), "#fee2e2", "#991b1b")
            elif not self.path:
                self.filename.configure(text=t(lang, "no_file"))
                self.file_meta.configure(text=t(lang, "choose_prompt"))
                self._set_badge(t(lang, "badge_ready"), "#e2e8f0", "#334155")
                if self._thumb_photo is None:
                    self.thumb_box.configure(text=t(lang, "no_preview"))
                self.status.configure(text=t(lang, "status_default"))
            else:
                self._refresh_file_badge()
                if not self.last_clean_result:
                    self.status.configure(text=t(lang, "status_default"))
                else:
                    res = self.last_clean_result
                    self.status.configure(
                        text=t(
                            lang,
                            "status_saved",
                            name=truncate_filename(res.destination.name, 18),
                            before=format_bytes(res.before_bytes),
                            after=format_bytes(res.after_bytes),
                            remaining=res.after_review_count,
                        )
                    )
            self.render()

        def handle_dropped_paths(self, paths: list[Path]) -> None:
            if not paths:
                return
            first = paths[0]
            if first.is_dir():
                self.open_batch_dialog(initial_source=first)
                return
            if first.is_file():
                self.open_image(first)

        def open_batch_dialog(self, initial_source: Path | None = None) -> None:
            BatchDialog(self, initial_source=initial_source)

        def _set_badge(self, text: str, bg: str, fg: str) -> None:
            self.badge.configure(text=text, bg=bg, fg=fg)

        def _refresh_file_badge(self) -> None:
            review_n = sum(f.review for f in self.fields)
            if review_n > 0:
                self._set_badge(t(self.lang, "badge_warn", count=review_n), "#fef3c7", "#92400e")
            else:
                self._set_badge(t(self.lang, "badge_clean"), "#dcfce7", "#166534")

        def _sync_option_states(self) -> None:
            is_jpeg = self.current_format == "JPEG"
            if not is_jpeg and self.current_format is not None:
                self.lossless_var.set(False)
                self.lossless_chk.configure(state="disabled")
            else:
                self.lossless_chk.configure(state="normal")
            self.quality_combo.configure(state="disabled" if self.lossless_var.get() else "readonly")

        def _clear_thumbnail(self, placeholder_key: str = "no_preview") -> None:
            self._thumb_photo = None
            self.thumb_box.configure(image="", text=t(self.lang, placeholder_key), width=20, height=5)

        def _update_thumbnail(self, path: Path) -> None:
            try:
                thumb = create_thumbnail(path, max_size=(160, 100))
                try:
                    self._thumb_photo = ImageTk.PhotoImage(thumb)
                finally:
                    thumb.close()
                self.thumb_box.configure(image=self._thumb_photo, text="", width=160, height=100)
            except Exception:
                self._clear_thumbnail("preview_failed")

        def _show_row_menu(self, event) -> None:
            row_id = self.tree.identify_row(event.y)
            if row_id:
                self.tree.selection_set(row_id)
                self.row_menu.tk_popup(event.x_root, event.y_root)

        def clear_search(self) -> None:
            if self.search_var.get():
                self.search_var.set("")

        def choose(self) -> None:
            ext_patterns = " ".join(f"*{e}" for e in supported_extensions())
            path = filedialog.askopenfilename(
                filetypes=[
                    (t(self.lang, "filetype_images"), ext_patterns),
                    ("JPEG", "*.jpg *.jpeg"),
                    ("PNG", "*.png"),
                    ("WebP", "*.webp"),
                    ("AVIF / HEIC", "*.avif *.heic *.heif"),
                    (t(self.lang, "filetype_all"), "*.*"),
                ]
            )
            if path:
                self.open_image(path)

        def open_image(self, path: str | Path) -> None:
            self.path = None
            self.current_format = None
            self.fields = []
            self.last_error = None
            self.last_clean_result = None
            self.last_saved_path = None
            self.save.configure(state="disabled")
            self.copy_btn.configure(state="disabled")
            self.open_clean_btn.configure(state="disabled")
            self.export_report_btn.configure(state="disabled")
            self.status.configure(text=t(self.lang, "status_default"))
            self._clear_thumbnail()
            try:
                self.fields = inspect_image(path)
                self.path = Path(path)
            except MetadataError as exc:
                self.last_error = str(exc)
                self.filename.configure(text=t(self.lang, "file_unreadable"))
                self.file_meta.configure(text=str(exc))
                self._set_badge(t(self.lang, "badge_error"), "#fee2e2", "#991b1b")
                self.render()
                messagebox.showerror(t(self.lang, "err_read_title"), str(exc), parent=self)
                return

            tech_map = {f.name: f.value for f in self.fields if not f.review}
            self.current_format = tech_map.get("Format", "JPEG").upper()
            self.filename.configure(text=truncate_filename(self.path.name))
            meta_parts = [
                self.current_format,
                tech_map.get("Çözünürlük", ""),
                tech_map.get("Renk modu", ""),
                tech_map.get("Dosya boyutu", ""),
            ]
            self.file_meta.configure(text=" • ".join(p for p in meta_parts if p))
            self._update_thumbnail(self.path)
            self._refresh_file_badge()
            self._sync_option_states()

            self.save.configure(state="normal")
            self.copy_btn.configure(state="normal")
            self.render()

        def open_last_saved(self) -> None:
            if self.last_saved_path and self.last_saved_path.is_file():
                self.open_image(self.last_saved_path)

        def sort_by(self, column: str) -> None:
            if self.sort_col == column:
                self.sort_desc = not self.sort_desc
            else:
                self.sort_col = column
                self.sort_desc = False
            for key in ("name", "value", "status"):
                self.tree.heading(key, text=format_column_heading(key, self.sort_col, self.sort_desc, self.lang))
            self.render()

        def render(self) -> None:
            for item in self.tree.get_children():
                self.tree.delete(item)
            visible = filter_and_sort_fields(
                self.fields,
                only_risk=self.only_risk.get(),
                search_query=self.search_var.get(),
                sort_col=self.sort_col,
                sort_desc=self.sort_desc,
            )
            review_txt = t(self.lang, "status_review")
            tech_txt = t(self.lang, "status_tech")
            for field in visible:
                self.tree.insert(
                    "",
                    "end",
                    values=(field.name, field.value, review_txt if field.review else tech_txt),
                    tags=("review" if field.review else "none",),
                )
            self.summary.configure(
                text=build_summary_text(
                    self.fields,
                    has_file=self.path is not None,
                    error_message=self.last_error,
                    visible_count=len(visible),
                    lang=self.lang,
                )
            )

        def copy_selected(self, only_value: bool = False) -> None:
            selection = self.tree.selection()
            if not selection:
                return
            values = self.tree.item(selection[0], "values")
            if len(values) < 3:
                return
            text = str(values[1]) if only_value else f"[{values[2]}] {values[0]}: {values[1]}"
            self.clipboard_clear()
            self.clipboard_append(text)
            self.update_idletasks()
            self.status.configure(text=t(self.lang, "status_copied_val" if only_value else "status_copied_row"))

        def copy_report(self) -> None:
            if not self.path:
                return
            visible = filter_and_sort_fields(
                self.fields,
                only_risk=self.only_risk.get(),
                search_query=self.search_var.get(),
                sort_col=self.sort_col,
                sort_desc=self.sort_desc,
            )
            text = build_report_text(self.path.name, visible, lang=self.lang)
            self.clipboard_clear()
            self.clipboard_append(text)
            self.update_idletasks()
            self.status.configure(text=t(self.lang, "status_copied_report", count=len(visible)))

        def export(self) -> None:
            if not self.path:
                return
            ext = self.path.suffix.lower()
            if ext not in supported_extensions():
                ext = ".jpg"
            target = filedialog.asksaveasfilename(
                defaultextension=ext,
                initialdir=self.path.parent,
                initialfile=f"{self.path.stem}_temiz{ext}",
                filetypes=[
                    ("JPEG", "*.jpg *.jpeg"),
                    ("PNG", "*.png"),
                    ("WebP", "*.webp"),
                    ("AVIF", "*.avif"),
                    ("HEIC / HEIF", "*.heic *.heif"),
                ],
            )
            if target:
                self.export_to(target)

        def export_to(self, path: str | Path) -> bool:
            if not self.path:
                return False
            try:
                quality = int(self.quality_var.get())
                res = clean_image(
                    self.path,
                    path,
                    quality=quality,
                    lossless=self.lossless_var.get(),
                    keep_copyright=self.keep_copyright_var.get(),
                )
                self.last_clean_result = res
                self.last_saved_path = res.destination
                self.open_clean_btn.configure(state="normal")
                self.export_report_btn.configure(state="normal")
                self.status.configure(
                    text=t(
                        self.lang,
                        "status_saved",
                        name=truncate_filename(res.destination.name, 22),
                        before=format_bytes(res.before_bytes),
                        after=format_bytes(res.after_bytes),
                        remaining=res.after_review_count,
                    )
                )
                return True
            except MetadataError as exc:
                messagebox.showerror(t(self.lang, "err_save_title"), str(exc), parent=self)
                return False

        def export_single_report(self) -> None:
            if not self.last_clean_result:
                return
            stem = self.last_clean_result.source.stem
            target = filedialog.asksaveasfilename(
                defaultextension=".html",
                initialdir=self.last_clean_result.destination.parent,
                initialfile=f"{stem}_karsilastirma.html",
                filetypes=[("HTML", "*.html"), ("Markdown", "*.md")],
            )
            if not target:
                return
            try:
                out = export_comparison_report(self.last_clean_result, target, lang=self.lang)
                self.status.configure(text=t(self.lang, "status_report_exported", name=out.name))
            except (OSError, ValueError) as exc:
                messagebox.showerror(t(self.lang, "err_report_title"), str(exc), parent=self)

    return App


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    lang = "tr"
    initial_image: str | None = None
    idx = 0
    while idx < len(args):
        if args[idx] == "--lang" and idx + 1 < len(args):
            lang = normalize_lang(args[idx + 1])
            idx += 2
            continue
        if initial_image is None:
            initial_image = args[idx]
        idx += 1

    _enable_windows_dpi_awareness()
    try:
        app_cls = _create_app_class()
    except ModuleNotFoundError:
        print(
            "Hata: Tkinter yüklü değil. Linux için 'sudo apt install python3-tk' komutunu çalıştırın "
            "veya komut satırı kullanımı için 'python3 metadata.py inspect <foto.jpg>' kullanın.",
            file=sys.stderr,
        )
        return 2
    app = app_cls(initial_image=initial_image, lang=lang)
    app.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
