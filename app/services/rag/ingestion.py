import os
import uuid
from pathlib import Path
from typing import List, Optional, Tuple

import chromadb
from langchain_core.documents import Document
from langchain_google_genai import GoogleGenerativeAIEmbeddings
from langchain_text_splitters import RecursiveCharacterTextSplitter
from pypdf import PdfReader

from app.core.config import get_settings
from app.core.exceptions import ResumeParsingError, UpstreamServiceError
from app.core.logger import get_logger
from app.models.candidate import CandidateMetadata

logger = get_logger("app.services.rag.ingestion")

COLLECTION_NAME = "candidate_resumes"


def extract_pages_from_pdf(file_path: str) -> List[Tuple[int, str]]:
    """
    Reads a PDF file page-by-page and returns a list of (page_number, text) tuples.
    Page numbers are 1-indexed so citations match what a human sees in a PDF viewer.
    """
    path = Path(file_path)
    if not path.exists():
        raise ResumeParsingError(file_name=path.name, reason="File does not exist.")

    try:
        reader = PdfReader(str(path))
    except Exception as exc:
        raise ResumeParsingError(file_name=path.name, reason=f"Corrupt or unreadable PDF: {exc}")

    pages: List[Tuple[int, str]] = []
    for page_number, page in enumerate(reader.pages, start=1):
        text = (page.extract_text() or "").strip()
        if text:
            pages.append((page_number, text))

    if not pages:
        raise ResumeParsingError(
            file_name=path.name,
            reason="No extractable text found (PDF may be empty or scanned image-only).",
        )

    return pages


def chunk_pages(
    pages: List[Tuple[int, str]],
    candidate_id: str,
    file_name: str,
    chunk_size: int = 500,
    chunk_overlap: int = 80,
) -> List[Document]:
    """
    Splits each page's text into overlapping chunks while preserving exact page metadata.
    Every chunk carries `candidate_id` and `page_number` for isolated retrieval & citations.
    """
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=chunk_size,
        chunk_overlap=chunk_overlap,
        separators=["\n\n", "\n", ". ", " ", ""],
    )

    chunks: List[Document] = []
    chunk_index = 0

    for page_number, page_text in pages:
        for chunk_text in splitter.split_text(page_text):
            chunks.append(
                Document(
                    page_content=chunk_text,
                    metadata={
                        "candidate_id": candidate_id,
                        "page_number": page_number,
                        "chunk_index": chunk_index,
                        "source_file": file_name,
                    },
                )
            )
            chunk_index += 1

    return chunks


def get_chroma_collection(persist_directory: Optional[str] = None) -> chromadb.Collection:
    """
    Returns the persistent ChromaDB collection storing both raw chunk text and embeddings.
    Raw text in the same collection is later reused by BM25 for hybrid search.
    """
    settings = get_settings()
    db_path = persist_directory or settings.chroma_persist_directory
    os.makedirs(db_path, exist_ok=True)

    client = chromadb.PersistentClient(path=db_path)
    return client.get_or_create_collection(
        name=COLLECTION_NAME,
        metadata={"hnsw:space": "cosine"},
    )


def get_embeddings_client() -> GoogleGenerativeAIEmbeddings:
    """
    Creates a lightweight Cloud API embedding client (Gemini) with zero local RAM load.
    """
    settings = get_settings()
    if not settings.gemini_api_key:
        raise UpstreamServiceError(
            service_name="Google Gemini Embeddings",
            message="GEMINI_API_KEY is missing in environment configuration.",
            status_code=503,
        )

    return GoogleGenerativeAIEmbeddings(
        model=settings.embedding_model,
        google_api_key=settings.gemini_api_key,
    )


def ingest_resume_pdf(
    file_path: str,
    candidate_id: Optional[str] = None,
    file_name: Optional[str] = None,
) -> CandidateMetadata:
    """
    Full ingestion pipeline for a single candidate resume PDF:
      1. Extract page-by-page text.
      2. Split into overlapping chunks with metadata (`candidate_id`, `page_number`).
      3. Generate dense embeddings via Gemini API.
      4. Upsert into ChromaDB (stores text + vector + metadata in one place).
    """
    cand_id = candidate_id or str(uuid.uuid4())
    source_name = file_name or Path(file_path).name

    pages = extract_pages_from_pdf(file_path)
    chunks = chunk_pages(pages=pages, candidate_id=cand_id, file_name=source_name)

    texts = [doc.page_content for doc in chunks]
    metadatas = [doc.metadata for doc in chunks]
    ids = [f"{cand_id}_chunk_{i}" for i in range(len(chunks))]

    embeddings_client = get_embeddings_client()
    try:
        vectors = embeddings_client.embed_documents(texts)
    except Exception as exc:
        raise UpstreamServiceError(
            service_name="Google Gemini Embeddings",
            message=f"Failed to generate embeddings: {exc}",
        )

    collection = get_chroma_collection()
    collection.upsert(
        ids=ids,
        documents=texts,
        embeddings=vectors,
        metadatas=metadatas,
    )

    logger.info(
        f"Ingested resume '{source_name}' for candidate '{cand_id}'",
        extra={
            "candidate_id": cand_id,
            "total_pages": len(pages),
            "total_chunks": len(chunks),
        },
    )

    return CandidateMetadata(
        candidate_id=cand_id,
        total_pages=len(pages),
        raw_file_path=str(file_path),
    )

