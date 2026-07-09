# Xray API Setup Guide

## Why Xray API is Required

To fetch test cases from Test Sets and Test Executions in Jira, you need **Xray Cloud API** credentials. Standard Jira APIs cannot access:
- Test associations (which tests belong to a Test Set/Execution)
- **Test Steps** (Action, Data, Expected Result)
- Test execution details

These are stored in Xray's internal database and are only accessible via Xray Cloud API.

## How to Get Xray API Credentials

### Step 1: Access Xray API Keys Settings

1. Log into Jira: https://ashley-furniture-team.atlassian.net
2. Go to **Settings (⚙️)** → **Apps** → **Xray Settings** → **API Keys**
   
   Or directly visit:
   ```
   https://ashley-furniture-team.atlassian.net/plugins/servlet/ac/com.xpandit.plugins.xray/settings-page
   ```

### Step 2: Create API Key

1. Click **"Create API Key"**
2. Give it a name: `Test Case Generator`
3. Click **"Create"**
4. Copy the **Client ID** and **Client Secret**
   
   ⚠️ **Important**: Save these credentials immediately - you won't be able to see the Client Secret again!

### Step 3: Add Credentials to `.env` File

Open the `.env` file and add your Xray credentials:

```env
# Xray Cloud API Configuration
XRAY_CLIENT_ID=your_client_id_here
XRAY_CLIENT_SECRET=your_client_secret_here
```

### Step 4: Restart the Application

```bash
streamlit run app.py
```

## Usage

Once Xray API is configured:

1. Go to **"Extract Test Cases"** tab
2. Enter a **Test Set** (e.g., `EAG-3174`) or **Test Execution** (e.g., `EAG-3208`)
3. Click **"Fetch Test Cases"**
4. The system will automatically fetch all linked test cases via Xray API
5. Click **"Export to Excel"** to download

## Manual Alternative

If Xray API credentials are not available, you can still use manual input:

1. Expand **"Manual Input"** section
2. Enter test case keys (one per line):
   ```
   EAG-3189
   EAG-3190
   EAG-3191
   ```
3. Click **"Fetch Test Cases"**

## Troubleshooting

### Error: "Xray authentication failed"
- Verify Client ID and Client Secret are correct in `.env`
- Check that the API key is not expired or revoked
- Ensure there are no extra spaces in the credentials

### Error: "No test cases found"
- Verify the Test Set/Test Execution ID is correct
- Check that the Test Set/Test Execution has test cases linked in Jira
- Ensure your Jira account has permission to view the tests

## API Documentation

For more information about Xray Cloud API:
- [Xray Authentication - REST](https://docs.getxray.app/display/XRAYCLOUD/Authentication+-+REST+v2)
- [Xray GraphQL API](https://docs.getxray.app/display/XRAYCLOUD/GraphQL+API)
