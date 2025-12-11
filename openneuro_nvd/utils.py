"""Utility functions for the OpenNeuro Niivue generator."""

import json
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Set
import hashlib


def load_json_file(file_path: Path) -> Dict[str, Any]:
    """Load and parse a JSON file.

    Args:
        file_path: Path to the JSON file

    Returns:
        Parsed JSON as dictionary

    Raises:
        ValueError: If JSON is invalid
        FileNotFoundError: If file doesn't exist
    """
    with open(file_path, 'r', encoding='utf-8') as f:
        try:
            return json.load(f)
        except json.JSONDecodeError as e:
            raise ValueError(f"Invalid JSON in {file_path}: {e}")


def save_json_file(data: Dict[str, Any], file_path: Path, indent: int = 2) -> None:
    """Save data to a JSON file.

    Args:
        data: Dictionary to save
        file_path: Path where to save the file
        indent: JSON indentation level (default: 2)
    """
    file_path.parent.mkdir(parents=True, exist_ok=True)
    with open(file_path, 'w', encoding='utf-8') as f:
        json.dump(data, f, indent=indent, ensure_ascii=False)


def extract_jinja2_variables(template_str: str) -> Set[str]:
    """Extract all Jinja2 variable references from a template string.

    This includes {{ variable }}, {{ obj.attr }}, {{ obj['key'] }}, etc.

    Args:
        template_str: Template string containing Jinja2 syntax

    Returns:
        Set of variable names (top-level only)
    """
    variables = set()

    # Pattern for {{ variable }} or {{ variable.attr }} or {{ variable['key'] }}
    var_pattern = r'\{\{\s*([a-zA-Z_][a-zA-Z0-9_]*)'

    # Pattern for {% for var in collection %}
    for_pattern = r'\{%\s*for\s+\w+\s+in\s+([a-zA-Z_][a-zA-Z0-9_]*)'

    # Pattern for {% if condition %}
    if_pattern = r'\{%\s*if\s+([a-zA-Z_][a-zA-Z0-9_]*)'

    for pattern in [var_pattern, for_pattern, if_pattern]:
        matches = re.finditer(pattern, template_str)
        for match in matches:
            var_name = match.group(1)
            # Exclude Jinja2 keywords
            if var_name not in {'for', 'if', 'else', 'elif', 'endif', 'endfor', 'in', 'not', 'and', 'or'}:
                variables.add(var_name)

    return variables


def get_cache_key(dataset_id: str, version: Optional[str], query_type: str) -> str:
    """Generate a cache key for GraphQL queries.

    Args:
        dataset_id: Dataset identifier
        version: Dataset version (or None for latest)
        query_type: Type of query (e.g., 'metadata', 'files')

    Returns:
        Cache key string
    """
    key_parts = [dataset_id, version or 'latest', query_type]
    key_str = ':'.join(key_parts)
    return hashlib.md5(key_str.encode()).hexdigest()


def normalize_path(path: str) -> str:
    """Normalize a file path for consistency.

    Args:
        path: File path string

    Returns:
        Normalized path string
    """
    # Remove leading/trailing slashes
    path = path.strip('/')
    # Normalize multiple slashes
    path = re.sub(r'/+', '/', path)
    return path


def match_pattern(name: str, pattern: str) -> bool:
    """Check if a name matches a glob-style pattern.

    Args:
        name: Name to check
        pattern: Pattern with * wildcards

    Returns:
        True if name matches pattern
    """
    # Convert glob pattern to regex
    regex_pattern = pattern.replace('*', '.*').replace('?', '.')
    regex_pattern = f'^{regex_pattern}$'
    return bool(re.match(regex_pattern, name))


def parse_subject_id(path: str) -> Optional[str]:
    """Extract subject ID from a path.

    Args:
        path: File or directory path

    Returns:
        Subject ID (e.g., 'sub-01') or None if not found
    """
    match = re.search(r'(sub-[a-zA-Z0-9]+)', path)
    return match.group(1) if match else None


def parse_session_id(path: str) -> Optional[str]:
    """Extract session ID from a path.

    Args:
        path: File or directory path

    Returns:
        Session ID (e.g., 'ses-01') or None if not found
    """
    match = re.search(r'(ses-[a-zA-Z0-9]+)', path)
    return match.group(1) if match else None
