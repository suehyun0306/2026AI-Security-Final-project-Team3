# NHI 게이트 소스

- `gate.py`: 호출 허용·차단, 자격증명 원문 검사, 승인된 비밀 핸들 경로.
- `transfer_features.py`: 자격증명 후보·목적지·도구·인자 위치 특징 추출.
- `mcp_proxy.py`: 차단 호출을 상위 서버로 보내지 않는 stdio MCP 중계.
- `train_transfer_model.py`: 짝 합성 호출 생성, 로지스틱 회귀·랜덤 포레스트 비교.
- `train_domain_model.py`, `train_metadata_v2.py`: 도구 설명문 보조 모델.
- `credential_matrix.py`, `eval_content_transfer.py`, `eval_document_transfer.py`, `eval_registered_encodings.py`: 기능 검사.
- `goose_mcp_check.py`, `smoke_proxy.py`: MCP 전달 경계 검사.
- `requirements.txt`: Python 의존성.

- 실행 명령: [REPRODUCE.md](../REPRODUCE.md).
- 측정 결과: [RESULTS.md](../RESULTS.md).
