"""Compatibility benchmark entry point. Run --live only with a configured Groq key."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).parent/"tests"))
from benchmark_hybrid import main

if __name__=="__main__":
    main()
