"""Data models for tab management."""

from datetime import datetime
from enum import Enum
from typing import List, Optional
from urllib.parse import urlparse

from pydantic import BaseModel, Field, field_validator


class TabStatus(str, Enum):
    """Status of a tab in the intake pipeline."""
    DISCOVERED = "discovered"
    PROCESSED = "processed"


class TabType(str, Enum):
    """Type of tab based on URL analysis."""
    JIRA = "jira"
    CONFLUENCE = "confluence"
    ZEROHEDGE = "zerohedge"
    GITHUB = "github"
    OTHER = "other"


class Tab(BaseModel):
    """A browser tab with metadata."""

    title: str = Field(..., description="The tab title")
    url: str = Field(..., description="The tab URL")
    groups: List[str] = Field(default_factory=list, description="Tab group names if in groups")
    tab_type: TabType = Field(..., description="Type of tab (JIRA, Confluence, etc)")
    status: TabStatus = Field(default=TabStatus.DISCOVERED, description="Processing status")
    discovery_date: datetime = Field(default_factory=datetime.now, description="When this tab was first discovered")
    session_path: Optional[str] = Field(None, description="Browser session path where this tab was found")

    @field_validator('url')
    @classmethod
    def validate_url(cls, v: str) -> str:
        """Validate and normalize URL."""
        if not v.startswith(('http://', 'https://')):
            raise ValueError('URL must start with http:// or https://')
        return v.strip()

    @field_validator('title')
    @classmethod
    def validate_title(cls, v: str) -> str:
        """Validate and clean title."""
        return v.strip() or "Untitled"

    def __init__(self, **data):
        # Handle backward compatibility: convert old 'group' field to 'groups' list
        if 'group' in data and 'groups' not in data:
            group = data.pop('group')
            if group:
                data['groups'] = [group]
            else:
                data['groups'] = []
        super().__init__(**data)

    def __post_init__(self):
        """Set tab_type based on URL analysis."""
        if not hasattr(self, 'tab_type'):
            self.tab_type = self._classify_url(self.url)

    @staticmethod
    def _classify_url(url: str) -> TabType:
        """Classify tab type based on URL patterns."""
        try:
            parsed = urlparse(url.lower())
            domain = parsed.netloc
            path = parsed.path

            # JIRA patterns - check domain OR path for jira/atlassian keywords
            jira_in_domain = any(keyword in domain for keyword in ['jira', 'atlassian', 'ibjira'])
            jira_in_path = any(keyword in path for keyword in ['jira', 'atlassian', 'ibjira'])
            if (jira_in_domain or jira_in_path) and '/browse/' in path:
                return TabType.JIRA

            # Confluence patterns - check domain OR path for confluence/atlassian keywords
            confluence_in_domain = any(keyword in domain for keyword in ['confluence', 'atlassian', 'ibconfluence'])
            confluence_in_path = any(keyword in path for keyword in ['confluence', 'atlassian', 'ibconfluence'])
            if (confluence_in_domain or confluence_in_path) and ('/display/' in path or '/spaces/' in path):
                return TabType.CONFLUENCE

            # ZeroHedge
            if 'zerohedge.com' in domain:
                return TabType.ZEROHEDGE

            # GitHub
            if 'github.com' in domain:
                return TabType.GITHUB

            return TabType.OTHER

        except Exception:
            return TabType.OTHER

    def is_atlassian(self) -> bool:
        """Check if this tab is a JIRA or Confluence page."""
        return self.tab_type in (TabType.JIRA, TabType.CONFLUENCE)

    def get_issue_key(self) -> Optional[str]:
        """Extract JIRA issue key from URL if this is a JIRA tab."""
        if self.tab_type != TabType.JIRA:
            return None

        try:
            parsed = urlparse(self.url)
            path_parts = parsed.path.split('/')

            # Look for /browse/ISSUE-123 pattern
            if 'browse' in path_parts:
                browse_index = path_parts.index('browse')
                if browse_index + 1 < len(path_parts):
                    return path_parts[browse_index + 1]

            return None
        except (ValueError, IndexError):
            return None

    def get_confluence_page_id(self) -> Optional[str]:
        """Extract Confluence page ID from URL if this is a Confluence tab."""
        if self.tab_type != TabType.CONFLUENCE:
            return None

        try:
            parsed = urlparse(self.url)

            # Look for pageId parameter
            if 'pageId=' in parsed.query:
                for param in parsed.query.split('&'):
                    if param.startswith('pageId='):
                        return param.split('=')[1]

            # Look for /display/SPACE/Page+Title pattern
            path_parts = parsed.path.split('/')
            if 'display' in path_parts and len(path_parts) >= 4:
                return path_parts[3]  # Page title part

            return None
        except (ValueError, IndexError):
            return None


class SessionExtraction(BaseModel):
    """Metadata about a browser session extraction."""

    session_path: str = Field(..., description="Path to the browser session")
    extraction_date: datetime = Field(default_factory=datetime.now)
    tabs_found: int = Field(..., description="Number of tabs found")
    atlassian_tabs: int = Field(..., description="Number of JIRA/Confluence tabs found")
    success: bool = Field(..., description="Whether extraction was successful")
    error_message: Optional[str] = Field(None, description="Error message if extraction failed")