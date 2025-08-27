"""
Generic Math Program Implementation

This module provides a simple, configurable implementation for math test programs
(SSAT, SHSAT, etc.) without the complexity of program-specific files.
"""

from typing import Dict, Any, List
from .program_interface import ProgramInterface

class GenericMathProgram(ProgramInterface):
    """Generic math program implementation that works for SSAT, SHSAT, etc."""
    
    def get_program_name(self) -> str:
        """Return the human-readable program name from config"""
        program_code = self.config.get('program', 'math').upper()
        if program_code == 'SSAT':
            return 'SSAT Upper Level Mathematics'
        elif program_code == 'SHSAT':
            return 'SHSAT Mathematics'
        else:
            return f'{program_code} Mathematics'
    
    def get_program_code(self) -> str:
        """Return the program code identifier from config"""
        return self.config.get('program', 'math')
    
    def get_options_count(self) -> int:
        """Get the number of answer options for this program"""
        return self.config.get('question_format', {}).get('options_count', 5)
    
    def get_option_letters(self) -> List[str]:
        """Get the option letters for this program"""
        options_count = self.get_options_count()
        if options_count == 4:
            return ['A', 'B', 'C', 'D']  # SHSAT format
        elif options_count == 5:
            return ['A', 'B', 'C', 'D', 'E']  # SSAT format
        else:
            # Fallback for custom option counts
            return [chr(65 + i) for i in range(options_count)]
    
    def get_correct_answer_format(self) -> str:
        """Get the correct answer format string"""
        options_count = self.get_options_count()
        if options_count == 4:
            return 'A-D'
        elif options_count == 5:
            return 'A-E'
        else:
            return f'A-{chr(64 + options_count)}'
    
    def get_subject_name(self) -> str:
        """Get the subject name for this program"""
        program_code = self.config.get('program', 'math').upper()
        if program_code == 'SSAT':
            return 'Quantitative Math (SSAT Upper)'
        elif program_code == 'SHSAT':
            return 'Mathematics (SHSAT)'
        else:
            return 'Mathematics'
