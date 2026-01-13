# Grain Evidence Pipeline

PubMed 논문(SR/MA) 기반 근거를 LLM으로 구조화해서, “옵션(질환/효과)”별 **영양소 프로필**을 만들고 이를 곡물 영양성분표(nutrient matrix)와 결합해 **옵션별 곡물 점수/추천**을 계산하는 파이프라인입니다.

## 왜 “논문 → 곡물 리스트”가 아니라 “논문 → (영양소 + 방향성 + confidence)”인가
논문 초록은 보통 “곡물 A가 좋다/나쁘다”가 아니라 “어떤 영양소/식이요소가 특정 결과에 유리/불리” 형태로 말합니다. 그래서 이 파이프라인은 아래 구조를 사용합니다.

`논문(제목/초록) → Claim → (term, direction, confidence) → (성분표와 결합) → 곡물 점수`

요약 장점:
- 곡물명이 직접 언급되지 않아도 근거를 활용할 수 있어 편향이 줄어듦
- 옵션 다중 선택(당뇨+비만+변비 등) 시 영양소 프로필을 합산해 계산 구조가 단순함
- 근거→영양소→곡물(기여도)로 “왜 추천됐는지” 설명 가능
- 성분표/스코어링 로직이 바뀌어도 재계산 가능(파생 리스트 고착 방지)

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

## 설정 파일
- 설문지: `config/questionnaire.sample.yaml` (옵션 정의, `type: evidence` 옵션은 `topic_key`로 토픽과 연결)
- 토픽/조건쿼리: `config/topics.sample.yaml`
- PubMed 템플릿: `config/pubmed_query_templates.yaml`
- 영양소 alias: `config/nutrient_aliases.sample.yaml` (term → 표준 영양소 매핑 보정)
- 파이프라인 파라미터: `config/pipeline.sample.yaml`

`--config`로 교체하면 YAML 구성이 그대로 반영됩니다.

## 실행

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
  - `option_nutrient_profile`: 옵션별 영양소 가중치(논문 근거 집계 결과)
  - `option_grain_scores`: 옵션별 곡물 점수(성분표×가중치 결합 결과)
- 리뷰 리포트:
  - `reports/<run_id>/review.md`
  - `reports/<run_id>/review.json`
  - `reports/<run_id>/option_summary.csv`
  - `reports/<run_id>/unmapped_nutrients.csv`

## 점수 확인(Explainability)
- 점수 분해/재계산 확인용 노트북: `notebooks/option_grain_score_explain.ipynb`
