"""
Test script to verify steps storage as STRING in ChromaDB
"""
from chroma_storage import ChromaTestCaseStorage

def test_steps_as_string():
    print("=" * 80)
    print("🧪 Testing Steps Storage as STRING in ChromaDB")
    print("=" * 80)
    print()
    
    # Initialize ChromaDB
    storage = ChromaTestCaseStorage()
    
    # Test data
    story_key = "AGRDIG-2953"
    story_summary = "* [AN | 3.0 Migration | Content] 3.0 Carousel"
    story_description = "Description:\nCarousel component testing\n\nAcceptance Criteria:\nTest all features"
    
    test_cases = [
        {
            'key': 'AGRDIG-2953_TC001',
            'title': 'Verify carousel functionality',
            'steps': [
                {
                    'Step': 1,
                    'Action': 'Navigate to URL',
                    'Data': 'https://example.com',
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
                    'Data': 'Check header text',
                    'Expected Result': 'Carousel header should display configured title'
                }
            ]
        }
    ]
    
    # Store the test case
    print("📝 Storing test case with steps as STRING...")
    result = storage.store_complete_story_with_tests(
        story_key=story_key,
        story_summary=story_summary,
        story_description=story_description,
        test_cases_list=test_cases,
        update_existing=True
    )
    print()
    print(f"   ✅ Storage complete!")
    print(f"      Stories: {result.get('story_added', 0)} added")
    print(f"      Test Cases: {result.get('test_cases_added', 0)} added")
    print(f"      Total Steps: {result.get('total_steps', 0)}")
    print()
    
    # Retrieve the test case
    print("📖 Retrieving test case...")
    test_case = storage.get_test_case_by_key('AGRDIG-2953_TC001')
    
    if test_case:
        print(f"   ✅ Test case found: {test_case['test_key']}")
        print()
        
        # Display the STRING format
        print("=" * 80)
        print("📋 STEPS AS STRING FORMAT:")
        print("=" * 80)
        print()
        print(test_case['steps_string'])
        print()
        print("=" * 80)
        print()
        
        # Also show that JSON format is still available
        print("📦 STEPS AS JSON (for programmatic access):")
        print("=" * 80)
        steps = test_case['steps']
        for step in steps:
            print(f"  Step {step['Step']}:")
            print(f"    Action: {step['Action']}")
            if step.get('Data'):
                print(f"    Data: {step['Data']}")
            print(f"    Expected: {step['Expected Result']}")
            print()
        print("=" * 80)
        print()
        
        # Show storage details
        print("💾 STORAGE FORMAT IN ChromaDB:")
        print("=" * 80)
        print("Metadata fields:")
        print(f"  • test_key: {test_case['test_key']}")
        print(f"  • story_key: {test_case['story_key']}")
        print(f"  • summary: {test_case['summary']}")
        print(f"  • step_count: {test_case['step_count']}")
        print(f"  • steps_string: <--- ALL STEPS AS FORMATTED STRING")
        print(f"  • steps_json: <--- Also kept for backward compatibility")
        print("=" * 80)
        print()
        
    else:
        print("   ❌ Test case not found!")
        print()
    
    print("=" * 80)
    print("✅ Summary")
    print("=" * 80)
    print()
    print("Storage Format:")
    print("  • Steps are stored as FORMATTED STRING in 'steps_string' field")
    print("  • Also stored as JSON in 'steps_json' for programmatic access")
    print("  • Both formats available when retrieving test cases")
    print()
    print("String Format Example:")
    print("  Step 1:")
    print("    Action: Navigate to URL")
    print("    Data: https://example.com")
    print("    Expected Result: User should be navigated to the homepage")
    print()
    print("  Step 2:")
    print("    Action: Navigate to a page containing a carousel component")
    print("    Expected Result: Page should load with carousel component visible")
    print()
    print("Benefits:")
    print("  ✅ Human-readable string format")
    print("  ✅ Easy to display in UI")
    print("  ✅ JSON format still available for programmatic use")
    print("  ✅ All steps in ONE ROW")
    print()
    print("=" * 80)

if __name__ == "__main__":
    test_steps_as_string()
