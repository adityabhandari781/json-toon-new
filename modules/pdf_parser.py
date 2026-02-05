"""
PDF to JSON converter - Extract structured data from PDFs
"""

from typing import Dict, List, Any, Optional
from pathlib import Path
import json
import re
from loguru import logger


class PDFParser:
    """Parse PDFs and extract structured JSON data."""

    def __init__(self):
        self.supported_formats = ['.pdf']

    def pdf_to_json(self, pdf_path: str, schema_hint: Optional[str] = None) -> Dict[str, Any]:
        """
        Convert PDF to structured JSON.

        Args:
            pdf_path: Path to PDF file
            schema_hint: Optional hint about structure (e.g., 'invoice', 'resume', 'research_paper')

        Returns:
            Structured JSON data
        """
        logger.info(f"Parsing PDF: {pdf_path}")

        try:
            # Import PDF libraries
            import pymupdf  # PyMuPDF for text extraction
        except ImportError:
            logger.error("PyMuPDF not installed. Run: uv pip install pymupdf")
            raise ImportError("Please install: uv pip install pymupdf")

        pdf_file = Path(pdf_path)
        if not pdf_file.exists():
            raise FileNotFoundError(f"PDF not found: {pdf_path}")

        # Extract text and metadata
        doc = pymupdf.open(pdf_path)
        metadata = doc.metadata

        extracted_data = {
            "document_type": schema_hint or "unknown",
            "metadata": {
                "title": metadata.get("title", ""),
                "author": metadata.get("author", ""),
                "subject": metadata.get("subject", ""),
                "creator": metadata.get("creator", ""),
                "producer": metadata.get("producer", ""),
                "creation_date": metadata.get("creationDate", ""),
                "total_pages": len(doc)
            },
            "content": []
        }

        # Extract text from each page
        for page_num, page in enumerate(doc, start=1):
            text = page.get_text()

            # Extract structured data based on schema hint
            if schema_hint:
                page_data = self._parse_by_schema(text, schema_hint, page_num)
            else:
                page_data = self._parse_generic(text, page_num)

            extracted_data["content"].append(page_data)

        doc.close()

        logger.success(f"Extracted {len(extracted_data['content'])} pages from PDF")
        return extracted_data

    def _parse_generic(self, text: str, page_num: int) -> Dict[str, Any]:
        """Generic parsing - extract sections, paragraphs, tables."""

        # Split into lines
        lines = text.strip().split('\n')

        # Detect structure
        sections = []
        current_section = None

        for line in lines:
            line = line.strip()
            if not line:
                continue

            # Detect headers (all caps, short lines)
            if line.isupper() and len(line) < 50:
                if current_section:
                    sections.append(current_section)
                current_section = {
                    "heading": line,
                    "content": []
                }
            elif current_section:
                current_section["content"].append(line)
            else:
                # No section yet, create default
                if not current_section:
                    current_section = {
                        "heading": "Content",
                        "content": []
                    }
                current_section["content"].append(line)

        if current_section:
            sections.append(current_section)

        # Extract key-value pairs (e.g., "Name: John Doe")
        key_values = self._extract_key_values(text)

        return {
            "page": page_num,
            "sections": sections,
            "key_value_pairs": key_values,
            "raw_text": text[:500]  # First 500 chars as preview
        }

    def _parse_by_schema(self, text: str, schema_hint: str, page_num: int) -> Dict[str, Any]:
        """Parse based on document type hint."""

        if schema_hint == "invoice":
            return self._parse_invoice(text, page_num)
        elif schema_hint == "resume":
            return self._parse_resume(text, page_num)
        elif schema_hint == "research_paper":
            return self._parse_research_paper(text, page_num)
        else:
            return self._parse_generic(text, page_num)

    def _parse_invoice(self, text: str, page_num: int) -> Dict[str, Any]:
        """Parse invoice structure."""

        # Extract common invoice fields
        invoice_data = {
            "page": page_num,
            "type": "invoice",
            "invoice_number": self._extract_field(text, r"invoice\s*#?\s*:?\s*(\S+)", "INV"),
            "date": self._extract_field(text, r"date\s*:?\s*(\d{1,2}[/-]\d{1,2}[/-]\d{2,4})", "DATE"),
            "total": self._extract_field(text, r"total\s*:?\s*\$?\s*([\d,]+\.?\d*)", "AMOUNT"),
            "items": [],
            "raw_text": text
        }

        return invoice_data

    def _parse_resume(self, text: str, page_num: int) -> Dict[str, Any]:
        """Parse resume/CV structure."""

        resume_data = {
            "page": page_num,
            "type": "resume",
            "name": self._extract_name(text),
            "email": self._extract_field(text, r"[\w\.-]+@[\w\.-]+\.\w+", "EMAIL"),
            "phone": self._extract_field(text, r"\+?\d[\d\s\-()]{8,}", "PHONE"),
            "sections": self._extract_sections(text),
            "skills": self._extract_skills(text)
        }

        return resume_data

    def _parse_research_paper(self, text: str, page_num: int) -> Dict[str, Any]:
        """Parse research paper structure."""

        paper_data = {
            "page": page_num,
            "type": "research_paper",
            "title": self._extract_title(text),
            "authors": self._extract_authors(text),
            "abstract": self._extract_abstract(text),
            "sections": self._extract_sections(text)
        }

        return paper_data

    def _extract_field(self, text: str, pattern: str, field_name: str) -> Optional[str]:
        """Extract field using regex pattern."""
        match = re.search(pattern, text, re.IGNORECASE)
        return match.group(1) if match else None

    def _extract_key_values(self, text: str) -> Dict[str, str]:
        """Extract key-value pairs like 'Name: John Doe'."""
        key_values = {}

        # Pattern: "Key: Value" or "Key : Value"
        pattern = r"([A-Z][A-Za-z\s]+?)\s*:\s*([^\n]+)"
        matches = re.findall(pattern, text)

        for key, value in matches:
            key = key.strip()
            value = value.strip()
            if len(key) < 30 and len(value) < 200:  # Reasonable limits
                key_values[key] = value

        return key_values

    def _extract_name(self, text: str) -> Optional[str]:
        """Extract person name from resume."""
        # Usually the first line or first capitalized words
        lines = text.strip().split('\n')
        for line in lines[:5]:  # Check first 5 lines
            line = line.strip()
            if re.match(r'^[A-Z][a-z]+ [A-Z][a-z]+', line):
                return line
        return None

    def _extract_skills(self, text: str) -> List[str]:
        """Extract skills section."""
        skills = []

        # Look for skills section
        skills_match = re.search(r"SKILLS?:?\s*\n(.*?)(?:\n\n|\Z)", text, re.IGNORECASE | re.DOTALL)
        if skills_match:
            skills_text = skills_match.group(1)
            # Split by comma, bullet, or newline
            skills = re.split(r'[,•\n]', skills_text)
            skills = [s.strip() for s in skills if s.strip()]

        return skills

    def _extract_sections(self, text: str) -> List[Dict[str, str]]:
        """Extract document sections."""
        sections = []

        # Detect section headers (all caps or title case at start of line)
        section_pattern = r'^([A-Z][A-Z\s]+|[A-Z][a-z]+(?:\s+[A-Z][a-z]+)*)\s*$'

        lines = text.split('\n')
        current_section = None

        for line in lines:
            if re.match(section_pattern, line.strip()):
                if current_section:
                    sections.append(current_section)
                current_section = {
                    "title": line.strip(),
                    "content": ""
                }
            elif current_section:
                current_section["content"] += line + "\n"

        if current_section:
            sections.append(current_section)

        return sections

    def _extract_title(self, text: str) -> Optional[str]:
        """Extract paper title (usually first significant line)."""
        lines = text.strip().split('\n')
        for line in lines[:10]:
            line = line.strip()
            if len(line) > 20 and not line.startswith('http'):
                return line
        return None

    def _extract_authors(self, text: str) -> List[str]:
        """Extract author names."""
        # Look for author patterns
        author_pattern = r'([A-Z][a-z]+ [A-Z]\. [A-Z][a-z]+)'
        authors = re.findall(author_pattern, text)
        return authors[:10]  # Limit to 10 authors

    def _extract_abstract(self, text: str) -> Optional[str]:
        """Extract abstract section."""
        abstract_match = re.search(r'ABSTRACT\s*\n(.*?)(?:\n\n|\d+\.\s+INTRODUCTION)', text, re.IGNORECASE | re.DOTALL)
        if abstract_match:
            return abstract_match.group(1).strip()
        return None

    def batch_pdf_to_json(self, pdf_directory: str, output_dir: str, schema_hint: Optional[str] = None):
        """Convert all PDFs in directory to JSON."""
        logger.info(f"Batch processing PDFs from: {pdf_directory}")

        pdf_dir = Path(pdf_directory)
        out_dir = Path(output_dir)
        out_dir.mkdir(parents=True, exist_ok=True)

        pdf_files = list(pdf_dir.glob("*.pdf"))

        for pdf_file in pdf_files:
            try:
                json_data = self.pdf_to_json(str(pdf_file), schema_hint)

                # Save to JSON
                output_file = out_dir / f"{pdf_file.stem}.json"
                with open(output_file, 'w', encoding='utf-8') as f:
                    json.dump(json_data, f, indent=2, ensure_ascii=False)

                logger.success(f"Converted: {pdf_file.name} → {output_file.name}")
            except Exception as e:
                logger.error(f"Failed to process {pdf_file.name}: {e}")

        logger.success(f"Batch processing complete: {len(pdf_files)} PDFs")
