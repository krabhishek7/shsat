"""
Program Interface - Abstract Base Class for Test Programs

This module provides an abstract interface for different test programs (SSAT, SHSAT, etc.)
Each program implements specific validation rules, formatting requirements, and curriculum handling.
"""

import os
import csv
import logging
from abc import ABC, abstractmethod
from typing import Dict, Any, List, Optional, Tuple

class ProgramInterface(ABC):
    """Abstract base class for test program implementations"""
    
    def __init__(self, config: Dict[str, Any]):
        """Initialize the program interface with configuration"""
        self.config = config
        self.logger = logging.getLogger(self.__class__.__name__)
        self.curriculum_data = self._load_curriculum()
        
    @abstractmethod
    def get_program_name(self) -> str:
        """Return the human-readable program name"""
        pass
    
    @abstractmethod
    def get_program_code(self) -> str:
        """Return the program code identifier"""
        pass
    
    def get_options_count(self) -> int:
        """Get the number of answer options for this program"""
        return self.config.get('question_format', {}).get('options_count', 5)
    
    def get_option_letters(self) -> List[str]:
        """Get the option letters for this program (A-E for SSAT, A-D for SHSAT)"""
        options_count = self.get_options_count()
        if options_count == 4:
            return ['A', 'B', 'C', 'D']
        elif options_count == 5:
            return ['A', 'B', 'C', 'D', 'E']
        else:
            # Fallback for custom option counts
            return [chr(65 + i) for i in range(options_count)]
    
    def get_correct_answer_format(self) -> str:
        """Get the correct answer format string"""
        return self.config.get('question_format', {}).get('correct_answer_format', 'A-E')
    
    def get_max_questions(self) -> int:
        """Get the maximum number of questions for this program"""
        return self.config.get('max_questions', 25)  # Default to 25
    
    def get_subject_name(self) -> str:
        """Get the subject name for this program"""
        return self.config.get('curriculum', {}).get('subject_name', 'Unknown Subject')
    
    def validate_question_format(self, question: Dict[str, Any]) -> Tuple[bool, List[str]]:
        """Validate question format according to program rules"""
        errors = []
        
        # Check options count
        options = question.get('options', [])
        expected_count = self.get_options_count()
        if len(options) != expected_count:
            errors.append(f"Expected {expected_count} options, got {len(options)}")
        
        # Check option letters
        expected_letters = self.get_option_letters()
        for i, option in enumerate(options):
            if not isinstance(option, dict):
                errors.append(f"Option {i+1} is not a dictionary")
                continue
                
            letter = option.get('letter', '')
            if i < len(expected_letters) and letter != expected_letters[i]:
                errors.append(f"Option {i+1} should have letter '{expected_letters[i]}', got '{letter}'")
            
            if 'is_correct' not in option:
                errors.append(f"Option {letter} missing 'is_correct' field")
        
        # Check that exactly one option is correct
        correct_options = [opt for opt in options if opt.get('is_correct', False)]
        if len(correct_options) != 1:
            errors.append(f"Expected exactly 1 correct option, got {len(correct_options)}")
        
        # Check correct_answer field matches correct option
        correct_answer = question.get('correct_answer', '')
        correct_letter = next((opt['letter'] for opt in options if opt.get('is_correct', False)), None)
        if correct_answer != correct_letter:
            errors.append(f"correct_answer '{correct_answer}' doesn't match correct option letter '{correct_letter}'")
        
        return len(errors) == 0, errors
    
    def validate_curriculum_match(self, classification: Dict[str, Any]) -> Tuple[bool, List[str]]:
        """Validate that classification matches curriculum structure"""
        errors = []
        
        if not self.curriculum_data:
            return True, []  # No curriculum data to validate against
        
        unit = classification.get('unit', '')
        topic = classification.get('topic', '')
        subject = classification.get('subject', '')
        
        # Validate subject
        expected_subject = self.get_subject_name()
        if subject != expected_subject:
            errors.append(f"Subject should be '{expected_subject}', got '{subject}'")
        
        # Validate unit exists in curriculum
        if unit not in self.curriculum_data:
            errors.append(f"Unit '{unit}' not found in curriculum. Available units: {list(self.curriculum_data.keys())}")
            return False, errors
        
        # Validate topic exists under unit
        valid_topics = self.curriculum_data[unit]
        if topic not in valid_topics:
            errors.append(f"Topic '{topic}' not found under unit '{unit}'. Available topics: {valid_topics}")
        
        # Validate difficulty
        difficulty = classification.get('difficulty', '')
        valid_difficulties = self.config.get('curriculum', {}).get('difficulty_levels', ['easy', 'moderate', 'hard'])
        if difficulty not in valid_difficulties:
            errors.append(f"Difficulty '{difficulty}' not valid. Must be one of: {valid_difficulties}")
        
        return len(errors) == 0, errors
    
    def format_question_prompt(self, base_prompt: str, **kwargs) -> str:
        """Format the base prompt with program-specific requirements"""
        options_count = self.get_options_count()
        option_letters = self.get_option_letters()
        
        # Replace placeholders in the prompt
        formatted_prompt = base_prompt.replace('{OPTIONS_COUNT}', str(options_count))
        formatted_prompt = formatted_prompt.replace('{OPTION_LETTERS}', '-'.join(option_letters))
        formatted_prompt = formatted_prompt.replace('{SUBJECT_NAME}', self.get_subject_name())
        
        # Add program-specific instructions
        program_instructions = self._get_program_specific_instructions()
        if program_instructions:
            formatted_prompt += f"\n\n{program_instructions}"
        
        return formatted_prompt
    
    def _get_program_specific_instructions(self) -> str:
        """Get program-specific instructions for question generation"""
        return ""  # Override in subclasses
    
    def _load_curriculum(self) -> Dict[str, List[str]]:
        """Load curriculum data from CSV file"""
        curriculum_file = self.config.get('curriculum_file', '')
        if not curriculum_file:
            self.logger.warning("No curriculum file specified in config")
            return {}
        
        curriculum_path = os.path.join('references', curriculum_file)
        curriculum_data = {}
        
        try:
            if not os.path.exists(curriculum_path):
                self.logger.warning(f"Curriculum file not found: {curriculum_path}")
                return {}
            
            with open(curriculum_path, 'r', encoding='utf-8') as f:
                reader = csv.DictReader(f)
                for row in reader:
                    unit = row.get('unit', '').strip()
                    topic = row.get('topic', '').strip()
                    if unit and topic:
                        if unit not in curriculum_data:
                            curriculum_data[unit] = []
                        curriculum_data[unit].append(topic)
            
            self.logger.info(f"Loaded curriculum data with {len(curriculum_data)} units")
            return curriculum_data
            
        except Exception as e:
            self.logger.error(f"Error loading curriculum: {e}")
            return {}
    
    def get_curriculum_summary(self) -> str:
        """Get a formatted summary of the curriculum for prompts"""
        if not self.curriculum_data:
            return "Curriculum data not available."
        
        summary = f"Available curriculum units and topics for {self.get_program_name()}:\n"
        for unit, topics in self.curriculum_data.items():
            summary += f"\n{unit}:\n"
            for topic in topics:
                summary += f"  - {topic}\n"
        
        return summary
    
    def validate_config(self) -> Tuple[bool, List[str]]:
        """Validate the program configuration"""
        errors = []
        
        # Check required fields
        required_fields = [
            'program', 'program_name', 'question_format.options_count',
            'question_format.correct_answer_format'
        ]
        
        for field in required_fields:
            keys = field.split('.')
            value = self.config
            for key in keys:
                if key not in value:
                    errors.append(f"Missing required field: {field}")
                    break
                value = value[key]
        
        # Validate options count
        options_count = self.get_options_count()
        if options_count not in [4, 5]:
            errors.append(f"Options count must be 4 or 5, got {options_count}")
        
        # Validate correct answer format
        correct_format = self.get_correct_answer_format()
        if options_count == 4 and correct_format != "A-D":
            errors.append(f"For 4 options, correct_answer_format should be 'A-D', got '{correct_format}'")
        elif options_count == 5 and correct_format != "A-E":
            errors.append(f"For 5 options, correct_answer_format should be 'A-E', got '{correct_format}'")
        
        return len(errors) == 0, errors
