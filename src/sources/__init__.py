from src.sources.adzuna import AdzunaSource
from src.sources.base import SourceAdapter, dedupliquer
from src.sources.jooble import JoobleSource

SOURCES = {"jooble": JoobleSource, "adzuna": AdzunaSource}

__all__ = ["SOURCES", "AdzunaSource", "JoobleSource", "SourceAdapter", "dedupliquer"]
