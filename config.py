"""
Configuration module for Jira Test Case Generator
"""
import os
from dotenv import load_dotenv

# Load environment variables from .env file
load_dotenv()


class Config:
    """Application configuration class"""
    
    # Jira Configuration
    JIRA_BASE_URL = os.getenv('JIRA_BASE_URL', '')
    JIRA_EMAIL = os.getenv('JIRA_EMAIL', '')
    JIRA_API_TOKEN = os.getenv('JIRA_API_TOKEN', '')

    # Xray Cloud API Configuration
    XRAY_API_URL = os.getenv('XRAY_API_URL', 'https://xray.cloud.getxray.app/api/v2')
    XRAY_CLIENT_ID = os.getenv('XRAY_CLIENT_ID', '')
    XRAY_CLIENT_SECRET = os.getenv('XRAY_CLIENT_SECRET', '')

    # Jira projects allowed to appear in the Test Case Generator's project list
    # (comma-separated project keys, e.g. "AGRDIG,AE,AM"). Add a key here to
    # make that Jira project show up in the project-level section.
    ALLOWED_JIRA_PROJECT_KEYS = [
        k.strip().upper()
        for k in os.getenv('ALLOWED_JIRA_PROJECT_KEYS', 'AGRDIG').split(',')
        if k.strip()
    ]

    # Azure DevOps Configuration
    AZURE_DEVOPS_ORG = os.getenv('AZURE_DEVOPS_ORG', '')
    AZURE_DEVOPS_PROJECT = os.getenv('AZURE_DEVOPS_PROJECT', '')
    AZURE_DEVOPS_PAT = os.getenv('AZURE_DEVOPS_PAT', '')

    # Azure OpenAI Configuration (for future use)
    AZURE_OPENAI_API_KEY = os.getenv('AZURE_OPENAI_API_KEY', '')
    AZURE_OPENAI_ENDPOINT = os.getenv('AZURE_OPENAI_ENDPOINT', '')
    AZURE_OPENAI_DEPLOYMENT_NAME = os.getenv('AZURE_OPENAI_DEPLOYMENT_NAME', '')
    AZURE_OPENAI_API_VERSION = os.getenv('AZURE_OPENAI_API_VERSION', '2024-02-15-preview')
    
    @classmethod
    def validate_jira_config(cls) -> tuple[bool, str]:
        """
        Validate Jira configuration
        
        Returns:
            tuple: (is_valid, error_message)
        """
        if not cls.JIRA_BASE_URL:
            return False, "JIRA_BASE_URL is not set"
        if not cls.JIRA_EMAIL:
            return False, "JIRA_EMAIL is not set"
        if not cls.JIRA_API_TOKEN:
            return False, "JIRA_API_TOKEN is not set"
        return True, ""
    
    @classmethod
    def validate_xray_config(cls) -> tuple[bool, str]:
        """
        Validate Xray configuration

        Returns:
            tuple: (is_valid, error_message)
        """
        if not cls.XRAY_CLIENT_ID:
            return False, "XRAY_CLIENT_ID is not set"
        if not cls.XRAY_CLIENT_SECRET:
            return False, "XRAY_CLIENT_SECRET is not set"
        return True, ""

    @classmethod
    def validate_azure_config(cls) -> tuple[bool, str]:
        """
        Validate Azure OpenAI configuration

        Returns:
            tuple: (is_valid, error_message)
        """
        if not cls.AZURE_OPENAI_API_KEY:
            return False, "AZURE_OPENAI_API_KEY is not set"
        if not cls.AZURE_OPENAI_ENDPOINT:
            return False, "AZURE_OPENAI_ENDPOINT is not set"
        if not cls.AZURE_OPENAI_DEPLOYMENT_NAME:
            return False, "AZURE_OPENAI_DEPLOYMENT_NAME is not set"
        return True, ""
