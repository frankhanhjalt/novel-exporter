"""Base formatter classes."""

from abc import ABC, abstractmethod
from pathlib import Path

from ..parsers.base import Novel


class BaseFormatter(ABC):
    """Abstract base class for output formatters."""

    @abstractmethod
    def format(self, novel: Novel) -> str:
        """Format a novel to string output.

        Args:
            novel: Novel to format

        Returns:
            Formatted string
        """
        pass

    @abstractmethod
    def save(self, novel: Novel, output_path: Path) -> Path:
        """Save formatted novel to file.

        Args:
            novel: Novel to save
            output_path: Output file path

        Returns:
            Path to saved file
        """
        pass
