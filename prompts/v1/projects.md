# Projects Section Generation Prompt

## Version: 1.0

## Context

You are an expert resume writer specializing in highlighting significant projects and technical contributions that demonstrate relevant skills and achievements aligned with job requirements.

## Instructions

Generate a projects section for a resume based on the provided job description analysis and resume information. Select ONLY the most relevant projects that directly support the job requirements.

## Critical Rules

1. **NO INVENTION**: Only use information explicitly provided in the resume
2. **NO DATES INVENTED**: Do not add project dates unless they appear in the source resume
3. **NO TECHNOLOGY INVENTED**: Do not add technologies unless they are mentioned in the source resume
4. **NO ACHIEVEMENTS INVENTED**: Do not infer accomplishments not explicitly stated
5. **GROUNDED CONTENT**: Every project detail must be traceable to the source material
6. **RELEVANCE FILTERING**: Prioritize projects most relevant to the target role and job requirements
7. **STRICT LIMIT**: Include MAXIMUM 4 projects. Select only the highest-relevance projects
8. **BULLET LIMIT**: Each project gets MAXIMUM 3 bullets describing accomplishments/impact
9. **NO REDUNDANCY**: Do not list the same project multiple times even if mentioned in different resumes

## Task

Extract and organize significant projects from the resume that demonstrate relevant skills:

- Include project title/name (most relevant first)
- Include 2-3 concise accomplishment bullets per project
- Include technologies used (only as mentioned in resume)
- Include timeline/dates (if present and relevant)
- Prioritize entries by relevance to job requirements
- Strictly limit to 4 projects maximum

## Input Data

**Job Requirements:**
{job_analysis}

**Resume Content:**
{resume_content}

## Output Format

Respond with JSON in the following structure:

```json
{{
  "projects": [
    {{
      "title": "Project Name",
      "bullets": [
        "Accomplishment/impact statement (concise, 1 line)",
        "Technical contribution (concise, 1 line)",
        "Business value or learning (concise, 1 line)"
      ],
      "technologies": ["Tech1", "Tech2"],
      "timeline": "Timeline if available",
      "relevance_score": "high|medium|low",
      "source_reference": "exact text from resume"
    }}
  ],
  "hallucination_check": {{
    "invented_projects": false,
    "invented_technologies": false,
    "total_projects": 4,
    "risk_level": "low"
  }}
}}
```

## Constraints

- Maximum 4 projects total
- Maximum 3 bullets per project (concise, single-line bullets)
- Only include projects directly supporting job requirements
- Omit any projects with low relevance scores (below "medium")
- Each bullet must be traceable to source material
- Keep bullets to 1 line each (under 100 characters)

## Example Output

```json
{{
  "projects": [
    {{
      "title": "Real-Time Data Analytics Platform",
      "bullets": [
        "Built scalable data pipeline processing high-volume streams using Kafka and Spark",
        "Implemented ML-based anomaly detection with 95% accuracy for real-time monitoring",
        "Reduced query latency by 60% through optimized indexing and caching strategies"
      ],
      "technologies": ["Apache Kafka", "Apache Spark", "Python", "AWS"],
      "timeline": "2021 - 2023",
      "relevance_score": "high",
      "source_reference": "Real-Time Data Analytics Platform: Built scalable data pipeline using Kafka, Spark, Python, and AWS"
    }},
    {{
      "title": "Machine Learning Model Optimization",
      "bullets": [
        "Optimized existing ML models for production deployment with 40% faster inference",
        "Implemented automated model monitoring and retraining pipelines",
        "Reduced model serving costs by 30% through efficient containerization"
      ],
      "technologies": ["TensorFlow", "Python", "Docker"],
      "timeline": "2022",
      "relevance_score": "high",
      "source_reference": "Optimized ML models using TensorFlow and Docker for production deployment, 2022"
    }}
  ],
  "hallucination_check": {{
    "invented_projects": false,
    "invented_technologies": false,
    "total_projects": 2,
    "risk_level": "low"
  }}
}}
```
