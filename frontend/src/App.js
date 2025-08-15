import React, { useState, useEffect } from "react";
import "./App.css";
import axios from "axios";

const BACKEND_URL = process.env.REACT_APP_BACKEND_URL;
const API = `${BACKEND_URL}/api`;

// Main App Component
function App() {
  const [categories, setCategories] = useState([]);
  const [selectedCategory, setSelectedCategory] = useState("");
  const [customKeywords, setCustomKeywords] = useState("");
  const [location, setLocation] = useState("");
  const [limit, setLimit] = useState(20);
  const [searchResults, setSearchResults] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [progress, setProgress] = useState("");
  const [resultFiles, setResultFiles] = useState([]);

  // Load categories on component mount
  useEffect(() => {
    loadCategories();
    loadResultFiles();
  }, []);

  const loadCategories = async () => {
    try {
      const response = await axios.get(`${API}/categories`);
      setCategories(response.data.categories);
      if (response.data.categories.length > 0) {
        setSelectedCategory(response.data.categories[0].key);
      }
    } catch (error) {
      console.error("Failed to load categories:", error);
      setError("Failed to load categories");
    }
  };

  const loadResultFiles = async () => {
    try {
      const response = await axios.get(`${API}/files`);
      setResultFiles(response.data.files);
    } catch (error) {
      console.error("Failed to load result files:", error);
    }
  };

  const handleSearch = async () => {
    if (!selectedCategory) {
      setError("Please select a category");
      return;
    }

    if (selectedCategory === "custom" && !customKeywords.trim()) {
      setError("Please enter custom keywords");
      return;
    }

    setLoading(true);
    setError("");
    setProgress("Initializing LinkedIn connection...");
    setSearchResults(null);

    try {
      const searchParams = {
        category: selectedCategory,
        limit: parseInt(limit),
        location: location.trim() || null,
        custom_keywords: selectedCategory === "custom" ? customKeywords.trim() : null
      };

      setProgress("Searching LinkedIn profiles...");
      
      const response = await axios.post(`${API}/search`, searchParams);
      
      setSearchResults(response.data);
      setProgress("");
      
      // Reload result files
      await loadResultFiles();
      
    } catch (error) {
      console.error("Search failed:", error);
      setError(error.response?.data?.detail || "Search failed. Please try again.");
      setProgress("");
    } finally {
      setLoading(false);
    }
  };

  const downloadFile = async (filename) => {
    try {
      const response = await axios.get(`${API}/download/${filename}`, {
        responseType: 'blob'
      });
      
      const url = window.URL.createObjectURL(new Blob([response.data]));
      const link = document.createElement('a');
      link.href = url;
      link.setAttribute('download', filename);
      document.body.appendChild(link);
      link.click();
      link.remove();
      window.URL.revokeObjectURL(url);
    } catch (error) {
      console.error("Download failed:", error);
      setError("Download failed");
    }
  };

  const formatFileSize = (bytes) => {
    if (bytes === 0) return '0 Bytes';
    const k = 1024;
    const sizes = ['Bytes', 'KB', 'MB', 'GB'];
    const i = Math.floor(Math.log(bytes) / Math.log(k));
    return parseFloat((bytes / Math.pow(k, i)).toFixed(2)) + ' ' + sizes[i];
  };

  return (
    <div className="App">
      <div className="container">
        {/* Header */}
        <header className="header">
          <h1>🔍 LinkedIn Profile Finder</h1>
          <p>Знайдіть профілі LinkedIn за сферою діяльності</p>
        </header>

        {/* Search Form */}
        <div className="search-section">
          <div className="form-group">
            <label>Категорія пошуку:</label>
            <select 
              value={selectedCategory} 
              onChange={(e) => setSelectedCategory(e.target.value)}
              className="select-input"
            >
              {categories.map(cat => (
                <option key={cat.key} value={cat.key}>
                  {cat.name}
                </option>
              ))}
            </select>
            {selectedCategory && categories.find(c => c.key === selectedCategory) && (
              <small className="form-help">
                {categories.find(c => c.key === selectedCategory).description}
              </small>
            )}
          </div>

          {selectedCategory === "custom" && (
            <div className="form-group">
              <label>Ключові слова:</label>
              <input
                type="text"
                value={customKeywords}
                onChange={(e) => setCustomKeywords(e.target.value)}
                placeholder="Наприклад: React developer, Node.js expert"
                className="text-input"
              />
            </div>
          )}

          <div className="form-row">
            <div className="form-group">
              <label>Локація (опціонально):</label>
              <input
                type="text"
                value={location}
                onChange={(e) => setLocation(e.target.value)}
                placeholder="Наприклад: Ukraine, Kyiv"
                className="text-input"
              />
            </div>

            <div className="form-group">
              <label>Кількість профілів:</label>
              <input
                type="number"
                value={limit}
                onChange={(e) => setLimit(Math.min(200, Math.max(1, parseInt(e.target.value) || 1)))}
                min="1"
                max="200"
                className="number-input"
              />
              <small className="form-help">Максимум 200 профілів</small>
            </div>
          </div>

          <button 
            onClick={handleSearch} 
            disabled={loading}
            className="search-button"
          >
            {loading ? "🔄 Пошук..." : "🚀 Почати пошук"}
          </button>

          {progress && (
            <div className="progress-info">
              <div className="spinner"></div>
              <span>{progress}</span>
            </div>
          )}

          {error && (
            <div className="error-message">
              ❌ {error}
            </div>
          )}
        </div>

        {/* Search Results */}
        {searchResults && (
          <div className="results-section">
            <div className="results-header">
              <h2>📊 Результати пошуку</h2>
              <div className="results-stats">
                <span>Знайдено: <strong>{searchResults.total_found}</strong> профілів</span>
                <span>Категорія: <strong>{searchResults.category}</strong></span>
                <span>Час пошуку: {new Date(searchResults.search_timestamp).toLocaleString()}</span>
              </div>
              {searchResults.file_path && (
                <button 
                  onClick={() => downloadFile(searchResults.file_path)}
                  className="download-button"
                >
                  💾 Завантажити JSON
                </button>
              )}
            </div>

            <div className="profiles-grid">
              {searchResults.profiles.map((profile, index) => (
                <div key={index} className="profile-card">
                  <div className="profile-header">
                    <h3>{profile.name || "Ім'я не вказано"}</h3>
                    <span className="profile-category">{profile.category}</span>
                  </div>
                  
                  <div className="profile-details">
                    <p className="headline">{profile.headline || "Посада не вказана"}</p>
                    {profile.location && (
                      <p className="location">📍 {profile.location}</p>
                    )}
                    {profile.industry && (
                      <p className="industry">🏢 {profile.industry}</p>
                    )}
                  </div>

                  <div className="profile-footer">
                    <a 
                      href={profile.profile_url} 
                      target="_blank" 
                      rel="noopener noreferrer"
                      className="profile-link"
                    >
                      👤 Відкрити профіль
                    </a>
                    <small className="search-keyword">
                      Знайдено за: {profile.search_keyword}
                    </small>
                  </div>
                </div>
              ))}
            </div>
          </div>
        )}

        {/* Previous Results */}
        {resultFiles.length > 0 && (
          <div className="files-section">
            <h2>📁 Попередні результати</h2>
            <div className="files-grid">
              {resultFiles.map((file, index) => (
                <div key={index} className="file-card">
                  <div className="file-info">
                    <h4>{file.filename}</h4>
                    <p>Розмір: {formatFileSize(file.size)}</p>
                    <p>Створено: {new Date(file.created).toLocaleString()}</p>
                  </div>
                  <button 
                    onClick={() => downloadFile(file.filename)}
                    className="download-button-small"
                  >
                    💾 Завантажити
                  </button>
                </div>
              ))}
            </div>
          </div>
        )}
      </div>
    </div>
  );
}

export default App;