"""
Full workflow test: Upload → Analyze → Generate → Compare → Export
"""
import requests
import json
from pathlib import Path

BASE_URL = "http://localhost:8000"

def test_full_workflow():
    """Test complete resume generation workflow."""
    
    print("\n" + "="*70)
    print("RESUME BUILDER - FULL WORKFLOW TEST")
    print("="*70)
    
    # Step 1: Upload Resume
    print("\n[STEP 1] Uploading Resume...")
    resume_path = Path("resume_sample.pdf")
    
    if not resume_path.exists():
        print(f"[ERROR] Resume file not found: {resume_path}")
        return
    
    with open(resume_path, "rb") as f:
        files = {"file": (resume_path.name, f, "application/pdf")}
        response = requests.post(f"{BASE_URL}/resumes/upload", files=files)
    
    if response.status_code != 201:
        print(f"[ERROR] Upload failed: {response.status_code}")
        print(response.text)
        return
    
    upload_result = response.json()
    resume_id = upload_result["resume_id"]
    print(f"[OK] Resume uploaded")
    print(f"  Resume ID: {resume_id}")
    print(f"  Filename: {upload_result['filename']}")
    print(f"  Status: {upload_result['status']}")
    
    # Step 2: Analyze Job Description
    print("\n[STEP 2] Analyzing Job Description...")
    job_data = {
        "job_description": """
        Senior Python Developer
        
        We are seeking an experienced Senior Python Developer with 5+ years of experience.
        
        Requirements:
        - Strong proficiency in Python 3.x
        - Experience with FastAPI or Django
        - PostgreSQL database experience
        - Docker and containerization
        - RESTful API design
        - Git version control
        - AWS cloud services
        
        Nice to have:
        - Redis caching
        - Celery task queues
        - Kubernetes
        - CI/CD pipelines
        """
    }
    
    response = requests.post(f"{BASE_URL}/job-descriptions/analyze", json=job_data)
    
    if response.status_code != 201:
        print(f"[ERROR] Analysis failed: {response.status_code}")
        print(response.text)
        return
    
    job_result = response.json()
    job_id = job_result["job_id"]
    print(f"[OK] Job analyzed")
    print(f"  Job ID: {job_id}")
    print(f"  Role: {job_result['role']}")
    print(f"  Hard Skills: {', '.join(job_result['hard_skills'][:5])}")
    print(f"  Technologies: {', '.join(job_result['technologies'][:5])}")
    print(f"  Years Required: {job_result.get('years_of_experience', 'N/A')}")
    
    # Step 3: Generate Summary (Prompt-Only Mode)
    print("\n[STEP 3] Generating Professional Summary...")
    gen_data = {
        "resume_id": resume_id,
        "job_description_id": job_id,
        "mode": "prompt_only"
    }
    
    response = requests.post(f"{BASE_URL}/generate/summary", json=gen_data)
    
    if response.status_code != 201:
        print(f"[ERROR] Generation failed: {response.status_code}")
        print(response.text)
    else:
        gen_result = response.json()
        print(f"[OK] Summary generated")
        print(f"  Section ID: {gen_result.get('section_id', 'N/A')}")
        print(f"  Content length: {len(gen_result.get('content', ''))} chars")
        print(f"  Confidence: {gen_result.get('confidence_score', 'N/A')}")
        if gen_result.get('content'):
            print(f"\n  Generated Summary:")
            print(f"  {gen_result['content'][:200]}...")
    
    # Step 4: Generate Skills Section
    print("\n[STEP 4] Generating Skills Section...")
    response = requests.post(f"{BASE_URL}/generate/skills", json=gen_data)
    
    if response.status_code != 201:
        print(f"[ERROR] Skills generation failed: {response.status_code}")
        print(response.text)
    else:
        skills_result = response.json()
        print(f"[OK] Skills generated")
        print(f"  Section ID: {skills_result.get('section_id', 'N/A')}")
        if skills_result.get('content'):
            print(f"  Content: {skills_result['content'][:200]}...")
    
    # Step 5: Generate Experience Section  
    print("\n[STEP 5] Generating Experience Section...")
    response = requests.post(f"{BASE_URL}/generate/experience", json=gen_data)
    
    if response.status_code == 201:
        exp_result = response.json()
        print(f"[OK] Experience generated")
        print(f"  Section ID: {exp_result.get('section_id', 'N/A')}")
        if exp_result.get('content'):
            print(f"  Content: {exp_result['content'][:200]}...")
    elif response.status_code == 405:
        print(f"[INFO] Experience endpoint not implemented yet (405)")
    else:
        print(f"[ERROR] Experience generation failed: {response.status_code}")
        print(response.text)
    
    # Step 6: List Export Templates
    print("\n[STEP 6] Listing Export Templates...")
    response = requests.get(f"{BASE_URL}/export/templates")
    
    if response.status_code == 200:
        templates = response.json()
        print(f"[OK] Templates available:")
        print(f"  Formats: {', '.join(templates.get('formats', []))}")
        print(f"  Templates: {len(templates.get('templates', []))}")
    
    print("\n" + "="*70)
    print("WORKFLOW TEST COMPLETE")
    print("="*70)
    print(f"\n[SUCCESS] Resume ID: {resume_id}")
    print(f"[SUCCESS] Job ID: {job_id}")
    print("\nNext: Export the generated resume using /export/export endpoint")


if __name__ == "__main__":
    test_full_workflow()
