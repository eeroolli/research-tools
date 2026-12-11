#!/usr/bin/env python3
"""
Author validation using Zotero collection.

Validates extracted authors against ALL authors in Zotero collection:
- OCR error correction (edit distance)
- Author recognition for matching
- Session cache for consecutive scans (alphabetical order)

Simple approach: If an author is in Zotero, they're recognized.
No thresholds, no complexity - just all authors in your collection.
"""

import sqlite3
import json
from pathlib import Path
from typing import List, Dict, Optional, Tuple
import configparser
from difflib import SequenceMatcher

from shared_tools.config.io import read_config_files
from shared_tools.utils.author_name import (
    MATCH_NONE,
    authors_compatible,
    parse_author_name,
)
from datetime import datetime


class AuthorValidator:
    """Validate extracted authors against Zotero collection."""
    
    def __init__(self, db_path: Optional[Path] = None, cache_file: Optional[Path] = None):
        """
        Initialize author validator.
        
        Args:
            db_path: Path to Zotero SQLite database. If None, reads from config.
            cache_file: Path to cache file for author lists. If None, uses default.
        """
        if db_path is None:
            db_path = self._get_db_path_from_config()
        
        self.db_path = Path(db_path)
        
        if not self.db_path.exists():
            raise FileNotFoundError(f"Zotero database not found: {self.db_path}")
        
        # Set cache file location
        if cache_file is None:
            root_dir = Path(__file__).parent.parent.parent
            cache_dir = root_dir / 'data' / 'cache'
            cache_dir.mkdir(parents=True, exist_ok=True)
            cache_file = cache_dir / 'zotero_authors.json'
        
        self.cache_file = Path(cache_file)
        
        # Load ALL authors from Zotero (no thresholds)
        self.zotero_authors = []  # All authors in your Zotero collection
        
        # Check if refresh is needed BEFORE loading (to avoid showing stale age)
        # This allows refresh_if_needed to be called after init without double-loading
        needs_refresh = self.needs_refresh(max_age_hours=24)
        
        if needs_refresh:
            # Extract fresh data from database
            self._extract_from_database(silent=True)
            self._save_cache(silent=True)
        else:
            # Load from cache
            self._load_author_list()
        
        # Build simple last name index
        # "olli" → ["Eero Olli", "Ottar Olli"] (all authors with that last name)
        self.lastname_index = {}  # lastname -> list of full names
        self._build_lastname_index()
    
    def _get_db_path_from_config(self) -> Path:
        """Get Zotero database path from config files."""
        config = configparser.ConfigParser()
        root_dir = Path(__file__).parent.parent.parent
        
        read_config_files(config, [
            root_dir / 'config.conf',
            root_dir / 'config.personal.conf'
        ])
        
        if config.has_option('PATHS', 'zotero_db_path'):
            return Path(config.get('PATHS', 'zotero_db_path'))
        
        raise ValueError("zotero_db_path not found in config files")
    
    def cache_age_hours(self) -> Optional[float]:
        """
        Get age of cache file in hours.
        
        Returns:
            Hours since cache was created, or None if cache doesn't exist
        """
        if not self.cache_file.exists():
            return None
        
        cache_mtime = datetime.fromtimestamp(self.cache_file.stat().st_mtime)
        age = datetime.now() - cache_mtime
        return age.total_seconds() / 3600
    
    def needs_refresh(self, max_age_hours: float = 24) -> bool:
        """
        Check if cache needs refresh based on age.
        
        Args:
            max_age_hours: Maximum cache age in hours (default: 24)
            
        Returns:
            True if cache is older than max_age_hours or doesn't exist
        """
        age = self.cache_age_hours()
        if age is None:
            return True  # No cache exists
        return age > max_age_hours
    
    def refresh_if_needed(self, max_age_hours: float = 24, silent: bool = True) -> bool:
        """
        Refresh cache if older than max_age_hours.
        
        Very fast (53ms), safe to call anytime.
        
        Args:
            max_age_hours: Maximum cache age in hours (default: 24)
            silent: If True, suppress print statements
            
        Returns:
            True if cache was refreshed, False if still fresh
        """
        if self.needs_refresh(max_age_hours):
            if not silent:
                age = self.cache_age_hours()
                if age:
                    print(f"🔄 Refreshing author cache ({age:.1f}h old)...")
                else:
                    print("🔄 Building author cache...")
            self._extract_from_database(silent=silent)
            self._save_cache(silent=silent)
            if not silent:
                print("✅ Author cache updated")
            return True
        return False

    def _load_author_list(self):
        """Load author list from cache or extract from database."""
        # Try loading from cache first
        if self.cache_file.exists():
            try:
                with open(self.cache_file, 'r', encoding='utf-8') as f:
                    cache_data = json.load(f)
                    self.zotero_authors = cache_data.get('zotero_authors', [])
                    
                    if self.zotero_authors:
                        age = self.cache_age_hours()
                        age_str = f" ({age:.1f}h old)" if age else ""
                        print(f"✅ Loaded {len(self.zotero_authors)} authors from Zotero cache{age_str}")
                        return
            except Exception as e:
                print(f"⚠️  Cache read failed: {e}")
        
        # Extract from database if cache failed
        print("🔄 Extracting ALL authors from Zotero database...")
        self._extract_from_database()
        self._save_cache()
    
    def _extract_from_database(self, silent: bool = False):
        """Extract ALL authors from Zotero database (no thresholds)."""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        # Extract ALL authors (1+ papers) from Zotero
        query = """
        SELECT c.lastName, c.firstName, COUNT(*) as paper_count
        FROM creators c
        JOIN itemCreators ic ON c.creatorID = ic.creatorID
        WHERE ic.itemID NOT IN (SELECT itemID FROM deletedItems)
        AND ic.creatorTypeID = (SELECT creatorTypeID FROM creatorTypes WHERE creatorType = 'author')
        GROUP BY c.creatorID
        ORDER BY paper_count DESC
        """
        
        cursor.execute(query)
        results = cursor.fetchall()
        
        self.zotero_authors = []
        for last_name, first_name, count in results:
            if first_name:
                full_name = f"{first_name} {last_name}"
            else:
                full_name = last_name
            
            self.zotero_authors.append({
                'name': full_name,
                'last_name': last_name,
                'first_name': first_name or '',
                'paper_count': count
            })
        
        conn.close()
        
        if not silent:
            print(f"✅ Extracted {len(self.zotero_authors)} authors from Zotero")
    
    def _save_cache(self, silent: bool = False):
        """Save author list to cache file."""
        try:
            cache_data = {
                'zotero_authors': self.zotero_authors,
                'extracted_from': str(self.db_path),
                'version': '2.0',  # Simplified version
                'timestamp': datetime.now().isoformat()
            }
            
            with open(self.cache_file, 'w', encoding='utf-8') as f:
                json.dump(cache_data, f, indent=2, ensure_ascii=False)
            
            if not silent:
                print(f"💾 Cached {len(self.zotero_authors)} authors to: {self.cache_file}")
        except Exception as e:
            if not silent:
                print(f"⚠️  Cache save failed: {e}")
    
    def _extract_lastname(self, name: str) -> str:
        """
        Extract last name from author name (lowercase).

        Accepts initials and Last, First / First Last forms via parse_author_name.
        """
        parsed = parse_author_name(name or "")
        return (parsed.last_name or "").strip().lower()
    
    def _extract_given_name(self, name: str) -> str:
        """
        Extract given name from an author string (display form).

        Surname-only → empty string.
        """
        parsed = parse_author_name(name or "")
        return parsed.given_name or ""
    
    def _build_lastname_index(self):
        """Build simple last name index for all Zotero authors."""
        self.lastname_index = {}
        
        for author in self.zotero_authors:
            full_name = author['name']
            lastname = self._extract_lastname(full_name)
            
            if lastname not in self.lastname_index:
                self.lastname_index[lastname] = []
            
            self.lastname_index[lastname].append(full_name)
    
    def _filter_by_given_name(self, query_name: str, matches: List[Dict]) -> List[Dict]:
        """Keep Zotero authors whose given names are compatible with query_name.

        Surname-only queries return matches unchanged.
        """
        query = parse_author_name(query_name)
        if not query.has_given:
            return matches
        filtered = []
        for m in matches:
            cand_name = m.get("name") or ""
            # Prefer structured first_name/last_name when present
            first = m.get("first_name") or ""
            last = m.get("last_name") or ""
            if first or last:
                cand_raw = f"{first} {last}".strip() if first else last
            else:
                cand_raw = cand_name
            strength = authors_compatible(query_name, cand_raw)
            if strength != MATCH_NONE:
                filtered.append(m)
        return filtered
    
    def find_by_lastname(self, name: str) -> List[Dict]:
        """
        Find Zotero authors whose last name matches the given name.
        
        Args:
            name: Author name in any format (full name, "Last, First", or surname only)
            
        Returns:
            List of author dicts from zotero_authors (name, paper_count, etc.),
            preserving lastname_index order. Empty if no last-name match.
        """
        lastname = self._extract_lastname(name)
        if not lastname or lastname not in self.lastname_index:
            return []
        
        results = []
        seen = set()
        for full_name in self.lastname_index[lastname]:
            key = full_name.lower()
            if key in seen:
                continue
            seen.add(key)
            info = self.get_author_info(full_name)
            if info:
                results.append(info)
        return results
    
    def resolve_list_entries(self, name: str) -> List[Dict]:
        """
        Resolve a typed/extracted author name into selection-list entries.
        
        Exact full-name hit → one recognized entry (keep typed display name).
        Single last-name hit (surname-only or given-compatible) → recognized.
        Surname-only with multiple hits → one entry per Zotero creator.
        Full name / initials with multiple surname hits → filter by given-name
            compatibility (D./DH/D.H./David Hacket all match David Hackett);
            unique → resolve; multiple → list compatible only; none → keep typed.
        No match → one unrecognized entry (OCR suggestion if available).
        
        Each entry has: name, paper_count, recognized, recognized_as.
        """
        name = (name or "").strip()
        unknown = {
            'name': name,
            'paper_count': 0,
            'recognized': False,
            'recognized_as': None,
        }
        if not name:
            return [unknown]
        
        parsed = parse_author_name(name)
        # Prefer First Last display when user typed Last, First / brackets
        display_name = parsed.full_name if parsed.last_name else name
        
        exact = self.get_author_info(name) or self.get_author_info(display_name)
        if exact:
            return [{
                'name': display_name,
                'paper_count': exact.get('paper_count', 0),
                'recognized': True,
                'recognized_as': exact.get('name'),
            }]
        
        matches = self.find_by_lastname(name)
        if not matches:
            try:
                suggestion = self.suggest_ocr_correction(name)
                if suggestion:
                    return [{
                        'name': display_name,
                        'paper_count': suggestion.get('paper_count', 0),
                        'recognized': True,
                        'recognized_as': suggestion.get('corrected_name'),
                    }]
            except Exception:
                pass
            return [{
                'name': display_name,
                'paper_count': 0,
                'recognized': False,
                'recognized_as': None,
            }]
        
        if not parsed.has_given:
            # Surname-only
            if len(matches) == 1:
                match = matches[0]
                return [{
                    'name': display_name,
                    'paper_count': match.get('paper_count', 0),
                    'recognized': True,
                    'recognized_as': match.get('name'),
                }]
            return [{
                'name': m['name'],
                'paper_count': m.get('paper_count', 0),
                'recognized': True,
                'recognized_as': m['name'],
            } for m in matches]
        
        # Has given name / initials: filter by compatibility
        compatible = self._filter_by_given_name(name, matches)
        if len(compatible) == 1:
            match = compatible[0]
            return [{
                'name': match['name'],
                'paper_count': match.get('paper_count', 0),
                'recognized': True,
                'recognized_as': match['name'],
            }]
        if len(compatible) > 1:
            return [{
                'name': m['name'],
                'paper_count': m.get('paper_count', 0),
                'recognized': True,
                'recognized_as': m['name'],
            } for m in compatible]
        
        # Surname hits exist but given names incompatible — keep typed as unknown
        return [{
            'name': display_name,
            'paper_count': 0,
            'recognized': False,
            'recognized_as': None,
        }]
    
    def suggest_ocr_correction(self, extracted_name: str, max_distance: int = 2) -> Optional[Dict]:
        """
        Suggest OCR correction for an extracted name using edit distance.
        
        Checks all Zotero authors for potential OCR errors.
        Handles special characters and OCR artifacts (e.g., "$" -> "k").
        
        Args:
            extracted_name: The name extracted from OCR/AI
            max_distance: Maximum edit distance to consider (default: 2)
            
        Returns:
            Dict with correction info or None if no good match found:
                - corrected_name: Suggested correction
                - confidence: Match confidence (0-100)
                - distance: Edit distance
                - paper_count: Number of papers by this author
        """
        best_match = None
        best_similarity = 0
        
        extracted_lower = extracted_name.lower()
        
        # Try matching by lastname first (faster, handles OCR errors in first name)
        # lastname_index values are full-name strings, not author dicts
        lastname = self._extract_lastname(extracted_name)
        if lastname and lastname in self.lastname_index:
            for author_name in self.lastname_index[lastname]:
                author_lower = author_name.lower()
                
                similarity = SequenceMatcher(None, extracted_lower, author_lower).ratio()
                
                # Be more lenient for lastname matches (similarity > 0.7 instead of 0.8)
                if similarity > 0.7:
                    distance = self._edit_distance(extracted_lower, author_lower)
                    
                    if distance <= max_distance and similarity > best_similarity:
                        best_similarity = similarity
                        info = self.get_author_info(author_name)
                        best_match = {
                            'corrected_name': author_name,
                            'confidence': int(similarity * 100),
                            'distance': distance,
                            'paper_count': info['paper_count'] if info else 0,
                            'original_name': extracted_name
                        }
        
        # If no lastname match, try all authors (slower but more comprehensive)
        if not best_match:
            for author in self.zotero_authors:
                author_name = author['name']
                author_lower = author_name.lower()
                
                similarity = SequenceMatcher(None, extracted_lower, author_lower).ratio()
                
                if similarity > 0.8:  # Only consider good matches
                    distance = self._edit_distance(extracted_lower, author_lower)
                    
                    if distance <= max_distance and similarity > best_similarity:
                        best_similarity = similarity
                        best_match = {
                            'corrected_name': author_name,
                            'confidence': int(similarity * 100),
                            'distance': distance,
                            'paper_count': author['paper_count'],
                            'original_name': extracted_name
                        }
        
        return best_match
    
    def _edit_distance(self, s1: str, s2: str) -> int:
        """Calculate Levenshtein edit distance between two strings."""
        if len(s1) < len(s2):
            return self._edit_distance(s2, s1)
        
        if len(s2) == 0:
            return len(s1)
        
        previous_row = range(len(s2) + 1)
        for i, c1 in enumerate(s1):
            current_row = [i + 1]
            for j, c2 in enumerate(s2):
                # Cost of insertions, deletions, or substitutions
                insertions = previous_row[j + 1] + 1
                deletions = current_row[j] + 1
                substitutions = previous_row[j] + (c1 != c2)
                current_row.append(min(insertions, deletions, substitutions))
            previous_row = current_row
        
        return previous_row[-1]
    
    def validate_authors(self, extracted_authors: List[str], allow_partial_match: bool = True) -> Dict:
        """
        Validate extracted authors against Zotero collection.
        
        Checks all authors in your Zotero database for matches.
        
        Args:
            extracted_authors: List of author names from extraction
            allow_partial_match: If True (default), use last-name match then "any word"
                match. If False (e.g. for regex-extracted authors), use only last-name
                matching to avoid false positives from phrase fragments.
            
        Returns:
            Dict with validation results:
                - known_authors: List of authors found in Zotero
                - unknown_authors: List of new/unrecognized authors
                - ocr_corrections: List of suggested OCR corrections
                - confidence: Overall confidence (HIGH/MEDIUM/LOW)
                - coverage_pct: Percentage of known authors
        """
        if not extracted_authors:
            return {
                'known_authors': [],
                'unknown_authors': [],
                'ocr_corrections': [],
                'confidence': 'UNKNOWN',
                'coverage_pct': 0
            }
        
        known = []
        unknown = []
        corrections = []
        weak_matches = []
        
        for extracted_name in extracted_authors:
            parsed = parse_author_name(extracted_name)
            lastname = self._extract_lastname(extracted_name)
            matches = []
            lastname_hit = bool(lastname and lastname in self.lastname_index)
            
            if lastname_hit:
                matches = list(self.lastname_index[lastname])
            
            # Strategy 2: If no lastname match and partial allowed, try matching any part of the name.
            # Partial token matches are suggestions only (weak evidence).
            if not matches and allow_partial_match:
                extracted_lower = extracted_name.lower()
                extracted_words = [
                    w.strip() for w in extracted_lower.replace(',', ' ').split()
                    if len(w.strip()) >= 2
                ]
                for author in self.zotero_authors:
                    author_lower = author['name'].lower()
                    if any(word in author_lower for word in extracted_words):
                        matches.append(author['name'])
                seen = set()
                unique_matches = []
                for match in matches:
                    if match not in seen:
                        seen.add(match)
                        unique_matches.append(match)
                matches = unique_matches
            
            if matches and lastname_hit:
                # Filter by given-name / initial compatibility when query has given names
                if parsed.has_given:
                    compatible = [
                        m for m in matches
                        if authors_compatible(extracted_name, m) != MATCH_NONE
                    ]
                    if len(compatible) == 1:
                        known.append({
                            'name': compatible[0],
                            'original': extracted_name,
                            'match_type': 'given_compatible',
                            'alternatives': [],
                        })
                    elif len(compatible) > 1:
                        known.append({
                            'name': extracted_name,
                            'original': extracted_name,
                            'match_type': 'given_compatible_multiple',
                            'alternatives': compatible,
                        })
                    else:
                        # Same surname in Zotero but wrong given name — not a
                        # confirmed match; surface surname siblings as weak hints.
                        weak_matches.append({
                            'name': extracted_name,
                            'original': extracted_name,
                            'match_type': 'surname_only_hint',
                            'alternatives': matches,
                        })
                        unknown.append({
                            'name': extracted_name,
                            'suggestion': None,
                        })
                elif len(matches) == 1:
                    known.append({
                        'name': matches[0],
                        'original': extracted_name,
                        'match_type': 'lastname',
                        'alternatives': [],
                    })
                else:
                    known.append({
                        'name': extracted_name,
                        'original': extracted_name,
                        'match_type': 'lastname_multiple',
                        'alternatives': matches,
                    })
            elif matches:
                # Partial/token matches: keep as weak suggestions only.
                weak_matches.append({
                    'name': extracted_name,
                    'original': extracted_name,
                    'match_type': 'partial_multiple' if len(matches) > 1 else 'partial',
                    'alternatives': matches,
                })
            else:
                unknown.append({
                    'name': extracted_name,
                    'suggestion': None,
                })
        
        # Calculate confidence
        known_count = len(known)
        total_count = len(extracted_authors)
        coverage_pct = (known_count / total_count * 100) if total_count > 0 else 0
        
        if coverage_pct == 100:
            confidence = 'HIGH'
        elif coverage_pct >= 50:
            confidence = 'MEDIUM'
        else:
            confidence = 'LOW'
        
        return {
            'known_authors': known,
            'weak_author_matches': weak_matches,
            'unknown_authors': unknown,
            'ocr_corrections': corrections,
            'confidence': confidence,
            'coverage_pct': coverage_pct
        }
    
    def get_author_info(self, author_name: str) -> Optional[Dict]:
        """
        Get information about an author from Zotero collection.
        
        Matches First Last and Last, First as the same person when both
        surname and given name are present and equal (case-insensitive).
        """
        if not author_name or not str(author_name).strip():
            return None
        query = parse_author_name(author_name)
        query_lower = author_name.strip().lower()
        query_full = query.full_name.casefold() if query.last_name else ""
        
        for author in self.zotero_authors:
            name = author.get('name') or ''
            if name.lower() == query_lower:
                return author
            cand = parse_author_name(name)
            if query_full and cand.full_name.casefold() == query_full:
                return author
            # Structured fields
            first = (author.get('first_name') or '').strip()
            last = (author.get('last_name') or '').strip()
            if last and query.last_name and last.casefold() == query.last_name.casefold():
                if first and query.given_name:
                    if first.casefold() == query.given_name.casefold():
                        return author
                elif not first and not query.has_given:
                    return author
        
        return None
    

    
    def rebuild_cache(self):
        """Force rebuild of author cache from database (blocking)."""
        print("🔄 Rebuilding author cache...")
        self._extract_from_database()
        self._save_cache()
        print("✅ Cache rebuilt successfully")


if __name__ == "__main__":
    # Test the validator
    print("Testing AuthorValidator")
    print("=" * 80)
    
    try:
        validator = AuthorValidator()
        
        print(f"\nLoaded {len(validator.zotero_authors)} authors from Zotero")
        
        # Test cache age
        age = validator.cache_age_hours()
        if age:
            print(f"Cache age: {age:.2f} hours")
            print(f"Needs refresh (24h): {validator.needs_refresh()}")
        
        # Test validation
        print("\n" + "=" * 80)
        print("TEST 1: Validate known authors")
        print("=" * 80)
        
        test_authors = ["Per Selle", "Mary Douglas", "Jane Smith"]
        result = validator.validate_authors(test_authors)
        
        print(f"\nConfidence: {result['confidence']}")
        print(f"Coverage: {result['coverage_pct']:.1f}%")
        print(f"\nKnown authors: {len(result['known_authors'])}")
        for author in result['known_authors']:
            info = validator.get_author_info(author['name'])
            papers = info['paper_count'] if info else 0
            print(f"  ✅ {author['name']} ({papers} papers)")
        
        print(f"\nUnknown authors: {len(result['unknown_authors'])}")
        for author in result['unknown_authors']:
            print(f"  🆕 {author['name']}")
        
        # Test OCR correction
        print("\n" + "=" * 80)
        print("TEST 2: OCR error correction")
        print("=" * 80)
        
        test_ocr_names = [
            "Bernt Aard0l",  # Should correct to "Bernt Aardal"
            "Per Se11e",     # Should correct to "Per Selle"
        ]
        
        for name in test_ocr_names:
            correction = validator.suggest_ocr_correction(name)
            if correction:
                print(f"\n'{name}' → '{correction['corrected_name']}'")
                print(f"  Confidence: {correction['confidence']}%")
                print(f"  Distance: {correction['distance']}")
                print(f"  Author has {correction['paper_count']} papers in Zotero")
            else:
                print(f"\n'{name}' → No correction found")
        
        # Test lastname matching with different formats
        print("\n" + "=" * 80)
        print("TEST 3: Lastname matching (all formats)")
        print("=" * 80)
        
        test_formats = ["Eero Olli", "Olli, Eero", "E. Olli", "Olli E"]
        result = validator.validate_authors(test_formats)
        
        print(f"\nTested {len(test_formats)} different formats:")
        for author in result['known_authors']:
            print(f"  '{author['original']:15}' → {author['name']:20} ({author['match_type']})")
            if author.get('alternatives'):
                print(f"    Alternatives: {', '.join(author['alternatives'][:3])}")
        
        if result['unknown_authors']:
            print(f"\nUnknown: {len(result['unknown_authors'])}")
            for author in result['unknown_authors']:
                print(f"  ❌ {author['name']}")
        
        print("\n" + "=" * 80)
        print("✅ All tests completed")
        
    except Exception as e:
        print(f"❌ Error: {e}")
        import traceback
        traceback.print_exc()
