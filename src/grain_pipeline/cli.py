from __future__ import annotations

import logging
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

import typer
from dotenv import load_dotenv
from sqlalchemy import select

from grain_pipeline.aggregator import aggregate_option_profiles
from grain_pipeline.config_loader import (
    load_aliases,
    load_pipeline_config,
    load_pubmed_templates,
    load_questionnaire,
    load_topics,
)
from grain_pipeline.db import create_engine_and_session, session_scope
from grain_pipeline.extractor import extract_claims_for_paper
from grain_pipeline.grain_loader import load_grain_csv
from grain_pipeline.llm_client import LLMClient
from grain_pipeline.mapper import map_claim_items
from grain_pipeline.models import Nutrient, Option, OptionPaper, Paper, Question, Run
from grain_pipeline.pubmed_client import PubMedClient, PubMedService
from grain_pipeline.query_builder import build_queries
from grain_pipeline.review_agent import generate_review_report
from grain_pipeline.scorer import score_grains
from grain_pipeline.utils import hash_texts, normalize_key, setup_logging

app = typer.Typer(help="Grain evidence pipeline CLI")


@app.command()
def build(
    config: str = typer.Option(..., "--config"),
    limit_options: Optional[str] = typer.Option(None, "--limit-options"),
    limit_papers_per_option: Optional[int] = typer.Option(None, "--limit-papers-per-option"),
    skip_llm: bool = typer.Option(False, "--skip-llm"),
    rebuild_db: bool = typer.Option(False, "--rebuild-db"),
) -> None:
    load_dotenv()
    setup_logging()
    logger = logging.getLogger(__name__)

    pipeline = load_pipeline_config(config)
    questionnaire = load_questionnaire(pipeline.paths.questionnaire)
    topics = load_topics(pipeline.paths.topics)
    templates = load_pubmed_templates(pipeline.paths.pubmed_templates)
    aliases = load_aliases(pipeline.paths.nutrient_aliases)

    if rebuild_db and Path(pipeline.paths.output_db).exists():
        Path(pipeline.paths.output_db).unlink()

    session_factory = create_engine_and_session(pipeline.paths.output_db)

    with session_scope(session_factory) as session:
        run = Run(
            questionnaire_path=pipeline.paths.questionnaire,
            topics_path=pipeline.paths.topics,
            grain_csv_path=pipeline.paths.grain_csv,
            pubmed_templates_hash=hash_texts([str(templates.model_dump())]),
            llm_model=pipeline.llm.model,
            llm_provider=pipeline.llm.provider,
            status="running",
        )
        session.add(run)
        session.flush()
        run_id = run.id

        for question in questionnaire.questions:
            existing_q = session.get(Question, question.id)
            if existing_q:
                existing_q.title = question.title
                existing_q.weight = question.weight
                existing_q.type = question.type
            else:
                session.add(
                    Question(
                        id=question.id,
                        title=question.title,
                        weight=question.weight,
                        type=question.type,
                    )
                )
            for option in question.options:
                existing_o = session.get(Option, option.id)
                if existing_o:
                    existing_o.question_id = question.id
                    existing_o.label_ko = option.label_ko
                    existing_o.type = option.type
                    existing_o.topic_key = option.topic_key
                    existing_o.hard_filter_kind = option.hard_filter_kind
                else:
                    session.add(
                        Option(
                            id=option.id,
                            question_id=question.id,
                            label_ko=option.label_ko,
                            type=option.type,
                            topic_key=option.topic_key,
                            hard_filter_kind=option.hard_filter_kind,
                        )
                    )

        load_grain_csv(session, pipeline.paths.grain_csv)
        nutrient_keys = {nut.key for nut in session.scalars(select(Nutrient)).all()}
        alias_map = {normalize_key(key): normalize_key(value) for key, value in aliases.aliases.items()}

        limit_option_set = None
        if limit_options:
            limit_option_set = {opt.strip() for opt in limit_options.split(",") if opt.strip()}

        email = os.environ.get(pipeline.pubmed.entrez_email_env, "")
        api_key = os.environ.get(pipeline.pubmed.entrez_api_key_env)
        client = PubMedClient(
            email=email,
            api_key=api_key,
            delay_no_key=pipeline.pubmed.request_delay_sec_no_key,
            delay_with_key=pipeline.pubmed.request_delay_sec_with_key,
        )
        pubmed_service = PubMedService(client=client, session=session)

        llm_config = pipeline.llm
        llm_config.enable_llm = llm_config.enable_llm and not skip_llm
        llm = LLMClient(llm_config) if llm_config.enable_llm else None

        for question in questionnaire.questions:
            for option in question.options:
                if option.type != "evidence" or not option.topic_key:
                    continue
                if limit_option_set and option.id not in limit_option_set:
                    continue
                topic = topics.topics[option.topic_key]
                queries = build_queries(templates, topic)
                for query in queries:
                    retmax = limit_papers_per_option or pipeline.pubmed.retmax_per_query
                    pmids = pubmed_service.fetch_and_store(
                        query=query,
                        option_id=option.id,
                        run_id=run_id,
                        retmax=retmax,
                        sort=pipeline.pubmed.sort,
                    )
                    logger.info("Fetched %s papers for option %s", len(pmids), option.id)

        for question in questionnaire.questions:
            for option in question.options:
                if option.type != "evidence" or not option.topic_key:
                    continue
                if limit_option_set and option.id not in limit_option_set:
                    continue
                topic = topics.topics[option.topic_key]
                papers = session.scalars(
                    select(Paper)
                    .join_from(OptionPaper, Paper, OptionPaper.pmid == Paper.pmid)
                    .where(
                        OptionPaper.run_id == run_id,
                        OptionPaper.option_id == option.id,
                    )
                ).all()
                for paper in papers:
                    extract_claims_for_paper(
                        session=session,
                        llm=llm,
                        run_id=run_id,
                        option=option,
                        topic=topic,
                        paper=paper,
                        model_name=pipeline.llm.model,
                        enable_llm=llm_config.enable_llm,
                        nutrient_keys=nutrient_keys,
                        alias_map=alias_map,
                    )

        map_claim_items(session, aliases.aliases)
        aggregate_option_profiles(session, run_id)
        score_grains(session, run_id, pipeline.scoring.nutrient_standardization)

        run.status = "finished"
        run.finished_at = datetime.now(timezone.utc)
        logger.info("Build complete run_id=%s", run_id)


@app.command()
def review(
    config: str = typer.Option(..., "--config"),
    run_id: str = typer.Option(..., "--run-id"),
) -> None:
    setup_logging()
    pipeline = load_pipeline_config(config)
    session_factory = create_engine_and_session(pipeline.paths.output_db)
    with session_scope(session_factory) as session:
        generate_review_report(
            session=session,
            run_id=run_id,
            reports_dir=pipeline.paths.reports_dir,
            min_papers=pipeline.review.min_papers_per_option,
            min_relevant=pipeline.review.min_relevant_papers_per_option,
            max_unmapped_ratio=pipeline.review.max_unmapped_ratio_warn,
            sample_claims=pipeline.review.sample_claims_per_option,
            export_csv=pipeline.review.export_csv,
        )


@app.command()
def run(
    config: str = typer.Option(..., "--config"),
    limit_options: Optional[str] = typer.Option(None, "--limit-options"),
    limit_papers_per_option: Optional[int] = typer.Option(None, "--limit-papers-per-option"),
    skip_llm: bool = typer.Option(False, "--skip-llm"),
    rebuild_db: bool = typer.Option(False, "--rebuild-db"),
) -> None:
    build(
        config=config,
        limit_options=limit_options,
        limit_papers_per_option=limit_papers_per_option,
        skip_llm=skip_llm,
        rebuild_db=rebuild_db,
    )
    pipeline = load_pipeline_config(config)
    session_factory = create_engine_and_session(pipeline.paths.output_db)
    with session_scope(session_factory) as session:
        latest_run = session.execute(select(Run).order_by(Run.started_at.desc())).scalars().first()
        if not latest_run:
            raise typer.Exit(code=1)
        generate_review_report(
            session=session,
            run_id=latest_run.id,
            reports_dir=pipeline.paths.reports_dir,
            min_papers=pipeline.review.min_papers_per_option,
            min_relevant=pipeline.review.min_relevant_papers_per_option,
            max_unmapped_ratio=pipeline.review.max_unmapped_ratio_warn,
            sample_claims=pipeline.review.sample_claims_per_option,
            export_csv=pipeline.review.export_csv,
        )


if __name__ == "__main__":
    app()
