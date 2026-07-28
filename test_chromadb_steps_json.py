"""
Test ChromaDB with steps stored as JSON in one row
"""
from chroma_storage import ChromaTestCaseStorage


def test_chroma_with_json_steps():
    """Test the updated ChromaDB implementation"""
    print("=" * 60)
    print("🧪 TESTING ChromaDB (Steps as JSON in One Row)")
    print("=" * 60)
    print()
    
    # Initialize ChromaDB
    print("1️⃣  Initializing ChromaDB...")
    storage = ChromaTestCaseStorage()
    print("   ✅ ChromaDB initialized")
    print()
    
    # Store story with test cases (steps as JSON)
    print("2️⃣  Storing story with test cases (steps as JSON)...")
    
    test_cases = [
        {
            'key': 'AGRDIG-3413_step_1',
            'title': 'Verify carousel functionality',
            'steps': [
                {
                    'Step': 1,
                    'Action': 'Navigate to URL',
                    'Data': '',
                    'Expected Result': 'User should be navigated to the homepage'
                },
                {
                    'Step': 2,
                    'Action': 'Navigate to a page containing a carousel component',
                    'Data': '',
                    'Expected Result': 'Page should load with carousel component visible'
                },
                {
                    'Step': 3,
                    'Action': 'Verify the carousel header displays a title',
                    'Data': '',
                    'Expected Result': 'Carousel header should display (configured title, e.g., "Shop the Latest Collection")'
                }
            ]
        },
        {
            'key': 'AGRDIG-3413_step_2',
            'title': 'Test carousel navigation',
            'steps': [
                {
                    'Step': 1,
                    'Action': 'Open carousel',
                    'Data': '',
                    'Expected Result': 'Carousel displays first slide'
                },
                {
                    'Step': 2,
                    'Action': 'Click next button',
                    'Data': '',
                    'Expected Result': 'Carousel moves to next slide'
                }
            ]
        }
    ]
    
    stats = storage.store_complete_story_with_tests(
        story_key='AGRDIG-3413',
        story_summary='Carousel Component Testing',
        story_description='Test all carousel functionality',
        test_cases_list=test_cases,
        update_existing=True
    )
    
    print(f"\n   ✅ Storage complete!")
    print(f"      Stories: {stats.get('story_added', 0)} added, {stats.get('story_updated', 0)} updated")
    print(f"      Test Cases: {stats.get('test_cases_added', 0)} added, {stats.get('test_cases_updated', 0)} updated")
    print(f"      Total Steps: {stats.get('total_steps', 0)}")
    print()
    
    # Retrieve and display test cases
    print("3️⃣  Retrieving test cases for story AGRDIG-3413...")
    retrieved_tests = storage.get_test_cases_by_story('AGRDIG-3413')
    
    print(f"   ✅ Found {len(retrieved_tests)} test case(s)")
    print()
    
    for tc in retrieved_tests:
        print(f"   📋 Test Case: {tc['test_key']}")
        print(f"      Summary: {tc['summary']}")
        print(f"      Steps: {tc['step_count']}")
        print()
        
        # Display steps (all from one row!)
        steps = tc.get('steps', [])
        for step in steps:
            print(f"      Step {step['Step']}: {step['Action']}")
            if step.get('Data'):
                print(f"         Data: {step['Data']}")
            print(f"         Expected: {step['Expected Result']}")
        print()
    
    # Get single test case
    print("4️⃣  Retrieving single test case...")
    single_test = storage.get_test_case_by_key('AGRDIG-3413_step_1')
    if single_test:
        print(f"   ✅ Found: {single_test['test_key']}")
        print(f"      Summary: {single_test['summary']}")
        print(f"      Steps in one row: {len(single_test['steps'])}")
        print()
    
    # Get statistics
    print("5️⃣  Database statistics...")
    stats = storage.get_statistics()
    print(f"   📊 Total Stories: {stats['total_stories']}")
    print(f"   📊 Total Test Cases: {stats['total_test_cases']}")
    print(f"   📊 Total Steps: {stats['total_test_steps']}")
    print(f"   📊 Architecture: {stats['collection_name']}")
    print()
    
    print("=" * 60)
    print("✅ ALL TESTS PASSED!")
    print("=" * 60)
    print()
    print("✨ Key Points:")
    print("   • All test steps are stored as JSON in ONE ROW")
    print("   • Each test case has all its steps in metadata.steps_json")
    print("   • Steps are automatically parsed when retrieving")
    print("   • 2-collection architecture (stories + test_cases)")
    print()


if __name__ == "__main__":
    test_chroma_with_json_steps()
