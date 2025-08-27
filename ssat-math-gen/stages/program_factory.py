"""
Program Factory - Creates and manages program instances

This module provides a factory pattern for creating the appropriate program
implementation based on configuration, allowing easy switching between
different test programs (SSAT, SHSAT, etc.).
"""

import logging
from typing import Dict, Any, Type, List
from .program_interface import ProgramInterface
from .generic_math_program import GenericMathProgram

class ProgramFactory:
    """Factory class for creating program-specific instances"""
    
    # Map program codes to their respective classes
    _programs = {
        'ssat': GenericMathProgram,
        'shsat': GenericMathProgram,
    }
    
    @classmethod
    def create_program(cls, program_code: str, config: Dict[str, Any] = None) -> 'ProgramInterface':
        """Create a program instance based on the program code"""
        if program_code not in cls._programs:
            available = list(cls._programs.keys())
            raise ValueError(f"Unknown program code: {program_code}. Available: {available}")
        
        program_class = cls._programs[program_code]
        # Ensure config has the program code
        if config is None:
            config = {}
        config['program'] = program_code
        program_instance = program_class(config)
        
        logging.info(f"Created program instance: {program_instance.get_program_name()}")
        return program_instance
    
    @classmethod
    def get_available_programs(cls) -> List[Dict[str, str]]:
        """Get a list of available programs with their codes and names"""
        programs = []
        for code, cls in cls._programs.items():
            try:
                program_instance = cls({'program': code})
                programs.append({
                    'code': code,
                    'name': program_instance.get_program_name(),
                })
            except Exception as e:
                logging.warning(f"Could not instantiate {code}: {e}")
        
        return programs
    
    @classmethod
    def register_program(cls, program_code: str, program_class: Type[ProgramInterface]):
        """Register a new program type"""
        if not issubclass(program_class, ProgramInterface):
            raise ValueError(f"Program class must inherit from ProgramInterface")
        
        cls._programs[program_code] = program_class
        logging.info(f"Registered new program: {program_code}")
    
    @classmethod
    def get_program_info(cls, program_code: str) -> Dict[str, Any]:
        """Get information about a specific program"""
        if program_code not in cls._programs:
            raise ValueError(f"Unknown program: {program_code}")
        
        # Create a temporary instance to get program info
        temp_config = {'program': program_code}
        program_instance = cls._programs[program_code](temp_config)
        
        return {
            'code': program_code,
            'name': program_instance.get_program_name(),
            'options_count': program_instance.get_options_count(),
            'correct_answer_format': program_instance.get_correct_answer_format(),
            'subject_name': program_instance.get_subject_name(),
        }
