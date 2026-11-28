import sys
import os

from ai_core.main_logic import yuna_stream

def test():
    print("Starting stream test...")
    stream = yuna_stream("hello yuna", "chat", "test_session")
    for chunk in stream:
        print(chunk, end="")
    print("\nStream finished.")

if __name__ == "__main__":
    test()
