import os
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

class Config:
    GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
    E2B_API_KEY = os.getenv("E2B_API_KEY")
    TEMPLATE_NAME = "vibe-next3"
    MODEL_NAME = "gemini-2.5-pro"
    
    @classmethod
    def validate(cls):
        if not cls.GEMINI_API_KEY:
            raise ValueError("GEMINI_API_KEY not found in environment variables")
        if not cls.E2B_API_KEY:
            raise ValueError("E2B_API_KEY not found in environment variables")
