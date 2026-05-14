"""PDF text extraction using PyMuPDF (fitz) with pdfplumber fallback."""

def read_pdf(path: str) -> str:
    """Extract all text from a PDF file."""
    try:
        import fitz  # PyMuPDF
        doc = fitz.open(path)
        pages = [page.get_text() for page in doc]
        doc.close()
        return "\n".join(pages)
    except ImportError:
        pass

    try:
        import pdfplumber
        with pdfplumber.open(path) as pdf:
            return "\n".join(
                page.extract_text() or "" for page in pdf.pages
            )
    except ImportError:
        pass

    raise RuntimeError(
        "No PDF library found. Install PyMuPDF: pip install pymupdf"
    )
