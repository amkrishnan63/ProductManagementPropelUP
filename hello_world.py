#!/usr/bin/env python3

def calculate_fibonacci(n):
    """Calculate the nth Fibonacci number using recursion with memoization."""
    memo = {}
    
    def fib(n):
        if n in memo:
            return memo[n]
        if n <= 1:
            return n
        memo[n] = fib(n-1) + fib(n-2)
        return memo[n]
    
    return fib(n)

def analyze_numbers(numbers):
    """Analyze a list of numbers and return statistics."""
    if not numbers:
        return "No numbers to analyze"
    
    stats = {
        'sum': sum(numbers),
        'average': sum(numbers) / len(numbers),
        'min': min(numbers),
        'max': max(numbers),
        'count': len(numbers)
    }
    
    # Find even and odd numbers
    even_numbers = [num for num in numbers if num % 2 == 0]
    odd_numbers = [num for num in numbers if num % 2 != 0]
    
    stats['even_count'] = len(even_numbers)
    stats['odd_count'] = len(odd_numbers)
    
    return stats

def main():
    print("=== Advanced Python Program ===")
    
    # Demonstrate Fibonacci calculation
    print(f"Fibonacci(10) = {calculate_fibonacci(10)}")
    
    # Demonstrate number analysis
    sample_numbers = [3, 7, 12, 5, 8, 15, 2, 9, 11, 6]
    print(f"\nAnalyzing numbers: {sample_numbers}")
    
    stats = analyze_numbers(sample_numbers)
    for key, value in stats.items():
        print(f"{key.capitalize()}: {value}")
    
    # Demonstrate string manipulation
    message = "hello world"
    print(f"\nOriginal message: {message}")
    print(f"Uppercase: {message.upper()}")
    print(f"Title case: {message.title()}")
    print(f"Reversed: {message[::-1]}")
    
    # Demonstrate list comprehension and filtering
    squares = [x**2 for x in range(1, 11)]
    print(f"\nSquares of 1-10: {squares}")
    
    # Demonstrate dictionary comprehension
    word_lengths = {word: len(word) for word in message.split()}
    print(f"Word lengths: {word_lengths}")

if __name__ == "__main__":
    main()