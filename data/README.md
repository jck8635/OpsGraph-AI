# 데이터 산출물

`python -m experiments.dataset`를 프로젝트 루트에서 실행하면 고정 seed 42의 `metrics.csv`가 생성된다. Train, Validation, Test는 서비스당 780행이며 각 분할의 기간은 서로 겹치지 않는다. 분석 이력은 실행 중 `incidents.sqlite`에 저장된다. CSV와 SQLite 파일은 로컬 산출물이다.
