import tempfile
import unittest
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile
from app.documents import extract
from app.vector_index import Embedder
from app.settings import Settings
from app.store import Store,Conflict
from app.worker import tick
from app import knowledge as k

def saved(doc):
    b=BytesIO();doc.save(b);return b.getvalue()

class FakeIndex:
    identity="test-index"
    def __init__(self): self.entries=[]
    def add(self,did,chunks): self.entries.extend((did,c["id"]) for c in chunks)
    def query(self,text,doc_ids,limit): return [(cid,0.9) for _,cid in self.entries][:limit]  # intentionally ignores filter

class DocumentTest(unittest.TestCase):
    def test_xlsx_coordinates_and_cached_values(self):
        from openpyxl import Workbook
        wb=Workbook();ws=wb.active;ws.title="Vertrieb";ws.append(["Umsatz",123]);ws["C1"]="=1+2"
        rows=extract("report.xlsx",saved(wb))
        self.assertIn("Blatt Vertrieb · A1:",rows[0]["locator"])
        self.assertIn("B1: 123",rows[0]["text"])
        self.assertNotIn("=1+2",rows[0]["text"])
    def test_pptx_slides_tables_notes(self):
        from pptx import Presentation
        from pptx.util import Inches
        p=Presentation();slide=p.slides.add_slide(p.slide_layouts[6])
        slide.shapes.add_textbox(Inches(1),Inches(1),Inches(3),Inches(1)).text="Strategie 2027"
        t=slide.shapes.add_table(1,2,Inches(1),Inches(3),Inches(3),Inches(1)).table
        t.cell(0,0).text="KPI";t.cell(0,1).text="42"
        slide.notes_slide.notes_text_frame.text="Synthetic note"
        rows=extract("strategy.pptx",saved(p))
        self.assertEqual(rows[0]["locator"],"Folie 1")
        self.assertIn("KPI | 42",rows[0]["text"])
        self.assertIn("Synthetic note",rows[1]["text"])
    def test_docx(self):
        from docx import Document
        d=Document();d.add_paragraph("Synthetic evidence")
        t=d.add_table(rows=1,cols=1);t.cell(0,0).text="42"
        r=extract("test.docx",saved(d))
        self.assertEqual([x["locator"] for x in r],["Absatz 1","Tabelle 1, Zeile 1"])
    def test_pdf_page(self):
        from pypdf import PdfWriter
        from pypdf.generic import DictionaryObject,NameObject,DecodedStreamObject
        w=PdfWriter();page=w.add_blank_page(300,300)
        font=DictionaryObject({NameObject("/Type"):NameObject("/Font"),NameObject("/Subtype"):NameObject("/Type1"),NameObject("/BaseFont"):NameObject("/Helvetica")})
        page[NameObject("/Resources")]=DictionaryObject({NameObject("/Font"):DictionaryObject({NameObject("/F1"):w._add_object(font)})})
        stream=DecodedStreamObject();stream.set_data(b"BT /F1 12 Tf 10 100 Td (Synthetic PDF) Tj ET")
        page[NameObject("/Contents")]=w._add_object(stream)
        b=BytesIO();w.write(b)
        r=extract("test.pdf",b.getvalue())
        self.assertEqual(r[0]["locator"],"Seite 1");self.assertIn("Synthetic PDF",r[0]["text"])
    def test_text_formats_and_rejection(self):
        for ext in ("txt","md"):
            self.assertEqual(extract("a."+ext,b"Example")[0]["locator"],"Zeilen 1–1")
        for name,data in (("x.xlsm",b"x"),("../x.txt",b"x"),("x.txt",b"x"*(4*1024*1024+1))):
            with self.assertRaises(ValueError): extract(name,data)
        b=BytesIO()
        with ZipFile(b,"w") as z: z.writestr("xl/vbaProject.bin",b"x")
        with self.assertRaises(ValueError): extract("x.xlsx",b.getvalue())
    def test_lexical_vectors(self):
        e=Embedder();e.mode="lexical"
        v=e.vectors(["Umsatz Vertrieb","Umsatz Vertrieb","Fahrrad"])
        self.assertEqual(v[0],v[1]);self.assertNotEqual(v[0],v[2]);self.assertEqual(len(v[0]),384)

class KnowledgeTest(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.s=Settings(str(Path(self.tmp.name)/"test.db"),"mock","deterministic-demo","","","test-token-not-a-real-secret")
        self.store=Store(self.s.db);self.store.init();k.init(self.store)
        j=self.store.create("Test","Synthetic",self.s)
        for _ in range(6): tick(self.store,self.s)
        d=self.store.detail(j["id"]);self.store.review(d["id"],d["digest"],"approve","Reviewed")
        self.agent=self.store.agents()[0]["id"]
        self.index=FakeIndex();c=k.create_collection(self.store,"Test")
        self.a=k.ingest(self.store,self.index,c["id"],"a.txt",b"Umsatz 123","SYNTHETIC")
        self.b=k.ingest(self.store,self.index,c["id"],"b.md",b"Unrelated source","SYNTHETIC")
    def tearDown(self): self.tmp.cleanup()
    def test_denied_default_and_recheck_index_hits(self):
        with self.assertRaises(Conflict): k.search(self.store,self.index,self.agent,[self.a["id"]],"Umsatz")
        k.grant(self.store,self.agent,self.a["id"],True)
        rows=k.search(self.store,self.index,self.agent,[self.a["id"]],"Umsatz")
        self.assertEqual(len(rows),1);self.assertEqual(rows[0]["source"],"S1")
        self.assertEqual(rows[0]["document_id"],self.a["id"])
    def job(self):
        k.grant(self.store,self.agent,self.a["id"],True)
        docs=[self.a["id"]];sources=k.search(self.store,self.index,self.agent,docs,"Umsatz")
        return self.store.create("RAG","Umsatz",self.s,agent_id=self.agent,knowledge_context={"document_ids":docs,"sources":sources,"embedding":self.index.identity})
    def test_snapshot_and_demo_citation(self):
        j=self.job();self.assertTrue(tick(self.store,self.s))
        d=self.store.detail(j["id"])
        self.assertEqual(d["status"],"review")
        self.assertIn("[S1]",d["phases"][0]["output"]["content"])
        self.assertEqual(d["knowledge_context"]["sources"][0]["text"],"Umsatz 123")
    def test_revocation_before_execution(self):
        j=self.job();k.grant(self.store,self.agent,self.a["id"],False)
        self.assertFalse(tick(self.store,self.s))
        self.assertEqual(self.store.detail(j["id"])["status"],"blocked")
    def test_embedding_mismatch(self):
        k.grant(self.store,self.agent,self.a["id"],True);self.index.identity="changed"
        with self.assertRaises(Conflict): k.search(self.store,self.index,self.agent,[self.a["id"]],"Umsatz")
