#!/usr/bin/env python3

import re
from typing import Dict, Any, Tuple

class CalculatorAgent:
    """Agent responsible for performing mathematical calculations."""
    
    def __init__(self, name: str):
        self.name = name
    
    def process(self, message: str) -> str:
        """Process calculation requests."""
        try:
            # Extract mathematical expression
            expression = message.replace("Calculate:", "").replace("calculate:", "").strip()
            
            # Validate expression
            if not self._is_valid_expression(expression):
                return f"INVALID: Expression '{expression}' contains invalid characters"
            
            # Perform calculation
            result = eval(expression)
            return f"Result: {expression} = {result}"
            
        except ZeroDivisionError:
            return "ERROR: Division by zero is not allowed"
        except Exception as e:
            return f"ERROR: {str(e)}"
    
    def _is_valid_expression(self, expr: str) -> bool:
        """Validate that expression only contains safe mathematical characters."""
        # Allow only numbers, basic operators, spaces, and parentheses
        pattern = r'^[\d\s\+\-\*\/\(\)\.]+$'
        return bool(re.match(pattern, expr))

class ValidatorAgent:
    """Agent responsible for validating mathematical expressions."""
    
    def __init__(self, name: str):
        self.name = name
    
    def process(self, message: str) -> str:
        """Validate mathematical expressions."""
        try:
            # Extract expression from message
            if "validate" in message.lower():
                expression = message.split(":")[-1].strip()
            else:
                expression = message.strip()
            
            # Check for division by zero
            if "/ 0" in expression or "/0" in expression:
                return "INVALID: Division by zero detected"
            
            # Check for valid characters
            pattern = r'^[\d\s\+\-\*\/\(\)\.]+$'
            if not re.match(pattern, expression):
                return "INVALID: Expression contains invalid characters"
            
            # Check for balanced parentheses
            if not self._check_balanced_parentheses(expression):
                return "INVALID: Unbalanced parentheses"
            
            return "VALID"
            
        except Exception as e:
            return f"INVALID: {str(e)}"
    
    def _check_balanced_parentheses(self, expr: str) -> bool:
        """Check if parentheses are balanced."""
        stack = []
        for char in expr:
            if char == '(':
                stack.append(char)
            elif char == ')':
                if not stack:
                    return False
                stack.pop()
        return len(stack) == 0

class UserProxyAgent:
    """Agent that coordinates between other agents."""
    
    def __init__(self, name: str):
        self.name = name
        self.agents = {}
    
    def register_agent(self, agent):
        """Register an agent for communication."""
        self.agents[agent.name] = agent
    
    def send_message(self, agent_name: str, message: str) -> str:
        """Send a message to a specific agent."""
        if agent_name in self.agents:
            return self.agents[agent_name].process(message)
        else:
            return f"ERROR: Agent '{agent_name}' not found"

def create_calculator_system():
    """Create and configure the calculator system with multiple agents."""
    
    # Create agents
    user_proxy = UserProxyAgent("user_proxy")
    calculator = CalculatorAgent("calculator")
    validator = ValidatorAgent("validator")
    
    # Register agents
    user_proxy.register_agent(calculator)
    user_proxy.register_agent(validator)
    
    return user_proxy

def run_calculator_demo():
    """Run a demonstration of the AutoGen-style calculator."""
    
    print("=== AutoGen-Style 4-Function Calculator ===")
    print("Operations: +, -, *, /")
    print("-" * 50)
    
    # Create the system
    system = create_calculator_system()
    
    # Test calculations
    test_cases = [
        ("25 + 17", "Calculate: 25 + 17"),
        ("100 - 45", "Calculate: 100 - 45"),
        ("12 * 8", "Calculate: 12 * 8"),
        ("84 / 6", "Calculate: 84 / 6"),
        ("10 / 0", "Calculate: 10 / 0"),  # Should fail
        ("5 + 3 * 2", "Calculate: 5 + 3 * 2"),
        ("(10 + 5) * 2", "Calculate: (10 + 5) * 2"),
        ("abc + 123", "Calculate: abc + 123"),  # Should fail
    ]
    
    for expression, message in test_cases:
        print(f"\n--- Testing: {expression} ---")
        
        # Step 1: Validate the expression
        print("1. Validation:")
        validation_result = system.send_message("validator", f"Validate this expression: {expression}")
        print(f"   {validation_result}")
        
        # Step 2: Calculate if valid
        if "VALID" in validation_result:
            print("2. Calculation:")
            calculation_result = system.send_message("calculator", message)
            print(f"   {calculation_result}")
        else:
            print("2. Calculation: Skipped due to validation failure")
        
        print("-" * 50)
    
    print("\n=== Demo Complete ===")

def interactive_calculator():
    """Run an interactive calculator session."""
    
    print("=== Interactive AutoGen Calculator ===")
    print("Type 'quit' to exit")
    print("-" * 40)
    
    system = create_calculator_system()
    
    while True:
        try:
            user_input = input("\nEnter calculation: ").strip()
            
            if user_input.lower() == 'quit':
                print("Calculator terminated.")
                break
            
            if not user_input:
                continue
            
            # Validate first
            validation_result = system.send_message("validator", f"Validate this expression: {user_input}")
            print(f"Validation: {validation_result}")
            
            if "VALID" in validation_result:
                calculation_result = system.send_message("calculator", f"Calculate: {user_input}")
                print(f"Result: {calculation_result}")
            else:
                print("Calculation skipped due to validation failure.")
                
        except KeyboardInterrupt:
            print("\nCalculator terminated.")
            break
        except Exception as e:
            print(f"Error: {e}")

if __name__ == "__main__":
    print("AutoGen-Style 4-Function Calculator")
    print("This demonstrates multi-agent communication without requiring API keys")
    
    # Run the demo
    run_calculator_demo()
    
    # Uncomment the line below to run interactive mode
    # interactive_calculator() 