#!/usr/bin/env python3
"""
SSAT Math Generation Pipeline - Main Entry Point

This script runs the complete automated pipeline for generating math practice tests.
Supports multiple programs: SSAT Math, SHSAT Math, etc.

Usage:
    python main.py                    # Run complete pipeline with default program
    python main.py --program ssat_math    # Run with SSAT Math program
    python main.py --program shsat_math   # Run with SHSAT Math program
    python main.py --test-only        # Test components only
    python main.py --stage 1          # Run specific stage only
    python main.py --list-programs    # List available programs
"""

import os
import sys
import argparse
from pipeline import MathPipeline

def main():
    """Main entry point for the Math Generation Pipeline"""
    parser = argparse.ArgumentParser(description='Math Generation Pipeline - Multi-Program Support')
    parser.add_argument(
        '--program',
        type=str,
        required=True,
        choices=['ssat', 'shsat'],
        help='Program to run (ssat or shsat)'
    )
    
    parser.add_argument('--test-only', action='store_true', 
                       help='Test pipeline components without running full pipeline')
    parser.add_argument(
        '--stage',
        type=int,
        help='Run only a specific stage (1-3)'
    )
    
    parser.add_argument('--config', 
                       help='Path to configuration file (default: configs/{program}.yaml)')
    parser.add_argument('--list-programs', action='store_true',
                       help='List available test programs')
    
    args = parser.parse_args()
    
    # Print usage examples
    print("\nUsage: python main.py --program <program_name>")
    print("Examples:")
    print("  ssat        - SSAT Upper Level Mathematics")
    print("  shsat       - SHSAT Mathematics")
    print("\nOptional: --stage <number> to run only one stage")
    print("Examples:")
    print("  python main.py --program ssat --stage 2      # Run only stage 2 for SSAT")
    print("  python main.py --program shsat --stage 3     # Run only stage 3 for SHSAT")
    
    try:
        # List available programs if requested
        if args.list_programs:
            print("Available Test Programs:")
            print("  ssat_math    - SSAT Upper Level Mathematics")
            print("  shsat_math   - SHSAT Mathematics")
            print("\nUsage: python main.py --program <program_name>")
            return 0
        
        # Determine config file path
        if not args.config:
            args.config = f"configs/{args.program}.yaml"
        
        if args.test_only:
            print(f"Testing pipeline setup for {args.program}...")
            # Lightweight validation: config parse, stage listing, and env check
            try:
                pipeline = MathPipeline(args.config)
                pipeline.list_stages()
                print(f"Config and stages loaded OK for {args.program}.")
                # Check API keys presence
                from dotenv import load_dotenv
                load_dotenv()
                import os
                prov = pipeline.config.get('llm_provider', 'anthropic')
                key_name = 'OPENAI_API_KEY' if prov == 'openai' else 'ANTHROPIC_API_KEY'
                if not os.getenv(key_name):
                    print(f"WARNING: {key_name} not set. Create a .env with {key_name}=... before running.")
                return 0
            except Exception as e:
                print(f"Setup test failed: {e}")
                return 1
        
        # Initialize and run the pipeline
        print(f"Initializing {args.program} Math Generation Pipeline...")
        pipeline = MathPipeline(args.config)
        
        if args.stage:
            print(f"Running stage {args.stage} only...")
            # Run specific stage using pipeline's proper execution method
            stage_numbers = [args.stage]
            pipeline.run_pipeline(target_stages=stage_numbers)
        else:
            print("Running complete pipeline...")
            # Run complete pipeline
            pipeline.run_pipeline()
        
        print("Pipeline execution completed successfully!")
        return 0
        
    except KeyboardInterrupt:
        print("\n\nPipeline interrupted by user")
        return 1
    except Exception as e:
        print(f"\nPipeline failed: {e}")
        return 1

if __name__ == "__main__":
    sys.exit(main())