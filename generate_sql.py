"""Compatibility CLI; uses the shared clarification and read-only query flow."""
from clarification_engine import ask_question

def ask_sql(question: str):
    return ask_question(question)

if __name__ == "__main__":
    ask_sql(input("Ask your store data: "))
