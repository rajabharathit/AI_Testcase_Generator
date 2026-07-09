# Xray Integration Backup Files

## Purpose
This folder contains backup copies of Xray-related files that were removed from the active codebase.

## Files Backed Up
- `test_case_extractor.py` - Jira/Xray test case extraction module
- `xray_client.py` - Xray Cloud API client

## Why Removed?
These files were part of the original Jira/Xray integration for extracting test cases from Jira Test Sets and Test Executions. They are no longer needed because:
- The application now uses **Azure DevOps** for test case extraction
- The Xray functionality was hidden from the UI
- These files were not being used

## Backup Date
2026-07-09

## Restoration
If you need to restore Xray functionality in the future:
1. Copy these files back to the root directory
2. Update the UI to include the "Extract Test Cases" tab
3. Ensure `.env` has Xray credentials configured

## Related Configuration
The `.env` file still contains placeholders for Xray credentials:
```env
XRAY_CLIENT_ID=
XRAY_CLIENT_SECRET=
```

These can be populated if Xray integration is needed again.
