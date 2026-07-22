# Backend

## 현재 구현 범위

- PDF, TXT, DOCX 파일 1개 입력
- 지원 형식과 최대 50MB 용량 검증
- PDF·DOCX·TXT 텍스트 추출
- 반복 공백과 줄바꿈 정리
- 추출된 원문 기반 AI 문서 분석과 원문 근거 연결
- 텍스트 없음·파일 읽기 실패·AI 호출 실패 오류 안내

이미지 PDF OCR, 표 구조 복원, 요약 생성, 최종 검증은 다음 단계에서 추가합니다.

## 환경 변수

프로젝트 루트의 `.env.example`을 참고해 `.env`에 `OPENAI_API_KEY`를 설정합니다. 실제 키는 코드나 로그에 작성하지 않습니다.

## 실행

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn app.main:app --reload
```

Swagger UI는 `http://127.0.0.1:8000/docs`에서 확인합니다.

## API

- `POST /api/documents/analyze`: PDF·TXT·DOCX 파일 하나를 업로드하면 검증, 텍스트 추출, AI 분석, 요약, 검증을 순서대로 수행합니다.
- `GET /health`: 서버 상태 확인