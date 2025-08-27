#!/usr/bin/env python3
"""
Math Generation Pipeline - Multi-Program Support

This script orchestrates the complete pipeline for generating math practice tests:
Supports multiple programs: SSAT Math, SHSAT Math, etc.

The pipeline includes:
1. Question Generation (using LLM)
2. Answer Generation (using LLM)
3. Question Classification (using LLM + curriculum)
4. Image Description Extraction (using LLM)
5. TikZ Code Generation (using LLM)
6. Word Document Export

The pipeline now includes tracking and resume functionality to save costs by
avoiding re-running completed stages.

Usage:
    python pipeline.py                    # Run all stages
    python pipeline.py --stage 3         # Run only stage 3 (classification)
    python pipeline.py --stage 4-6       # Run stages 4 through 6
    python pipeline.py --list-stages     # List all available stages
"""

import os
import sys
import yaml
import logging
import argparse
from pathlib import Path
from dotenv import load_dotenv
from typing import Dict, Any, List

# Import pipeline stages
from stages.markdown_parser import MarkdownParser
from stages.quality_checker import QualityChecker
from stages.curriculum_enricher import CurriculumEnricher
from stages.word_exporter import WordExporter
from stages.pipeline_tracker import PipelineTracker
from stages.shadow_generator import ShadowGenerator

# Import program management
from stages.program_factory import ProgramFactory

# Environment variables will be loaded by individual stage components as needed

class MathPipeline:
    def __init__(self, config_path: str = "configs/ssat.yaml"):
        """Initialize the Math pipeline with configuration"""
        print(f"Loading config from: {config_path}")
        self.config = self._load_config(config_path)
        print("Config loaded successfully")
        self.setup_logging()
        print("Logging set up")
        
        # Initialize program interface
        program_code = self.config.get('program')
        self.program = ProgramFactory.create_program(program_code, self.config)
        self.logger.info(f"Initialized program: {self.program.get_program_name()}")
        
        # Get input file path
        self.input_file = os.path.join(
            self.config['input_folder'], 
            self.config['input_file']
        )
        
        # Initialize pipeline tracker (this will create directories)
        self.tracker = PipelineTracker(self.config, self.input_file)
        self.tracker.setup_directories()
        
        # Initialize stage handlers with program context
        self.markdown_parser = MarkdownParser(self.config)
        self.shadow_generator = ShadowGenerator(self.config)
        self.quality_checker = QualityChecker(self.config, self.program)
        self.curriculum_enricher = CurriculumEnricher(self.config, self.program)
        self.word_exporter = WordExporter(self.config, self.program)
        
        # Pipeline state
        self.stages = self.config['stages']
        self.results = {}
        
        # Show initial progress report
        try:
            self.tracker.print_progress_report()
        except Exception as e:
            self.logger.error(f"Error in print_progress_report: {e}")
            # Continue without progress report
    
    def _load_config(self, config_path: str) -> Dict[str, Any]:
        """Load configuration from YAML file"""
        try:
            with open(config_path, 'r', encoding='utf-8') as f:
                config = yaml.safe_load(f)
            return config
        except FileNotFoundError:
            print(f"Error: Configuration file {config_path} not found")
            sys.exit(1)
        except yaml.YAMLError as e:
            print(f"Error parsing configuration file: {e}")
            sys.exit(1)
    
    def setup_logging(self):
        """Setup logging configuration"""
        logging.basicConfig(
            level=logging.INFO,
            format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
            handlers=[
                logging.FileHandler('pipeline.log'),
                logging.StreamHandler()
            ]
        )
        self.logger = logging.getLogger(__name__)
    
    def list_stages(self):
        """List all available stages with their numbers"""
        print(f"\n{'='*60}")
        print(f"AVAILABLE PIPELINE STAGES - {self.program.get_program_name().upper()}")
        print(f"{'='*60}")
        
        for i, stage in enumerate(self.stages, 1):
            tracking_info = self.tracker.stage_tracking.get(stage, {})
            description = tracking_info.get('description', 'No description available')
            cost = tracking_info.get('estimated_cost', 'Unknown')
            status = "[COMPLETED]" if self.tracker.check_stage_completion(stage) else "[PENDING]"
            
            print(f"{i:2d}. {stage:25s} {status:15s} ({cost:5s})")
            print(f"     {description}")
            print()
        
        print(f"Program: {self.program.get_program_name()}")
        print(f"Options: {self.program.get_options_count()} ({self.program.get_correct_answer_format()})")
        print(f"Subject: {self.program.get_subject_name()}")
        print()
        
        print(f"Usage examples:")
        print(f"  python main.py --program {self.program.get_program_code()}                    # Run all stages")
        print(f"  python main.py --program {self.program.get_program_code()} --stage 3         # Run only stage 3")
        print(f"  python main.py --program {self.program.get_program_code()} --stage 4-6       # Run stages 4-6")
        print(f"  python main.py --list-stages     # Show this list")
        print(f"{'='*60}")
    
    def parse_stage_range(self, stage_arg: str) -> List[int]:
        """Parse stage argument into list of stage numbers"""
        try:
            if '-' in stage_arg:
                # Range format: "4-6"
                start, end = map(int, stage_arg.split('-'))
                return list(range(start, end + 1))
            else:
                # Single stage: "3"
                return [int(stage_arg)]
        except ValueError:
            print(f"Error: Invalid stage format '{stage_arg}'. Use format like '3' or '4-6'")
            sys.exit(1)
    
    def get_stage_by_number(self, stage_num: int) -> str:
        """Get stage name by number (1-based indexing)"""
        if stage_num < 1 or stage_num > len(self.stages):
            print(f"Error: Stage number {stage_num} is out of range (1-{len(self.stages)})")
            sys.exit(1)
        return self.stages[stage_num - 1]
    
    def run_pipeline(self, target_stages: List[int] = None):
        """Execute the pipeline with optional stage targeting"""
        if target_stages:
            # Run specific stages
            stage_names = [self.get_stage_by_number(num) for num in target_stages]
            print(f"\n🎯 Running specific stages: {', '.join(stage_names)}")
            self._run_targeted_stages(stage_names)
        else:
            # Run all stages
            print(f"\n[START] Running complete pipeline for {self.program.get_program_name()}")
            self._run_complete_pipeline()
    
    def _run_targeted_stages(self, target_stages: List[str]):
        """Run only the specified stages"""
        self.logger.info(f"Running targeted stages: {target_stages}")
        
        try:
            for stage_name in target_stages:
                if self.tracker.check_stage_completion(stage_name):
                    self.logger.info(f"Stage {stage_name} already completed, skipping")
                    print(f"[SKIP] Skipping completed stage: {stage_name}")
                    continue
                
                if not self.tracker._can_run_stage(stage_name):
                    self.logger.error(f"Stage {stage_name} cannot run - missing required files")
                    raise RuntimeError(f"Stage {stage_name} cannot run - missing required files")
                
                # Execute the stage
                result = self._run_stage(stage_name)
                # Mark stage as completed
                self.tracker.mark_stage_completed(stage_name, result)
                
                # Show progress
                self._show_progress()
            
            self.logger.info("Targeted stages completed successfully!")
            self._print_summary()
            
        except Exception as e:
            self.logger.error(f"Pipeline failed at stage {stage_name}: {e}")
            self.tracker.mark_stage_failed(stage_name, str(e))
            self._handle_pipeline_failure(stage_name, e)
    
    def _run_complete_pipeline(self):
        """Execute the complete pipeline with tracking and resume functionality"""
        self.logger.info(f"Starting {self.program.get_program_name()} Math Generation Pipeline")
        
        # Check if we can resume from a previous run
        resume_info = self.tracker.get_resume_point(self.stages)
        
        if resume_info['can_resume']:
            self.logger.info(f"[RESUME] Resuming pipeline: {resume_info['message']}")
            print(f"\n[RESUME] RESUMING PIPELINE")
            print(f"Next stage: {resume_info['next_stage']}")
            print(f"Completed stages: {', '.join(resume_info['completed_stages'])}")
            print(f"Remaining stages: {', '.join(resume_info['remaining_stages'])}")
        else:
            self.logger.info("[START] Starting fresh pipeline run")
            print(f"\n[START] STARTING FRESH PIPELINE RUN")
        
        try:
            # Execute stages with tracking
            for stage_name in self.stages:
                if self.tracker.check_stage_completion(stage_name):
                    self.logger.info(f"Stage {stage_name} already completed, skipping")
                    print(f"[SKIP] Skipping completed stage: {stage_name}")
                    continue
                
                if not self.tracker._can_run_stage(stage_name):
                    self.logger.error(f"Stage {stage_name} cannot run - missing required files")
                    raise RuntimeError(f"Stage {stage_name} cannot run - missing required files")
                
                # Execute the stage
                result = self._run_stage(stage_name)
                
                # Mark stage as completed
                self.tracker.mark_stage_completed(stage_name, result)
                
                # Show progress
                self._show_progress()
            
            self.logger.info("Pipeline completed successfully!")
            self._print_summary()
            
            # Clean up tracking file on successful completion
            self.tracker.cleanup_tracking_file()
            
        except Exception as e:
            self.logger.error(f"Pipeline failed at stage {stage_name}: {e}")
            self._handle_pipeline_failure(stage_name, e)
    
    def _run_stage(self, stage_name: str) -> Dict[str, Any]:
        """Execute a single pipeline stage"""
        self.logger.info(f"Executing stage: {stage_name}")
        print(f"\n[EXEC] Executing stage: {stage_name}")
        
        try:
            # Map stage names to stage functions
            stage_functions = {
                'markdown_parser': self.markdown_parser.parse_markdown_file,
                'shadow_generation': self.shadow_generator.generate,
                'quality_check': self.quality_checker.run_quality_check,
                'curriculum_enrichment': self.curriculum_enricher.run,
                'word_export': self.word_exporter.run
            }
            
            if stage_name not in stage_functions:
                raise ValueError(f"Unknown stage: {stage_name}")
            
            # Execute the stage
            result = stage_functions[stage_name]()
            self.results[stage_name] = result
            
            self.logger.info(f"Stage {stage_name} completed successfully")
            print(f"[SUCCESS] Stage {stage_name} completed successfully")
            
            return result
            
        except Exception as e:
            self.logger.error(f"Stage {stage_name} failed: {e}")
            self.tracker.mark_stage_failed(stage_name, str(e))
            raise
    
    def _show_progress(self):
        """Show current progress"""
        summary = self.tracker.get_completion_summary()
        print(f"[PROGRESS] Progress: {summary['completion_percentage']}% ({summary['completed_stages']}/{summary['total_stages']} stages)")
    
    def _print_summary(self):
        """Print pipeline execution summary"""
        print("\n" + "="*60)
        print(f"PIPELINE EXECUTION SUMMARY - {self.program.get_program_name().upper()}")
        print("="*60)
        
        summary = self.tracker.get_completion_summary()
        print(f"Tracking ID: {summary['tracking_id']}")
        print(f"Status: COMPLETED [SUCCESS]")
        print(f"Program: {self.program.get_program_name()}")
        print(f"Options: {self.program.get_options_count()} ({self.program.get_correct_answer_format()})")
        print(f"Total Stages: {summary['total_stages']}")
        print(f"Completed: {summary['completed_stages']}")
        print(f"Failed: {summary['failed_stages']}")
        print(f"Cost Estimate: {summary['cost_estimate']}")
        
        print(f"\nStage Results:")
        for stage in self.stages:
            if stage in self.results:
                status = "[PASSED]"
                result = self.results[stage]
                if isinstance(result, dict) and 'output_files' in result:
                    files = result['output_files']
                    print(f"  {stage:25s} {status:15s} -> {len(files)} files")
                else:
                    print(f"  {stage:25s} {status:15s}")
            else:
                print(f"  {stage:25s} [FAILED]")
        
        print("="*60)
        
        if self.results:
            print(f"\nGenerated files:")
            for stage, result in self.results.items():
                if isinstance(result, dict) and 'output_files' in result:
                    for file_path in result['output_files']:
                        print(f"  - {file_path}")
    
    def _handle_pipeline_failure(self, failed_stage: str, error: Exception):
        """Handle pipeline failure gracefully"""
        print(f"\n[FAILED] Pipeline failed at stage: {failed_stage}")
        print(f"Error: {error}")
        
        # Show what was completed
        summary = self.tracker.get_completion_summary()
        print(f"\n[PROGRESS] Progress before failure: {summary['completion_percentage']}%")
        print(f"Completed stages: {summary['completed_stages']} stages")
        
        if summary['can_resume']:
            print(f"\n[RESUME] Pipeline can be resumed!")
            print(f"Run the same command again to continue from where you left off.")
            print(f"Tracking ID: {summary['tracking_id']}")
        else:
            print(f"\n[WARNING] Pipeline cannot be resumed - no completed stages")
        
        print(f"\nAvailable results from completed stages:")
        for stage, result in self.results.items():
            print(f"  ✓ {stage}: {result}")
        
        # Show detailed progress report
        self.tracker.print_progress_report()
        
        sys.exit(1)

def parse_arguments():
    """Parse command line arguments"""
    parser = argparse.ArgumentParser(
        description="Math Generation Pipeline with stage targeting support",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python main.py --program ssat                    # Run all stages for SSAT
  python main.py --program shsat --stage 3         # Run only stage 3 for SHSAT
  python main.py --program ssat --stage 4-6        # Run stages 4 through 6 for SSAT
  python main.py --list-stages     # List all available stages
        """
    )
    
    parser.add_argument(
        '--stage', '-s',
        type=str,
        help='Run specific stage(s). Use format like "3" or "4-6"'
    )
    
    parser.add_argument(
        '--list-stages', '-l',
        action='store_true',
        help='List all available stages with descriptions'
    )
    
    return parser.parse_args()

def main():
    """Main entry point"""
    args = parse_arguments()
    
    try:
        pipeline = MathPipeline()
        
        if args.list_stages:
            pipeline.list_stages()
            return
        
        if args.stage:
            # Parse stage range
            stage_numbers = pipeline.parse_stage_range(args.stage)
            pipeline.run_pipeline(target_stages=stage_numbers)
        else:
            # Run complete pipeline
            pipeline.run_pipeline()
            
    except KeyboardInterrupt:
        print("\n\nPipeline interrupted by user")
        print("You can resume by running the same command again.")
        sys.exit(1)
    except Exception as e:
        print(f"\nUnexpected error: {e}")
        sys.exit(1)

if __name__ == "__main__":
    main()
