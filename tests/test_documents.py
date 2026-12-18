from pathlib import Path

from forgeai.documents import chunk_text, inspect_folder


def make_pdf(path: Path, lines: list[str]) -> None:
    """Write a minimal one-page text PDF (no external libraries)."""
    content = "BT /F1 12 Tf 72 720 Td " + " ".join(f"({l}) Tj 0 -16 Td" for l in lines) + " ET"
    objs = [
        "<< /Type /Catalog /Pages 2 0 R >>",
        "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>",
        f"<< /Length {len(content)} >>\nstream\n{content}\nendstream",
        "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out, offs = "%PDF-1.4\n", []
    for i, o in enumerate(objs, 1):
        offs.append(len(out))
        out += f"{i} 0 obj\n{o}\nendobj\n"
    xref = len(out)
    out += f"xref\n0 {len(objs)+1}\n0000000000 65535 f \n" + "".join(f"{o:010d} 00000 n \n" for o in offs)
    out += f"trailer\n<< /Size {len(objs)+1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n"
    path.write_bytes(out.encode("latin-1"))


def test_mixed_folder_inventory(tmp_path):
    make_pdf(tmp_path / "policy.pdf", ["Visitors must sign in at reception.", "Badges are returned on exit."] * 5)
    (tmp_path / "rates.csv").write_text("item;price\nwidget;4.50\ngadget;12.00\n")
    (tmp_path / "notes.txt").write_text("")
    (tmp_path / "image.png").write_bytes(b"\x89PNG")
    (tmp_path / ".DS_Store").write_bytes(b"x")
    (tmp_path / "sub").mkdir()
    (tmp_path / "sub" / "guide.md").write_text("# Guide\n\nStep one: open the valve slowly.")
    inv, texts = inspect_folder(tmp_path)
    st = {d.rel_path: d.status for d in inv.documents}
    assert st == {"policy.pdf": "ok", "rates.csv": "ok", "notes.txt": "empty", "image.png": "unsupported", "sub/guide.md": "ok"}
    pdf = next(d for d in inv.documents if d.rel_path == "policy.pdf")
    assert "sign in at reception" in texts[pdf.doc_id]
    csv_doc = next(d for d in inv.documents if d.rel_path == "rates.csv")
    assert csv_doc.columns == ["item", "price"] and csv_doc.row_count == 2  # ';' delimiter sniffed


def test_chunking_never_splits_table_rows():
    text = "\n".join(f"part: P{i} | price: {i}.00 | description: {'x' * 50}" for i in range(40))
    chunks = chunk_text("t", text, size=300, overlap=50, tabular=True)
    for c in chunks:
        for line in c.text.split("\n"):
            assert line.startswith("part: P") and line.endswith("x")
