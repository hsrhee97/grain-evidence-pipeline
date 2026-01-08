from __future__ import annotations

from typing import Dict, List

from grain_pipeline.schemas import PubMedTemplatesConfig, TopicConfig


def build_queries(
    templates: PubMedTemplatesConfig, topic: TopicConfig
) -> List[str]:
    queries: List[str] = []
    for template_key in topic.templates:
        template = templates.templates[template_key]
        query = template.format(condition=topic.condition_query, **templates.blocks)
        queries.append(query)
    return queries


def build_query_map(
    templates: PubMedTemplatesConfig, topics: Dict[str, TopicConfig]
) -> Dict[str, List[str]]:
    return {topic_key: build_queries(templates, topic) for topic_key, topic in topics.items()}
