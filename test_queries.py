"""
test_queries.py — Part E: Run all 9 test queries and document results
"""
import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "src"))

from rag_local import run_rag

TEST_QUERIES = [
    "What are the total AWS costs broken down by service?",
    "What are the total Azure costs broken down by service?",
    "Compare storage costs between AWS and Azure",
    "Which region has the highest total cloud spend?",
    "Show me the monthly cost trend for compute services",
    "Which service has the highest cost per unit of usage?",
    "Which accounts or subscriptions have the highest spend?",
    "What are the top 3 cost optimization opportunities?",
    "What is the total multi-cloud spend and how is it distributed between AWS and Azure?",
]

def run_all_tests(output_file: str = "test_results.txt"):
    results = []
    for i, query in enumerate(TEST_QUERIES, 1):
        print(f"\n{'='*70}")
        print(f"Query {i}/9: {query}")
        print('='*70)
        try:
            result = run_rag(query, verbose=True)
            entry = {
                "query_num": i,
                "query": query,
                "answer": result["answer"],
                "context_snippet": result["context"][:800],
                "intent": result["intent"],
                "vector_hits": len([r for r in result["vector_results"] if "error" not in r]),
            }
            print(f"\n[OK] Answer:\n{result['answer'][:400]}...")
        except Exception as e:
            entry = {
                "query_num": i,
                "query": query,
                "answer": f"ERROR: {e}",
                "context_snippet": "",
                "intent": {},
                "vector_hits": 0,
            }
            print(f"[ERR] Error: {e}")
        results.append(entry)

    # Save to file
    with open(output_file, "w", encoding="utf-8") as f:
        f.write("=" * 80 + "\n")
        f.write("CLOUD COST KNOWLEDGE BASE — TEST QUERY RESULTS\n")
        f.write("Assignment 4, Part E\n")
        f.write("=" * 80 + "\n\n")

        for entry in results:
            f.write(f"\n{'─'*70}\n")
            f.write(f"Query {entry['query_num']}: {entry['query']}\n")
            f.write(f"{'─'*70}\n\n")
            f.write(f"[Intent]: {list(entry['intent'].get('intents', {}).keys())}\n")
            f.write(f"[Hits]: {entry['vector_hits']} semantically similar records\n\n")
            f.write("[Context]:\n")
            f.write(entry["context_snippet"])
            f.write("[Answer]:\n")
            f.write(entry["answer"])
            f.write("\n\n")

    print(f"\n\n[DONE] All 9 queries completed. Results saved to: {output_file}")
    return results


if __name__ == "__main__":
    run_all_tests()
