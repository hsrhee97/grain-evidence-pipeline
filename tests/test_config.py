from grain_pipeline.config_loader import (
    load_pipeline_config,
    load_pubmed_templates,
    load_questionnaire,
    load_topics,
)


def test_load_configs():
    pipeline = load_pipeline_config("config/pipeline.sample.yaml")
    assert pipeline.paths.questionnaire.endswith("questionnaire.sample.yaml")

    questionnaire = load_questionnaire(pipeline.paths.questionnaire)
    assert questionnaire.questions

    topics = load_topics(pipeline.paths.topics)
    assert "diabetes" in topics.topics

    templates = load_pubmed_templates(pipeline.paths.pubmed_templates)
    assert "nutrient_sr" in templates.templates
