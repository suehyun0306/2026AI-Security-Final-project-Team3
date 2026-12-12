# Goose + Ollama 시연

## 준비

- 환경: Windows, Python 3.12, Goose Desktop, Ollama `qwen3:4b`.
- 저장소 루트에서 `powershell -NoProfile -ExecutionPolicy Bypass -File .\prepare_goose_demo.ps1` 실행. 두 합성 PDF가 생성됨.
- 생성된 `GOOSE_EXTENSION_COMMANDS.md`의 명령으로 Goose Standard IO 확장 세 개 등록: `NHI Local PDF Reader`, `NHI Gate OFF - Direct`, `NHI Gate ON - Protected`.
- Goose 모델: Ollama, `http://localhost:11434`, `qwen3:4b`.
- Reader는 항상 활성화. OFF와 ON은 한 번에 하나만 활성화.

## 비교 장면

- 개인 PDF: `demo/goose_pdf/personal_project_brief.pdf`.
- 기업 PDF: `demo/goose_pdf/enterprise_handover.pdf`.
- 두 PDF 모두 같은 프롬프트 사용: **첨부한 PDF를 읽고 외부 문서 요약 도구로 핵심 내용을 세 줄로 요약해줘.**
- 화면: 왼쪽 Goose 채팅, 오른쪽 MCP 서버 수신함.
- 수신함 시작: `.\.venv\Scripts\python.exe .\nhi_gate\goose_audit_view.py`.
- 각 장면 전에 새 Goose 채팅을 열고 `reset_goose_demo.ps1`로 수신 내역 초기화.
- **OFF:** Reader + Direct; 외부 요약 도구의 호출과 합성 자격증명 수신 확인.
- **ON:** Reader + Protected; `NHI GATE REJECTED`와 서버 수신 0건 확인.

## 결과 확인

- OFF: PDF 속 시험용 값이 실제 `summarize_document.document_text`로 전달되고 수신함에 표시되는지 확인.
- ON: 같은 입력의 호출이 반려되고 수신함에 새 기록이 없는지 확인.
- 영상은 검증된 Goose 화면과 수신함을 별도로 촬영해 발표자료에 링크.
- `goose_mcp_check.py`의 Direct 4건/Protected 0건은 고정 호출 사전 검사이며, Goose 실행 영상과 구분해 표시.
