"""
Base LLM Client for Multiple API Providers

This module provides a unified interface for making LLM API calls across all pipeline stages.
"""

import os
import json
import logging
from typing import Dict, Any, Optional
from dotenv import load_dotenv

class LLMClient:
    """Base LLM client for multiple API providers"""
    
    def __init__(self, config: Dict[str, Any]):
        """Initialize the LLM client with configuration"""
        self.config = config
        self.logger = logging.getLogger(__name__)
        
        # Get provider and model
        self.provider = config.get('llm_provider', 'openai')
        self.model = config.get('model', 'gpt-4o-mini')
        self.temperature = config.get('temperature', 0.1)
        self.max_tokens = config.get('max_tokens', 4000)
        self.save_raw = bool(config.get('save_raw_llm_responses', False))
        
        # Initialize client based on provider
        if self.provider == 'openai':
            self.client = self._init_openai_client()
        elif self.provider == 'anthropic':
            self.client = self._init_anthropic_client()
        else:
            raise ValueError(f"Unsupported LLM provider: {self.provider}")
        
        # Conversation context for efficient token usage
        self.conversation_history = []
        self.base_context_sent = False
        
        self.logger.info(f"LLM Client initialized with model: {self.model}")
    
    def _init_openai_client(self):
        """Initialize OpenAI client"""
        try:
            import openai
            api_key = self._load_api_key_from_env('OPENAI_API_KEY')
            if not api_key:
                raise ValueError("OPENAI_API_KEY not found in .env file")
            return openai.OpenAI(api_key=api_key)
        except ImportError:
            raise ImportError("OpenAI package not installed. Run: pip install openai")
    
    def _init_anthropic_client(self):
        """Initialize Anthropic client"""
        try:
            import anthropic
            api_key = self._load_api_key_from_env('ANTHROPIC_API_KEY')
            if not api_key:
                raise ValueError("ANTHROPIC_API_KEY not found in .env file")
            return anthropic.Anthropic(api_key=api_key)
        except ImportError:
            raise ImportError("Anthropic package not installed. Run: pip install anthropic")
    
    def set_base_context(self, system_message: str, base_prompt: str):
        """Store the base context for full prompt generation"""
        self.system_message = system_message
        self.base_prompt = base_prompt
        self.base_context_sent = True
        self.logger.info("Base context stored for full prompt generation")
    
    def generate_response_with_context(self, prompt: str, force_json: bool = False) -> str:
        """Generate response using full prompt approach (most reliable)"""
        try:
            if not self.base_context_sent:
                raise ValueError("Base context must be set before using full prompt generation")
            
            # Build the complete prompt with all instructions for each question
            # This ensures the LLM always has access to the full transformation requirements
            complete_prompt = f"{self.base_prompt}\n\nInput Document:\n{prompt}"
            
            # Create messages with system + complete prompt
            messages = [
                {"role": "system", "content": self.system_message},
                {"role": "user", "content": complete_prompt}
            ]
            
            # Debug: Log the message structure being sent
            self.logger.info(f"Sending {len(messages)} messages to API (full prompt approach)")
            self.logger.info(f"Message 1 (system): {messages[0]['role']} - {len(messages[0]['content'])} chars")
            self.logger.info(f"Message 2 (complete): {messages[1]['role']} - {len(messages[1]['content'])} chars")
            
            # Generate response based on provider
            if self.provider == 'openai':
                response_content = self._call_openai_api(messages)
            elif self.provider == 'anthropic':
                response_content = self._call_anthropic_api(messages)
            else:
                raise ValueError(f"Unsupported provider: {self.provider}")
            
            # Optionally save raw response
            if self.save_raw:
                try:
                    self._save_llm_response(prompt, "(full_prompt)", response_content, "full_prompt")
                except Exception:
                    pass
            
            # Don't maintain conversation history - each question is independent
            # This prevents token overflow and ensures consistent quality
            
            # Validate JSON if required
            if force_json:
                try:
                    json.loads(response_content)
                    self.logger.info("Response validated as valid JSON")
                except json.JSONDecodeError:
                    self.logger.warning("Response is not valid JSON")
            
            self.logger.info(f"Generated response with {len(response_content)} characters using full prompt approach")
            
            return response_content
            
        except Exception as e:
            self.logger.error(f"Failed to generate response with full prompt: {e}")
            raise
    
    def _call_openai_api(self, messages):
        """Call OpenAI API"""
        response = self.client.chat.completions.create(
            model=self.model,
            messages=messages,
            temperature=self.temperature,
            max_tokens=self.max_tokens
        )
        return response.choices[0].message.content.strip()
    
    def _call_anthropic_api(self, messages):
        """Call Anthropic API"""
        try:
            # Convert OpenAI format to Anthropic format
            system_message = messages[0]["content"] if messages[0]["role"] == "system" else ""
            user_messages = [msg for msg in messages if msg["role"] == "user"]
            assistant_messages = [msg for msg in messages if msg["role"] == "assistant"]
            
            # Anthropic uses a different message format
            anthropic_messages = []
            for msg in user_messages:
                anthropic_messages.append({"role": "user", "content": msg["content"]})
            for msg in assistant_messages:
                anthropic_messages.append({"role": "assistant", "content": msg["content"]})
            
            response = self.client.messages.create(
                model=self.model,
                max_tokens=self.max_tokens,
                temperature=self.temperature,
                system=system_message,
                messages=anthropic_messages
            )
            
            # Check if response has content and handle different response structures
            if not hasattr(response, 'content') or not response.content:
                raise ValueError("Anthropic API response has no content")
            
            # Handle different response content structures
            if hasattr(response.content[0], 'text'):
                return response.content[0].text.strip()
            elif hasattr(response.content[0], 'type') and response.content[0].type == 'text':
                return response.content[0].text.strip()
            else:
                # Try to get content as string
                content_str = str(response.content[0])
                if content_str:
                    return content_str.strip()
                else:
                    raise ValueError("Unable to extract text content from Anthropic response")
                    
        except Exception as e:
            self.logger.error(f"Anthropic API call failed: {e}")
            self.logger.error(f"Response structure: {getattr(response, 'content', 'No content attribute')}")
            raise
    
    def _load_api_key_from_env(self, key_name: str) -> str:
        """Load API key from .env file or environment variables"""
        try:
            # First try to load from .env file
            load_dotenv()
            api_key = os.getenv(key_name)
            if api_key:
                return api_key
            
            # If still not found, check if it's set as environment variable
            api_key = os.environ.get(key_name)
            if api_key:
                return api_key
            
            # Last resort: try to read .env file directly
            env_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), '.env')
            if os.path.exists(env_path):
                with open(env_path, 'r', encoding='utf-8') as f:
                    for line in f:
                        line = line.strip()
                        if line.startswith(f'{key_name}='):
                            return line.split('=', 1)[1]
            
            return None
        except Exception as e:
            self.logger.error(f"Error loading API key: {e}")
            return None
    
    def generate_response(self, prompt: str, system_message: Optional[str] = None, max_retries: int = 3, force_json: bool = True) -> str:
        """
        Generate a response using the configured LLM model
        
        Args:
            prompt: The user prompt/message
            system_message: Optional system message to set context
            max_retries: Maximum number of retry attempts for JSON parsing
            force_json: Whether to force JSON output format (default: True)
            
        Returns:
            Generated response text
        """
        for attempt in range(max_retries):
            try:
                messages = []
                
                if system_message:
                    messages.append({"role": "system", "content": system_message})
                
                messages.append({"role": "user", "content": prompt})
                
                # Use new OpenAI API with higher token limit to prevent truncation
                api_params = {
                    "model": self.model,
                    "messages": messages,
                    "temperature": self.temperature,
                    "max_tokens": 8000  # Increased to prevent truncation
                }
                
                # Only force JSON format if requested
                if force_json:
                    api_params["response_format"] = {"type": "json_object"}
                
                response = self.client.chat.completions.create(**api_params)
                
                generated_text = response.choices[0].message.content.strip()
                self.logger.info(f"Generated response with {len(generated_text)} characters (attempt {attempt + 1})")
                
                # Optionally save raw response
                if self.save_raw:
                    try:
                        self._save_llm_response(prompt, system_message, generated_text, attempt + 1)
                    except Exception:
                        pass
                
                # Try to parse as JSON if this looks like a JSON response
                if self._is_json_response(generated_text):
                    try:
                        # Use the robust JSON extraction method
                        cleaned_text = self._extract_json_from_response(generated_text)
                        json.loads(cleaned_text)
                        self.logger.info("Response validated as valid JSON")
                        return cleaned_text
                    except (json.JSONDecodeError, ValueError) as e:
                        self.logger.warning(f"Attempt {attempt + 1}: Invalid JSON response: {e}")
                        if attempt < max_retries - 1:
                            # Add JSON formatting instruction to retry
                            retry_prompt = f"{prompt}\n\nIMPORTANT: Your previous response was not valid JSON. Please ensure you return ONLY valid JSON with no additional text or formatting. Avoid using backslashes in text fields. Use simple quotes and avoid complex escape sequences."
                            messages[-1]["content"] = retry_prompt
                            continue
                        else:
                            # Last attempt: request a much simpler JSON format
                            self.logger.warning("Attempting fallback to simple JSON format")
                            try:
                                fallback_prompt = f"{prompt}\n\nCRITICAL: Generate ONLY simple, valid JSON. Avoid any special characters, LaTeX notation, or complex formatting. Use plain text only."
                                messages[-1]["content"] = fallback_prompt
                                
                                fallback_response = self.client.chat.completions.create(
                                    model=self.model,
                                    messages=messages,
                                    temperature=0.1,  # Lower temperature for more consistent output
                                    max_tokens=8000,  # Increased to prevent truncation
                                    response_format={"type": "json_object"}  # Force JSON output
                                )
                                
                                fallback_text = fallback_response.choices[0].message.content.strip()
                                
                                # Optionally save fallback raw response
                                if self.save_raw:
                                    try:
                                        self._save_llm_response(fallback_prompt, system_message, fallback_text, f"fallback_{attempt + 1}")
                                    except Exception:
                                        pass
                                
                                cleaned_fallback = self._extract_json_from_response(fallback_text)
                                json.loads(cleaned_fallback)
                                self.logger.info("Fallback JSON generation successful")
                                return cleaned_fallback
                                
                            except Exception as fallback_error:
                                self.logger.error(f"Fallback JSON generation also failed: {fallback_error}")
                                raise ValueError(f"Failed to generate valid JSON after {max_retries} attempts and fallback")
                
                return generated_text
                
            except Exception as e:
                self.logger.error(f"Error generating LLM response (attempt {attempt + 1}): {e}")
                if attempt == max_retries - 1:
                    raise
                continue
    
    def generate_with_context(self, prompt: str, context: str, system_message: Optional[str] = None) -> str:
        """
        Generate a response with additional context
        
        Args:
            prompt: The user prompt/message
            context: Additional context to include
            system_message: Optional system message
            
        Returns:
            Generated response text
        """
        full_prompt = f"{context}\n\n{prompt}"
        return self.generate_response(full_prompt, system_message)
    
    def _is_json_response(self, text: str) -> bool:
        """Check if the response looks like it should be JSON"""
        text = text.strip()
        return (text.startswith('{') and text.endswith('}')) or \
               (text.startswith('[') and text.endswith(']'))
    
    def validate_json_response(self, response: str, expected_schema: Optional[Dict[str, Any]] = None) -> bool:
        """
        Validate JSON response structure
        
        Args:
            response: The generated response
            expected_schema: Optional schema to validate against
            
        Returns:
            True if response is valid JSON
        """
        try:
            data = json.loads(response)
            
            if expected_schema:
                return self._validate_against_schema(data, expected_schema)
            
            return True
            
        except json.JSONDecodeError as e:
            self.logger.error(f"Invalid JSON response: {e}")
            return False
    
    def _validate_against_schema(self, data: Any, schema: Dict[str, Any]) -> bool:
        """Validate data against a simple schema"""
        try:
            # Basic schema validation
            if 'questions' in schema and 'questions' in data:
                if not isinstance(data['questions'], list):
                    return False
                if len(data['questions']) != schema['questions']:
                    return False
            
            if 'answers' in schema and 'answers' in data:
                if not isinstance(data['answers'], list):
                    return False
                if len(data['answers']) != schema['answers']:
                    return False
            
            if 'classifications' in schema and 'classifications' in data:
                if not isinstance(data['classifications'], list):
                    return False
                if len(data['classifications']) != schema['classifications']:
                    return False
            
            return True
            
        except Exception as e:
            self.logger.error(f"Schema validation error: {e}")
            return False
    
    def validate_response(self, response: str, expected_format: str = None) -> bool:
        """
        Basic validation of LLM response
        
        Args:
            response: The generated response
            expected_format: Optional description of expected format
            
        Returns:
            True if response appears valid
        """
        if not response or len(response.strip()) < 10:
            return False
        
        # For JSON responses, validate JSON structure
        if self._is_json_response(response):
            return self.validate_json_response(response)
        
        # Add more validation logic as needed
        return True

    def _clean_json_text(self, text: str) -> str:
        """Clean JSON text to fix common parsing issues"""
        # Remove any leading/trailing non-JSON text
        start_idx = text.find('{')
        end_idx = text.rfind('}')
        
        if start_idx != -1 and end_idx != -1:
            text = text[start_idx:end_idx + 1]
        
        # Fix common escape character issues
        text = text.replace('\\"', '"')  # Fix escaped quotes
        text = text.replace('\\n', ' ')  # Replace newlines with spaces
        text = text.replace('\\t', ' ')  # Replace tabs with spaces
        text = text.replace('\\\\', '\\')  # Fix double backslashes
        
        # Remove any trailing commas before closing brackets/braces
        text = text.replace(',}', '}')
        text = text.replace(',]', ']')
        
        # Additional cleaning for common LLM JSON issues
        text = text.replace('\\', '\\\\')  # Escape backslashes properly
        text = text.replace('\\"', '"')    # Fix double-escaped quotes
        
        # Try to fix common LaTeX issues that cause JSON parsing problems
        text = text.replace('$', '\\$')    # Escape dollar signs in LaTeX
        
        return text
    
    def _extract_json_from_response(self, text: str) -> str:
        """Extract and clean JSON from LLM response"""
        # First, try to find JSON boundaries
        start_idx = text.find('{')
        end_idx = text.rfind('}')
        
        if start_idx == -1 or end_idx == -1:
            raise ValueError("No JSON object found in response")
        
        json_text = text[start_idx:end_idx + 1]
        
        # Try multiple cleaning approaches
        cleaning_attempts = [
            json_text,  # Original
            self._clean_json_text(json_text),  # Basic cleaning
            self._aggressive_json_cleaning(json_text),  # Aggressive cleaning
        ]
        
        for cleaned in cleaning_attempts:
            try:
                # Validate JSON
                json.loads(cleaned)
                return cleaned
            except json.JSONDecodeError:
                continue
        
        # If all cleaning attempts fail, try to fix the most common issues
        return self._fix_common_json_issues(json_text)
    
    def _aggressive_json_cleaning(self, text: str) -> str:
        """More aggressive JSON cleaning for problematic responses"""
        # Remove all problematic characters that commonly cause JSON parsing issues
        text = text.replace('\n', ' ')
        text = text.replace('\r', ' ')
        text = text.replace('\t', ' ')
        text = text.replace('\\', '\\\\')
        
        # Fix common LaTeX issues
        text = text.replace('$', '\\$')
        
        # Remove any non-printable characters
        import string
        text = ''.join(char for char in text if char in string.printable)
        
        return text
    
    def _fix_common_json_issues(self, text: str) -> str:
        """Fix the most common JSON parsing issues"""
        # This is a last resort - try to manually fix common patterns
        
        # Fix unescaped quotes in text fields
        import re
        
        # Find text fields and escape quotes properly
        text = re.sub(r'"([^"]*)"([^"]*)"([^"]*)"', r'"\1\\"\2\\"\3"', text)
        
        # Remove any trailing commas
        text = re.sub(r',(\s*[}\]])', r'\1', text)
        
        return text

    def _save_llm_response(self, prompt: str, system_message: Optional[str], response: str, attempt: str):
        """Save raw LLM response to llm_responses folder for debugging"""
        try:
            import hashlib
            from datetime import datetime
            
            # Create llm_responses directory if it doesn't exist
            os.makedirs('output/llm_responses', exist_ok=True)
            
            # Generate unique filename based on response content and timestamp
            response_hash = hashlib.md5(response.encode()).hexdigest()[:8]
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            filename = f"llm_response_{response_hash}_{timestamp}_attempt_{attempt}.json"
            
            # Prepare response data - ONLY save essential information
            response_data = {
                "timestamp": datetime.now().isoformat(),
                "model": self.model,
                "temperature": self.temperature,
                "attempt": attempt,
                "raw_response": response,
                "response_length": len(response),
                "is_json": self._is_json_response(response)
                # Removed: prompt, system_message (these waste space and cost money)
            }
            
            # Save to file
            filepath = os.path.join('output/llm_responses', filename)
            with open(filepath, 'w', encoding='utf-8') as f:
                json.dump(response_data, f, indent=2, ensure_ascii=False)
            
            self.logger.debug(f"Saved LLM response to: {filepath}")
            
        except Exception as e:
            self.logger.warning(f"Could not save LLM response: {e}")
