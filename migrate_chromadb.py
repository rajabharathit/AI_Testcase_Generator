"""
ChromaDB Migration Script
Backup old database and prepare for new 3-collection architecture
"""
import os
import shutil
from datetime import datetime

def migrate_chromadb():
    """Migrate from old single-collection to new 3-collection architecture"""
    
    old_db_path = "./chroma_db"
    backup_path = f"./chroma_db_backup_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
    
    print("="*80)
    print("ChromaDB Migration to 3-Collection Architecture")
    print("="*80)
    
    # Check if old database exists
    if os.path.exists(old_db_path):
        print(f"\n✓ Found existing ChromaDB at: {old_db_path}")
        
        # Create backup
        try:
            print(f"📦 Creating backup at: {backup_path}")
            shutil.copytree(old_db_path, backup_path)
            print(f"✅ Backup created successfully!")
        except Exception as e:
            print(f"❌ Error creating backup: {e}")
            return False
        
        # Remove old database
        try:
            print(f"\n🗑️ Removing old database...")
            shutil.rmtree(old_db_path)
            print(f"✅ Old database removed!")
        except Exception as e:
            print(f"❌ Error removing old database: {e}")
            return False
        
        print(f"\n{'='*80}")
        print(f"✅ Migration Complete!")
        print(f"{'='*80}")
        print(f"\n📌 IMPORTANT:")
        print(f"   • Old database backed up to: {backup_path}")
        print(f"   • New 3-collection architecture ready")
        print(f"   • Please re-fetch and store your test cases")
        print(f"\n🔄 Next Steps:")
        print(f"   1. Run the app: streamlit run app.py")
        print(f"   2. Fetch test cases from Xray")
        print(f"   3. Store in ChromaDB (new 3-collection format)")
        print(f"   4. View in ChromaDB Viewer (3 tabs: Stories, Test Cases, Steps)")
        print(f"\n{'='*80}\n")
        
        return True
    else:
        print(f"\n✓ No existing database found")
        print(f"✓ New 3-collection architecture will be created on first use")
        print(f"\n{'='*80}\n")
        return True

if __name__ == "__main__":
    migrate_chromadb()
