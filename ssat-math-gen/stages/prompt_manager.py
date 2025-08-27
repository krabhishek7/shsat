"""
Prompt Manager for Multi-Program Support

This module manages program-specific prompts and handles prompt customization
based on the selected test program.
"""

import os
import logging
from typing import Dict, Any, Optional
from pathlib import Path

class PromptManager:
    """Manages program-specific prompts and customization"""
    
    def __init__(self, config: Dict[str, Any], program):
        """Initialize the prompt manager"""
        self.config = config
        self.program = program
        self.logger = logging.getLogger(__name__)
        
        # Base prompts directory
        self.prompts_dir = Path("prompts")
        
        # Ensure directories exist
        self._ensure_directories()
        
    def _ensure_directories(self):
        """Ensure prompt directories exist"""
        self.prompts_dir.mkdir(exist_ok=True)
        
    def get_prompt(self, prompt_name: str, **kwargs) -> str:
        """
        Get a customized prompt for the current program
        
        Args:
            prompt_name: Name of the prompt file (without extension)
            **kwargs: Additional variables to substitute in the prompt
            
        Returns:
            Customized prompt string
        """
        # Try to load program-specific prompt first
        program_prompt_path = self.prompts_dir / f"{self.program.get_program_code()}.txt"
        
        if program_prompt_path.exists():
            prompt_content = self._load_prompt_file(program_prompt_path)
        else:
            # Fall back to base prompt
            base_prompt_path = self.prompts_dir / f"{prompt_name}.txt"
            if base_prompt_path.exists():
                prompt_content = self._load_prompt_file(base_prompt_path)
            else:
                raise FileNotFoundError(f"Prompt file '{prompt_name}.txt' not found")
        
        # Customize the prompt with program-specific information
        customized_prompt = self._customize_prompt(prompt_content, **kwargs)
        
        return customized_prompt
    
    def _load_prompt_file(self, file_path: Path) -> str:
        """Load prompt content from file"""
        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                return f.read()
        except Exception as e:
            self.logger.error(f"Failed to load prompt file {file_path}: {e}")
            raise
    
    def _customize_prompt(self, prompt_content: str, **kwargs) -> str:
        """Customize prompt with program-specific information"""
        # Get program-specific values
        program_info = {
            'PROGRAM_NAME': self.program.get_program_name(),
            'SUBJECT_NAME': self.program.get_subject_name(),
            'OPTIONS_COUNT': self.program.get_options_count(),
            'OPTION_LETTERS': self.program.get_option_letters(),
            'MAX_QUESTIONS': self.program.get_max_questions(),
            'OPTION_E': self._get_option_e_section(),
            'curriculum_structure': self._get_curriculum_structure()
        }
        
        # Add any additional kwargs
        program_info.update(kwargs)
        
        # Replace placeholders in the prompt
        customized_prompt = prompt_content
        for placeholder, value in program_info.items():
            if value is not None:
                customized_prompt = customized_prompt.replace(f"{{{placeholder}}}", str(value))
        
        return customized_prompt
    
    def _get_option_e_section(self) -> str:
        """Get the option E section based on program type"""
        if self.program.get_options_count() == 5:
            return ', {"letter": "E", "text": "question text", "is_correct": false}'
        else:
            return ""
    
    def _get_curriculum_structure(self) -> str:
        """Get formatted curriculum structure for the prompt"""
        try:
            curriculum = self.program.get_curriculum_summary()
            if not curriculum:
                return "Curriculum structure not available"
            
            structure_lines = []
            for unit, topics in curriculum.items():
                structure_lines.append(f"- {unit}:")
                for topic in topics:
                    structure_lines.append(f"  - {topic}")
            
            return "\n".join(structure_lines)
        except Exception as e:
            self.logger.warning(f"Failed to get curriculum structure: {e}")
            return "Curriculum structure not available"
    
    def list_available_prompts(self) -> Dict[str, str]:
        """List all available prompts for the current program"""
        available_prompts = {}
        
        # Check all prompts in the prompts directory
        if self.prompts_dir.exists():
            for prompt_file in self.prompts_dir.glob("*.txt"):
                prompt_name = prompt_file.stem
                if prompt_name == self.program.get_program_code():
                    available_prompts[prompt_name] = "Program-specific"
                else:
                    available_prompts[prompt_name] = "Base prompt"
        
        return available_prompts
    
    def create_program_prompt(self, prompt_name: str, base_prompt_name: str = None) -> bool:
        """
        Create a program-specific prompt by copying and customizing a base prompt
        
        Args:
            prompt_name: Name for the new program-specific prompt
            base_prompt_name: Name of the base prompt to customize (optional)
            
        Returns:
            True if successful, False otherwise
        """
        try:
            if base_prompt_name is None:
                # Use the same name as the target
                base_prompt_name = prompt_name
            
            base_prompt_path = self.prompts_dir / f"{base_prompt_name}.txt"
            if not base_prompt_path.exists():
                self.logger.error(f"Base prompt '{base_prompt_name}.txt' not found")
                return False
            
            # Load base prompt
            base_content = self._load_prompt_file(base_prompt_path)
            
            # Customize it
            customized_content = self._customize_prompt(base_content)
            
            # Save program-specific prompt
            program_prompt_path = self.prompts_dir / f"{prompt_name}.txt"
            with open(program_prompt_path, 'w', encoding='utf-8') as f:
                f.write(customized_content)
            
            self.logger.info(f"Created program-specific prompt: {program_prompt_path}")
            return True
            
        except Exception as e:
            self.logger.error(f"Failed to create program prompt '{prompt_name}': {e}")
            return False
    
    def get_prompt_variables(self) -> Dict[str, Any]:
        """Get all available prompt variables for the current program"""
        return {
            'PROGRAM_NAME': self.program.get_program_name(),
            'SUBJECT_NAME': self.program.get_subject_name(),
            'OPTIONS_COUNT': self.program.get_options_count(),
            'OPTION_LETTERS': self.program.get_option_letters(),
            'MAX_QUESTIONS': self.program.get_max_questions(),
            'OPTION_E': self._get_option_e_section(),
            'curriculum_structure': self._get_curriculum_structure()
        }
