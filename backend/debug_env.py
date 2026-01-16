import sys
import os

print(f"Executable: {sys.executable}")
print(f"CWD: {os.getcwd()}")
print("Sys Path:")
for p in sys.path:
    print(f"  {p}")

try:
    import mediapipe as mp
    print(f"Mediapipe File: {mp.__file__}")
    print(f"Dir MP: {dir(mp)}")
    
    try:
        import mediapipe.solutions
        print("Import mediapipe.solutions: SUCCESS")
    except ImportError as e:
        print(f"Import mediapipe.solutions: FAIL - {e}")

    if hasattr(mp, 'solutions'):
        print("mp.solutions: EXISTS")
    else:
        print("mp.solutions: MISSING")

except ImportError as e:
    print(f"Mediapipe Import: FAIL - {e}")
