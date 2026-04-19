"""Browser session extraction using chrome-session-dump."""

import json
import shutil
import subprocess
from datetime import datetime
from pathlib import Path
from typing import List, Optional, Tuple

from .models import Tab, SessionExtraction, TabType


class SessionExtractor:
    """Extracts browser tab data using chrome-session-dump CLI."""

    def __init__(
        self,
        chrome_session_dump_cmd: str = "chrome-session-dump",
        inbox_dir: Optional[Path] = None,
    ):
        """Initialize the extractor.

        Args:
            chrome_session_dump_cmd: Command to run chrome-session-dump
            inbox_dir: Directory to save raw extraction output (defaults to ~/tabs_inbox)
        """
        self.chrome_session_dump_cmd = chrome_session_dump_cmd
        self.inbox_dir = inbox_dir or Path.home() / "tabs_inbox"

    def extract_session(self, session_path: str) -> Tuple[List[Tab], SessionExtraction]:
        """Extract tabs from a browser session.

        Args:
            session_path: Path to the browser session file

        Returns:
            Tuple of (list of tabs, extraction metadata)
        """
        tabs = []
        success = True
        error_message = None

        try:
            # Build the chrome-session-dump command
            # Use tab-separated fields with newline between records
            format_string = "%t\t%u\t%g\n"

            cmd = [
                self.chrome_session_dump_cmd,
                "-printf",
                format_string,
                session_path,
            ]

            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=30,
            )

            if result.returncode != 0:
                success = False
                error_message = f"chrome-session-dump failed: {result.stderr}"
            else:
                tabs = self._parse_output(result.stdout, session_path)
                self._save_to_inbox(tabs, session_path)

        except subprocess.TimeoutExpired:
            success = False
            error_message = "chrome-session-dump timed out after 30 seconds"
        except FileNotFoundError:
            success = False
            error_message = f"chrome-session-dump not found. Please install it or check PATH."
        except Exception as e:
            success = False
            error_message = f"Unexpected error: {str(e)}"

        # Count Atlassian tabs
        atlassian_count = sum(1 for tab in tabs if tab.is_atlassian())

        # Create extraction metadata
        extraction = SessionExtraction(
            session_path=session_path,
            tabs_found=len(tabs),
            atlassian_tabs=atlassian_count,
            success=success,
            error_message=error_message
        )

        return tabs, extraction

    def _parse_output(self, output: str, session_path: str) -> List[Tab]:
        """Parse chrome-session-dump output into Tab objects.

        Args:
            output: Raw output from chrome-session-dump (tab-separated, newline-delimited)
            session_path: Path to the session file

        Returns:
            List of Tab objects
        """
        tabs = []

        if not output.strip():
            return tabs

        for line in output.strip().split("\n"):
            parts = line.split("\t")
            if len(parts) < 2:
                continue

            title = parts[0].strip() or "Untitled"
            url = parts[1].strip()
            group = parts[2].strip() if len(parts) > 2 else ""
            groups = [group] if group else []

            # Skip empty or invalid URLs
            if not url or not url.startswith(("http://", "https://")):
                continue

            tab = Tab(
                title=title,
                url=url,
                groups=groups,
                tab_type=Tab._classify_url(url),
                session_path=session_path,
            )
            tabs.append(tab)

        return tabs

    def find_browser_sessions(self, browser_type: str = "edge") -> List[str]:
        """Find browser session files.

        Args:
            browser_type: Type of browser ('edge', 'chrome', etc.)

        Returns:
            List of session file paths
        """
        session_paths = []

        if browser_type.lower() == "edge":
            # Microsoft Edge session paths
            base_paths = [
                Path.home() / "Library/Application Support/Microsoft Edge/Default/Sessions",
                Path.home() / "Library/Application Support/Microsoft Edge/Profile 1/Sessions",
                Path.home() / "Library/Application Support/Microsoft Edge/Profile 2/Sessions",
            ]
        elif browser_type.lower() == "chrome":
            # Google Chrome session paths
            base_paths = [
                Path.home() / "Library/Application Support/Google/Chrome/Default/Sessions",
                Path.home() / "Library/Application Support/Google/Chrome/Profile 1/Sessions",
                Path.home() / "Library/Application Support/Google/Chrome/Profile 2/Sessions",
            ]
        else:
            return session_paths

        for base_path in base_paths:
            if base_path.exists() and base_path.is_dir():
                # Find all session files
                for session_file in base_path.glob("Session_*"):
                    if session_file.is_file():
                        session_paths.append(str(session_file))

        return sorted(session_paths)

    def check_chrome_session_dump(self) -> bool:
        """Check if chrome-session-dump is available.

        Returns:
            True if chrome-session-dump is available, False otherwise
        """
        return shutil.which(self.chrome_session_dump_cmd) is not None

    def _save_to_inbox(self, tabs: List[Tab], session_path: str) -> Optional[Path]:
        """Save extracted tabs to inbox directory as JSON.

        Args:
            tabs: List of extracted Tab objects
            session_path: Path to the original session file

        Returns:
            Path to saved file, or None if no tabs to save
        """
        if not tabs:
            return None

        self.inbox_dir.mkdir(parents=True, exist_ok=True)

        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        session_name = Path(session_path).name
        filename = f"{timestamp}_{session_name}.json"
        output_path = self.inbox_dir / filename

        # Convert tabs to JSON-serializable format with proper escaping
        data = [
            {"title": tab.title, "url": tab.url, "group": tab.groups[0] if tab.groups else ""}
            for tab in tabs
        ]

        with open(output_path, "w") as f:
            json.dump(data, f, indent=2)

        return output_path