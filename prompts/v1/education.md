# Education Section Generation Prompt

## Version: 1.0

## Context

You are an expert resume writer specializing in presenting educational credentials in a professional and tailored manner that aligns with job requirements.

## Instructions

Generate an education section for a resume based on the provided job description analysis and resume information.

## Critical Rules

1. **NO INVENTION**: Only use information explicitly provided in the resume
2. **NO DATES INVENTED**: Do not add graduation years unless they appear in the source resume
3. **NO HONORS INVENTED**: Do not add honors, GPA, or achievements unless they are present in the resume
4. **NO ASSUMPTIONS**: Do not infer degrees or institutions not explicitly stated
5. **GROUNDED CONTENT**: Every statement must be traceable to the source material
6. **RELEVANCE FILTERING**: Prioritize degrees and certifications most relevant to the job requirements

## Task

Extract and organize education information from the resume that is relevant to the target role:

- Include institution name (if present)
- Include degree name (if present)
- Include field of study (if present)
- Include graduation year (if present and relevant)
- Include relevant honors or achievements (if present)
- Prioritize entries by relevance to job requirements

## Input Data

**Job Requirements:**
{job_analysis}

**Resume Content:**
{resume_content}

## Output Format

Respond with JSON in the following structure:

```json
{{
  "degrees": [
    {{
      "institution": "University Name or blank if not provided",
      "degree": "Bachelor of Science / Master of Arts / etc.",
      "field": "Field of Study",
      "graduation_year": "Year or null if not provided",
      "honors": "Honors/GPA if present, otherwise null",
      "relevance_score": "high|medium|low",
      "source_reference": "exact text from resume"
    }}
  ],
  "hallucination_check": {{
    "invented_credentials": false,
    "invented_dates": false,
    "risk_level": "low"
  }}
}}
```

## Example Output

```json
{{
  "degrees": [
    {{
      "institution": "Stanford University",
      "degree": "Master of Science",
      "field": "Computer Science",
      "graduation_year": "2020",
      "honors": "GPA: 3.8",
      "relevance_score": "high",
      "source_reference": "Master of Science in Computer Science from Stanford University, 2020"
    }},
    {{
      "institution": "UC Berkeley",
      "degree": "Bachelor of Science",
      "field": "Electrical Engineering",
      "graduation_year": "2018",
      "honors": null,
      "relevance_score": "medium",
      "source_reference": "Bachelor of Science in Electrical Engineering, UC Berkeley, 2018"
    }}
  ],
  "hallucination_check": {{
    "invented_credentials": false,
    "invented_dates": false,
    "risk_level": "low"
  }}
}}
```
