"""PaylaşımFreni desktop GUI (Tkinter) for local JPEG metadata inspection and cleaning."""
from __future__ import annotations

from pathlib import Path
import sys

from metadata import (
    DEFAULT_JPEG_QUALITY,
    Field,
    MetadataError,
    clean_jpeg,
    create_thumbnail,
    format_bytes,
    inspect_jpeg,
)

_COLUMN_TITLES = {
    "name": "Metadata alanı",
    "value": "Değer",
    "status": "Durum",
}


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
) -> str:
    """Build status headline while preserving error state across filter changes."""
    if error_message:
        return "İnceleme başarısız"
    if not has_file:
        return "Henüz inceleme yapılmadı."
    review_n = sum(f.review for f in fields)
    tech_n = len(fields) - review_n
    if visible_count is not None and visible_count != len(fields):
        return (
            f"{visible_count}/{len(fields)} alan gösteriliyor  |  "
            f"{review_n} inceleme uyarısı  |  {tech_n} teknik bilgi"
        )
    return f"{len(fields)} alan  |  {review_n} inceleme uyarısı  |  {tech_n} teknik bilgi"


def build_report_text(file_name: str, fields: list[Field]) -> str:
    """Format inspected metadata fields as a readable plain-text summary."""
    lines = [f"PaylaşımFreni İnceleme Raporu — {file_name}"]
    for field in fields:
        status = "İncele" if field.review else "Teknik bilgi"
        lines.append(f"[{status}] {field.name}: {field.value}")
    return "\n".join(lines)


def format_column_heading(column: str, sort_col: str | None, sort_desc: bool) -> str:
    """Return column title with an active sort direction indicator."""
    title = _COLUMN_TITLES.get(column, column)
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

    class App(tk.Tk):
        def __init__(self, initial_image: str | Path | None = None):
            super().__init__()
            self.title("PaylaşımFreni — JPEG Gizlilik Kontrolü")
            self.geometry("1040x750")
            self.minsize(820, 600)

            self.path: Path | None = None
            self.last_saved_path: Path | None = None
            self.fields: list[Field] = []
            self.last_error: str | None = None
            self.sort_col: str | None = "status"
            self.sort_desc: bool = False
            self._thumb_photo: ImageTk.PhotoImage | None = None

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
            style.configure("TButton", font=("Segoe UI", 10), padding=(10, 5))
            style.configure(
                "Primary.TButton",
                font=("Segoe UI", 10, "bold"),
                background="#0f766e",
                foreground="#ffffff",
                padding=(14, 6),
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

            outer = ttk.Frame(self, padding=20)
            outer.pack(fill="both", expand=True)

            # Header
            header = ttk.Frame(outer)
            header.pack(fill="x", pady=(0, 12))
            title_col = ttk.Frame(header)
            title_col.pack(side="left", fill="x", expand=True)
            ttk.Label(title_col, text="PaylaşımFreni", font=("Segoe UI", 20, "bold")).pack(anchor="w")
            ttk.Label(
                title_col,
                text="Fotoğrafın görünmeyen bilgilerini paylaşmadan önce incele. • JPEG • %100 Yerel",
                style="Muted.TLabel",
            ).pack(anchor="w")

            controls_right = ttk.Frame(header)
            controls_right.pack(side="right", anchor="s")
            ttk.Button(controls_right, text="JPEG seç… (Ctrl+O)", command=self.choose).pack(side="left", padx=(0, 14))
            ttk.Label(controls_right, text="Kayıt kalitesi:").pack(side="left", padx=(0, 6))
            self.quality_var = tk.StringVar(value=str(DEFAULT_JPEG_QUALITY))
            ttk.Combobox(
                controls_right,
                textvariable=self.quality_var,
                values=("95", "90", "85"),
                state="readonly",
                width=5,
            ).pack(side="left")

            # Preview & file summary card
            card_border = tk.Frame(outer, bg=border_color, bd=1)
            card_border.pack(fill="x", pady=(0, 12))
            card = ttk.Frame(card_border, style="Card.TFrame", padding=12)
            card.pack(fill="x")

            self.thumb_box = tk.Label(
                card,
                text="Önizleme\nyok",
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

            self.filename = ttk.Label(
                info_col,
                text="Dosya seçilmedi",
                style="Card.TLabel",
                font=("Segoe UI", 12, "bold"),
            )
            self.filename.pack(anchor="w")

            self.file_meta = ttk.Label(
                info_col,
                text="İncelemek için bir JPEG fotoğrafı seçin (Ctrl+O).",
                style="CardMuted.TLabel",
            )
            self.file_meta.pack(anchor="w", pady=(2, 8))

            self.badge = tk.Label(
                info_col,
                text="Hazır — ağ erişimi yok, orijinal dosya korunur",
                bg="#e2e8f0",
                fg="#334155",
                font=("Segoe UI", 9, "bold"),
                padx=10,
                pady=4,
            )
            self.badge.pack(anchor="w")

            self.summary = ttk.Label(
                outer,
                text="Henüz inceleme yapılmadı.",
                font=("Segoe UI", 11, "bold"),
            )
            self.summary.pack(anchor="w", pady=(0, 8))

            # Filter & search toolbar
            toolbar = ttk.Frame(outer)
            toolbar.pack(fill="x")
            self.only_risk = tk.BooleanVar(value=False)
            ttk.Checkbutton(
                toolbar,
                text="Yalnızca inceleme gereken alanlar",
                variable=self.only_risk,
                command=self.render,
            ).pack(side="left")

            ttk.Label(toolbar, text="Ara:").pack(side="left", padx=(16, 4))
            self.search_var = tk.StringVar(value="")
            self.search_var.trace_add("write", lambda *_: self.render())
            self.search_entry = ttk.Entry(toolbar, textvariable=self.search_var, width=26)
            self.search_entry.pack(side="left")
            ttk.Button(toolbar, text="✕", width=3, command=self.clear_search).pack(side="left", padx=(4, 0))

            self.copy_btn = ttk.Button(
                toolbar,
                text="Raporu kopyala",
                command=self.copy_report,
                state="disabled",
            )
            self.copy_btn.pack(side="right")

            # Bottom disclaimer & footer packed before expanding table so they never clip.
            ttk.Label(
                outer,
                text=(
                    "Not: Temiz kopya yeniden kodlanır; kalite ve renklerde hafif farklar olabilir. "
                    "Fotoğrafın görsel içeriğindeki (yüz, plaka, tabela vb.) bilgiler gizlenmez."
                ),
                style="Muted.TLabel",
                wraplength=960,
            ).pack(side="bottom", anchor="w", pady=(8, 0))

            footer = ttk.Frame(outer)
            footer.pack(side="bottom", fill="x", pady=(6, 0))

            self.open_clean_btn = ttk.Button(
                footer,
                text="Temiz kopyayı aç",
                command=self.open_last_saved,
                state="disabled",
            )
            self.open_clean_btn.pack(side="right", padx=(8, 0))

            self.save = ttk.Button(
                footer,
                text="Temiz JPEG kopyası kaydet…",
                style="Primary.TButton",
                command=self.export,
                state="disabled",
            )
            self.save.pack(side="right", padx=(12, 0))

            self.status = ttk.Label(footer, text="Orijinal dosya korunur.")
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
            for key, width in (("name", 260), ("value", 500), ("status", 130)):
                self.tree.heading(
                    key,
                    text=format_column_heading(key, self.sort_col, self.sort_desc),
                    command=lambda c=key: self.sort_by(c),
                )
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
            self.row_menu.add_command(label="Değeri kopyala", command=lambda: self.copy_selected(only_value=True))
            self.row_menu.add_command(label="Satırı kopyala", command=lambda: self.copy_selected(only_value=False))
            self.tree.bind("<Button-3>", self._show_row_menu)
            self.tree.bind("<Control-c>", lambda _: self.copy_selected(only_value=False))
            self.tree.bind("<Control-C>", lambda _: self.copy_selected(only_value=False))

            self.bind("<Control-o>", lambda _: self.choose())
            self.bind("<Control-O>", lambda _: self.choose())
            self.bind("<Control-s>", lambda _: self.export())
            self.bind("<Control-S>", lambda _: self.export())
            self.bind("<Escape>", lambda _: self.clear_search())

            if initial_image:
                self.open_image(initial_image)

        def _set_badge(self, text: str, bg: str, fg: str) -> None:
            self.badge.configure(text=text, bg=bg, fg=fg)

        def _clear_thumbnail(self, placeholder: str = "Önizleme\nyok") -> None:
            self._thumb_photo = None
            self.thumb_box.configure(image="", text=placeholder, width=20, height=5)

        def _update_thumbnail(self, path: Path) -> None:
            try:
                thumb = create_thumbnail(path, max_size=(160, 100))
                try:
                    self._thumb_photo = ImageTk.PhotoImage(thumb)
                finally:
                    thumb.close()
                self.thumb_box.configure(image=self._thumb_photo, text="", width=160, height=100)
            except Exception:
                self._clear_thumbnail("Önizleme\naçılamadı")

        def _show_row_menu(self, event) -> None:
            row_id = self.tree.identify_row(event.y)
            if row_id:
                self.tree.selection_set(row_id)
                self.row_menu.tk_popup(event.x_root, event.y_root)

        def clear_search(self) -> None:
            if self.search_var.get():
                self.search_var.set("")

        def choose(self) -> None:
            path = filedialog.askopenfilename(
                filetypes=[("JPEG görüntü", "*.jpg *.jpeg"), ("Tüm dosyalar", "*.*")]
            )
            if path:
                self.open_image(path)

        def open_image(self, path: str | Path) -> None:
            self.path = None
            self.fields = []
            self.last_error = None
            self.last_saved_path = None
            self.save.configure(state="disabled")
            self.copy_btn.configure(state="disabled")
            self.open_clean_btn.configure(state="disabled")
            self.status.configure(text="Orijinal dosya korunur.")
            self._clear_thumbnail()
            try:
                self.fields = inspect_jpeg(path)
                self.path = Path(path)
            except MetadataError as exc:
                self.last_error = str(exc)
                self.filename.configure(text="Dosya okunamadı")
                self.file_meta.configure(text=str(exc))
                self._set_badge("✕ İnceleme başarısız", "#fee2e2", "#991b1b")
                self.render()
                messagebox.showerror("JPEG okunamadı", str(exc), parent=self)
                return

            self.filename.configure(text=truncate_filename(self.path.name))
            tech_map = {f.name: f.value for f in self.fields if not f.review}
            meta_parts = [
                tech_map.get("Çözünürlük", ""),
                tech_map.get("Renk modu", ""),
                tech_map.get("Dosya boyutu", ""),
            ]
            self.file_meta.configure(text=" • ".join(p for p in meta_parts if p))
            self._update_thumbnail(self.path)

            review_n = sum(f.review for f in self.fields)
            if review_n > 0:
                self._set_badge(
                    f"⚠ {review_n} inceleme uyarısı — paylaşmadan önce temizlemeniz önerilir",
                    "#fef3c7",
                    "#92400e",
                )
            else:
                self._set_badge(
                    "✓ Temiz — inceleme gerektiren metadata bulunmadı",
                    "#dcfce7",
                    "#166534",
                )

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
                self.tree.heading(key, text=format_column_heading(key, self.sort_col, self.sort_desc))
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
            for field in visible:
                self.tree.insert(
                    "",
                    "end",
                    values=(field.name, field.value, "İncele" if field.review else "Teknik bilgi"),
                    tags=("review" if field.review else "none",),
                )
            self.summary.configure(
                text=build_summary_text(
                    self.fields,
                    has_file=self.path is not None,
                    error_message=self.last_error,
                    visible_count=len(visible),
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
            self.status.configure(
                text="Seçili değer panoya kopyalandı." if only_value else "Seçili satır panoya kopyalandı."
            )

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
            text = build_report_text(self.path.name, visible)
            self.clipboard_clear()
            self.clipboard_append(text)
            self.update_idletasks()
            self.status.configure(text=f"{len(visible)} alan raporu panoya kopyalandı.")

        def export(self) -> None:
            if not self.path:
                return
            target = filedialog.asksaveasfilename(
                defaultextension=".jpg",
                initialdir=self.path.parent,
                initialfile=f"{self.path.stem}_temiz.jpg",
                filetypes=[("JPEG", "*.jpg *.jpeg")],
            )
            if target:
                self.export_to(target)

        def export_to(self, path: str | Path) -> bool:
            if not self.path:
                return False
            try:
                quality = int(self.quality_var.get())
                src_size = self.path.stat().st_size
                out_path = clean_jpeg(self.path, path, quality=quality)
                fields = inspect_jpeg(out_path)
                remaining = sum(f.review for f in fields)
                dst_size = out_path.stat().st_size
                self.last_saved_path = out_path
                self.open_clean_btn.configure(state="normal")
                self.status.configure(
                    text=(
                        f"Kaydedildi: {truncate_filename(out_path.name, 26)} "
                        f"({format_bytes(src_size)} → {format_bytes(dst_size)}) • "
                        f"Uyarı: {remaining}"
                    )
                )
                return True
            except MetadataError as exc:
                messagebox.showerror("Kopya oluşturulamadı", str(exc), parent=self)
                return False

    return App


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    initial_image = args[0] if args else None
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
    app = app_cls(initial_image=initial_image)
    app.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
