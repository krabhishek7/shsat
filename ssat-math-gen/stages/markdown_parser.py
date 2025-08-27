"""
Markdown Parser Stage

This module parses markdown files containing test questions and extracts them into
a structured JSON format for further processing by the pipeline.
"""

import os
import re
import json
import logging
from pathlib import Path
from typing import Dict, Any, List, Optional, Tuple

class MarkdownParser:
    """Parser for markdown files containing test questions"""
    
    def __init__(self, config: Dict[str, Any]):
        """Initialize the markdown parser with configuration"""
        self.config = config
        self.logger = logging.getLogger(self.__class__.__name__)
        
    def parse_markdown_file(self, file_path: str = None) -> Dict[str, Any]:
        """Parse a markdown file and extract questions with options"""
        try:
            # Get input file path from config if not provided
            if not file_path:
                file_path = os.path.join(
                    self.config['input_folder'], 
                    self.config['input_file']
                )
            
            with open(file_path, 'r', encoding='utf-8') as f:
                content = f.read()
            
            self.logger.info(f"Parsing markdown file: {file_path}")
            
            # Split content into sections by question numbers
            questions = self._extract_questions(content)
            
            self.logger.info(f"Extracted {len(questions)} questions from markdown file")
            
            # Save parsed questions to output
            output_path = os.path.join("output", "parsed_questions.json")
            saved_path = self.save_parsed_questions(questions, output_path)
            
            # Return result in pipeline format
            return {
                "status": "success",
                "questions_count": len(questions),
                "output_files": [saved_path],
                "questions": questions
            }
            
        except Exception as e:
            self.logger.error(f"Error parsing markdown file {file_path}: {e}")
            raise
    
    def _extract_questions(self, content: str) -> List[Dict[str, Any]]:
        """Extract individual questions from markdown content"""
        questions = []
        
        try:
            # Use a more robust approach: find all question numbers first
            question_pattern = r'(?:^|\n\s*)(\d+[\.\)])\s*'
            question_matches = list(re.finditer(question_pattern, content))
            
            if not question_matches:
                # Fallback: treat entire content as one question
                questions.append({
                    "question_number": "1",
                    "question_text": content.strip(),
                    "has_options": False,
                    "options": [],
                    "original_format": "markdown",
                    "needs_mcq_generation": True,
                    "prompt_type": "shsat_no_mcq_generation"
                })
                return questions
            
            # Process each question
            for i, match in enumerate(question_matches):
                question_number = match.group(1)
                start_pos = match.end()
                
                # Find end of this question (start of next question or end of content)
                if i + 1 < len(question_matches):
                    end_pos = question_matches[i + 1].start()
                else:
                    end_pos = len(content)
                
                # Extract question content
                question_content = content[start_pos:end_pos].strip()
                
                # Extract options from the question content
                options = self._extract_options(question_content)
                
                # Build question data
                question_data = self._build_question_data(question_number, question_content, options)
                if question_data:
                    questions.append(question_data)
                    self.logger.info(f"Extracted question {question_number} with {len(options)} options")
            
        except Exception as e:
            self.logger.error(f"Error extracting questions: {e}")
            # Fallback: try to extract at least one question
            if content.strip():
                questions.append({
                    "question_number": "1",
                    "question_text": content.strip(),
                    "has_options": False,
                    "options": [],
                    "original_format": "markdown",
                    "needs_mcq_generation": True,
                    "prompt_type": "shsat_no_mcq_generation"
                })
        
        return questions
    
    def _contains_options(self, text: str) -> bool:
        """Check if text contains multiple choice options"""
        # Look for patterns like (A), (B), (C), (D) or A., B., C., D.
        option_patterns = [
            r'\([A-Z]\)',  # (A), (B), (C), (D)
            r'[A-Z]\.',    # A., B., C., D.
            r'[A-Z]\)',    # A), B), C), D)
        ]
        
        for pattern in option_patterns:
            if re.search(pattern, text):
                return True
        return False
    
    def _extract_options(self, text: str) -> List[Dict[str, Any]]:
        """Extract multiple choice options from text"""
        options = []
        
        # Handle various option formats - prioritize the most common ones
        option_patterns = [
            r'\(([A-Z])\)\s*(.+?)(?=\([A-Z]\)|$)',  # (A) text
            r'([A-Z])\.\s*(.+?)(?=[A-Z]\.|$)',      # A. text
            r'([A-Z])\)\s*(.+?)(?=[A-Z]\)|$)',      # A) text
        ]
        
        # Try each pattern
        for pattern in option_patterns:
            matches = re.findall(pattern, text, re.DOTALL)
            if matches:
                for letter, text_content in matches:
                    option = {
                        "letter": letter,
                        "text": text_content.strip(),
                        "is_correct": False  # Will be determined later
                    }
                    options.append(option)
                break
        
        # If no options found with regex patterns, try line-by-line extraction
        if not options:
            lines = text.split('\n')
            for line in lines:
                line = line.strip()
                # Look for lines starting with (A), (B), etc.
                if re.match(r'^\([A-Z]\)', line):
                    match = re.match(r'^\(([A-Z])\)\s*(.+)', line)
                    if match:
                        letter, text_content = match.groups()
                        option = {
                            "letter": letter,
                            "text": text_content.strip(),
                            "is_correct": False
                        }
                        options.append(option)
                # Also look for lines starting with A., B., etc.
                elif re.match(r'^[A-Z]\.', line):
                    match = re.match(r'^([A-Z])\.\s*(.+)', line)
                    if match:
                        letter, text_content = match.groups()
                        option = {
                            "letter": letter,
                            "text": text_content.strip(),
                            "is_correct": False
                        }
                        options.append(option)
        
        # Sort options by letter to ensure correct order
        options.sort(key=lambda x: x['letter'])
        
        return options
    
    def _build_question_data(self, question_number: str, question_text: str, options: List[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
        """Build question data structure"""
        if not question_text.strip():
            return None
        
        # Clean question number
        clean_number = re.sub(r'[\.\)]', '', question_number).strip()
        
        question_data = {
            "question_number": clean_number,
            "question_text": question_text.strip(),
            "has_options": len(options) > 0,
            "options": options,
            "original_format": "markdown"
        }
        
        # Determine if question needs MCQ generation
        if len(options) >= 4:  # SSAT has 5 options, SHSAT has 4
            question_data["needs_mcq_generation"] = False
            question_data["prompt_type"] = "ssat_question_generation"  # Default to SSAT
        else:
            question_data["needs_mcq_generation"] = True
            question_data["prompt_type"] = "shsat_no_mcq_generation"
        
        return question_data
    
    def save_parsed_questions(self, questions: List[Dict[str, Any]], output_path: str) -> str:
        """Save parsed questions to JSON file"""
        try:
            output_file = Path(output_path)
            output_file.parent.mkdir(parents=True, exist_ok=True)
            
            with open(output_file, 'w', encoding='utf-8') as f:
                json.dump({"questions": questions}, f, indent=2, ensure_ascii=False)
            
            self.logger.info(f"Saved {len(questions)} parsed questions to {output_path}")
            return str(output_file)
            
        except Exception as e:
            self.logger.error(f"Error saving parsed questions: {e}")
            raise
