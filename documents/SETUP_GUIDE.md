# 🚀 Quick Setup Guide

## Step-by-Step Installation

### 1. Install Python Dependencies

```bash
pip install -r requirements.txt
```

This will install:
- `streamlit` - Web UI framework
- `requests` - For Jira API calls
- `pandas` - Data manipulation
- `python-dotenv` - Environment variable management
- `openai` - Azure GPT integration (for future use)

### 2. Configure Jira Credentials

#### Option A: Using .env file (Recommended)

1. Copy the example file:
   ```bash
   cp .env.example .env
   ```

2. Edit `.env` and add your credentials:
   ```env
   JIRA_BASE_URL=https://your-domain.atlassian.net
   JIRA_EMAIL=your-email@example.com
   JIRA_API_TOKEN=your-api-token-here
   ```

#### Option B: Using the UI
- You can also enter credentials directly in the app's sidebar

### 3. Get Your Jira API Token

1. Go to: https://id.atlassian.com/manage-profile/security/api-tokens
2. Click **"Create API token"**
3. Give it a name (e.g., "Test Case Generator")
4. Copy the token immediately (you won't see it again!)
5. Paste it in your `.env` file

### 4. Run the Application

#### Windows:
```bash
run.bat
```

Or manually:
```bash
streamlit run app.py
```

#### macOS/Linux:
```bash
chmod +x run.sh
./run.sh
```

Or manually:
```bash
streamlit run app.py
```

### 5. Access the Application

The app will automatically open in your browser at:
```
http://localhost:8501
```

## 🎯 Quick Start Guide

### Fetch Sprint Stories

1. Click on the **"Sprint Stories"** tab
2. Enter your Sprint ID (you can find this in Jira)
3. Click **"Fetch Sprint Stories"**
4. Use the filters to narrow down results:
   - Filter by Type (Story, Bug, Task, etc.)
   - Filter by Status (To Do, In Progress, Done, etc.)
   - Filter by Priority (High, Medium, Low)

### View Story Details

1. Click on the **"Story Details"** tab
2. Enter an Issue Key (e.g., `PROJ-123`)
3. Click **"Fetch Story Details"**
4. View:
   - Title and summary
   - Description
   - Acceptance criteria (if available)
   - Metadata (assignee, reporter, dates, etc.)
   - Labels and components

### Advanced JQL Search

1. Click on the **"Advanced Search"** tab
2. Select a JQL template or write your own
3. Adjust max results slider
4. Click **"Search"**

**Example JQL Queries:**
```jql
# All open stories
type = Story AND status != Done

# My assigned issues
assignee = currentUser()

# Recent updates
updated >= -7d ORDER BY updated DESC

# Sprint issues
sprint = 123 AND type = Story
```

## 🔍 Finding Your Sprint ID

### Method 1: From Jira URL
When viewing a sprint in Jira, look at the URL:
```
https://your-domain.atlassian.net/jira/software/projects/PROJ/boards/1/sprint/42
                                                                              ^^
                                                                        Sprint ID
```

### Method 2: Using the App
Once you have board access, you can use advanced search:
```jql
sprint in openSprints()
```

## ⚙️ Configuration Options

### Environment Variables

| Variable | Description | Required |
|----------|-------------|----------|
| `JIRA_BASE_URL` | Your Jira instance URL | Yes |
| `JIRA_EMAIL` | Your Jira account email | Yes |
| `JIRA_API_TOKEN` | Your Jira API token | Yes |
| `AZURE_OPENAI_API_KEY` | Azure OpenAI API key | No (future) |
| `AZURE_OPENAI_ENDPOINT` | Azure OpenAI endpoint | No (future) |
| `AZURE_OPENAI_DEPLOYMENT_NAME` | Model deployment name | No (future) |

## 🐛 Troubleshooting

### Issue: "Connection Failed"
- ✅ Verify your Jira URL is correct (no trailing slash)
- ✅ Check your email matches your Jira account
- ✅ Ensure your API token is valid

### Issue: "Sprint Not Found"
- ✅ Verify the sprint ID is correct
- ✅ Check you have permission to view the sprint
- ✅ Ensure the sprint exists in your Jira instance

### Issue: "No Data Displayed"
- ✅ Check that the sprint/issue contains data
- ✅ Verify your filters aren't too restrictive
- ✅ Check browser console for errors

## 🔐 Security Best Practices

1. **Never commit `.env` file** - It's already in `.gitignore`
2. **Rotate API tokens regularly** - Generate new tokens periodically
3. **Use read-only tokens** - If possible, limit token permissions
4. **Keep dependencies updated** - Run `pip install --upgrade -r requirements.txt`

## 📞 Support

For issues or questions:
1. Check the [README.md](README.md) for detailed documentation
2. Review [Jira API Documentation](https://developer.atlassian.com/cloud/jira/)
3. Check [Streamlit Documentation](https://docs.streamlit.io/)

## 🎉 Next Steps

Once you have the basic app running:
1. Test fetching sprint stories
2. Explore JQL search capabilities
3. Familiarize yourself with the UI
4. Ready for AI integration when needed!
