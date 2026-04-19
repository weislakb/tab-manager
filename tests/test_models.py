"""Tests for tab_manager.models."""

import pytest

from tab_manager.models import Tab, TabStatus, TabType


class TestTab:
    def test_create_jira_tab(self):
        tab = Tab(
            title="PROJ-123",
            url="https://jira.example.com/browse/PROJ-123",
            tab_type=TabType.JIRA,
        )
        assert tab.title == "PROJ-123"
        assert tab.tab_type == TabType.JIRA
        assert tab.status == TabStatus.DISCOVERED
        assert tab.groups == []

    def test_create_confluence_tab(self):
        tab = Tab(
            title="My Page",
            url="https://confluence.example.com/display/SPACE/My+Page",
            tab_type=TabType.CONFLUENCE,
        )
        assert tab.tab_type == TabType.CONFLUENCE
        assert tab.is_atlassian()

    def test_classify_url_github(self):
        tab = Tab(
            title="Repo",
            url="https://github.com/user/repo",
            tab_type=TabType.GITHUB,
        )
        assert tab.tab_type == TabType.GITHUB
        assert not tab.is_atlassian()

    def test_url_validation_rejects_invalid(self):
        with pytest.raises(ValueError, match="URL must start with"):
            Tab(title="Bad", url="ftp://example.com", tab_type=TabType.OTHER)

    def test_title_strips_whitespace(self):
        tab = Tab(
            title="  Hello  ",
            url="https://example.com",
            tab_type=TabType.OTHER,
        )
        assert tab.title == "Hello"

    def test_get_issue_key(self):
        tab = Tab(
            title="PROJ-456",
            url="https://jira.example.com/browse/PROJ-456",
            tab_type=TabType.JIRA,
        )
        assert tab.get_issue_key() == "PROJ-456"

    def test_get_issue_key_returns_none_for_non_jira(self):
        tab = Tab(
            title="Page",
            url="https://example.com/page",
            tab_type=TabType.OTHER,
        )
        assert tab.get_issue_key() is None

    def test_backward_compat_group_to_groups(self):
        tab = Tab(
            title="Test",
            url="https://example.com",
            tab_type=TabType.OTHER,
            group="my-group",
        )
        assert tab.groups == ["my-group"]

    def test_classify_url_zerohedge(self):
        result = Tab._classify_url("https://www.zerohedge.com/markets/article")
        assert result == TabType.ZEROHEDGE

    def test_classify_url_other(self):
        result = Tab._classify_url("https://www.google.com")
        assert result == TabType.OTHER
