"""Before/After Markdown and self-contained HTML comparison reports."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from html import escape
from pathlib import Path
from typing import TYPE_CHECKING

from i18n import normalize_lang, t

if TYPE_CHECKING:
    from metadata import Field


@dataclass(frozen=True)
class CleanResult:
    """Structured result for a single image cleaning operation."""

    source: Path
    destination: Path
    image_format: str
    before_bytes: int
    after_bytes: int
    quality: int
    lossless: bool
    keep_copyright: bool
    before_fields: tuple[Field, ...]
    after_fields: tuple[Field, ...]

    @property
    def before_review_count(self) -> int:
        return sum(1 for f in self.before_fields if f.review)

    @property
    def after_review_count(self) -> int:
        return sum(1 for f in self.after_fields if f.review)

    @property
    def removed_fields(self) -> list[Field]:
        after_review_keys = {(f.name, f.value) for f in self.after_fields if f.review}
        return [f for f in self.before_fields if f.review and (f.name, f.value) not in after_review_keys]

    @property
    def remaining_review_fields(self) -> list[Field]:
        return [f for f in self.after_fields if f.review]


@dataclass(frozen=True)
class BatchItemResult:
    """Outcome for a single file processed during batch cleaning."""

    source: Path
    destination: Path | None
    ok: bool
    result: CleanResult | None = None
    error: str | None = None


@dataclass(frozen=True)
class BatchResult:
    """Aggregated summary of a folder/batch cleaning run."""

    source_dir: Path
    dest_dir: Path
    recursive: bool
    quality: int
    lossless: bool
    keep_copyright: bool
    items: tuple[BatchItemResult, ...]

    @property
    def cleaned_count(self) -> int:
        return sum(1 for item in self.items if item.ok)

    @property
    def failed_count(self) -> int:
        return sum(1 for item in self.items if not item.ok)

    @property
    def total_before_bytes(self) -> int:
        return sum(item.result.before_bytes for item in self.items if item.result)

    @property
    def total_after_bytes(self) -> int:
        return sum(item.result.after_bytes for item in self.items if item.result)

    @property
    def total_removed_fields(self) -> int:
        return sum(len(item.result.removed_fields) for item in self.items if item.result)


def _fmt_bytes(size: int) -> str:
    if size < 1024:
        return f"{size} B"
    if size < 1024 * 1024:
        return f"{size / 1024:.1f} KiB"
    return f"{size / (1024 * 1024):.2f} MiB"


def _fmt_delta(before: int, after: int) -> str:
    diff = after - before
    pct = (diff / before * 100.0) if before > 0 else 0.0
    sign = "+" if diff > 0 else ""
    return f"{sign}{_fmt_bytes(diff) if diff >= 0 else '-' + _fmt_bytes(-diff)} ({sign}{pct:.1f}%)"


def _mode_label(lossless: bool, quality: int, lang: str) -> str:
    if lossless:
        return t(lang, "rep_mode_lossless")
    return t(lang, "rep_mode_reencode", quality=quality)


def generate_single_markdown(result: CleanResult, lang: str = "tr") -> str:
    lang = normalize_lang(lang)
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    removed = result.removed_fields
    kept = result.remaining_review_fields
    lines = [
        f"# {t(lang, 'rep_title_single')}",
        "",
        f"- **{t(lang, 'rep_generated')}:** {now}",
        f"- **{t(lang, 'rep_mode')}:** {_mode_label(result.lossless, result.quality, lang)}",
        f"- **Copyright:** {t(lang, 'rep_copyright_kept' if result.keep_copyright else 'rep_copyright_removed')}",
        "",
        f"## {t(lang, 'rep_summary_heading')}",
        "",
        "| Alan | Değer |" if lang == "tr" else "| Metric | Value |",
        "| --- | --- |",
        f"| {t(lang, 'rep_source')} | `{result.source.name}` |",
        f"| {t(lang, 'rep_destination')} | `{result.destination.name}` |",
        f"| {t(lang, 'rep_format')} | `{result.image_format}` |",
        f"| {t(lang, 'rep_size_before')} | {_fmt_bytes(result.before_bytes)} |",
        f"| {t(lang, 'rep_size_after')} | {_fmt_bytes(result.after_bytes)} |",
        f"| {t(lang, 'rep_size_delta')} | {_fmt_delta(result.before_bytes, result.after_bytes)} |",
        f"| {t(lang, 'rep_warnings_before')} | {result.before_review_count} |",
        f"| {t(lang, 'rep_warnings_after')} | {result.after_review_count} |",
        "",
        f"## {t(lang, 'rep_removed_heading')} ({len(removed)})",
        "",
    ]
    if removed:
        lines.append("| Alan | Değer |" if lang == "tr" else "| Field | Value |")
        lines.append("| --- | --- |")
        for field in removed:
            safe_val = field.value.replace("|", "\\|").replace("\n", " ")
            lines.append(f"| `{field.name}` | {safe_val} |")
    else:
        lines.append(f"*{t(lang, 'rep_none')}*")

    if kept:
        lines.extend([
            "",
            f"## {t(lang, 'rep_kept_heading')} ({len(kept)})",
            "",
            "| Alan | Değer |" if lang == "tr" else "| Field | Value |",
            "| --- | --- |",
        ])
        for field in kept:
            safe_val = field.value.replace("|", "\\|").replace("\n", " ")
            lines.append(f"| `{field.name}` | {safe_val} |")

    return "\n".join(lines) + "\n"


def generate_single_html(result: CleanResult, lang: str = "tr") -> str:
    lang = normalize_lang(lang)
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    removed = result.removed_fields
    kept = result.remaining_review_fields

    removed_rows = "".join(
        f"<tr><td><code>{escape(f.name)}</code></td><td>{escape(f.value)}</td></tr>"
        for f in removed
    ) or f"<tr><td colspan='2' class='muted'>{escape(t(lang, 'rep_none'))}</td></tr>"

    kept_section = ""
    if kept:
        kept_rows = "".join(
            f"<tr><td><code>{escape(f.name)}</code></td><td>{escape(f.value)}</td></tr>"
            for f in kept
        )
        kept_section = (
            f"<h2>{escape(t(lang, 'rep_kept_heading'))} ({len(kept)})</h2>"
            f"<table><thead><tr><th>{escape(t(lang, 'col_name'))}</th>"
            f"<th>{escape(t(lang, 'col_value'))}</th></tr></thead><tbody>{kept_rows}</tbody></table>"
        )

    return _wrap_html(
        title=t(lang, "rep_title_single"),
        lang=lang,
        body=f"""
        <h1>{escape(t(lang, 'rep_title_single'))}</h1>
        <p class="meta">{escape(t(lang, 'rep_generated'))}: <strong>{escape(now)}</strong> &bull;
        {escape(t(lang, 'rep_mode'))}: <strong>{escape(_mode_label(result.lossless, result.quality, lang))}</strong> &bull;
        <strong>{escape(t(lang, 'rep_copyright_kept' if result.keep_copyright else 'rep_copyright_removed'))}</strong></p>
        <div class="cards">
          <div class="card"><div class="k">{escape(t(lang, 'rep_size_before'))}</div><div class="v">{escape(_fmt_bytes(result.before_bytes))}</div></div>
          <div class="card"><div class="k">{escape(t(lang, 'rep_size_after'))}</div><div class="v">{escape(_fmt_bytes(result.after_bytes))}</div></div>
          <div class="card"><div class="k">{escape(t(lang, 'rep_warnings_before'))}</div><div class="v warn">{result.before_review_count}</div></div>
          <div class="card"><div class="k">{escape(t(lang, 'rep_warnings_after'))}</div><div class="v ok">{result.after_review_count}</div></div>
        </div>
        <h2>{escape(t(lang, 'rep_summary_heading'))}</h2>
        <table>
          <tbody>
            <tr><th>{escape(t(lang, 'rep_source'))}</th><td><code>{escape(str(result.source.name))}</code></td></tr>
            <tr><th>{escape(t(lang, 'rep_destination'))}</th><td><code>{escape(str(result.destination.name))}</code></td></tr>
            <tr><th>{escape(t(lang, 'rep_format'))}</th><td><code>{escape(result.image_format)}</code></td></tr>
            <tr><th>{escape(t(lang, 'rep_size_delta'))}</th><td>{escape(_fmt_delta(result.before_bytes, result.after_bytes))}</td></tr>
          </tbody>
        </table>
        <h2>{escape(t(lang, 'rep_removed_heading'))} ({len(removed)})</h2>
        <table>
          <thead><tr><th>{escape(t(lang, 'col_name'))}</th><th>{escape(t(lang, 'col_value'))}</th></tr></thead>
          <tbody>{removed_rows}</tbody>
        </table>
        {kept_section}
        """,
    )


def generate_batch_markdown(batch: BatchResult, lang: str = "tr") -> str:
    lang = normalize_lang(lang)
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    lines = [
        f"# {t(lang, 'rep_title_batch')}",
        "",
        f"- **{t(lang, 'rep_generated')}:** {now}",
        f"- **{t(lang, 'rep_mode')}:** {_mode_label(batch.lossless, batch.quality, lang)}",
        f"- **{t(lang, 'rep_source')}:** `{batch.source_dir}`",
        f"- **{t(lang, 'rep_destination')}:** `{batch.dest_dir}`",
        "",
        f"## {t(lang, 'rep_summary_heading')}",
        "",
        f"- **{t(lang, 'rep_files_processed')}:** {len(batch.items)}",
        f"- **{t(lang, 'rep_files_cleaned')}:** {batch.cleaned_count}",
        f"- **{t(lang, 'rep_files_failed')}:** {batch.failed_count}",
        f"- **{t(lang, 'rep_total_before')}:** {_fmt_bytes(batch.total_before_bytes)}",
        f"- **{t(lang, 'rep_total_after')}:** {_fmt_bytes(batch.total_after_bytes)}",
        f"- **{t(lang, 'rep_total_removed')}:** {batch.total_removed_fields}",
        "",
        f"## {t(lang, 'rep_details_heading')}",
        "",
        f"| {t(lang, 'batch_col_file')} | {t(lang, 'batch_col_status')} | {t(lang, 'batch_col_size')} | {t(lang, 'batch_col_removed')} |",
        "| --- | --- | --- | --- |",
    ]
    for item in batch.items:
        rel = item.source.name
        if item.ok and item.result:
            size_col = f"{_fmt_bytes(item.result.before_bytes)} → {_fmt_bytes(item.result.after_bytes)}"
            rem_col = f"-{len(item.result.removed_fields)} / {item.result.after_review_count}"
            lines.append(f"| `{rel}` | {t(lang, 'batch_status_cleaned')} | {size_col} | {rem_col} |")
        else:
            err = (item.error or "").replace("|", "\\|")
            lines.append(f"| `{rel}` | {t(lang, 'batch_status_error')} | — | {err} |")
    return "\n".join(lines) + "\n"


def generate_batch_html(batch: BatchResult, lang: str = "tr") -> str:
    lang = normalize_lang(lang)
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    rows = []
    for item in batch.items:
        if item.ok and item.result:
            size_col = f"{_fmt_bytes(item.result.before_bytes)} &rarr; {_fmt_bytes(item.result.after_bytes)}"
            rem_col = f"-{len(item.result.removed_fields)} / {item.result.after_review_count}"
            rows.append(
                f"<tr><td><code>{escape(item.source.name)}</code></td>"
                f"<td class='ok'>{escape(t(lang, 'batch_status_cleaned'))}</td>"
                f"<td>{size_col}</td><td>{escape(rem_col)}</td></tr>"
            )
        else:
            rows.append(
                f"<tr><td><code>{escape(item.source.name)}</code></td>"
                f"<td class='err'>{escape(t(lang, 'batch_status_error'))}</td>"
                f"<td>—</td><td>{escape(item.error or '')}</td></tr>"
            )

    return _wrap_html(
        title=t(lang, "rep_title_batch"),
        lang=lang,
        body=f"""
        <h1>{escape(t(lang, 'rep_title_batch'))}</h1>
        <p class="meta">{escape(t(lang, 'rep_generated'))}: <strong>{escape(now)}</strong> &bull;
        {escape(t(lang, 'rep_mode'))}: <strong>{escape(_mode_label(batch.lossless, batch.quality, lang))}</strong></p>
        <div class="cards">
          <div class="card"><div class="k">{escape(t(lang, 'rep_files_cleaned'))}</div><div class="v ok">{batch.cleaned_count} / {len(batch.items)}</div></div>
          <div class="card"><div class="k">{escape(t(lang, 'rep_files_failed'))}</div><div class="v err">{batch.failed_count}</div></div>
          <div class="card"><div class="k">{escape(t(lang, 'rep_total_before'))}</div><div class="v">{escape(_fmt_bytes(batch.total_before_bytes))}</div></div>
          <div class="card"><div class="k">{escape(t(lang, 'rep_total_after'))}</div><div class="v">{escape(_fmt_bytes(batch.total_after_bytes))}</div></div>
        </div>
        <h2>{escape(t(lang, 'rep_details_heading'))}</h2>
        <table>
          <thead><tr>
            <th>{escape(t(lang, 'batch_col_file'))}</th>
            <th>{escape(t(lang, 'batch_col_status'))}</th>
            <th>{escape(t(lang, 'batch_col_size'))}</th>
            <th>{escape(t(lang, 'batch_col_removed'))}</th>
          </tr></thead>
          <tbody>{''.join(rows)}</tbody>
        </table>
        """,
    )


def export_comparison_report(
    data: CleanResult | BatchResult,
    destination: str | Path,
    lang: str = "tr",
) -> Path:
    """Write a Before/After Markdown (.md) or HTML (.html/.htm) report to disk."""
    dest = Path(destination)
    suffix = dest.suffix.lower()
    if suffix not in (".md", ".html", ".htm"):
        raise ValueError("Rapor uzantısı .md veya .html olmalıdır.")
    if isinstance(data, CleanResult):
        content = (
            generate_single_markdown(data, lang=lang)
            if suffix == ".md"
            else generate_single_html(data, lang=lang)
        )
    else:
        content = (
            generate_batch_markdown(data, lang=lang)
            if suffix == ".md"
            else generate_batch_html(data, lang=lang)
        )
    dest.write_text(content, encoding="utf-8")
    return dest


def _wrap_html(*, title: str, lang: str, body: str) -> str:
    return f"""<!DOCTYPE html>
<html lang="{escape(lang)}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{escape(title)}</title>
<style>
  body {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; margin: 2rem auto; max-width: 960px; padding: 0 1.25rem; color: #0f172a; background: #f8fafc; line-height: 1.5; }}
  h1 {{ font-size: 1.6rem; margin-bottom: 0.25rem; }}
  h2 {{ font-size: 1.15rem; margin-top: 1.75rem; border-bottom: 1px solid #cbd5e1; padding-bottom: 0.3rem; }}
  .meta {{ color: #475569; font-size: 0.92rem; margin-top: 0; }}
  .cards {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(180px, 1fr)); gap: 0.75rem; margin: 1.25rem 0; }}
  .card {{ background: #ffffff; border: 1px solid #e2e8f0; border-radius: 8px; padding: 0.85rem 1rem; }}
  .card .k {{ font-size: 0.82rem; color: #64748b; }}
  .card .v {{ font-size: 1.35rem; font-weight: 700; margin-top: 0.2rem; }}
  table {{ width: 100%; border-collapse: collapse; background: #ffffff; border: 1px solid #e2e8f0; border-radius: 8px; overflow: hidden; margin-top: 0.6rem; }}
  th, td {{ text-align: left; padding: 0.55rem 0.75rem; border-bottom: 1px solid #e2e8f0; font-size: 0.92rem; vertical-align: top; }}
  th {{ background: #f1f5f9; font-weight: 600; }}
  code {{ background: #f1f5f9; padding: 0.1rem 0.35rem; border-radius: 4px; font-size: 0.88em; }}
  .warn {{ color: #b45309; }}
  .ok {{ color: #15803d; font-weight: 600; }}
  .err {{ color: #b91c1c; font-weight: 600; }}
  .muted {{ color: #64748b; font-style: italic; }}
</style>
</head>
<body>
{body}
</body>
</html>
"""
