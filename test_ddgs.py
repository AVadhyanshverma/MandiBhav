from ddgs import DDGS

try:
    with DDGS() as ddgs:
        results = list(ddgs.text("How to grow mushrooms! India", max_results=30))
        print(f"Results count: {len(results)}")
        if results:
            print(results[0])
except Exception as e:
    print(f"Error: {e}")
