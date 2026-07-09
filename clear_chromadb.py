"""
Clear all data from ChromaDB
"""
from chroma_storage import ChromaTestCaseStorage

print("Clearing ChromaDB...")
storage = ChromaTestCaseStorage()

try:
    all_ids = storage.collection.get()['ids']
    if all_ids:
        storage.collection.delete(ids=all_ids)
        print(f"✅ Deleted {len(all_ids)} test cases from ChromaDB")
    else:
        print("✅ ChromaDB is already empty")
except Exception as e:
    print(f"❌ Error: {e}")
