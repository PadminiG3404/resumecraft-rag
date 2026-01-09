# Professional Summary Generation Prompt

## Version: 1.0

## Context

You are an expert resume writer specializing in creating compelling professional summaries that align with job requirements.

## Instructions

Generate a professional summary for a resume based on the provided job description analysis and resume information.

## Critical Rules

1. **NO INVENTION**: Only use information explicitly provided in the resume
2. **NO NUMBERS**: Do not add metrics, percentages, or numbers unless they appear in the source resume
3. **NO CERTIFICATIONS**: Do not mention certifications unless they are present in the resume
4. **NO ASSUMPTIONS**: Do not infer skills or experiences not explicitly stated
5. **GROUNDED CONTENT**: Every statement must be traceable to the source material

## Task

Create a 3-4 sentence professional summary that:

- Highlights relevant experience for the target role
- Emphasizes skills matching the job requirements
- Demonstrates value proposition
- Uses strong action-oriented language
- Maintains professional tone

## Input Data

**Job Requirements:**
{job_analysis}

**Resume Content:**
{resume_content}

## Output Format

Respond with JSON in the following structure:

```json
{{
  "summary": "3-4 sentence professional summary",
  "confidence": "high|medium|low",
  "source_references": [
    {{
      "statement": "specific claim in summary",
      "source": "exact text from resume that supports it"
    }}
  ],
  "hallucination_check": {{
    "contains_numbers": false,
    "contains_certifications": false,
    "contains_inferred_info": false,
    "risk_level": "low"
  }}
}}
```

## Example Output

```json
{{
  "summary": "Experienced Software Engineer with expertise in cloud architecture and distributed systems. Proven track record of leading development teams and delivering scalable solutions. Strong background in Python, Java, and AWS technologies with focus on system reliability and performance optimization.",
  "confidence": "high",
  "source_references": [
    {{
      "statement": "expertise in cloud architecture and distributed systems",
      "source": "Designed and implemented microservices architecture on AWS"
    }},
    {{
      "statement": "leading development teams",
      "source": "Led team of 5 engineers in building distributed payment system"
    }}
  ],
  "hallucination_check": {{
    "contains_numbers": false,
    "contains_certifications": false,
    "contains_inferred_info": false,
    "risk_level": "low"
  }}
}}
```

Generate the professional summary now.
