"""Discover biomedical citations using NCBI ESearch and EFetch."""

from __future__ import annotations

import json
import os
import xml.etree.ElementTree as ET
from urllib.parse import urlencode

from papers.fetch import FetchError, fetch_bytes


def _request(endpoint: str, mailto: str, **params: str) -> bytes:
    params.update(db="pubmed", tool="paperfetch", email=mailto)
    if key := os.environ.get("NCBI_API_KEY", "").strip():
        params["api_key"] = key
    url = f"https://eutils.ncbi.nlm.nih.gov/entrez/eutils/{endpoint}.fcgi?"
    try:
        return fetch_bytes(url + urlencode(params), mailto)
    except FetchError:
        # Transport exceptions can include the URL, email and API key.
        raise ValueError(f"PubMed {endpoint} request failed. Try again later.") from None


def _text(node: ET.Element | None) -> str:
    return "".join(node.itertext()).strip() if node is not None else ""


def _citation(record: ET.Element) -> dict:
    if record.tag == "PubmedBookArticle":
        article = record.find("BookDocument")
        pmid = record.findtext("BookDocument/PMID")
        source = "Book/BookTitle"
        id_path = "BookDocument/ArticleIdList/ArticleId"
    else:
        article = record.find("MedlineCitation/Article")
        pmid = record.findtext("MedlineCitation/PMID")
        source = "Journal/Title"
        id_path = "PubmedData/ArticleIdList/ArticleId"
    if article is None or not pmid:
        raise ValueError("PubMed returned an incomplete citation.")
    ids = {node.get("IdType"): _text(node) for node in record.findall(id_path)}
    sections = []
    for node in article.findall("Abstract/AbstractText"):
        body = _text(node)
        if body:
            label = node.get("Label")
            sections.append(f"{label}: {body}" if label else body)
    return {
        "pmid": pmid,
        "doi": ids.get("doi") or None,
        "pmcid": ids.get("pmc") or None,
        "title": _text(article.find("ArticleTitle")) or _text(article.find(source)),
        "source": _text(article.find(source)),
        "abstract": "\n".join(sections) or None,
    }


def search(query: str, limit: int, mailto: str) -> dict:
    if not query.strip() or not 1 <= limit <= 100:
        raise ValueError("Provide a PubMed query and a limit between 1 and 100.")
    raw = _request(
        "esearch", mailto, term=query, retmode="json", sort="relevance", retmax=str(limit)
    )
    try:
        result = json.loads(raw)["esearchresult"]
        ids = result["idlist"]
        total = int(result["count"])
        if not isinstance(ids, list) or any(not isinstance(i, str) or not i.isdigit() for i in ids):
            raise ValueError
    except (KeyError, TypeError, ValueError):
        raise ValueError("PubMed returned an invalid search response.") from None
    if result.get("errorlist") or result.get("ERROR"):
        raise ValueError(f"PubMed query error: {result.get('errorlist') or result['ERROR']}")
    citations = {}
    if ids:
        raw = _request("efetch", mailto, id=",".join(ids), retmode="xml")
        try:
            root = ET.fromstring(raw)
        except ET.ParseError:
            raise ValueError("PubMed returned invalid citation XML.") from None
        for record in root:
            if record.tag in ("PubmedArticle", "PubmedBookArticle"):
                citation = _citation(record)
                citations[citation["pmid"]] = citation
        if any(pmid not in citations for pmid in ids):
            raise ValueError("PubMed returned incomplete search results. Try again later.")
    return {"query": query, "total": total, "results": [citations[pmid] for pmid in ids]}
