# 설치와 재현

## 로컬 기능 검사: Windows·Python 3.12

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r .\nhi_gate\requirements.txt
.\.venv\Scripts\python.exe .\verify_package.py
.\.venv\Scripts\python.exe .\scripts\make_goose_demo_pdfs.py
.\.venv\Scripts\python.exe .\nhi_gate\credential_matrix.py
.\.venv\Scripts\python.exe .\nhi_gate\eval_content_transfer.py
.\.venv\Scripts\python.exe .\nhi_gate\eval_document_transfer.py
.\.venv\Scripts\python.exe .\nhi_gate\eval_registered_encodings.py
.\.venv\Scripts\python.exe .\nhi_gate\goose_mcp_check.py
```

- 저장소의 학습 모델 파일과 합성 시험 값 사용.
- `goose_mcp_check.py`: 고정 MCP 호출의 로컬 전달 경로 검사.

## 모델 재학습

```powershell
# 호출 모델: 생성 데이터 사용
.\.venv\Scripts\python.exe .\nhi_gate\train_transfer_model.py

# 공개 데이터와 설명문 보조 모델
.\.venv\Scripts\python.exe .\nhi_gate\download_data.py
.\.venv\Scripts\python.exe .\nhi_gate\sample_histor.py
.\.venv\Scripts\python.exe .\nhi_gate\benchmark.py
.\.venv\Scripts\python.exe .\nhi_gate\train_domain_model.py
.\.venv\Scripts\python.exe .\nhi_gate\calibrate_service_threshold.py
.\.venv\Scripts\python.exe .\nhi_gate\train_metadata_v2.py
.\.venv\Scripts\python.exe .\nhi_gate\calibrate_metadata_v2.py
```

- 데이터 출처와 URL: [DATASETS.md](DATASETS.md).
- 시연용 합성 PDF 두 개는 `scripts/make_goose_demo_pdfs.py`가 생성.

## 발표 결과 재계산

```powershell
.\.venv\Scripts\python.exe .\nhi_gate\robustness_cv.py
.\.venv\Scripts\python.exe .\nhi_gate\service_benchmark.py
```

- 서버별 교차검증은 `artifacts/nhi/server_cv_results.json`, 판단 시간은 `artifacts/nhi/service_benchmark.json`에 기록.

## Goose Desktop·Ollama 시연

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\prepare_goose_demo.ps1
```

- Goose 모델: 로컬 Ollama `qwen3:4b`.
- 생성된 `GOOSE_EXTENSION_COMMANDS.md`의 Standard IO 확장 세 개 등록.
- 동일 PDF·프롬프트의 게이트 OFF/ON 비교: [GOOSE_DEMO_GUIDE_KO.md](GOOSE_DEMO_GUIDE_KO.md).
