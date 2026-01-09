from __future__ import annotations

import logging
import os
import time
from datetime import datetime, timezone
from typing import Iterable, List

from Bio import Entrez
from sqlalchemy import select
from sqlalchemy.orm import Session
from tenacity import retry, stop_after_attempt, wait_exponential

from grain_pipeline.models import OptionPaper, Paper
from grain_pipeline.utils import chunk_list

logger = logging.getLogger(__name__)


class PubMedClient:
    def __init__(self, email: str, api_key: str | None, delay_no_key: float, delay_with_key: float) -> None:
        if not email:
            raise ValueError("NCBI email is required for Entrez")
        Entrez.email = email
        if api_key:
            Entrez.api_key = api_key
            self.delay = delay_with_key
        else:
            self.delay = delay_no_key

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=1, max=10))
    def search(self, query: str, retmax: int, sort: str) -> List[str]:
        with Entrez.esearch(db="pubmed", term=query, retmax=retmax, sort=sort) as handle:
            result = Entrez.read(handle)
        time.sleep(self.delay)
        return result.get("IdList", [])

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=1, max=10))
    def fetch(self, pmids: List[str]) -> list:
        with Entrez.efetch(db="pubmed", id=",".join(pmids), rettype="abstract", retmode="xml") as handle:
            result = Entrez.read(handle)
        time.sleep(self.delay)
        return result.get("PubmedArticle", [])


class PubMedService:
    def __init__(self, client: PubMedClient, session: Session) -> None:
        self.client = client
        self.session = session

    def fetch_and_store(self, query: str, option_id: str, run_id: str, retmax: int, sort: str) -> List[str]:
        pmids = self.client.search(query=query, retmax=retmax, sort=sort)
        if not pmids:
            return []
        for batch in chunk_list(pmids, 50):
            articles = self.client.fetch(batch)
            for article in articles:
                self._store_article(article)
        self.session.flush()
        for rank, pmid in enumerate(pmids, start=1):
            existing = self.session.scalar(
                select(OptionPaper).where(
                    OptionPaper.run_id == run_id,
                    OptionPaper.option_id == option_id,
                    OptionPaper.pmid == pmid,
                )
            )
            if existing:
                continue
            self.session.add(
                OptionPaper(
                    run_id=run_id,
                    option_id=option_id,
                    pmid=pmid,
                    query_used=query,
                    rank=rank,
                    retrieved_at=datetime.now(timezone.utc),
                )
            )
        return pmids

    def _store_article(self, article: dict) -> None:
        medline = article.get("MedlineCitation", {})
        pmid = str(medline.get("PMID", ""))
        article_data = medline.get("Article", {})
        title = article_data.get("ArticleTitle")
        abstract = None
        if abstract_section := article_data.get("Abstract"):
            abstract_texts = abstract_section.get("AbstractText", [])
            abstract = " ".join(str(text) for text in abstract_texts)
        journal = None
        year = None
        if journal_info := article_data.get("Journal"):
            journal = journal_info.get("Title")
            if journal_issue := journal_info.get("JournalIssue"):
                if pub_date := journal_issue.get("PubDate"):
                    year = pub_date.get("Year")
        publication_types = article_data.get("PublicationTypeList")
        if publication_types is not None:
            publication_types = ", ".join(str(item) for item in publication_types)
        url = f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/"
        existing = self.session.get(Paper, pmid)
        if existing:
            existing.title = title
            existing.abstract = abstract
            existing.journal = journal
            existing.year = year
            existing.publication_types = publication_types
            existing.url = url
            return
        self.session.add(
            Paper(
                pmid=pmid,
                title=title,
                abstract=abstract,
                journal=journal,
                year=year,
                publication_types=publication_types,
                url=url,
            )
        )
