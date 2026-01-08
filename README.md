# Grain Evidence Pipeline

논문 → 근거 기반 Nutrient Matrix → 검토 리포트를 자동화하는 파이프라인입니다.

## 설치

```bash
python -m venv .venv
source .venv/bin/activate
pip install -e .
```

## 환경 변수

`.env.example` 참고:

```bash
OPENAI_API_KEY=
NCBI_EMAIL=
NCBI_API_KEY=
```

## 설정 교체 방법

- 설문지: `config/questionnaire.sample.yaml`
- 토픽/쿼리: `config/topics.sample.yaml`
- PubMed 템플릿: `config/pubmed_query_templates.yaml`
- 영양소 alias: `config/nutrient_aliases.sample.yaml`
- 실행 파라미터: `config/pipeline.sample.yaml`

YAML 파일을 교체한 뒤 `--config` 로 지정하면 전체 파이프라인이 반영됩니다.

## 실행 예시

```bash
python -m grain_pipeline build --config config/pipeline.sample.yaml
python -m grain_pipeline review --config config/pipeline.sample.yaml --run-id <RUN_ID>
python -m grain_pipeline run --config config/pipeline.sample.yaml
```

디버깅 옵션:

```bash
python -m grain_pipeline build \
  --config config/pipeline.sample.yaml \
  --limit-options "disease_diabetes,body_constipation" \
  --limit-papers-per-option 10 \
  --skip-llm
```

## 출력물

- SQLite DB: `outputs/grain_rules.sqlite`
- 리뷰 리포트:
  - `reports/<run_id>/review.md`
  - `reports/<run_id>/review.json`
  - `reports/<run_id>/option_summary.csv`
  - `reports/<run_id>/unmapped_nutrients.csv`

## 주의

본 결과는 의료 자문이 아니며 내부 룰 생성용입니다.
