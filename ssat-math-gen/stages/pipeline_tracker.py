"""
Pipeline Tracker

This module tracks pipeline execution progress and enables resuming from the last
successful stage based on output file existence. This saves significant costs
by avoiding re-running completed stages.
"""

import os
import json
import hashlib
import logging
from pathlib import Path
from typing import Dict, Any, List, Optional
from datetime import datetime

class PipelineTracker:
    """Tracks pipeline execution progress and enables stage resumption"""
    
    def __init__(self, config: Dict[str, Any], input_file: str):
        """Initialize the pipeline tracker"""
        self.config = config
        self.input_file = input_file
        self.logger = logging.getLogger(__name__)
        
        # Generate unique tracking ID based on input file
        self.tracking_id = self._generate_tracking_id()
        
        # Define stage dependencies and output files
        self._define_stage_tracking()
        
        # Load or create tracking state
        self.tracking_file = f"output/pipeline_tracking_{self.tracking_id}.json"
        self.tracking_state = self._load_tracking_state()
        
        self.logger.info(f"Pipeline tracker initialized with ID: {self.tracking_id}")
    
    def setup_directories(self):
        """Create necessary output directories"""
        output_config = self.config['output_structure']
        
        # Create main output directory
        os.makedirs('output', exist_ok=True)
        
        # Create subdirectories
        for folder in ['images', 'tikz', 'final', 'llm_responses']:  # Removed 'svg' and 'png_images'
            path = Path('output') / folder
            path.mkdir(exist_ok=True)
            self.logger.info(f"Created directory: {path}")
    
    def _generate_tracking_id(self) -> str:
        """Generate unique tracking ID based on input file content"""
        try:
            with open(self.input_file, 'rb') as f:
                content = f.read()
                # Create hash from file content and timestamp
                hash_input = content + str(datetime.now().date()).encode()
                return hashlib.md5(hash_input).hexdigest()[:8].upper()
        except Exception as e:
            self.logger.warning(f"Could not generate tracking ID from file content: {e}")
            # Fallback to filename-based ID
            filename = os.path.basename(self.input_file)
            return hashlib.md5(filename.encode()).hexdigest()[:8].upper()
    
    def _define_stage_tracking(self):
        """Define stage tracking information"""
        self.stage_tracking = {
            'markdown_parser': {
                'name': 'Markdown Parser',
                'description': 'Parse markdown file and extract questions with options',
                'required_files': [],  # No required files for first stage
                'output_files': ['output/parsed_questions.json'],
                'cost_estimate': 'None'
            },
            'shadow_generation': {
                'name': 'Integrated Generation',
                'description': 'Generate questions, answers, and classification together',
                'required_files': ['output/parsed_questions.json'],
                'output_files': ['output/questions.json'],
                'cost_estimate': 'Medium'
            },
            'curriculum_enrichment': {
                'name': 'Curriculum Enrichment',
                'description': 'Enrich questions with curriculum classification',
                'required_files': ['output/parsed_questions.json'],
                'output_files': ['output/enriched_questions.json'],
                'cost_estimate': 'Medium'
            },
            'quality_check': {
                'name': 'Quality Check',
                'description': 'Validate enriched questions against quality rules',
                'required_files': ['output/enriched_questions.json'],
                'output_files': ['output/quality_report.json', 'output/quality_report.txt'],
                'cost_estimate': 'None'
            },
            'word_export': {
                'name': 'Word Document Export',
                'description': 'Generate final Word document with enriched content',
                'required_files': ['output/enriched_questions.json'],
                'output_files': ['output/*.docx'],
                'cost_estimate': 'Low'
            }
        }
    
    def _load_tracking_state(self) -> Dict[str, Any]:
        """Load existing tracking state or create new one"""
        if os.path.exists(self.tracking_file):
            try:
                with open(self.tracking_file, 'r', encoding='utf-8') as f:
                    state = json.load(f)
                    self.logger.info(f"Loaded existing tracking state: {state.get('completed_stages', [])}")
                    return state
            except Exception as e:
                self.logger.warning(f"Could not load tracking state: {e}")
        
        # Create new tracking state
        state = {
            'tracking_id': self.tracking_id,
            'input_file': self.input_file,
            'created_at': datetime.now().isoformat(),
            'last_updated': datetime.now().isoformat(),
            'completed_stages': [],
            'failed_stages': [],
            'stage_results': {},
            'total_cost_estimate': 'Unknown'
        }
        
        self._save_tracking_state(state)
        return state
    
    def _save_tracking_state(self, state: Dict[str, Any]) -> None:
        """Save tracking state to file"""
        try:
            os.makedirs(os.path.dirname(self.tracking_file), exist_ok=True)
            with open(self.tracking_file, 'w', encoding='utf-8') as f:
                json.dump(state, f, indent=2, ensure_ascii=False)
        except Exception as e:
            self.logger.error(f"Could not save tracking state: {e}")
    
    def check_stage_completion(self, stage_name: str) -> bool:
        """Check if a stage is already completed based on output files"""
        if stage_name not in self.stage_tracking:
            self.logger.warning(f"Unknown stage: {stage_name}")
            return False
        
        tracking_info = self.stage_tracking[stage_name]
        output_files = tracking_info['output_files']
        
        # Check if all required output files exist and have content
        for file_path in output_files:
            # Support simple glob patterns like output/*.docx
            if '*' in file_path or '?' in file_path:
                import glob
                matches = glob.glob(file_path)
                if not matches:
                    return False
                # Ensure at least one matched file has content
                has_nonempty = False
                for match in matches:
                    try:
                        if os.path.isdir(match):
                            if os.listdir(match):
                                has_nonempty = True
                                break
                        else:
                            with open(match, 'r', encoding='utf-8', errors='ignore') as f:
                                if f.read().strip():
                                    has_nonempty = True
                                    break
                    except Exception:
                        continue
                if not has_nonempty:
                    return False
                continue
            
            if file_path.endswith('/'):
                # Directory check - must exist and contain files
                if not os.path.exists(file_path) or not os.listdir(file_path):
                    return False
            else:
                # File check - must exist and have content
                if not os.path.exists(file_path):
                    return False
                # Try text mode first; if fails (likely binary), check size
                try:
                    with open(file_path, 'r', encoding='utf-8') as f:
                        content = f.read().strip()
                        if not content:
                            # Fall back to size check for non-text/binary files
                            return os.path.getsize(file_path) > 0
                except Exception:
                    try:
                        return os.path.getsize(file_path) > 0
                    except Exception:
                        return False
        
        return True
    
    def get_next_stage(self, stages: List[str]) -> Optional[str]:
        """Get the next stage that needs to be executed"""
        for stage in stages:
            if not self.check_stage_completion(stage):
                # Check if required files exist for this stage
                if self._can_run_stage(stage):
                    return stage
                else:
                    self.logger.warning(f"Stage {stage} cannot run - missing required files")
                    continue
        
        return None  # All stages completed
    
    def _can_run_stage(self, stage_name: str) -> bool:
        """Check if a stage can run based on required files"""
        if stage_name not in self.stage_tracking:
            return False
        
        tracking_info = self.stage_tracking[stage_name]
        required_files = tracking_info['required_files']
        
        for file_path in required_files:
            if not os.path.exists(file_path):
                return False
        
        return True
    
    def mark_stage_completed(self, stage_name: str, result: Dict[str, Any]) -> None:
        """Mark a stage as completed and save the result"""
        if stage_name not in self.tracking_state['completed_stages']:
            self.tracking_state['completed_stages'].append(stage_name)
        
        self.tracking_state['stage_results'][stage_name] = result
        self.tracking_state['last_updated'] = datetime.now().isoformat()
        
        # Remove from failed stages if it was there
        if stage_name in self.tracking_state['failed_stages']:
            self.tracking_state['failed_stages'].remove(stage_name)
        
        self._save_tracking_state(self.tracking_state)
        self.logger.info(f"Stage {stage_name} marked as completed")
    
    def mark_stage_failed(self, stage_name: str, error: str) -> None:
        """Mark a stage as failed"""
        if stage_name not in self.tracking_state['failed_stages']:
            self.tracking_state['failed_stages'].append(stage_name)
        
        self.tracking_state['stage_results'][stage_name] = {
            'status': 'failed',
            'error': error,
            'timestamp': datetime.now().isoformat()
        }
        
        self.tracking_state['last_updated'] = datetime.now().isoformat()
        self._save_tracking_state(self.tracking_state)
        self.logger.warning(f"Stage {stage_name} marked as failed: {error}")
    
    def get_completion_summary(self) -> Dict[str, Any]:
        """Get summary of pipeline completion status"""
        total_stages = len(self.stage_tracking)
        completed_stages = len(self.tracking_state['completed_stages'])
        failed_stages = len(self.tracking_state['failed_stages'])
        
        # Calculate cost estimate
        cost_estimate = self._calculate_cost_estimate()
        
        return {
            'tracking_id': self.tracking_id,
            'total_stages': total_stages,
            'completed_stages': completed_stages,
            'failed_stages': failed_stages,
            'remaining_stages': total_stages - completed_stages,
            'completion_percentage': round((completed_stages / total_stages) * 100, 1),
            'cost_estimate': cost_estimate,
            'can_resume': completed_stages > 0,
            'last_updated': self.tracking_state['last_updated']
        }
    
    def _calculate_cost_estimate(self) -> str:
        """Calculate estimated cost based on remaining stages"""
        remaining_stages = []
        for stage_name, tracking_info in self.stage_tracking.items():
            if not self.check_stage_completion(stage_name):
                remaining_stages.append(tracking_info['cost_estimate'])
        
        if not remaining_stages:
            return "No cost - all stages completed"
        
        # Simple cost estimation
        if 'Medium' in remaining_stages:
            return "Medium-High (image generation stages remaining)"
        elif 'Low' in remaining_stages:
            return "Low-Medium"
        else:
            return "Unknown"
    
    def print_progress_report(self) -> None:
        """Print a detailed progress report"""
        summary = self.get_completion_summary()
        
        print(f"\n{'='*60}")
        print(f"PIPELINE PROGRESS REPORT")
        print(f"{'='*60}")
        print(f"Tracking ID: {summary['tracking_id']}")
        print(f"Input File: {os.path.basename(self.input_file)}")
        print(f"Progress: {summary['completion_percentage']}% ({summary['completed_stages']}/{summary['total_stages']} stages)")
        print(f"Status: {'COMPLETED' if summary['remaining_stages'] == 0 else 'IN PROGRESS'}")
        print(f"Cost Estimate: {summary['cost_estimate']}")
        print(f"Last Updated: {summary['last_updated']}")
        
        if summary['can_resume']:
            print(f"\n[SUCCESS] Pipeline can resume from last successful stage")
        else:
            print(f"\n[WARNING] Pipeline cannot resume - no completed stages")
        
        print(f"\nStage Status:")
        for stage_name, tracking_info in self.stage_tracking.items():
            status = "[COMPLETED]" if self.check_stage_completion(stage_name) else "[PENDING]"
            cost = tracking_info['cost_estimate']
            desc = tracking_info['description']
            print(f"  {stage_name:20s} {status:15s} ({cost:5s}) - {desc}")
        
        if self.tracking_state['failed_stages']:
            print(f"\n[FAILED] Failed Stages:")
            for stage in self.tracking_state['failed_stages']:
                error = self.tracking_state['stage_results'].get(stage, {}).get('error', 'Unknown error')
                print(f"  {stage}: {error}")
        
        print(f"{'='*60}")
    
    def cleanup_tracking_file(self) -> None:
        """Clean up tracking file after successful completion"""
        try:
            if os.path.exists(self.tracking_file):
                os.remove(self.tracking_file)
                self.logger.info(f"Cleaned up tracking file: {self.tracking_file}")
        except Exception as e:
            self.logger.warning(f"Could not clean up tracking file: {e}")
    
    def get_resume_point(self, stages: List[str]) -> Dict[str, Any]:
        """Get information about where to resume the pipeline"""
        next_stage = self.get_next_stage(stages)
        
        if not next_stage:
            return {
                'can_resume': False,
                'message': 'All stages completed',
                'next_stage': None
            }
        
        completed_before = stages[:stages.index(next_stage)]
        
        return {
            'can_resume': True,
            'next_stage': next_stage,
            'completed_stages': completed_before,
            'remaining_stages': stages[stages.index(next_stage):],
            'message': f"Resume from stage: {next_stage}"
        }
