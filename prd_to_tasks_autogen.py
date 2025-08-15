#!/usr/bin/env python3

import autogen
from typing import Dict, Any, List, Optional
import json
import re
import ast

# Toggle: use features in prompt or rely on PRD only
USE_FEATURES_IN_PROMPT = False  # Set to True to include extracted features in the LLM prompt
USE_ADVANCED_FEATURE_EXTRACTION = True  # If using features, prefer the advanced extractor over the basic one

# Configuration for the agents
config_list = [
    {
        "model": "gpt-3.5-turbo",
        "api_key": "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"
    }
]

# Tool functions for PRD processing
def read_prd_file(filename: str) -> str:
    """Read PRD content from a text file."""
    try:
        with open(filename, 'r', encoding='utf-8') as file:
            content = file.read()
        return content
    except FileNotFoundError:
        raise FileNotFoundError(f"PRD file '{filename}' not found")
    except Exception as e:
        raise Exception(f"Error reading file: {str(e)}")

def extract_features(prd_content: str) -> List[str]:
    """Extract features from PRD content (basic, bullet/keyword-based)."""
    features = []
    lines = prd_content.split('\n')
    
    for line in lines:
        line = line.strip()
        if not line:
            continue
        # bullets
        if line.startswith('-') or line.startswith('*') or line.startswith('•'):
            features.append(line[1:].strip())
            continue
        # numbered lists
        if re.match(r"^(\d+\.|[ivx]+\)\s+)", line, flags=re.IGNORECASE):
            features.append(re.sub(r"^(\d+\.|[ivx]+\)\s+)", "", line, flags=re.IGNORECASE).strip())
            continue
        # requirement cues
        if re.search(r"\b(feature|requirement|shall|must|should)\b", line, flags=re.IGNORECASE):
            features.append(line)
    
    return features

def extract_features_advanced(prd_content: str) -> List[str]:
    """Extract features using section-aware parsing and requirement heuristics."""
    features: List[str] = []
    lines = prd_content.splitlines()

    # Identify sections by headings
    section = None
    section_lines: Dict[str, List[str]] = {}
    heading_pattern = re.compile(r"^([A-Z][A-Za-z0-9 \-/&]+):?$")

    for raw_line in lines:
        line = raw_line.rstrip()
        if not line.strip():
            continue
        # Heading detection
        if len(line) < 120 and heading_pattern.match(line.strip()):
            section = line.strip().rstrip(':')
            if section not in section_lines:
                section_lines[section] = []
            continue
        if section:
            section_lines.setdefault(section, []).append(line)

    # Candidate sections to mine for features/requirements
    interesting_sections = [
        'Features', 'Key Features', 'Core Features', 'Functional Requirements', 'Non-Functional Requirements',
        'NFR', 'Requirements', 'User Stories', 'Use Cases', 'Security Requirements', 'Technical Requirements'
    ]

    # Collect bullets/numbered lines from interesting sections
    bullet_regex = re.compile(r"^\s*([-*•]+\s+|\d+\.|[ivxIVX]+\)\s+)")
    req_cues = re.compile(r"\b(shall|must|should|required|requirement|needs to|has to)\b", re.IGNORECASE)

    for sec_name, sec_lines in section_lines.items():
        if any(k.lower() in sec_name.lower() for k in interesting_sections):
            for l in sec_lines:
                l_strip = l.strip()
                if bullet_regex.match(l_strip):
                    features.append(bullet_regex.sub('', l_strip).strip())
                elif req_cues.search(l_strip):
                    # Extract requirement-like sentences
                    sentences = re.split(r"(?<=[.!?])\s+", l_strip)
                    for s in sentences:
                        if req_cues.search(s):
                            features.append(s.strip())

    # Fallback: scan entire doc for requirement sentences if too few extracted
    if len(features) < 5:
        sentences = re.split(r"(?<=[.!?])\s+", prd_content)
        for s in sentences:
            if len(s) > 10 and req_cues.search(s):
                features.append(s.strip())

    # Deduplicate while preserving order
    seen = set()
    deduped: List[str] = []
    for f in features:
        k = f.strip()
        if k and k.lower() not in seen:
            seen.add(k.lower())
            deduped.append(k)

    return deduped

def parse_llm_task_response(response_text: str) -> List[Dict]:
    """Parse LLM response to extract task JSON."""
    try:
        print(f"Response type: {type(response_text)}")
        text = str(response_text)
        print(f"Response content preview: {text[:1000]}...")

        # 1) Prefer ```json fenced blocks
        fenced = re.findall(r"```json\s*(\[.*?\])\s*```", text, flags=re.DOTALL | re.IGNORECASE)
        candidates: List[List[Dict]] = []
        for block in fenced:
            try:
                parsed = json.loads(block)
                if isinstance(parsed, list) and parsed and isinstance(parsed[0], dict):
                    candidates.append(parsed)
            except Exception:
                continue

        # 2) Fallback to any arrays in text; pick largest array-of-objects
        if not candidates:
            arrays = re.findall(r"\[(?:[^\[\]]|\[(?:[^\[\]]|\[(?:[^\[\]]|\[(?:[^\[\]]|\[(?:[^\[\]]|\[[^\[\]]*\])*\])*\])*\])*\])*\]", text, re.DOTALL)
            best: Optional[List[Dict]] = None
            best_len = -1
            for arr in arrays:
                try:
                    parsed = json.loads(arr)
                    if isinstance(parsed, list) and parsed and isinstance(parsed[0], dict):
                        if len(parsed) > best_len:
                            best = parsed
                            best_len = len(parsed)
                except Exception:
                    continue
            if best is not None:
                candidates.append(best)

        if not candidates:
            print("No JSON array of objects found in response")
            return []

        tasks = candidates[0]
        print(f"Successfully parsed {len(tasks)} tasks from LLM response")

        # Normalize to our standard format
        converted_tasks: List[Dict] = []
        for i, task in enumerate(tasks, 1):
            converted_task = {
                "id": task.get("id", f"TASK_{i:03d}"),
                "title": task.get("title", f"Task {i}"),
                "description": task.get("description", ""),
                "category": task.get("category", "Development"),
                "priority": task.get("priority", "Medium"),
                "estimated_hours": task.get("estimated_hours", 8),
                "complexity": task.get("complexity", "Medium"),
                "dependencies": task.get("dependencies", []),
                "acceptance_criteria": task.get("acceptance_criteria", []),
                "skills_required": task.get("skills_required", []),
                "risk_level": task.get("risk_level", "Medium"),
                "effort_multiplier": task.get("effort_multiplier", 1.0)
            }
            converted_tasks.append(converted_task)

        return converted_tasks
    except Exception as e:
        print(f"Error parsing LLM response: {e}")
        print(f"Response text preview: {str(response_text)[:500]}...")
        return []

def create_intelligent_task_list(prd_content: str, features: List[str]) -> str:
    """Use LLM to create intelligent task breakdown with realistic estimates."""
    
    # Create a comprehensive prompt for task analysis
    analysis_prompt = f"""
    Analyze this PRD content and create a detailed task breakdown with intelligent time estimates and dependencies.
    
    PRD Content:
    {prd_content[:3000]}...
    
    Extracted Features:
    {json.dumps(features, indent=2)}
    
    Please create a JSON array of tasks with the following structure for each task:
    {{
        "id": "TASK_XXX",
        "title": "Clear, concise task title",
        "description": "Detailed description of what needs to be done",
        "category": "Infrastructure/Backend Development/Frontend Development/Security/Testing/Performance/Documentation/Deployment/UI-UX/DevOps",
        "priority": "High/Medium/Low",
        "estimated_hours": <realistic_hours_based_on_complexity>,
        "complexity": "Simple/Medium/Complex",
        "dependencies": ["TASK_XXX", "TASK_XXX"],
        "acceptance_criteria": ["criterion1", "criterion2", "criterion3"],
        "skills_required": ["skill1", "skill2"],
        "risk_level": "Low/Medium/High",
        "effort_multiplier": <1.0-2.0 based on uncertainty>
    }}
    
    Guidelines:
    1. Break down complex features into smaller, manageable tasks (2-40 hours each)
    2. Estimate hours realistically based on task complexity:
       - Simple tasks: 4-12 hours
       - Medium tasks: 12-24 hours  
       - Complex tasks: 24-40 hours
    3. Identify logical dependencies between tasks
    4. Consider technical dependencies (e.g., backend before frontend, APIs before UI)
    5. Group related tasks together
    6. Include setup, testing, and deployment tasks
    7. Consider security, performance, and scalability requirements
    8. Add risk assessment and effort multipliers for uncertainty
    9. Include tasks for:
       - Project setup and infrastructure
       - Core development (backend/frontend)
       - Security implementation
       - Testing and quality assurance
       - Performance optimization
       - Documentation
       - Deployment and go-live
    
    Return only the JSON array, no additional text.
    """
    
    return analysis_prompt

def enhance_task_analysis(prd_content: str, features: Optional[List[str]] = None) -> str:
    """Create enhanced analysis prompt for better task breakdown (features optional)."""
    features_block = f"\nExtracted Features:\n{json.dumps(features, indent=2)}\n" if features else ""
    
    analysis_prompt = f"""
    Perform a comprehensive analysis of this PRD and create an intelligent task breakdown.
    
    PRD Content:
    {prd_content[:3000]}...
    {features_block}
    Analysis Requirements:
    1. Identify the project type and technology stack
    2. Determine the scope and complexity
    3. Identify critical path tasks
    4. Assess security and compliance requirements
    5. Consider scalability and performance needs
    6. Identify integration points and dependencies
    
    Task Creation Guidelines:
    - Create 15-25 tasks covering the full development lifecycle
    - Include tasks for: Infrastructure, Backend Development, Frontend Development, Security, Testing, Performance, Documentation, Deployment
    - Estimate realistic hours based on complexity
    - Identify proper dependencies
    - Add risk assessment and effort multipliers
    - Include acceptance criteria for each task
    
    Return a JSON array of tasks with the following exact structure:
    [
        {{
            "id": "TASK_001",
            "title": "Clear task title",
            "description": "Detailed description",
            "category": "Infrastructure/Backend Development/Frontend Development/Security/Testing/Performance/Documentation/Deployment",
            "priority": "High/Medium/Low",
            "estimated_hours": <number>,
            "complexity": "Simple/Medium/Complex",
            "dependencies": ["TASK_001", "TASK_002"],
            "acceptance_criteria": ["criterion1", "criterion2"],
            "skills_required": ["skill1", "skill2"],
            "risk_level": "Low/Medium/High",
            "effort_multiplier": <number>
        }}
    ]
    
    Ensure the JSON is valid and properly formatted.
    """
    
    return analysis_prompt

def save_tasks_to_file(tasks: List[Dict], output_filename: str):
    """Save tasks to a JSON file."""
    output = {
        "project_tasks": tasks,
        "total_tasks": len(tasks),
        "estimated_total_hours": sum(task.get("estimated_hours", 0) for task in tasks),
        "tasks_by_category": {},
        "tasks_by_priority": {},
        "tasks_by_complexity": {},
        "risk_analysis": {
            "high_risk_tasks": [],
            "medium_risk_tasks": [],
            "low_risk_tasks": []
        },
        "critical_path": [],
        "estimated_completion_weeks": 0
    }
    
    # Group tasks by category, priority, and complexity
    for task in tasks:
        category = task.get("category", "Uncategorized")
        priority = task.get("priority", "Medium")
        complexity = task.get("complexity", "Medium")
        risk_level = task.get("risk_level", "Medium")
        
        if category not in output["tasks_by_category"]:
            output["tasks_by_category"][category] = []
        output["tasks_by_category"][category].append(task["id"])
        
        if priority not in output["tasks_by_priority"]:
            output["tasks_by_priority"][priority] = []
        output["tasks_by_priority"][priority].append(task["id"])
        
        if complexity not in output["tasks_by_complexity"]:
            output["tasks_by_complexity"][complexity] = []
        output["tasks_by_complexity"][complexity].append(task["id"])
        
        # Risk analysis
        if risk_level == "High":
            output["risk_analysis"]["high_risk_tasks"].append(task["id"])
        elif risk_level == "Medium":
            output["risk_analysis"]["medium_risk_tasks"].append(task["id"])
        else:
            output["risk_analysis"]["low_risk_tasks"].append(task["id"])
    
    # Estimate completion time (assuming 40-hour work weeks)
    total_hours = sum(task.get("estimated_hours", 0) for task in tasks)
    output["estimated_completion_weeks"] = round(total_hours / 40, 1)
    
    with open(output_filename, 'w', encoding='utf-8') as file:
        json.dump(output, file, indent=2, ensure_ascii=False)

def save_tasks_to_txt(tasks: List[Dict], output_filename: str):
    """Save tasks to a readable text file."""
    
    with open(output_filename, 'w', encoding='utf-8') as file:
        file.write("=== INTELLIGENT PRD TO TASKS CONVERSION RESULTS ===\n")
        file.write("=" * 60 + "\n\n")
        
        file.write(f"Total Tasks: {len(tasks)}\n")
        file.write(f"Estimated Total Hours: {sum(task.get('estimated_hours', 0) for task in tasks)}\n")
        file.write(f"Estimated Completion: {round(sum(task.get('estimated_hours', 0) for task in tasks) / 40, 1)} weeks\n")
        file.write(f"Generated: {__import__('datetime').datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n\n")
        
        # Group by category
        categories = {}
        for task in tasks:
            category = task.get("category", "Uncategorized")
            if category not in categories:
                categories[category] = []
            categories[category].append(task)
        
        for category, category_tasks in categories.items():
            file.write(f"\n{category.upper()} TASKS:\n")
            file.write("=" * 50 + "\n\n")
            
            for task in category_tasks:
                file.write(f"Task ID: {task['id']}\n")
                file.write(f"Title: {task['title']}\n")
                file.write(f"Description: {task['description']}\n")
                file.write(f"Priority: {task['priority']}\n")
                file.write(f"Complexity: {task.get('complexity', 'Medium')}\n")
                file.write(f"Risk Level: {task.get('risk_level', 'Medium')}\n")
                file.write(f"Estimated Hours: {task['estimated_hours']}\n")
                file.write(f"Category: {task['category']}\n")
                
                if task.get('effort_multiplier'):
                    file.write(f"Effort Multiplier: {task['effort_multiplier']}x\n")
                
                if task.get('skills_required'):
                    file.write(f"Skills Required: {', '.join(task['skills_required'])}\n")
                
                if task['dependencies']:
                    file.write(f"Dependencies: {', '.join(task['dependencies'])}\n")
                else:
                    file.write("Dependencies: None\n")
                
                if task.get('acceptance_criteria'):
                    file.write("Acceptance Criteria:\n")
                    for i, criterion in enumerate(task['acceptance_criteria'], 1):
                        file.write(f"  {i}. {criterion}\n")
                
                file.write("\n" + "-" * 50 + "\n\n")
        
        # Summary by category
        file.write("\n=== SUMMARY BY CATEGORY ===\n")
        for category, category_tasks in categories.items():
            total_hours = sum(task.get('estimated_hours', 0) for task in category_tasks)
            file.write(f"{category}: {len(category_tasks)} tasks, {total_hours} hours\n")
        
        # Summary by priority
        file.write("\n=== SUMMARY BY PRIORITY ===\n")
        priorities = {}
        for task in tasks:
            priority = task.get("priority", "Medium")
            if priority not in priorities:
                priorities[priority] = {"count": 0, "hours": 0}
            priorities[priority]["count"] += 1
            priorities[priority]["hours"] += task.get('estimated_hours', 0)
        
        for priority, data in priorities.items():
            file.write(f"{priority}: {data['count']} tasks, {data['hours']} hours\n")
        
        # Risk analysis
        file.write("\n=== RISK ANALYSIS ===\n")
        high_risk = [t for t in tasks if t.get('risk_level') == 'High']
        medium_risk = [t for t in tasks if t.get('risk_level') == 'Medium']
        low_risk = [t for t in tasks if t.get('risk_level') == 'Low']
        
        file.write(f"High Risk Tasks: {len(high_risk)} ({sum(t.get('estimated_hours', 0) for t in high_risk)} hours)\n")
        file.write(f"Medium Risk Tasks: {len(medium_risk)} ({sum(t.get('estimated_hours', 0) for t in medium_risk)} hours)\n")
        file.write(f"Low Risk Tasks: {len(low_risk)} ({sum(t.get('estimated_hours', 0) for t in low_risk)} hours)\n")
        
        file.write(f"\n=== OVERALL SUMMARY ===\n")
        file.write(f"Total Tasks: {len(tasks)}\n")
        file.write(f"Estimated Total Hours: {sum(task.get('estimated_hours', 0) for task in tasks)}\n")
        file.write(f"Average Hours per Task: {sum(task.get('estimated_hours', 0) for task in tasks) / len(tasks):.1f}\n")
        file.write(f"Estimated Completion: {round(sum(task.get('estimated_hours', 0) for task in tasks) / 40, 1)} weeks\n")

# Create the agents
user_proxy = autogen.UserProxyAgent(
    name="user_proxy",
    human_input_mode="NEVER",
    max_consecutive_auto_reply=2,
    is_termination_msg=lambda x: x.get("content", "").rstrip().endswith("TERMINATE"),
    code_execution_config={"work_dir": "workspace", "use_docker": False},
    llm_config={"config_list": config_list, "temperature": 0}
)

prd_analyzer = autogen.AssistantAgent(
    name="prd_analyzer",
    system_message="""You are an expert PRD (Product Requirements Document) analyzer with deep knowledge of software development, project management, and technical architecture. Your role is to:

1. Analyze PRD content and extract key features, requirements, and user stories
2. Identify functional and non-functional requirements
3. Break down complex requirements into manageable components
4. Consider technical architecture, security, performance, and scalability needs
5. Identify user experience requirements and business logic
6. Assess project complexity and scope
7. Identify critical success factors and potential risks
8. Consider modern development practices and methodologies

Always provide comprehensive, actionable insights and consider the full scope of the project including technical, business, and user experience aspects.""",
    llm_config={"config_list": config_list, "temperature": 0}
)

task_creator = autogen.AssistantAgent(
    name="task_creator",
    system_message="""You are an expert task creation specialist with deep knowledge of software development, project management, and technical architecture. Your role is to:

1. Convert PRD features into specific, actionable tasks with realistic time estimates
2. Analyze task complexity and estimate hours based on:
   - Technical complexity (simple/medium/complex)
   - Required skills and expertise
   - Dependencies and prerequisites
   - Testing and quality assurance needs
   - Integration and deployment considerations
   - Risk factors and uncertainty

3. Identify intelligent dependencies based on:
   - Technical architecture (backend before frontend, APIs before UI)
   - Business logic dependencies
   - Infrastructure requirements
   - Security and compliance needs
   - Critical path analysis

4. Create comprehensive task breakdowns including:
   - Infrastructure and DevOps tasks
   - Backend development tasks
   - Frontend development tasks
   - Security and compliance tasks
   - Testing and QA tasks
   - Performance optimization tasks
   - Documentation tasks
   - Deployment and go-live tasks

5. Consider modern development practices:
   - Agile/Scrum methodologies
   - CI/CD pipeline requirements
   - Code review and quality gates
   - Performance optimization
   - Security best practices
   - Risk management

6. Add risk assessment and effort multipliers for uncertainty

Always provide realistic time estimates, logical task dependencies, and consider the full software development lifecycle. Return only valid JSON arrays.""",
    llm_config={"config_list": config_list, "temperature": 0}
)

def process_prd_to_tasks(input_file: str, output_file: str = "tasks_output.txt"):
    """Process PRD file and convert to tasks with intelligent analysis."""
    
    print(f"=== Intelligent PRD to Tasks Converter ===")
    print(f"Input file: {input_file}")
    print(f"Output file: {output_file}")
    print("-" * 50)
    
    try:
        # Step 1: Read PRD file
        print("1. Reading PRD file...")
        prd_content = read_prd_file(input_file)
        print(f"   ✓ PRD content loaded ({len(prd_content)} characters)")
        
        # Step 2: Analyze PRD with AutoGen
        print("\n2. Analyzing PRD content with LLM...")
        user_proxy.initiate_chat(
            prd_analyzer,
            message=f"Please analyze this PRD content and extract all key features, requirements, technical considerations, and project complexity:\n\n{prd_content[:3000]}..."
        )
        
        # Step 3: (Optional) Extract features
        features: Optional[List[str]] = None
        if USE_FEATURES_IN_PROMPT:
            print("\n3. Extracting features (advanced) ..." if USE_ADVANCED_FEATURE_EXTRACTION else "\n3. Extracting features (basic) ...")
            if USE_ADVANCED_FEATURE_EXTRACTION:
                features = extract_features_advanced(prd_content)
            else:
                features = extract_features(prd_content)
            print(f"   ✓ Extracted {len(features)} features")
        else:
            print("\n3. Skipping feature extraction. Using full PRD only for task generation ...")
        
        # Step 4: Create intelligent task breakdown with LLM
        print("\n4. Creating intelligent task breakdown...")
        analysis_prompt = enhance_task_analysis(prd_content, features)
        
        # Get intelligent task breakdown from LLM
        response = user_proxy.initiate_chat(
            task_creator,
            message=analysis_prompt
        )
        
        print("   ✓ LLM analysis completed")
        
        # Step 5: Parse LLM response and create tasks
        print("\n5. Parsing LLM response and generating tasks...")
        
        llm_tasks = parse_llm_task_response(str(response))
        if llm_tasks:
            tasks = llm_tasks
            print(f"   ✓ Parsed {len(tasks)} tasks from LLM response")
        else:
            tasks = create_sample_intelligent_tasks(prd_content, features or [])
            print(f"   ✓ Created {len(tasks)} sample intelligent tasks")
        
        # Step 6: Save results
        print(f"\n6. Saving results to {output_file}...")
        save_tasks_to_txt(tasks, output_file)
        save_tasks_to_file(tasks, "tasks_output.json")
        print(f"   ✓ Tasks saved successfully")
        
        # Step 7: Display summary
        print(f"\n=== Summary ===")
        print(f"Total tasks: {len(tasks)}")
        print(f"Estimated hours: {sum(task.get('estimated_hours', 0) for task in tasks)}")
        print(f"Estimated weeks: {round(sum(task.get('estimated_hours', 0) for task in tasks) / 40, 1)}")
        print(f"Output file: {output_file}")
        
        return tasks
        
    except Exception as e:
        print(f"Error: {str(e)}")
        return None

def create_sample_intelligent_tasks(prd_content: str, features: List[str]) -> List[Dict]:
    """Create sample intelligent tasks based on PRD content (replace with LLM response parsing)."""
    
    # This is a sample implementation - in practice, this would be parsed from LLM response
    tasks = []
    
    # Infrastructure Tasks
    tasks.extend([
        {
            "id": "TASK_001",
            "title": "Set up project infrastructure and development environment",
            "description": "Initialize Git repository, set up CI/CD pipeline, configure development, staging, and production environments",
            "category": "Infrastructure",
            "priority": "High",
            "estimated_hours": 16,
            "complexity": "Medium",
            "dependencies": [],
            "acceptance_criteria": ["Git repo initialized", "CI/CD pipeline configured", "Environments set up"],
            "skills_required": ["DevOps", "Git", "CI/CD"],
            "risk_level": "Low",
            "effort_multiplier": 1.0
        },
        {
            "id": "TASK_013",
            "title": "Set up monitoring and logging",
            "description": "Implement application monitoring, error tracking, performance metrics, and centralized logging",
            "category": "Infrastructure",
            "priority": "Medium",
            "estimated_hours": 12,
            "complexity": "Medium",
            "dependencies": ["TASK_001"],
            "acceptance_criteria": ["Monitoring configured", "Error tracking", "Performance metrics", "Centralized logging"],
            "skills_required": ["Monitoring", "Logging", "DevOps"],
            "risk_level": "Low",
            "effort_multiplier": 1.0
        }
    ])
    
    # Backend Development Tasks
    tasks.extend([
        {
            "id": "TASK_002",
            "title": "Design and implement user authentication system",
            "description": "Create secure user registration, login, password reset, and session management with JWT tokens",
            "category": "Backend Development",
            "priority": "High",
            "estimated_hours": 24,
            "complexity": "Complex",
            "dependencies": ["TASK_001"],
            "acceptance_criteria": ["User registration works", "Secure login implemented", "Password reset functional", "JWT tokens working"],
            "skills_required": ["Backend Development", "Security", "Authentication"],
            "risk_level": "Medium",
            "effort_multiplier": 1.2
        },
        {
            "id": "TASK_003",
            "title": "Create product catalog database schema",
            "description": "Design and implement database schema for products, categories, inventory, and pricing",
            "category": "Backend Development",
            "priority": "High",
            "estimated_hours": 12,
            "complexity": "Medium",
            "dependencies": ["TASK_001"],
            "acceptance_criteria": ["Database schema created", "Relationships defined", "Indexes optimized"],
            "skills_required": ["Database Design", "SQL"],
            "risk_level": "Low",
            "effort_multiplier": 1.0
        },
        {
            "id": "TASK_004",
            "title": "Implement product search and filtering API",
            "description": "Create RESTful API endpoints for product search, filtering, pagination, and sorting",
            "category": "Backend Development",
            "priority": "High",
            "estimated_hours": 20,
            "complexity": "Complex",
            "dependencies": ["TASK_003"],
            "acceptance_criteria": ["Search API working", "Filters implemented", "Pagination functional", "Performance optimized"],
            "skills_required": ["API Development", "Search Algorithms", "Performance Optimization"],
            "risk_level": "Medium",
            "effort_multiplier": 1.3
        },
        {
            "id": "TASK_005",
            "title": "Design and implement shopping cart functionality",
            "description": "Create cart management system with add/remove items, quantity updates, and cart persistence",
            "category": "Backend Development",
            "priority": "High",
            "estimated_hours": 16,
            "complexity": "Medium",
            "dependencies": ["TASK_004"],
            "acceptance_criteria": ["Add to cart works", "Remove from cart works", "Quantity updates work", "Cart persists"],
            "skills_required": ["Backend Development", "Session Management"],
            "risk_level": "Low",
            "effort_multiplier": 1.1
        }
    ])
    
    # Frontend Development Tasks
    tasks.extend([
        {
            "id": "TASK_006",
            "title": "Create responsive product catalog UI",
            "description": "Design and implement product listing, grid/list views, search interface, and filtering controls",
            "category": "Frontend Development",
            "priority": "High",
            "estimated_hours": 32,
            "complexity": "Complex",
            "dependencies": ["TASK_004"],
            "acceptance_criteria": ["Responsive design", "Product grid/list views", "Search interface", "Filter controls"],
            "skills_required": ["Frontend Development", "Responsive Design", "UI/UX"],
            "risk_level": "Medium",
            "effort_multiplier": 1.4
        },
        {
            "id": "TASK_007",
            "title": "Implement shopping cart UI components",
            "description": "Create cart sidebar, item management, quantity controls, and cart summary",
            "category": "Frontend Development",
            "priority": "High",
            "estimated_hours": 20,
            "complexity": "Medium",
            "dependencies": ["TASK_005", "TASK_006"],
            "acceptance_criteria": ["Cart sidebar works", "Item management UI", "Quantity controls", "Cart summary"],
            "skills_required": ["Frontend Development", "State Management"],
            "risk_level": "Low",
            "effort_multiplier": 1.2
        }
    ])
    
    # Security Tasks
    tasks.extend([
        {
            "id": "TASK_008",
            "title": "Integrate secure payment processing",
            "description": "Integrate payment gateway (Stripe/PayPal), implement secure payment flow, and handle payment validation",
            "category": "Security",
            "priority": "High",
            "estimated_hours": 28,
            "complexity": "Complex",
            "dependencies": ["TASK_005"],
            "acceptance_criteria": ["Payment gateway integrated", "Secure payment flow", "Payment validation", "Error handling"],
            "skills_required": ["Payment Integration", "Security", "Backend Development"],
            "risk_level": "High",
            "effort_multiplier": 1.5
        },
        {
            "id": "TASK_009",
            "title": "Implement security measures and compliance",
            "description": "Add HTTPS, input validation, SQL injection protection, XSS protection, and GDPR compliance",
            "category": "Security",
            "priority": "High",
            "estimated_hours": 24,
            "complexity": "Complex",
            "dependencies": ["TASK_002", "TASK_008"],
            "acceptance_criteria": ["HTTPS enabled", "Input validation", "SQL injection protection", "XSS protection", "GDPR compliance"],
            "skills_required": ["Security", "Compliance", "Backend Development"],
            "risk_level": "High",
            "effort_multiplier": 1.3
        }
    ])
    
    # Testing Tasks
    tasks.extend([
        {
            "id": "TASK_010",
            "title": "Create comprehensive test suite",
            "description": "Write unit tests, integration tests, and end-to-end tests for all major functionality",
            "category": "Testing",
            "priority": "Medium",
            "estimated_hours": 40,
            "complexity": "Complex",
            "dependencies": ["TASK_006", "TASK_007", "TASK_008"],
            "acceptance_criteria": ["Unit tests written", "Integration tests written", "E2E tests written", "Test coverage >80%"],
            "skills_required": ["Testing", "Test Automation", "Quality Assurance"],
            "risk_level": "Medium",
            "effort_multiplier": 1.2
        },
        {
            "id": "TASK_011",
            "title": "Perform security testing and penetration testing",
            "description": "Conduct security audits, vulnerability assessments, and penetration testing",
            "category": "Security",
            "priority": "High",
            "estimated_hours": 16,
            "complexity": "Medium",
            "dependencies": ["TASK_009"],
            "acceptance_criteria": ["Security audit completed", "Vulnerabilities identified", "Penetration testing done", "Security report"],
            "skills_required": ["Security Testing", "Penetration Testing"],
            "risk_level": "Medium",
            "effort_multiplier": 1.4
        }
    ])
    
    # Performance Tasks
    tasks.extend([
        {
            "id": "TASK_012",
            "title": "Implement performance optimizations",
            "description": "Add caching, database optimization, CDN integration, and performance monitoring",
            "category": "Performance",
            "priority": "Medium",
            "estimated_hours": 20,
            "complexity": "Complex",
            "dependencies": ["TASK_010"],
            "acceptance_criteria": ["Caching implemented", "Database optimized", "CDN integrated", "Performance monitoring"],
            "skills_required": ["Performance Optimization", "Caching", "Database Optimization"],
            "risk_level": "Medium",
            "effort_multiplier": 1.3
        }
    ])
    
    # Documentation Tasks
    tasks.extend([
        {
            "id": "TASK_014",
            "title": "Create comprehensive documentation",
            "description": "Write API documentation, user guides, deployment guides, and technical documentation",
            "category": "Documentation",
            "priority": "Medium",
            "estimated_hours": 16,
            "complexity": "Medium",
            "dependencies": ["TASK_012"],
            "acceptance_criteria": ["API documentation", "User guides", "Deployment guides", "Technical docs"],
            "skills_required": ["Technical Writing", "Documentation"],
            "risk_level": "Low",
            "effort_multiplier": 1.0
        }
    ])
    
    # Deployment Tasks
    tasks.extend([
        {
            "id": "TASK_015",
            "title": "Deploy to production and perform go-live activities",
            "description": "Deploy application to production, perform final testing, and monitor initial launch",
            "category": "Deployment",
            "priority": "High",
            "estimated_hours": 8,
            "complexity": "Medium",
            "dependencies": ["TASK_014"],
            "acceptance_criteria": ["Production deployment", "Final testing", "Launch monitoring", "Go-live checklist"],
            "skills_required": ["DevOps", "Deployment", "Monitoring"],
            "risk_level": "High",
            "effort_multiplier": 1.5
        }
    ])
    
    return tasks

def create_sample_prd():
    """Create a sample PRD file for testing."""
    sample_prd = """Product Requirements Document: E-Commerce Mobile App

Overview:
This document outlines the requirements for a new e-commerce mobile application that allows users to browse products, make purchases, and track orders.

Core Features:
- User authentication and registration
- Product catalog with search and filtering
- Shopping cart functionality
- Secure payment processing
- Order tracking and history
- User reviews and ratings
- Push notifications for order updates
- Wishlist functionality
- Social media integration
- Multi-language support

Technical Requirements:
- iOS and Android compatibility
- Offline mode for browsing
- Real-time inventory updates
- Secure data encryption
- Performance optimization for slow networks
- Accessibility compliance
- GDPR compliance for EU users

User Experience:
- Intuitive navigation
- Fast loading times
- Responsive design
- Easy checkout process
- Clear product information
- Customer support integration

Security Requirements:
- Secure user authentication
- Payment data protection
- Personal information encryption
- Regular security audits
- Compliance with PCI DSS standards
"""
    
    with open("sample_prd.txt", "w", encoding="utf-8") as file:
        file.write(sample_prd)
    
    print("Sample PRD file created: sample_prd.txt")

if __name__ == "__main__":
    print("Intelligent AutoGen PRD to Tasks Converter")
    print("This tool converts PRD documents into intelligent tasks with realistic estimates")
    
    # Create sample PRD if it doesn't exist
    try:
        with open("sample_prd.txt", "r") as file:
            pass
    except FileNotFoundError:
        print("\nCreating sample PRD file...")
        create_sample_prd()
    
    # Process the PRD
    print("\nProcessing PRD with intelligent analysis...")
    result = process_prd_to_tasks("sample_prd.txt", "tasks_output.txt")
    
    if result:
        print("\n✓ Intelligent PRD processing completed successfully!")
    else:
        print("\n✗ PRD processing failed!") 