"""Tenant-scoped extraction, chunking, embedding and retrieval."""
import hashlib
import io
import re
from uuid import uuid4
from fastapi import HTTPException
from pypdf import PdfReader
from docx import Document as DocxDocument
from sqlalchemy import text
from app.ai.providers import provider

MAX_UPLOAD_BYTES=12*1024*1024

def extract_text(filename:str,content_type:str,raw:bytes)->str:
    if len(raw)>MAX_UPLOAD_BYTES:
        raise HTTPException(413,"File exceeds 12 MiB limit")
    suffix=filename.lower().rsplit(".",1)[-1] if "." in filename else ""
    if suffix=="pdf" and content_type=="application/pdf":
        try:
            reader=PdfReader(io.BytesIO(raw),strict=True)
            if reader.is_encrypted:
                raise HTTPException(422,"Encrypted PDF is not supported")
            content="\n\n".join((p.extract_text() or "") for p in reader.pages[:500])
        except HTTPException: raise
        except Exception: raise HTTPException(422,"Unable to parse PDF")
    elif suffix=="docx" and content_type=="application/vnd.openxmlformats-officedocument.wordprocessingml.document":
        try: content="\n".join(p.text for p in DocxDocument(io.BytesIO(raw)).paragraphs)
        except Exception: raise HTTPException(422,"Unable to parse DOCX")
    elif suffix in ("txt","md") and content_type in ("text/plain","text/markdown"):
        try: content=raw.decode("utf-8-sig")
        except UnicodeDecodeError: raise HTTPException(422,"Text files must be UTF-8")
    else:
        raise HTTPException(415,"Supported formats: PDF, DOCX, TXT, Markdown")
    content=re.sub(r"\x00","",content).strip()
    if not content:
        raise HTTPException(422,"No extractable text. Scanned PDFs require OCR, not enabled in this release.")
    return content[:2_000_000]

def chunk_text(content:str,size:int=1200,overlap:int=180)->list[str]:
    normalized=re.sub(r"[ \t]+"," ",content).strip()
    chunks=[]; start=0
    while start<len(normalized):
        end=min(start+size,len(normalized))
        if end<len(normalized):
            boundary=normalized.rfind(" ",start+size//2,end)
            if boundary>start: end=boundary
        part=normalized[start:end].strip()
        if part: chunks.append(part)
        if end>=len(normalized): break
        start=max(end-overlap,start+1)
    return chunks

async def index_document(db,tenant:str,actor:str,title:str,filename:str,content_type:str,raw:bytes)->dict:
    content=extract_text(filename,content_type,raw)
    doc_id=str(uuid4())
    db.execute(text("INSERT INTO ai_documents(id,tenant_id,title,content,created_by) VALUES (:id,:tenant,:title,:content,:actor)"),
      {"id":doc_id,"tenant":tenant,"title":title,"content":content,"actor":actor})
    pieces=chunk_text(content)
    for index,piece in enumerate(pieces):
        vector=await provider.embed(piece)
        db.execute(text("""
          INSERT INTO ai_document_chunks(id,tenant_id,document_id,chunk_index,content,content_hash,embedding)
          VALUES (:id,:tenant,:doc,:idx,:content,:hash,CAST(:embedding AS vector))
        """),{"id":str(uuid4()),"tenant":tenant,"doc":doc_id,"idx":index,"content":piece,
              "hash":hashlib.sha256(piece.encode()).hexdigest(),
              "embedding":"["+",".join(str(float(v)) for v in vector)+"]"})
    return {"id":doc_id,"chunks":len(pieces),"characters":len(content)}

async def retrieve(db,tenant:str,question:str,limit:int=6)->list[dict]:
    vector=await provider.embed(question)
    encoded="["+",".join(str(float(v)) for v in vector)+"]"
    rows=db.execute(text("""
      SELECT c.id,c.document_id,d.title,c.chunk_index,c.content,
             1-(c.embedding <=> CAST(:embedding AS vector)) AS similarity
      FROM ai_document_chunks c
      JOIN ai_documents d ON d.id=c.document_id AND d.tenant_id=c.tenant_id
      WHERE c.tenant_id=:tenant AND c.embedding IS NOT NULL
      ORDER BY c.embedding <=> CAST(:embedding AS vector) LIMIT :limit
    """),{"embedding":encoded,"tenant":tenant,"limit":limit}).mappings().all()
    return [dict(row) for row in rows]
