"""FastAPI application for CV extraction."""

import logging
from io import BytesIO

from fastapi import FastAPI, File, UploadFile, HTTPException
from pydantic import BaseModel

from app.config import settings
from app.errors import CVParserClientError
from app.models import CVExtractionResult
from app.parser_service import CVParserService

logging.basicConfig(
    level=getattr(logging, settings.log_level.upper(), logging.INFO),
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)

app = FastAPI(
    title="CV Extraction Service",
    description="Extract structured experience data from CV files (PDF/Docx)",
    version="1.0.0",
)

parser_service: CVParserService | None = None


class ExtractionResponse(BaseModel):
    """Response model for CV extraction."""
    success: bool
    data: CVExtractionResult | None = None
    error: str | None = None


@app.on_event("startup")
async def startup_event():
    """Initialize parser service on startup."""
    global parser_service
    service_account_path = settings.get_service_account_path()
    if not service_account_path:
        logger.warning(
            "No service account JSON file found. Set GOOGLE_APPLICATION_CREDENTIALS or place a JSON file in the directory."
        )
        return
    logger.info("Using service account file: %s", service_account_path)
    project_id = settings.get_project_id(service_account_path)
    if not project_id:
        logger.warning(
            "Could not get GCP project ID. Set GCP_PROJECT_ID or use a service account JSON with project_id."
        )
        return
    logger.info("Using GCP project: %s", project_id)
    parser_service = CVParserService(
        service_account_path=service_account_path,
        project_id=project_id,
        location=settings.gcp_location,
        logger=logger,
    )
    logger.info("CV Parser Service initialized with Vertex AI")


def _parser_not_initialized() -> HTTPException:
    return HTTPException(
        status_code=500,
        detail="Parser service not initialized. Check GOOGLE_APPLICATION_CREDENTIALS and GCP_PROJECT_ID.",
    )


async def _run_extraction(file_bytes: bytes, filename: str) -> ExtractionResponse:
    """Shared extraction logic: parse CV bytes and return response or raise HTTPException."""
    if parser_service is None:
        raise _parser_not_initialized()
    try:
        result = await parser_service.parse_cv(
            file_bytes=BytesIO(file_bytes),
            filename=filename,
        )
        return ExtractionResponse(success=True, data=result, error=None)
    except CVParserClientError as e:
        logger.info("Parse rejected %s: %s", e.code, e.message)
        status_code = (
            400
            if e.code
            in ("EMPTY_MARKDOWN", "DOCUMENT_TOO_LONG", "INSUFFICIENT_CV_CONTENT")
            else 422
        )
        payload = {"code": e.code, "message": e.message, **e.extra}
        raise HTTPException(status_code=status_code, detail=payload)
    except ValueError as e:
        logger.error("Validation error: %s", e)
        raise HTTPException(
            status_code=400,
            detail={"code": "INVALID_INPUT", "message": str(e)},
        )
    except Exception as e:
        logger.exception("Error extracting CV: %s", e)
        raise HTTPException(status_code=500, detail=f"Failed to extract CV: {str(e)}")


@app.get("/")
async def root():
    """Service info."""
    return {"service": "CV Extraction Service", "status": "running", "version": "1.0.0"}


@app.get("/health")
async def health():
    """Liveness/health check."""
    return {"status": "healthy"}


def _allowed_file(filename: str) -> bool:
    lower = filename.lower()
    return lower.endswith(".pdf") or lower.endswith(".docx") or lower.endswith(".doc")


@app.post("/extract", response_model=ExtractionResponse)
async def extract_cv(file: UploadFile = File(...)):
    """Extract structured experience data from an uploaded CV file (PDF/Docx)."""
    filename = file.filename or "unknown"
    if not _allowed_file(filename):
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported file type: {filename}. Supported: .pdf, .docx, .doc",
        )
    file_bytes = await file.read()
    return await _run_extraction(file_bytes, filename)


@app.post("/extract-from-bytes", response_model=ExtractionResponse)
async def extract_cv_from_bytes(
    file_bytes: bytes = File(...),
    filename: str = "document.pdf",
):
    """Extract structured experience data from CV file bytes (multipart: file_bytes + filename)."""
    return await _run_extraction(file_bytes, filename)
