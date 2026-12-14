"""Bounded text extraction. Never execute macros, formulas, links or embedded objects."""
from io import BytesIO
from pathlib import PurePath
import zipfile

MAX_BYTES=4*1024*1024
MAX_CHUNKS=160
CHUNK=1600
SUPPORTED={".pdf",".docx",".md",".txt",".xlsx",".pptx"}

def office_guard(data):
    with zipfile.ZipFile(BytesIO(data)) as z:
        entries=z.infolist()
        if len(entries)>2000 or sum(i.file_size for i in entries)>24*1024*1024:
            raise ValueError("Office archive exceeds expansion limits")
        for i in entries:
            name=i.filename.lower()
            if i.flag_bits & 1 or "vbaproject" in name or "/embeddings/" in name:
                raise ValueError("Encrypted or active Office content unsupported")
            if name.endswith((".xml",".rels")):
                raw=z.read(i)
                if b"<!doctype" in raw.lower() or b"<!entity" in raw.lower():
                    raise ValueError("XML declarations with entities are forbidden")

def extract(name,data):
    if not isinstance(name,str) or len(name)>200 or "/" in name or "\\" in name or not data or len(data)>MAX_BYTES:
        raise ValueError("Invalid name or file exceeds 4 MiB")
    ext=PurePath(name).suffix.lower()
    if ext not in SUPPORTED:
        raise ValueError("Unsupported format")
    result=[]
    def add(locator,text):
        text=text.strip()
        if not text: return
        for offset in range(0,len(text),CHUNK):
            part=text[offset:offset+CHUNK].strip()
            if part:
                result.append({"locator":locator+(f" · Teil {offset//CHUNK+1}" if len(text)>CHUNK else ""),"text":part})
                if len(result)>MAX_CHUNKS: raise ValueError("Too many text chunks; split document")
    if ext in {".txt",".md"}:
        lines=data.decode("utf-8-sig").splitlines()
        for i in range(0,len(lines),20):
            add(f"Zeilen {i+1}–{min(i+20,len(lines))}","\n".join(lines[i:i+20]))
    elif ext==".pdf":
        from pypdf import PdfReader
        pdf=PdfReader(BytesIO(data))
        if pdf.is_encrypted or len(pdf.pages)>200: raise ValueError("Encrypted PDF or too many pages")
        for i,page in enumerate(pdf.pages,1):
            add(f"Seite {i}",page.extract_text() or "")
    else:
        office_guard(data)
        if ext==".docx":
            from docx import Document
            doc=Document(BytesIO(data))
            for i,p in enumerate(doc.paragraphs,1): add(f"Absatz {i}",p.text)
            for i,table in enumerate(doc.tables,1):
                for j,row in enumerate(table.rows,1):
                    add(f"Tabelle {i}, Zeile {j}"," | ".join(c.text for c in row.cells))
        elif ext==".xlsx":
            from openpyxl import load_workbook
            from openpyxl.utils import get_column_letter
            wb=load_workbook(BytesIO(data),read_only=True,data_only=True,keep_links=False)
            try:
                if len(wb.worksheets)>30: raise ValueError("Too many worksheets")
                for ws in wb.worksheets:
                    if (ws.max_row or 0)>5000 or (ws.max_column or 0)>100: raise ValueError("Worksheet exceeds limits")
                    # Do not silently crop an incorrect worksheet dimension.
                    ws.reset_dimensions()
                    for r,row in enumerate(ws.iter_rows(values_only=True),1):
                        if r>5000 or len(row)>100: raise ValueError("Worksheet exceeds limits")
                        values=[f"{get_column_letter(c)}{r}: {v}" for c,v in enumerate(row,1) if v is not None]
                        if values:
                            add(f"Blatt {ws.title} · A{r}:{get_column_letter(len(row))}{r}"," | ".join(values))
            finally: wb.close()
        else:
            from pptx import Presentation
            from pptx.enum.shapes import MSO_SHAPE_TYPE
            prs=Presentation(BytesIO(data))
            if len(prs.slides)>200: raise ValueError("Too many slides")
            def shape_text(shapes,depth=0):
                if depth>8: raise ValueError("Nested shapes exceed limits")
                for shape in shapes:
                    if shape.shape_type==MSO_SHAPE_TYPE.GROUP:
                        yield from shape_text(shape.shapes,depth+1)
                    if shape.has_text_frame: yield shape.text
                    if shape.has_table:
                        for row in shape.table.rows: yield " | ".join(c.text for c in row.cells)
            for i,slide in enumerate(prs.slides,1):
                add(f"Folie {i}","\n".join(shape_text(slide.shapes)))
                if slide.has_notes_slide and slide.notes_slide.notes_text_frame:
                    add(f"Folie {i} · Notizen",slide.notes_slide.notes_text_frame.text)
    if not result: raise ValueError("No extractable text; OCR is not supported")
    return result
