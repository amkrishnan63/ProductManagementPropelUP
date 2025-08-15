#!/usr/bin/env python3

import autogen
from typing import Dict, Any
import re

# Configuration for the agents
config_list = [
    {
        "model": "gpt-3.5-turbo",
        "api_key": "YOUR_OPENAI_API_KEY"  # Replace with your actual API key
    }
]

# Tool functions for the 4 operations
def add_numbers(a: float, b: float) -> float:
    """Add two numbers."""
    return a + b

def subtract_numbers(a: float, b: float) -> float:
    """Subtract b from a."""
    return a - b

def multiply_numbers(a: float, b: float) -> float:
    """Multiply two numbers."""
    return a * b

def divide_numbers(a: float, b: float) -> float:
    """Divide a by b."""
    if b == 0:
        raise ValueError("Division by zero is not allowed")
    return a / b

# Function definitions for AutoGen
function_map = {
    "add_numbers": add_numbers,
    "subtract_numbers": subtract_numbers,
    "multiply_numbers": multiply_numbers,
    "divide_numbers": divide_numbers
}

# Create the agents
user_proxy = autogen.UserProxyAgent(
    name="user_proxy",
    human_input_mode="NEVER",
    max_consecutive_auto_reply=1,  # Very limited to prevent loops
    is_termination_msg=lambda x: x.get("content", "").rstrip().endswith("TERMINATE"),
    code_execution_config={"work_dir": "workspace", "use_docker": False},
    llm_config={"config_list": config_list, "temperature": 0}
)

calculator_agent = autogen.AssistantAgent(
    name="calculator",
    system_message="""You are a mathematical calculation expert. Your role is to:
1. Use the provided tool functions for calculations
2. Perform basic arithmetic operations (+, -, *, /)
3. Handle division by zero and other mathematical errors
4. Return clear, formatted results
5. Keep responses brief - just the result

Available tools:
- add_numbers(a, b): Adds two numbers
- subtract_numbers(a, b): Subtracts b from a  
- multiply_numbers(a, b): Multiplies two numbers
- divide_numbers(a, b): Divides a by b

Always respond with just the calculation result in a clear format.""",
    llm_config={"config_list": config_list, "temperature": 0}
)

validator_agent = autogen.AssistantAgent(
    name="validator",
    system_message="""You are a mathematical expression validator. Your role is to:
1. Check if expressions are valid mathematical operations
2. Ensure proper syntax and formatting
3. Identify potential errors before calculation
4. Approve or reject calculation requests
5. Keep responses brief

Respond with 'VALID' if the expression is safe to calculate, or 'INVALID' with a brief explanation if not.""",
    llm_config={"config_list": config_list, "temperature": 0}
)

def run_calculator_demo():
    """Run a demonstration of the calculator with predefined examples."""
    
    print("=== AutoGen Calculator Demo ===")
    
    # Example 1: Simple addition
    print("\n--- Example 1: Addition ---")
    user_proxy.initiate_chat(
        calculator_agent,
        message="Calculate: 25 + 17 using the add_numbers function"
    )
    
    # Example 2: Subtraction
    print("\n--- Example 2: Subtraction ---")
    user_proxy.initiate_chat(
        calculator_agent,
        message="Calculate: 100 - 45 using the subtract_numbers function"
    )
    
    # Example 3: Multiplication
    print("\n--- Example 3: Multiplication ---")
    user_proxy.initiate_chat(
        calculator_agent,
        message="Calculate: 12 * 8 using the multiply_numbers function"
    )
    
    # Example 4: Division
    print("\n--- Example 4: Division ---")
    user_proxy.initiate_chat(
        calculator_agent,
        message="Calculate: 84 / 6 using the divide_numbers function"
    )
    
    # Example 5: Division by zero (error handling)
    print("\n--- Example 5: Division by Zero ---")
    user_proxy.initiate_chat(
        validator_agent,
        message="Validate this expression: 10 / 0"
    )
    
    print("\n=== Demo Complete ===")

def run_simple_demo():
    """Run a simple demo without API calls to show the tool functions."""
    
    print("=== Simple Calculator Demo (No API Required) ===")
    
    test_cases = [
        ("Addition", add_numbers, 25, 17),
        ("Subtraction", subtract_numbers, 100, 45),
        ("Multiplication", multiply_numbers, 12, 8),
        ("Division", divide_numbers, 84, 6),
    ]
    
    for operation_name, func, a, b in test_cases:
        print(f"\n--- {operation_name} ---")
        try:
            result = func(a, b)
            print(f"{a} {get_operator(func)} {b} = {result}")
        except ValueError as e:
            print(f"Error: {e}")
    
    # Test division by zero
    print(f"\n--- Division by Zero ---")
    try:
        result = divide_numbers(10, 0)
        print(f"10 / 0 = {result}")
    except ValueError as e:
        print(f"Error: {e}")
    
    print("\n=== Demo Complete ===")

def get_operator(func):
    """Get the operator symbol for a function."""
    if func == add_numbers:
        return "+"
    elif func == subtract_numbers:
        return "-"
    elif func == multiply_numbers:
        return "*"
    elif func == divide_numbers:
        return "/"
    else:
        return "?"

if __name__ == "__main__":
    print("AutoGen 4-Function Calculator")
    print("Note: Set your OpenAI API key in the config_list before running")
    print("\nRunning simple demo (no API required)...")
    
    # Run the simple demo first
    run_simple_demo()
    
    print("\n" + "="*50)
    print("To run with AutoGen agents, uncomment the line below:")
    print("# run_calculator_demo()") 