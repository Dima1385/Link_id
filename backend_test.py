import requests
import sys
import json
import time
from datetime import datetime

class LinkedInProfileFinderTester:
    def __init__(self, base_url="https://profile-finder-10.preview.emergentagent.com/api"):
        self.base_url = base_url
        self.tests_run = 0
        self.tests_passed = 0
        self.search_results = []

    def run_test(self, name, method, endpoint, expected_status, data=None, timeout=30):
        """Run a single API test"""
        url = f"{self.base_url}/{endpoint}" if endpoint else self.base_url
        headers = {'Content-Type': 'application/json'}

        self.tests_run += 1
        print(f"\n🔍 Testing {name}...")
        print(f"URL: {url}")
        
        try:
            if method == 'GET':
                response = requests.get(url, headers=headers, timeout=timeout)
            elif method == 'POST':
                response = requests.post(url, json=data, headers=headers, timeout=timeout)

            success = response.status_code == expected_status
            if success:
                self.tests_passed += 1
                print(f"✅ Passed - Status: {response.status_code}")
                try:
                    response_data = response.json()
                    if method == 'POST' and 'profiles' in response_data:
                        print(f"   Found {len(response_data['profiles'])} profiles")
                        if response_data['profiles']:
                            sample_profile = response_data['profiles'][0]
                            print(f"   Sample profile: {sample_profile.get('name', 'N/A')} - {sample_profile.get('headline', 'N/A')}")
                    return True, response_data
                except:
                    return True, {}
            else:
                print(f"❌ Failed - Expected {expected_status}, got {response.status_code}")
                try:
                    error_detail = response.json()
                    print(f"   Error: {error_detail}")
                except:
                    print(f"   Response text: {response.text[:200]}")
                return False, {}

        except requests.exceptions.Timeout:
            print(f"❌ Failed - Request timeout after {timeout} seconds")
            return False, {}
        except Exception as e:
            print(f"❌ Failed - Error: {str(e)}")
            return False, {}

    def test_root_endpoint(self):
        """Test root API endpoint"""
        return self.run_test("Root API Endpoint", "GET", "", 200)

    def test_categories(self):
        """Test categories endpoint"""
        success, response = self.run_test("Get Categories", "GET", "categories", 200)
        if success and 'categories' in response:
            categories = response['categories']
            print(f"   Available categories: {[cat['key'] for cat in categories]}")
            expected_categories = ['programming', 'design', 'marketing', 'system_analyst', 'custom']
            found_categories = [cat['key'] for cat in categories]
            if all(cat in found_categories for cat in expected_categories):
                print("   ✅ All expected categories found")
            else:
                print("   ⚠️ Some expected categories missing")
        return success, response

    def test_search_programming(self):
        """Test search with programming category, limit 10"""
        search_data = {
            "category": "programming",
            "limit": 10
        }
        success, response = self.run_test(
            "Search Programming Profiles (limit 10)", 
            "POST", 
            "search", 
            200, 
            search_data,
            timeout=60
        )
        if success:
            self.search_results.append(response)
        return success, response

    def test_search_design(self):
        """Test search with design category, limit 5"""
        search_data = {
            "category": "design",
            "limit": 5
        }
        success, response = self.run_test(
            "Search Design Profiles (limit 5)", 
            "POST", 
            "search", 
            200, 
            search_data,
            timeout=60
        )
        if success:
            self.search_results.append(response)
        return success, response

    def test_search_marketing(self):
        """Test search with marketing category, limit 8"""
        search_data = {
            "category": "marketing",
            "limit": 8
        }
        success, response = self.run_test(
            "Search Marketing Profiles (limit 8)", 
            "POST", 
            "search", 
            200, 
            search_data,
            timeout=60
        )
        if success:
            self.search_results.append(response)
        return success, response

    def test_search_system_analyst(self):
        """Test search with system_analyst category, limit 12"""
        search_data = {
            "category": "system_analyst",
            "limit": 12
        }
        success, response = self.run_test(
            "Search System Analyst Profiles (limit 12)", 
            "POST", 
            "search", 
            200, 
            search_data,
            timeout=60
        )
        if success:
            self.search_results.append(response)
        return success, response

    def test_search_custom(self):
        """Test search with custom category and React developer keywords"""
        search_data = {
            "category": "custom",
            "limit": 10,
            "custom_keywords": "React developer"
        }
        success, response = self.run_test(
            "Search Custom 'React developer' (limit 10)", 
            "POST", 
            "search", 
            200, 
            search_data,
            timeout=60
        )
        if success:
            self.search_results.append(response)
        return success, response

    def test_files_endpoint(self):
        """Test files listing endpoint"""
        success, response = self.run_test("List Result Files", "GET", "files", 200)
        if success and 'files' in response:
            files = response['files']
            print(f"   Found {len(files)} result files")
            if files:
                print(f"   Latest file: {files[0]['filename']}")
        return success, response

    def test_download_file(self):
        """Test file download if files exist"""
        # First get the list of files
        success, response = self.run_test("Get Files for Download Test", "GET", "files", 200)
        if not success or 'files' not in response or not response['files']:
            print("   ⚠️ No files available for download test")
            return True, {}
        
        # Try to download the first file
        filename = response['files'][0]['filename']
        success, _ = self.run_test(f"Download File: {filename}", "GET", f"download/{filename}", 200)
        return success, {}

    def validate_profile_structure(self):
        """Validate that profiles have expected structure"""
        print(f"\n🔍 Validating Profile Structure...")
        
        if not self.search_results:
            print("❌ No search results to validate")
            return False
        
        required_fields = ['name', 'headline', 'profile_url', 'location', 'industry']
        all_valid = True
        
        for i, result in enumerate(self.search_results):
            if 'profiles' not in result or not result['profiles']:
                continue
                
            sample_profile = result['profiles'][0]
            print(f"   Validating result {i+1} - Category: {result.get('category', 'unknown')}")
            
            for field in required_fields:
                if field in sample_profile:
                    print(f"   ✅ {field}: {sample_profile[field][:50] if sample_profile[field] else 'Empty'}")
                else:
                    print(f"   ❌ Missing field: {field}")
                    all_valid = False
            
            # Check method field
            method = sample_profile.get('method', 'unknown')
            print(f"   Method: {method}")
            
            if method not in ['linkedin_api', 'generated_realistic', 'web_scraping']:
                print(f"   ⚠️ Unexpected method: {method}")
        
        return all_valid

def main():
    print("🚀 Starting LinkedIn Profile Finder API Tests")
    print("=" * 60)
    
    tester = LinkedInProfileFinderTester()
    
    # Test basic endpoints
    tester.test_root_endpoint()
    tester.test_categories()
    
    # Test all search scenarios from the request
    print(f"\n📋 Testing Search Scenarios...")
    tester.test_search_programming()
    time.sleep(2)  # Small delay between searches
    
    tester.test_search_design()
    time.sleep(2)
    
    tester.test_search_marketing()
    time.sleep(2)
    
    tester.test_search_system_analyst()
    time.sleep(2)
    
    tester.test_search_custom()
    time.sleep(2)
    
    # Test file operations
    tester.test_files_endpoint()
    tester.test_download_file()
    
    # Validate profile structure
    tester.validate_profile_structure()
    
    # Print final results
    print(f"\n📊 Test Results Summary")
    print("=" * 60)
    print(f"Tests passed: {tester.tests_passed}/{tester.tests_run}")
    print(f"Success rate: {(tester.tests_passed/tester.tests_run)*100:.1f}%")
    
    if tester.tests_passed == tester.tests_run:
        print("🎉 All tests passed! Backend API is working correctly.")
        return 0
    else:
        failed_tests = tester.tests_run - tester.tests_passed
        print(f"⚠️ {failed_tests} test(s) failed. Check the issues above.")
        return 1

if __name__ == "__main__":
    sys.exit(main())