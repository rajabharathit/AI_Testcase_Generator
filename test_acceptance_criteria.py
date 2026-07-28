"""
Test script to verify acceptance criteria storage in ChromaDB
"""
from chroma_storage import ChromaTestCaseStorage

def test_acceptance_criteria():
    print("=" * 80)
    print("🧪 Testing Acceptance Criteria Storage in ChromaDB")
    print("=" * 80)
    print()
    
    # Initialize ChromaDB
    storage = ChromaTestCaseStorage()
    
    # Test data with acceptance criteria
    story_key = "AGRDIG-2953"
    story_summary = "* [AN | 3.0 Migration | Content] 3.0 Carousel"
    
    # Combined description with acceptance criteria (as stored by app.py)
    story_description = """Description:
As a customer browsing the Ashley Furniture website
I want to easily swipe or click through a horizontal list of related content
So that I can discover more options, collections, or features without having to scroll down a long page.

Acceptance Criteria:
• Component displays a Header section containing an optional Title (e.g., "Shop the Larce Collection")
• Header supports an optional "Shop All" link positioned next to the title
• Navigation controls (Left and Right arrows) display in the top-right corner of the header area on desktop/tablet viewports
• Items are displayed in a single horizontal row
• Spacing/gaps between child items follow design system tokens and adjust responsively
• The right edge of the carousel displays a "peek" effect (showing a partial card cut off by the screen edge) to visually indicate that more content is available to scroll, especially on mobile viewports
• Component can be added to any AN page"""
    
    # Store the story
    print("📝 Storing story with acceptance criteria...")
    result = storage.store_story(
        story_key=story_key,
        summary=story_summary,
        description=story_description,
        test_case_count=2,
        update_existing=True
    )
    print(f"   ✅ Story {result['action']}: {story_key}")
    print()
    
    # Retrieve the story
    print("📖 Retrieving stored story...")
    stories = storage.get_all_stories()
    
    found_story = None
    for story in stories:
        if story['story_key'] == story_key:
            found_story = story
            break
    
    if found_story:
        print(f"   ✅ Story found: {story_key}")
        print()
        print("   📋 Story Details:")
        print(f"      Story Key: {found_story['story_key']}")
        print(f"      Title: {found_story['title']}")
        print()
        print(f"      Description:")
        print(f"      {found_story['description']}")
        print()
        print(f"      Acceptance Criteria:")
        ac = found_story['acceptance_criteria']
        if ac:
            print(f"      {ac}")
            print()
            print(f"   ✅ Acceptance Criteria Length: {len(ac)} characters")
            
            # Count bullet points
            bullet_count = ac.count('•')
            print(f"   ✅ Number of criteria points: {bullet_count}")
        else:
            print(f"      ❌ NO ACCEPTANCE CRITERIA FOUND!")
        print()
    else:
        print(f"   ❌ Story not found!")
        print()
    
    print("=" * 80)
    print("📊 Summary")
    print("=" * 80)
    
    if found_story and found_story['acceptance_criteria']:
        print("✅ Acceptance Criteria is being stored correctly!")
        print()
        print("How it works:")
        print("1. app.py combines description and AC:")
        print('   full_description = f"Description:\\n{story_description}\\n\\nAcceptance Criteria:\\n{story_acceptance_criteria}"')
        print()
        print("2. chroma_storage.py parses it:")
        print('   if "Description:" in description and "Acceptance Criteria:" in description:')
        print('       parts = description.split("Acceptance Criteria:")')
        print('       acceptance_criteria = parts[1].strip()')
        print()
        print("3. Stores in ChromaDB metadata:")
        print('   metadata = {')
        print('       "acceptance_criteria": acceptance_criteria')
        print('   }')
        print()
        print("4. ChromaDB Viewer displays it in the table!")
    else:
        print("❌ Acceptance Criteria storage issue detected!")
        print()
        print("Troubleshooting:")
        print("1. Check if story_description contains 'Description:' and 'Acceptance Criteria:' markers")
        print("2. Check if the acceptance criteria text is being passed from app.py")
        print("3. Check if the parsing logic in chroma_storage.py is working")
    
    print("=" * 80)

if __name__ == "__main__":
    test_acceptance_criteria()
