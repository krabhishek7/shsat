#!/usr/bin/env python3
"""
Curriculum Enrichment Stage

This stage enriches generated questions by classifying them into the appropriate
curriculum categories (subject, unit, topic, difficulty) using the curriculum CSV file.
"""

import os
import json
import logging
import re
import pandas as pd
from typing import Dict, Any, List
from .llm_client import LLMClient


class CurriculumEnricher:
    """Enriches questions with curriculum classification using LLM analysis"""
    
    def __init__(self, config: Dict[str, Any], program):
        """Initialize the curriculum enricher"""
        self.config = config
        self.program = program
        self.logger = logging.getLogger(__name__)
        
        # Initialize LLM client
        self.llm_client = LLMClient(config)
        
        # Load curriculum data
        self.curriculum_data = self._load_curriculum_data()
        
        # Load enrichment prompt
        self.enrichment_prompt = self._load_enrichment_prompt()
        
        self.logger.info("CurriculumEnricher initialized")
    
    def _load_curriculum_data(self) -> pd.DataFrame:
        """Load curriculum data from CSV file"""
        try:
            curriculum_file = self.config.get('curriculum_file')
            if not curriculum_file:
                raise ValueError("No curriculum_file specified in config")
            
            # Look for curriculum file in references folder
            curriculum_path = os.path.join('references', curriculum_file)
            if not os.path.exists(curriculum_path):
                raise FileNotFoundError(f"Curriculum file not found: {curriculum_path}")
            
            # Load CSV
            df = pd.read_csv(curriculum_path)
            self.logger.info(f"Loaded curriculum with {len(df)} entries")
            
            return df
            
        except Exception as e:
            self.logger.error(f"Failed to load curriculum data: {e}")
            raise
    
    def _load_enrichment_prompt(self) -> str:
        """Load the curriculum enrichment prompt"""
        try:
            prompt_path = 'prompts/curriculum_enrichment.txt'
            if not os.path.exists(prompt_path):
                raise FileNotFoundError(f"Enrichment prompt not found: {prompt_path}")
            
            with open(prompt_path, 'r', encoding='utf-8') as f:
                prompt = f.read()
            
            return prompt
            
        except Exception as e:
            self.logger.error(f"Failed to load enrichment prompt: {e}")
            raise
    
    def _format_curriculum_structure(self) -> str:
        """Format curriculum data for the prompt"""
        try:
            # Group by subject and unit
            grouped = self.curriculum_data.groupby(['subject', 'unit'])
            
            formatted = []
            for (subject, unit), group in grouped:
                topics = group['topic'].tolist()
                formatted.append(f"**{subject}**")
                formatted.append(f"  - **{unit}**")
                for topic in topics:
                    formatted.append(f"    - {topic}")
                formatted.append("")
            
            return "\n".join(formatted)
            
        except Exception as e:
            self.logger.error(f"Failed to format curriculum structure: {e}")
            raise
    
    def _create_enrichment_prompt(self, question_data: Dict[str, Any]) -> str:
        """Create the enrichment prompt for a specific question"""
        try:
            # Format curriculum structure
            curriculum_structure = self._format_curriculum_structure()
            
            # Extract question components
            question_text = question_data.get('question_text', '')
            options = question_data.get('options', [])
            explanation = question_data.get('explanation', [])
            
            # Format options text
            options_text = ""
            if options:
                options_text = "\n".join([f"{opt['letter']}. {opt['text']}" for opt in options])
            
            # Format explanation text
            explanation_text = ""
            if explanation:
                explanation_text = "\n".join(explanation)
            
            # Get program name
            program_name = "Math"
            if self.program:
                try:
                    program_name = self.program.get_program_name()
                except Exception as e:
                    self.logger.warning(f"Could not get program name: {e}")
            
            # Create prompt
            try:
                prompt = self.enrichment_prompt.format(
                    program_name=program_name,
                    curriculum_structure=curriculum_structure,
                    question_text=question_text,
                    options_text=options_text,
                    explanation_text=explanation_text
                )
            except KeyError as e:
                self.logger.warning(f"Prompt formatting failed with key error: {e}, using fallback")
                # Use a simple fallback prompt
                prompt = f"""You are an expert math curriculum classifier. Classify this question:

Question: {question_text}

Return ONLY valid JSON:
{{
  "curriculum_classification": {{
    "subject": "Quantitative Math (SSAT Upper)",
    "unit": "Choose appropriate unit",
    "topic": "Choose appropriate topic", 
    "difficulty": "moderate",
    "reasoning": "Brief explanation"
  }}
}}"""
            
            return prompt
            
        except Exception as e:
            self.logger.error(f"Failed to create enrichment prompt: {e}")
            raise
    
    def _extract_classification(self, response: str) -> Dict[str, Any]:
        """Extract curriculum classification from LLM response"""
        try:
            # Try to find JSON in the response
            start_idx = response.find('{')
            end_idx = response.rfind('}') + 1
            
            if start_idx == -1 or end_idx == 0:
                raise ValueError("No JSON found in response")
            
            json_str = response[start_idx:end_idx]
            
            # Clean up the JSON string
            json_str = json_str.strip()
            
            # Try to parse the JSON
            try:
                classification = json.loads(json_str)
            except json.JSONDecodeError as json_error:
                self.logger.warning(f"JSON decode error: {json_error}, attempting to fix common issues")
                # Try to fix common JSON issues
                json_str = json_str.replace('\n', ' ').replace('\r', ' ')
                json_str = re.sub(r'\s+', ' ', json_str)
                classification = json.loads(json_str)
            
            # Validate structure
            if 'curriculum_classification' not in classification:
                raise ValueError("Response missing 'curriculum_classification' key")
            
            return classification['curriculum_classification']
            
        except Exception as e:
            self.logger.error(f"Failed to extract classification: {e}")
            raise
    
    def _validate_classification(self, classification: Dict[str, Any]) -> bool:
        """Validate that the classification matches the curriculum structure"""
        try:
            subject = classification.get('subject')
            unit = classification.get('unit')
            topic = classification.get('topic')
            difficulty = classification.get('difficulty')
            
            # Check if all required fields are present
            if not all([subject, unit, topic, difficulty]):
                self.logger.warning("Classification missing required fields")
                return False
            
            # Check if difficulty is valid
            valid_difficulties = ['easy', 'moderate', 'hard']  # Hardcoded since curriculum section removed
            if difficulty not in valid_difficulties:
                self.logger.warning(f"Invalid difficulty level: {difficulty}")
                return False
            
            # Check if the classification exists in curriculum
            curriculum_match = self.curriculum_data[
                (self.curriculum_data['subject'] == subject) &
                (self.curriculum_data['unit'] == unit) &
                (self.curriculum_data['topic'] == topic)
            ]
            
            if len(curriculum_match) == 0:
                self.logger.warning(f"Classification not found in curriculum: {subject} > {unit} > {topic}")
                return False
            
            return True
            
        except Exception as e:
            self.logger.error(f"Failed to validate classification: {e}")
            return False
    
    def enrich_question(self, question_data: Dict[str, Any]) -> Dict[str, Any]:
        """Enrich a single question with curriculum classification"""
        try:
            self.logger.info(f"Enriching question {question_data.get('question_number', 'unknown')}")
            
            # Create enrichment prompt
            prompt = self._create_enrichment_prompt(question_data)
            
            # Send to LLM
            system_message = f"You are an expert math curriculum classifier for {self.program.get_program_name() if self.program else 'Mathematics'}."
            response = self.llm_client.generate_response(
                prompt,
                system_message=system_message
            )
            
            # Extract classification
            classification = self._extract_classification(response)
            
            # Validate classification
            if not self._validate_classification(classification):
                self.logger.warning("Classification validation failed, using fallback")
                classification = self._get_fallback_classification(question_data)
            
            # Update question data
            enriched_question = question_data.copy()
            enriched_question.update({
                'subject': classification['subject'],
                'unit': classification['unit'],
                'topic': classification['topic'],
                'difficulty': classification['difficulty'],
                'curriculum_reasoning': classification.get('reasoning', '')
            })
            
            # Fix LaTeX formatting issues
            enriched_question = self._fix_latex_formatting(enriched_question)
            
            self.logger.info(f"Successfully enriched question with: {classification['subject']} > {classification['unit']} > {classification['topic']} ({classification['difficulty']})")
            
            return enriched_question
            
        except Exception as e:
            self.logger.error(f"Failed to enrich question: {e}")
            # Return question with fallback classification
            fallback = self._get_fallback_classification(question_data)
            enriched_question = question_data.copy()
            enriched_question.update(fallback)
            
            # Fix LaTeX formatting issues even for fallback
            enriched_question = self._fix_latex_formatting(enriched_question)
            return enriched_question
    
    def _get_fallback_classification(self, question_data: Dict[str, Any]) -> Dict[str, Any]:
        """Get fallback classification when LLM enrichment fails"""
        try:
            # Try to analyze the question content to get a better fallback
            question_text = question_data.get('question_text', '').lower()
            
            # Determine unit based on question content
            if any(word in question_text for word in ['equation', 'solve', 'variable', 'x', 'y']):
                unit = 'Algebra'
                topic = 'Linear Equations ( variables)'
            elif any(word in question_text for word in ['triangle', 'angle', 'parallel', 'quadrilateral']):
                unit = 'Geometry and Measurement'
                topic = 'Lines, Angles, & Triangles'
            elif any(word in question_text for word in ['money', 'dollar', 'cost', 'price']):
                unit = 'Problem Solving'
                topic = 'Algebra'
            elif any(word in question_text for word in ['fraction', 'divide', 'multiply']):
                unit = 'Numbers and Operations'
                topic = 'Fractions, Decimals, & Percents'
            else:
                unit = 'Problem Solving'
                topic = 'Problem Solving'
            
            fallback = {
                'subject': 'Quantitative Math (SSAT Upper)',
                'unit': unit,
                'topic': topic,
                'difficulty': 'moderate',  # Safe default
                'curriculum_reasoning': 'Intelligent fallback classification based on question content'
            }
            
            self.logger.info(f"Using intelligent fallback classification: {fallback['subject']} > {fallback['unit']} > {fallback['topic']}")
            
            return fallback
            
        except Exception as e:
            self.logger.error(f"Failed to get fallback classification: {e}")
            # Ultimate fallback
            return {
                'subject': 'Mathematics',
                'unit': 'General',
                'topic': 'Problem Solving',
                'difficulty': 'moderate',
                'curriculum_reasoning': 'Emergency fallback classification'
            }
    
    def enrich_questions(self, questions: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Enrich a list of questions with curriculum classification"""
        try:
            self.logger.info(f"Starting curriculum enrichment for {len(questions)} questions")
            
            enriched_questions = []
            for i, question in enumerate(questions):
                self.logger.info(f"Enriching question {i+1}/{len(questions)}")
                enriched_question = self.enrich_question(question)
                enriched_questions.append(enriched_question)
            
            self.logger.info(f"Successfully enriched {len(enriched_questions)} questions")
            return enriched_questions
            
        except Exception as e:
            self.logger.error(f"Failed to enrich questions: {e}")
            raise
    
    def run(self) -> Dict[str, Any]:
        """Run the curriculum enrichment stage"""
        try:
            self.logger.info("Starting curriculum enrichment stage")
            
            # Load questions from previous stage
            # Prefer generated consolidated questions if available, else fallback
            questions_path = os.path.join('output', 'questions.json')
            if not os.path.exists(questions_path):
                questions_path = os.path.join('output', 'parsed_questions.json')
            if not os.path.exists(questions_path):
                raise FileNotFoundError(f"Questions file not found: {questions_path}")
            
            with open(questions_path, 'r', encoding='utf-8') as f:
                data = json.load(f)
            
            questions = data.get('questions', [])
            # Respect configured question limit (use first N)
            limit_n = self.config.get('last_n_questions') or self.config.get('max_questions')
            if isinstance(limit_n, int) and limit_n > 0:
                questions = questions[:limit_n]
            if not questions:
                raise ValueError("No questions found in parsed_questions.json")
            
            # Enrich questions
            enriched_questions = self.enrich_questions(questions)
            
            # Save enriched questions
            enriched_data = {'questions': enriched_questions}
            output_path = os.path.join('output', 'enriched_questions.json')
            
            with open(output_path, 'w', encoding='utf-8') as f:
                json.dump(enriched_data, f, indent=2, ensure_ascii=False)
            
            self.logger.info(f"Curriculum enrichment completed. Saved {len(enriched_questions)} enriched questions to {output_path}")
            
            return {
                'status': 'success',
                'enriched_questions': len(enriched_questions),
                'output_file': output_path
            }
            
        except Exception as e:
            self.logger.error(f"Curriculum enrichment stage failed: {e}")
            raise
    
    def _fix_latex_formatting(self, question_data: Dict[str, Any]) -> Dict[str, Any]:
        """Fix common LaTeX formatting issues in question data"""
        try:
            # Fix question text
            if 'question_text' in question_data:
                question_data['question_text'] = self._fix_latex_text(question_data['question_text'])
            
            # Fix options
            if 'options' in question_data and isinstance(question_data['options'], list):
                for option in question_data['options']:
                    if 'text' in option:
                        option['text'] = self._fix_latex_text(option['text'])
            
            # Fix explanation
            if 'explanation' in question_data and isinstance(question_data['explanation'], list):
                fixed_explanation = []
                for step in question_data['explanation']:
                    fixed_explanation.append(self._fix_latex_text(step))
                question_data['explanation'] = fixed_explanation
            
            return question_data
            
        except Exception as e:
            self.logger.warning(f"Failed to fix LaTeX formatting: {e}")
            return question_data
    
    def _fix_latex_text(self, text: str) -> str:
        """Fix common LaTeX formatting issues in text"""
        if not isinstance(text, str):
            return text
        
        try:
            original_text = text
            
            # Fix malformed fractions (rac{...} -> \frac{...})
            if 'rac{' in text:
                self.logger.info("Found 'rac{' pattern, fixing...")
                text = re.sub(r'rac\{([^}]*)\}', r'\\frac{\1}', text)
                if text != original_text:
                    self.logger.info("Fixed 'rac{' pattern")
            
            # Clean up malformed LaTeX patterns step by step
            text = re.sub(r'\\f+\\frac', r'\\frac', text)
            text = re.sub(r'\\f+\\([a-zA-Z]+)', r'\\\\\1', text)
            text = re.sub(r'\\f+\\([^)]*\))', r'\1', text)
            
            # Fix double backslashes
            text = re.sub(r'\\\\frac', r'\\frac', text)
            text = re.sub(r'\\\\sqrt', r'\\sqrt', text)
            text = re.sub(r'\\\\times', r'\\times', text)
            
            # Convert math delimiters first (avoid matching $$ with the single-$ rule)
            text = re.sub(r'\$\$(.+?)\$\$', r'\\(\1\\)', text, flags=re.DOTALL)
            text = re.sub(r'(?<!\\)\$(?!\$)(.+?)(?<!\\)\$', r'\\(\1\\)', text, flags=re.DOTALL)
            
            # Finally, escape currency dollars before digits ($7.50 -> \$7.50)
            text = re.sub(r'(?<!\\)\$(?=\s*\d)', r'\\$', text)
            
            return text
            
        except Exception as e:
            self.logger.warning(f"Failed to fix LaTeX text: {e}")
            return text
