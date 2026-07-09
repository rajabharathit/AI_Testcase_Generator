# Jira Test Case Generator

A powerful Streamlit application for retrieving Jira stories, viewing detailed information, and preparing for AI-powered test case generation using Azure OpenAI.

---

## Features

### Current Features
- **Jira Cloud Integration**: Connect securely using API tokens
- **Sprint Stories**: Fetch and filter stories by sprint ID
- **Story Details**: View comprehensive story information including:
  - Title, Description, Acceptance Criteria
  - Status, Priority, Assignee
  - Labels, Components, Sprint info
- **Label Search**: Find all stories with specific labels
  - Advanced filtering by Type, Status, Priority
  - Support for all issue types (Story, Bug, Sub-task, etc.)
  - Pagination support for large result sets (500+ stories)
  - Export results to CSV
- **Advanced Search**: Use JQL queries for complex searches
- **Clean UI**: Professional interface without symbols or emojis

### Coming Soon
- AI-powered test case generation using Azure OpenAI
- RAG-based similar story analysis
- Bulk test case generation

---

## Prerequisites

- Python 3.8 or higher
- Jira Cloud account with API access
- Azure OpenAI account (for future test case generation)

---

## Installation

### 1. Clone the repository
```bash
git clone <repository-url>
cd Jira-testcase-generation
```

### 2. Install dependencies
```bash
pip install -r requirements.txt
```

### 3. Configure environment variables

Create a `.env` file in the project root:

```env
# Jira Configuration
JIRA_BASE_URL=https://your-company.atlassian.net
JIRA_EMAIL=your-email@company.com

JIRA_API_TOKEN=your-jira-api-token
# Azure OpenAI Configuration (for future use)
AZURE_OPENAI_ENDPOINT=https://your-resource.openai.azure.com/
AZURE_OPENAI_API_KEY=your-azure-openai-key
AZURE_OPENAI_DEPLOYMENT_NAME=your-deployment-name
```

#### How to get Jira API Token:
1. Go to [Atlassian Account Settings](https://id.atlassian.com/manage-profile/security/api-tokens)
2. Click "Create API token"
3. Give it a label (e.g., "Test Case Generator")
4. Copy the token and paste it in `.env` file

---

## How to Run

### Option 1: Using Python directly
```bash
python -m streamlit run app.py
```

### Option 2: Using the batch file (Windows)
```bash
.\run.bat
```

### Option 3: Using custom port
```bash
streamlit run app.py --server.port 8502
```

The application will open in your default browser at `http://localhost:8501`

---

## Usage Guide

### 1. Initial Setup
- Open the application
- Configure Jira credentials in the **sidebar**:
  - Jira Base URL
  - Email
  - API Token
- Click "Connect to Jira"
- You should see "Connected to Jira successfully!"

### 2. Sprint Stories Tab
- Enter a Sprint ID (numeric, e.g., 123)
- Click "Fetch Sprint Stories"
- Use filters to narrow down results:
  - Type (Story, Bug, Task, etc.)
  - Status (To Do, In Progress, Done, etc.)
  - Priority (Highest, High, Medium, Low)
- Click on any story to view details

### 3. Story Details Tab
- Enter an issue key (e.g., PROJ-123)
- Click "Fetch Story Details"
- View:
  - Story title and description
  - Acceptance criteria (auto-detected)
  - Status, priority, assignee
  - Labels, components, sprint
  - Additional metadata

### 4. Search by Label Tab
**Most Powerful Feature!**

- Enter a label name (e.g., "Luxe", "estimate")
- Optionally expand "Advanced Options":
  - Select issue types to include
  - Set max results (default: 500)
- Click "Search by Label"
- View results in interactive table
- Apply real-time filters:
  - Filter by Type
  - Filter by Status
  - Filter by Priority
- See "Showing X of Y results"
- Click "Export to CSV" to download results

**Features:**
- Automatic pagination (fetches all results up to max limit)
- Supports 500+ stories
- Multiple issue types (Story, Bug, Sub-task, Test Execution, etc.)
- Fast search using Jira Cloud API v3

### 5. Advanced Search Tab
- Use JQL (Jira Query Language) for complex queries
- Choose from predefined templates:
  - All Stories in Current Sprint
  - My Open Issues
  - Recently Updated
  - High Priority Bugs
  - Custom Query
- Set max results
- Click "Search"
- View results in table format

---

## Project Structure

```
Jira-testcase-generation/
├── app.py                 # Main Streamlit application
├── jira_service.py        # Jira API integration
├── config.py              # Configuration management
├── requirements.txt       # Python dependencies
├── .env                   # Environment variables (create this)
├── run.bat               # Windows batch file to run app
└── README.md             # This file
```

---

## Key Technologies

- **Streamlit**: Web UI framework
- **Jira REST API v3**: Issue retrieval and search
- **Python Requests**: HTTP client
- **Pandas**: Data manipulation and display
- **Python-dotenv**: Environment configuration

---

## API Endpoints Used

- `/rest/api/3/issue/{issueKey}` - Get issue details
- `/rest/api/3/search/jql` - Search with JQL (POST)
- `/rest/agile/1.0/sprint/{sprintId}/issue` - Get sprint issues

---

## Troubleshooting

### Connection Issues
**Problem**: "Connection failed: 401 Unauthorized"
- **Solution**: Check your API token is correct and not expired
- Generate a new token if needed

**Problem**: "Connection failed: 403 Forbidden"
- **Solution**: Ensure your email has access to the Jira instance

### Search Issues
**Problem**: "No results found" when searching by label
- **Solution**:
  - Verify the label exists in Jira
  - Check Advanced Options - ensure correct issue types are selected
  - Try searching in Jira directly with JQL: `labels = "YourLabel"`

**Problem**: "Only getting 100 results"
- **Solution**:
  - Click "Clear Search" button
  - Expand Advanced Options
  - Increase Max Results slider
  - Click "Search by Label" again

### Performance Issues
**Problem**: Search is slow
- **Solution**:
  - Reduce Max Results if you don't need all stories
  - Use filters to narrow results
  - Jira API has rate limits - avoid too frequent requests

---

## Limitations

- Jira Cloud API has a rate limit (varies by plan)
- Maximum 1000 results per search (Jira API limit)
- Requires network connectivity to Jira Cloud
- Some custom fields may not be automatically detected

---

## Future Enhancements

### Phase 1: Basic Test Case Generation
- Generate test cases from a single story
- Use Azure OpenAI for generation
- Export test cases to various formats

### Phase 2: Context-Aware Generation
- Find similar stories using labels/components
- Use existing stories as examples
- Generate test cases based on patterns

### Phase 3: Advanced AI Features
- RAG (Retrieval-Augmented Generation) implementation
- Vector database for story embeddings
- Similarity search for best matching stories
- Batch test case generation

### Phase 4: Enterprise Features
- Save generated test cases back to Jira
- Test case templates
- Custom test case formats
- Integration with test management tools

---

## Contributing

Contributions are welcome! Please:
1. Fork the repository
2. Create a feature branch
3. Make your changes
4. Submit a pull request

---

## Support

For issues or questions:
- Check the Troubleshooting section above
- Review [Jira REST API Documentation](https://developer.atlassian.com/cloud/jira/platform/rest/v3/)
- Review [JQL Guide](https://www.atlassian.com/software/jira/guides/jql)

---

**Built with care for efficient test case management**
