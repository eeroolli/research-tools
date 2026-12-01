#!/usr/bin/env python3
"""
Zotero local database search for fast fuzzy matching.
Read-only access to local Zotero SQLite database.

Use this for SEARCHING only - all updates go through API.
"""

import sqlite3
import logging
import re
import time
from pathlib import Path
from typing import List, Dict, Optional
from difflib import SequenceMatcher
import configparser

from shared_tools.config.io import read_config_file, read_config_files
from shared_tools.utils.isbn_matcher import ISBNMatcher
from shared_tools.utils.author_name_splitter import as_name_str
from shared_tools.utils.author_name import (
    MATCH_NONE,
    authors_compatible,
    parse_author_name,
)


class ZoteroLocalSearch:
    """Search local Zotero database for matching items."""

    # SQLite/Zotero fieldName values loaded onto every match dict.
    BIBLIOGRAPHIC_FIELD_NAMES = (
        'volume',
        'issue',
        'pages',
        'ISSN',
        'publisher',
        'url',
        'ISBN',
        'language',
    )
    
    def __init__(self, db_path: str = None):
        """
        Initialize local database searcher.
        
        Args:
            db_path: Path to Zotero SQLite database.
                     If None, reads from config.
        """
        self.logger = logging.getLogger(__name__)
        
        if db_path is None:
            db_path = self._get_db_path_from_config()
        
        self.db_path = Path(db_path)
        
        if not self.db_path.exists():
            raise FileNotFoundError(f"Zotero database not found: {self.db_path}")
        
        self.db_connection = None
        
        # Fuzzy matching thresholds
        self.title_threshold = 80
        self.author_threshold = 70
        self.combined_threshold = 75
    
    def _get_db_path_from_config(self) -> str:
        """Get Zotero database path from config files."""
        config = configparser.ConfigParser()
        root_dir = Path(__file__).parent.parent.parent
        
        # Try process_papers config first
        process_papers_config = root_dir / 'process_papers' / 'config' / 'process_papers.conf'
        if process_papers_config.is_file():
            read_config_file(config, process_papers_config)
            if config.has_option('PATHS', 'zotero_db_path'):
                db_path = config.get('PATHS', 'zotero_db_path')
                if db_path:
                    return db_path
        
        # Fallback to main config
        read_config_files(config, [
            root_dir / 'config.conf',
            root_dir / 'config.personal.conf'
        ])
        
        if config.has_option('PATHS', 'zotero_db_path'):
            return config.get('PATHS', 'zotero_db_path')
        
        raise ValueError("zotero_db_path not found in any config file")
    
    def connect(self):
        """Connect to Zotero database (read-only, thread-safe for reads)."""
        if not self.db_connection:
            # Open in read-only mode for safety; allow cross-thread access for read-only queries
            uri = f"file:{self.db_path}?mode=ro"
            self.db_connection = sqlite3.connect(uri, uri=True, check_same_thread=False)
            try:
                self.db_connection.execute('PRAGMA query_only=ON;')
            except Exception:
                pass
            self.logger.debug(f"Connected to Zotero database: {self.db_path}")
            # #region agent log
            try:
                import time as _time, json as _json, os as _os
                log_path = r'f:\prog\research-tools\.cursor\debug.log' if _os.name == 'nt' else '/mnt/f/prog/research-tools/.cursor/debug.log'
                stat = self.db_path.stat() if self.db_path.exists() else None
                with open(log_path, 'a', encoding='utf-8') as f:
                    f.write(_json.dumps({
                        'sessionId': 'debug-session',
                        'runId': 'run1',
                        'hypothesisId': 'T8',
                        'location': 'local_search.py:connect',
                        'message': 'Local Zotero DB opened',
                        'data': {
                            'db_path': str(self.db_path),
                            'db_exists': self.db_path.exists(),
                            'db_mtime': stat.st_mtime if stat else None,
                            'db_size': stat.st_size if stat else None
                        },
                        'timestamp': int(_time.time() * 1000)
                    }) + '\n')
            except Exception:
                pass
            # #endregion
    
    def disconnect(self):
        """Disconnect from database."""
        if self.db_connection:
            self.db_connection.close()
            self.db_connection = None

    def _execute_with_lock_retry(
        self,
        cursor,
        query: str,
        params: tuple,
        operation_name: str,
        max_retries: int = 2,
        base_sleep_seconds: float = 0.12
    ) -> bool:
        """Execute sqlite query with bounded retry on transient lock errors."""
        for attempt in range(max_retries + 1):
            try:
                cursor.execute(query, params)
                return True
            except sqlite3.OperationalError as e:
                if "database is locked" not in str(e).lower():
                    raise
                if attempt >= max_retries:
                    self.logger.warning(
                        f"Zotero DB locked during {operation_name}; retries exhausted"
                    )
                    return False
                sleep_seconds = base_sleep_seconds * (attempt + 1)
                self.logger.debug(
                    f"Zotero DB locked during {operation_name}; retrying in {sleep_seconds:.2f}s "
                    f"(attempt {attempt + 1}/{max_retries})"
                )
                time.sleep(sleep_seconds)
    
    def search_by_metadata(self, metadata: Dict, max_matches: int = 5) -> List[Dict]:
        """
        Search Zotero for items matching the metadata.
        
        Args:
            metadata: Paper metadata dict with title, authors, doi, year, etc.
            max_matches: Maximum number of matches to return
            
        Returns:
            List of match dicts with keys:
                - item_key: Zotero item key
                - title: Item title
                - authors: List of author names
                - year: Publication year
                - similarity: Match confidence (0-100%)
                - method: How it was matched
                - has_attachment: Whether item has PDF attachment
        """
        if not self.db_connection:
            self.connect()
        
        matches = []
        
        # Try DOI match first (most reliable)
        if metadata.get('doi'):
            matches.extend(self._search_by_doi(metadata['doi']))
        
        # Try title + author match
        if metadata.get('title'):
            matches.extend(self._search_by_title_fuzzy(
                metadata['title'],
                metadata.get('authors', []),
                metadata.get('year')
            ))
        
        # Remove duplicates and sort by confidence
        unique_matches = {}
        for match in matches:
            key = match['item_key']
            if key not in unique_matches or match['similarity'] > unique_matches[key]['similarity']:
                unique_matches[key] = match
        
        sorted_matches = sorted(
            unique_matches.values(),
            key=lambda x: x['similarity'],
            reverse=True
        )
        
        return sorted_matches[:max_matches]
    
    def _search_by_doi(self, doi: str) -> List[Dict]:
        """Search by DOI (exact match)."""
        matches = []
        
        try:
            cursor = self.db_connection.cursor()
            
            # Query to find items with this DOI
            query = """
            SELECT i.itemID, i.key, 
                   (SELECT value FROM itemDataValues WHERE valueID = id_title.valueID) as title,
                   (SELECT value FROM itemDataValues WHERE valueID = id_year.valueID) as year
            FROM items i
            LEFT JOIN itemData id_doi ON i.itemID = id_doi.itemID 
                AND id_doi.fieldID = (SELECT fieldID FROM fields WHERE fieldName = 'DOI')
            LEFT JOIN itemData id_title ON i.itemID = id_title.itemID
                AND id_title.fieldID = (SELECT fieldID FROM fields WHERE fieldName = 'title')
            LEFT JOIN itemData id_year ON i.itemID = id_year.itemID
                AND id_year.fieldID = (SELECT fieldID FROM fields WHERE fieldName = 'date')
            WHERE id_doi.valueID IN (
                SELECT valueID FROM itemDataValues WHERE value = ?
            )
            AND i.itemID NOT IN (SELECT itemID FROM deletedItems)
            """
            
            cursor.execute(query, (doi,))
            results = cursor.fetchall()
            
            for row in results:
                item_id, item_key, title, year = row
                authors = self._get_authors(item_id)
                has_attachment = self._has_attachment(item_id)
                item_type = self._get_item_type(item_id)
                container_info = self._get_container_info(item_id, item_type)
                doi = self._get_doi(item_id)
                abstract = self._get_abstract(item_id)
                tags = self._get_tags(item_id)
                creators = self._get_item_creators(cursor, item_id)
                
                match = {
                    'item_key': item_key,
                    'title': title or "Unknown",
                    'authors': authors,
                    'year': self._extract_year(year),
                    'similarity': 100.0,  # Perfect DOI match
                    'method': 'DOI',
                    'has_attachment': has_attachment,
                    'item_type': item_type,
                    'container_info': container_info,
                    'journal': container_info['value'] if container_info else None,  # Backward compat
                    'doi': doi,
                    'abstract': abstract,
                    'tags': tags,
                    'creators': creators
                }
                self._attach_bibliographic_fields(match, item_id)
                matches.append(match)
        
        except Exception as e:
            self.logger.error(f"Error searching by DOI: {e}")
        
        return matches

    def search_by_isbn(self, isbn: str, limit: int = 5) -> List[Dict]:
        """Search Zotero database for exact ISBN matches."""
        if not isbn:
            return []

        if not self.db_connection:
            self.connect()

        clean_search = ISBNMatcher.extract_clean_isbn(isbn)
        if not clean_search:
            return []

        matches: List[Dict] = []

        try:
            cursor = self.db_connection.cursor()

            query = """
            SELECT i.itemID, i.key,
                   COALESCE(fv_title.value, '') as title,
                   COALESCE(fv_date.value, '') as date,
                   fv_isbn.value as isbn_value,
                   it.typeName as itemType
            FROM items i
            JOIN itemTypes it ON i.itemTypeID = it.itemTypeID
            JOIN itemData id_isbn ON i.itemID = id_isbn.itemID
                AND id_isbn.fieldID = (SELECT fieldID FROM fields WHERE fieldName = 'ISBN')
            JOIN itemDataValues fv_isbn ON id_isbn.valueID = fv_isbn.valueID
            LEFT JOIN itemData id_title ON i.itemID = id_title.itemID
                AND id_title.fieldID = (SELECT fieldID FROM fields WHERE fieldName = 'title')
            LEFT JOIN itemDataValues fv_title ON id_title.valueID = fv_title.valueID
            LEFT JOIN itemData id_date ON i.itemID = id_date.itemID
                AND id_date.fieldID = (SELECT fieldID FROM fields WHERE fieldName = 'date')
            LEFT JOIN itemDataValues fv_date ON id_date.valueID = fv_date.valueID
            WHERE i.itemID NOT IN (SELECT itemID FROM deletedItems)
            LIMIT ?
            """

            cursor.execute(query, (limit * 10,))
            rows = cursor.fetchall()

            processed_ids = set()

            for row in rows:
                item_id, item_key, title, date_str, isbn_value, item_type = row
                if not isbn_value:
                    continue

                if not ISBNMatcher.extract_and_match_isbn(clean_search, isbn_value):
                    continue

                authors = self._get_authors(item_id)
                has_attachment = self._has_attachment(item_id)
                container_info = self._get_container_info(item_id, item_type)
                doi = self._get_doi(item_id)
                abstract = self._get_abstract(item_id)
                tags = self._get_tags(item_id)
                creators = self._get_item_creators(cursor, item_id)
                year = self._extract_year(date_str)

                match = {
                    'item_key': item_key,
                    'title': title or "Unknown",
                    'authors': authors,
                    'year': year,
                    'similarity': 100.0,
                    'method': 'ISBN',
                    'has_attachment': has_attachment,
                    'item_type': item_type,
                    'container_info': container_info,
                    'journal': container_info['value'] if container_info else None,
                    'doi': doi,
                    'abstract': abstract,
                    'tags': tags,
                    'creators': creators,
                    'isbn': isbn_value
                }
                self._attach_bibliographic_fields(match, item_id)
                matches.append(match)
                processed_ids.add(item_id)

                if len(matches) >= limit:
                    break

            if len(matches) < limit:
                extra_query = """
                SELECT i.itemID, i.key,
                       COALESCE(fv_title.value, '') as title,
                       COALESCE(fv_date.value, '') as date,
                       fv_extra.value as extra_value,
                       it.typeName as itemType
                FROM items i
                JOIN itemTypes it ON i.itemTypeID = it.itemTypeID
                JOIN itemData id_extra ON i.itemID = id_extra.itemID
                    AND id_extra.fieldID = (SELECT fieldID FROM fields WHERE fieldName = 'extra')
                JOIN itemDataValues fv_extra ON id_extra.valueID = fv_extra.valueID
                LEFT JOIN itemData id_title ON i.itemID = id_title.itemID
                    AND id_title.fieldID = (SELECT fieldID FROM fields WHERE fieldName = 'title')
                LEFT JOIN itemDataValues fv_title ON id_title.valueID = fv_title.valueID
                LEFT JOIN itemData id_date ON i.itemID = id_date.itemID
                    AND id_date.fieldID = (SELECT fieldID FROM fields WHERE fieldName = 'date')
                LEFT JOIN itemDataValues fv_date ON id_date.valueID = fv_date.valueID
                WHERE i.itemID NOT IN (SELECT itemID FROM deletedItems)
                  AND UPPER(fv_extra.value) LIKE ?
                LIMIT ?
                """

                pattern = f"%{clean_search.upper()}%"
                cursor.execute(extra_query, (pattern, limit * 10,))
                extra_rows = cursor.fetchall()

                for row in extra_rows:
                    item_id, item_key, title, date_str, extra_value, item_type = row
                    if item_id in processed_ids:
                        continue
                    if not extra_value:
                        continue

                    if not ISBNMatcher.extract_and_match_isbn(clean_search, extra_value):
                        continue

                    authors = self._get_authors(item_id)
                    has_attachment = self._has_attachment(item_id)
                    container_info = self._get_container_info(item_id, item_type)
                    doi = self._get_doi(item_id)
                    abstract = self._get_abstract(item_id)
                    tags = self._get_tags(item_id)
                    creators = self._get_item_creators(cursor, item_id)
                    year = self._extract_year(date_str)

                    match = {
                        'item_key': item_key,
                        'title': title or "Unknown",
                        'authors': authors,
                        'year': year,
                        'similarity': 95.0,
                        'method': 'ISBN-extra',
                        'has_attachment': has_attachment,
                        'item_type': item_type,
                        'container_info': container_info,
                        'journal': container_info['value'] if container_info else None,
                        'doi': doi,
                        'abstract': abstract,
                        'tags': tags,
                        'creators': creators,
                        'isbn': extra_value
                    }
                    self._attach_bibliographic_fields(match, item_id)
                    matches.append(match)
                    processed_ids.add(item_id)

                    if len(matches) >= limit:
                        break

        except Exception as e:
            self.logger.error(f"Error searching by ISBN: {e}")

        return matches

    def search_by_arxiv_id(self, arxiv_id: str, limit: int = 5) -> List[Dict]:
        """Search Zotero database for items matching an arXiv ID."""
        from shared_tools.utils.identifier_validator import IdentifierValidator

        valid, clean_id, _ = IdentifierValidator.validate_arxiv_id(arxiv_id)
        if not valid or not clean_id:
            return []

        if not self.db_connection:
            self.connect()

        matches: List[Dict] = []
        seen_keys: set = set()

        def _append_match(
            item_id: int,
            item_key: str,
            title: str,
            date_str: str,
            method: str,
        ) -> None:
            if item_key in seen_keys:
                return
            seen_keys.add(item_key)
            try:
                cursor = self.db_connection.cursor()
                item_type = self._get_item_type(item_id)
                authors = self._get_authors(item_id)
                has_attachment = self._has_attachment(item_id)
                container_info = self._get_container_info(item_id, item_type)
                doi = self._get_doi(item_id)
                abstract = self._get_abstract(item_id)
                tags = self._get_tags(item_id)
                creators = self._get_item_creators(cursor, item_id)
                match = {
                    'item_key': item_key,
                    'title': title or "Unknown",
                    'authors': authors,
                    'year': self._extract_year(date_str),
                    'similarity': 100.0,
                    'method': method,
                    'has_attachment': has_attachment,
                    'item_type': item_type,
                    'container_info': container_info,
                    'journal': container_info['value'] if container_info else None,
                    'doi': doi,
                    'abstract': abstract,
                    'tags': tags,
                    'creators': creators,
                }
                self._attach_bibliographic_fields(match, item_id)
                matches.append(match)
            except Exception as e:
                self.logger.error(f"Error building arXiv match for {item_key}: {e}")

        select_fields = """
            SELECT i.itemID, i.key,
                   COALESCE(fv_title.value, '') as title,
                   COALESCE(fv_date.value, '') as date
            FROM items i
            LEFT JOIN itemData id_title ON i.itemID = id_title.itemID
                AND id_title.fieldID = (SELECT fieldID FROM fields WHERE fieldName = 'title')
            LEFT JOIN itemDataValues fv_title ON id_title.valueID = fv_title.valueID
            LEFT JOIN itemData id_date ON i.itemID = id_date.itemID
                AND id_date.fieldID = (SELECT fieldID FROM fields WHERE fieldName = 'date')
            LEFT JOIN itemDataValues fv_date ON id_date.valueID = fv_date.valueID
        """

        try:
            cursor = self.db_connection.cursor()

            archive_query = select_fields + """
            JOIN itemData id_archive ON i.itemID = id_archive.itemID
                AND id_archive.fieldID = (SELECT fieldID FROM fields WHERE fieldName = 'archiveID')
            JOIN itemDataValues fv_archive ON id_archive.valueID = fv_archive.valueID
            WHERE fv_archive.value = ?
              AND i.itemID NOT IN (SELECT itemID FROM deletedItems)
            LIMIT ?
            """
            cursor.execute(archive_query, (clean_id, limit))
            for item_id, item_key, title, date_str in cursor.fetchall():
                _append_match(item_id, item_key, title, date_str, 'archiveID')

            url_patterns = [
                f'%arxiv.org/abs/{clean_id}%',
                f'%arxiv.org/pdf/{clean_id}%',
                f'%arxiv.org/pdf/{clean_id}.pdf%',
            ]
            for pattern in url_patterns:
                url_query = select_fields + """
                JOIN itemData id_url ON i.itemID = id_url.itemID
                    AND id_url.fieldID = (SELECT fieldID FROM fields WHERE fieldName = 'url')
                JOIN itemDataValues fv_url ON id_url.valueID = fv_url.valueID
                WHERE UPPER(fv_url.value) LIKE UPPER(?)
                  AND i.itemID NOT IN (SELECT itemID FROM deletedItems)
                LIMIT ?
                """
                cursor.execute(url_query, (pattern, limit))
                for item_id, item_key, title, date_str in cursor.fetchall():
                    _append_match(item_id, item_key, title, date_str, 'url')

            extra_patterns = [
                f'%arXiv:{clean_id}%',
                f'%arxiv:{clean_id}%',
            ]
            for pattern in extra_patterns:
                extra_query = select_fields + """
                JOIN itemData id_extra ON i.itemID = id_extra.itemID
                    AND id_extra.fieldID = (SELECT fieldID FROM fields WHERE fieldName = 'extra')
                JOIN itemDataValues fv_extra ON id_extra.valueID = fv_extra.valueID
                WHERE UPPER(fv_extra.value) LIKE UPPER(?)
                  AND i.itemID NOT IN (SELECT itemID FROM deletedItems)
                LIMIT ?
                """
                cursor.execute(extra_query, (pattern, limit))
                for item_id, item_key, title, date_str in cursor.fetchall():
                    _append_match(item_id, item_key, title, date_str, 'extra')

        except Exception as e:
            self.logger.error(f"Error searching by arXiv ID: {e}")

        return matches[:limit]
    
    def _search_by_title_fuzzy(self, title: str, authors: List[str] = None, 
                                year: int = None) -> List[Dict]:
        """Search by title with fuzzy matching."""
        matches = []
        
        try:
            cursor = self.db_connection.cursor()
            
            # Get all items with titles (no type restriction - search wide)
            query = """
            SELECT i.itemID, i.key,
                   (SELECT value FROM itemDataValues WHERE valueID = id_title.valueID) as title,
                   (SELECT value FROM itemDataValues WHERE valueID = id_year.valueID) as year
            FROM items i
            INNER JOIN itemData id_title ON i.itemID = id_title.itemID
                AND id_title.fieldID = (SELECT fieldID FROM fields WHERE fieldName = 'title')
            LEFT JOIN itemData id_year ON i.itemID = id_year.itemID
                AND id_year.fieldID = (SELECT fieldID FROM fields WHERE fieldName = 'date')
            WHERE i.itemID NOT IN (SELECT itemID FROM deletedItems)
            """
            
            cursor.execute(query)
            results = cursor.fetchall()
            
            # Fuzzy match titles
            for row in results:
                item_id, item_key, db_title, db_year = row
                
                if not db_title:
                    continue
                
                # Calculate title similarity
                title_similarity = SequenceMatcher(
                    None,
                    title.lower(),
                    db_title.lower()
                ).ratio() * 100
                
                if title_similarity < self.title_threshold:
                    continue
                
                # Get authors for this item
                item_authors = self._get_authors(item_id)
                
                # Boost score if authors match
                author_boost = 0
                if authors and item_authors:
                    author_match = any(
                        auth.lower() in ' '.join(item_authors).lower()
                        for auth in authors
                    )
                    if author_match:
                        author_boost = 10
                
                # Boost score if year matches
                year_boost = 0
                if year and db_year:
                    item_year = self._extract_year(db_year)
                    if item_year == year:
                        year_boost = 5
                
                combined_similarity = min(
                    title_similarity + author_boost + year_boost,
                    100.0
                )
                
                if combined_similarity >= self.combined_threshold:
                    has_attachment = self._has_attachment(item_id)
                    # Get item type for this item (need to check if we can get it from query or lookup)
                    item_type = None
                    # Try to get item type - would need to join itemTypes in query or lookup separately
                    # For now, lookup separately (could be optimized later)
                    try:
                        cursor2 = self.db_connection.cursor()
                        type_query = """
                        SELECT it.typeName
                        FROM items i
                        JOIN itemTypes it ON i.itemTypeID = it.itemTypeID
                        WHERE i.itemID = ?
                        """
                        cursor2.execute(type_query, (item_id,))
                        type_result = cursor2.fetchone()
                        if type_result:
                            item_type = type_result[0]
                    except Exception:
                        pass
                    
                    container_info = self._get_container_info(item_id, item_type)
                    doi = self._get_doi(item_id)
                    abstract = self._get_abstract(item_id)
                    tags = self._get_tags(item_id)
                    creators = self._get_item_creators(self.db_connection.cursor(), item_id)
                    
                    match = {
                        'item_key': item_key,
                        'title': db_title,
                        'authors': item_authors,
                        'year': self._extract_year(db_year),
                        'similarity': combined_similarity,
                        'method': 'Title+Authors',
                        'has_attachment': has_attachment,
                        'item_type': item_type,
                        'container_info': container_info,
                        'journal': container_info['value'] if container_info else None,  # Backward compat
                        'doi': doi,
                        'abstract': abstract,
                        'tags': tags,
                        'creators': creators
                    }
                    self._attach_bibliographic_fields(match, item_id)
                    matches.append(match)
        
        except Exception as e:
            self.logger.error(f"Error in fuzzy title search: {e}")
        
        return matches
    
    def _get_authors(self, item_id: int) -> List[str]:
        """Get authors for an item."""
        authors = []
        
        try:
            cursor = self.db_connection.cursor()
            
            query = """
            SELECT c.lastName, c.firstName
            FROM itemCreators ic
            JOIN creators c ON ic.creatorID = c.creatorID
            WHERE ic.itemID = ?
            AND ic.creatorTypeID = (SELECT creatorTypeID FROM creatorTypes WHERE creatorType = 'author')
            ORDER BY ic.orderIndex
            """
            
            cursor.execute(query, (item_id,))
            results = cursor.fetchall()
            
            for last_name, first_name in results:
                if first_name:
                    authors.append(f"{first_name} {last_name}")
                else:
                    authors.append(last_name)
        
        except Exception as e:
            self.logger.error(f"Error getting authors: {e}")
        
        return authors
    
    def _has_attachment(self, item_id: int) -> bool:
        """Check if item has PDF attachment."""
        try:
            cursor = self.db_connection.cursor()
            
            query = """
            SELECT COUNT(*)
            FROM items i
            JOIN itemAttachments ia ON i.itemID = ia.itemID
            WHERE ia.parentItemID = ?
            AND ia.contentType = 'application/pdf'
            """
            
            cursor.execute(query, (item_id,))
            count = cursor.fetchone()[0]
            
            return count > 0
        
        except Exception as e:
            self.logger.error(f"Error checking attachments: {e}")
            return False
    
    def _get_item_type(self, item_id: int) -> Optional[str]:
        """Get Zotero item type for an item."""
        try:
            cursor = self.db_connection.cursor()
            
            query = """
            SELECT it.typeName
            FROM items i
            JOIN itemTypes it ON i.itemTypeID = it.itemTypeID
            WHERE i.itemID = ?
            """
            
            cursor.execute(query, (item_id,))
            result = cursor.fetchone()
            
            if result and result[0]:
                return result[0]
        
        except Exception as e:
            self.logger.debug(f"Error getting item type: {e}")
        
        return None
    
    def _get_container_info(self, item_id: int, item_type: Optional[str] = None) -> Optional[Dict[str, str]]:
        """Get container information (journal/book/conference) based on item type.
        
        Args:
            item_id: Zotero item ID
            item_type: Optional item type (if not provided, will be looked up)
            
        Returns:
            Dict with 'label' and 'value', or None if not found
            Examples: {'label': 'Journal', 'value': 'Nature'}, 
                     {'label': 'Book', 'value': 'Title of Book'},
                     {'label': 'Conference', 'value': 'ICML 2023'}
        """
        if not item_type:
            item_type = self._get_item_type(item_id)
        
        if not item_type:
            return None
        
        try:
            cursor = self.db_connection.cursor()
            
            # Map item types to their container field names
            field_mapping = {
                'journalArticle': 'publicationTitle',  # Journal name
                'conferencePaper': 'proceedingsTitle',  # Conference/proceedings name
                'bookSection': 'bookTitle',  # Book title
            }
            
            label_mapping = {
                'journalArticle': 'Journal',
                'conferencePaper': 'Conference',
                'bookSection': 'Book',
            }
            
            field_name = field_mapping.get(item_type)
            if not field_name:
                return None
            
            query = """
            SELECT value
            FROM itemDataValues
            WHERE valueID IN (
                SELECT valueID FROM itemData
                WHERE itemID = ?
                AND fieldID = (SELECT fieldID FROM fields WHERE fieldName = ?)
            )
            LIMIT 1
            """
            
            cursor.execute(query, (item_id, field_name))
            result = cursor.fetchone()
            
            if result and result[0]:
                return {
                    'label': label_mapping.get(item_type, 'Publication'),
                    'value': result[0]
                }
        
        except Exception as e:
            self.logger.debug(f"Error getting container info: {e}")
        
        return None
    
    def _get_journal(self, item_id: int) -> Optional[str]:
        """Get journal/publication title for an item (for journalArticle items).
        
        Deprecated: Use _get_container_info() for type-aware container information.
        Kept for backward compatibility.
        """
        try:
            cursor = self.db_connection.cursor()
            
            query = """
            SELECT value
            FROM itemDataValues
            WHERE valueID IN (
                SELECT valueID FROM itemData
                WHERE itemID = ?
                AND fieldID = (SELECT fieldID FROM fields WHERE fieldName = 'publicationTitle')
            )
            LIMIT 1
            """
            
            cursor.execute(query, (item_id,))
            result = cursor.fetchone()
            
            if result and result[0]:
                return result[0]
        
        except Exception as e:
            self.logger.debug(f"Error getting journal: {e}")
        
        return None

    def _get_item_data_fields(self, item_id: int, field_names=None) -> Dict[str, str]:
        """Fetch Zotero itemData fields in one query.

        Returns a dict keyed by SQLite/Zotero fieldName (e.g. 'ISSN', 'volume').
        """
        names = tuple(field_names) if field_names is not None else self.BIBLIOGRAPHIC_FIELD_NAMES
        if not names or not self.db_connection:
            return {}
        try:
            placeholders = ','.join('?' * len(names))
            query = f"""
            SELECT fields.fieldName, itemDataValues.value
            FROM itemData
            JOIN fields ON itemData.fieldID = fields.fieldID
            JOIN itemDataValues ON itemData.valueID = itemDataValues.valueID
            WHERE itemData.itemID = ?
              AND fields.fieldName IN ({placeholders})
            """
            cursor = self.db_connection.cursor()
            cursor.execute(query, (item_id, *names))
            result = {}
            for field_name, value in cursor.fetchall():
                if value:
                    result[field_name] = value
            return result
        except Exception as e:
            self.logger.debug(f"Error getting bibliographic fields: {e}")
            return {}

    def _attach_bibliographic_fields(self, item: dict, item_id: int) -> dict:
        """Copy SQLite bibliographic fields onto a match dict without overwriting."""
        fields = self._get_item_data_fields(item_id)
        for name, value in fields.items():
            if value and not item.get(name):
                item[name] = value
        return item
    
    def _get_doi(self, item_id: int) -> Optional[str]:
        """Get DOI for an item."""
        try:
            cursor = self.db_connection.cursor()
            
            query = """
            SELECT value
            FROM itemDataValues
            WHERE valueID IN (
                SELECT valueID FROM itemData
                WHERE itemID = ?
                AND fieldID = (SELECT fieldID FROM fields WHERE fieldName = 'DOI')
            )
            LIMIT 1
            """
            
            cursor.execute(query, (item_id,))
            result = cursor.fetchone()
            
            if result and result[0]:
                return result[0]
        
        except Exception as e:
            self.logger.debug(f"Error getting DOI: {e}")
        
        return None

    def _get_url(self, item_id: int) -> Optional[str]:
        """Get URL for an item."""
        try:
            cursor = self.db_connection.cursor()

            query = """
            SELECT value
            FROM itemDataValues
            WHERE valueID IN (
                SELECT valueID FROM itemData
                WHERE itemID = ?
                AND fieldID = (SELECT fieldID FROM fields WHERE fieldName = 'url')
            )
            LIMIT 1
            """

            cursor.execute(query, (item_id,))
            result = cursor.fetchone()

            if result and result[0]:
                return result[0]

        except Exception as e:
            self.logger.debug(f"Error getting URL: {e}")

        return None
    
    def _get_abstract(self, item_id: int) -> Optional[str]:
        """Get abstract for an item."""
        try:
            cursor = self.db_connection.cursor()
            
            query = """
            SELECT value
            FROM itemDataValues
            WHERE valueID IN (
                SELECT valueID FROM itemData
                WHERE itemID = ?
                AND fieldID = (SELECT fieldID FROM fields WHERE fieldName = 'abstractNote')
            )
            LIMIT 1
            """
            
            cursor.execute(query, (item_id,))
            result = cursor.fetchone()
            
            if result and result[0]:
                return result[0]
        
        except Exception as e:
            self.logger.debug(f"Error getting abstract: {e}")
        
        return None
    
    def _get_tags(self, item_id: int) -> List[str]:
        """Get tags for an item.
        
        Args:
            item_id: Zotero item ID
            
        Returns:
            List of tag names (strings)
        """
        tags = []
        
        try:
            cursor = self.db_connection.cursor()
            
            query = """
            SELECT t.name
            FROM tags t
            JOIN itemTags it ON t.tagID = it.tagID
            WHERE it.itemID = ?
            ORDER BY t.name
            """
            
            cursor.execute(query, (item_id,))
            results = cursor.fetchall()
            
            for row in results:
                tag_name = row[0]
                if tag_name:
                    tags.append(tag_name)
        
        except Exception as e:
            self.logger.debug(f"Error getting tags: {e}")
        # #region agent log
        try:
            import time as _time, json as _json, os as _os
            log_path = r'f:\prog\research-tools\.cursor\debug.log' if _os.name == 'nt' else '/mnt/f/prog/research-tools/.cursor/debug.log'
            with open(log_path, 'a', encoding='utf-8') as f:
                f.write(_json.dumps({
                    'sessionId': 'debug-session',
                    'runId': 'run1',
                    'hypothesisId': 'T9',
                    'location': 'local_search.py:_get_tags',
                    'message': 'Tags loaded from local DB',
                    'data': {
                        'item_id': item_id,
                        'tag_count': len(tags),
                        'tag_preview': tags[:5]
                    },
                    'timestamp': int(_time.time() * 1000)
                }) + '\n')
        except Exception:
            pass
        # #endregion
        
        return tags
    
    def _extract_year(self, date_str: Optional[str]) -> Optional[int]:
        """Extract year from date string."""
        if not date_str:
            return None
        
        # Try to find 4-digit year
        import re
        match = re.search(r'\b(19|20)\d{2}\b', str(date_str))
        if match:
            return int(match.group())
        
        return None
    
    def __enter__(self):
        """Context manager entry."""
        self.connect()
        return self
    
    def search_by_author(self, author_name: str, limit: int = 10) -> Optional[list]:
        """Search local Zotero database by author name.
        
        Args:
            author_name: Author's last name or full name (initials OK:
                D. Fischer, DH Fischer, D.H. Fischer, [Fischer, David Hacket])
            limit: Maximum number of results
            
        Returns:
            List of matching items with metadata
        """
        try:
            if not self.db_connection:
                self.connect()
            cursor = self.db_connection.cursor()

            parsed = parse_author_name(author_name or "")
            surname = parsed.last_name or (author_name or "").strip()
            if not surname:
                return []
            
            # Search by clean surname (not the full "D.H. Fischer" string)
            query = """
            SELECT DISTINCT i.itemID, i.key, 
                   COALESCE(fv_title.value, '') as title,
                   COALESCE(fv_date.value, '') as date,
                   it.typeName as itemType
            FROM items i
            JOIN itemTypes it ON i.itemTypeID = it.itemTypeID
            JOIN itemCreators ic ON i.itemID = ic.itemID
            JOIN creators c ON ic.creatorID = c.creatorID
            LEFT JOIN itemData id_title ON i.itemID = id_title.itemID 
                AND id_title.fieldID = (SELECT fieldID FROM fields WHERE fieldName = 'title')
            LEFT JOIN itemDataValues fv_title ON id_title.valueID = fv_title.valueID
            LEFT JOIN itemData id_date ON i.itemID = id_date.itemID 
                AND id_date.fieldID = (SELECT fieldID FROM fields WHERE fieldName = 'date')
            LEFT JOIN itemDataValues fv_date ON id_date.valueID = fv_date.valueID
            WHERE c.lastName LIKE ?
            AND i.itemID NOT IN (SELECT itemID FROM deletedItems)
            ORDER BY fv_date.value DESC
            LIMIT ?
            """
            
            # Fetch extra rows when given names present so we can filter/rank
            fetch_limit = limit * 5 if parsed.has_given else limit
            search_pattern = f"%{surname}%"
            if not self._execute_with_lock_retry(
                cursor,
                query,
                (search_pattern, fetch_limit),
                operation_name="author search",
            ):
                return None
            
            results = []
            for row in cursor.fetchall():
                item = {
                    'itemID': row[0],
                    'key': row[1],
                    'title': row[2],
                    'date': row[3],
                    'itemType': row[4]
                }
                
                # Get full author list
                item['creators'] = self._get_item_creators(cursor, item['itemID'])
                
                # Extract year from date
                date_str = item.get('date', '')
                year_match = re.search(r'\b(19|20)\d{2}\b', date_str)
                item['year'] = year_match.group(0) if year_match else ''
                
                # Check for attachments
                item['hasAttachment'] = self._has_attachment(item['itemID'])
                self._attach_bibliographic_fields(item, item['itemID'])
                item['given_match'] = self._best_given_match(item['creators'], author_name)
                
                results.append(item)

            # Prefer given-name compatible hits when query includes given names/initials
            if parsed.has_given:
                compatible = [r for r in results if r.get('given_match') != MATCH_NONE]
                if compatible:
                    results = compatible
                results.sort(
                    key=lambda r: 0 if r.get('given_match') not in (None, MATCH_NONE) else 1
                )
            
            return results[:limit]
            
        except sqlite3.OperationalError as e:
            # Distinguish DB-locked state from true "no matches".
            if "database is locked" in str(e).lower():
                self.logger.warning("Zotero DB locked during author search; cannot determine matches")
                return None
            self.logger.error(f"Error searching by author: {e}")
            return []
        except Exception as e:
            self.logger.error(f"Error searching by author: {e}")
            return []

    def _best_given_match(self, creators: list, query_name: str) -> str:
        """Best given-name compatibility of query vs item creators."""
        best = MATCH_NONE
        order = ["exact", "initial", "prefix", "fuzzy", "none"]
        for creator in creators or []:
            if creator.get('creatorType') and creator.get('creatorType') != 'author':
                continue
            last = as_name_str(creator.get('lastName'))
            first = as_name_str(creator.get('firstName'))
            cand = f"{first} {last}".strip() if first else last
            strength = authors_compatible(query_name, cand)
            if order.index(strength) < order.index(best):
                best = strength
        return best
    
    def search_by_authors_ordered(
        self,
        author_names: List[str],
        year: str = None,
        limit: int = 20,
        document_type: str = None,
        target_doi: Optional[str] = None,
        target_url: Optional[str] = None,
        target_title: Optional[str] = None,
        target_year: Optional[str] = None,
    ) -> Optional[list]:
        """Search for items with specific authors in specific order.
        
        Args:
            author_names: List of author names in order (e.g., ["Kahan", "Braman"])
            year: Optional year filter (e.g., "2012")
            limit: Maximum number of results
            document_type: Optional document type filter (e.g., "book_chapter") - filters by matching Zotero item types
            
        Returns:
            List of matching items, sorted by how well they match the author order
        """
        if not author_names:
            return []
        
        try:
            if not self.db_connection:
                self.connect()
            cursor = self.db_connection.cursor()
            
            # Build query to find items with any of these authors (by surname)
            surnames = []
            for name in author_names:
                parsed = parse_author_name(name)
                surnames.append(parsed.last_name or name)
            author_patterns = [f"%{s}%" for s in surnames]
            placeholders = " OR ".join(["(c.lastName LIKE ?)" for _ in surnames])
            params = list(author_patterns)
            
            # Add year filter if provided
            year_filter = ""
            if year:
                year_filter = "AND fv_date.value LIKE ?"
                params.append(f"%{year}%")
            
            # Add item type filter if document_type is provided
            type_filter = ""
            if document_type:
                # Map our document types to Zotero item types
                type_mapping = {
                    'book_chapter': ['bookSection', 'book'],
                    'book': ['book'],
                    'journal_article': ['journalArticle'],
                    'conference_paper': ['conferencePaper', 'presentation'],
                    'report': ['report'],
                    'thesis': ['thesis'],
                    'preprint': ['preprint'],
                    'news_article': ['newspaperArticle', 'magazineArticle'],
                }
                
                zotero_types = type_mapping.get(document_type, [])
                if zotero_types:
                    placeholders_list = ','.join(['?' for _ in zotero_types])
                    type_filter = f"AND it.typeName IN ({placeholders_list})"
                    params.extend(zotero_types)
            
            params.append(limit * 3)  # Get more results for filtering
            
            query = f"""
            SELECT DISTINCT i.itemID, i.key, 
                   COALESCE(fv_title.value, '') as title,
                   COALESCE(fv_date.value, '') as date,
                   it.typeName as itemType
            FROM items i
            JOIN itemTypes it ON i.itemTypeID = it.itemTypeID
            JOIN itemCreators ic ON i.itemID = ic.itemID
            JOIN creators c ON ic.creatorID = c.creatorID
            LEFT JOIN itemData id_title ON i.itemID = id_title.itemID 
                AND id_title.fieldID = (SELECT fieldID FROM fields WHERE fieldName = 'title')
            LEFT JOIN itemDataValues fv_title ON id_title.valueID = fv_title.valueID
            LEFT JOIN itemData id_date ON i.itemID = id_date.itemID 
                AND id_date.fieldID = (SELECT fieldID FROM fields WHERE fieldName = 'date')
            LEFT JOIN itemDataValues fv_date ON id_date.valueID = fv_date.valueID
            WHERE ({placeholders})
            {year_filter}
            {type_filter}
            AND i.itemID NOT IN (SELECT itemID FROM deletedItems)
            ORDER BY fv_date.value DESC
            LIMIT ?
            """
            
            if not self._execute_with_lock_retry(
                cursor,
                query,
                tuple(params),
                operation_name="ordered-author search",
            ):
                return None
            
            results = []
            for row in cursor.fetchall():
                item = {
                    'itemID': row[0],
                    'key': row[1],
                    'title': row[2],
                    'date': row[3],
                    'itemType': row[4]
                }
                
                # Get full author list
                item['creators'] = self._get_item_creators(cursor, item['itemID'])
                
                # Extract year from date
                date_str = item.get('date', '')
                year_match = re.search(r'\b(19|20)\d{2}\b', date_str)
                item['year'] = year_match.group(0) if year_match else ''
                
                # Check for attachments
                item['hasAttachment'] = self._has_attachment(item['itemID'])
                
                # Get additional fields for display
                container_info = self._get_container_info(item['itemID'], item['itemType'])
                item['container_info'] = container_info
                item['journal'] = container_info['value'] if container_info else None  # Backward compat
                item['DOI'] = self._get_doi(item['itemID'])
                item['url'] = self._get_url(item['itemID'])
                item['abstractNote'] = self._get_abstract(item['itemID'])
                item['tags'] = self._get_tags(item['itemID'])
                self._attach_bibliographic_fields(item, item['itemID'])
                
                # Calculate match score based on author order
                item['order_score'] = self._calculate_author_order_score(
                    item['creators'], author_names
                )
                
                results.append(item)
            
            # Compute overall match rank for better ordering.
            # Rank rules (best first):
            # 1) DOI or URL identical
            # 2) Year and Title identical
            # 3) Year matches + best author order score
            # 4) Fallback: author order score
            target_doi_norm = self._normalize_identifier(target_doi)
            target_url_norm = self._normalize_identifier(target_url)
            target_title_norm = self._normalize_title(target_title)
            target_year_norm = self._normalize_year(target_year)
            
            for item in results:
                item_doi_norm = self._normalize_identifier(item.get('DOI'))
                item_url_norm = self._normalize_identifier(item.get('url'))
                item_year_norm = self._normalize_year(item.get('year'))
                item_title_norm = self._normalize_title(item.get('title'))
                
                year_match = bool(target_year_norm and item_year_norm == target_year_norm)
                doi_url_match = bool(
                    (target_doi_norm and item_doi_norm and item_doi_norm == target_doi_norm) or
                    (target_url_norm and item_url_norm and item_url_norm == target_url_norm)
                )
                title_year_match = bool(
                    year_match and
                    bool(target_title_norm) and
                    bool(item_title_norm) and
                    item_title_norm == target_title_norm
                )
                
                if doi_url_match:
                    item['match_rank'] = 0
                    item['match_label'] = 'DOI/URL identical'
                elif title_year_match:
                    item['match_rank'] = 1
                    item['match_label'] = 'Year and title identical'
                elif year_match:
                    item['match_rank'] = 2
                    item['match_label'] = 'Year matches + author order'
                else:
                    item['match_rank'] = 3
                    item['match_label'] = 'Author order (weak)'
                
            # Sort by match rank, then by year-match, then by author order score.
            # Use normalized title as a stable tie-breaker.
            results.sort(
                key=lambda x: (
                    x.get('match_rank', 3),
                    0 if (target_year_norm and self._normalize_year(x.get('year')) == target_year_norm) else 1,
                    -(x.get('order_score', 0) or 0),
                    self._normalize_title(x.get('title'))
                )
            )
            
            return results[:limit]
            
        except sqlite3.OperationalError as e:
            if "database is locked" in str(e).lower():
                self.logger.warning("Zotero DB locked during ordered-author search; cannot determine matches")
                return None
            self.logger.error(f"Error searching by ordered authors: {e}")
            return []
        except Exception as e:
            self.logger.error(f"Error searching by ordered authors: {e}")
            return []

    @staticmethod
    def _normalize_identifier(value: Optional[str]) -> Optional[str]:
        """Normalize identifiers (DOI/URL) for exact comparison."""
        if value is None:
            return None
        if not isinstance(value, str):
            value = str(value)
        v = value.strip().lower()
        return v or None
    
    @staticmethod
    def _normalize_year(value: Optional[str]) -> Optional[str]:
        """Normalize year value to a 4-digit string if possible."""
        if value is None:
            return None
        if isinstance(value, int):
            return str(value)
        v = str(value).strip()
        # Extract first 4-digit year if a full date was provided.
        m = re.search(r'\b(19|20)\d{2}\b', v)
        return m.group(0) if m else (v or None)
    
    @staticmethod
    def _normalize_title(value: Optional[str]) -> Optional[str]:
        """Normalize titles for exact (post-normalization) comparison."""
        if value is None:
            return None
        if not isinstance(value, str):
            value = str(value)
        v = value.lower()
        # Collapse punctuation/whitespace to single spaces.
        v = re.sub(r'[^a-z0-9]+', ' ', v)
        v = ' '.join(v.split())
        return v or None
    
    def _calculate_author_order_score(self, creators: list, search_names: List[str]) -> int:
        """Calculate how well item's authors match the search order.
        
        Args:
            creators: List of creator dicts from Zotero
            search_names: List of author names we're searching for
                (full names or surnames; initials supported)
            
        Returns:
            Score (higher is better):
            - 100: Exact match in exact order
            - 50-99: Partial match (some authors in order)
            - 10-49: Authors present but wrong order
            - 0: No match
        """
        if not creators or not search_names:
            return 0
        
        # Get author names in order
        item_authors = []
        for creator in creators:
            if creator.get('creatorType') == 'author':
                last = as_name_str(creator.get('lastName'))
                first = as_name_str(creator.get('firstName'))
                item_authors.append(f"{first} {last}".strip() if first else last)
        
        if not item_authors:
            return 0
        
        matched_positions = []
        given_bonus = 0
        
        for i, search_name in enumerate(search_names):
            query = parse_author_name(search_name)
            query_last = (query.last_name or search_name).casefold()
            for j, item_author in enumerate(item_authors):
                cand = parse_author_name(item_author)
                cand_last = (cand.last_name or item_author).casefold()
                # Surname match (substring kept for short queries)
                if query_last == cand_last or query_last in cand_last or cand_last in query_last:
                    strength = authors_compatible(search_name, item_author)
                    if query.has_given and strength == MATCH_NONE:
                        continue  # wrong given name for this surname
                    matched_positions.append((i, j))
                    if strength in ("exact", "initial", "prefix", "fuzzy"):
                        given_bonus += 5
                    break
        
        if not matched_positions:
            return 0
        
        item_positions = [m[1] for m in matched_positions]
        
        # Perfect match: all authors in exact order
        if len(matched_positions) == len(search_names):
            if item_positions == sorted(item_positions):
                return min(100, 100 + given_bonus) if given_bonus else 100
        
        # Good match: some authors in order
        if item_positions == sorted(item_positions):
            return min(99, 50 + (len(matched_positions) * 10) + given_bonus)
        
        # Partial match: authors present but wrong order
        return min(49, 10 + (len(matched_positions) * 5) + given_bonus)
    
    def _get_item_creators(self, cursor, item_id: int) -> list:
        """Get creators for an item."""
        creators = []
        
        try:
            query = """
            SELECT c.lastName, c.firstName, ct.creatorType
            FROM itemCreators ic
            JOIN creators c ON ic.creatorID = c.creatorID
            JOIN creatorTypes ct ON ic.creatorTypeID = ct.creatorTypeID
            WHERE ic.itemID = ?
            ORDER BY ic.orderIndex
            """
            
            cursor.execute(query, (item_id,))
            results = cursor.fetchall()
            
            for last_name, first_name, creator_type in results:
                creators.append({
                    'lastName': as_name_str(last_name),
                    'firstName': as_name_str(first_name),
                    'creatorType': creator_type
                })
        
        except Exception as e:
            self.logger.error(f"Error getting creators: {e}")
        
        return creators
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        """Context manager exit."""
        self.disconnect()


if __name__ == "__main__":
    # Test
    try:
        with ZoteroLocalSearch() as searcher:
            # Test search
            test_metadata = {
                'title': 'High-level visual representations',
                'authors': ['Doerig', 'Kietzmann'],
                'year': 2025,
                'doi': '10.1038/s42256-025-01072-0'
            }
            
            matches = searcher.search_by_metadata(test_metadata)
            
            print(f"Found {len(matches)} matches:")
            for i, match in enumerate(matches, 1):
                print(f"\n{i}. {match['title']}")
                print(f"   Authors: {', '.join(match['authors'][:2])}")
                print(f"   Year: {match['year']}")
                print(f"   Similarity: {match['similarity']:.1f}%")
                print(f"   Method: {match['method']}")
                print(f"   Has PDF: {match['has_attachment']}")
    
    except Exception as e:
        print(f"Error: {e}")
        print("Make sure zotero_db_path is configured in process_papers.conf")

