# SSAT Math Generation Pipeline

An automated pipeline for generating SSAT Upper Level Math practice tests using LLM (OpenAI) and advanced image generation.

## Overview

This pipeline automates the complete process of creating SSAT math practice tests from input documents through 7 distinct stages:

1. **Question Generation** - Uses LLM to create new practice questions
2. **Answer Generation** - Generates detailed answers with step-by-step explanations
3. **Question Classification** - Classifies questions by curriculum standards
4. **Image Description Extraction** - Identifies and extracts image descriptions
5. **TikZ Code Generation** - Converts image descriptions to LaTeX TikZ code
6. **HTML Image Generation** - Creates interactive HTML with embedded SVG
7. **Word Document Export** - Generates final Word document with all content

## Features

- **Fully Automated**: Complete pipeline from input to final Word document
- **LLM-Powered**: Uses OpenAI GPT models for intelligent content generation
- **Curriculum-Aware**: Automatically classifies questions based on SSAT curriculum
- **Image Generation**: Creates mathematical diagrams in both TikZ and HTML formats
- **Professional Output**: Generates Word documents ready for educational use
- **Configurable**: Easy configuration through YAML files
- **Logging**: Comprehensive logging and error handling

## Directory Structure

```
ssat-math-gen/
├── config.yaml                 # Configuration file
├── .env                       # Environment variables (API keys)
├── pipeline.py                # Main pipeline orchestrator
├── test_pipeline.py           # Component testing script
├── main.py                    # Legacy Word export (deprecated)
├── requirements.txt           # Python dependencies
├── input/                     # Input documents
│   └── UL Official SSAT 2-Math-01.md
├── references/                # Curriculum and reference files
│   └── subject-quantitative-math-ssat-upper.csv
├── prompts/                   # LLM prompt templates
│   ├── question_creation.txt
│   ├── answer_creation.txt
│   ├── classification.txt
│   ├── image_description_extraction.txt
│   ├── image_generation_tikz.txt
│   └── image_generation_html.txt
├── stages/                    # Pipeline stage implementations
│   ├── __init__.py
│   ├── llm_client.py         # Base LLM client
│   ├── question_generator.py # Stage 1
│   ├── answer_generator.py   # Stage 2
│   ├── classifier.py         # Stage 3
│   ├── image_extractor.py    # Stage 4
│   ├── tikz_generator.py     # Stage 5
│   ├── html_generator.py     # Stage 6
│   └── word_exporter.py      # Stage 7
└── output/                    # Generated content
    ├── questions.md           # Generated questions
    ├── answers.md             # Generated answers
    ├── classifications.md     # Question classifications
    ├── extracted_images.md    # Image descriptions
    ├── images/                # Image files
    ├── tikz/                  # TikZ LaTeX code
    ├── html/                  # HTML image files
    └── final/                 # Final Word documents
```

## Installation

1. **Clone the repository**:
   ```bash
   git clone <repository-url>
   cd ssat-math-gen
   ```

2. **Create virtual environment**:
   ```bash
   python -m venv venv
   source venv/bin/activate  # On Windows: venv\Scripts\activate
   ```

3. **Install dependencies**:
   ```bash
   pip install -r requirements.txt
   ```

4. **Set up environment variables**:
   ```bash
   # Edit .env file with your OpenAI API key
   OPENAI_API_KEY=your_actual_api_key_here
   ```

## Configuration

The pipeline is configured via `config.yaml`:

```yaml
# Question Generation Configuration
questions_per_batch: 1  # Process 1-25 questions per batch
                        # 1 = highest quality (one-by-one processing)
                        # 25 = fastest (all questions in one batch)
                        # 5-10 = balanced approach

# Image Generation Configuration  
generate_png_from_tikz: false  # Set to true if you have LaTeX/ImageMagick installed
```

### Cost vs Quality Trade-offs

- **`questions_per_batch: 1`** (Default): Highest quality, processes each question individually
  - ✅ Best LaTeX formatting, curriculum compliance, and mathematical accuracy
  - ❌ Higher cost (25 separate LLM calls)
  
- **`questions_per_batch: 25`**: Fastest processing, all questions in one batch
  - ✅ Lowest cost (1 LLM call)
  - ❌ Potential quality degradation due to batch processing fatigue
  
- **`questions_per_batch: 5-10`**: Balanced approach
  - ✅ Good quality with moderate cost
  - ✅ Reasonable processing speed

## Usage

### Running the Complete Pipeline

```bash
python pipeline.py
```

This will execute all 7 stages automatically, generating:
- New SSAT math questions
- Detailed answers with explanations
- Question classifications
- Mathematical diagrams in TikZ and HTML
- Final Word document

### Testing Components

Before running the full pipeline, test individual components:

```bash
python test_pipeline.py
```

This will verify:
- Configuration loading
- Environment variables
- Directory structure
- Module imports
- Input file availability
- Prompt file availability

### Individual Stage Execution

You can also run individual stages by importing and using the stage classes:

```python
from stages.question_generator import QuestionGenerator
from stages.llm_client import LLMClient

# Initialize with config
config = yaml.safe_load(open('config.yaml'))
generator = QuestionGenerator(config)

# Generate questions
result = generator.generate()
print(f"Generated {result['questions_count']} questions")
```

## Pipeline Stages

### Stage 1: Question Generation
- Reads input SSAT document
- Uses LLM to generate new practice questions
- Maintains mathematical difficulty and concepts
- Outputs `questions.md`

### Stage 2: Answer Generation
- Reads generated questions
- Creates detailed step-by-step explanations
- Ensures mathematical accuracy
- Outputs `answers.md`

### Stage 3: Classification
- Reads curriculum file from references
- Classifies questions by subject, unit, topic, difficulty
- Uses LLM for intelligent classification
- Outputs `classifications.md`

### Stage 4: Image Extraction
- Analyzes all content for image descriptions
- Extracts mathematical diagram requirements
- Identifies question-image relationships
- Outputs `extracted_images.md`

### Stage 5: TikZ Generation
- Converts image descriptions to LaTeX TikZ code
- Ensures mathematical precision
- Creates professional mathematical diagrams
- Outputs individual `.tikz` files

### Stage 6: HTML Generation
- Converts TikZ code to interactive HTML
- Embeds SVG graphics
- Creates responsive, mobile-friendly diagrams
- Outputs individual `.html` files

### Stage 7: Word Export
- Combines all generated content
- Creates professional Word document
- Includes questions, answers, classifications
- References generated images
- Outputs final `.docx` file

## Customization

### Adding New Stages
1. Create new stage class in `stages/` directory
2. Implement required methods (`generate()`, `extract()`, etc.)
3. Add stage to `config.yaml` stages list
4. Update `pipeline.py` to include new stage

### Modifying Prompts
Edit prompt files in `prompts/` directory to customize LLM behavior:
- `question_creation.txt` - Question generation style
- `answer_creation.txt` - Explanation format
- `classification.txt` - Classification criteria
- `image_generation_tikz.txt` - TikZ code style
- `image_generation_svg.txt` - SVG design preferences

### Curriculum Changes
Update `references/subject-quantitative-math-ssat-upper.csv` to modify:
- Subject areas
- Unit classifications
- Topic breakdowns
- Difficulty levels

## Troubleshooting

### Common Issues

1. **API Key Error**:
   - Ensure `.env` file contains valid OpenAI API key
   - Check API key permissions and billing status

2. **Missing Dependencies**:
   - Run `pip install -r requirements.txt`
   - Verify virtual environment activation

3. **File Not Found Errors**:
   - Check input file paths in `config.yaml`
   - Verify curriculum file exists in `references/` folder

4. **LLM Generation Failures**:
   - Check API rate limits
   - Verify prompt file formatting
   - Review generated content for validation errors

### Debug Mode

Enable detailed logging by modifying logging level in `pipeline.py`:

```python
logging.basicConfig(level=logging.DEBUG)
```

### Partial Execution

If pipeline fails at a specific stage, you can resume from that point by modifying the `run_pipeline()` method in `pipeline.py`.

## Output Files

### Generated Content
- `questions.md` - 25 new SSAT math questions
- `answers.md` - Detailed explanations for each question
- `classifications.md` - Curriculum-based classifications
- `extracted_images.md` - Image description analysis

### Image Files
- `tikz/` - LaTeX TikZ code for mathematical diagrams
- `html/` - Interactive HTML pages with embedded SVG
- `images/` - Processed image files

### Final Document
- `final/SSAT_Practice_Test_[RANDOM].docx` - Complete Word document

## Contributing

1. Fork the repository
2. Create feature branch
3. Implement changes
4. Add tests
5. Submit pull request

## License

[Add your license information here]

## Support

For issues and questions:
1. Check troubleshooting section
2. Review pipeline logs
3. Test individual components
4. Open GitHub issue with details
