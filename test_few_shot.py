# test_few_shot.py (project root)
from app.examples.few_shot_loader import load_examples
from app.agent.sql_guardrails import check_sql


def test_examples_pass_guardrails():
    failures = []
    for ex in load_examples():
        result = check_sql(ex.sql)
        if not result.valid:
            failures.append((ex.id, result.errors))
    assert not failures, failures

if __name__ == "__main__":
    test_examples_pass_guardrails()
    print("All few-shot examples pass guardrails.")
