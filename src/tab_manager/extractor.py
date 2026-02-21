"""Browser session extraction using chrome-session-dump."""

import json
import subprocess
from pathlib import Path
from typing import List, Optional, Tuple

from .models import Tab, SessionExtraction, TabType


class SessionExtractor:
    """Extracts browser tab data using chrome-session-dump CLI."""

    def __init__(self, chrome_session_dump_cmd: str = "chrome-session-dump"):
        """Initialize the extractor.

        Args:
            chrome_session_dump_cmd: Command to run chrome-session-dump
        """
        self.chrome_session_dump_cmd = chrome_session_dump_cmd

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
            # Format: title, URL, group with JSON structure
            format_string = '{"title":"%t","url":"%u","group":"%g"},'

            cmd = [
                self.chrome_session_dump_cmd,
                "-printf", format_string,
                session_path
            ]

            # Execute the command
            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=30  # 30 second timeout
            )

            if result.returncode != 0:
                success = False
                error_message = f"chrome-session-dump failed: {result.stderr}"
            else:
                tabs = self._parse_output(result.stdout, session_path)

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
            output: Raw output from chrome-session-dump
            session_path: Path to the session file

        Returns:
            List of Tab objects
        """
        tabs = []

        if not output.strip():
            return tabs

        # The output is comma-separated JSON objects, but not a valid JSON array
        # We need to wrap it in brackets and remove the trailing comma
        json_output = "[" + output.rstrip().rstrip(',') + "]"

        try:
            tab_data_list = json.loads(json_output)

            for tab_data in tab_data_list:
                try:
                    # Clean up the data
                    title = tab_data.get('title', '').strip() or "Untitled"
                    url = tab_data.get('url', '').strip()
                    group = tab_data.get('group', '').strip()
                    groups = [group] if group else []

                    # Skip empty URLs
                    if not url or not url.startswith(('http://', 'https://')):
                        continue

                    # Create Tab object
                    tab = Tab(
                        title=title,
                        url=url,
                        groups=groups,
                        tab_type=Tab._classify_url(url),
                        session_path=session_path
                    )

                    tabs.append(tab)

                except (ValueError, TypeError) as e:
                    # Skip malformed tab data
                    continue

        except json.JSONDecodeError as e:
            # If JSON parsing fails, try line-by-line parsing as fallback
            tabs = self._parse_output_fallback(output, session_path)

        return tabs

    def _parse_output_fallback(self, output: str, session_path: str) -> List[Tab]:
        """Fallback parser for when JSON parsing fails.

        Args:
            output: Raw output from chrome-session-dump
            session_path: Path to the session file

        Returns:
            List of Tab objects
        """
        tabs = []
        lines = output.strip().split('\n')

        for line in lines:
            line = line.strip().rstrip(',')
            if not line:
                continue

            try:
                tab_data = json.loads(line)
                title = tab_data.get('title', '').strip() or "Untitled"
                url = tab_data.get('url', '').strip()
                group = tab_data.get('group', '').strip()
                groups = [group] if group else []

                if url and url.startswith(('http://', 'https://')):
                    tab = Tab(
                        title=title,
                        url=url,
                        groups=groups,
                        tab_type=Tab._classify_url(url),
                        session_path=session_path
                    )
                    tabs.append(tab)

            except json.JSONDecodeError:
                continue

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
        try:
            result = subprocess.run(
                [self.chrome_session_dump_cmd, "--help"],
                capture_output=True,
                timeout=5
            )
            return result.returncode == 0
        except (subprocess.TimeoutExpired, FileNotFoundError):
            return False