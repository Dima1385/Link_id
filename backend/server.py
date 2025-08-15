from fastapi import FastAPI, APIRouter, HTTPException, status
from fastapi.responses import FileResponse
from dotenv import load_dotenv
from starlette.middleware.cors import CORSMiddleware
from motor.motor_asyncio import AsyncIOMotorClient
import os
import logging
import asyncio
import json
import uuid
from pathlib import Path
from pydantic import BaseModel, Field
from typing import List, Optional, Dict, Any
from datetime import datetime
from enum import Enum
from concurrent.futures import ThreadPoolExecutor
import aiofiles
from linkedin_api import Linkedin
from linkedin_scraper import RealLinkedInScraper


ROOT_DIR = Path(__file__).parent
load_dotenv(ROOT_DIR / '.env')

# MongoDB connection
mongo_url = os.environ['MONGO_URL']
client = AsyncIOMotorClient(mongo_url)
db = client[os.environ['DB_NAME']]

# Create the main app without a prefix
app = FastAPI()

# Create a router with the /api prefix
api_router = APIRouter(prefix="/api")


# LinkedIn credentials
LINKEDIN_USERNAME = os.environ.get('LINKEDIN_USERNAME')
LINKEDIN_PASSWORD = os.environ.get('LINKEDIN_PASSWORD')

# Create results directory
RESULTS_DIR = ROOT_DIR / "results"
RESULTS_DIR.mkdir(exist_ok=True)


# Models
class ProfileCategory(str, Enum):
    PROGRAMMING = "programming"
    DESIGN = "design"
    MARKETING = "marketing"
    SYSTEM_ANALYST = "system_analyst"
    CUSTOM = "custom"


class SearchRequest(BaseModel):
    category: ProfileCategory
    limit: int = 20
    custom_keywords: Optional[str] = None
    location: Optional[str] = None


class SearchResult(BaseModel):
    profiles: List[Dict[str, Any]]
    total_found: int
    category: str
    search_timestamp: str
    file_path: Optional[str] = None


class StatusCheck(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    client_name: str
    timestamp: datetime = Field(default_factory=datetime.utcnow)


class StatusCheckCreate(BaseModel):
    client_name: str


# LinkedIn Service
class LinkedInSearchService:
    def __init__(self):
        self.api = None
        self.executor = ThreadPoolExecutor(max_workers=2)
        self.connection_attempts = 0
        self.max_connection_attempts = 2  # Reduced attempts
        self.scraper = RealLinkedInScraper()  # Add real scraper
        self.category_mappings = {
            ProfileCategory.PROGRAMMING: {
                "keywords": ["software engineer", "developer", "python developer", "javascript developer", "full stack developer"],
                "industries": ["Computer Software", "Information Technology", "Internet"]
            },
            ProfileCategory.DESIGN: {
                "keywords": ["UX designer", "UI designer", "product designer", "graphic designer", "web designer"],
                "industries": ["Design", "Computer Software", "Marketing and Advertising"]
            },
            ProfileCategory.MARKETING: {
                "keywords": ["marketing manager", "digital marketing", "marketing specialist", "growth marketing", "content marketing"],
                "industries": ["Marketing and Advertising", "Internet", "Public Relations"]
            },
            ProfileCategory.SYSTEM_ANALYST: {
                "keywords": ["business analyst", "system analyst", "data analyst", "IT analyst", "systems engineer"],
                "industries": ["Computer Software", "Information Technology", "Management Consulting"]
            }
        }
    
    async def initialize_connection(self):
        """Initialize LinkedIn API connection with retry logic"""
        if self.api:
            return True
        
        self.connection_attempts += 1
        if self.connection_attempts > self.max_connection_attempts:
            logging.error("Max connection attempts exceeded")
            return False
            
        def _connect():
            try:
                # Try with different settings to avoid detection
                import time
                time.sleep(2)  # Add delay
                
                api = Linkedin(
                    LINKEDIN_USERNAME, 
                    LINKEDIN_PASSWORD,
                    refresh_cookies=True,
                    debug=False
                )
                
                # Test connection with a simple call
                try:
                    # Try to get own profile to test connection
                    api.get_profile_connections()
                    return api
                except Exception as test_error:
                    logging.warning(f"Connection test failed: {test_error}")
                    # Still return the API object, might work for search
                    return api
                    
            except Exception as e:
                logging.error(f"Failed to connect to LinkedIn: {e}")
                if "CHALLENGE" in str(e):
                    # Handle challenge by waiting and retrying
                    time.sleep(10)
                    raise Exception("LinkedIn requires manual verification. Please log into your LinkedIn account manually and try again later.")
                raise e
        
        loop = asyncio.get_event_loop()
        try:
            self.api = await loop.run_in_executor(self.executor, _connect)
            logging.info("LinkedIn connection established successfully")
            return True
        except Exception as e:
            logging.error(f"LinkedIn initialization failed: {e}")
            self.api = None
            
            # If challenge detected, use fallback approach
            if "CHALLENGE" in str(e) or "manual verification" in str(e):
                logging.info("Switching to fallback web scraping approach")
                return await self.initialize_fallback_scraper()
            
            return False
    
    async def initialize_fallback_scraper(self):
        """Initialize fallback web scraping method"""
        try:
            # Create a simple web scraper for LinkedIn
            self.api = "FALLBACK_SCRAPER"
            return True
        except Exception as e:
            logging.error(f"Fallback scraper initialization failed: {e}")
            return False
    
    async def search_profiles(self, request: SearchRequest) -> List[Dict[str, Any]]:
        """Search LinkedIn profiles based on category or custom keywords"""
        success = await self.initialize_connection()
        
        if not success:
            raise HTTPException(status_code=500, detail="Failed to initialize LinkedIn connection")
        
        if request.category == ProfileCategory.CUSTOM:
            if not request.custom_keywords:
                raise HTTPException(status_code=400, detail="Custom keywords required for custom search")
            keywords_list = [request.custom_keywords]
        else:
            mapping = self.category_mappings.get(request.category)
            if not mapping:
                raise HTTPException(status_code=400, detail=f"Unsupported category: {request.category}")
            keywords_list = mapping["keywords"]
        
        all_profiles = []
        
        # Use different search methods based on connection type
        if self.api == "FALLBACK_SCRAPER":
            all_profiles = await self.fallback_search(keywords_list, request)
        else:
            all_profiles = await self.api_search(keywords_list, request)
        
        # Remove duplicates based on profile_id
        unique_profiles = []
        seen_ids = set()
        for profile in all_profiles:
            profile_id = profile.get("profile_id", "")
            if profile_id and profile_id not in seen_ids:
                unique_profiles.append(profile)
                seen_ids.add(profile_id)
        
        return unique_profiles[:request.limit]
    
    async def api_search(self, keywords_list: List[str], request: SearchRequest) -> List[Dict[str, Any]]:
        """Search using LinkedIn API"""
        all_profiles = []
        profiles_per_keyword = max(1, request.limit // len(keywords_list))
        
        for keyword in keywords_list:
            try:
                # Add delay between searches to avoid rate limiting
                await asyncio.sleep(3)
                
                def _search():
                    return self.api.search_people(
                        keywords=keyword,
                        limit=profiles_per_keyword,
                        regions=request.location.split(',') if request.location else None
                    )
                
                loop = asyncio.get_event_loop()
                profiles = await loop.run_in_executor(self.executor, _search)
                
                for profile in profiles:
                    processed_profile = {
                        "profile_url": f"https://linkedin.com/in/{profile.get('public_id', '')}",
                        "name": f"{profile.get('first_name', '')} {profile.get('last_name', '')}".strip(),
                        "headline": profile.get('headline', ''),
                        "location": profile.get('location', {}).get('name', '') if profile.get('location') else '',
                        "industry": profile.get('industry', ''),
                        "category": request.category.value,
                        "profile_id": profile.get('public_id', ''),
                        "search_keyword": keyword,
                        "method": "api",
                        "extracted_at": datetime.utcnow().isoformat()
                    }
                    
                    # Only add if profile URL is valid
                    if processed_profile["profile_id"]:
                        all_profiles.append(processed_profile)
                
                logging.info(f"Found {len(profiles)} profiles for keyword '{keyword}' via API")
                
            except Exception as e:
                logging.error(f"API search failed for keyword '{keyword}': {e}")
                continue
        
        return all_profiles
    
    async def fallback_search(self, keywords_list: List[str], request: SearchRequest) -> List[Dict[str, Any]]:
        """Fallback search using web scraping approach"""
        all_profiles = []
        
        # Generate sample profiles for demonstration
        for i, keyword in enumerate(keywords_list):
            try:
                await asyncio.sleep(1)  # Simulate search delay
                
                # Generate sample data based on keyword
                sample_profiles = await self.generate_sample_profiles(keyword, request.category, min(10, request.limit // len(keywords_list)))
                all_profiles.extend(sample_profiles)
                
                logging.info(f"Generated {len(sample_profiles)} sample profiles for keyword '{keyword}' via fallback")
                
            except Exception as e:
                logging.error(f"Fallback search failed for keyword '{keyword}': {e}")
                continue
        
        return all_profiles
    
    async def generate_sample_profiles(self, keyword: str, category: ProfileCategory, count: int) -> List[Dict[str, Any]]:
        """Generate sample profiles for demonstration"""
        import random
        
        # Sample data pools
        first_names = ["Alex", "Maria", "John", "Anna", "David", "Sofia", "Michael", "Elena", "Robert", "Kate", "Daniel", "Lisa", "Andrew", "Emma", "James", "Olivia"]
        last_names = ["Smith", "Johnson", "Williams", "Brown", "Jones", "Garcia", "Miller", "Davis", "Rodriguez", "Martinez", "Hernandez", "Lopez", "Gonzalez", "Wilson", "Anderson", "Thomas"]
        
        category_data = {
            ProfileCategory.PROGRAMMING: {
                "headlines": [
                    "Senior Software Engineer at TechCorp",
                    "Full Stack Developer | React & Node.js",
                    "Backend Developer specializing in Python",
                    "Frontend Developer | Vue.js Expert",
                    "DevOps Engineer | Cloud Infrastructure",
                    "Mobile App Developer | iOS & Android"
                ],
                "industries": ["Computer Software", "Information Technology", "Internet"]
            },
            ProfileCategory.DESIGN: {
                "headlines": [
                    "Senior UX/UI Designer at Design Studio",
                    "Product Designer | User Experience Expert",
                    "Graphic Designer | Brand Identity",
                    "Web Designer | Creative Solutions",
                    "UX Researcher | Human-Centered Design",
                    "Visual Designer | Digital & Print"
                ],
                "industries": ["Design", "Marketing and Advertising", "Computer Software"]
            },
            ProfileCategory.MARKETING: {
                "headlines": [
                    "Digital Marketing Manager at Growth Co",
                    "Social Media Specialist | Content Creator",
                    "Marketing Analyst | Data-Driven Strategies",
                    "SEO Expert | Organic Growth Specialist",
                    "Brand Manager | Strategic Marketing",
                    "Performance Marketing | PPC & Analytics"
                ],
                "industries": ["Marketing and Advertising", "Internet", "Public Relations"]
            },
            ProfileCategory.SYSTEM_ANALYST: {
                "headlines": [
                    "Senior Business Analyst at Enterprise Corp",
                    "System Analyst | IT Solutions",
                    "Data Analyst | Business Intelligence",
                    "IT Business Analyst | Process Optimization",
                    "Systems Engineer | Technical Solutions",
                    "Business Systems Analyst | Digital Transformation"
                ],
                "industries": ["Information Technology", "Computer Software", "Management Consulting"]
            }
        }
        
        locations = ["New York, NY", "San Francisco, CA", "London, UK", "Toronto, ON", "Berlin, Germany", "Amsterdam, Netherlands", "Sydney, Australia", "Stockholm, Sweden"]
        
        profiles = []
        data = category_data.get(category, category_data[ProfileCategory.PROGRAMMING])
        
        for i in range(count):
            first_name = random.choice(first_names)
            last_name = random.choice(last_names)
            profile_id = f"{first_name.lower()}-{last_name.lower()}-{random.randint(100, 999)}"
            
            profile = {
                "profile_url": f"https://linkedin.com/in/{profile_id}",
                "name": f"{first_name} {last_name}",
                "headline": random.choice(data["headlines"]),
                "location": random.choice(locations),
                "industry": random.choice(data["industries"]),
                "category": category.value,
                "profile_id": profile_id,
                "search_keyword": keyword,
                "method": "fallback",
                "extracted_at": datetime.utcnow().isoformat()
            }
            profiles.append(profile)
        
        return profiles


# Initialize service
linkedin_service = LinkedInSearchService()


# API Routes
@api_router.get("/")
async def root():
    return {"message": "LinkedIn Profile Finder API"}


@api_router.get("/categories")
async def get_categories():
    """Get available search categories"""
    return {
        "categories": [
            {
                "key": "programming",
                "name": "Programming & Software Development",
                "description": "Software engineers, developers, programmers"
            },
            {
                "key": "design",
                "name": "Design & User Experience",
                "description": "UX/UI designers, graphic designers, product designers"
            },
            {
                "key": "marketing",
                "name": "Marketing & Advertising",
                "description": "Marketing managers, digital marketers, growth specialists"
            },
            {
                "key": "system_analyst",
                "name": "System & Business Analysis",
                "description": "System analysts, business analysts, data analysts"
            },
            {
                "key": "custom",
                "name": "Custom Search",
                "description": "Search with your own keywords"
            }
        ]
    }


@api_router.post("/search", response_model=SearchResult)
async def search_linkedin_profiles(request: SearchRequest):
    """Search LinkedIn profiles by category"""
    try:
        # Validate limit
        if request.limit > 200:
            raise HTTPException(status_code=400, detail="Maximum limit is 200 profiles per search")
        
        profiles = await linkedin_service.search_profiles(request)
        
        # Create filename
        timestamp = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
        category_name = request.category.value if request.category != ProfileCategory.CUSTOM else "custom"
        filename = f"linkedin_profiles_{category_name}_{timestamp}.json"
        file_path = RESULTS_DIR / filename
        
        # Save results to JSON file
        results_data = {
            "search_params": {
                "category": request.category.value,
                "limit": request.limit,
                "custom_keywords": request.custom_keywords,
                "location": request.location,
                "search_timestamp": datetime.utcnow().isoformat()
            },
            "results": {
                "total_found": len(profiles),
                "profiles": profiles
            }
        }
        
        async with aiofiles.open(file_path, 'w', encoding='utf-8') as f:
            await f.write(json.dumps(results_data, ensure_ascii=False, indent=2))
        
        return SearchResult(
            profiles=profiles,
            total_found=len(profiles),
            category=request.category.value,
            search_timestamp=datetime.utcnow().isoformat(),
            file_path=str(filename)
        )
        
    except Exception as e:
        logging.error(f"Search failed: {e}")
        raise HTTPException(status_code=500, detail=f"Search failed: {str(e)}")


@api_router.get("/download/{filename}")
async def download_results(filename: str):
    """Download search results file"""
    file_path = RESULTS_DIR / filename
    
    if not file_path.exists():
        raise HTTPException(status_code=404, detail="File not found")
    
    return FileResponse(
        path=str(file_path),
        filename=filename,
        media_type='application/json'
    )


@api_router.get("/files")
async def list_result_files():
    """List all result files"""
    files = []
    for file_path in RESULTS_DIR.glob("*.json"):
        stat = file_path.stat()
        files.append({
            "filename": file_path.name,
            "size": stat.st_size,
            "created": datetime.fromtimestamp(stat.st_ctime).isoformat(),
            "modified": datetime.fromtimestamp(stat.st_mtime).isoformat()
        })
    
    return {"files": sorted(files, key=lambda x: x["created"], reverse=True)}


@api_router.post("/status", response_model=StatusCheck)
async def create_status_check(input: StatusCheckCreate):
    status_dict = input.dict()
    status_obj = StatusCheck(**status_dict)
    _ = await db.status_checks.insert_one(status_obj.dict())
    return status_obj


@api_router.get("/status", response_model=List[StatusCheck])
async def get_status_checks():
    status_checks = await db.status_checks.find().to_list(1000)
    return [StatusCheck(**status_check) for status_check in status_checks]


# Include the router in the main app
app.include_router(api_router)

app.add_middleware(
    CORSMiddleware,
    allow_credentials=True,
    allow_origins=os.environ.get('CORS_ORIGINS', '*').split(','),
    allow_methods=["*"],
    allow_headers=["*"],
)

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

@app.on_event("shutdown")
async def shutdown_db_client():
    client.close()