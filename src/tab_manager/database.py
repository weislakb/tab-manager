"""Database operations for tab management."""

import json
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional

from tinydb import Query, TinyDB
from tinydb.storages import JSONStorage
from tinydb.middlewares import CachingMiddleware

from .models import Tab, TabStatus, TabType, SessionExtraction


class TabDatabase:
    """TinyDB-based storage for browser tabs."""

    def __init__(self, db_path: Optional[Path] = None):
        """Initialize the database.

        Args:
            db_path: Path to the database file. Defaults to ~/.tab-manager/tabs.db
        """
        if db_path is None:
            db_path = Path.home() / ".tab-manager" / "tabs.db"

        # Ensure directory exists
        db_path.parent.mkdir(parents=True, exist_ok=True)

        # Initialize TinyDB with caching for better performance
        self.db = TinyDB(
            db_path,
            storage=CachingMiddleware(JSONStorage),
            indent=2
        )

        # Create separate tables
        self.tabs_table = self.db.table('tabs')
        self.sessions_table = self.db.table('sessions')

    def insert_tab(self, tab: Tab) -> int:
        """Insert a new tab or update existing one.

        Args:
            tab: Tab instance to insert

        Returns:
            Document ID of the inserted/updated tab
        """
        # Check if tab already exists (based on URL)
        Tab = Query()
        existing = self.tabs_table.search(Tab.url == tab.url)

        if existing:
            # Update existing tab (keep original discovery_date, merge groups)
            tab_dict = tab.model_dump()
            # Preserve original discovery date, ensuring it's in ISO format
            original_discovery_date = existing[0]['discovery_date']
            if isinstance(original_discovery_date, str):
                tab_dict['discovery_date'] = original_discovery_date  # Already ISO format
            else:
                tab_dict['discovery_date'] = original_discovery_date.isoformat()  # Convert to ISO

            # Merge groups from existing and new tab
            existing_groups = existing[0].get('groups', [])
            if existing_groups is None:
                existing_groups = []
            new_groups = tab.groups or []
            # Combine and deduplicate groups while preserving order
            merged_groups = existing_groups[:]
            for group in new_groups:
                if group not in merged_groups:
                    merged_groups.append(group)
            tab_dict['groups'] = merged_groups

            self.tabs_table.update(tab_dict, Tab.url == tab.url)
            return existing[0].doc_id
        else:
            # Insert new tab
            tab_dict = tab.model_dump()
            # Convert datetime objects to ISO strings for JSON storage
            tab_dict['discovery_date'] = tab.discovery_date.isoformat()
            return self.tabs_table.insert(tab_dict)

    def get_tab_by_url(self, url: str) -> Optional[Tab]:
        """Retrieve a tab by its URL.

        Args:
            url: The tab URL to search for

        Returns:
            Tab instance if found, None otherwise
        """
        TabQuery = Query()
        result = self.tabs_table.search(TabQuery.url == url)

        if result:
            tab_data = result[0]
            # Convert ISO strings back to datetime objects
            if isinstance(tab_data['discovery_date'], str):
                tab_data['discovery_date'] = datetime.fromisoformat(tab_data['discovery_date'])

            # Handle backward compatibility: migrate old 'group' field to 'groups'
            if 'group' in tab_data and 'groups' not in tab_data:
                group = tab_data.pop('group')
                if group:
                    tab_data['groups'] = [group]
                else:
                    tab_data['groups'] = []

            return Tab(**tab_data)

        return None

    def list_tabs(
        self,
        tab_type: Optional[TabType] = None,
        status: Optional[TabStatus] = None,
        group: Optional[str] = None,
        limit: Optional[int] = None
    ) -> List[Tab]:
        """List tabs with optional filtering.

        Args:
            tab_type: Filter by tab type (JIRA, Confluence, etc)
            status: Filter by processing status
            group: Filter by tab group name
            limit: Maximum number of tabs to return

        Returns:
            List of matching Tab instances
        """
        TabQuery = Query()
        conditions = []

        if tab_type:
            conditions.append(TabQuery.tab_type == tab_type.value)
        if status:
            conditions.append(TabQuery.status == status.value)
        if group:
            # Filter by tabs that have this group in their groups list
            conditions.append(TabQuery.groups.any([group]))

        if conditions:
            # Combine conditions with AND
            query = conditions[0]
            for condition in conditions[1:]:
                query = query & condition
            results = self.tabs_table.search(query)
        else:
            results = self.tabs_table.all()

        # Convert to Tab instances
        tabs = []
        for tab_data in results:
            # Convert ISO strings back to datetime objects
            if isinstance(tab_data['discovery_date'], str):
                tab_data['discovery_date'] = datetime.fromisoformat(tab_data['discovery_date'])

            # Handle backward compatibility: migrate old 'group' field to 'groups'
            if 'group' in tab_data and 'groups' not in tab_data:
                group = tab_data.pop('group')
                if group:
                    tab_data['groups'] = [group]
                else:
                    tab_data['groups'] = []

            tabs.append(Tab(**tab_data))

        # Sort by discovery date (newest first)
        tabs.sort(key=lambda t: t.discovery_date, reverse=True)

        if limit:
            tabs = tabs[:limit]

        return tabs

    def list_atlassian_tabs(
        self,
        status: Optional[TabStatus] = None,
        limit: Optional[int] = None
    ) -> List[Tab]:
        """List only JIRA and Confluence tabs.

        Args:
            status: Filter by processing status
            limit: Maximum number of tabs to return

        Returns:
            List of JIRA and Confluence Tab instances
        """
        TabQuery = Query()
        conditions = [
            (TabQuery.tab_type == TabType.JIRA.value) |
            (TabQuery.tab_type == TabType.CONFLUENCE.value)
        ]

        if status:
            conditions.append(TabQuery.status == status.value)

        query = conditions[0]
        for condition in conditions[1:]:
            query = query & condition

        results = self.tabs_table.search(query)

        # Convert to Tab instances
        tabs = []
        for tab_data in results:
            if isinstance(tab_data['discovery_date'], str):
                tab_data['discovery_date'] = datetime.fromisoformat(tab_data['discovery_date'])

            # Handle backward compatibility: migrate old 'group' field to 'groups'
            if 'group' in tab_data and 'groups' not in tab_data:
                group = tab_data.pop('group')
                if group:
                    tab_data['groups'] = [group]
                else:
                    tab_data['groups'] = []

            tabs.append(Tab(**tab_data))

        tabs.sort(key=lambda t: t.discovery_date, reverse=True)

        if limit:
            tabs = tabs[:limit]

        return tabs

    def update_tab_status(self, url: str, status: TabStatus) -> bool:
        """Update the status of a tab.

        Args:
            url: URL of the tab to update
            status: New status to set

        Returns:
            True if tab was found and updated, False otherwise
        """
        TabQuery = Query()
        result = self.tabs_table.update(
            {'status': status.value},
            TabQuery.url == url
        )
        return len(result) > 0

    def bulk_update_tab_status(self, urls: List[str], status: TabStatus) -> int:
        """Update the status of multiple tabs efficiently.

        Args:
            urls: List of URLs to update
            status: New status to set

        Returns:
            Number of tabs successfully updated
        """
        TabQuery = Query()
        updated_count = 0
        for url in urls:
            result = self.tabs_table.update(
                {'status': status.value},
                TabQuery.url == url
            )
            if result:
                updated_count += 1
        return updated_count

    def get_stats(self) -> Dict[str, int]:
        """Get database statistics.

        Returns:
            Dictionary with count statistics
        """
        total_tabs = len(self.tabs_table)

        # Count by type
        jira_count = len(self.tabs_table.search(Query().tab_type == TabType.JIRA.value))
        confluence_count = len(self.tabs_table.search(Query().tab_type == TabType.CONFLUENCE.value))
        other_count = len(self.tabs_table.search(Query().tab_type == TabType.OTHER.value))

        # Count by status
        discovered_count = len(self.tabs_table.search(Query().status == TabStatus.DISCOVERED.value))
        processed_count = len(self.tabs_table.search(Query().status == TabStatus.PROCESSED.value))

        return {
            'total_tabs': total_tabs,
            'jira_tabs': jira_count,
            'confluence_tabs': confluence_count,
            'other_tabs': other_count,
            'atlassian_tabs': jira_count + confluence_count,
            'discovered': discovered_count,
            'processed': processed_count,
        }

    def record_session_extraction(self, extraction: SessionExtraction) -> int:
        """Record metadata about a session extraction.

        Args:
            extraction: SessionExtraction instance to record

        Returns:
            Document ID of the recorded extraction
        """
        extraction_dict = extraction.model_dump()
        extraction_dict['extraction_date'] = extraction.extraction_date.isoformat()
        return self.sessions_table.insert(extraction_dict)

    def close(self):
        """Close the database connection."""
        self.db.close()