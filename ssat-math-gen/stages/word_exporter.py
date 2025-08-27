"""
Stage 7: Word Document Export

This stage generates the final Word document with all questions, answers, classifications, and images.
"""

import os
import re
import random
import string
import json
import logging
from typing import Dict, Any
from docx import Document
from docx.shared import Inches
from docx.enum.text import WD_PARAGRAPH_ALIGNMENT

class WordExporter:
    """Generates Word document with all SSAT content"""
    
    def __init__(self, config: Dict[str, Any], program=None):
        """Initialize the word exporter"""
        self.config = config
        self.program = program  # Program interface for validation and formatting
        self.logger = logging.getLogger(__name__)
        
        # Generate tracking ID for this run
        import random
        import string
        self.tracking_id = ''.join(random.choices(string.ascii_uppercase + string.digits, k=6))
        
        # Data storage
        self.questions = {}
        self.answers = {}
        self.classifications = {}
        
    def run(self) -> Dict[str, Any]:
        """Run the word export stage"""
        self.logger.info("Starting Word document export stage")
        
        try:
            # Parse enriched questions file (prefer enriched, fallback to basic)
            enriched_file = os.path.join('output', 'enriched_questions.json')
            questions_file = os.path.join('output', 'questions.json')
            
            if os.path.exists(enriched_file):
                with open(enriched_file, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                questions = data.get('questions', [])
                self.logger.info(f"Parsed {len(questions)} enriched questions")
            elif os.path.exists(questions_file):
                with open(questions_file, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                questions = data.get('questions', [])
                self.logger.info(f"Parsed {len(questions)} basic questions (enrichment not available)")
            else:
                raise FileNotFoundError(f"Neither enriched_questions.json nor questions.json found in output folder")
            
            # Respect configured limit if available
            limit_n = self.config.get('last_n_questions') or self.config.get('max_questions')
            if isinstance(limit_n, int) and limit_n > 0:
                questions = questions[:limit_n]
            if not questions:
                raise ValueError("No questions found in questions file")
            
            # Test content sanitization
            self.logger.info("Testing content sanitization...")
            if questions:
                sample_question = questions[0].get('question_text', '')
                sample_explanation = questions[0].get('explanation', [''])[0] if questions[0].get('explanation') else ''
                
                sanitized_question = self._sanitize_text(sample_question)
                sanitized_explanation = self._sanitize_text(sample_explanation)
                
                self.logger.info(f"Sample question sanitization: '{sample_question[:50]}...' -> '{sanitized_question[:50]}...'")
                self.logger.info(f"Sample explanation sanitization: '{sample_explanation[:50]}...' -> '{sanitized_explanation[:50]}...'")
                self.logger.info("Content sanitization test passed")
            
            # Generate Word document
            # Get input filename for naming
            input_file = self.config.get('input_file', 'Math-Test.md')
            base_name = input_file.replace('.md', '').replace('_', ' ').replace('-', ' ')
            output_filename = f"{base_name}.docx"
            output_file = os.path.join('output', output_filename)
            self.logger.info(f"Generating Word document: {output_file}")
            
            doc = Document()
            self._add_title_page(doc, len(questions))
            
            # Add each question
            for question in questions:
                try:
                    self._add_question_block(doc, question)
                except Exception as e:
                    self.logger.error(f"Failed to add question {question.get('question_number', 'unknown')}: {e}")
                    # Continue with other questions
                    continue
            
            # Save document
            try:
                doc.save(output_file)
                self.logger.info(f"Word document saved successfully: {output_file}")
            except Exception as e:
                self.logger.error(f"Failed to save Word document: {e}")
                raise
            
            self.logger.info("Word document generated successfully")
            
            return {
                'status': 'success',
                'output_file': output_file,
                'questions_processed': len(questions)
            }
            
        except Exception as e:
            self.logger.error(f"Word export failed: {e}")
            raise
    
    def _add_title_page(self, doc: Document, question_count: int) -> None:
        """Add title page to the document with required @title and @description tags"""
        try:
            # Get input filename for title
            input_file = self.config.get('input_file', 'Math-Test.md')
            title = input_file.replace('.md', '').replace('_', ' ').replace('-', ' ')
            
            # Add @title tag
            doc.add_paragraph(f"@title {title}")
            
            # Add @description tag - use program or config to set subject properly
            subject_line = "SHSAT Mathematics" if (self.config.get('program') == 'shsat') else "SSAT Upper Level Mathematics"
            doc.add_paragraph(f"@description {subject_line} Practice Test with comprehensive coverage of quantitative math topics including algebra, geometry, and problem-solving.")
            
            # Add spacing
            doc.add_paragraph("")
            
        except Exception as e:
            self.logger.error(f"Failed to add title page: {e}")
            raise
    
    def _parse_input_files(self):
        """Parse all input files for Word generation"""
        # Parse questions from JSON
        questions_file = os.path.join('output', 'questions.json')
        self._parse_questions_json(questions_file)
        
        # Parse answers from JSON
        answers_file = os.path.join('output', 'answers.json')
        self._parse_answers_json(answers_file)
        
        # Parse classifications from JSON
        classifications_file = os.path.join('output', 'classifications.json')
        self._parse_classifications_json(classifications_file)
    
    def _parse_questions_json(self, filepath: str):
        """Parse the questions JSON file"""
        self.logger.info(f"Parsing questions JSON file: {filepath}")
        
        try:
            with open(filepath, 'r', encoding='utf-8') as f:
                data = json.load(f)
            
            questions = data.get('questions', [])
            for question in questions:
                q_num = question['question_number']
                self.questions[q_num] = {
                    'text': question['question_text'],
                    'options': [(opt['letter'], opt['text']) for opt in question['options']],
                    'images': question.get('images', [])
                }
            
            self.logger.info(f"Parsed {len(self.questions)} questions")
            
        except Exception as e:
            self.logger.error(f"Error parsing questions JSON: {e}")
            raise
    
    def _parse_answers_json(self, filepath: str):
        """Parse the answers JSON file"""
        self.logger.info(f"Parsing answers JSON file: {filepath}")
        
        try:
            with open(filepath, 'r', encoding='utf-8') as f:
                data = json.load(f)
            
            answers = data.get('answers', [])
            for answer in answers:
                q_num = answer['question_number']
                self.answers[q_num] = {
                    'correct_answer': answer['correct_answer'],
                    'explanation': answer['explanation']
                }
            
            self.logger.info(f"Parsed {len(self.answers)} answers")
            
        except Exception as e:
            self.logger.error(f"Error parsing answers JSON: {e}")
            raise
    
    def _parse_classifications_json(self, filepath: str):
        """Parse the classifications JSON file"""
        self.logger.info(f"Parsing classifications JSON file: {filepath}")
        
        try:
            with open(filepath, 'r', encoding='utf-8') as f:
                data = json.load(f)
            
            classifications = data.get('classifications', [])
            for classification in classifications:
                q_num = classification['question_number']
                self.classifications[q_num] = {
                    'subject': classification['subject'],
                    'unit': classification['unit'],
                    'topic': classification['topic'],
                    'difficulty': classification['difficulty']
                }
            
            self.logger.info(f"Parsed {len(self.classifications)} classifications")
            
        except Exception as e:
            self.logger.error(f"Error parsing classifications JSON: {e}")
            raise
    
    def _validate_data(self):
        """Validate that all data is complete and consistent"""
        question_numbers = set(self.questions.keys())
        answer_numbers = set(self.answers.keys())
        classification_numbers = set(self.classifications.keys())
        
        if question_numbers != answer_numbers or question_numbers != classification_numbers:
            missing_questions = answer_numbers - question_numbers
            missing_answers = question_numbers - answer_numbers
            missing_classifications = question_numbers - classification_numbers
            
            if missing_questions:
                self.logger.warning(f"Missing questions for answers: {sorted(missing_questions)}")
            if missing_answers:
                self.logger.warning(f"Missing answers for questions: {sorted(missing_answers)}")
            if missing_classifications:
                self.logger.warning(f"Missing classifications for questions: {sorted(missing_classifications)}")
    
    def _generate_word_document(self) -> str:
        """Generate the Word document with all questions"""
        # Generate output filename with random string
        random_chars = ''.join(random.choices(string.ascii_uppercase + string.digits, k=6))
        output_filename = f"SSAT_Practice_Test_{random_chars}.docx"
        output_file = os.path.join('output', output_filename)
        
        self.logger.info(f"Generating Word document: {output_file}")
        
        doc = Document()
        
        # Add title
        title = doc.add_heading('SSAT Upper Level Math Practice Test', 0)
        title.alignment = WD_PARAGRAPH_ALIGNMENT.CENTER
        
        # Process each question
        for question_num in sorted(self.questions.keys()):
            if question_num not in self.answers or question_num not in self.classifications:
                self.logger.warning(f"Missing data for question {question_num}, skipping")
                continue
            
            try:
                question_data = self.questions[question_num]
                answer_data = self.answers[question_num]
                classification_data = self.classifications[question_num]
                
                # Add question block
                self._add_question_block(doc, question_num, question_data, answer_data, classification_data)
                
            except Exception as e:
                self.logger.error(f"Failed to add question {question_num}: {e}")
                # Add a placeholder for the failed question
                doc.add_paragraph(f"@question [ERROR: Failed to process question {question_num}]")
                doc.add_paragraph("@instruction Select the best answer.")
                doc.add_paragraph("@difficulty Unknown")
                doc.add_paragraph(f"@Order {question_num}")
                doc.add_paragraph("@option [ERROR: Question processing failed]")
                doc.add_paragraph("@explanation")
                doc.add_paragraph("This question could not be processed due to an error.")
                doc.add_paragraph("@subject Unknown")
                doc.add_paragraph("@unit Unknown")
                doc.add_paragraph("@topic Unknown")
                doc.add_paragraph("@plusmarks 1")
                doc.add_paragraph("")
                continue
        
        # Save document with error handling
        try:
            doc.save(output_file)
            self.logger.info(f"Word document saved successfully: {output_file}")
        except Exception as e:
            self.logger.error(f"Failed to save Word document: {e}")
            # Try to identify the problematic content
            self.logger.error("This might be due to XML-incompatible content. Check the sanitization.")
            raise
        
        return output_file
    
    def _add_question_block(self, doc: Document, question: Dict[str, Any]) -> None:
        """Add a complete question block to the document using the required tagging format"""
        try:
            # Extract question data
            question_num = question.get('question_number', 'Unknown')
            question_text = self._sanitize_text(question.get('question_text', ''))
            options = question.get('options', [])
            correct_answer = question.get('correct_answer', '')
            explanation = question.get('explanation', [])
            subject = question.get('subject', '')
            unit = question.get('unit', '')
            topic = question.get('topic', '')
            difficulty = question.get('difficulty', '')
            
            # If SHSAT, force subject tag to SHSAT Mathematics
            if (self.config.get('program') == 'shsat'):
                subject = 'SHSAT Mathematics'
            
            # Add question using the required tagging format
            doc.add_paragraph(f"@question {question_text}")
            
            # Add instruction (same for all questions)
            doc.add_paragraph("@instruction Choose the best answer from the options provided.")
            
            # Add difficulty
            doc.add_paragraph(f"@difficulty {difficulty}")
            
            # Add order (question number)
            doc.add_paragraph(f"@Order {question_num}")
            
            # Add options
            for option in options:
                # Remove letters A/B/C/D/E from output formatting and from the text itself
                text = self._sanitize_text(option.get('text', ''))
                text = self._strip_option_prefix(text)
                is_correct = option.get('is_correct', False)
                if is_correct:
                    doc.add_paragraph(f"@@option {text}")
                else:
                    doc.add_paragraph(f"@option {text}")
            
            # Add explanation
            doc.add_paragraph("@explanation")
            if explanation and isinstance(explanation, list):
                for step in explanation:
                    step_text = self._sanitize_text(step)
                    doc.add_paragraph(step_text)
            elif explanation:
                doc.add_paragraph(self._sanitize_text(str(explanation)))
            else:
                doc.add_paragraph("No explanation provided.")
            
            # Add classification tags
            doc.add_paragraph(f"@subject {subject}")
            doc.add_paragraph(f"@unit {unit}")
            doc.add_paragraph(f"@topic {topic}")
            
            # Add plusmarks (always 1 for each question)
            doc.add_paragraph("@plusmarks 1")
            
            # Add spacing between questions
            doc.add_paragraph("")
            
        except Exception as e:
            self.logger.error(f"Failed to add question block: {e}")
            raise
    
    def _add_formatted_explanation(self, doc, explanation_text):
        """Add explanation with proper step formatting"""
        # Look for step patterns like "Step 1:", "Step 2:", etc.
        step_pattern = r'Step\s*\d+:\s*'
        if re.search(step_pattern, explanation_text):
            # Split by step indicators and add each step separately
            steps = re.split(step_pattern, explanation_text)
            for i, step in enumerate(steps):
                if step.strip():
                    # Add the step number back and format
                    if i > 0:  # Skip the first empty part
                        doc.add_paragraph(f"Step {i}: {step.strip()}")
        else:
            # Just add the explanation as is (already sanitized)
            doc.add_paragraph(explanation_text)
    
    def _sanitize_text(self, text: str) -> str:
        """Sanitize text while preserving LaTeX (e.g., \frac, \( ... \), \sqrt)."""
        if not isinstance(text, str):
            return str(text)

        # Only strip non-printable control characters that can break DOCX XML
        for ch in [
            '\x00','\x01','\x02','\x03','\x04','\x05','\x06','\x07','\x08',
            '\x0b','\x0c','\x0e','\x0f','\x10','\x11','\x12','\x13','\x14',
            '\x15','\x16','\x17','\x18','\x19','\x1a','\x1b','\x1c','\x1d','\x1e','\x1f'
        ]:
            text = text.replace(ch, '')

        # Normalize LaTeX inline delimiters: use \( ... \) for math, keep $ only for currency
        try:
            text = self._normalize_latex_inline(text)
        except Exception:
            # Best-effort; continue with sanitization
            pass

        # Ensure valid UTF-8 encoding
        try:
            text.encode('utf-8')
        except UnicodeEncodeError:
            text = text.encode('utf-8', errors='ignore').decode('utf-8')

        return text.strip()

    def _normalize_latex_inline(self, text: str) -> str:
        """Normalize inline LaTeX delimiters.
        Steps:
        - Collapse currency mistakenly wrapped with math
        - Convert $$...$$ and $...$ to \( ... \)
        - Finally escape any remaining currency dollars ($123 -> \$123) and remove stray non-currency dollars
        """
        import re

        s = text

        # Collapse patterns like $\$ 28,000$ -> \$28,000
        s = re.sub(r"\$\s*\\\$\s*([0-9][\d,]*(?:\.[0-9]+)?)\s*\$", r"\\$\1", s)

        # Convert block math $$...$$ to \( ... \)
        s = re.sub(r"\$\$(.+?)\$\$", r"\\(\1\\)", s, flags=re.DOTALL)

        # Convert inline math $...$ to \( ... \) (avoid already-escaped \$)
        s = re.sub(r"(?<!\\)\$(?!\$)(.+?)(?<!\\)\$", r"\\(\1\\)", s, flags=re.DOTALL)

        # Escape remaining currency dollars before digits
        s = re.sub(r"(?<!\\)\$(?=\s*\d)", r"\\$", s)

        # Remove stray escaped dollars before digits that are NOT currency context
        s = re.sub(r"\\\$(?=\s*\d)(?![^\n]{0,20}\b(dollar|usd|price|cost|money)s?\b)", r"", s, flags=re.IGNORECASE)

        return s

    def _strip_option_prefix(self, text: str) -> str:
        """Remove leading option prefixes like 'A. ', '(B) ', 'C) ', '[D] ' from option text"""
        try:
            import re
            # Patterns: A.  B)  (C)  [D]  E : with optional spaces
            text = re.sub(r'^\s*[\(\[]?[A-Ea-e][\)\].:\)]\s+', '', text)
            # Also handle cases like 'A ' followed by space only
            text = re.sub(r'^\s*[A-Ea-e]\s+', '', text)
            # Remove redundant 'Option A:' style prefixes
            text = re.sub(r'^\s*Option\s+[A-Ea-e]\s*[:.-]?\s+', '', text, flags=re.IGNORECASE)
            return text.strip()
        except Exception:
            return text
    
    def _test_content_sanitization(self):
        """Test content sanitization on sample data to catch issues early"""
        self.logger.info("Testing content sanitization...")
        
        try:
            # Test with a sample question
            if self.questions:
                sample_q = next(iter(self.questions.values()))
                sample_text = sample_q['text']
                sanitized = self._sanitize_text(sample_text)
                self.logger.info(f"Sample question sanitization: '{sample_text[:50]}...' -> '{sanitized[:50]}...'")
            
            # Test with a sample answer
            if self.answers:
                sample_a = next(iter(self.answers.values()))
                sample_explanation = sample_a['explanation']
                if isinstance(sample_explanation, list):
                    sample_explanation = sample_explanation[0] if sample_explanation else "No explanation"
                sanitized = self._sanitize_text(sample_explanation)
                self.logger.info(f"Sample explanation sanitization: '{sample_explanation[:50]}...' -> '{sanitized[:50]}...'")
            
            self.logger.info("Content sanitization test passed")
            
        except Exception as e:
            self.logger.warning(f"Content sanitization test failed: {e}")
            # Continue anyway, but log the warning
