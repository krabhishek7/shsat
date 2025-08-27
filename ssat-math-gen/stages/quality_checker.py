"""
Stage: Quality Checker

This stage validates generated questions against a comprehensive set of rules
extracted from the generation prompts to ensure quality and consistency.
"""

import os
import json
import logging
import re
from typing import Dict, Any, List, Tuple
from pathlib import Path

class QualityChecker:
    """Validates generated questions against quality rules"""
    
    def __init__(self, config: Dict[str, Any], program=None):
        """Initialize the quality checker"""
        self.config = config
        self.program = program  # Program interface for validation and formatting
        self.logger = logging.getLogger(__name__)
        
        # Define validation rules extracted from the prompt
        self.validation_rules = self._define_validation_rules()
        
        self.logger.info("QualityChecker initialized with validation rules")
    
    def _define_validation_rules(self) -> Dict[str, Any]:
        """Define comprehensive validation rules based on the prompt requirements"""
        # Derive program-aware parameters
        options_count = 5
        valid_letters = ["A", "B", "C", "D", "E"]
        subject_pattern = r"Quantitative Math \(SSAT Upper.*\)"
        if self.program is not None:
            try:
                options_count = int(self.program.get_options_count())
                valid_letters = self.program.get_option_letters()
                # Escape parentheses for regex; use exact subject string if available
                import re
                subj = self.program.get_subject_name()
                subject_pattern = re.escape(subj)
            except Exception:
                pass

        return {
            "required_fields": {
                "question_number": {"type": "int", "range": (1, 25), "required": True},
                "question_text": {"type": "str", "required": True, "min_length": 10},
                "options": {"type": "list", "required": True, "exact_length": options_count},
                "correct_answer": {"type": "str", "required": True, "valid_values": valid_letters},
                "explanation": {"type": "list", "required": True, "min_length": 3},
                "subject": {"type": "str", "required": True, "pattern": subject_pattern},
                "unit": {"type": "str", "required": True, "min_length": 1},
                "topic": {"type": "str", "required": True, "min_length": 1},
                "difficulty": {"type": "str", "required": True, "valid_values": ["easy", "moderate", "hard"]},
                "images": {"type": "list", "required": True}
            },
            "latex_formatting": {
                "required_patterns": [
                    r'\\\\([a-zA-Z]+)\\{[^}]*\\}',  # \frac{}, \sqrt{}, etc.
                    r'\\\\([a-zA-Z]+)',  # \alpha, \beta, etc.
                ],
                "forbidden_patterns": [
                    r'rac\{',  # Missing backslash in frac (simplified)
                    r'\$[^$]*\$',  # Dollar signs instead of \(...\)
                    r'\\textcircled\\{[^}]*\\}',  # Incorrect degree symbol
                    r'\\textless',  # Incorrect inequality symbols
                    r'\\textgreater'
                ],
                "required_wrapping": r'\\([^)]*\\)',  # All math must be in \(...\)
            },
            "option_validation": {
                "letter_format": r'^[A-E]$',
                "exactly_one_correct": True,
                "no_letter_prefix": True  # Options shouldn't start with A/B/C/D/E
            },
            "explanation_validation": {
                "step_format": r'^Step \d+:',  # Must start with "Step X:"
                "min_steps": 3,
                "human_tone": True,  # Should sound human-written
                "conclusion_required": True
            },
            "mathematical_consistency": {
                "correct_answer_matches_option": True,
                "all_numbers_in_latex": True,
                "balanced_braces": True
            },
            "question_variation": {
                "check_similarity": True,
                "max_similarity_threshold": 0.7,  # Questions should be less than 70% similar
                "require_different_numbers": True,
                "require_different_variables": True,
                "require_different_context": True
            }
        }
    
    def run_quality_check(self, questions_file: str = None) -> Dict[str, Any]:
        """Run comprehensive quality check on generated questions"""
        try:
            if questions_file is None:
                # Prefer enriched questions if available, fallback to basic questions
                enriched_file = os.path.join("output", "enriched_questions.json")
                if os.path.exists(enriched_file):
                    questions_file = enriched_file
                    self.logger.info("Using enriched questions for quality check")
                else:
                    questions_file = os.path.join("output", self.config['output_structure']['questions_json'])
                    self.logger.info("Using basic questions for quality check")
            
            if not os.path.exists(questions_file):
                raise FileNotFoundError(f"Questions file not found: {questions_file}")
            
            self.logger.info(f"Starting quality check on: {questions_file}")
            
            # Load questions
            with open(questions_file, 'r', encoding='utf-8') as f:
                questions_data = json.load(f)
            
            questions = questions_data.get('questions', [])
            if not questions:
                raise ValueError("No questions found in the file")
            
            self.logger.info(f"Loaded {len(questions)} questions for quality check")
            
            # Debug: Check the first few characters of each question to see what we're actually reading
            for i, q in enumerate(questions[:2]):  # Check first 2 questions
                question_text = q.get('question_text', '')[:100]  # First 100 chars
                self.logger.info(f"Question {i+1} text preview: {question_text}")
            
            # Run comprehensive validation
            validation_results = self._validate_all_questions(questions)
            
            # Generate quality report
            quality_report = self._generate_quality_report(validation_results)
            
            # Save quality report
            self._save_quality_report(quality_report)
            
            self.logger.info("Quality check completed successfully")
            return quality_report
            
        except Exception as e:
            self.logger.error(f"Quality check failed: {e}")
            raise
    
    def _validate_all_questions(self, questions: List[Dict[str, Any]]) -> Dict[str, Any]:
        """Validate all questions against the defined rules"""
        validation_results = {
            "total_questions": len(questions),
            "passed_questions": 0,
            "failed_questions": 0,
            "question_details": [],
            "overall_score": 0.0,
            "critical_issues": [],
            "warnings": []
        }
        
        for i, question in enumerate(questions):
            question_num = question.get('question_number', i + 1)
            self.logger.info(f"Validating question {question_num}")
            
            # Run all validation checks
            question_validation = self._validate_single_question(question, question_num)
            validation_results["question_details"].append(question_validation)
            
            if question_validation["passed"]:
                validation_results["passed_questions"] += 1
            else:
                validation_results["failed_questions"] += 1
                
                # Track critical issues
                if question_validation["critical_issues"]:
                    validation_results["critical_issues"].extend([
                        f"Q{question_num}: {issue}" for issue in question_validation["critical_issues"]
                    ])
                
                # Track warnings
                if question_validation["warnings"]:
                    validation_results["warnings"].extend([
                        f"Q{question_num}: {warning}" for warning in question_validation["warnings"]
                    ])
        
        # Calculate overall score
        if validation_results["total_questions"] > 0:
            validation_results["overall_score"] = (
                validation_results["passed_questions"] / validation_results["total_questions"]
            ) * 100
        
        return validation_results
    
    def _validate_single_question(self, question: Dict[str, Any], question_num: int) -> Dict[str, Any]:
        """Validate a single question against all rules"""
        validation_result = {
            "question_number": question_num,
            "passed": True,
            "errors": [],
            "warnings": [],
            "critical_issues": [],
            "field_validation": {},
            "latex_validation": {},
            "option_validation": {},
            "explanation_validation": {}
        }
        
        # 1. Required fields validation
        field_validation = self._validate_required_fields(question)
        validation_result["field_validation"] = field_validation
        if not field_validation["passed"]:
            validation_result["passed"] = False
            validation_result["errors"].extend(field_validation["errors"])
            validation_result["critical_issues"].extend(field_validation["errors"])
        
        # 2. LaTeX formatting validation
        latex_validation = self._validate_latex_formatting(question)
        validation_result["latex_validation"] = latex_validation
        if not latex_validation["passed"]:
            validation_result["passed"] = False
            validation_result["errors"].extend(latex_validation["errors"])
            validation_result["critical_issues"].extend(latex_validation["errors"])
        
        # 3. Option validation
        option_validation = self._validate_options(question)
        validation_result["option_validation"] = option_validation
        if not option_validation["passed"]:
            validation_result["passed"] = False
            validation_result["errors"].extend(option_validation["errors"])
            validation_result["critical_issues"].extend(option_validation["errors"])
        
        # 4. Explanation validation
        explanation_validation = self._validate_explanation(question)
        validation_result["explanation_validation"] = explanation_validation
        if not explanation_validation["passed"]:
            validation_result["passed"] = False
            validation_result["warnings"].extend(explanation_validation["warnings"])
        
        # 5. Mathematical consistency validation
        consistency_validation = self._validate_mathematical_consistency(question)
        if not consistency_validation["passed"]:
            validation_result["passed"] = False
            validation_result["errors"].extend(consistency_validation["errors"])
            validation_result["critical_issues"].extend(consistency_validation["errors"])
        
        # 6. Question variation validation (if we have multiple questions)
        if hasattr(self, '_previous_questions') and self._previous_questions:
            variation_validation = self._validate_question_variation(question, self._previous_questions)
            if not variation_validation["passed"]:
                validation_result["passed"] = False
                validation_result["errors"].extend(variation_validation["errors"])
                validation_result["critical_issues"].extend(variation_validation["errors"])
        
        # Store this question for future variation checks
        if not hasattr(self, '_previous_questions'):
            self._previous_questions = []
        self._previous_questions.append(question)
        
        return validation_result
    
    def _validate_required_fields(self, question: Dict[str, Any]) -> Dict[str, Any]:
        """Validate that all required fields are present and correct"""
        result = {"passed": True, "errors": []}
        rules = self.validation_rules["required_fields"]
        
        for field_name, field_rules in rules.items():
            if field_rules["required"]:
                if field_name not in question:
                    result["passed"] = False
                    result["errors"].append(f"Missing required field: {field_name}")
                    continue
                
                field_value = question[field_name]
                
                # Type validation
                if field_rules["type"] == "int":
                    if not isinstance(field_value, int):
                        result["passed"] = False
                        result["errors"].append(f"Field {field_name} must be integer, got {type(field_value)}")
                    elif "range" in field_rules:
                        min_val, max_val = field_rules["range"]
                        if not (min_val <= field_value <= max_val):
                            result["passed"] = False
                            result["errors"].append(f"Field {field_name} must be between {min_val} and {max_val}")
                
                elif field_rules["type"] == "str":
                    if not isinstance(field_value, str):
                        result["passed"] = False
                        result["errors"].append(f"Field {field_name} must be string, got {type(field_value)}")
                    elif "exact_value" in field_rules:
                        if field_value != field_rules["exact_value"]:
                            result["passed"] = False
                            result["errors"].append(f"Field {field_name} must be exactly '{field_rules['exact_value']}', got '{field_value}'")
                    elif "pattern" in field_rules:
                        if not re.search(field_rules["pattern"], field_value):
                            result["passed"] = False
                            result["errors"].append(f"Field {field_name} must match pattern '{field_rules['pattern']}', got '{field_value}'")
                    elif "valid_values" in field_rules:
                        if field_value not in field_rules["valid_values"]:
                            result["passed"] = False
                            result["errors"].append(f"Field {field_name} must be one of {field_rules['valid_values']}, got '{field_value}'")
                    elif "min_length" in field_rules:
                        if len(field_value) < field_rules["min_length"]:
                            result["passed"] = False
                            result["errors"].append(f"Field {field_name} too short, minimum {field_rules['min_length']} characters")
                
                elif field_rules["type"] == "list":
                    if not isinstance(field_value, list):
                        result["passed"] = False
                        result["errors"].append(f"Field {field_name} must be list, got {type(field_value)}")
                    elif "exact_length" in field_rules:
                        if len(field_value) != field_rules["exact_length"]:
                            result["passed"] = False
                            result["errors"].append(f"Field {field_name} must have exactly {field_rules['exact_length']} items, got {len(field_value)}")
                    elif "min_length" in field_rules:
                        if len(field_value) < field_rules["min_length"]:
                            result["passed"] = False
                            result["errors"].append(f"Field {field_name} too short, minimum {field_rules['min_length']} items")
        
        return result
    
    def _validate_latex_formatting(self, question: Dict[str, Any]) -> Dict[str, Any]:
        """Validate LaTeX formatting rules"""
        result = {"passed": True, "errors": [], "warnings": []}
        rules = self.validation_rules["latex_formatting"]
        
        # Check question text, options, and explanation for LaTeX formatting
        text_fields = [question.get("question_text", "")]
        text_fields.extend([opt.get("text", "") for opt in question.get("options", [])])
        text_fields.extend(question.get("explanation", []))
        
        for text in text_fields:
            # Check for forbidden patterns
            for pattern in rules["forbidden_patterns"]:
                if re.search(pattern, text):
                    result["passed"] = False
                    result["errors"].append(f"Forbidden LaTeX pattern found: {pattern}")
                    # Debug: Log the actual text that matched the pattern
                    self.logger.warning(f"Pattern '{pattern}' matched in text: {text[:100]}...")
                    # Additional debug: Show the exact match
                    match = re.search(pattern, text)
                    if match:
                        self.logger.warning(f"Exact match: '{match.group(0)}' at position {match.start()}-{match.end()}")
            
            # Warn if stray dollar signs surround non-currency text
            if re.search(r'\$[^$]*\$', text) and not re.search(r'\\\$\s*\d', text):
                result["warnings"].append("Inline math uses $...$; prefer \\( ... \\). Use $ only for currency.")
            
            # Check for balanced braces
            if not self._check_balanced_braces(text):
                result["passed"] = False
                result["errors"].append("Unbalanced braces in LaTeX formatting")
        
        return result
    
    def _validate_options(self, question: Dict[str, Any]) -> Dict[str, Any]:
        """Validate option structure and correctness"""
        result = {"passed": True, "errors": []}
        rules = self.validation_rules["option_validation"]
        
        options = question.get("options", [])
        if not options:
            result["passed"] = False
            result["errors"].append("No options found")
            return result
        
        # Check option structure
        correct_count = 0
        for i, option in enumerate(options):
            if not isinstance(option, dict):
                result["passed"] = False
                result["errors"].append(f"Option {i+1} is not a dictionary")
                continue
            
            # Check letter format
            letter = option.get("letter", "")
            if not re.match(rules["letter_format"], letter):
                result["passed"] = False
                result["errors"].append(f"Option {i+1} has invalid letter format: {letter}")
            
            # Check is_correct field
            is_correct = option.get("is_correct", False)
            if is_correct:
                correct_count += 1
            
            # Check text doesn't start with letter
            text = option.get("text", "")
            if rules["no_letter_prefix"] and text.strip().startswith(f"{letter}."):
                result["warnings"].append(f"Option {i+1} text starts with letter prefix: {text[:10]}...")
        
        # Check exactly one correct answer
        if rules["exactly_one_correct"] and correct_count != 1:
            result["passed"] = False
            result["errors"].append(f"Must have exactly 1 correct answer, found {correct_count}")
        
        # Check correct_answer matches option with is_correct=True
        correct_answer = question.get("correct_answer", "")
        matching_option = next((opt for opt in options if opt.get("is_correct", False)), None)
        if matching_option and matching_option.get("letter") != correct_answer:
            result["passed"] = False
            result["errors"].append(f"correct_answer '{correct_answer}' doesn't match option with is_correct=True")
        
        return result
    
    def _validate_explanation(self, question: Dict[str, Any]) -> Dict[str, Any]:
        """Validate explanation structure and quality"""
        result = {"passed": True, "warnings": []}
        rules = self.validation_rules["explanation_validation"]
        
        explanation = question.get("explanation", [])
        if not explanation:
            result["passed"] = False
            result["warnings"].append("No explanation provided")
            return result
        
        # Check step format
        step_count = 0
        for i, step in enumerate(explanation):
            if re.match(rules["step_format"], step):
                step_count += 1
            else:
                result["warnings"].append(f"Step {i+1} doesn't follow format 'Step X: ...'")
        
        if step_count < rules["min_steps"]:
            result["warnings"].append(f"Too few steps, minimum {rules['min_steps']} required")
        
        # Check for conclusion
        if rules["conclusion_required"]:
            has_conclusion = any("conclusion" in step.lower() or "thus" in step.lower() for step in explanation)
            if not has_conclusion:
                result["warnings"].append("Explanation should include a conclusion")
        
        return result
    
    def _validate_mathematical_consistency(self, question: Dict[str, Any]) -> Dict[str, Any]:
        """Validate mathematical consistency"""
        result = {"passed": True, "errors": []}
        
        # Check that correct_answer matches an option
        correct_answer = question.get("correct_answer", "")
        options = question.get("options", [])
        
        option_letters = [opt.get("letter", "") for opt in options]
        if correct_answer not in option_letters:
            result["passed"] = False
            result["errors"].append(f"correct_answer '{correct_answer}' not found in options")
        
        return result
    
    def _check_balanced_braces(self, text: str) -> bool:
        """Check if braces are balanced in LaTeX expressions"""
        stack = []
        brace_pairs = {'(': ')', '{': '}', '[': ']'}
        
        for char in text:
            if char in brace_pairs:
                stack.append(char)
            elif char in brace_pairs.values():
                if not stack:
                    return False
                if char != brace_pairs[stack.pop()]:
                    return False
        
        return len(stack) == 0
    
    def _validate_question_variation(self, current_question: Dict[str, Any], previous_questions: List[Dict[str, Any]]) -> Dict[str, Any]:
        """Validate that the current question is sufficiently different from previous questions"""
        result = {"passed": True, "errors": []}
        rules = self.validation_rules["question_variation"]
        
        if not rules["check_similarity"]:
            return result
        
        for prev_question in previous_questions:
            # Check for number similarity
            if rules["require_different_numbers"]:
                current_numbers = self._extract_numbers(current_question)
                prev_numbers = self._extract_numbers(prev_question)
                
                if current_numbers == prev_numbers:
                    result["passed"] = False
                    result["errors"].append(f"Question uses identical numbers as previous question: {current_numbers}")
            
            # Check for variable similarity
            if rules["require_different_variables"]:
                current_vars = self._extract_variables(current_question)
                prev_vars = self._extract_variables(prev_question)
                
                if current_vars == prev_vars:
                    result["passed"] = False
                    result["errors"].append(f"Question uses identical variables as previous question: {current_vars}")
            
            # Check for context similarity
            if rules["require_different_context"]:
                current_context = self._extract_context(current_question)
                prev_context = self._extract_context(prev_question)
                
                if current_context == prev_context:
                    result["passed"] = False
                    result["errors"].append(f"Question uses identical context as previous question: {current_context}")
        
        return result
    
    def _extract_numbers(self, question: Dict[str, Any]) -> List[str]:
        """Extract all numbers from a question"""
        import re
        numbers = []
        
        # Extract from question text
        text = question.get("question_text", "")
        numbers.extend(re.findall(r'\b\d+(?:\.\d+)?\b', text))
        
        # Extract from options
        for option in question.get("options", []):
            opt_text = option.get("text", "")
            numbers.extend(re.findall(r'\b\d+(?:\.\d+)?\b', opt_text))
        
        return sorted(numbers)
    
    def _extract_variables(self, question: Dict[str, Any]) -> List[str]:
        """Extract all variables from a question"""
        import re
        variables = []
        
        # Extract from question text
        text = question.get("question_text", "")
        variables.extend(re.findall(r'\b[a-zA-Z]\b', text))
        
        # Extract from options
        for option in question.get("options", []):
            opt_text = option.get("text", "")
            variables.extend(re.findall(r'\b[a-zA-Z]\b', opt_text))
        
        return sorted(list(set(variables)))
    
    def _extract_context(self, question: Dict[str, Any]) -> str:
        """Extract context keywords from a question"""
        text = question.get("question_text", "").lower()
        
        # Extract key context words
        context_words = []
        
        # Data visualization context
        if "graph" in text:
            context_words.append("graph")
        if "chart" in text:
            context_words.append("chart")
        if "bar" in text:
            context_words.append("bar_chart")
        if "line" in text:
            context_words.append("line_graph")
        
        # Real-world context
        if "cars" in text:
            context_words.append("cars")
        if "bicycles" in text:
            context_words.append("bicycles")
        if "production" in text:
            context_words.append("production")
        if "sales" in text:
            context_words.append("sales")
        if "day" in text:
            context_words.append("daily")
        if "month" in text:
            context_words.append("monthly")
        
        # Mathematical concept context - be more specific
        if "estimate" in text or "closest" in text or "nearest" in text:
            context_words.append("estimation")
        elif "variable" in text or any(re.search(r'\b' + char + r'\b', text) for char in ['p', 'q', 'x', 'y', 'z']):
            context_words.append("algebra_variables")
        elif "fraction" in text or "\\frac" in text:
            context_words.append("fractions")
        elif "percent" in text or "%" in text:
            context_words.append("percentages")
        elif "geometry" in text or "triangle" in text or "circle" in text:
            context_words.append("geometry")
        elif "place value" in text or "digit" in text:
            context_words.append("place_value")
        elif "×" in text or "\\times" in text or "multiply" in text:
            context_words.append("multiplication")
        elif "+" in text or "add" in text or "sum" in text:
            context_words.append("addition")
        elif "-" in text or "subtract" in text or "difference" in text:
            context_words.append("subtraction")
        elif "÷" in text or "\\div" in text or "divide" in text:
            context_words.append("division")
        elif "=" in text or "equals" in text:
            context_words.append("equations")
        else:
            context_words.append("general_math")
        
        return " ".join(sorted(context_words))
    
    def _generate_quality_report(self, validation_results: Dict[str, Any]) -> Dict[str, Any]:
        """Generate a comprehensive quality report"""
        report = {
            "timestamp": self._get_timestamp(),
            "summary": {
                "total_questions": validation_results["total_questions"],
                "passed_questions": validation_results["passed_questions"],
                "failed_questions": validation_results["failed_questions"],
                "overall_score": f"{validation_results['overall_score']:.1f}%",
                "quality_grade": self._calculate_quality_grade(validation_results["overall_score"])
            },
            "critical_issues": validation_results["critical_issues"],
            "warnings": validation_results["warnings"],
            "detailed_results": validation_results["question_details"],
            "recommendations": self._generate_recommendations(validation_results)
        }
        
        return report
    
    def _calculate_quality_grade(self, score: float) -> str:
        """Calculate quality grade based on score"""
        if score >= 90:
            return "A (Excellent)"
        elif score >= 80:
            return "B (Good)"
        elif score >= 70:
            return "C (Fair)"
        elif score >= 60:
            return "D (Poor)"
        else:
            return "F (Failing)"
    
    def _generate_recommendations(self, validation_results: Dict[str, Any]) -> List[str]:
        """Generate recommendations based on validation results"""
        recommendations = []
        
        if validation_results["critical_issues"]:
            recommendations.append("Fix all critical issues before proceeding with the pipeline")
        
        if validation_results["overall_score"] < 80:
            recommendations.append("Overall quality is below acceptable threshold - review generation prompts")
        
        if validation_results["warnings"]:
            recommendations.append("Address warnings to improve question quality")
        
        if validation_results["failed_questions"] > 0:
            recommendations.append(f"Regenerate {validation_results['failed_questions']} failed questions")
        
        return recommendations
    
    def _get_timestamp(self) -> str:
        """Get current timestamp string"""
        from datetime import datetime
        return datetime.now().isoformat()
    
    def _save_quality_report(self, quality_report: Dict[str, Any]):
        """Save quality report to file"""
        try:
            output_dir = "output"
            os.makedirs(output_dir, exist_ok=True)
            
            report_file = os.path.join(output_dir, "quality_report.json")
            with open(report_file, 'w', encoding='utf-8') as f:
                json.dump(quality_report, f, indent=2, ensure_ascii=False)
            
            # Also save a human-readable version
            readable_file = os.path.join(output_dir, "quality_report.txt")
            with open(readable_file, 'w', encoding='utf-8') as f:
                f.write(self._format_readable_report(quality_report))
            
            # Generate HTML report
            html_file = os.path.join(output_dir, "quality_report.html")
            with open(html_file, 'w', encoding='utf-8') as f:
                f.write(self._format_html_report(quality_report))
            
            self.logger.info(f"Quality report saved to {report_file}, {readable_file}, and {html_file}")
            
        except Exception as e:
            self.logger.error(f"Failed to save quality report: {e}")
    
    def _format_readable_report(self, quality_report: Dict[str, Any]) -> str:
        """Format quality report as human-readable text"""
        lines = []
        lines.append("=" * 60)
        lines.append("SSAT MATH GENERATION QUALITY REPORT")
        lines.append("=" * 60)
        lines.append(f"Generated: {quality_report['timestamp']}")
        lines.append("")
        
        # Summary
        summary = quality_report["summary"]
        lines.append("QUALITY SUMMARY")
        lines.append("-" * 20)
        lines.append(f"Total Questions: {summary['total_questions']}")
        lines.append(f"Passed: {summary['passed_questions']}")
        lines.append(f"Failed: {summary['failed_questions']}")
        lines.append(f"Overall Score: {summary['overall_score']}")
        lines.append(f"Quality Grade: {summary['quality_grade']}")
        lines.append("")
        
        # Critical Issues
        if quality_report["critical_issues"]:
            lines.append("CRITICAL ISSUES")
            lines.append("-" * 20)
            for issue in quality_report["critical_issues"]:
                lines.append(f"[ERROR] {issue}")
            lines.append("")
        
        # Warnings
        if quality_report["warnings"]:
            lines.append("WARNINGS")
            lines.append("-" * 20)
            for warning in quality_report["warnings"]:
                lines.append(f"[WARNING] {warning}")
            lines.append("")
        
        # Recommendations
        if quality_report["recommendations"]:
            lines.append("RECOMMENDATIONS")
            lines.append("-" * 20)
            for rec in quality_report["recommendations"]:
                lines.append(f"💡 {rec}")
            lines.append("")
        
        # Detailed Results
        lines.append("DETAILED RESULTS")
        lines.append("-" * 20)
        for detail in quality_report["detailed_results"]:
            status = "[PASSED]" if detail["passed"] else "[FAILED]"
            lines.append(f"Question {detail['question_number']}: {status}")
            
            if detail["errors"]:
                for error in detail["errors"]:
                    lines.append(f"  [ERROR] {error}")
            
            if detail["warnings"]:
                for warning in detail["warnings"]:
                    lines.append(f"  [WARNING] {warning}")
        
        lines.append("")
        lines.append("=" * 60)
        
        return "\n".join(lines)
    
    def _format_html_report(self, quality_report: Dict[str, Any]) -> str:
        """Format quality report as interactive HTML"""
        html = f"""
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>SSAT Math Generation Quality Report</title>
    <style>
        body {{
            font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif;
            line-height: 1.6;
            margin: 0;
            padding: 20px;
            background-color: #f5f5f5;
        }}
        .container {{
            max-width: 1200px;
            margin: 0 auto;
            background: white;
            border-radius: 10px;
            box-shadow: 0 2px 10px rgba(0,0,0,0.1);
            overflow: hidden;
        }}
        .header {{
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            color: white;
            padding: 30px;
            text-align: center;
        }}
        .header h1 {{
            margin: 0;
            font-size: 2.5em;
            font-weight: 300;
        }}
        .header .timestamp {{
            opacity: 0.9;
            font-size: 1.1em;
            margin-top: 10px;
        }}
        .summary {{
            background: #f8f9fa;
            padding: 30px;
            border-bottom: 1px solid #dee2e6;
        }}
        .summary-grid {{
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(200px, 1fr));
            gap: 20px;
            margin-top: 20px;
        }}
        .summary-card {{
            background: white;
            padding: 20px;
            border-radius: 8px;
            text-align: center;
            border: 1px solid #dee2e6;
        }}
        .summary-card .number {{
            font-size: 2.5em;
            font-weight: bold;
            color: #667eea;
        }}
        .summary-card .label {{
            color: #6c757d;
            font-size: 0.9em;
            text-transform: uppercase;
            letter-spacing: 1px;
        }}
        .score-card {{
            background: linear-gradient(135deg, #28a745 0%, #20c997 100%);
            color: white;
        }}
        .score-card .number {{
            color: white;
        }}
        .score-card .label {{
            color: rgba(255,255,255,0.9);
        }}
        .issues-section {{
            padding: 30px;
        }}
        .issues-section h2 {{
            color: #495057;
            border-bottom: 2px solid #667eea;
            padding-bottom: 10px;
        }}
        .issue-list {{
            list-style: none;
            padding: 0;
        }}
        .issue-list li {{
            background: #fff3cd;
            border: 1px solid #ffeaa7;
            border-radius: 5px;
            padding: 15px;
            margin: 10px 0;
            border-left: 4px solid #f39c12;
        }}
        .critical-issue {{
            background: #f8d7da !important;
            border-color: #f5c6cb !important;
            border-left-color: #dc3545 !important;
        }}
        .questions-section {{
            padding: 30px;
        }}
        .question-card {{
            background: white;
            border: 1px solid #dee2e6;
            border-radius: 8px;
            margin: 20px 0;
            overflow: hidden;
        }}
        .question-header {{
            padding: 20px;
            background: #f8f9fa;
            border-bottom: 1px solid #dee2e6;
            display: flex;
            justify-content: space-between;
            align-items: center;
        }}
        .question-number {{
            font-size: 1.5em;
            font-weight: bold;
            color: #495057;
        }}
        .question-status {{
            padding: 8px 16px;
            border-radius: 20px;
            font-weight: bold;
            font-size: 0.9em;
        }}
        .status-passed {{
            background: #d4edda;
            color: #155724;
        }}
        .status-failed {{
            background: #f8d7da;
            color: #721c24;
        }}
        .question-details {{
            padding: 20px;
        }}
        .question-text {{
            background: #f8f9fa;
            padding: 15px;
            border-radius: 5px;
            margin: 15px 0;
            font-family: 'Courier New', monospace;
            white-space: pre-wrap;
        }}
        .validation-section {{
            margin: 20px 0;
        }}
        .validation-section h4 {{
            color: #495057;
            margin-bottom: 10px;
        }}
        .error-item, .warning-item {{
            background: #f8f9fa;
            border-left: 4px solid #dc3545;
            padding: 10px 15px;
            margin: 8px 0;
            border-radius: 0 5px 5px 0;
        }}
        .warning-item {{
            border-left-color: #ffc107;
        }}
        .collapsible {{
            cursor: pointer;
            user-select: none;
        }}
        .collapsible:hover {{
            background-color: #e9ecef;
        }}
        .content {{
            display: none;
            overflow: hidden;
        }}
        .show {{
            display: block;
        }}
        .toggle-icon {{
            float: right;
            transition: transform 0.3s;
        }}
        .rotated {{
            transform: rotate(90deg);
        }}
        .recommendations {{
            background: #e7f3ff;
            border: 1px solid #b3d9ff;
            border-radius: 8px;
            padding: 20px;
            margin: 20px 0;
        }}
        .recommendations h3 {{
            color: #0056b3;
            margin-top: 0;
        }}
        .recommendations ul {{
            margin: 10px 0;
            padding-left: 20px;
        }}
        .recommendations li {{
            margin: 8px 0;
            color: #0056b3;
        }}
    </style>
</head>
<body>
    <div class="container">
        <div class="header">
            <h1>[REPORT] SSAT Math Generation Quality Report</h1>
            <div class="timestamp">Generated: {quality_report['timestamp']}</div>
        </div>
        
        <div class="summary">
            <h2>[SUMMARY] Quality Summary</h2>
            <div class="summary-grid">
                <div class="summary-card">
                    <div class="number">{quality_report['summary']['total_questions']}</div>
                    <div class="label">Total Questions</div>
                </div>
                <div class="summary-card">
                    <div class="number">{quality_report['summary']['passed_questions']}</div>
                    <div class="label">Passed</div>
                </div>
                <div class="summary-card">
                    <div class="number">{quality_report['summary']['failed_questions']}</div>
                    <div class="label">Failed</div>
                </div>
                <div class="summary-card score-card">
                    <div class="number">{quality_report['summary']['overall_score']}</div>
                    <div class="label">Overall Score</div>
                </div>
            </div>
            <div style="text-align: center; margin-top: 20px; font-size: 1.2em; color: #495057;">
                <strong>Quality Grade: {quality_report['summary']['quality_grade']}</strong>
            </div>
        </div>
"""
        
        # Add critical issues section
        if quality_report["critical_issues"]:
            html += f"""
        <div class="issues-section">
            <h2>[ERROR] Critical Issues ({len(quality_report["critical_issues"])})</h2>
            <ul class="issue-list">
"""
            for issue in quality_report["critical_issues"]:
                html += f'                <li class="critical-issue">{issue}</li>\n'
            html += """
            </ul>
        </div>
"""
        
        # Add warnings section
        if quality_report["warnings"]:
            html += f"""
        <div class="issues-section">
            <h2>[WARNING] Warnings ({len(quality_report["warnings"])})</h2>
            <ul class="issue-list">
"""
            for warning in quality_report["warnings"]:
                html += f'                <li>{warning}</li>\n'
            html += """
            </ul>
        </div>
"""
        
        # Add recommendations section
        if quality_report["recommendations"]:
            html += """
        <div class="recommendations">
            <h3>💡 Recommendations</h3>
            <ul>
"""
            for rec in quality_report["recommendations"]:
                html += f'                <li>{rec}</li>\n'
            html += """
            </ul>
        </div>
"""
        
        # Add detailed questions section
        html += """
        <div class="questions-section">
            <h2>📝 Detailed Question Results</h2>
"""
        
        for detail in quality_report["detailed_results"]:
            status_class = "status-passed" if detail["passed"] else "status-failed"
            status_text = "[PASSED]" if detail["passed"] else "[FAILED]"
            
            html += f"""
            <div class="question-card">
                <div class="question-header collapsible" onclick="toggleQuestion(this)">
                    <div class="question-number">Question {detail['question_number']}</div>
                    <div class="question-status {status_class}">{status_text}</div>
                    <span class="toggle-icon">▶</span>
                </div>
                <div class="content">
                    <div class="question-details">
"""
            
            # Add question content preview
            html += f"""
                        <div class="validation-section">
                            <h4>📖 Question Content</h4>
                            <div class="question-text">{detail.get('question_text', 'N/A')}</div>
                        </div>
"""
            
            # Add validation details
            if detail.get("field_validation", {}).get("errors"):
                html += f"""
                        <div class="validation-section">
                            <h4>[VALIDATION] Field Validation</h4>
"""
                for error in detail["field_validation"]["errors"]:
                    html += f'                            <div class="error-item">[ERROR] {error}</div>\n'
                html += "                        </div>"
            
            if detail.get("latex_validation", {}).get("errors"):
                html += f"""
                        <div class="validation-section">
                            <h4>[LATEX] LaTeX Formatting</h4>
"""
                for error in detail["latex_validation"]["errors"]:
                    html += f'                            <div class="error-item">[ERROR] {error}</div>\n'
                for warning in detail["latex_validation"].get("warnings", []):
                    html += f'                            <div class="warning-item">[WARNING] {warning}</div>\n'
                html += "                        </div>"
            
            if detail.get("option_validation", {}).get("errors"):
                html += f"""
                        <div class="validation-section">
                            <h4>[OPTIONS] Option Validation</h4>
"""
                for error in detail["option_validation"]["errors"]:
                    html += f'                            <div class="error-item">[ERROR] {error}</div>\n'
                html += "                        </div>"
            
            if detail.get("explanation_validation", {}).get("warnings"):
                html += f"""
                        <div class="validation-section">
                            <h4>[EXPLANATION] Explanation Validation</h4>
"""
                for warning in detail["explanation_validation"]["warnings"]:
                    html += f'                            <div class="warning-item">[WARNING] {warning}</div>\n'
                html += "                        </div>"
            
            if detail.get("errors"):
                html += f"""
                        <div class="validation-section">
                            <h4>[ERRORS] General Errors</h4>
"""
                for error in detail["errors"]:
                    html += f'                            <div class="error-item">[ERROR] {error}</div>\n'
                html += "                        </div>"
            
            if detail.get("warnings"):
                html += f"""
                        <div class="validation-section">
                            <h4>[WARNINGS] General Warnings</h4>
"""
                for warning in detail["warnings"]:
                    html += f'                            <div class="warning-item">[WARNING] {warning}</div>\n'
                html += "                        </div>"
            
            html += """
                    </div>
                </div>
            </div>
"""
        
        # Close HTML
        html += """
        </div>
    </div>
    
    <script>
        function toggleQuestion(element) {
            const content = element.nextElementSibling;
            const icon = element.querySelector('.toggle-icon');
            
            if (content.style.display === 'block') {
                content.style.display = 'none';
                icon.classList.remove('rotated');
            } else {
                content.style.display = 'block';
                icon.classList.add('rotated');
            }
        }
        
        // Auto-expand failed questions
        document.addEventListener('DOMContentLoaded', function() {
            const failedQuestions = document.querySelectorAll('.status-failed');
            failedQuestions.forEach(function(question) {
                const card = question.closest('.question-card');
                const content = card.querySelector('.content');
                const icon = card.querySelector('.toggle-icon');
                content.style.display = 'block';
                icon.classList.add('rotated');
            });
        });
    </script>
</body>
</html>
"""
        
        return html
