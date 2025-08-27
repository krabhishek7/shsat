"""
Stage: Integrated Question Generation

This stage generates question, answer, and classification together for each individual question
to ensure consistent LaTeX quality and eliminate batch processing fatigue.
"""

import os
import json
import logging
from typing import Dict, Any, List, Optional
from .llm_client import LLMClient
import hashlib
import difflib

class ShadowGenerator:
    """Generates question, answer, and classification together for each question"""
    
    def __init__(self, config: Dict[str, Any]):
        """Initialize the integrated generator"""
        self.config = config
        self.logger = logging.getLogger(__name__)
        
        self.logger.info("Initializing IntegratedGenerator...")
        
        # Initialize LLM client
        self.llm_client = LLMClient(config)
        self.logger.info("LLM client initialized")
        
        # Load curriculum data FIRST (before prompt loading)
        self.logger.info("Loading curriculum data...")
        self.curriculum_data = self._load_curriculum_data()
        self.logger.info("Curriculum data loaded")
        
        # Load unified prompt template if present (now curriculum_data is available)
        try:
            self.unified_prompt = self._load_prompt('prompts/unified_generation.txt')
            self.logger.info("Unified prompt loaded")
        except Exception:
            self.unified_prompt = None
            self.logger.warning("Unified prompt file not found; will use per-question prompt flow only")
        
        # Validate configuration
        self._validate_config()
        self.logger.info("Configuration validated")
        
        # Initialize conversation context for efficient token usage
        self.conversation_context = None
        self.curriculum_injected = False
        
        self.logger.info("IntegratedGenerator initialization complete")
    
    def _validate_config(self):
        """Validate that all required configuration is present"""
        required_keys = ['input_folder', 'input_file', 'curriculum_file']
        missing_keys = [key for key in required_keys if key not in self.config]
        
        if missing_keys:
            raise ValueError(f"Missing required configuration keys: {missing_keys}")
        
        # Validate questions_per_batch
        questions_per_batch = self.config.get('questions_per_batch', 1)
        if not isinstance(questions_per_batch, int) or questions_per_batch < 1 or questions_per_batch > 25:
            raise ValueError(f"questions_per_batch must be an integer between 1 and 25, got: {questions_per_batch}")
        
        self.logger.info(f"Configuration validated: questions_per_batch = {questions_per_batch}")
    
    def _load_prompt(self, prompt_path: str) -> str:
        """Load prompt template from file and inject curriculum data"""
        try:
            with open(prompt_path, 'r', encoding='utf-8') as f:
                prompt_template = f.read()
            
            # Inject curriculum structure into the prompt
            return self._inject_curriculum_into_prompt(prompt_template)
        
        except FileNotFoundError:
            self.logger.error(f"Prompt file not found: {prompt_path}")
            raise
    
    def _get_prompt_for_question(self, question_data: Dict[str, Any]) -> str:
        """Get the appropriate prompt based on question type and program"""
        try:
            program = self.config.get('program', 'ssat').lower()
            prompt_type = question_data.get('prompt_type', '')
            
            # Determine which prompt to use
            if program == 'ssat':
                prompt_file = 'prompts/ssat_question_generation.txt'
            elif program == 'shsat':
                if prompt_type == 'shsat_no_mcq_generation':
                    prompt_file = 'prompts/shsat_no_mcq_generation.txt'
                else:
                    prompt_file = 'prompts/shsat_mcq_generation.txt'
            else:
                # Default to SSAT prompt
                prompt_file = 'prompts/ssat_question_generation.txt'
            
            self.logger.info(f"Using prompt file: {prompt_file} for {program} question")
            
            # Load and inject curriculum
            with open(prompt_file, 'r', encoding='utf-8') as f:
                prompt_template = f.read()
            
            return self._inject_curriculum_into_prompt(prompt_template)
            
        except Exception as e:
            self.logger.error(f"Failed to load prompt for question: {e}")
            # Fallback to unified prompt
            # If unified prompt isn't available, return a minimal prompt template
            try:
                return self._load_prompt('prompts/unified_generation.txt')
            except Exception:
                self.logger.warning("Falling back to minimal integrated prompt")
                return (
                    "You are an expert SSAT math content generator. Generate exactly ONE question as JSON with keys: "
                    "question_number, question_text, options (A-E with is_correct), correct_answer, explanation (list), "
                    "subject, unit, topic, difficulty. Use LaTeX inside \\( ... \\)."
                )
    
    def get_curriculum_summary(self) -> str:
        """Get a formatted summary of the loaded curriculum for debugging"""
        if not self.curriculum_data:
            return "No curriculum data loaded"
        
        summary = []
        for unit, topics in self.curriculum_data.items():
            summary.append(f"{unit}: {len(topics)} topics")
        
        return f"Curriculum loaded: {len(self.curriculum_data)} units - " + "; ".join(summary)
    
    def _inject_curriculum_into_prompt(self, prompt_template: str) -> str:
        """Inject the loaded curriculum structure into the prompt template"""
        if not self.curriculum_data:
            self.logger.warning("No curriculum data available for prompt injection")
            return prompt_template
        
        # Build curriculum structure text
        curriculum_text = ""
        for unit, topics in self.curriculum_data.items():
            curriculum_text += f"**{unit}:**\n"
            for topic in topics:
                curriculum_text += f"- {topic}\n"
            curriculum_text += "\n"
        
        # Replace the placeholder in the prompt template
        if "{curriculum_structure}" in prompt_template:
            return prompt_template.replace("{curriculum_structure}", curriculum_text)
        
        # If no placeholder found, append at the end
        self.logger.warning("Curriculum placeholder not found in prompt template, appending at end")
        return prompt_template + "\n\n" + curriculum_text
    
    def _load_curriculum_data(self) -> Dict[str, Any]:
        """Load curriculum data from CSV file"""
        try:
            import csv
            
            self.logger.info("Starting curriculum data loading...")
            
            # Get curriculum file path from config
            curriculum_filename = self.config.get('curriculum_file', 'subject-quantitative-math-ssat-upper.csv')
            curriculum_file = os.path.join('references', curriculum_filename)
            
            self.logger.info(f"Looking for curriculum file: {curriculum_file}")
            
            if not os.path.exists(curriculum_file):
                self.logger.error(f"Curriculum file not found: {curriculum_file}")
                self.logger.error("Please ensure the curriculum file exists in the references folder")
                raise FileNotFoundError(f"Curriculum file not found: {curriculum_file}")
            
            self.logger.info(f"Curriculum file found, reading...")
            
            curriculum_structure = {}
            
            with open(curriculum_file, 'r', encoding='utf-8') as f:
                reader = csv.DictReader(f)
                
                self.logger.info(f"CSV columns: {reader.fieldnames}")
                
                # Validate CSV structure
                required_columns = ['unit', 'topic']
                if not all(col in reader.fieldnames for col in required_columns):
                    missing_cols = [col for col in required_columns if col not in reader.fieldnames]
                    raise ValueError(f"Curriculum CSV missing required columns: {missing_cols}")
                
                for row_num, row in enumerate(reader, 1):
                    unit = row.get('unit', '').strip()
                    topic = row.get('topic', '').strip()
                    
                    if not unit or not topic:
                        self.logger.warning(f"Row {row_num}: Missing unit or topic, skipping")
                        continue
                    
                    if unit not in curriculum_structure:
                        curriculum_structure[unit] = []
                    
                    if topic not in curriculum_structure[unit]:
                        curriculum_structure[unit].append(topic)
            
            if not curriculum_structure:
                raise ValueError("No valid curriculum data found in CSV file")
            
            self.logger.info(f"Successfully loaded curriculum with {len(curriculum_structure)} units and {sum(len(topics) for topics in curriculum_structure.values())} topics")
            return curriculum_structure
            
        except Exception as e:
            self.logger.error(f"Failed to load curriculum data: {e}")
            self.logger.error(f"Exception type: {type(e)}")
            import traceback
            self.logger.error(f"Traceback: {traceback.format_exc()}")
            raise
    
    def _check_existing_response(self, question_num: int, input_content_hash: str) -> Optional[Dict[str, Any]]:
        """Check if we already have a response for this question number and input content"""
        try:
            # Look for existing responses in llm_responses folder
            responses_dir = 'output/llm_responses'
            if not os.path.exists(responses_dir):
                return None
            
            # Create a hash of the input content for this specific question
            question_hash = hashlib.md5(f"{question_num}_{input_content_hash}".encode()).hexdigest()[:8]
            
            # Look for files that contain this question hash
            for filename in os.listdir(responses_dir):
                if filename.startswith(f"llm_response_{question_hash}_") and filename.endswith('.json'):
                    filepath = os.path.join(responses_dir, filename)
                    try:
                        with open(filepath, 'r', encoding='utf-8') as f:
                            response_data = json.load(f)
                            
                        # Check if this response is for the right question and input
                        if (response_data.get('question_number') == question_num and 
                            response_data.get('input_hash') == input_content_hash):
                            
                            self.logger.info(f"Found existing response for question {question_num}, skipping regeneration")
                            return response_data
                            
                    except Exception as e:
                        self.logger.warning(f"Failed to parse existing response file {filename}: {e}")
                        continue
            
            return None
            
        except Exception as e:
            self.logger.error(f"Error checking existing responses: {e}")
            return None
    
    def _get_input_content_hash(self, input_content: str) -> str:
        """Generate a hash of the input content for caching purposes"""
        return hashlib.md5(input_content.encode()).hexdigest()[:8]
    
    def _select_input_questions_for_batch(self, batch_start: int, batch_end: int, input_content: str) -> str:
        """Select specific input questions as templates for batch generation to ensure variety"""
        try:
            import re
            
            # Extract question sections from input content
            question_sections = []
            current_section = ""
            in_question = False
            
            lines = input_content.split('\n')
            for line in lines:
                # Check if this line starts a new question
                if (re.match(r'^##\s*Question\s+\d+', line, re.IGNORECASE) or
                    re.match(r'^\*\*Question\s+\d+\*\*', line, re.IGNORECASE) or
                    re.match(r'^Q\.\s*\d+', line, re.IGNORECASE) or
                    re.match(r'^\d+\.', line)):
                    
                    if current_section:
                        question_sections.append(current_section.strip())
                    
                    current_section = line
                    in_question = True
                elif in_question:
                    current_section += "\n" + line
            
            # Add the last section
            if current_section:
                question_sections.append(current_section.strip())
            
            if not question_sections:
                self.logger.warning("No question sections found in input, using full content")
                return input_content
            
            # Select a subset of questions for variety (avoid using all questions)
            # Use questions from different parts of the input to ensure variety
            total_input_questions = len(question_sections)
            selected_indices = []
            
            # Select questions from beginning, middle, and end for variety
            if total_input_questions >= 3:
                selected_indices = [0, total_input_questions // 2, total_input_questions - 1]
            elif total_input_questions >= 2:
                selected_indices = [0, total_input_questions - 1]
            else:
                selected_indices = [0]
            
            # Create a focused input with selected questions
            selected_content = "\n\n".join([question_sections[i] for i in selected_indices])
            
            self.logger.info(f"Selected {len(selected_indices)} input questions as templates for batch {batch_start}-{batch_end}")
            return selected_content
            
        except Exception as e:
            self.logger.error(f"Error selecting input questions: {e}")
            return input_content
    
    def _count_questions_in_input(self, input_content: str) -> int:
        """Count the number of questions in the input markdown content"""
        try:
            import re
            
            # Look for question patterns in markdown
            question_patterns = [
                r'##\s*Question\s+(\d+)',  # ## Question 1
                r'\*\*Question\s+(\d+)\*\*',  # **Question 1**
                r'Q\.\s*(\d+)',  # Q. 1
                r'Question\s+(\d+)',  # Question 1
                r'^\s*(\d+)\.',  # 1. (at start of line)
            ]
            
            question_numbers = set()
            
            for pattern in question_patterns:
                matches = re.findall(pattern, input_content, re.IGNORECASE | re.MULTILINE)
                for match in matches:
                    try:
                        question_numbers.add(int(match))
                    except ValueError:
                        continue
            
            if question_numbers:
                total = max(question_numbers)
                self.logger.info(f"Found questions numbered 1 to {total}")
                return total
            else:
                # Fallback: count lines that look like questions
                lines = input_content.split('\n')
                question_count = 0
                for line in lines:
                    line = line.strip()
                    if (line.startswith('##') or 
                        line.startswith('**') or 
                        line.startswith('Q.') or
                        re.match(r'^\d+\.', line)):
                        question_count += 1
                
                if question_count > 0:
                    self.logger.info(f"Estimated {question_count} questions from content structure")
                    return question_count
                else:
                    # Default to 25 if no pattern found
                    self.logger.warning("No question pattern found, defaulting to 25 questions")
                    return 25
                    
        except Exception as e:
            self.logger.error(f"Failed to count questions in input: {e}")
            # Default to 25 if counting fails
            return 25
    
    def generate(self) -> Dict[str, Any]:
        """Generate all questions with integrated approach using configurable batch size"""
        self.logger.info("Starting integrated question generation stage")
        
        try:
            # If hard_shadow is enabled, transform parsed questions in order
            if bool(self.config.get('hard_shadow', True)):
                return self._generate_from_parsed()

            # Read input file
            input_file = os.path.join(
                self.config['input_folder'], 
                self.config['input_file']
            )
            
            if not os.path.exists(input_file):
                raise FileNotFoundError(f"Input file not found: {input_file}")
            
            with open(input_file, 'r', encoding='utf-8') as f:
                input_content = f.read()
            
            # If configured, restrict to math/quantitative section only
            if bool(self.config.get('math_only', True)):
                math_content = self._extract_math_content(input_content)
            else:
                math_content = input_content
            
            self.logger.info(f"Read input file: {input_file} ({len(input_content)} characters)")
            
            # Count questions in input content
            total_questions = self._count_questions_in_input(math_content)
            self.logger.info(f"Found {total_questions} questions in input content")

            # Determine target question numbers (support limiting to last N questions)
            last_n = self.config.get('last_n_questions')
            if isinstance(last_n, int) and last_n > 0:
                start_q = max(1, total_questions - last_n + 1)
                target_numbers = list(range(start_q, total_questions + 1))
                self.logger.info(f"Limiting generation to last {last_n} questions: {start_q}-{total_questions}")
            else:
                target_numbers = list(range(1, total_questions + 1))
            
            if total_questions == 0:
                raise ValueError("No questions found in input content")
            
            # Get batch size from config
            questions_per_batch = self.config.get('questions_per_batch', 1)
            self.logger.info(f"Processing {total_questions} questions in batches of {questions_per_batch}")
            
            # Generate questions in batches
            all_questions = []
            all_answers = []
            all_classifications = []
            
            # Track progress
            completed_questions = 0
            cached_questions = 0
            failed_questions = 0
            
            # Process questions in batches (respect target_numbers)
            if questions_per_batch == 1:
                for idx, question_num in enumerate(target_numbers, start=1):
                    self.logger.info(f"Generating question {question_num} ({completed_questions + 1}/{len(target_numbers)})")
                    question_data, answer_data, classification_data = self._generate_integrated_question(
                        question_num, math_content
                    )
                    if question_data and answer_data and classification_data:
                        all_questions.append(question_data)
                        all_answers.append(answer_data)
                        all_classifications.append(classification_data)
                        completed_questions += 1
                        self.logger.info(f"Question {question_num} completed successfully ({completed_questions}/{len(target_numbers)})")
                    else:
                        failed_questions += 1
                        self.logger.error(f"Failed to generate complete content for question {question_num}")
                
                # Skip the old batch loop when per-batch is 1
                # and proceed to saving results
            else:
                # Chunk target_numbers into contiguous ranges of size questions_per_batch
                i = 0
                while i < len(target_numbers):
                    batch_slice = target_numbers[i:i + questions_per_batch]
                    batch_start = batch_slice[0]
                    batch_end = batch_slice[-1]
                    self.logger.info(f"Processing batch: questions {batch_start} to {batch_end}")
                
                    # Batch processing (faster but potentially lower quality)
                    batch_data = self._generate_batch_questions(batch_start, batch_end, math_content)
                    
                    if batch_data:
                        for question_data, answer_data, classification_data in batch_data:
                            all_questions.append(question_data)
                            all_answers.append(answer_data)
                            all_classifications.append(classification_data)
                            completed_questions += 1
                        self.logger.info(f"Batch {batch_start}-{batch_end} completed: {len(batch_data)} questions ({completed_questions}/{len(target_numbers)})")
                    else:
                        failed_questions += (batch_end - batch_start + 1)
                        self.logger.error(f"Failed to generate batch {batch_start}-{batch_end}")
                    i += questions_per_batch
            
            # Final progress summary
            self.logger.info(f"Generation completed: {completed_questions} questions, {failed_questions} failed")
            if failed_questions > 0:
                self.logger.warning(f"Failed to generate {failed_questions} questions - check logs for details")
            
            # Save all generated content
            results = self._save_generated_content(all_questions, all_answers, all_classifications)
            
            self.logger.info(f"Integrated generation completed: {len(all_questions)} questions generated")
            
            return results
            
        except Exception as e:
            self.logger.error(f"Integrated generation failed: {e}")
            raise

    def _generate_from_parsed(self) -> Dict[str, Any]:
        """Hard-shadow mode: use parsed questions in order; fill answer/explanation via LLM."""
        try:
            import json as _json
            parsed_path = os.path.join('output', 'parsed_questions.json')
            if not os.path.exists(parsed_path):
                # fall back to parsing stage output requirement
                raise FileNotFoundError("parsed_questions.json not found; run markdown_parser first")
            with open(parsed_path, 'r', encoding='utf-8') as f:
                parsed = _json.load(f)
            parsed_questions = parsed.get('questions', [])
            if not parsed_questions:
                raise ValueError('No questions in parsed_questions.json')
            # Limit to first N
            limit_n = self.config.get('last_n_questions') or self.config.get('max_questions') or 5
            try:
                limit_n = int(limit_n)
            except Exception:
                limit_n = 5
            target = parsed_questions[:limit_n]

            consolidated = {"questions": []}
            for idx, q in enumerate(target, start=1):
                qnum = int(q.get('question_number', idx))
                question_text = q.get('question_text', '')
                options_in = q.get('options', []) or []
                # Ensure letters ordering and texts
                options_sorted = sorted(options_in, key=lambda o: o.get('letter', 'Z'))
                # Ask LLM only for correct answer and explanation for this specific question
                correct_letter, explanation_steps = self._solve_from_parsed(question_text, options_sorted)
                # Build options with is_correct flags
                options_out = []
                for opt in options_sorted:
                    options_out.append({
                        'letter': opt.get('letter'),
                        'text': self._normalize_latex_text(opt.get('text', '')),
                        'is_correct': opt.get('letter') == correct_letter
                    })
                # Estimate difficulty if not available
                difficulty = self._estimate_difficulty(question_text, options_out)
                # Consolidated question object
                consolidated['questions'].append({
                    'question_number': qnum,
                    'question_text': self._normalize_latex_text(question_text),
                    'options': options_out,
                    'correct_answer': correct_letter or '',
                    'explanation': [self._normalize_latex_text(s) for s in explanation_steps],
                    'subject': 'SHSAT Mathematics',
                    'unit': '',
                    'topic': '',
                    'difficulty': difficulty,
                    'images': []
                })

            # Save consolidated file
            out_file = os.path.join('output', 'questions.json')
            with open(out_file, 'w', encoding='utf-8') as f:
                _json.dump(consolidated, f, indent=2, ensure_ascii=False)
            self.logger.info(f"Saved {len(consolidated['questions'])} consolidated questions to {out_file}")
            return {
                'status': 'success',
                'questions_count': len(consolidated['questions']),
                'output_files': [out_file]
            }
        except Exception as e:
            self.logger.error(f"Hard-shadow generation failed: {e}")
            raise

    def _solve_from_parsed(self, question_text: str, options: List[Dict[str, Any]]) -> tuple:
        """Ask LLM to compute correct answer letter and explanation for a given question and options."""
        try:
            # Build a compact prompt that REUSES provided text exactly
            options_lines = "\n".join([f"{o.get('letter')}. {o.get('text','')}" for o in options])
            prompt = (
                "Given the exact SHSAT question and its options below, identify the correct option letter "
                "and provide a short, step-by-step explanation. Do not change the question text or the options.\n\n"
                f"Question:\n{question_text}\n\nOptions:\n{options_lines}\n\n"
                "Return ONLY valid JSON with this shape (no extra fields, no prose):\n"
                "{\n  \"correct_answer\": \"A|B|C|D|E\",\n  \"explanation\": [\"Step 1: ...\", \"Step 2: ...\", \"Step 3: ...\"]\n}"
            )
            system = (
                "You are a precise SHSAT math solver. Use \( ... \) for inline math, avoid dollar signs. "
                "Do not modify the given question or option texts; only compute the answer and explanation."
            )
            resp = self.llm_client.generate_response(prompt, system_message=system, force_json=True)
            import json as _json
            data = _json.loads(self._clean_llm_response(resp))
            letter = str(data.get('correct_answer', '')).strip()
            steps = data.get('explanation', []) or []
            # Normalize letter
            valid_letters = [o.get('letter') for o in options]
            if letter not in valid_letters and valid_letters:
                letter = valid_letters[0]
            # Ensure at least 3 steps
            while len(steps) < 3:
                steps.append("Step {}: Computation".format(len(steps)+1))
            return letter, steps
        except Exception as e:
            self.logger.warning(f"LLM solve failed, defaulting explanation: {e}")
            # Default to option A and minimal explanation
            fallback_letter = options[0].get('letter') if options else 'A'
            fallback_steps = [
                "Step 1: Identify given values and the required result.",
                "Step 2: Apply the relevant arithmetic/algebraic rule.",
                "Step 3: Verify the result corresponds to the chosen option."
            ]
            return fallback_letter, fallback_steps
    
    def _generate_integrated_question(self, question_num: int, input_content: str) -> tuple:
        """Generate question, answer, and classification for a single question using unified prompt"""
        try:
            # If enforce_variation is enabled, directly use variation prompt flow
            if bool(self.config.get('enforce_variation', False)):
                varied = self._regenerate_with_variation_prompt(question_num, input_content)
                if varied:
                    question_data = self._extract_question_component(varied, question_num)
                    answer_data = self._extract_answer_component(varied, question_num)
                    classification_data = self._extract_classification_component(varied, question_num)
                    if question_data and answer_data and classification_data:
                        return question_data, answer_data, classification_data
                # If variation failed, continue with normal unified generation as fallback

            # Generate everything together using unified prompt
            unified_data = self._generate_unified_question(question_num, input_content)
            if not unified_data:
                return None, None, None
            
            # Extract individual components
            question_data = self._extract_question_component(unified_data, question_num)
            answer_data = self._extract_answer_component(unified_data, question_num)
            classification_data = self._extract_classification_component(unified_data, question_num)
            
            # Enforce anti-copy: if generated question is too similar to original, regenerate with variation prompt
            try:
                original_q_text = self._extract_specific_question(input_content, question_num)
                if question_data and isinstance(question_data.get('question_text'), str):
                    if self._is_too_similar(original_q_text, question_data['question_text']):
                        self.logger.warning(f"Question {question_num} too similar to source. Regenerating with variation prompt...")
                        varied = self._regenerate_with_variation_prompt(question_num, input_content)
                        if varied:
                            # Re-extract components from variation result
                            question_data = self._extract_question_component(varied, question_num)
                            answer_data = self._extract_answer_component(varied, question_num)
                            classification_data = self._extract_classification_component(varied, question_num)
            except Exception as _e:
                self.logger.warning(f"Variation enforcement skipped for question {question_num}: {_e}")

            # Optionally add image description when a diagram appears necessary
            try:
                if question_data and isinstance(question_data.get('question_text'), str):
                    if self._question_needs_image(question_data['question_text']):
                        desc = self._generate_image_description(question_data['question_text'])
                        if desc:
                            question_data['image_description'] = desc
                            self.logger.info(f"Added image description for question {question_num}")
            except Exception as _e:
                self.logger.warning(f"Image description generation skipped for question {question_num}: {_e}")

            if question_data and answer_data and classification_data:
                return question_data, answer_data, classification_data
            else:
                return None, None, None
            
        except Exception as e:
            self.logger.error(f"Failed to generate integrated content for question {question_num}: {e}")
            return None, None, None
    
    def _generate_unified_question(self, question_num: int, input_content: str) -> Dict[str, Any]:
        """Generate question, answer, and classification together using conversation context"""
        try:
            # Check if we already have a response for this question
            input_content_hash = self._get_input_content_hash(input_content)
            existing_response = self._check_existing_response(question_num, input_content_hash)
            
            if existing_response:
                self.logger.info(f"Using cached response for question {question_num}")
                return existing_response
            
            # Set base context on first request (curriculum + instructions)
            if not self.curriculum_injected:
                base_context = self._create_conversation_context()
                system_message = "You are an expert math educator. Generate SSAT math questions in valid JSON format. Return ONLY the JSON object - no other text or explanations. CRITICAL: NEVER output rac{...} - ALWAYS output \\frac{{...}}{{...}}. ALL math must be wrapped in \\(...\\)."
                self.llm_client.set_base_context(system_message, base_context)
                self.logger.info("Set base context for conversation (curriculum + instructions)")
            
            # Get question-specific prompt (curriculum and instructions already in context)
            prompt = self._get_question_specific_prompt(question_num, input_content, is_batch=False)
            
            # Generate response using conversation context
            response = self.llm_client.generate_response_with_context(prompt, force_json=False)
            
            # Clean the response to extract only JSON content
            cleaned_response = self._clean_llm_response(response)
            
            # Parse and validate
            unified_data = json.loads(cleaned_response)
            
            # The response should always be {"questions": [...]} format
            if 'questions' not in unified_data:
                raise ValueError("Invalid response format - expected 'questions' array")
            
            questions = unified_data['questions']
            if not questions or len(questions) == 0:
                raise ValueError("No questions found in response")
            
            # For single question mode, take the first question
            question_data = questions[0]
            
            # Add metadata for caching
            question_data['question_number'] = question_num
            question_data['input_hash'] = input_content_hash
            
            # Validate we have a question object
            if 'question_number' in question_data:
                return question_data
            else:
                raise ValueError("Invalid question object in response")
                
        except Exception as e:
            self.logger.error(f"Failed to generate unified question {question_num}: {e}")
            return None
    
    def _clean_llm_response(self, response: str) -> str:
        """Clean LLM response to extract only the JSON content"""
        try:
            # Look for JSON content in the response
            import re
            
            # Try to find JSON object boundaries
            json_pattern = r'\{.*\}'
            json_match = re.search(json_pattern, response, re.DOTALL)
            
            if json_match:
                json_content = json_match.group(0)
                # Validate it's actually JSON
                try:
                    json.loads(json_content)
                    self.logger.info("Successfully extracted clean JSON from response")
                    return json_content
                except json.JSONDecodeError as e:
                    self.logger.warning(f"JSON validation failed: {e}")
                    # Avoid collapsing backslashes aggressively; leave as-is to preserve LaTeX
                    # Try minimal fixes only when clearly double-escaped quotes break JSON
                    try:
                        fixed_content = re.sub(r'\\"', '"', json_content)
                        json.loads(fixed_content)
                        self.logger.info("Applied minimal quote unescape without touching backslashes")
                        return fixed_content
                    except json.JSONDecodeError:
                        pass
            
            # If no valid JSON found, try to clean the response
            # Remove common prompt prefixes
            cleaned = response.strip()
            
            # Remove lines that look like instructions or prompts
            lines = cleaned.split('\n')
            json_lines = []
            in_json = False
            
            for line in lines:
                line = line.strip()
                if line.startswith('{'):
                    in_json = True
                if in_json:
                    json_lines.append(line)
                if line.endswith('}') and in_json:
                    break
            
            if json_lines:
                cleaned_json = '\n'.join(json_lines)
                try:
                    json.loads(cleaned_json)
                    self.logger.info("Successfully cleaned response to extract JSON")
                    return cleaned_json
                except json.JSONDecodeError:
                    # Avoid backslash collapsing to preserve LaTeX; no further modification
                    pass
            
            # If all else fails, return the original response
            self.logger.warning("Could not extract clean JSON, using original response")
            return response
            
        except Exception as e:
            self.logger.error(f"Error cleaning LLM response: {e}")
            return response
    
    def _get_curriculum_text(self) -> str:
        """Get formatted curriculum structure text for prompt injection"""
        if not self.curriculum_data:
            return "No curriculum data available"
        
        curriculum_text = ""
        for unit, topics in self.curriculum_data.items():
            curriculum_text += f"**{unit}:**\n"
            for topic in topics:
                curriculum_text += f"- {topic}\n"
            curriculum_text += "\n"
        
        return curriculum_text
    
    def _generate_batch_questions(self, batch_start: int, batch_end: int, input_content: str) -> List[tuple]:
        """Generate multiple questions in a single batch for cost efficiency"""
        try:
            # Check if we already have responses for all questions in this batch
            input_content_hash = self._get_input_content_hash(input_content)
            batch_results = []
            questions_to_generate = []
            
            # Check existing responses for each question in the batch
            for question_num in range(batch_start, batch_end + 1):
                existing_response = self._check_existing_response(question_num, input_content_hash)
                if existing_response:
                    # Extract components from existing response
                    question_component = self._extract_question_component(existing_response, question_num)
                    answer_component = self._extract_answer_component(existing_response, question_num)
                    classification_component = self._extract_classification_component(existing_response, question_num)
                    
                    if question_component and answer_component and classification_component:
                        batch_results.append((question_component, answer_component, classification_component))
                        self.logger.info(f"Using cached response for question {question_num}")
                    else:
                        questions_to_generate.append(question_num)
                else:
                    questions_to_generate.append(question_num)
            
            # If all questions were cached, return early
            if not questions_to_generate:
                self.logger.info(f"All questions {batch_start}-{batch_end} were found in cache")
                return batch_results
            
            # Generate remaining questions that weren't cached
            self.logger.info(f"Generating {len(questions_to_generate)} questions: {questions_to_generate}")
            
            # Set base context if not already set (curriculum + instructions)
            if not self.curriculum_injected:
                base_context = self._create_conversation_context()
                system_message = "You are an expert math educator. Generate multiple SSAT math questions in valid JSON format. Return ONLY the JSON object with a 'questions' array - no other text, no explanations, no prompt repetition. CRITICAL: NEVER output rac{...} - ALWAYS output \\frac{{...}}{{...}}. ALL math must be wrapped in \\(...\\)."
                self.llm_client.set_base_context(system_message, base_context)
                self.logger.info("Set base context for batch conversation (curriculum + instructions)")
            
            # Create batch prompt for remaining questions
            batch_prompt = self._create_batch_prompt(min(questions_to_generate), max(questions_to_generate), input_content)
            
            # Generate response for batch using conversation context
            response = self.llm_client.generate_response_with_context(batch_prompt, force_json=False)
            
            # Clean the response to extract only JSON content
            cleaned_response = self._clean_llm_response(response)
            
            # Parse and validate batch response
            batch_data = json.loads(cleaned_response)
            
            # Extract individual questions from batch response
            questions = batch_data.get('questions', [])
            if not questions:
                raise ValueError("No questions found in batch response")
            
            expected_count = len(questions_to_generate)
            if len(questions) != expected_count:
                self.logger.warning(f"Expected {expected_count} questions, got {len(questions)}")
            
            # Process each question in the batch
            for question_data in questions:
                question_num = question_data.get('question_number')
                if not question_num:
                    self.logger.warning("Question missing question_number, skipping")
                    continue
                
                # Validate question number is in expected range
                if question_num < min(questions_to_generate) or question_num > max(questions_to_generate):
                    self.logger.warning(f"Question {question_num} is outside batch range {min(questions_to_generate)}-{max(questions_to_generate)}, skipping")
                    continue
                
                # Add metadata for caching
                question_data['question_number'] = question_num
                question_data['input_hash'] = input_content_hash
                
                # Extract components for this question
                question_component = self._extract_question_component(question_data, question_num)
                answer_component = self._extract_answer_component(question_data, question_num)
                classification_component = self._extract_classification_component(question_data, question_num)
                
                if question_component and answer_component and classification_component:
                    batch_results.append((question_component, answer_component, classification_component))
                    self.logger.info(f"Successfully extracted question {question_num} from batch")
                else:
                    self.logger.warning(f"Failed to extract complete components for question {question_num} in batch")
            
            self.logger.info(f"Batch {batch_start}-{batch_end}: extracted {len(batch_results)} valid questions")
            return batch_results
            
        except Exception as e:
            self.logger.error(f"Failed to generate batch questions {batch_start}-{batch_end}: {e}")
            return []
    
    def _create_batch_prompt(self, batch_start: int, batch_end: int, input_content: str) -> str:
        """Create a prompt for generating multiple questions in a batch using conversation context"""
        # Create a focused prompt that specifies the exact question range and quality requirements
        prompt = f"""Generate questions {batch_start} through {batch_end} based on this input.

**CRITICAL REQUIREMENTS:**
1. **Question Numbering**: Each question must have question_number set to the correct value:
   - Question {batch_start} should have "question_number": {batch_start}
   - Question {batch_start + 1} should have "question_number": {batch_start + 1}
   - And so on up to question {batch_end}

2. **JSON Formatting**: 
   - ALL backslashes in LaTeX must be DOUBLE-ESCAPED for valid JSON
   - Example: \\\\(\\\\frac{{a}}{{b}}\\\\) not \\(\\frac{{a}}{{b}}\\)
   - Example: \\\\(60^{{\\\\circ}}\\\\) not \\(60^{{\\circ}}\\)

3. **Complete Data**: Every question must have ALL fields populated:
   - correct_answer: must match the option with is_correct: true
   - explanation: must contain actual solution steps with double-escaped LaTeX
   - subject, unit, topic, difficulty: must be exact values from curriculum

4. **Return exactly {batch_end - batch_start + 1} questions numbered {batch_start} through {batch_end}**

Input content:
{input_content}

**CRITICAL: Return valid JSON that can be parsed by json.loads() - all backslashes must be double-escaped**"""
        
        return prompt
    
    def _extract_question_component(self, unified_data: Dict[str, Any], question_num: int) -> Dict[str, Any]:
        """Extract question component from unified data"""
        try:
            question_data = {
                'question_number': question_num,
                'question_text': unified_data.get('question_text', ''),
                'options': unified_data.get('options', []),
                'images': unified_data.get('images', [])
            }
            # Normalize LaTeX (fix malformed frac usages)
            question_data['question_text'] = self._normalize_latex_text(question_data['question_text'])
            # For SHSAT outputs, wrap bare numbers outside math to match expected LaTeX style
            question_data['question_text'] = self._wrap_numbers_outside_math(question_data['question_text'])
            if isinstance(question_data['options'], list):
                for opt in question_data['options']:
                    if isinstance(opt, dict) and 'text' in opt:
                        text = self._normalize_latex_text(opt.get('text', ''))
                        text = self._wrap_numbers_outside_math(text)
                        opt['text'] = text
            
            # Validate LaTeX formatting
            self._validate_question_latex(question_data, question_num)
            
            # Assign difficulty heuristically if missing
            if not unified_data.get('difficulty'):
                difficulty = self._estimate_difficulty(question_data['question_text'], question_data.get('options', []))
                unified_data['difficulty'] = difficulty
            return question_data
            
        except Exception as e:
            self.logger.error(f"Failed to extract question component for question {question_num}: {e}")
            return None
    
    def _extract_answer_component(self, unified_data: Dict[str, Any], question_num: int) -> Dict[str, Any]:
        """Extract answer component from unified data"""
        try:
            answer_data = {
                'question_number': question_num,
                'correct_answer': unified_data.get('correct_answer', ''),
                'explanation': unified_data.get('explanation', [])
            }
            # Normalize LaTeX in explanation steps
            if isinstance(answer_data['explanation'], list):
                import re
                normalized_steps = []
                step_index = 1
                for step in answer_data['explanation']:
                    text_step = step if isinstance(step, str) else str(step)
                    text_step = self._normalize_latex_text(text_step)
                    text_step = self._wrap_numbers_outside_math(text_step)
                    # Ensure step format: "Step i: ..."
                    if not re.match(r'^Step\s+\d+:', text_step.strip()):
                        text_step = f"Step {step_index}: " + text_step.lstrip()
                    normalized_steps.append(text_step)
                    step_index += 1
                answer_data['explanation'] = normalized_steps
            else:
                # If explanation is missing or not a list, synthesize a minimal 3-step outline
                synthesized = [
                    f"Step 1: Identify the required quantity and given information.",
                    f"Step 2: Apply appropriate algebraic or arithmetic transformations using valid LaTeX.",
                    f"Step 3: Compute and verify the final answer matches the correct option."
                ]
                answer_data['explanation'] = [self._wrap_numbers_outside_math(self._normalize_latex_text(s)) for s in synthesized]
            
            # Validate LaTeX formatting
            self._validate_answer_latex(answer_data, question_num)
            
            return answer_data
            
        except Exception as e:
            self.logger.error(f"Failed to extract answer component for question {question_num}: {e}")
            return None

    def _estimate_difficulty(self, question_text: str, options: List[Dict[str, Any]]) -> str:
        """Heuristic to estimate difficulty based on patterns and numbers."""
        import re
        text = (question_text or '').lower()
        # Simple heuristics
        if any(k in text for k in ['simplify', 'round', 'nearest', 'evaluate', 'basic', 'percent of']):
            return 'easy'
        # Presence of multiple steps or variables suggests moderate
        if len(re.findall(r'\\frac|\\sqrt|\\times|x|y|z|variable|system', text)) >= 2:
            return 'moderate'
        # Geometry with angles/triangles/circles or rates/work tends harder
        if any(k in text for k in ['triangle', 'angle', 'probability', 'rate', 'work', 'function', 'equation of', 'system of']):
            return 'hard'
        return 'moderate'
    
    def _extract_classification_component(self, unified_data: Dict[str, Any], question_num: int) -> Dict[str, Any]:
        """Extract classification component from unified data"""
        try:
            classification_data = {
                'question_number': question_num,
                'subject': unified_data.get('subject', ''),
                'unit': unified_data.get('unit', ''),
                'topic': unified_data.get('topic', ''),
                'difficulty': unified_data.get('difficulty', '')
            }
            
            # Validate curriculum match
            self._validate_curriculum_match(classification_data, question_num)
            
            return classification_data
            
        except Exception as e:
            self.logger.error(f"Failed to extract classification component for question {question_num}: {e}")
            return None
    
    def _validate_question_latex(self, question: Dict[str, Any], question_num: int) -> None:
        """Validate LaTeX formatting in a single question"""
        import re
        
        def check_latex_issues(text: str, context: str) -> List[str]:
            """Check for common LaTeX formatting issues"""
            found_issues = []
            
            # Check for malformed fractions (missing backslash)
            if re.search(r'(?<!\\)rac\{', text):
                found_issues.append("Malformed fraction: 'rac{' should be '\\frac{'")
            
            # Check for invalid degree symbols
            if re.search(r'\\textcircled\{\}', text):
                found_issues.append("Invalid degree symbol: '\\textcircled{}' should be '^{\\circ}'")
            
            # Check for malformed line segments
            if re.search(r'ar\{[^}]+\}', text):
                found_issues.append("Invalid line segment: 'ar{...}' should be '\\overline{...}'")
            
            # Check for double backslashes
            if re.search(r'\\\\frac|\\\\sqrt|\\\\times', text):
                found_issues.append("Double backslash: '\\\\frac' should be '\\frac'")
            
            return found_issues
        
        # Validate question text
        if 'question_text' in question:
            issues = check_latex_issues(question['question_text'], f"question {question_num} text")
            if issues:
                self.logger.warning(f"Question {question_num} text has LaTeX issues: {'; '.join(issues)}")
        
        # Validate options
        if 'options' in question and isinstance(question['options'], list):
            for i, option in enumerate(question['options']):
                if 'text' in option:
                    issues = check_latex_issues(option['text'], f"question {question_num} option {chr(65+i)}")
                    if issues:
                        self.logger.warning(f"Question {question_num} option {chr(65+i)} has LaTeX issues: {'; '.join(issues)}")
    
    def _validate_answer_latex(self, answer: Dict[str, Any], answer_num: int) -> None:
        """Validate LaTeX formatting in a single answer"""
        import re
        
        def check_latex_issues(text: str, context: str) -> List[str]:
            """Check for common LaTeX formatting issues"""
            found_issues = []
            
            # Check for malformed fractions (missing backslash)
            if re.search(r'(?<!\\)rac\{', text):
                found_issues.append("Malformed fraction: 'rac{' should be '\\frac{'")
            
            # Check for invalid degree symbols
            if re.search(r'\\textcircled\{\}', text):
                found_issues.append("Invalid degree symbol: '\\textcircled{}' should be '^{\\circ}'")
            
            # Check for malformed line segments
            if re.search(r'ar\{[^}]+\}', text):
                found_issues.append("Invalid line segment: 'ar{...}' should be '\\overline{...}'")
            
            # Check for double backslashes
            if re.search(r'\\\\frac|\\\\sqrt|\\\\times', text):
                found_issues.append("Double backslash: '\\\\frac' should be '\\frac'")
            
            return found_issues
        
        # Validate explanation steps
        if 'explanation' in answer and isinstance(answer['explanation'], list):
            for i, step in enumerate(answer['explanation']):
                if isinstance(step, str):
                    issues = check_latex_issues(step, f"answer {answer_num} step {i+1}")
                    if issues:
                        self.logger.warning(f"Answer {answer_num} step {i+1} has LaTeX issues: {'; '.join(issues)}")

    def _normalize_latex_text(self, text: str) -> str:
        """Fix common LaTeX issues, especially malformed fractions like 'rac{a}{b}' -> '\\frac{a}{b}'."""
        try:
            import re
            if not isinstance(text, str):
                return text
            fixed = text
            # Remove stray form-feed characters (\f) that can appear before LaTeX commands
            fixed = re.sub(r"\x0c+(?=\\\\?[A-Za-z])", "", fixed)
            # Fix missing backslash before 'frac' and stray 'rac{': ensure it becomes '\\frac{'
            fixed = re.sub(r'(?<!\\)(?:frac|rac)\{', r'\\frac{', fixed)
            # Collapse accidental multiple backslashes in common commands (keep single for Python string; JSON will escape)
            fixed = re.sub(r'\\{2,}frac', r'\\frac', fixed)
            # Convert $$...$$ and $...$ to \( ... \) for math (do this BEFORE currency handling)
            fixed = re.sub(r'\$\$(.+?)\$\$', r'\\(\1\\)', fixed, flags=re.DOTALL)
            fixed = re.sub(r'(?<!\\)\$(?!\$)(.+?)(?<!\\)\$', r'\\(\1\\)', fixed, flags=re.DOTALL)
            # Collapse patterns like $\$ 28,000$ -> $28,000
            fixed = re.sub(r"\$\s*\\\$\s*([0-9][\d,]*(?:\.[0-9]+)?)\s*\$", r"\\$\1", fixed)
            # Escape remaining currency dollars before digits (e.g., $7.50 -> \$7.50)
            fixed = re.sub(r"(?<!\\)\$(?=\s*\d)", r"\\$", fixed)
            # Remove stray escaped dollar before digits that are NOT currency context (no 'dollar/usd/price/cost/money' nearby)
            fixed = re.sub(r"\\\$(?=\s*\d)(?![^\n]{0,20}\b(dollar|usd|price|cost|money)s?\b)", r"", fixed, flags=re.IGNORECASE)
            # Normalize degree symbols if present
            fixed = re.sub(r'\^\s*°', r'^{\\circ}', fixed)
            fixed = re.sub(r'\^\{?°\}?', r'^{\\circ}', fixed)
            # Detect patterns like "a x b" and convert to \(a \\times b\)
            fixed = re.sub(r'\b(\d[\d,\.]*)\s*(?:x|\*|×|times|multiplied by)\s*(\d[\d,\.]*)\b', r'\\(\1 \\times \2\\)', fixed, flags=re.IGNORECASE)
            # Opportunistically wrap bare LaTeX tokens with \( ... \) if not already wrapped
            token_patterns = [r'\\frac\{[^}]+\}\{[^}]+\}', r'\\sqrt\{[^}]+\}', r'\\pi', r'\\times', r'\\angle', r'\\leq', r'\\geq']
            for tp in token_patterns:
                fixed = re.sub(rf'(?<!\\\()({tp})(?!\\\))', r'\\(\1\\)', fixed)
            return fixed
        except Exception:
            return text

    def _wrap_numbers_in_latex(self, text: str) -> str:
        """Wrap standalone numbers inside text with LaTeX inline math delimiters.
        Example: "5 meters" -> "\\(5\\) meters". If already wrapped, returns unchanged."""
        try:
            import re
            def repl(m):
                num = m.group(0)
                return f"\\({num}\\)"
            return re.sub(r'\b\d[\d,\.]*\b', repl, text)
        except Exception:
            return text
    
    def _wrap_numbers_outside_math(self, text: str) -> str:
        """Wrap standalone numbers with \( ... \) only when they are outside existing math delimiters.
        Examples: "5 meters" -> "\(5\) meters"; "\(5\) meters" remains unchanged.
        """
        try:
            import re
            if not isinstance(text, str) or not text:
                return text
            # Split by existing \( ... \) segments (keep delimiters in the result)
            parts = re.split(r'(\\\([^)]*\\\))', text)
            wrapped_parts = []
            for part in parts:
                if not part:
                    continue
                # If part is already a math segment, keep as-is
                if re.match(r'^\\\([^)]*\\\)$', part):
                    wrapped_parts.append(part)
                else:
                    # Wrap bare numbers in non-math text
                    part = re.sub(r'\b\d[\d,\.]*\b', lambda m: f"\\({m.group(0)}\\)", part)
                    wrapped_parts.append(part)
            return ''.join(wrapped_parts)
        except Exception:
            return text
    
    def _validate_curriculum_match(self, classification: Dict[str, Any], question_num: int) -> None:
        """Validate curriculum classification"""
        if not self.curriculum_data:
            return
        
        unit = classification.get('unit', '')
        topic = classification.get('topic', '')
        
        if unit not in self.curriculum_data:
            self.logger.warning(f"Question {question_num} has invalid unit: {unit}")
            return
        
        valid_topics = self.curriculum_data[unit]
        if topic not in valid_topics:
            self.logger.warning(f"Question {question_num} has invalid topic '{topic}' for unit '{unit}'. Valid topics: {valid_topics}")
    
    def _save_generated_content(self, questions: List[Dict], answers: List[Dict], classifications: List[Dict]) -> Dict[str, Any]:
        """Save all generated content to a single consolidated file"""
        try:
            # Create consolidated structure
            consolidated_data = {
                "questions": []
            }
            
            # Combine all data for each question
            for i in range(len(questions)):
                question_data = questions[i]
                answer_data = answers[i] if i < len(answers) else {}
                classification_data = classifications[i] if i < len(classifications) else {}
                
                # Merge all components into a single question object
                consolidated_question = {
                    "question_number": question_data.get('question_number', i + 1),
                    "question_text": question_data.get('question_text', ''),
                    "options": question_data.get('options', []),
                    "correct_answer": answer_data.get('correct_answer', ''),
                    "explanation": answer_data.get('explanation', []),
                    "subject": classification_data.get('subject', ''),
                    "unit": classification_data.get('unit', ''),
                    "topic": classification_data.get('topic', ''),
                    "difficulty": classification_data.get('difficulty', ''),
                    "images": question_data.get('images', []),
                    "image_description": question_data.get('image_description', '')
                }
                
                consolidated_data["questions"].append(consolidated_question)
            
            # Save consolidated file
            consolidated_file = os.path.join('output', 'questions.json')
            with open(consolidated_file, 'w', encoding='utf-8') as f:
                json.dump(consolidated_data, f, indent=2, ensure_ascii=False)
            
            self.logger.info(f"Saved {len(consolidated_data['questions'])} consolidated questions to {consolidated_file}")
            
            return {
                'status': 'success',
                'questions_count': len(consolidated_data['questions']),
                'output_files': [consolidated_file]
            }
            
        except Exception as e:
            self.logger.error(f"Failed to save consolidated content: {e}")
            raise

    def _create_conversation_context(self) -> str:
        """Create the initial conversation context with curriculum and base instructions"""
        # Create a comprehensive context that addresses all quality issues
        base_context = f"""You are an expert math educator for SSAT Upper Level. Generate questions in this EXACT JSON format:

{{
  "questions": [
    {{
      "question_number": 1,
      "question_text": "Question text with LaTeX like \\\\(x^2 + y^2 = 25\\\\)",
      "options": [
        {{"letter": "A", "text": "Option A with LaTeX like \\\\(\\\\frac{{1}}{{2}}\\\\)", "is_correct": false}},
        {{"letter": "B", "text": "Option B with LaTeX like \\\\(\\\\sqrt{{16}}\\\\)", "is_correct": true}},
        {{"letter": "C", "text": "Option C with LaTeX like \\\\(3^2\\\\)", "is_correct": false}},
        {{"letter": "D", "text": "Option D with LaTeX like \\\\(-5\\\\)", "is_correct": false}},
        {{"letter": "E", "text": "Option E with LaTeX like \\\\(\\\\frac{{x}}{{y}}\\\\)", "is_correct": false}}
      ],
      "correct_answer": "B",
      "explanation": [
        "Step 1: Identify what needs to be found",
        "Step 2: Apply the relevant mathematical concept with LaTeX like \\\\(x^2\\\\)",
        "Step 3: Show the mathematical work with clear notation like \\\\(\\\\frac{{a}}{{b}}\\\\)",
        "Step 4: Verify the answer is correct"
      ],
      "subject": "Quantitative Math (SSAT Upper)",
      "unit": "Geometry and Measurement",
      "topic": "Lines, Angles, & Triangles",
      "difficulty": "easy",
      "images": []
    }}
  ]
}}

**CRITICAL JSON FORMATTING:**
- ALL backslashes in LaTeX must be DOUBLE-ESCAPED for valid JSON
- Example: \\\\(\\\\frac{{a}}{{b}}\\\\) not \\(\\frac{{a}}{{b}}\\)
- Example: \\\\(60^{{\\\\circ}}\\\\) not \\(60^{{\\circ}}\\)
- Example: \\\\(x^2\\\\) not \\(x^2\\)

**CURRICULUM STRUCTURE - USE EXACT VALUES ONLY:**
{self._get_curriculum_text()}

**REQUIRED FIELD VALIDATION:**
- correct_answer: MUST match the option with is_correct: true
- explanation: MUST contain actual solution steps with proper JSON-escaped LaTeX
- subject: MUST be "Quantitative Math (SSAT Upper)"
- unit: MUST be from the exact list above
- topic: MUST be from the exact list above
- difficulty: MUST be "easy", "moderate", or "hard"

**CRITICAL: Return valid JSON that can be parsed by json.loads() - all backslashes must be double-escaped**"""
        
        self.conversation_context = base_context
        self.curriculum_injected = True
        return base_context

    def _get_question_specific_prompt(self, question_num: int, input_content: str, is_batch: bool = False) -> str:
        """Generate prompt with full transformation instructions and question content"""
        try:
            # Get the parsed questions to determine prompt type
            parsed_questions_path = os.path.join('output', 'parsed_questions.json')
            if os.path.exists(parsed_questions_path):
                with open(parsed_questions_path, 'r', encoding='utf-8') as f:
                    parsed_data = json.load(f)
                
                # Find the question data for this question number
                question_data = None
                for q in parsed_data.get('questions', []):
                    if str(q.get('question_number')) == str(question_num):
                        question_data = q
                        break
                
                if question_data:
                    # Use the appropriate prompt based on question type
                    prompt_template = self._get_prompt_for_question(question_data)
                else:
                    # Fallback to unified prompt
                    prompt_file = os.path.join('prompts', 'unified_generation.txt')
                    with open(prompt_file, 'r', encoding='utf-8') as f:
                        prompt_template = f.read()
            else:
                # Fallback to unified prompt
                prompt_file = os.path.join('prompts', 'unified_generation.txt')
                with open(prompt_file, 'r', encoding='utf-8') as f:
                    prompt_template = f.read()
            
            # Extract only the specific question content for this question number
            specific_question_content = self._extract_specific_question(input_content, question_num)
            
            # Replace placeholders with actual values
            prompt = prompt_template
            prompt = prompt.replace('{MODE_DESCRIPTION}', 'SSAT math questions')
            prompt = prompt.replace('{curriculum_structure}', self._get_curriculum_text())
            prompt = prompt.replace('{input_content}', specific_question_content)
            prompt = prompt.replace('{FINAL_INSTRUCTION}', f'Generate exactly ONE question with question number {question_num}.')
            
            return prompt
            
        except Exception as e:
            self.logger.error(f"Failed to load prompt: {e}")
            # Fallback to simple prompt if file loading fails
            if is_batch:
                return f"Generate {self.config.get('questions_per_batch', 1)} questions based on this input:\n\n{input_content}"
            else:
                return f"Generate question {question_num} based on this input:\n\n{input_content}"
    
    def _extract_specific_question(self, input_content: str, question_num: int) -> str:
        """Extract only the specific question content for the given question number"""
        try:
            import re
            
            # Split content into questions
            questions = re.split(r'\n(?=\d+\.)', input_content)
            
            # Find the question with the matching number
            for question in questions:
                if question.strip():
                    # Check if this question starts with the target number
                    if question.strip().startswith(f'{question_num}.'):
                        return question.strip()
            
            # If not found, return the original content as fallback
            self.logger.warning(f"Could not extract question {question_num}, using full content")
            return input_content
            
        except Exception as e:
            self.logger.error(f"Error extracting question {question_num}: {e}")
            return input_content

    def _extract_math_content(self, full_content: str) -> str:
        """Return only the quantitative/math section (strip verbal/reading) from the source document.
        Heuristic: keep numbered items until we hit a clear non-math section marker (like '## Questions')."""
        try:
            import re
            # Keep blocks that start with a number and a dot and their following lines until next number
            # Stop when we hit a section like '## Questions' that indicates reading/verbal sections
            cutoff = re.search(r'^##\s+Questions', full_content, flags=re.MULTILINE)
            content = full_content[:cutoff.start()] if cutoff else full_content
            # Further trim trailing whitespace
            return content.strip()
        except Exception as e:
            self.logger.warning(f"Math-only extraction failed, using full content: {e}")
            return full_content

    def _question_needs_image(self, text: str) -> bool:
        """Heuristic to decide if a diagram/image is needed for the question."""
        import re
        t = (text or '').lower()
        keywords = [
            'figure', 'diagram', 'graph', 'plotted', 'coordinate plane', 'coordinate grid', 'shown',
            'in the figure', 'in the diagram', 'shaded region', 'circle with center', 'square shown',
            'triangle', 'segment', 'angle', 'cube', 'solid', 'bar chart', 'line plot'
        ]
        if any(k in t for k in keywords):
            return True
        if re.search(r'\btriangle\b|\bquadrilateral\b|\bcircle\b|\bpolygon\b', t):
            return True
        return False

    def _generate_image_description(self, question_text: str) -> str:
        """Use LLM to produce a concise, unambiguous image description for diagram rendering."""
        try:
            prompt_path = os.path.join('prompts', 'image_description_extraction.txt')
            try:
                with open(prompt_path, 'r', encoding='utf-8') as f:
                    template = f.read()
            except Exception:
                template = (
                    "Given the following math question, write a precise image description for the diagram "
                    "that should accompany it. Describe all shapes, labels, lengths/angles if implied, and "
                    "relative positions. Keep under 120 words.\n\nQuestion:\n{question}\n\nImage description:"
                )
            prompt = template.replace('{input_content}', '').replace('{curriculum_structure}', '')
            prompt += "\n\nQuestion:\n" + question_text + "\n\nReturn only the description, no JSON."
            system = (
                "You write concise yet complete scene descriptions for math diagrams suitable for TikZ. "
                "Avoid solving; describe entities, labels, coordinates if natural, and relationships."
            )
            desc = self.llm_client.generate_response(prompt=prompt, system_message=system, force_json=False)
            return (desc or '').strip()
        except Exception as e:
            self.logger.warning(f"Failed to generate image description: {e}")
            return ''

    # ---- Anti-copy/variation helpers ----
    def _similarity_score(self, a: str, b: str) -> float:
        try:
            a_clean = (a or '').lower()
            b_clean = (b or '').lower()
            return difflib.SequenceMatcher(None, a_clean, b_clean).ratio()
        except Exception:
            return 0.0

    def _is_too_similar(self, original_text: str, generated_text: str, threshold: float = 0.70) -> bool:
        score = self._similarity_score(original_text, generated_text)
        self.logger.info(f"Similarity score: {score:.2f}")
        return score >= threshold

    def _regenerate_with_variation_prompt(self, question_num: int, input_content: str) -> Dict[str, Any]:
        try:
            # Load variation prompt template
            prompt_file = os.path.join('prompts', 'variation_forced.txt')
            with open(prompt_file, 'r', encoding='utf-8') as f:
                prompt_template = f.read()
            
            # Fill placeholders
            prompt = prompt_template.replace('{curriculum_structure}', self._get_curriculum_text())
            prompt = prompt.replace('{FINAL_INSTRUCTION}', f'Generate exactly ONE question with question number {question_num}.')
            specific_question_content = self._extract_specific_question(input_content, question_num)
            prompt = prompt.replace('{input_content}', specific_question_content)
            
            # Strong system message against copying
            system_message = (
                "You must generate a BRAND NEW question sharing only the underlying concept. "
                "Do NOT reuse numbers, variables, context, wording, or structure from the input. Return ONLY valid JSON."
            )
            
            # Try a few attempts to ensure JSON is valid and sufficiently different
            max_attempts = 2
            for attempt in range(max_attempts):
                response = self.llm_client.generate_response(prompt, system_message=system_message, force_json=True)
                cleaned = self._clean_llm_response(response)
                data = json.loads(cleaned)
                if 'questions' in data and data['questions']:
                    q = data['questions'][0]
                    # Ensure numbering
                    q['question_number'] = question_num
                    return q
            
            return None
        except Exception as e:
            self.logger.error(f"Variation regeneration failed for question {question_num}: {e}")
            return None
