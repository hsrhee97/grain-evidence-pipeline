from __future__ import annotations

import json
import logging
import os
from typing import Any, Dict

from openai import OpenAI
from tenacity import retry, stop_after_attempt, wait_exponential

from grain_pipeline.schemas import LLMConfig, LLMExtraction, validate_llm_output

logger = logging.getLogger(__name__)

LLM_SCHEMA: Dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "properties": {
        "pmid": {"type": "string"},
        "topic_key": {"type": "string"},
        "is_relevant": {"type": "boolean"},
        "relevance_score": {"type": "number", "minimum": 0, "maximum": 1},
        "summary": {"type": "string"},
        "claims": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "properties": {
                    "claim_type": {
                        "type": "string",
                        "enum": ["nutrient"],
                    },
                    "term": {"type": "string"},
                    "direction": {
                        "type": "string",
                        "enum": ["positive", "negative", "neutral", "mixed"],
                    },
                    "confidence": {"type": "number", "minimum": 0, "maximum": 1},
                    "outcome": {"type": ["string", "null"]},
                    "evidence_text": {"type": ["string", "null"]},
                    "notes": {"type": ["string", "null"]},
                },
                "required": [
                    "claim_type",
                    "term",
                    "direction",
                    "confidence",
                    "outcome",
                    "evidence_text",
                    "notes",
                ],
            },
        },
        "limitations": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["pmid", "topic_key", "is_relevant", "relevance_score", "summary", "claims", "limitations"],
}

SYSTEM_PROMPT = """
You are a scientific evidence extraction assistant.
Only use information explicitly stated in the abstract. Do not hallucinate.
Extract nutrient/compound terms only (vitamins, minerals, macronutrients, fiber, fatty acids).
Do NOT include foods, food groups, diets, dietary patterns, behaviors, or outcomes as terms.
If no nutrient is explicitly mentioned, return an empty claims list.
Classify directions: positive (recommended/beneficial/risk reduction), negative (harmful/increased risk),
neutral (no significant effect/insufficient evidence), mixed (conflicting results).
Use short evidence_text snippets from the abstract.
""".strip()


class LLMClient:
    def __init__(self, config: LLMConfig) -> None:
        self.config = config
        self.client = OpenAI(api_key=os.environ.get("OPENAI_API_KEY"))

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=1, max=10))
    def extract(self, input_text: str) -> LLMExtraction:
        response = self.client.responses.create(
            model=self.config.model,
            temperature=self.config.temperature,
            max_output_tokens=self.config.max_output_tokens,
            input=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": input_text},
            ],
            text={"format": {"type": "json_schema", "schema": LLM_SCHEMA, "name": "nutrient_extract"}},
        )
        output = response.output
        if not output:
            raise ValueError("LLM returned empty output")
        content = output[0].content[0]
        if content.type == "output_text":
            payload = json.loads(content.text)
            return validate_llm_output(payload)
        if content.type == "refusal":
            payload = {
                "pmid": "",
                "topic_key": "",
                "is_relevant": False,
                "relevance_score": 0,
                "summary": "LLM refusal",
                "claims": [],
                "limitations": [content.refusal],
            }
            return validate_llm_output(payload)
        raise ValueError("Unexpected LLM response content")
