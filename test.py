import sys
import os
import io
import pdfplumber

path = r"C:\Users\Santi\Desktop\mcp_upload_rag\.venv\pdf\knowledgeCenter.pdf"

print(f"exists: {os.path.exists(path)}")
print(f"isfile: {os.path.isfile(path)}")

try:
    with open(path, "rb") as f:
        pdf_bytes = f.read()
    print(f"bytes leídos: {len(pdf_bytes)}")
except Exception as e:
    print(f"ERROR en open(): {type(e).__name__}: {e}")
    sys.exit(1)

try:
    with pdfplumber.open(io.BytesIO(pdf_bytes)) as pdf:
        print(f"páginas: {len(pdf.pages)}")
        for i, page in enumerate(pdf.pages):
            text = page.extract_text()
            print(f"página {i+1}: {len(text or '')} chars")
except Exception as e:
    print(f"ERROR en pdfplumber: {type(e).__name__}: {e}")
    import traceback
    traceback.print_exc()