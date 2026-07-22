from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes.analyze import router as document_router
from app.api.routes.health import router as health_router


app = FastAPI(
    title="문서 분석 및 요약 API",
    description="MVP 1단계: 문서 입력 검증 및 텍스트 추출 API",
    version="0.1.0",
)

# React/Vite 개발 서버에서 로컬 API를 호출할 수 있도록 허용한다.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=False,
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)

app.include_router(health_router)
app.include_router(document_router)
