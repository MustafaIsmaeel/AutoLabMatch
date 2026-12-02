"""Multi-source academic professor and paper discovery."""

from autolabmatch.discovery.aggregator import DiscoveryResult, discover_labs
from autolabmatch.discovery.arxiv import ArxivClient
from autolabmatch.discovery.http import HttpClient
from autolabmatch.discovery.openalex import OpenAlexClient, reconstruct_abstract
from autolabmatch.discovery.semantic_scholar import SemanticScholarClient

__all__ = [
    "ArxivClient",
    "DiscoveryResult",
    "HttpClient",
    "OpenAlexClient",
    "SemanticScholarClient",
    "discover_labs",
    "reconstruct_abstract",
]
