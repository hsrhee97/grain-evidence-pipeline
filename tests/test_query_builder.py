from grain_pipeline.config_loader import load_pubmed_templates, load_topics
from grain_pipeline.query_builder import build_queries


def test_query_builder_inserts_blocks():
    templates = load_pubmed_templates("config/pubmed_query_templates.yaml")
    topics = load_topics("config/topics.sample.yaml")
    topic = topics.topics["diabetes"]
    queries = build_queries(templates, topic)
    assert queries
    assert "systematic" in queries[0]
    assert "Diabetes" in queries[0]
