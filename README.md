# Tab Manager

Browser tab extraction and management CLI for JIRA/Confluence workflow automation.

## Overview

Tab Manager is a standalone CLI tool that extracts browser tab information using `chrome-session-dump` and stores it in a TinyDB database. It's designed to work with thousands of open tabs containing JIRA issues and Confluence pages, helping reduce tab chaos by creating a queryable database of tab metadata.

## Features

- **Browser Tab Extraction**: Wraps `chrome-session-dump` to extract tab data from multiple browser sessions
- **TinyDB Storage**: Stores tab metadata in a local JSON-based database
- **JIRA/Confluence Detection**: Automatically identifies and categorizes JIRA issues and Confluence pages
- **Tab Group Support**: Captures browser tab group information
- **Query Interface**: Simple commands to search and filter stored tabs
- **Discovery Date Tracking**: Records when tabs were first discovered for timeline organization

## Architecture

Tab Manager operates as a standalone tool with no direct dependencies on other CLIs. It's designed to be part of a larger three-component system:

1. **tab-manager** (this tool) - Tab extraction and storage
2. **Orchestration script** - Bridges tab data with content download
3. **atlassian-cli** - Downloads actual JIRA/Confluence content

## Installation

```bash
cd ~/dev/tab-manager
pip install -e .
```

## Usage

### Extract Browser Tabs
```bash
# Extract tabs from all browser sessions
tab-manager extract

# Extract from specific session
tab-manager extract --session-path "/path/to/session"
```

### Query Stored Tabs
```bash
# List all JIRA/Confluence URLs
tab-manager list --type atlassian

# Query by tab group
tab-manager list --group "Project Alpha"

# Find unprocessed tabs
tab-manager list --status discovered
```

### Status Management
```bash
# Mark tabs as processed
tab-manager status --url "https://jira.company.com/browse/PROJ-123" --status downloaded
```

## Configuration

Tab Manager stores its database at `~/.tab-manager/tabs.db` by default. Configuration can be customized via environment variables or config file.

## Dependencies

- `chrome-session-dump` CLI tool for browser session extraction
- Python 3.8+
- TinyDB for local storage
- Typer for CLI interface

## Development

```bash
# Run tests
hatch run test

# Type checking
hatch run types:check

# Coverage report
hatch run cov
```