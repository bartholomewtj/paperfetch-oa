import json
from urllib.parse import parse_qs, urlsplit

import pytest

from papers import cli, pubmed
from papers.fetch import FetchError


def test_search_keeps_rank_and_pmid_only_records(monkeypatch, capsys):
    monkeypatch.setenv("PAPERS_MAILTO", "test@example.org")
    monkeypatch.setenv("NCBI_API_KEY", "example-key")

    def fetch(url, mailto):
        params = parse_qs(urlsplit(url).query)
        assert params["api_key"] == ["example-key"]
        if "esearch.fcgi" in url:
            assert params["term"] == ["memory & learning"]
            assert params["retmax"] == ["2"]
            return b'{"esearchresult":{"count":"42","idlist":["2","1"]}}'
        assert params["id"] == ["2,1"]
        return b"""<PubmedArticleSet><PubmedArticle><MedlineCitation><PMID>1</PMID>
          <Article><ArticleTitle>One <i>study</i></ArticleTitle><Abstract>
          <AbstractText Label="RESULTS">Example</AbstractText></Abstract></Article>
          </MedlineCitation><PubmedData><ArticleIdList><ArticleId IdType="doi">10.1/demo</ArticleId>
          </ArticleIdList></PubmedData></PubmedArticle><PubmedBookArticle><BookDocument>
          <PMID>2</PMID><Book><BookTitle>A book</BookTitle></Book>
          </BookDocument></PubmedBookArticle></PubmedArticleSet>"""

    monkeypatch.setattr(pubmed, "fetch_bytes", fetch)
    assert cli.main(["search", "memory & learning", "--limit", "2"]) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["total"] == 42
    book, paper = result["results"]
    assert (book["pmid"], book["title"], book["doi"], book["abstract"]) == (
        "2",
        "A book",
        None,
        None,
    )
    assert (paper["title"], paper["doi"], paper["abstract"]) == (
        "One study",
        "10.1/demo",
        "RESULTS: Example",
    )


def test_empty_search_skips_fetch(monkeypatch):
    def fetch(url, mailto):
        assert "esearch.fcgi" in url
        return b'{"esearchresult":{"count":"0","idlist":[]}}'

    monkeypatch.setattr(pubmed, "fetch_bytes", fetch)
    assert pubmed.search("rare phrase", 10, "test@example.org")["results"] == []


@pytest.mark.parametrize(
    "response", [b"{}", b"not JSON", b'{"esearchresult":{"count":"1","idlist":["1"]}}']
)
def test_bad_or_incomplete_response(monkeypatch, response):
    monkeypatch.setattr(
        pubmed,
        "fetch_bytes",
        lambda url, _: response if "esearch" in url else b"<PubmedArticleSet/>",
    )
    with pytest.raises(ValueError, match="PubMed"):
        pubmed.search("education", 1, "test@example.org")


def test_errors_hide_request_credentials(monkeypatch, capsys):
    monkeypatch.setenv("PAPERS_MAILTO", "test@example.org")

    def fail(url, mailto):
        raise FetchError(url)

    monkeypatch.setattr(pubmed, "fetch_bytes", fail)
    assert cli.main(["search", "education"]) == 1
    output = capsys.readouterr()
    assert not output.out and "request failed" in output.err and "example.org" not in output.err
