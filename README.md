# NHI Credential Gate

- **목적:** AI 에이전트의 MCP 도구 호출에서 불필요한 자격증명 전달 차단.
- **검사 시점:** `tools/call` 인자를 외부 도구 서버로 보내기 직전.
- **판단 기준:** 승인된 서버·도구·인증 인자 경로와 실제 자격증명 위치의 관계.
- **구성:** 호출 단위 로지스틱 회귀 모델, 자격증명 형태 검사, 목적지 승인 정책, 도구 설명문 보조 모델.
- **핵심 평가:** 위험 호출 차단, 정상 호출 허용, MCP 서버 수신 여부. MCPHunt는 외부 호출 형태를 살피는 보조 진단.
- **시험 값:** 포함된 자격증명 형태의 값은 모두 발급되지 않은 합성 값.

## 주요 파일

- `nhi_gate/gate.py`, `transfer_features.py`, `mcp_proxy.py`: 호출 판단과 MCP 중계.
- `nhi_gate/train_transfer_model.py`: 합성 학습 데이터 생성과 모델 학습.
- `nhi_gate/credential_matrix.py`, `eval_content_transfer.py`, `goose_mcp_check.py`: 기능 평가.
- `artifacts/nhi/`: 실행 모델과 측정 결과.
- `scripts/make_goose_demo_pdfs.py`: 개인·기업 시연용 합성 PDF 생성.
- `data/nhi/sources.json`: 공개 데이터셋 파일별 URL과 SHA-256 해시.

## 안내 문서

- [데이터셋 출처](DATASETS.md)
- [성능 결과](RESULTS.md)
- [설치·재현](REPRODUCE.md)
- [Goose·Ollama 시연](GOOSE_DEMO_GUIDE_KO.md)
- [발표자료에 넣을 링크](PRESENTATION_LINKS.md)

- **과목 제출:** 영어 PPT/PDF만 제출 시스템에 업로드. PPT/PDF 안에 GitHub URL과 필요시 시연 영상 URL·열람 방법 기재.
