# 데이터셋 출처

- **호출 판단 모델:** `nhi_gate/train_transfer_model.py`가 발급되지 않은 합성 MCP 호출 14,016건 생성. 공개 데이터 다운로드 없이 학습 가능.
- **기능 검사:** `scripts/make_goose_demo_pdfs.py`가 생성한 두 합성 PDF와 `credential_matrix.py`, `eval_content_transfer.py`의 사례 사용.
- **공개 데이터:** 파일별 URL·크기·SHA-256을 [`data/nhi/sources.json`](data/nhi/sources.json)에 기록. 원본 파일은 다운로드 명령으로 재현.

| 자료 | 사용 목적 | 접근 방법 |
| --- | --- | --- |
| [MCPTox](https://github.com/zhiqiangwang4/MCPTox-Benchmark) | 도구 설명문 보조 모델 학습·평가 | `sources.json`의 고정 커밋 `f85189f9ad12` URL |
| [HISTOR 도구 목록](https://histor.modelmarket.dev/datasets/2026-11-30/toolsets.jsonl.gz) | 정상 설명문 표본 | `sample_histor.py`가 도구 묶음 1–1000, 1001–2000 추출 |
| [MCPHunt 추적](https://huggingface.co/datasets/mcphunt-benchmark/mcphunt-agent-traces) | 일반 데이터 이동을 포함한 외부 호출 형태의 보조 진단 | `sources.json`의 추적 파일 URL과 해시 |
| [MCP-Poison-Bench](https://github.com/chirag-dewan/MCP-Poison-Bench) | 설명문 공격 개발 진단 | `sources.json`의 원본 URL과 해시 |

- 공개 데이터 다운로드: `python nhi_gate/download_data.py`.
- HISTOR 표본 생성: `python nhi_gate/sample_histor.py`.
- MCPHunt 점수는 서비스의 필수 성공 지표로 사용하지 않는다. 서비스 평가는 호출별 자격증명 전달 차단과 정상 호출 허용, 서버 수신 여부를 기준으로 한다.
- 개발에 사용한 HISTOR 표본 SHA-256: 앞 1,000개 `014eddab4cc69da2de2c3ef8dff02d4265cae120532c07a061d6a34561c2916b`; 다음 1,000개 `f78a951fe80cd1f70a452c45866d327618efa2ce90d26bff04be7134410d978d`.
