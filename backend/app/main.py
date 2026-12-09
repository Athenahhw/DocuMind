from .search import semantic_search
from .rag import answer_question
from pathlib import Path
from uuid import uuid4
from .embeddings import generate_embeddings
from fastapi import (
    FastAPI,
    Depends,
    HTTPException,
    UploadFile,
    File,
    Form,
)
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from .database import get_db
from .models import Document, DocumentChunk
from .schemas import (
    DocumentCreate,
    DocumentResponse,
    DocumentContentResponse,
    DocumentChunkResponse,
    SearchRequest,
    SearchResponse,
    AskRequest,
    AskResponse,
)
from .pdf_processor import extract_pdf_text
from .chunking import split_text


# ==========================================
# 1. FastAPI 設定
# ==========================================

app = FastAPI(
    title="DocuMind API",
    description="AI-powered document management system",
    version="0.6.0",
)

# 以目前檔案位置推回專案根目錄，確保從不同工作目錄啟動服務時仍使用同一個上傳位置。
BASE_DIR = Path(__file__).resolve().parents[2]
UPLOAD_DIR = BASE_DIR / "uploads"
# 啟動時建立上傳目錄；目錄已存在時不會造成錯誤。
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

# 限制單次上傳的讀取量，避免過大的檔案耗盡伺服器記憶體或磁碟空間。
MAX_FILE_SIZE = 10 * 1024 * 1024  # 上傳檔案大小上限為 10 MB


# ==========================================
# 2. 基本 API
# ==========================================

@app.get("/")
def home():
    """提供簡單的入口回應，讓使用者確認 API 服務可連線並查看版本。"""
    return {
        "message": "Welcome to DocuMind!",
        "version": "0.6.0",
    }


@app.get("/health")
def health_check():
    """提供健康檢查端點，讓部署平台或監控工具確認服務程序正在回應。"""
    return {"status": "healthy"}


# ==========================================
# 3. 建立文件資料
# ==========================================

@app.post(
    "/documents",
    response_model=DocumentResponse,
    status_code=201,
)
def create_document(
    data: DocumentCreate,
    db: Session = Depends(get_db),
):
    """建立文件中繼資料，供未透過 PDF 上傳流程建立的文件使用。"""
    # 將已驗證的 API 請求欄位轉成 ORM 文件模型。
    document = Document(**data.model_dump()) 

    db.add(document)

    try:
        db.commit()
        # 重新讀取資料庫產生的欄位（例如自動配置的 ID）。
        db.refresh(document)
    except IntegrityError:
        # 避免提交失敗後，未完成的交易影響後續資料庫操作。
        db.rollback()
        raise HTTPException(
            status_code=400,
            detail="Invalid document data or category ID",
        )

    return document


# ==========================================
# 4. 列出文件
# ==========================================

@app.get(
    "/documents",
    response_model=list[DocumentResponse],
)
def list_documents(
    db: Session = Depends(get_db),
):
    """回傳文件清單，供前端呈現文件總覽。"""
    # 固定依 ID 排序，讓清單結果順序穩定。
    statement = select(Document).order_by(Document.id)

    return db.scalars(statement).all()


# ==========================================
# 5. 上傳 PDF、擷取文字並切分片段
# ==========================================

@app.post(
    "/documents/upload",
    response_model=DocumentResponse,
    status_code=201,
)
async def upload_document(
    file: UploadFile = File(...),
    title: str = Form(...),
    category_id: int | None = Form(None),
    db: Session = Depends(get_db),
):
    """完整處理 PDF 上傳，讓文件可被閱讀、儲存並用於後續語意檢索。"""
    # 只保留檔名部分，避免用戶端提供的路徑被當成伺服器路徑使用。
    original_name = Path(file.filename or "").name

    # 先檢查副檔名，再以檔案內容簽章做基本格式驗證。
    if Path(original_name).suffix.lower() != ".pdf":
        raise HTTPException(
            status_code=400,
            detail="Only PDF files are allowed",
        )

    # 多讀 1 byte，才能分辨檔案是否超過上限，而不必讀取整個大檔。
    content = await file.read(MAX_FILE_SIZE + 1)

    if len(content) > MAX_FILE_SIZE:
        raise HTTPException(
            status_code=413,
            detail="File size exceeds 10 MB",
        )

    if not content.startswith(b"%PDF-"):
        raise HTTPException(
            status_code=400,
            detail="Invalid PDF file",
        )

    # 儲存時使用隨機名稱，避免同名上傳互相覆寫。
    unique_filename = f"{uuid4().hex}.pdf"
    saved_path = UPLOAD_DIR / unique_filename

    try:
        saved_path.write_bytes(content)

        pdf_data = extract_pdf_text(str(saved_path))

        # 每個文字片段都會轉成向量，供後續語意搜尋使用。
        chunks = split_text(pdf_data["content"])
        embeddings = generate_embeddings(chunks)

        document = Document(
            title=title,
            filename=original_name,
            file_path=str(saved_path),
            file_type="pdf",
            category_id=category_id,
            status="ready",
            content=pdf_data["content"],
            page_count=pdf_data["page_count"],
        )

        db.add(document)

        # 先送出 INSERT 以取得文件 ID，但暫不提交整筆交易。
        db.flush()

        # 文件與片段共用同一筆交易，確保片段關聯到正確的文件 ID。
        for index, (chunk_text, vector) in enumerate(
            zip(chunks, embeddings)
        ):
            chunk = DocumentChunk(
                document_id=document.id,
                chunk_index=index,
                content=chunk_text,
                embedding=vector,
            )
            db.add(chunk)

        # 文件及其片段一起提交，避免只存到其中一部分。
        db.commit()
        db.refresh(document)

        return document

    except IntegrityError:
        db.rollback()
        # 資料庫寫入失敗時，同步移除已存到磁碟的 PDF。
        saved_path.unlink(missing_ok=True)

        raise HTTPException(
            status_code=400,
            detail="Invalid category ID or document data",
        )

    except Exception:
        db.rollback()
        saved_path.unlink(missing_ok=True)
        raise

    finally:
        # 無論成功或失敗都關閉上傳串流。
        await file.close()


# ==========================================
# 6. 依 ID 取得文件
# ==========================================

@app.get(
    "/documents/{document_id}",
    response_model=DocumentResponse,
)
def get_document(
    document_id: int,
    db: Session = Depends(get_db),
):
    """依文件 ID 回傳單筆中繼資料，供文件詳情頁載入使用。"""
    document = db.get(Document, document_id)

    if document is None:
        raise HTTPException(
            status_code=404,
            detail="Document not found",
        )

    return document


# ==========================================
# 7. 取得擷取出的 PDF 文字
# ==========================================

@app.get(
    "/documents/{document_id}/content",
    response_model=DocumentContentResponse,
)
def get_document_content(
    document_id: int,
    db: Session = Depends(get_db),
):
    """回傳 PDF 擷取出的全文，讓前端可顯示或檢視文件內容。"""
    document = db.get(Document, document_id)

    if document is None:
        raise HTTPException(
            status_code=404,
            detail="Document not found",
        )

    return document


# ==========================================
# 8. 取得文件片段
# ==========================================

@app.get(
    "/documents/{document_id}/chunks",
    response_model=list[DocumentChunkResponse],
)
def get_document_chunks(
    document_id: int,
    db: Session = Depends(get_db),
):
    """按原始順序回傳文件片段，供檢視切分結果或追查檢索內容使用。"""
    document = db.get(Document, document_id)

    if document is None:
        raise HTTPException(
            status_code=404,
            detail="Document not found",
        )

    statement = (
        select(DocumentChunk)
        .where(DocumentChunk.document_id == document_id)
        .order_by(DocumentChunk.chunk_index)
    )

    return db.scalars(statement).all()


# ==========================================
# 9. 下載 PDF
# ==========================================

@app.get("/documents/{document_id}/download")
def download_document(
    document_id: int,
    db: Session = Depends(get_db),
):
    """下載原始 PDF，讓使用者能取回上傳的檔案。"""
    document = db.get(Document, document_id)

    if document is None:
        raise HTTPException(
            status_code=404,
            detail="Document not found",
        )

    file_path = Path(document.file_path).resolve()

    # 確認解析後的路徑仍位於 uploads 內，避免透過資料庫路徑讀取其他檔案。
    if not file_path.is_relative_to(UPLOAD_DIR.resolve()):
        raise HTTPException(
            status_code=400,
            detail="Invalid file path",
        )

    if not file_path.is_file():
        raise HTTPException(
            status_code=404,
            detail="PDF file not found",
        )

    return FileResponse(
        path=file_path,
        media_type="application/pdf",
        filename=document.filename,
    )


# ==========================================
# 10. 刪除文件及儲存的 PDF
# ==========================================

@app.delete("/documents/{document_id}")
def delete_document(
    document_id: int,
    db: Session = Depends(get_db),
):
    """刪除文件資料及其上傳檔，避免資料庫記錄與實體檔案殘留。"""
    document = db.get(Document, document_id)

    if document is None:
        raise HTTPException(
            status_code=404,
            detail="Document not found",
        )

    file_path = Path(document.file_path).resolve()

    db.delete(document)
    db.commit()

    # 只刪除 uploads 目錄內的檔案，避免誤刪其他位置的檔案。
    if file_path.is_relative_to(UPLOAD_DIR.resolve()):
        file_path.unlink(missing_ok=True)

    return {
        "message": "Document deleted successfully"
    }


@app.post("/search", response_model=SearchResponse)
def search_documents(
    request: SearchRequest,
    db: Session = Depends(get_db),
):
    """以語意相似度搜尋文件片段，提供不依賴完全相同關鍵字的查找方式。"""
    # 避免空白查詢或不合理的結果數量傳入搜尋層。
    if not request.query.strip():
        raise HTTPException(
            status_code=400,
            detail="Search query cannot be empty",
        )

    if not 1 <= request.top_k <= 20:
        raise HTTPException(
            status_code=400,
            detail="top_k must be between 1 and 20",
        )

    if request.document_id is not None:
        document = db.get(Document, request.document_id)

        if document is None:
            raise HTTPException(
                status_code=404,
                detail="Document not found",
            )

    results = semantic_search(
        db=db,
        query=request.query,
        top_k=request.top_k,
        document_id=request.document_id,
    )

    return {
        "query": request.query,
        "total_results": len(results),
        "results": results,
    }



@app.post("/ask", response_model=AskResponse)
def ask_document(
    request: AskRequest,
    db: Session = Depends(get_db),
):
    """根據問題檢索相關片段並生成回答，供使用者以自然語言詢問文件。"""
    # 問答使用與搜尋相同的查詢數量限制，避免一次檢索過多片段。
    if not request.question.strip():
        raise HTTPException(
            status_code=400,
            detail="Question cannot be empty",
        )

    if not 1 <= request.top_k <= 20:
        raise HTTPException(
            status_code=400,
            detail="top_k must be between 1 and 20",
        )

    if request.document_id is not None:
        document = db.get(Document, request.document_id)

        if document is None:
            raise HTTPException(
                status_code=404,
                detail="Document not found",
            )

    try:
        return answer_question(
            db=db,
            question=request.question,
            top_k=request.top_k,
            document_id=request.document_id,
        )
    except Exception:
        import logging
        # 保留完整例外堆疊供伺服器端排查，對 API 呼叫端回傳通用錯誤。
        logging.exception("RAG request failed")
        raise HTTPException(
            status_code=502,
            detail="AI answer generation failed. Check server logs.",
        )
