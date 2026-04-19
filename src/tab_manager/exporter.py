"""Export tabs to various formats."""

from pathlib import Path
from typing import List, Optional

from .database import TabDatabase
from .models import Tab, TabType, TabStatus


DEFAULT_CHUNK_SIZE = 500


class TabExporter:
    """Export tabs to plain text files with optional chunking."""

    def __init__(
        self,
        db: Optional[TabDatabase] = None,
        chunk_size: int = DEFAULT_CHUNK_SIZE
    ):
        """Initialize the exporter.

        Args:
            db: TabDatabase instance. If not provided, creates a new one.
            chunk_size: Maximum number of URLs per output file. Default is 500.
        """
        self.db = db if db is not None else TabDatabase()
        self.chunk_size = chunk_size
        self._owns_db = db is None

    def export_urls(
        self,
        output_path: Path,
        tab_type: Optional[TabType] = None,
        status: Optional[TabStatus] = None,
        group: Optional[str] = None,
    ) -> List[Path]:
        """Export tab URLs to plain text file(s).

        Args:
            output_path: Base path for output file(s). If chunking produces
                multiple files, they will be named with _001, _002, etc. suffixes.
            tab_type: Optional filter by tab type.
            status: Optional filter by status.
            group: Optional filter by group name.

        Returns:
            List of paths to the created output files.
        """
        # Get tabs from database
        if tab_type in (TabType.JIRA, TabType.CONFLUENCE) or tab_type is None:
            tabs = self.db.list_tabs(tab_type=tab_type, status=status, group=group)
        else:
            tabs = self.db.list_tabs(tab_type=tab_type, status=status, group=group)

        # Extract URLs
        urls = [tab.url for tab in tabs]

        return self._write_chunked_urls(urls, output_path)

    def export_urls_from_tabs(
        self,
        tabs: List[Tab],
        output_path: Path,
    ) -> List[Path]:
        """Export URLs from a provided list of tabs.

        Args:
            tabs: List of Tab objects to export.
            output_path: Base path for output file(s).

        Returns:
            List of paths to the created output files.
        """
        urls = [tab.url for tab in tabs]
        return self._write_chunked_urls(urls, output_path)

    def _write_chunked_urls(
        self,
        urls: List[str],
        output_path: Path,
    ) -> List[Path]:
        """Write URLs to file(s) with chunking.

        Args:
            urls: List of URLs to write.
            output_path: Base path for output file(s).

        Returns:
            List of paths to the created output files.
        """
        if not urls:
            return []

        # Ensure parent directory exists
        output_path.parent.mkdir(parents=True, exist_ok=True)

        # Calculate number of chunks needed
        total_urls = len(urls)
        num_chunks = (total_urls + self.chunk_size - 1) // self.chunk_size

        output_files = []

        if num_chunks == 1:
            # Single file, no chunking needed
            self._write_url_file(urls, output_path)
            output_files.append(output_path)
        else:
            # Multiple chunks - add numeric suffixes
            stem = output_path.stem
            suffix = output_path.suffix or ".txt"

            for chunk_idx in range(num_chunks):
                start_idx = chunk_idx * self.chunk_size
                end_idx = min(start_idx + self.chunk_size, total_urls)
                chunk_urls = urls[start_idx:end_idx]

                # Create chunked filename: name_001.txt, name_002.txt, etc.
                chunk_filename = f"{stem}_{chunk_idx + 1:03d}{suffix}"
                chunk_path = output_path.parent / chunk_filename

                self._write_url_file(chunk_urls, chunk_path)
                output_files.append(chunk_path)

        return output_files

    def _write_url_file(self, urls: List[str], path: Path) -> None:
        """Write URLs to a single file, one per line.

        Args:
            urls: List of URLs to write.
            path: Path to write to.
        """
        with open(path, 'w') as f:
            for url in urls:
                f.write(url + '\n')

    def close(self) -> None:
        """Close the database connection if we own it."""
        if self._owns_db:
            self.db.close()
