from __future__ import annotations

from pathlib import Path

import pytest
from docx import Document

from src.ui.cv_upload import extraire_cv


def _pdf_minimal(texte: str) -> bytes:
    """PDF 1.4 minimal avec une page et un texte Helvetica ASCII."""
    flux = f"BT /F1 12 Tf 72 720 Td ({texte}) Tj ET".encode("latin-1")
    objets = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        (
            b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            b"/Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>"
        ),
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        b"<< /Length " + str(len(flux)).encode() + b" >>\nstream\n" + flux + b"\nendstream",
    ]
    sortie = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for numero, objet in enumerate(objets, start=1):
        offsets.append(len(sortie))
        sortie += f"{numero} 0 obj\n".encode() + objet + b"\nendobj\n"
    debut_xref = len(sortie)
    sortie += f"xref\n0 {len(objets) + 1}\n".encode()
    sortie += b"0000000000 65535 f \n"
    for offset in offsets[1:]:
        sortie += f"{offset:010d} 00000 n \n".encode()
    sortie += (
        f"trailer\n<< /Size {len(objets) + 1} /Root 1 0 R >>\n"
        f"startxref\n{debut_xref}\n%%EOF\n"
    ).encode()
    return bytes(sortie)


def test_extraction_txt_utf8(tmp_path: Path) -> None:
    fichier = tmp_path / "cv.txt"
    fichier.write_text(
        "Prénom Nom\nData analyst Python SQL machine learning et visualisation",
        encoding="utf-8",
    )
    markdown = extraire_cv(fichier)
    assert "Data analyst Python SQL" in markdown
    assert "## CV" in markdown


def test_extraction_md_latin1(tmp_path: Path) -> None:
    fichier = tmp_path / "cv.md"
    fichier.write_bytes(
        "# CV\n\n## Expériences\n\nAnalyse de données Python SQL\n".encode("latin-1")
    )
    markdown = extraire_cv(fichier)
    assert "Expériences" in markdown
    assert "Analyse de données Python SQL" in markdown
    # Déjà structuré en sections : conservé tel quel (hors fins de ligne).
    assert markdown.lstrip().startswith("# CV")


def test_extraction_docx(tmp_path: Path) -> None:
    fichier = tmp_path / "cv.docx"
    document = Document()
    document.add_heading("Curriculum Vitae", level=1)
    document.add_paragraph("Étudiant ingénieur en data et intelligence artificielle")
    document.add_paragraph("Compétences : Python, SQL, machine learning, Docker")
    document.save(str(fichier))
    markdown = extraire_cv(fichier)
    assert "Étudiant ingénieur en data" in markdown
    assert "Python, SQL" in markdown
    assert "## CV" in markdown


def test_extraction_pdf_minimal(tmp_path: Path) -> None:
    fichier = tmp_path / "cv.pdf"
    fichier.write_bytes(
        _pdf_minimal("Data Engineer Python SQL Machine Learning Docker Kubernetes")
    )
    markdown = extraire_cv(fichier)
    assert "Data Engineer Python SQL" in markdown


def test_refus_cv_vide_ou_trop_court(tmp_path: Path) -> None:
    vide = tmp_path / "vide.txt"
    vide.write_text(" \n\t ", encoding="utf-8")
    with pytest.raises(ValueError):
        extraire_cv(vide)

    court = tmp_path / "court.md"
    court.write_text("Trop court", encoding="utf-8")
    with pytest.raises(ValueError):
        extraire_cv(court)

    docx_vide = tmp_path / "vide.docx"
    Document().save(str(docx_vide))
    with pytest.raises(ValueError):
        extraire_cv(docx_vide)


def test_refus_extension_non_geree(tmp_path: Path) -> None:
    fichier = tmp_path / "cv.rtf"
    fichier.write_text(
        "Assez de texte pour dépasser le seuil minimal de vingt caractères.",
        encoding="utf-8",
    )
    with pytest.raises(ValueError):
        extraire_cv(fichier)
